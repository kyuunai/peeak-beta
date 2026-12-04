// peeak.'s Frame.io share reader (the engine, ENGINE_PLAN.md Phase 1). Based on tools\frameio_scan.js (the hourly
// check's reader), run by peeak_app.frameio_read() in peeak.'s own off-screen window. READ-ONLY: it only clicks asset cards,
// scrolls the comment list and goes back; it never types, comments, reacts, resolves or downloads, and needs no sign-in.
// Returns { share, folder, assets: [{ name, comments, attachments }] }, the same shape the Frame.io watch file keeps per
// upload; attachments = [{ n, name, url }] for files attached to comment #n (the url is Frame.io's signed download link).
// Also handles a share link that opens straight on one video (/view/...): that video's panel is read where it is.
// 2026-11-25: Frame.io shows only the first comments until the list is scrolled (CR-019 H3: 19 comments, 10 were read),
// so the whole list is scrolled and read card by card.
(async function () {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const waitFor = async (fn, t = 9000) => { const s = Date.now(); while (Date.now() - s < t) { try { const v = fn(); if (v) return v; } catch (e) {} await sleep(250); } return null; };
  const panelText = () => {
    const m = (document.querySelector('main')?.innerText || '').match(/Completed\n([\s\S]*?)\n\d\d:\d\d:\d\d:\d\d\nComment composer/);
    return m && m[1].trim() ? m[1].trim().replace(/\nGet Started$/, '') : null;
  };
  // every comment card, scrolling the list top to bottom: { text (cards in number order, as panelText has them), attachments }
  const fullPanel = async () => {
    try {
      const panel = document.querySelector('[role="tabpanel"]') || document.querySelector('main');
      const sc = [...panel.querySelectorAll('*')].find(e => e.scrollHeight > e.clientHeight + 20 && /auto|scroll/.test(getComputedStyle(e).overflowY));
      const cards = {}, files = {};
      const isNum = e => /^#\d+$/.test((e.innerText || '').trim()) && ![...e.children].some(k => /^#\d+$/.test((k.innerText || '').trim()));
      const grab = () => {
        const nums = el => [...el.querySelectorAll('span,div')].filter(isNum).length;
        for (const num of [...panel.querySelectorAll('span,div')].filter(isNum)) {
          let c = num;   // climb while the parent still holds only this one comment number (review 2026-11-25)
          while (c.parentElement && c.parentElement !== panel && nums(c.parentElement) === 1 && !/\nReply\s*$/.test(c.innerText || '')) c = c.parentElement;
          const n = +num.innerText.trim().slice(1);
          cards[n] = (c.innerText || '').trim().replace(/\nReply\s*$/, '\nReply');
          for (const a of c.querySelectorAll('a[download][href*="assets.frame.io"]'))
            (files[n] = files[n] || {})[a.href.split('?')[0]] = { n, name: (a.innerText || '').replace(/^Download:\s*/, '').trim(), url: a.href };
        }
      };
      if (sc) {
        sc.scrollTop = 0; await sleep(300);
        for (let y = 0; ; y += Math.max(150, sc.clientHeight * 0.6)) { sc.scrollTop = y; await sleep(400); grab(); if (y >= sc.scrollHeight) break; }
        sc.scrollTop = 0;
      } else grab();
      const ns = Object.keys(cards).map(Number).sort((a, b) => a - b);
      return ns.length ? { text: ns.map(n => cards[n]).join('\n'), attachments: ns.flatMap(n => Object.values(files[n] || {})) } : null;
    } catch (e) { return null; }
  };
  const count = t => ((t || '').match(/(^|\n)#\d+\n/g) || []).length;
  const readPanel = async quick => {     // the whole list when it reads at least as many comments as the quick read
    const all = await fullPanel();
    return all && count(all.text) >= count(quick) ? all : { text: quick, attachments: (all && all.attachments) || [] };
  };
  const title = () => document.title.replace(/ - Frame\.io$/, '').replace(/ - [^-]*Frame\.io$/, '');
  await waitFor(() => document.querySelector('main'), 30000);
  // a single-video share: no cards, the player and its comments are on the page
  const single = await waitFor(() => location.pathname.includes('/view/') && (panelText() || /No comments/.test(document.querySelector('main')?.innerText || '')) ? 1 : null, 30000);
  const cards = () => document.querySelectorAll('[aria-label$="Download Asset"]');
  if (single && !cards().length) {
    await sleep(1500);
    const quick = panelText();
    if (quick) { const p = await readPanel(quick); return { share: location.pathname, folder: title(), assets: [{ name: title(), comments: p.text, attachments: p.attachments }] }; }
    const txt = ((document.querySelector('main')?.innerText || '').match(/No comments[^\n]*/) || ['(comment panel not read)'])[0];
    return { share: location.pathname, folder: title(), assets: [{ name: title(), comments: txt }] };
  }
  if (location.pathname.includes('/view/')) { history.back(); await sleep(2500); }
  if (!await waitFor(() => cards().length, 30000)) {
    return { share: location.href, error: 'no asset cards found (link expired, private, or still loading)' };
  }
  await sleep(1000);
  const names = [...cards()].map(b => b.getAttribute('aria-label').replace(/ Download Asset$/, ''));
  const card = name => { const c = [...document.querySelectorAll('main *')].filter(e => e.textContent.trim() === name && !e.closest('button')); return c.length ? c[c.length - 1] : null; };
  // Comments on a stack's older versions (2026-11-25: CR-019's 21 comments all sat on V1-V3 once V4 was uploaded, and the
  // reader only saw "No comments here · 21 comments on other versions"). The panel's "View" opens "Versions with comments";
  // each version's "View" shows that version in place (?version=..., Frame.io replaces the address, so Back returns to the
  // grid). Read each one, then open the upload again for the next. Returned as extra uploads named "<name> [V<n>]".
  const openCard = async name => {
    const el = await waitFor(() => card(name), 8000);
    if (!el) return false;
    el.click();
    return !!await waitFor(() => location.pathname.includes('/view/') && document.title.startsWith(name), 20000);
  };
  const versionsDialog = async () => {
    const btn = [...(document.querySelector('main')?.querySelectorAll('button') || [])].find(b => (b.innerText || '').trim() === 'View');
    if (!btn) return null;
    btn.click();
    return waitFor(() => [...document.querySelectorAll('[role="dialog"]')].find(d => /Versions with comments/.test(d.innerText || '')), 6000);
  };
  const otherVersions = async name => {
    if (!/comments on other versions/.test(document.querySelector('main')?.innerText || '')) return [];
    const got = [];
    for (let i = 0; i < 6; i++) {
      if (i > 0) {
        history.back();
        await waitFor(() => !location.pathname.includes('/view/') && cards().length);
        await sleep(1000);
        if (!await openCard(name)) break;
        await sleep(1500);
      }
      const d = await versionsDialog();
      if (!d) break;
      const views = [...d.querySelectorAll('button')].filter(b => (b.innerText || '').trim() === 'View');
      if (i >= views.length) { document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); break; }
      let row = views[i];
      while (row.parentElement && row.parentElement !== d && !/(^|\n)V\d+\b/.test(row.innerText || '')) row = row.parentElement;
      const label = ((row.innerText || '').match(/(^|\n)(V\d+)\b/) || [])[2] || `version ${i + 1}`;
      views[i].click();
      const t = await waitFor(() => location.search.includes('version=') ? panelText() : null, 15000);
      if (t) { await sleep(800); const p = await readPanel(panelText() || t); got.push({ name: `${name} [${label}]`, comments: p.text, attachments: p.attachments, version: label }); }
    }
    return got;
  };
  const out = [];
  for (const name of names) {
    const el = await waitFor(() => card(name), 5000);
    if (!el) { out.push({ name, comments: 'card not found' }); continue; }
    el.click();
    const panel = await waitFor(() => location.pathname.includes('/view/') && document.title.startsWith(name) ? panelText() : null, 25000);
    const none = !panel && /No comments/.test(document.querySelector('main')?.innerText || '');
    if (panel) {
      await sleep(800);
      const p = await readPanel(panelText() || panel);
      out.push({ name, comments: p.text, attachments: p.attachments });
      window.__peeakPartial = { share: location.pathname, folder: title(), assets: out.slice(), of: names.length };
    } else {
      out.push({ name, comments: none ? ((document.querySelector('main')?.innerText || '').match(/No comments[^\n]*/) || ['No comments'])[0] : '(comment panel not read)' });
    }
    try { for (const v of await otherVersions(name)) out.push(v); } catch (e) {}
    window.__peeakPartial = { share: location.pathname, folder: title(), assets: out.slice(), of: names.length };
    history.back();
    await waitFor(() => !location.pathname.includes('/view/') && cards().length);
    await sleep(1200);
  }
  return { share: location.pathname, folder: title(), assets: out };
})()
