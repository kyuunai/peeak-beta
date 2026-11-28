// Frame.io strategist-notes sweep (BETA 0.05 PR-REVISION-04, 2026-11-21). READ-ONLY.
// Reads every comment on every asset and every version of a list of Frame.io SHARE links, for tools\strategist_notes.py.
//
// How to run (built-in browser, no sign-in):
//   1. Open <Frame.io link> in the built-in browser: a plain Frame.io page with no app on it, so it never
//      reloads itself (a share page reloaded itself about 65-70 minutes in, twice on 2026-11-21, and the sweep stopped).
//      Keep the Browser pane in view, viewport 1400x1400: a hidden pane doesn't draw (see frameio_scan.js), so take a
//      screenshot, wait 5 s, take another first.
//   2. Run with the javascript tool:  window.__FIO_QUEUE = <JSON from "strategist_notes.py queue">;  then this whole file.
//      It returns at once and keeps going in the background. Each share is loaded fully in a same-site frame laid over the
//      page (moving between shares with the app's router does not load their asset lists, 2026-11-21).
//   3. Progress:  JSON.stringify(window.__fioSweep.progress())        Export:  window.__fioSweep.exportPart(from, to)
//      (the export is padded past 100 KB so the tool result lands in a file; "strategist_notes.py ingest <file>" reads it).
//      Stop: window.__fioSweep.stop()  (finishes the current share). Card names come from "Select asset <name>" labels
//      (shares with downloads off have no "Download Asset" buttons).
//
// What it reads is what the page itself loaded into its own store (__APOLLO_CLIENT__): each version's comment count, and
// each comment's author, text, timecode, posting time, replies and done flag. It only clicks asset cards and changes the
// URL to open a version; it never types, comments, reacts, resolves, approves or downloads anything.
(function () {
  const S0 = window.__fioSweep;
  if (S0 && S0.status === 'running') return 'already running: ' + S0.idx + '/' + S0.queue.length;
  const S = window.__fioSweep = { queue: (window.__FIO_QUEUE || []).slice(), idx: 0, results: [], log: [], status: 'running',
    started: new Date().toISOString(), current: null };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const waitFor = async (fn, t) => { const s = Date.now(); while (Date.now() - s < t) { try { const v = fn(); if (v) return v; } catch (e) {} await sleep(250); } return null; };
  const log = m => { S.log.push(new Date().toISOString().slice(11, 19) + ' ' + m); if (S.log.length > 300) S.log.splice(0, 100); };
  const F = () => document.getElementById('__fioFrame');
  function frame() {
    let f = F();
    // sandboxed without allow-top-navigation: a share page can never navigate the page that runs this sweep (on 2026-11-21
    // the top page was navigated away after share 88 and every unexported result was lost)
    if (!f) { f = document.createElement('iframe'); f.id = '__fioFrame'; f.setAttribute('sandbox', 'allow-scripts allow-same-origin allow-forms allow-popups'); document.body.appendChild(f); }
    f.style.cssText = 'position:fixed;left:0;top:0;width:1400px;height:1400px;z-index:2147483647;background:#111;border:0';
    return f;
  }
  const W = () => F().contentWindow, D = () => F().contentDocument;
  const store = () => { const c = W().__APOLLO_CLIENT__ && W().__APOLLO_CLIENT__.cache; if (!c) return {}; return (c.data && c.data.data) || c.extract(); };
  const push = url => W().next.router.push(url);
  const path = () => W().location.pathname;
  const viewId = () => { const m = path().match(/\/view\/([0-9a-f-]{36})/); return m ? m[1] : null; };
  const labelEls = () => [...D().querySelectorAll('[aria-label^="Select asset "],[aria-label^="Select folder "]')];
  const labels = () => labelEls().map(e => e.getAttribute('aria-label').replace(/^Select (asset|folder) /, ''));
  // a card's name is drawn shortened (middle ellipsis), so cards are found by their "Select asset <name>" checkbox and
  // opened by clicking the card's thumbnail (2026-11-21)
  const cardOf = L => { let c = L.closest('[role="link"]'); if (c) return c; c = L; for (let i = 0; i < 8 && c && !c.querySelector('img'); i++) c = c.parentElement; return c; };
  const nameEls = name => labelEls().filter(L => L.getAttribute('aria-label').replace(/^Select (asset|folder) /, '') === name).map(L => { const c = cardOf(L); return (c && c.querySelector('img')) || c; }).filter(Boolean);
  const scroller = () => [...D().querySelectorAll('main *')].find(e => e.scrollHeight > e.clientHeight + 40 && /auto|scroll/.test(W().getComputedStyle(e).overflowY));
  const ownerName = (st, ref) => { if (!ref) return ''; const o = st[ref.__ref] || ref; return o.name || o.displayName || o.__typename || ''; };

  async function allNames() {  // the grid may only draw what is on screen: scroll through it once
    const names = [], add = () => labels().forEach(n => { if (!names.includes(n)) names.push(n); });
    add(); const sc = scroller();
    if (sc) { for (let k = 0; k < 25 && sc.scrollTop + sc.clientHeight < sc.scrollHeight - 5; k++) { sc.scrollTop += sc.clientHeight * 0.8; await sleep(450); add(); } sc.scrollTop = 0; await sleep(400); }
    return names;
  }
  async function findCard(name, k) {
    let el = nameEls(name)[k]; if (el) return el;
    const sc = scroller(); if (!sc) return null;
    sc.scrollTop = 0; await sleep(300);
    for (let i = 0; i < 25; i++) { el = nameEls(name)[k]; if (el) return el; if (sc.scrollTop + sc.clientHeight >= sc.scrollHeight - 5) break; sc.scrollTop += sc.clientHeight * 0.8; await sleep(400); }
    return nameEls(name)[k] || null;
  }
  function versionsOf(st, id) {
    const a = st['Asset:' + id]; if (!a) return null;
    if (a.versions && a.versions.length) {
      const vs = a.versions.map(r => st[r.__ref]).filter(Boolean);
      if (vs.length < a.versions.length || vs.some(v => v.commentCount === undefined)) return null;
      return { stack: id, name: a.name, versions: vs.map(v => ({ id: v.id, vn: v.versionNumber, name: v.name, cc: v.commentCount })) };
    }
    if (a.commentCount === undefined) return null;
    return { stack: null, name: a.name, versions: [{ id: a.id, vn: a.versionNumber || 1, name: a.name, cc: a.commentCount }] };
  }
  function commentsFor(st, vid) { const out = []; for (const k in st) { if (k.indexOf('Comment:') !== 0) continue; const c = st[k]; if (c && c.assetId === vid) out.push(c); } return out; }
  // 2026-11-25: Frame.io loads only the first ~10 comments until the comment list is scrolled (CR-019 H3: 19 comments,
  // the readers saw 10; found by the peeak. session). When the store holds fewer than the version's count, scroll the
  // comment list a step and wait again, so later pages load too; "read" still says how many came in.
  function commentScroller() {
    try {
      const panel = D().querySelector('[role="tabpanel"]') || D().querySelector('main');
      return [...panel.querySelectorAll('*')].find(e => e.scrollHeight > e.clientHeight + 20 && /auto|scroll/.test(W().getComputedStyle(e).overflowY)) || null;
    } catch (e) { return null; }
  }
  async function waitComments(vid, cc) {
    let last = -1, since = Date.now(); const s = Date.now();
    while (Date.now() - s < 30000) {
      const n = commentsFor(store(), vid).length;
      if (cc && n >= cc) { const sc = commentScroller(); if (sc) sc.scrollTop = 0; return n; }
      if (n !== last) { last = n; since = Date.now(); }
      else if (n > 0 && Date.now() - since > 1800) {
        const sc = commentScroller();
        if (cc && n < cc && sc && sc.scrollTop + sc.clientHeight < sc.scrollHeight - 5) {
          sc.scrollTop += Math.max(150, sc.clientHeight * 0.8); since = Date.now();   // more to load: next page
        } else return n;
      }
      await sleep(300);
    }
    return last;
  }
  async function readAsset(sid, res) {
    const id = viewId(); if (!id) return 'no view id';
    const info = await waitFor(() => versionsOf(store(), id), 15000);
    if (!info) { res.items.push({ id, name: D().title.replace(/ - .*$/, ''), err: 'versions not loaded' }); return 'versions not loaded'; }
    const head = info.versions.reduce((a, b) => ((b.vn || 0) > (a.vn || 0) ? b : a), info.versions[0]);
    const got = {};
    for (const v of info.versions.filter(v => v.cc > 0)) {
      if (v.id !== head.id || W().location.search.includes('version=')) { push('/share/' + sid + '/view/' + id + '?version=' + v.id); await sleep(800); }
      got[v.id] = await waitComments(v.id, v.cc);
    }
    const st = store(), comments = [];
    for (const v of info.versions) for (const c of commentsFor(st, v.id)) {
      comments.push({ id: c.id, a: c.assetId, n: c.number, t: c.text, ts: c.timestampMicroseconds, du: c.duration, at: c.insertedAt,
        ed: c.editedAt, done: c.completed, p: c.parentId, o: ownerName(st, c.owner), oid: c.owner && c.owner.__ref ? c.owner.__ref.split(':')[1] : null,
        dr: !!c.annotation, att: (c.attachments || []).length, rp: (c.replies || []).length });
    }
    res.items.push({ id, stack: info.stack, name: info.name, versions: info.versions, read: got });
    res.comments.push(...comments);
    return 'ok ' + comments.length;
  }
  async function backToGrid(p) { push(p); await waitFor(() => !viewId() && labels().length, 15000); await sleep(500); }
  async function walkGrid(sid, p, res, depth) {
    const names = await allNames(), st0 = store(), seen = {};
    const isFolder = n => { for (const k in st0) { const a = st0[k]; if (a && a.name === n && /Folder/.test(a.__typename || '')) return a.id; } return null; };
    const folders = [];
    for (const name of names) {
      seen[name] = (seen[name] || 0) + 1; const k = seen[name] - 1;
      const fid = isFolder(name); if (fid) { folders.push({ id: fid, name }); continue; }
      if (viewId()) await backToGrid(p);
      const el = await findCard(name, k);
      if (!el) { res.items.push({ name, err: 'card not found' }); continue; }
      el.click();
      if (!await waitFor(() => viewId(), 12000)) { res.items.push({ name, err: 'viewer did not open' }); continue; }
      try { log(sid.slice(0, 8) + ' ' + name.slice(0, 40) + ': ' + await readAsset(sid, res)); } catch (e) { res.items.push({ name, err: String(e) }); }
    }
    if (viewId()) await backToGrid(p);
    if (depth < 3) for (const f of folders) {
      if (res.folders.includes(f.id)) continue; res.folders.push(f.id);
      const el = await findCard(f.name, 0); if (!el) { res.items.push({ name: f.name, err: 'folder card not found' }); continue; }
      el.click(); await waitFor(() => path() !== p, 12000); await sleep(1500);
      const sub = path();
      if (sub !== p) { await waitFor(() => labels().length, 12000); await walkGrid(sid, sub, res, depth + 1); push(p); await waitFor(() => path() === p && labels().length, 12000); await sleep(800); }
    }
  }
  async function sweepShare(q) {
    // a queue item is {s: share id, j: job} or a bare f.io code (string): the frame follows f.io's redirect to the share
    if (typeof q === 'string') q = { s: null, j: q, code: q };
    let sid = q.s; const t0 = Date.now();
    const res = { s: sid, j: q.j, code: q.code || null, name: null, items: [], comments: [], folders: [], err: null, at: new Date().toISOString() };
    S.current = q.j;
    // a fresh frame every 25 shares: the tab ran out of memory after about 90-130 shares in one frame (2026-11-21)
    if (S.idx && S.idx % 25 === 0 && F()) { F().remove(); await sleep(1500); }
    const f = frame(); f.src = 'about:blank'; await sleep(200); f.src = q.code ? 'https://f.io/' + q.code : '/share/' + sid + '/';
    const ok = await waitFor(() => {
      let p = ''; try { p = path(); } catch (e) { return null; }  // still on f.io (another site) while it redirects
      if (!sid) { const m = p.match(/^\/share\/([0-9a-f-]{36})/); if (!m) return null; sid = m[1]; res.s = sid; }
      const d = D(); if (!d || d.readyState !== 'complete' || !path().startsWith('/share/' + sid)) return null;
      const sh = store()['Share:' + sid];
      if (sh && labels().length && !viewId()) return 'grid';
      if (viewId() && Date.now() - t0 > 6000) return 'viewer';
      const tx = (d.body && d.body.innerText || '').slice(0, 3000);
      if (Date.now() - t0 > 9000 && !sh && /expired|no longer|doesn.t exist|not found|access denied|request access|passphrase|password/i.test(tx)) return 'error';
      if (sh && Date.now() - t0 > 15000 && /\b0 Assets\b|No assets|is empty/i.test(tx)) return 'empty';
      return null;
    }, 40000);
    let st = {}, txt = ''; try { st = store(); txt = ((D() && D().body && D().body.innerText) || ''); } catch (e) { txt = '(still on f.io: ' + e + ')'; }
    const sh = sid ? st['Share:' + sid] : null;
    res.name = sh ? sh.name : null; res.commenting = sh ? sh.commentingEnabled : null; res.by = sh ? ownerName(st, sh.creator) : null;
    if (!ok) res.err = 'did not load: ' + txt.replace(/\s+/g, ' ').slice(0, 120);
    else if (ok === 'error') res.err = 'share unavailable: ' + (D().body.innerText || '').replace(/\s+/g, ' ').slice(0, 160);
    else if (ok === 'empty') res.err = 'empty share';
    else if (ok === 'viewer') { try { await readAsset(sid, res); } catch (e) { res.err = String(e); } }
    else { await sleep(1000); try { await walkGrid(sid, path(), res, 0); } catch (e) { res.err = String(e); } }
    res.ms = Date.now() - t0;
    S.results.push(res);
    try { localStorage.setItem('fioSweep:' + (res.s || res.code || res.j), JSON.stringify(res)); } catch (e) {}  // survives a reload
    log('DONE ' + q.j + ' items ' + res.items.length + ' comments ' + res.comments.length + (res.err ? ' ERR ' + res.err.slice(0, 80) : '') + ' ' + Math.round(res.ms / 1000) + 's');
  }
  S.progress = () => ({ status: S.status, idx: S.idx, total: S.queue.length, current: S.current, results: S.results.length,
    comments: S.results.reduce((n, r) => n + r.comments.length, 0), errors: S.results.filter(r => r.err).length,
    itemErrors: S.results.reduce((n, r) => n + r.items.filter(i => i.err).length, 0), started: S.started, finished: S.finished || null, last: S.log.slice(-3) });
  S.exportPart = (from, to) => { const part = S.results.slice(from || 0, to || S.results.length); const body = JSON.stringify({ from: from || 0, to: (from || 0) + part.length, part }); return body + ' '.repeat(Math.max(0, 110000 - body.length)); };
  S.stop = () => { S.stopRequested = true; return 'stopping after the current share'; };
  // after a reload: S.restore() puts every saved result back in S.results (export them, then S.clearSaved())
  S.restore = () => { let n = 0; const have = new Set(S.results.map(r => r.s || r.code || r.j));
    for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); if (!k || k.indexOf('fioSweep:') !== 0) continue;
      try { const r = JSON.parse(localStorage.getItem(k)); const id = r.s || r.code || r.j; if (!have.has(id)) { S.results.push(r); have.add(id); n++; } } catch (e) {} }
    return 'restored ' + n; };
  S.clearSaved = () => { const ks = []; for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); if (k && k.indexOf('fioSweep:') === 0) ks.push(k); }
    ks.forEach(k => localStorage.removeItem(k)); return 'cleared ' + ks.length; };
  (async () => {
    for (; S.idx < S.queue.length; S.idx++) {
      if (S.stopRequested) { S.status = 'stopped'; return; }
      const qq = S.queue[S.idx];
      try { await sweepShare(qq); } catch (e) { S.results.push({ s: qq.s || null, j: qq.j || qq, code: typeof qq === 'string' ? qq : null, items: [], comments: [], err: 'crash: ' + e }); }
      await sleep(600);
    }
    S.status = 'done'; S.finished = new Date().toISOString(); S.current = null;
    try { F().src = 'about:blank'; } catch (e) {}
  })();
  return 'started ' + S.queue.length + ' shares';
})()
