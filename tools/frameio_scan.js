// Frame.io share-link comment reader, for the 3-hourly revision check (BETA 0.04 A3.3).
// How to use: open a job's Frame Link (https://f.io/...) in the built-in browser. If the browser pane is hidden the page
// won't draw on its own: take a screenshot, wait 5 s, take another (the asset cards then appear).
// Then run this whole file with the browser's javascript tool (prefix it with "await "). It opens each upload in turn, reads its comments panel,
// goes back, and returns { share, folder, assets: [{ name, comments }] }.
// Read-only: it never types in the comment box, never downloads, and needs no sign-in. It scrolls the comment list.
// "No comments – yet" means none. "(comment panel not read)" or "card not found" means the page didn't load in time: run it again.
// A script call times out after 45 s, and a hidden pane doesn't redraw the card list after going back. If the share has more
// than one upload and later ones come back "card not found", read one upload per call, taking a screenshot before each call (2026-11-11).
// 2026-11-16: with Claude's window minimized nothing draws at all, so bring the Browser pane into view first. A small pane only
// lays out the first 2 cards, and early cards can have an empty name; set the viewport to 1400x1400 (resize_window) and open
// each upload by its stored file name, re-navigating to the share link between links. Reset the viewport afterwards.
// 2026-11-25 (found by the peeak. session on CR-019 H3: 19 comments, both readers got #1-#10): Frame.io shows only the
// first ~10 comments until the comment list is scrolled. The whole list is now scrolled and read card by card (each card =
// the ancestor of its "#n" that ends in "Reply"), the same as PEEAK\frameio_read.js; comment attachments are listed (name
// and Frame.io's link, never downloaded) as { n, name, url } per upload.
(async function () {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const waitFor = async (fn, t = 9000) => { const s = Date.now(); while (Date.now() - s < t) { try { const v = fn(); if (v) return v; } catch (e) {} await sleep(250); } return null; };
  const fullPanel = async () => {      // every comment card, scrolling the list top to bottom
    try {
      const panel = document.querySelector('[role="tabpanel"]') || document.querySelector('main');
      const sc = [...panel.querySelectorAll('*')].find(e => e.scrollHeight > e.clientHeight + 20 && /auto|scroll/.test(getComputedStyle(e).overflowY));
      const cards = {}, files = {};
      const isNum = e => /^#\d+$/.test((e.innerText || '').trim()) && ![...e.children].some(k => /^#\d+$/.test((k.innerText || '').trim()));
      const grab = () => {
        for (const num of [...panel.querySelectorAll('span,div')].filter(isNum)) {
          let c = num;
          while (c.parentElement && c.parentElement !== panel && !/\nReply\s*$/.test(c.innerText || '')) c = c.parentElement;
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
  const readPanel = async quick => {   // the whole list when it reads at least as many comments as the quick read
    const all = await fullPanel();
    return all && count(all.text) >= count(quick) ? all : { text: quick, attachments: [] };
  };
  if (location.pathname.includes('/view/')) { history.back(); await sleep(2500); }
  if (!await waitFor(() => document.querySelector('[aria-label$="Download Asset"]'), 30000)) {  // some shares take 15-20 s to load
    return { share: location.href, error: 'no asset cards found (link expired, private, or still loading)' };
  }
  await sleep(1000);
  const names = [...document.querySelectorAll('[aria-label$="Download Asset"]')].map(b => b.getAttribute('aria-label').replace(/ Download Asset$/, ''));
  const card = name => { const c = [...document.querySelectorAll('main *')].filter(e => e.textContent.trim() === name && !e.closest('button')); return c.length ? c[c.length - 1] : null; };
  const out = [];
  for (const name of names) {
    const el = await waitFor(() => card(name), 5000);
    if (!el) { out.push({ name, comments: 'card not found' }); continue; }
    el.click();
    // wait up to 25 s, and only accept a non-empty comment list: a panel caught mid-load reads as just a timecode (2026-11-11)
    const panel = await waitFor(() => {
      const m = (document.querySelector('main')?.innerText || '').match(/Completed\n([\s\S]*?)\n\d\d:\d\d:\d\d:\d\d\nComment composer/);
      return location.pathname.includes('/view/') && document.title.startsWith(name) && m && m[1].trim() ? m[1] : null;
    }, 25000);
    if (panel === null) out.push({ name, comments: '(comment panel not read)' });
    else {
      await sleep(800);
      const p = await readPanel(panel.trim().replace(/\nGet Started$/, ''));
      out.push({ name, comments: p.text, attachments: p.attachments, count: count(p.text) });
    }
    history.back();
    await waitFor(() => !location.pathname.includes('/view/') && document.querySelector('[aria-label$="Download Asset"]'));
    await sleep(1200);
  }
  return { share: location.pathname, folder: document.title.replace(/ - Frame\.io$/, ''), assets: out };
})()
