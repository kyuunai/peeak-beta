// ---------- the Frame.io tab (user, 2026-11-20: "add a frame.io comments tab on the notes tab so that we can view it inside of
// the editor, no need to open frame.io"): the reviewer's comments by upload, who said what and when, which clips the moment
// lands on, and one click to make it your note (so it goes to Claude with Send to Claude) or to dismiss it ----------
const FIO = { filter: "open", newest: false, auto: null, autoAt: 0 };
const job_of = name => { const m = /(C-\d+|CR-\d+)/.exec(name || ""); return m ? `${m[1]} ${verLabel(name)}` : (name || ""); };
function loadFioAuto(force) {   // the auto-fix switch's state, read at most every 15 s while the tab is open
  if (!force && Date.now() - FIO.autoAt < 15000) return;
  FIO.autoAt = Date.now();
  api("/api/frameio/autofix").then(a => { const was = JSON.stringify(FIO.auto); FIO.auto = a; if (listMode === "frameio" && JSON.stringify(a) !== was) drawList(); }).catch(() => {});
}
const fioVer = up => { const m = /(?:^|[^A-Za-z0-9])[vV](\d+)(?![0-9])/.exec(up || ""); return m ? +m[1] : 1; };
// Frame.io's version stacks (CR-051, 2026-11-28): the reader names older versions "<file> [Vn]" and the current file has no
// mark, so it is one newer than its stack's highest [Vn] (names without case); it counted as round 1 before
const fioRounds = ups => {
  const top = {}, lab = u => /^(.*) \[V(\d+)\]$/.exec(u || "");
  ups.forEach(u => { const m = lab(u); if (m) top[m[1].toLowerCase()] = Math.max(top[m[1].toLowerCase()] || 0, +m[2]); });
  return u => { const m = lab(u); return m ? +m[2] : top[(u || "").toLowerCase()] ? top[(u || "").toLowerCase()] + 1 : fioVer(u); };
};
const initials = s => (s || "F").trim().split(/\s+/).map(w => w[0]).slice(0, 2).join("").toUpperCase();
function landsOn(m) {   // which clips and caption the comment's moment falls on, in this version
  if (m.timeline !== tl) return `On ${m.timeline}: click to go there and see which clips`;
  const at = CLIPS.filter(c => c.it.a <= m.frame && m.frame < c.it.b);
  if (!at.length) return "After the end of this timeline (this version may be shorter)";
  const order = r => /A-ROLL/.test(r) ? 0 : /HOOK/.test(r) ? 1 : /CAPTION/.test(r) ? 2 : /B-ROLL/.test(r) ? 3 : 4;
  return at.sort((a, b) => order(a.row) - order(b.row)).slice(0, 4)
    .map(c => c.type === "text" ? `${c.row} “${(c.it.label || "").replace(/\n/g, " ").slice(0, 36)}”` : `${c.row} ${c.index}`).join(" · ");
}
function drawFrameio() {
  loadFioAuto();
  const all = MK.filter(m => m.src === "frameio");
  const rv = fioRounds(all.map(m => m.upload));
  const top = Math.max(1, ...all.map(m => rv(m.upload)));
  const list = all.filter(m => (FIO.filter === "all" || !m.decision) && (!FIO.newest || rv(m.upload) === top));
  // rounds (user, 2026-11-26: "show brackets for the very first comments then to the latest ones"): one bracket per review
  // round, the version the comment was left on; the first round on top, the latest last; inside, by hook, then by time.
  // A round folds once nothing in it is left to decide (your own open or closed choice is kept while you work).
  const rounds = {};
  list.forEach(m => (rounds[rv(m.upload)] = rounds[rv(m.upload)] || []).push(m));
  const keys = Object.keys(rounds).map(Number).sort((a, b) => a - b);
  const allV = [...new Set(all.map(m => rv(m.upload)))].sort((a, b) => a - b);   // Round N counts every round, shown or not
  const hookOf = m => +((/[_ ](?:v\d+_)?h(\d+)(?:\.\w+)?(?: \[V\d+\])?$/i.exec(m.upload || "") || [])[1] || (/^H(\d+)/i.exec(m.timeline || "") || [])[1] || 99);
  FIO.open = FIO.open || {};
  const pv = projName ? fioVer(projName) : 1;
  // the auto-fix switch (user, 2026-11-20: "an auto fix feature when a frame.io comment comes in"): off until switched on
  const A = FIO.auto || {}, last = (A.log || []).slice(-3).reverse();
  // one line (player redesign 2026-11-26): what it does and the last comments it handed over are in its tooltip
  const tip = (A.on ? `On since ${(A.since || "").slice(5, 16)}. A new Frame.io comment goes straight to Claude: it studies it, fixes it in the same project, runs QA and replies, with a ping when it's done.`
    : "When on, every new Frame.io comment goes straight to Claude to fix, with a ping when it's done. Comments already here stay yours to decide.")
    + (last.length ? "\n\nLast handed over:\n" + last.map(l => `${(l.at || "").slice(11, 16)} · ${job_of(l.project)} ${l.timeline || ""} ${l.tc || ""}: ${l.text}`).join("\n") : "");
  const bar = `<div class="fauto${A.on ? " on" : ""}" title="${esc(tip)}"><div class="row" style="margin:0"><b>⚡ Auto-fix new comments</b><span class="grow"></span>
      <button class="btn ${A.on ? "on" : ""}" id="fauto">${A.on ? "On" : "Off"}</button></div>
    <div class="muted fautod">${A.on ? `On since ${esc((A.since || "").slice(5, 16))}. A new Frame.io comment goes straight to Claude: it studies the comment and the frame until it's clear, fixes it in the same project (no new version), runs QA and replies. You get a ping when it's done.`
      : "When on, every new Frame.io comment goes straight to Claude to fix (study it, fix it in the same project, QA), with a ping when it's done. Comments already here stay yours to decide."}</div>
    ${last.length ? `<div class="fautol">${last.map(l => `<div>${esc((l.at || "").slice(11, 16))} · ${esc(job_of(l.project))} ${esc(l.timeline || "")} ${esc(l.tc || "")}: ${esc(l.text)}</div>`).join("")}</div>` : ""}</div>`;
  $("#list").innerHTML = bar + keys.map(v0 => {
    const ms = rounds[v0].sort((a, b) => hookOf(a) - hookOf(b) || a.frame - b.frame), n = allV.indexOf(v0) + 1;
    const open = FIO.open[v0] ?? (v0 === top || ms.some(m => !m.decision));
    const files = [...new Set(ms.map(m => m.upload).filter(Boolean))].join("\n");
    return `<details class="fgrp fround" data-v="${v0}"${open ? " open" : ""}><summary class="fgh"><b>Round ${n}</b><span class="fv${v0 === top ? " new" : ""}" title="${esc(files)}">v${v0}${v0 === top ? " · latest" : ""}</span>
        <span class="muted">${ms.length} comment${ms.length === 1 ? "" : "s"}${n === 1 && allV.length > 1 ? " · the first" : ""}</span><span class="grow"></span>${ms[0].link ? `<a class="hlink" href="${esc(safeUrl(ms[0].link))}" target="_blank" title="Open this share on Frame.io">↗</a>` : ""}<span class="fchev" aria-hidden="true">▾</span></summary>
      ${ms.map(m => { const d = m.decision, dn = d ? (d.decision === "send" ? "sent" : "dismissed") : "";
        return `<div class="mk fio ${d ? "decided" : ""} ${selMk === m.key ? "sel" : ""}" data-k="${esc(m.key)}">
          <div class="fhead"><span class="fav">${esc(initials(m.title))}</span><b>${esc(m.title || "Frame.io")}</b><span class="t">${esc(m.tc || "")}${m.tc_end ? " → " + esc(m.tc_end) : ""}</span><span class="pill">${esc(m.timeline)}</span>
            <span class="grow"></span>${d ? `<span class="pill ${dn}">${dn === "sent" ? (d.reason === "Frame.io auto-fix" ? "auto-fix: with Claude" : "in your notes") : "dismissed"}</span>` : ""}</div>
          <div class="body">${esc(m.text)}</div>
          <div class="fland" title="The clips and caption at this moment">⌖ ${esc(landsOn(m))}</div>
          ${v0 !== pv ? `<div class="fix">Left on v${v0}; you're looking at v${pv}, so the exact moment may have moved.</div>` : ""}
          <div class="acts">${d ? '<button class="btn" data-a="undo">Undo</button>' : '<button class="btn primary" data-a="note">＋ Add to my notes</button><button class="btn" data-a="dismiss">Dismiss</button>'}</div>
        </div>`; }).join("")}</details>`;
  }).join("") + (keys.length ? "" : `<div class="muted" style="padding:14px">${all.length ? "Nothing left to decide here: every Frame.io comment is in your notes or dismissed. (All shows them.)" : "No Frame.io comments on this job yet. They come in with Claude's Frame.io check."}</div>`);
  $("#list").querySelectorAll("details.fround").forEach(d => d.ontoggle = () => { FIO.open[d.dataset.v] = d.open; });
  $("#fauto").onclick = () => {   // turning it on asks first: from then on Claude edits on its own when a comment comes in
    const set = async on => { try { FIO.auto = await api("/api/frameio/autofix", { on }); } catch (e) { return toast("Couldn't switch it: " + e.message, 4000); }
      toast(on ? "Frame.io auto-fix is on: new comments go straight to Claude" : "Frame.io auto-fix is off", 2600); drawList(); };
    if (A.on) return set(false);
    ask("Turn on Frame.io auto-fix?", `<div>From now on, every <b>new</b> Frame.io comment on a job you have in peeak. goes straight to Claude (peeak.'s engine, or the job's own Claude tab). Claude will:</div>
      <ol class="hsteps"><li>study the comment and the frame until it's clear what the reviewer wants;</li><li>fix it in the same CapCut project, in place (no new version);</li>
      <li>run QA (the strategist and the quality checker), and reply on the note.</li></ol>
      <div class="muted hsub">Comments already here aren't touched. peeak. pings you when a fix is done. Switch it off any time.</div>`, "Turn on", () => set(true));
  };
  $("#list").querySelectorAll(".mk.fio").forEach(e => e.onclick = async ev => {
    const m = MK.find(x => x.key === e.dataset.k), a = ev.target.dataset.a;
    if (!m) return;
    if (a === "note") {   // the comment becomes ONE note at that moment (the server makes it, range and all); Send to Claude takes it with the rest
      try { await api("/api/decide", { project: projName, key: m.key, decision: "send", reason: "", marker: m }); }
      catch (err) { return toast("Couldn't add it: " + (err.message || err), 4000); }
      toast("In your notes now. Press Send to Claude when the round is ready.", 2800); return refresh();
    }
    if (a === "dismiss") { try { await api("/api/decide", { project: projName, key: m.key, decision: "dismiss", reason: "", marker: m }); } catch (err) { return toast("Couldn't dismiss it: " + err.message, 4000); } return refresh(); }
    if (a === "undo") { try { await api("/api/decide", { project: projName, key: m.key, decision: "undo" }); } catch (err) { return toast("Couldn't undo it: " + err.message, 4000); } return refresh(); }
    openMarker(m, true);   // go to the moment, pick the clip under it, light its line on the tracks
  });
}
// ---------- strategists (user, 2026-11-21, relayed by the BETA-01 session: show each strategist's usual Frame.io asks inside
// peeak., so a revision can see them coming). PEEAK\strategists.json is written by tools\strategist_notes.py report (BETA 0.05
// PR-REVISION-04) after every sweep of the Frame.io shares, from every editor's jobs. peeak. only reads it (/api/strategists),
// again whenever it changes, and never changes it. The player's Strategist tab: a card for each of this job's strategists (their
// top asks, the pre-check list, their own words). The start screen's Strategists tab: everyone, with a search box. ----------
const STR = { data: null, mt: null, at: 0, err: null, v: 0, q: "", open: {}, max: 100, html: "" };
let strLoading = null;
function loadStr(force) {   // at most every 60 s, or now when asked; the server answers "same" while the file hasn't changed
  if (!force && STR.at && Date.now() - STR.at < 60000) return Promise.resolve(STR.data);
  if (strLoading) return strLoading;
  strLoading = api("/api/strategists" + (STR.mt ? "?since=" + encodeURIComponent(STR.mt) : "")).then(r => {
    const err = !r.ok ? r.error : r.stale ? "The notes are being rewritten right now: this is the last full copy." : null;
    if (!r.ok && r.missing && STR.data) { STR.data = null; STR.mt = null; STR.v++; }
    if (r.ok && !r.same && r.data) { STR.data = r.data; STR.mt = r.mtime; STR.max = strMax(r.data); STR.v++; }
    if (err !== STR.err) { STR.err = err; STR.v++; }
    return STR.data;
  }).catch(e => {   // a server from before 1.0.2 has no /api/strategists: say how to switch it on
    const err = /^(404|not found)$/i.test(String(e.message || e)) ? "This needs peeak.'s new server: right-click peeak.'s tray icon › Restart server (or quit peeak. and open it again)."
      : "Couldn't read the strategist notes: " + (e.message || e);
    if (STR.err !== err) { STR.err = err; STR.v++; } return STR.data; })
    .finally(() => { STR.at = Date.now(); strLoading = null; });
  return strLoading;
}
function strMax(D) {   // one scale for every bar: the biggest share anyone has is a full bar
  let m = 1;
  (D.profiles || []).forEach(p => (p.themes || []).forEach(t => { if (+t.share > m) m = +t.share; }));
  return m;
}
// themes that are tagged but aren't asks: the Strategists tab keeps their bars, a card's "usually asks" skips them. The file's
// own list wins (not_asks, 2026-11-21: other, praise, ack, repeat = a "here too" note, brief_change = their own brief change)
const STR_NOT_ASKS = ["other", "praise", "ack", "repeat", "brief_change"];
const strAsks = (p, n) => { const no = STR.data && Array.isArray(STR.data.not_asks) ? STR.data.not_asks : STR_NOT_ASKS;
  return (p.themes || []).filter(t => !no.includes(t.id)).slice(0, n); };
const strNotes = p => (p.recent || []).concat(...(p.themes || []).map(t => t.examples || []));
const strDay = s => { if (!s) return ""; const d = new Date(String(s).slice(0, 10) + "T12:00:00"); return isNaN(d) ? String(s) : d.toLocaleDateString(undefined, { day: "numeric", month: "short" }); };
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
function strHl(s, q) {   // text with the search words marked (escaped piece by piece, so a mark never splits an entity)
  s = String(s ?? "");
  if (!q) return esc(s);
  const re = new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi");
  let out = "", i = 0;
  for (const m of s.matchAll(re)) { out += esc(s.slice(i, m.index)) + "<mark>" + esc(m[0]) + "</mark>"; i = m.index + m[0].length; }
  return out + esc(s.slice(i));
}
function strKey(name) {   // this job in the notes: the start of its name ("Batch 41_CR-019 Creator I v3" -> "Batch 41_CR-019"), else its code
  const J = (STR.data && STR.data.jobs) || {}, n = name || "";
  const pre = Object.keys(J).filter(k => k && n.startsWith(k) && !/\d/.test(n.charAt(k.length))).sort((a, b) => b.length - a.length)[0];
  if (pre) return pre;
  // by its code, but never another batch's job of the same code (CR-007 is Batch 35's and Batch 47's, 2026-11-21)
  const c = codeOf(n), batch = s => ((/^(.*?)[\s_]*[A-Z]{1,3}-\d{2,4}(?!\d)/.exec(s || "") || [])[1] || "").trim().toLowerCase(), b = batch(n);
  const num = k => +((/(\d+)/.exec(batch(k)) || [])[1] || 0);   // with no batch to go by, the newest batch of that code
  return c ? Object.keys(J).filter(k => codeOf(k) === c && (!b || !batch(k) || batch(k) === b)).sort((x, y) => num(y) - num(x))[0] || null : null;
}
let strJobsAsked = false;
function strFromTitle(code, P, name) {   // a job not in the notes yet (no Frame.io upload so far): its strategist from its Notion name, whose last
  // part is the strategist ("…_Creator H_the editor_a strategist"; it matched all 17 jobs both sources know, 2026-11-21)
  const jobs = (HOME.list && HOME.list.jobs) || [];
  if (!jobs.length && !strJobsAsked) { strJobsAsked = true; api("/api/jobs/list").then(r => { if (!HOME.list) HOME.list = r; STR.html = ""; if (listMode === "strat") paintStrat(); }).catch(() => {}); }
  const j = jobs.find(x => x.code === code && jkPick([name || code], x.code, x.title).length), last = j ? String(j.title || "").replace(/[_\s]+$/, "").split("_").pop().trim() : "";
  const known = new Set(P.map(p => p.name).concat(...Object.values(STR.data.jobs || {}).map(x => String(x.strategists || "").split(/\s*,\s*/))).filter(Boolean));
  return last && known.has(last) ? { name: last, ai: !!j.ai } : null;
}
function strCards(name) {   // whose cards this job gets: its strategists; a job with none (Creator Program) gets its reviewers
  const D = STR.data, P = (D && D.profiles) || [], key = strKey(name), job = key ? D.jobs[key] : null;
  const prof = n => P.find(p => String(p.name || "").toLowerCase() === n.toLowerCase());
  if (!job) { const c = codeOf(name || ""), t = D && c ? strFromTitle(c, P, name) : null;
    return t ? { key: c, job: { strategists: t.name, ai: t.ai }, fromTitle: true, list: [{ name: t.name, p: prof(t.name) }] } : { key: null, list: [] }; }
  const names = String(job.strategists || "").split(/\s*,\s*/).filter(Boolean);
  if (names.length) return { key, job, list: names.map(n => ({ name: n, p: prof(n) })) };
  // no strategist: the reviewers who commented on it, most first (jobs[key].commenters, added to the file 2026-11-21), else
  // the ones whose kept notes are on it, else every Creator Program reviewer
  const said = [];
  (Array.isArray(job.commenters) ? job.commenters : []).forEach(([a, n]) => { const p = prof(String(a || "")); if (p && !said.some(x => x.p === p)) said.push({ p, n: +n || 0 }); });
  const onJob = said.length ? said.map(x => x.p) : P.filter(p => strNotes(p).some(e => e.job === key));
  return { key, job, none: true, onJob: onJob.length > 0, list: (onJob.length ? onJob : P.filter(p => /reviewer/i.test(p.kind || "")))
    .map(p => ({ name: p.name, p, here: (said.find(x => x.p === p) || {}).n })) };
}
function strBar(t, of, q) {   // one ask: its words, a bar on the shared scale, its share of the strategist's notes
  const w = Math.min(100, Math.max(2, Math.round(+t.share / (STR.max || 100) * 100)));
  return `<div class="sbar" title="${esc(`${t.count} of their ${of} notes`)}"><span>${strHl(t.label, q)}</span><i><b style="width:${w}%"></b></i><em>${esc(t.share)}%</em></div>`;
}
function strNote(e, q) {   // a note in their own words: where (job, hook, version, time), when, and who posted it
  const meta = [codeOf(e.job || "") || e.job, e.hook, e.v ? "v" + e.v : "", e.tc, strDay(e.at), e.by ? "by " + e.by : ""].filter(Boolean).join(" · ");
  return `<div class="squote"><q>${strHl(e.text, q)}</q><div class="sqm" title="${esc(e.job || "")}">${strHl(meta, q)}${e.ai ? ' <span class="pill sai">AI</span>' : ""}</div></div>`;
}
function strPick(p, ai, n) {   // a quote or two from their top asks (an AI job's when this job is one), else their latest notes
  const out = [];
  for (const t of strAsks(p, 8)) {
    const ex = t.examples || [], e = ex.find(x => !!x.ai === ai) || ex[0];
    if (e && !out.some(x => x.text === e.text)) out.push(e);
    if (out.length >= n) return out;
  }
  for (const e of p.recent || []) { if (out.length >= n) break; if (!out.some(x => x.text === e.text)) out.push(e); }
  return out;
}
const STR_TICKS = "peeak.prechecks";   // the pre-check ticks, per version (each version is a new cut), the last 40 versions
function strTicks() { try { return JSON.parse(localStorage.getItem(STR_TICKS) || "{}")[projName] || {}; } catch (e) { return {}; } }
function strTick(id, on) {
  let all = {}; try { all = JSON.parse(localStorage.getItem(STR_TICKS) || "{}"); } catch (e) {}
  const m = all[projName] = all[projName] || {};
  if (on) m[id] = Date.now(); else delete m[id];
  const keep = Object.entries(all).filter(([, x]) => Object.keys(x).length)
    .sort((a, b) => Math.max(0, ...Object.values(b[1])) - Math.max(0, ...Object.values(a[1]))).slice(0, 40);
  try { localStorage.setItem(STR_TICKS, JSON.stringify(Object.fromEntries(keep))); } catch (e) {}
}
function strRead() {   // how far the read of the Frame.io shares has got
  const s = (STR.data && STR.data.stats) || {};
  return s.shares ? `${s.shares_scanned} of ${s.shares} Frame.io shares read${s.unscanned ? ` (${s.unscanned} to go)` : ""}` : "";
}
function strCard(x, ai) {   // one strategist on this job: what they usually ask, what to check before uploading, their own words
  const p = x.p;
  if (!p) return `<div class="scard"><div class="sch"><b>🎯 ${esc(x.name)}</b><span class="grow"></span><span class="pill">strategist</span></div>
    <div class="ssub muted">No Frame.io notes from ${esc(x.name)} have been read yet: this card fills in as the read of the Frame.io shares goes on.</div></div>`;
  const asks = strAsks(p, 4), ticks = strTicks(), quotes = strPick(p, ai, 2);
  const sub = [x.here ? `${plural(x.here, "note")} on this job` : "", `${plural(p.comments, "note")} on ${plural(p.jobs_with_notes, "job")}`,
    p.jobs_as_strategist ? `strategist on ${p.jobs_as_strategist} jobs` : "", p.first ? `${strDay(p.first)} – ${strDay(p.last)}` : ""].filter(Boolean).join(" · ");
  return `<div class="scard">
    <div class="sch"><b>🎯 ${esc(p.name)}</b><span class="grow"></span><span class="pill">${esc(p.kind || "strategist")}</span></div>
    <div class="ssub muted">${esc(sub)}</div>
    ${asks.length ? `<div class="sh">Usually asks</div>${asks.map(t => strBar(t, p.comments)).join("")}` : ""}
    ${(p.precheck || []).length ? `<div class="sh">Before you upload, check</div>${p.precheck.map(k => { const id = p.name + "|" + k.theme;
      return `<label class="schk"><input type="checkbox" data-chk="${esc(id)}"${ticks[id] ? " checked" : ""}><span>${esc(k.check)}</span><em>${esc(k.share)}%</em></label>`; }).join("")}` : ""}
    ${quotes.length ? `<div class="sh">In their words</div>${quotes.map(e => strNote(e)).join("")}` : ""}
    <button class="slink" data-sall="${esc(p.name)}">All of ${esc(p.name)}'s notes ›</button>
  </div>`;
}
function drawStrat() {   // the player's Strategist tab: what it has now, then again if the file changed
  paintStrat();
  const v0 = STR.v;
  loadStr().then(() => { if (listMode === "strat" && STR.v !== v0) paintStrat(); });
}
function paintStrat() {
  const box = $("#list");
  let html;
  if (!STR.data) html = `<div class="muted" style="padding:12px">${esc(STR.err || "Reading the strategist notes…")}</div>`;
  else {
    const c = strCards(projName), ai = !!(c.job && c.job.ai), D = STR.data, code = codeOf(c.key || projName || "");
    const head = !c.key ? `<div class="shint">${esc(code || "This job")} isn't in the strategist notes yet: the next sweep adds it.</div>`
      : c.fromTitle ? `<div class="shint">${esc(code)} has no Frame.io upload yet, so its strategist comes from its Notion name: ${esc(c.list[0].name)}.</div>`
      : c.none ? `<div class="shint">${esc(code || c.key)} has no strategist (a Creator Program job): its notes are filed under the reviewer who wrote them. ${c.onJob ? "These reviewers left notes on it." : c.list.length ? "These are the Creator Program reviewers." : ""}</div>` : "";
    const cards = c.list.map(x => strCard(x, ai)).join("") || (c.none ? '<div class="muted" style="padding:12px">No Creator Program reviewer\'s notes have been read yet.</div>' : "");
    html = (STR.err ? `<div class="shint">${esc(STR.err)}</div>` : "") + head + cards
      + `<div class="sfoot muted">${esc([strRead(), D.built ? "built " + D.built : "", D.stats && D.stats.comments ? `${D.stats.comments} notes from every editor's jobs` : ""].filter(Boolean).join(" · "))}</div>`;
  }
  html = `<div id="stratbox">${html}</div>`;
  if ($("#stratbox") && STR.html === html) return;   // the list redraws every few seconds: leave the ticks and the scroll alone
  STR.html = html; box.innerHTML = html;
  box.querySelectorAll("[data-chk]").forEach(i => i.onchange = () => { strTick(i.dataset.chk, i.checked); STR.html = ""; });
  box.querySelectorAll("[data-sall]").forEach(b => b.onclick = () => strOpenHome(b.dataset.sall));
}
function strTabTip() {   // the tab's tooltip names who the cards are for
  const b = document.querySelector('.ltabs [data-l="strat"]'); if (!b) return;
  const c = STR.data && projName ? strCards(projName) : null;
  b.title = c && c.list.length ? `${c.none ? "Reviewers" : "Strategist"}: ${c.list.map(x => x.name).join(", ")}. What they usually ask on Frame.io`
    : "What this job's strategist usually asks on Frame.io, from every editor's jobs";
}
function strOpenHome(name) {   // the start screen's Strategists tab, with that strategist open (or everyone)
  if (name) { STR.open[name] = true; STR.q = ""; $("#hstrq").value = ""; }
  showHome(true); accSet("str", true);
  setTimeout(() => {   // the strategist at the top of the list, then the tab at the top of the screen
    const L = $("#hstrlist"), el = name ? L.querySelector(`.sprof[data-n="${CSS.escape(name)}"]`) : null, H = $("#home");
    if (el) L.scrollTop += el.getBoundingClientRect().top - L.getBoundingClientRect().top - 4;
    H.scrollTo({ top: H.scrollTop + $("#haccstr").getBoundingClientRect().top - 12, behavior: "smooth" });
  }, 450);
}
function drawHomeStr() {   // the start screen's Strategists tab: the header's summary always, the list while it's open
  const D = STR.data, open = $("#haccstr").classList.contains("open");
  const s0 = (D && D.stats) || {};
  $("#hstrsum").textContent = D ? `${plural((D.profiles || []).length, "strategist")}${s0.shares ? ` · ${s0.shares_scanned} of ${s0.shares} shares read` : ""}` : STR.err ? "Not read yet" : "";
  if (!open) return;
  const s = (D && D.stats) || {}, q = STR.q.trim();
  $("#hstrmeta").textContent = D ? [D.built ? "Built " + D.built : "", strRead(), s.comments != null ? `${s.comments} notes on ${plural(s.jobs || 0, "job")}` : "",
    s.first ? `${strDay(s.first)} – ${strDay(s.last)}` : "", s.errors ? `${plural(s.errors, "share")} couldn't be read` : "", STR.err || ""].filter(Boolean).join(" · ") : "";
  const list = D ? (D.profiles || []).map(p => strProfile(p, q)).filter(Boolean) : [];
  $("#hstrlist").innerHTML = !D ? `<div class="hempty">${esc(STR.err || "Reading the strategist notes…")}</div>`
    : list.join("") || `<div class="hempty">${q ? `Nothing matches “${esc(q)}”.` : "No strategist notes yet."}</div>`;
  $("#hstrlist").querySelectorAll(".sprof").forEach(d => d.ontoggle = () => { if (!STR.q.trim()) STR.open[d.dataset.n] = d.open; });
}
function strProfile(p, q) {   // one strategist: every ask as a bar (a click shows their words), the pre-check, their latest notes, who posted them
  const has = s => !!q && String(s ?? "").toLowerCase().includes(q.toLowerCase());
  const noteHit = e => has(e.text) || has(e.job) || has(codeOf(e.job || "")) || has(e.hook) || has(e.by) || has(e.tc) || (e.v != null && has("v" + e.v));
  const all = !q || has(p.name) || has(p.kind);
  const themes = (p.themes || []).map(t => { const ex = t.examples || [], hit = ex.filter(noteHit), lab = has(t.label);
    return { t, ex: all || lab ? ex : hit, show: all || lab || hit.length > 0, open: !!q && !all && hit.length > 0 }; });
  const recent = (p.recent || []).filter(e => all || noteHit(e)), by = (p.posted_by || []).filter(([a]) => all || has(a));
  if (!all && !themes.some(x => x.show) && !recent.length && !by.length) return "";
  const sub = [`${plural(p.comments, "note")} on ${plural(p.jobs_with_notes, "job")}`, p.jobs_as_strategist ? `strategist on ${p.jobs_as_strategist} jobs` : "",
    p.ai_jobs_with_notes ? `notes on ${plural(p.ai_jobs_with_notes, "AI job")}` : "", p.first ? `${strDay(p.first)} – ${strDay(p.last)}` : ""].filter(Boolean).join(" · ");
  const shared = by.some(([a]) => a === "Manly Editors") ? ' <span class="muted">(the shared Manly Editors account: a note posted from it is filed under the job\'s strategist on Notion)</span>' : "";
  return `<details class="sprof" data-n="${esc(p.name)}"${q || STR.open[p.name] ? " open" : ""}>
    <summary><b>${strHl(p.name, q)}</b><span class="pill">${strHl(p.kind || "strategist", q)}</span><span class="spn">${esc(plural(p.comments, "note"))}</span>
      <span class="stop">${esc(strAsks(p, 3).map(t => `${t.label.replace(/ \(.*\)$/, "")} ${t.share}%`).join(" · "))}</span><span class="spch">▾</span></summary>
    <div class="sbody">
      <div class="ssub muted">${esc(sub)}</div>
      <div class="sh">What they ask · share of their notes · click one for their words</div>
      ${themes.filter(x => x.show).map(x => `<details class="sth"${x.open ? " open" : ""}><summary>${strBar(x.t, p.comments, q)}</summary>
        <div class="sex">${x.ex.map(e => strNote(e, q)).join("") || '<div class="muted">No example kept for this one.</div>'}</div></details>`).join("")}
      ${all && (p.precheck || []).length ? `<div class="sh">Before you upload, check</div><ul class="spre">${p.precheck.map(k => `<li>${esc(k.check)} <em>${esc(k.share)}%</em></li>`).join("")}</ul>` : ""}
      ${recent.length ? `<div class="sh">Latest notes</div>${recent.map(e => strNote(e, q)).join("")}` : ""}
      ${by.length ? `<div class="sh">Posted from</div><div class="sby">${by.map(([a, n]) => `<span class="pill">${strHl(a, q)} · ${esc(n)}</span>`).join("")}</div><div class="ssub">${shared}</div>` : ""}
    </div></details>`;
}
$("#hstrq").addEventListener("input", e => { STR.q = e.target.value; drawHomeStr(); });
$("#hstrq").addEventListener("keydown", e => { if (e.key === "Escape" && e.target.value) { e.stopPropagation(); e.target.value = ""; STR.q = ""; drawHomeStr(); } });
function goTo(timeline, frame, then) {
  const go = () => { v.pause(); seekFrame(frame); follow(frame); then && then(); };
  if (timeline !== tl) { setTimeline(timeline); v.addEventListener("loadedmetadata", () => setTimeout(go, 60), { once: true }); } else go();
}
function openMarker(m, fromList) {
  selMk = m.key; selNote = null;
  if (!fromList) setListMode("review");
  goTo(m.timeline, m.frame, () => { const c = clipAt(rowForMarker(m), m.frame) || clipAt("A-ROLL", m.frame); if (c) { selClip = c.id; drawClipPanel(); } drawLanes(); });
  drawList(); drawLanes();
  const el = document.querySelector(`.mk[data-k="${CSS.escape(m.key)}"]`); if (el && !fromList) el.scrollIntoView({ block: "center" });
}
function openNote(n) {
  selNote = n.id; selMk = null; if (listMode !== "notes") setListMode("notes");
  goTo(n.timeline, n.frame, () => { const c = n.clip ? CLIPS.find(x => x.row === n.clip.track_name && x.it.a === n.clip.a && x.it.b === n.clip.b) : null; if (c) { selClip = c.id; drawClipPanel(); } drawLanes(); });
  drawList();
}
// ---------- auto-fix: notes you save get worked on without asking ----------
const STATUS = { open: "open", sent: "sent to Claude", queued: "queued", working: "Claude is on it", waiting: "waiting: close CapCut", done: "done" };
function drawAutofix() {
  const a = P.autofix || {}, notes = P.notes;
  const busy = notes.filter(n => n.status === "working" || n.status === "queued"), waiting = notes.filter(n => n.status === "waiting"),
    open = notes.filter(n => n.status === "open"), sent = notes.filter(n => n.status === "sent");
  // Send to Claude (improvement 5, 2026-11-20): notes wait for the button, so a round never changes halfway; Auto-send lets
  // them go by themselves after the last one, as before
  $("#afbtn").classList.toggle("on", !!a.on); $("#aftxt").textContent = a.on ? "⚡ Auto-send on" : "⚡ Auto-send off";
  $("#afdot").className = busy.length ? "busy" : a.listening ? "live" : "";
  $("#afbtn").title = (a.on ? "Auto-send is on: your notes go to Claude by themselves a few seconds after the last one. Click to turn it off (then they wait for Send to Claude)."
    : "Notes wait until you press Send to Claude, so they all go in one round. Click to let them go by themselves after your last note.")
    + (a.listening ? "\nClaude is listening." : a.unattended ? "\nThis chat isn't listening; the scheduled peeak. auto-fix picks sent notes up." : "\nClaude isn't listening right now: say \"check my notes\" in the chat.");
  const sb = $("#sendbtn");
  sb.classList.toggle("show", open.length > 0); sb.textContent = `Send to Claude (${open.length})`;
  const s = $("#afstrip");
  let html = "", cls = "";
  if (busy.length) {
    const p = busy.map(n => n.progress).filter(Boolean).sort((x, y) => String(y.at || "").localeCompare(String(x.at || "")))[0];
    const pct = p && p.of ? Math.round(100 * Math.max(0, Math.min(p.step - 1, p.of)) / p.of) : null;   // steps finished, not the one running
    html = `<b>⚡ Claude is on ${busy.length} note${busy.length > 1 ? "s" : ""}</b><div class="prog">${p && p.of ? `Step ${p.step} of ${p.of}: ${esc(p.text)}` : (p && p.text ? esc(p.text) : "Queued: starting in a moment")}</div>${pct != null ? `<div class="bar"><i style="width:${pct}%"></i></div>` : ""}`;
  } else if (waiting.length) {
    cls = "warn"; html = `<b>⏸ ${waiting.length} note${waiting.length > 1 ? "s" : ""} waiting</b><div class="prog">Close CapCut and Claude carries on by itself.</div>`;
  } else if (sent.length) {
    html = `<b>📨 ${sent.length} note${sent.length > 1 ? "s" : ""} sent</b><div class="prog">${a.listening ? "Claude starts on them in a moment, in one round." : a.unattended ? "This chat isn't listening: the scheduled peeak. auto-fix picks them up within its next run." : "Claude isn't listening right now: say “check my notes” in the chat."}</div>`;
  } else {
    // a finished fix stays here until you press OK or open the new version (improvement 7: it used to vanish after 20 min)
    const recent = notes.filter(n => n.status === "done" && n.status_at && n.reply && ageMin(n.status_at) < 4320 && !(UI.doneSeen || {})[n.id]);
    if (recent.length) {
      cls = "ok";
      const fixedIn = recent.map(n => n.fixed_in).find(Boolean);
      html = `<b>✓ ${recent.length} note${recent.length > 1 ? "s" : ""} fixed${fixedIn ? " in " + esc(verLabel(fixedIn)) : ""}</b>
        <div class="acts"><button class="btn" data-af="ba">⇆ Before / after</button>${fixedIn && fixedIn !== projName && PROJECTS.some(p => p.name === fixedIn) ? `<button class="btn" data-af="open">Open ${esc(verLabel(fixedIn))}</button>` : ""}<button class="btn" data-af="hide">OK</button></div>`;
      s._recent = recent; s._fixedIn = fixedIn;
    } else if (open.length && !a.on) {
      html = `<b>✎ ${open.length} note${open.length > 1 ? "s" : ""} ready</b><div class="prog">Add the rest, then send them together.</div><div class="acts"><button class="btn primary" data-af="send">Send to Claude</button></div>`;
    } else if (a.on && !a.listening && open.length) {
      cls = "warn"; html = `<b>Claude isn't listening</b><div class="prog">${open.length} open note${open.length > 1 ? "s" : ""}: say “check my notes” in the chat.</div>`;
    }
  }
  s.className = "sec" + (html ? " show " + cls : "");
  s.innerHTML = html;
  s.querySelectorAll("[data-af]").forEach(b => b.onclick = () => {
    const k = b.dataset.af, seen = () => { UI.doneSeen = UI.doneSeen || {}; (s._recent || []).forEach(n => UI.doneSeen[n.id] = 1); saveUI(); };
    if (k === "ba") beforeAfter(s._recent[0]);
    else if (k === "open") { seen(); openProject(s._fixedIn); }
    else if (k === "hide") { seen(); drawAutofix(); }
    else if (k === "send") sendNotes();
  });
}
async function sendNotes() {
  if (!P) return;
  let r;
  try { r = await api("/api/notes/send", { project: projName }); } catch (e) { return toast("Not sent: " + e.message, 5000); }
  const n = (r.sent || []).length, a = P.autofix || {};
  toast(n ? `📨 ${n} note${n > 1 ? "s" : ""} sent to Claude${a.listening ? "" : a.unattended ? " · the scheduled auto-fix picks them up" : " · say “check my notes” in the chat"}` : "Nothing to send", 4000);
  await refresh();
}
$("#sendbtn").onclick = sendNotes;
$("#afbtn").onclick = async () => { if (!P) return; P.autofix = await api("/api/autofix", { project: projName, on: !(P.autofix && P.autofix.on) }); drawAutofix(); toast(P.autofix.on ? "Auto-send on: notes go by themselves after your last one" : "Auto-send off: notes wait for Send to Claude", 3000); };