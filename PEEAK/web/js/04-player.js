// ---------- projects ----------
async function loadProjects() {
  PROJECTS = await api("/api/projects");
  if (typeof HOME !== "undefined" && HOME.list && $("#home").classList.contains("show")) homeDraw();   // the jobs' Review buttons need the projects
  SET = await api("/api/settings").catch(() => null);
  const sel = $("#proj");
  // No previews: say so over the empty video and hide what needs one. #left itself stays whole: replacing its HTML (until
  // 2026-12-04) deleted the Tools and palette menus that the page-wide click and key handlers look at, so every click threw.
  if (!PROJECTS.length) { $("#left").classList.add("noproj"); $("#vwA").insertAdjacentHTML("beforeend", '<div id="noprev">No previews yet. Ask Claude to render a CapCut project for review.</div>'); return; }
  fillProj();
  const want = q.get("project");
  sel.value = PROJECTS.some(p => p.name === want) ? want : PROJECTS[0].name;
  api("/api/build").then(b => { if (DBG.build0 == null) DBG.build0 = b.page; }).catch(() => {});
  await loadProject(sel.value, q.get("timeline"));
  const f0 = parseInt(q.get("f"), 10);   // back on the same frame after "Player updated · click to reload"
  if (f0 > 0) { const go = () => setTimeout(() => seekFrame(f0), 60); v.readyState >= 1 ? go() : v.addEventListener("loadedmetadata", go, { once: true }); }
}
function fillProj() {   // the project menu from PROJECTS
  $("#proj").innerHTML = PROJECTS.map(p => `<option value="${esc(p.name)}">${esc(p.name)}${p.open ? ` (${p.open} open)` : ""}</option>`).join("");
}
// Previews arrived after the page opened with none (Review from the menu or Control re-fetched PROJECTS): undo the
// no-previews state once. Safe to call any time: does nothing unless that state is showing and there are projects now.
function leaveNoProj() {
  if (!PROJECTS.length || !$("#left").classList.contains("noproj")) return;
  $("#left").classList.remove("noproj");
  const np = $("#noprev"); if (np) np.remove();
  fillProj();
}
async function loadProject(name, wantTl) {
  leaveNoProj();
  if ($("#proj").value !== name && PROJECTS.some(p => p.name === name)) $("#proj").value = name;
  projName = name;
  dlog("state", `opened ${name}`);
  const got = await api("/api/project?name=" + encodeURIComponent(name));
  if (projName !== name) return;          // switched again while it loaded: the newer open wins
  P = got;
  dlog("state", `${Object.keys(P.timelines).length} timelines · ${P.notes.length} notes · rendered ${P.rendered} · auto-fix ${P.autofix && P.autofix.on ? "on" : "off"}`);
  lastRendered = P.rendered;
  $("#rendered").textContent = "rendered " + shortTime(P.rendered); $("#rendered").title = "rendered " + P.rendered;
  $("#banner").style.display = "none";
  drawAutofix();
  REFS = await api("/api/references?name=" + encodeURIComponent(name)).catch(() => ({ files: [], links: [] }));
  if (projName !== name) return;
  cmpLabels = null;
  lastStatus = Object.fromEntries(P.notes.map(n => [n.id, n.status]));
  buildCmp();
  PB = cmpName && !isRef() ? await api("/api/project?name=" + encodeURIComponent(cmpName)) : null;
  loadMarkers();
  const order = P.order || Object.keys(P.timelines);
  setTimeline(wantTl && P.timelines[wantTl] ? wantTl : (tl && P.timelines[tl] ? tl : order[0]), true);
}
async function loadMarkers() {
  try { MK = (await api("/api/markers?name=" + encodeURIComponent(projName))).markers || []; } catch (e) { MK = []; }
  if (tl) buildIssues();
  drawTabs(); drawList(); drawLanes(); drawClipPanel();
}
function drawTabs() {   // the timelines, as a rail beside the video
  const order = P.order || Object.keys(P.timelines);
  $("#rail").innerHTML = order.map(n => {
    const k = P.notes.filter(x => x.status !== "done" && x.timeline === n).length;
    const r = MK.filter(m => m.timeline === n && !m.decision && (m.level === "FAIL" || m.level === "MUST")).length;
    const tip = `${n} · ${T2(n)}${k ? ` · ${k} open note${k > 1 ? "s" : ""}` : ""}${r ? ` · ${r} must-fix` : ""}`;
    return `<div class="rt ${n === tl ? "on" : ""}" data-t="${esc(n)}" title="${esc(tip)}"><b>${esc(n)}</b><span>${T2(n)}</span>${k ? `<i>${k}</i>` : ""}${r ? `<i class="red">${r}</i>` : ""}</div>`;
  }).join("");
  document.querySelectorAll(".rt").forEach(e => e.onclick = () => setTimeline(e.dataset.t));
  $("#rcount").textContent = MK.filter(m => !m.decision).length || "";
  $("#fcount").textContent = MK.filter(m => m.src === "frameio" && !m.decision).length || "";   // the Frame.io tab: comments still to decide
  if (STR.at) strTabTip(); else loadStr().then(strTabTip);   // the Strategist tab's tooltip names the job's strategist
}
const T2 = n => { const d = P.timelines[n].duration; return `${Math.floor(d / 60)}:${pad(Math.floor(d % 60))}`; };

function setTimeline(n, keepTime) {
  const t0 = keepTime && tl === n ? v.currentTime : 0;
  if (tl !== n) { selClip = null; clipPlay = null; }
  tl = n; rangeIn = rangeOut = null; vw0 = 0; vw1 = T().frames; WV = null; WD = []; CMP = null;
  dlog("state", `timeline ${n} · ${T().frames} frames · ${T().items.length} items`);
  buildClips(); buildIssues();
  v.src = `/media/${encodeURIComponent(projName)}/${encodeURIComponent(T().file)}?r=${encodeURIComponent(T().rendered || "")}`;
  v.addEventListener("loadedmetadata", () => { v.currentTime = t0 || 0.5 / fps(); update(); }, { once: true });
  history.replaceState(null, "", `?project=${encodeURIComponent(projName)}&timeline=${encodeURIComponent(tl)}`);
  drawTabs(); drawList(); drawLanes(); drawClipPanel(); setupCompare();
  const me = tl;
  loadSprite(projName, tl, T().rendered).then(() => { if (me === tl) drawLanes(); });
  api(`/api/wave?name=${encodeURIComponent(projName)}&timeline=${encodeURIComponent(tl)}`).then(r => { if (me === tl) { WV = r.db; drawLanes(); } }).catch(() => {});
  api(`/api/words?name=${encodeURIComponent(projName)}&timeline=${encodeURIComponent(tl)}`).then(r => { if (me === tl) { WD = r.words || []; drawLanes(); update(); } }).catch(() => {});
}

// ---------- compare ----------
function leaveRef() {
  vB.controls = false; vB.muted = true; v.muted = false; hearRef = false; vB.playbackRate = v.playbackRate || 1;
  $("#refbar").style.display = "none"; $("#refnote").style.display = "none"; $("#rscrub").style.display = "none";
}
function setupRef() {
  const id = cmpName.slice(4), f = REFS.files.find(x => String(x.id) === id);
  $("#stage").classList.add("side"); $("#vwB").style.display = "block";
  $("#labA").textContent = projName.replace(/^.*?(v\d+)$/, "$1") + " (this)"; $("#labA").style.display = "inline";
  $("#wipe").style.display = "none"; $("#nomatch").style.display = "none"; $("#labB").style.display = "none";
  $("#vwB").insertBefore(vB, $("#vwB").firstChild); vB.classList.remove("wipe"); vB.style.clipPath = "";
  CMP = null; drawLanes();
  if (!f) {   // the brief's reference is online only
    vB.style.display = "none"; vB.removeAttribute("src"); $("#refbar").style.display = "none"; $("#rscrub").style.display = "none"; $("#cmpmode").style.display = "none";
    const n = $("#refnote"); n.style.display = "flex"; $("#labB2").textContent = "Reference";
    n.innerHTML = `<div>No reference video on this PC for this job yet.<br><br>${REFS.links.map(l => `<a href="${esc(safeUrl(l))}" target="_blank" rel="noopener">${esc(l)}</a>`).join("<br><br>") || "The brief has no reference link."}
      <br><br><span class="muted">Save a copy into<br>${esc(REFS.drop_folder || "the job folder's REFERENCE folder")}<br>and it shows up here.</span></div>`;
    return;
  }
  $("#refnote").style.display = "none";
  vB.style.display = "block"; vB.controls = false; vB.muted = !hearRef; v.muted = hearRef; $("#rscrub").style.display = "block"; $("#cmpmode").style.display = "none";
  vB.src = `/ref/${encodeURIComponent(projName)}/${encodeURIComponent(id)}`;
  $("#labB2").textContent = "Reference · " + f.name;
  $("#refbar").style.display = "flex"; refOffset = 0; refLinked = true; updRefBar();
  vB.addEventListener("loadedmetadata", () => syncB(curFrame()), { once: true });
}
function updRefBar() {
  $("#rlink").classList.toggle("on", refLinked); $("#rlink").textContent = refLinked ? "🔗 Ref linked" : "⛓ Ref free";
  $("#rhear").classList.toggle("on", hearRef); $("#rhear").textContent = hearRef ? "🔊 Hearing ref" : "🔈 Hear ref";
}
$("#rlink").onclick = () => { refLinked = !refLinked; if (refLinked) refOffset = vB.currentTime - v.currentTime; updRefBar(); syncB(curFrame()); };
$("#ralign").onclick = () => { refOffset = vB.currentTime - v.currentTime; refLinked = true; updRefBar(); };
$("#rhear").onclick = () => { hearRef = !hearRef; vB.muted = !hearRef; v.muted = hearRef; updRefBar(); };
vB.addEventListener("seeking", () => { if (isRef() && !refSeekByMe && refLinked) { refLinked = false; updRefBar(); } });   // you scrubbed the reference: it goes free
vB.addEventListener("seeked", () => { refSeekByMe = false; });
function buildCmp() {
  const code = codeOf(projName), mine = new Set(jkPick(PROJECTS.map(p => p.name), code, projName));   // this batch's versions only
  const vers = PROJECTS.filter(p => p.name !== projName && code && mine.has(p.name))
    .map(p => `<option value="${esc(p.name)}">Version ${esc(verLabel(p.name))} · rendered ${esc(shortTime(p.rendered))}</option>`).join("");
  const prev = P.prev ? `<option value="${esc(P.prev.name)}">Before the last fix round · ${esc(shortTime(P.prev.rendered))}</option>` : "";   // one project per job: before / after is the same project
  const refs = REFS.files.length ? REFS.files.map(f => `<option value="ref:${f.id}">Reference · ${esc(f.name)}</option>`).join("")
    : `<option value="ref:none">Reference · ${REFS.links.length ? "online only (see link)" : "none on this PC"}</option>`;
  $("#cmp").innerHTML = '<option value="">Compare: off</option>' + (prev || vers ? `<optgroup label="Other versions">${prev}${vers}</optgroup>` : "") + `<optgroup label="Reference ad">${refs}</optgroup>`;
  if (cmpName && ![...$("#cmp").options].some(o => o.value === cmpName)) { cmpName = ""; cmpLabels = null; }
  $("#cmp").value = cmpName;
}
async function setupCompare() {
  const vs = $("#viewsum");   // the header's View menu says when a comparison is on (player redesign 2026-11-26)
  if (vs) { vs.textContent = cmpName ? "Comparing ▾" : "View ▾"; vs.classList.toggle("on", !!cmpName); }
  if (isRef()) return setupRef();
  leaveRef();
  const on = !!(PB && PB.timelines[tl]), side = $("#cmpmode").value === "side";
  $("#cmpmode").style.display = cmpName ? "" : "none";
  $("#labA").style.display = $("#labB").style.display = "none"; $("#wipe").style.display = "none"; $("#nomatch").style.display = "none";
  $("#stage").classList.toggle("side", on && side);
  $("#vwB").style.display = on && side ? "block" : "none";
  if (!on) { vB.style.display = "none"; vB.removeAttribute("src"); if (vB.parentNode !== $("#vwA")) $("#vwA").insertBefore(vB, $("#nomatch")); CMP = null; drawLanes(); return; }
  const tagA = cmpLabels ? cmpLabels.a : verLabel(projName) + " (this)", tagB = cmpLabels ? cmpLabels.b : verLabel(cmpName);
  if (side) { $("#vwB").insertBefore(vB, $("#vwB").firstChild); vB.classList.remove("wipe"); vB.style.clipPath = ""; $("#labB2").textContent = tagB; }
  else { $("#vwA").insertBefore(vB, $("#nomatch")); vB.classList.add("wipe"); $("#wipe").style.display = "block"; setWipe(wipeX); $("#labB").textContent = tagB + " →"; $("#labB").style.display = "inline"; }
  $("#labA").textContent = side ? tagA : "← " + tagA; $("#labA").style.display = "inline";
  vB.style.display = "block";
  vB.src = `/media/${encodeURIComponent(cmpName)}/${encodeURIComponent(PB.timelines[tl].file)}?r=${encodeURIComponent(PB.timelines[tl].rendered || "")}`;
  vB.playbackRate = v.playbackRate;
  const me = tl;
  CMP = await api(`/api/compare?a=${encodeURIComponent(projName)}&b=${encodeURIComponent(cmpName)}&timeline=${encodeURIComponent(tl)}`).catch(() => null);
  if (me === tl) { drawLanes(); syncB(curFrame()); }
}
function setWipe(x) { wipeX = Math.max(0, Math.min(1, x)); vB.style.clipPath = `inset(0 0 0 ${wipeX * 100}%)`; $("#wipe").style.left = wipeX * 100 + "%"; }
function syncB(f) {
  if (isRef()) {   // the reference plays and pauses with the cut, from its own start plus the offset you aligned
    if (vB.style.display === "none" || !vB.src || !isFinite(vB.duration)) return;
    $("#rtime").textContent = `ref ${fmtS(vB.currentTime)}`; $("#rtime").title = `reference at ${fmtS(vB.currentTime)} of ${fmtS(vB.duration)}`; updScrub();
    const base = v.playbackRate || 1;
    if (!refLinked) { if (vB.playbackRate !== base) vB.playbackRate = base; return; }
    const target = Math.max(0, Math.min(vB.duration - 0.05, v.currentTime + refOffset)), d = Math.abs(vB.currentTime - target);
    if (v.paused) { if (!vB.paused) vB.pause(); vB.playbackRate = base; if (d > 0.06) { refSeekByMe = true; vB.currentTime = target; } }
    else {
      if (vB.paused && target < vB.duration - 0.06) vB.play().catch(() => {});
      if (d > 0.25) { refSeekByMe = true; vB.currentTime = target; vB.playbackRate = base; }
      else {   // small drift: speed the reference up or down a little until it catches the cut, no visible jump
        const diff = target - vB.currentTime;
        vB.playbackRate = Math.abs(diff) < 0.02 ? base : base * (1 + Math.max(-0.12, Math.min(0.12, diff * 1.5)));
      }
    }
    return;
  }
  if (!CMP || !PB || vB.style.display === "none" || !vB.src) return;
  const g = CMP.map[f] ?? -1, nm = $("#nomatch");
  if (g < 0) { vB.pause(); nm.style.display = $("#cmpmode").value === "side" ? "none" : "flex"; nm.textContent = "This moment isn't in the other version"; return; }
  nm.style.display = "none";
  const target = (g + 0.5) / fps(), d = Math.abs(vB.currentTime - target);
  if (v.paused) { if (!vB.paused) vB.pause(); if (d > 0.4 / fps()) vB.currentTime = target; }
  else { if (vB.paused) vB.play().catch(() => {}); if (d > 2.5 / fps()) vB.currentTime = target; }
}
let wiping = false;
$("#wipe").addEventListener("mousedown", e => { wiping = true; e.preventDefault(); });
addEventListener("mousemove", e => { if (!wiping) return; const r = $("#vwA").getBoundingClientRect(); setWipe((e.clientX - r.left) / r.width); });
addEventListener("mouseup", () => wiping = false);
$("#cmp").onchange = async e => { cmpName = e.target.value; cmpLabels = null; PB = cmpName && !isRef() ? await api("/api/project?name=" + encodeURIComponent(cmpName)) : null; setupCompare(); };
$("#cmpmode").onchange = () => setupCompare();
document.addEventListener("click", e => { const d = $("#viewdd"); if (d && d.open && !d.contains(e.target)) d.open = false; });   // the View menu closes like a menu

// ---------- on screen ----------
function itemsAt(f) { return T().items.filter(i => i.a <= f && f < i.b); }
function update(f) {
  if (!P) return;
  f = f ?? curFrame();
  $("#tc").textContent = tcOf(f, fps());
  $("#ntc").textContent = tcOf(rangeIn ?? f, fps()) + (rangeOut != null ? " → " + tcOf(rangeOut, fps()) : "");
  $("#fr").textContent = "/ " + tcOf(T().frames - 1, fps());          // the length; the frame number is its tooltip and H's readout
  $("#fr").title = `frame ${f} of ${T().frames - 1}`;
  $("#range").textContent = rangeIn != null ? `range ${tcOf(rangeIn, fps())}${rangeOut != null ? " → " + tcOf(rangeOut, fps()) : " → …"}` : "";
  const rows = [];
  for (const i of itemsAt(f)) {
    let s = esc(i.label || i.kind);
    if (i.src != null && (i.kind === "videos" || i.kind === "audios")) s += ` <span class="muted">@ ${(i.src + (f - i.a) / fps()).toFixed(3)} s</span>`;
    if (i.track_type === "text") s = `“${s}”`;
    const c = CLIPS.find(x => x.it === i);
    rows.push(`<div><b>${esc(i.track_name || (i.track_type + " " + i.track))}</b> ${c ? `<a href="#" data-pick="${esc(c.id)}" class="muted">#${c.index}</a> ` : ""}${s}</div>`);
  }
  const w = WD.filter(x => x.f0 - 3 <= f && f < x.f1 + 3).map(x => (x.f0 <= f && f < x.f1) ? `<u>${esc(x.w)}</u>` : esc(x.w));
  if (w.length) rows.push(`<div class="keep"><b>Words</b> ${w.join(" ")}</div>`);
  else if (rows.length) rows[0] = rows[0].replace("<div>", '<div class="keep">');
  if (WV) rows.push(`<div><b>VO level</b> ${WV[f] ?? "-"} dB</div>`);
  if (CMP && cmpName) { const g = CMP.map[f]; rows.push(`<div><b>Other ver.</b> ${g >= 0 ? `frame ${g} (${tcOf(g, fps())})` : "not in it"}</div>`); }
  // Calm style folds this to one line (the words, else the first row); the heading opens and closes it
  $("#now").classList.toggle("open", !!UI.nowOpen);
  $("#now").innerHTML = `<h2>On screen <span class="fold">${UI.nowOpen ? "▾ less" : `▸ all ${rows.length}`}</span></h2>` + (rows.join("") || '<div class="muted keep">nothing</div>');
  $("#now").querySelectorAll("[data-pick]").forEach(a => a.onclick = ev => { ev.preventDefault(); pickClip(a.dataset.pick, false); });
  const sc = CLIPS.find(c => c.id === selClip), tag = $("#cliptag");
  if (sc && sc.it.a <= f && f < sc.it.b) { tag.textContent = `${sc.row} ${sc.index}/${sc.of}`; tag.style.display = "inline"; } else tag.style.display = "none";
  noteClipHint(f);
  syncB(f);
  drawPlayhead(f);
  drawOverlay(f);
  if (DBG.on) dbgTick(f); else if (UI.ovHud) dbgHud(f);
  const eb = $("#exportbtn"); if (eb.dataset.tl !== tl && !/Checking/.test(eb.textContent)) { eb.dataset.tl = tl; eb.textContent = "⤓ Export " + tl; }
}

// ---------- clips, the CapCut way ----------
function trackRows() {
  const rows = {};
  for (const i of T().items) {
    const key = i.track_name || `${i.track_type} ${i.track}`;
    (rows[key] = rows[key] || { type: i.track_type, items: [], track: i.track }).items.push(i);
  }
  return Object.entries(rows).sort((a, b) => a[1].track - b[1].track);
}
function buildClips() {
  CLIPS = [];
  for (const [name, r] of trackRows()) {
    const items = [...r.items].sort((a, b) => a.a - b.a);
    items.forEach((it, k) => CLIPS.push({ id: `${name}|${it.a}|${it.b}|${k}`, row: name, type: r.type, track: r.track, index: k + 1, of: items.length, it }));
  }
}
const clipAt = (row, f) => CLIPS.find(c => c.row === row && c.it.a <= f && f < c.it.b);
function rowForMarker(m) {
  const c = m.title || "", t = (m.text || "") + " " + c;
  if (m.src === "gate") return /^caption/.test(c) ? "CAPTIONS" : /^vo-|dead-air/.test(c) ? "VO" : /^broll/.test(c) ? "B-ROLL" : "A-ROLL";
  if (m.src === "strategist") return /caption/i.test(t) ? "CAPTIONS" : /insert|b-roll|bottle|gifts|wrapping|shot/i.test(t) ? "B-ROLL" : "A-ROLL";
  return "A-ROLL";
}
function buildIssues() {   // which clip each problem sits on, worst first
  ISS = {};
  if (!P || !tl) return;
  const add = (c, x) => { if (c) (ISS[c.id] = ISS[c.id] || []).push(x); };
  const lvl = { FAIL: 3, MUST: 3, NOTE: 2, WARN: 1, SHOULD: 1 };
  for (const m of MK) {
    if (m.timeline !== tl || (m.decision && m.decision.decision === "dismiss")) continue;
    const c = clipAt(rowForMarker(m), m.frame) || clipAt("A-ROLL", m.frame);
    const sev = lvl[m.level] ?? 1, src = { gate: "Machine check", strategist: "Strategist", frameio: "Frame.io" }[m.src] || m.src;
    add(c, { sev, color: m.src === "frameio" ? "--fio" : sev >= 3 ? "--danger" : "--open", frame: m.frame, mk: m,   // colour = a palette token
             text: `${src}${m.src === "frameio" ? "" : " " + m.level} · ${m.title}: ${m.text}` });
  }
  for (const n of P.notes) {
    if (n.timeline !== tl || n.status === "done") continue;
    const c = n.clip ? (CLIPS.find(x => x.row === n.clip.track_name && x.it.a === n.clip.a && x.it.b === n.clip.b) || clipAt("A-ROLL", n.frame)) : clipAt("A-ROLL", n.frame);
    add(c, { sev: 2, color: "--note", frame: n.frame, note: n, text: "Your note: " + n.text });
  }
  for (const k in ISS) ISS[k].sort((a, b) => b.sev - a.sev || a.frame - b.frame);
}
function linkedOf(c) {   // the voice under a picture clip, the picture over a voice clip, the captions over either
  const out = new Set();
  if (!c) return out;
  const a = c.it.a, b = c.it.b, pair = { "A-ROLL": "VO", "VO": "A-ROLL" };
  for (const x of CLIPS) {
    if (x === c) continue;
    const ovl = Math.min(b, x.it.b) - Math.max(a, x.it.a);
    if (ovl <= 0) continue;
    if (pair[c.row] === x.row && ovl >= 0.5 * Math.min(b - a, x.it.b - x.it.a)) out.add(x.id);
    else if ((c.row === "A-ROLL" || c.row === "VO") && x.row === "CAPTIONS") out.add(x.id);
    else if (c.row === "CAPTIONS" && (x.row === "A-ROLL" || x.row === "VO")) out.add(x.id);
  }
  return out;
}
function pickClip(id, seek = true) {
  selClip = id; clipPlay = null;
  const c = CLIPS.find(x => x.id === id);
  if (c && seek) { const f = curFrame(); if (f < c.it.a || f >= c.it.b) seekFrame(c.it.a); }
  drawLanes(); drawClipPanel(); update();
}
function stepClip(dir) {
  let c = CLIPS.find(x => x.id === selClip) || clipAt("A-ROLL", curFrame());
  if (!c) return;
  const same = CLIPS.filter(x => x.row === c.row), k = same.indexOf(c) + (selClip ? dir : 0);
  const n = same[Math.max(0, Math.min(same.length - 1, k))];
  v.pause(); selClip = n.id; seekFrame(n.it.a); drawLanes(); drawClipPanel();
}
function drawClipPanel() {
  const sec = $("#clipsec"), c = CLIPS.find(x => x.id === selClip);
  if (!c || !P) { sec.style.display = "none"; return; }
  const i = c.it, f = fps(), iss = ISS[c.id] || [];
  const linked = [...linkedOf(c)].map(id => CLIPS.find(x => x.id === id)).filter(Boolean);
  const isText = c.type === "text";
  sec.style.display = "block";
  sec.innerHTML = `<h2>Picked clip <span id="nclipx">· ${esc(c.row)} ${c.index} of ${c.of}</span></h2>
    <div class="kv"><b>${isText ? "Text" : "File"}</b> ${isText ? "“" + esc(i.label) + "”" : esc(i.label || "-")}</div>
    <div class="kv"><b>In → out</b> ${tcOf(i.a, f)} → ${tcOf(i.b - 1, f)} <span class="muted">(frames ${i.a}–${i.b - 1})</span></div>
    <div class="kv"><b>Length</b> ${((i.b - i.a) / f).toFixed(2)} s · ${i.b - i.a} f</div>
    ${i.src != null ? `<div class="kv"><b>Source</b> ${i.src.toFixed(3)} → ${(i.src_end ?? 0).toFixed(3)} s</div>` : ""}
    ${i.volume != null ? `<div class="kv"><b>Volume, speed</b> ${i.volume} · ${i.speed ?? 1}×</div>` : ""}
    ${linked.length ? `<div class="kv"><b>Linked</b> ${linked.map(x => `<a href="#" data-sel="${esc(x.id)}">${esc(x.row)} ${x.index}</a>`).join(" · ")}</div>` : ""}
    <div class="acts"><button class="btn" data-c="play">▶ Play clip</button><button class="btn ${loopOn ? "on" : ""}" data-c="loop">⟲ Loop</button>
      <button class="btn" data-c="in">|◀ In</button><button class="btn" data-c="out">Out ▶|</button><button class="btn primary" data-c="note">✎ Note on this clip</button></div>
    <div class="iss">${iss.length ? iss.map((x, k) => `<div class="issue" data-k="${k}"><span class="dot s${x.sev}" style="background:var(${x.color})"></span><span class="t2">${tcOf(x.frame, f)}</span><span>${esc(x.text)}</span></div>`).join("")
      : '<div class="muted" style="font-size:13px">No problems found on this clip.</div>'}</div>`;
  sec.querySelectorAll("[data-sel]").forEach(a => a.onclick = ev => { ev.preventDefault(); pickClip(a.dataset.sel); });
  sec.querySelectorAll("[data-c]").forEach(b => b.onclick = () => {
    const a = b.dataset.c;
    if (a === "play") { clipPlay = { a: i.a, b: i.b }; seekFrame(i.a); v.play(); }
    else if (a === "loop") { setLoop(!loopOn); if (loopOn && v.paused) { seekFrame(i.a); v.play(); } }
    else if (a === "in") { v.pause(); seekFrame(i.a); }
    else if (a === "out") { v.pause(); seekFrame(i.b - 1); }
    else if (a === "note") { v.pause(); rangeIn = i.a; rangeOut = i.b - 1; seekFrame(i.a); setCMode("note"); $("#ntext").focus(); }
  });
  sec.querySelectorAll(".issue").forEach(e => e.onclick = () => { const x = iss[+e.dataset.k]; if (x.mk) openMarker(x.mk); else if (x.note) openNote(x.note); });
  if (typeof editPanel === "function") editPanel(sec, c);   // peeak.'s own editing (js/14-edit.js)
}
function noteClip(f) {   // a note made while a clip is picked is pinned to that clip
  const c = CLIPS.find(x => x.id === selClip);
  return c && c.it.a <= f && f < c.it.b ? c : null;
}
function noteClipHint(f) { const c = noteClip(rangeIn ?? f); $("#nclip").textContent = c ? `· on ${c.row} ${c.index}` : ""; }

// ---------- lanes, the CapCut way: pictures in video clips, text orange, audio teal; red only marks problems ----------
let lanesImg = null, layout = [], laneScale = 1, lastLW = 0;
const GUT = 78, RULER = 18, GAP = 3, ROWH = { main: 36, video: 30, text: 20, audio: 28, review: 15, changes: 12, words: 15 };
function colorFor(name, type, k) {
  const n = name.toUpperCase();
  if (n.includes("A-ROLL") || (type === "video" && name.endsWith(" 0"))) return k % 2 ? "--aroll" : "--aroll2";
  if (n.includes("B-ROLL")) return "--broll";
  if (n.includes("HOOK")) return "--hook";
  if (n.includes("EMOJI")) return "--emoji";
  if (n.includes("CAPTION") || type === "text") return "--cap";
  if (type === "audio") return k % 2 ? "--audio" : "--audio2";
  return "--broll";
}
const rowH = (name, type, RH) => name === "A-ROLL" ? RH.main : (RH[type] || RH.text);
const mkColor = m => col(m.decision ? (m.decision.decision === "send" ? "--done" : "--dismissed") :
  m.src === "frameio" ? "--fio" : (m.level === "FAIL" || m.level === "MUST") ? "--danger" : "--open");
const CHG = { caption: "--chg-cap", broll: "--chg-broll", hook: "--chg-hook", emoji: "--chg-emoji", new: "--chg-new", cut: "--chg-cut" };
const sevDash = sev => !palShapes() ? [] : sev >= 3 ? [] : sev === 2 ? [5, 3] : [2, 3];   // Monochrome: problems solid, notes dashed, warnings dotted
const Xf = (f, W) => GUT + (f - vw0) / (vw1 - vw0) * (W - GUT);
function drawThumbs(g, spr, c, x0, w, L, covered) {   // a picture strip inside a video clip, like CapCut
  const m = spr.meta, th = L.h - 4, tw = Math.max(6, th * m.w / m.h), y = L.y + 2, W = cv.clientWidth, i = c.it, fpsv = fps();
  g.save(); g.beginPath(); g.rect(x0 + 1, L.y + 1, w - 2, L.h - 2); g.clip();
  for (let x = x0 + 1; x < x0 + w - 1; x += tw) {
    let f = Math.max(i.a, Math.min(i.b - 1, Math.round(vw0 + (x + tw / 2 - GUT) / (W - GUT) * (vw1 - vw0))));
    if (covered && covered(f)) {   // a B-roll hides the talking head here: show this clip's own picture from a moment nearby
      let best = null;
      for (let d = 1; d < i.b - i.a && best == null; d++) { if (f - d >= i.a && !covered(f - d)) best = f - d; else if (f + d < i.b && !covered(f + d)) best = f + d; }
      if (best == null) continue;
      f = best;
    }
    const k = thumbIndex(spr, f, fpsv);
    g.drawImage(spr.img, (k % m.cols) * m.w, Math.floor(k / m.cols) * m.h, m.w, m.h, x, y, tw, th);
  }
  g.restore();
}
function drawLanes() {
  if (!P || !tl) return;
  const dpr = window.devicePixelRatio || 1, W = cv.clientWidth || 600, N = T().frames, fs = UI.ts;
  vw0 = Math.max(0, Math.min(vw0, N - 2)); vw1 = Math.max(vw0 + 2, Math.min(vw1, N));
  const span = vw1 - vw0, X = f => Xf(f, W);
  const tracks = trackRows(), mks = MK.filter(m => m.timeline === tl);
  // the bar above the tracks sets their height (UI.lanesH); the rows grow or shrink to fill it
  const base = {}; for (const k in ROWH) base[k] = ROWH[k] * (1 + (fs - 1) * 0.8);
  const total = RH => { let y = RULER + 3; if (mks.length) y += RH.review + GAP; if (CMP) y += RH.changes + GAP; for (const tr of tracks) y += rowH(tr[0], tr[1].type, RH) + GAP; if (WD.length) y += RH.words + GAP; return y + 2; };
  // default height a little lower than the rows' natural one, so the picture gets the room (user, 2026-11-20: "enlarge the
  // video preview section"); dragging the bar above the tracks still sets any height, double-click comes back here
  const H0 = total(base), want = UI.lanesH || (innerHeight < 760 ? H0 * 0.56 : innerHeight < 1000 ? H0 * 0.74 : H0 * 0.86);
  laneScale = Math.max(0.5, Math.min(2.8, (want - RULER - 5) / Math.max(1, H0 - RULER - 5)));
  const RH = {}; for (const k in base) RH[k] = Math.max(9, Math.round(base[k] * laneScale));
  const font = px => `${(px * fs).toFixed(1)}px Segoe UI`;
  layout = [];
  let y = RULER + 3;
  if (mks.length) { layout.push({ kind: "review", y, h: RH.review }); y += RH.review + GAP; }
  if (CMP) { layout.push({ kind: "changes", y, h: RH.changes }); y += RH.changes + GAP; }
  for (const tr of tracks) { const h = rowH(tr[0], tr[1].type, RH); layout.push({ kind: "track", y, h, tr }); y += h + GAP; }
  if (WD.length) { layout.push({ kind: "words", y, h: RH.words }); y += RH.words + GAP; }
  const H = y + 2;
  cv.style.height = H + "px"; cv.width = W * dpr; cv.height = H * dpr;
  const g = cv.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.fillStyle = col("--panel"); g.fillRect(0, 0, W, H);
  g.fillStyle = col("--tl-gutter"); g.fillRect(0, 0, GUT - 2, H);
  hits = [];
  // ruler
  g.fillStyle = col("--tl-gutter"); g.fillRect(GUT, 0, W - GUT, RULER);
  const pps = (W - GUT) / (span / fps()), st = [0.2, 0.5, 1, 2, 5, 10, 15, 30, 60].find(s => s * pps >= 54 * fs) || 60;
  g.font = font(10); g.fillStyle = colA("--text", .8);
  for (let s = Math.ceil(vw0 / fps() / st) * st; s * fps() <= vw1; s += st) {
    const x = X(s * fps()); g.fillRect(x, RULER - 5, 1, 5);
    g.fillText(`${Math.floor(s / 60)}:${pad(Math.floor(s % 60))}${st < 1 ? "." + Math.round((s % 1) * 10) : ""}`, x + 3, 11);
  }
  if (UI.ovTicks && (W - GUT) / span >= 4) {   // Overlay switch: a tick on every frame once they are 4 px apart (taller every 5th)
    g.fillStyle = colA("--hi", .6);
    for (let f = Math.ceil(vw0); f <= vw1; f++) g.fillRect(X(f), RULER - (f % 5 ? 2 : 4), 1, f % 5 ? 2 : 4);
  }
  const minIss = +$("#iss").value, sel = CLIPS.find(c => c.id === selClip), linked = linkedOf(sel);
  const spr = sprOf(projName, tl, T().rendered);
  const covers = CLIPS.filter(c => c.type === "video" && c.row !== "A-ROLL").map(c => [c.it.a, c.it.b]);
  const covered = f => covers.some(([a, b]) => a <= f && f < b);
  const label = (txt, L) => { g.fillStyle = col("--text"); g.font = font(11); g.fillText(txt, 6, L.y + L.h / 2 + 4 * fs); };
  for (const L of layout) {
    if (L.kind === "track") {
      const [name, r] = L.tr;
      const rowClips = CLIPS.filter(c => c.row === name);
      rowClips.forEach((c, k) => {
        const i = c.it;
        if (i.b < vw0 || i.a > vw1) return;
        const x0 = Math.max(GUT, X(i.a)), x1 = Math.min(W, X(i.b)), w = Math.max(1, x1 - x0 - 1);
        g.fillStyle = col(colorFor(name, r.type, k)); g.fillRect(x0, L.y, w, L.h);
        const thumbs = r.type === "video" && spr && L.h >= 14 && w >= 6;
        if (thumbs) drawThumbs(g, spr, c, x0, w, L, name === "A-ROLL" ? covered : null);
        if (r.type === "audio" && WV) {   // the voice, drawn inside its clip like CapCut
          g.fillStyle = col("--wave");
          for (let px = 0; px < w; px++) {
            const fa = Math.floor(vw0 + (x0 + px - GUT) / (W - GUT) * span), fb = Math.max(fa + 1, Math.floor(vw0 + (x0 + px + 1 - GUT) / (W - GUT) * span));
            let m = -120; for (let f = fa; f < fb && f < WV.length; f++) m = Math.max(m, WV[f]);
            const hh = Math.max(0, Math.min(1, (m + 60) / 60)) * (L.h - 4);
            g.fillRect(x0 + px, L.y + (L.h - hh) / 2, 1, hh);
          }
        }
        if (w >= 16) {
          const txt = r.type === "text" ? i.label.replace(/\n/g, " ") : r.type === "audio" ? `${c.index} · ${i.label}` : name === "A-ROLL" ? `${c.index}` : i.label;
          g.save(); g.beginPath(); g.rect(x0 + 2, L.y, w - 4, L.h); g.clip(); g.font = font(10);
          if (thumbs) { g.fillStyle = "rgba(0,0,0,.62)"; g.fillRect(x0 + 2, L.y + 2, Math.min(w - 4, g.measureText(txt).width + 6), 13 * fs); }
          g.fillStyle = col("--clip-text"); g.fillText(txt, x0 + 5, thumbs || r.type === "audio" ? L.y + 12 * fs : L.y + L.h / 2 + 4 * fs); g.restore();
        }
        const iss = (ISS[c.id] || []).filter(x => x.sev >= minIss);
        if (iss.length) {
          g.strokeStyle = col(iss[0].color); g.lineWidth = 2; g.setLineDash(sevDash(iss[0].sev)); g.strokeRect(x0 + 1, L.y + 1, w - 2, L.h - 2); g.setLineDash([]);
          if (w >= 22) { g.fillStyle = col(iss[0].color); g.beginPath(); g.arc(x0 + w - 7, L.y + 7, 6, 0, 7); g.fill(); g.fillStyle = col("--ink"); g.font = "bold 9px Segoe UI"; g.fillText(String(iss.length), x0 + w - 7 - (iss.length > 9 ? 5 : 2.5), L.y + 10); }
        }
        if (UI.ovClip && w >= 30) {   // Overlay switch: the clip's number and frames, bottom right
          const s = `#${c.index} f${i.a}–${i.b - 1}`;
          g.save(); g.beginPath(); g.rect(x0 + 1, L.y, w - 2, L.h); g.clip(); g.font = "9px Consolas, monospace";
          const tw = g.measureText(s).width + 4, xx = Math.max(x0 + 2, x0 + w - tw - 2);
          g.fillStyle = "rgba(0,0,0,.72)"; g.fillRect(xx, L.y + L.h - 11, tw, 10); g.fillStyle = "#ffd60a"; g.fillText(s, xx + 2, L.y + L.h - 3); g.restore();
        }
        if (sel && c.id === sel.id) { g.fillStyle = colA("--playhead", .16); g.fillRect(x0, L.y, w, L.h); g.strokeStyle = col("--playhead"); g.lineWidth = 2; g.setLineDash([]); g.strokeRect(x0 + 1, L.y + 1, w - 2, L.h - 2); }
        else if (linked.has(c.id)) { g.strokeStyle = colA("--playhead", .8); g.lineWidth = 1; g.setLineDash([3, 2]); g.strokeRect(x0 + .5, L.y + .5, w - 1, L.h - 1); g.setLineDash([]); }
        hits.push({ x: x0, x1: x0 + w, y0: L.y, y1: L.y + L.h, clip: c });
      });
      label(name, L);
    } else if (L.kind === "review") {
      g.fillStyle = col("--tl-gutter"); g.fillRect(GUT, L.y, W - GUT, L.h);
      for (const m of mks) {
        if (m.frame < vw0 || m.frame > vw1) continue;
        const x = X(m.frame), cy = L.y + L.h / 2;
        g.fillStyle = mkColor(m); g.beginPath();
        if (m.src === "frameio") g.arc(x, cy, 5, 0, 7);
        else if (m.src === "strategist") { g.moveTo(x, cy - 6); g.lineTo(x + 6, cy); g.lineTo(x, cy + 6); g.lineTo(x - 6, cy); }
        else { g.moveTo(x, cy - 6); g.lineTo(x + 5, cy + 5); g.lineTo(x - 5, cy + 5); }
        g.fill();
        if (selMk && selMk === m.key) { g.strokeStyle = col("--playhead"); g.lineWidth = 2; g.stroke(); }
        hits.push({ x, y0: L.y, y1: L.y + L.h, m });
      }
      label("REVIEW", L);
    } else if (L.kind === "changes") {
      for (const s of CMP.spans) {
        if (s.b < vw0 || s.a > vw1) continue;
        g.fillStyle = CHG[s.kind] ? col(CHG[s.kind]) : col("--muted");
        if (s.kind === "cut") g.fillRect(X(s.a) - 1, L.y, 2, L.h); else g.fillRect(X(s.a), L.y + 2, Math.max(2, X(s.b) - X(s.a)), L.h - 4);
        hits.push({ x: X(s.a), x1: X(s.b), y0: L.y, y1: L.y + L.h, span: s });
      }
      label("CHANGES " + verLabel(cmpName), L);
    } else if (L.kind === "words") {
      let k = 0, shown = 0, seen = 0;
      for (const w of WD) {
        if (w.f1 < vw0 || w.f0 > vw1) continue;
        const x0 = X(w.f0), x1 = X(w.f1);
        g.fillStyle = col(k++ % 2 ? "--word" : "--word2"); g.fillRect(x0, L.y, Math.max(1, x1 - x0 - 0.5), L.h);
        seen++;
        if (x1 - x0 >= 12) { g.save(); g.beginPath(); g.rect(x0 + 1, L.y, x1 - x0 - 2, L.h); g.clip(); g.fillStyle = col("--word-text"); g.font = font(10); g.fillText(w.w, x0 + 2, L.y + Math.min(L.h - 3, 11 * fs)); g.restore(); shown++; }
        hits.push({ x: x0, x1, y0: L.y, y1: L.y + L.h, word: w });
      }
      label(shown < seen / 2 ? "WORDS ⊕" : "WORDS", L);
    }
  }
  // Frame.io comments as lines down through every track (user, 2026-11-20: "show which part of the timeline a frame.io
  // comment is in"): you see which clips and captions the moment lands on; the picked one is brighter, with a bubble on top
  if (UI.ovFio !== false) {
    const lanesTop = RULER + 2;
    for (const m of mks) {
      if (m.src !== "frameio" || (m.end_frame ?? m.frame) < vw0 || m.frame > vw1) continue;
      const x = X(m.frame), picked = selMk === m.key, done = !!m.decision;
      if (m.end_frame != null && m.end_frame > m.frame) {   // a comment on a range: the span, shaded, through every track
        g.fillStyle = colA("--fio", picked ? 0.22 : done ? 0.05 : 0.12); g.fillRect(x, lanesTop, Math.max(2, X(m.end_frame) - x), H - lanesTop);
      }
      g.fillStyle = colA("--fio", picked ? 0.95 : done ? 0.18 : 0.45); g.fillRect(x - (picked ? 1 : 0.5), lanesTop, picked ? 2 : 1, H - lanesTop);
      if (picked) {   // a speech bubble with the commenter's initial at the top of the line
        g.fillStyle = col("--fio"); g.beginPath(); g.arc(x, RULER - 6, 7, 0, 7); g.fill(); g.beginPath(); g.moveTo(x - 3, RULER - 1); g.lineTo(x + 3, RULER - 1); g.lineTo(x, RULER + 3); g.fill();
        g.fillStyle = "#fff"; g.font = "bold 9px Segoe UI"; const ini = ((m.title || "F").trim()[0] || "F").toUpperCase(); g.fillText(ini, x - g.measureText(ini).width / 2, RULER - 3);
      }
    }
  }
  for (const n of P.notes) {   // your notes sit on the ruler
    if (n.timeline !== tl || n.frame < vw0 || n.frame > vw1) continue;
    g.fillStyle = col(n.status === "done" ? "--done" : "--note");
    const x = X(n.frame); g.beginPath(); g.moveTo(x - 5, 0); g.lineTo(x + 5, 0); g.lineTo(x, 9); g.fill();
    if (n.end_frame != null) g.fillRect(x, 0, X(n.end_frame) - x, 3);
    hits.push({ x, y0: 0, y1: 10, note: n });
  }
  g.fillStyle = colA("--text", .6); g.font = font(10); g.fillText(tl, 6, 12);
  $("#zoomtxt").textContent = span >= N - 1 ? "whole timeline" : `${tcOf(Math.round(vw0), fps())} – ${tcOf(Math.round(vw1), fps())}`;
  syncZoom();
  lanesImg = g.getImageData(0, 0, cv.width, cv.height);
  drawPlayhead(curFrame());
}
function drawPlayhead(f) {
  if (!lanesImg) return;
  const g = cv.getContext("2d"), dpr = window.devicePixelRatio || 1;
  g.setTransform(1, 0, 0, 1, 0, 0); g.putImageData(lanesImg, 0, 0); g.setTransform(dpr, 0, 0, dpr, 0, 0);
  const W = cv.clientWidth, X = fr => Xf(fr, W);
  if (loopOn && P && tl) { const [a, b] = loopRange(); if (b > vw0 && a < vw1) { g.fillStyle = colA("--done", .10); g.fillRect(X(a), 0, X(b) - X(a), cv.clientHeight); g.fillStyle = colA("--done", .85); g.fillRect(X(a), 0, X(b) - X(a), 2); } }
  if (rangeIn != null) { g.fillStyle = colA("--open", .18); const b = rangeOut ?? f; g.fillRect(X(rangeIn), 0, X(b) - X(rangeIn), cv.clientHeight); }
  if (hoverF != null && !dragging && hoverF >= vw0 && hoverF <= vw1) { g.fillStyle = colA("--playhead", .4); g.fillRect(X(hoverF), 0, 1, cv.clientHeight); }
  if (f >= vw0 && f <= vw1) {
    const sn = snapHit && snapHit.f === f;      // snapped to a clip edge: the playhead turns yellow and says which edge
    g.fillStyle = col(sn ? "--hi" : "--playhead"); g.fillRect(X(f) - 1, 0, 2, cv.clientHeight); g.beginPath(); g.moveTo(X(f) - 5, 0); g.lineTo(X(f) + 5, 0); g.lineTo(X(f), 7); g.fill();
    if (sn) {
      const t = snapHit.kind === "start" ? `⇤ ${snapHit.row} ${snapHit.n} start` : `${snapHit.row} ${snapHit.n} end ⇥`;
      g.font = "bold 10px Segoe UI"; const tw = g.measureText(t).width + 8, x = snapHit.kind === "start" ? X(f) + 4 : X(f) - tw - 4;
      g.fillStyle = col("--pop"); g.fillRect(x, 9, tw, 14); g.fillStyle = col("--hi"); g.fillText(t, x + 4, 20);
    }
  }
}
// snapping (user, 2026-11-20: "let the white timeline swiper ... snap automatically to the start and end of a clip"): while
// you drag or click on the tracks the playhead jumps to the nearest clip start or end within a few pixels: on the row under
// the mouse, or on the video rows when the mouse is on the ruler. S turns it off; Alt drags freely.
let snapHit = null;
const SNAP_PX = 7;
function rowAt(e) {
  const r = cv.getBoundingClientRect(), y = e.clientY - r.top;
  const L = layout.find(l => l.kind === "track" && y >= l.y && y <= l.y + l.h);
  return L ? L.tr[0] : null;
}
function snapF(e) {
  const r = cv.getBoundingClientRect(), span = vw1 - vw0, w = Math.max(1, r.width - GUT);
  const fx = Math.max(0, Math.min(T().frames - 1, vw0 + (e.clientX - r.left - GUT) / w * span)), f = Math.round(fx);
  snapHit = null;
  if (!UI.snap || e.altKey || !P || !tl) return Math.max(0, Math.min(T().frames - 1, f));
  const row = rowAt(e), tol = SNAP_PX * span / w;
  const pool = CLIPS.filter(c => row ? c.row === row : c.type === "video");
  let best = null;
  for (const c of pool) {
    if (c.it.b < vw0 - tol || c.it.a > vw1 + tol) continue;
    for (const [x, kind] of [[c.it.a, "start"], [c.it.b - 1, "end"]]) {
      const d = Math.abs(x - fx);
      if (d <= tol && (!best || d < best.d)) best = { d, f: x, kind, row: c.row, n: c.index };
    }
  }
  if (best) { best.f = Math.max(0, Math.min(T().frames - 1, best.f)); snapHit = best; return best.f; }
  return Math.max(0, Math.min(T().frames - 1, f));
}
function setSnap(on) { UI.snap = on; saveUI(); $("#snapbtn").classList.toggle("on", on); $("#snapbtn").textContent = on ? "🧲 Snap" : "🧲 Snap off"; if (!on) snapHit = null; }
$("#snapbtn").onclick = () => { setSnap(!UI.snap); toast(UI.snap ? "Snapping on: the playhead jumps to clip edges (Alt drags freely)" : "Snapping off", 1800); };
function follow(f) {   // keep the playhead inside the zoomed window
  if (!P) return;
  const span = vw1 - vw0;
  if (span >= T().frames - 1) return;
  if (f < vw0 || f > vw1) { vw0 = Math.max(0, f - span * 0.2); vw1 = vw0 + span; drawLanes(); }
}
function frameAt(e) { const r = cv.getBoundingClientRect(); return Math.max(0, Math.min(T().frames - 1, Math.round(vw0 + (e.clientX - r.left - GUT) / (r.width - GUT) * (vw1 - vw0)))); }
function hitAt(e) {
  const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
  const pts = hits.filter(h => y >= h.y0 && y <= h.y1 && h.x1 == null && Math.abs(x - h.x) <= 6);
  if (pts.length) return pts.sort((a, b) => Math.abs(x - a.x) - Math.abs(x - b.x))[0];
  return hits.find(h => y >= h.y0 && y <= h.y1 && h.x1 != null && x >= h.x - 1 && x <= h.x1 + 1);
}
let dragging = false;
cv.addEventListener("mousedown", e => {
  const r = cv.getBoundingClientRect();
  if (e.clientX - r.left < GUT) return;
  const h = hitAt(e);
  if (h && h.m) { openMarker(h.m); return; }
  if (h && h.note) { openNote(h.note); return; }
  if (h && h.clip) { v.pause(); selClip = h.clip.id; clipPlay = null; drawClipPanel(); }   // pick it, CapCut-style
  stopShuttle(); dragging = true; v.pause(); seekFrame(snapF(e)); drawLanes(); $("#hover").style.display = "none";
});
addEventListener("mousemove", e => {   // hover the tracks: a preview of that frame, without moving the playhead
  if (dragging) { seekFrame(snapF(e)); return; }
  const hv = $("#hover");
  if (e.target !== cv || !P || !tl) { if (hoverF != null || hv.style.display === "block") { hv.style.display = "none"; hoverF = null; if (P && tl) drawPlayhead(curFrame()); } return; }
  const r = cv.getBoundingClientRect();
  if (e.clientX - r.left < GUT) { hv.style.display = "none"; if (hoverF != null) { hoverF = null; drawPlayhead(curFrame()); } return; }
  const f = frameAt(e), h = hitAt(e);
  let txt = "";
  if (h) {
    if (h.m) txt = `${h.m.src} ${h.m.level} ${h.m.title}\n${h.m.text}`;
    else if (h.span) txt = `${h.span.kind}: ${h.span.detail}`;
    else if (h.word) txt = `“${h.word.w}”`;
    else if (h.note) txt = "Note: " + h.note.text;
    else if (h.clip) {
      const c = h.clip, iss = ISS[c.id] || [];
      txt = `${c.row} ${c.index}/${c.of} · ${tcOf(c.it.a, fps())}–${tcOf(c.it.b - 1, fps())}\n${c.it.label || ""}${iss.length ? `\n${iss.length} issue${iss.length > 1 ? "s" : ""}: ${iss[0].text}` : ""}`;
      if (DBG.on) txt += `\n· frames ${c.it.a}–${c.it.b - 1}${c.it.src != null ? ` · source ${c.it.src.toFixed(3)}–${(c.it.src_end ?? 0).toFixed(3)} s` : ""}${c.it.volume != null ? ` · vol ${c.it.volume}` : ""}${c.it.speed != null ? ` · ${c.it.speed}×` : ""}\n· seg ${c.it.seg || "-"}`;
    }
  }
  if (!txt) { const cap = itemsAt(f).find(i => i.track_type === "text" && /CAPTION/i.test(i.track_name || "")); if (cap) txt = `“${cap.label}”`; }
  const spr = sprOf(projName, tl, T().rendered), th = $("#hthumb");
  th.style.cssText = spr ? thumbCss(spr, thumbIndex(spr, f, fps()), 108, 192) : "display:none";
  $("#htc").textContent = `${tcOf(f, fps())} · frame ${f}`;
  $("#htxt").textContent = txt;
  hv.style.display = "block";
  const bw = hv.offsetWidth, bh = hv.offsetHeight;
  let x = e.clientX + 14, yy = e.clientY - bh - 14;
  if (x + bw > innerWidth - 6) x = e.clientX - bw - 14;
  if (yy < 6) yy = Math.min(innerHeight - bh - 6, e.clientY + 18);
  hv.style.left = x + "px"; hv.style.top = yy + "px";
  hoverF = f; drawPlayhead(curFrame());
});
cv.addEventListener("mouseleave", () => { $("#hover").style.display = "none"; if (hoverF != null) { hoverF = null; drawPlayhead(curFrame()); } });
addEventListener("mouseup", () => dragging = false);
// the tracks, CapCut-style (user, 2026-11-20): scroll moves along the timeline, Ctrl+scroll zooms at the mouse, the slider
// under the tracks moves the view, − / + (or the - and = keys) zoom around the playhead
cv.addEventListener("wheel", e => {
  e.preventDefault();
  const N = T().frames, f = frameAt(e), span = vw1 - vw0;
  if (e.ctrlKey || e.metaKey) {
    const ns = Math.max(45, Math.min(N, span * (e.deltaY > 0 ? 1.25 : 0.8))), k = (f - vw0) / span;
    vw0 = Math.max(0, f - k * ns); vw1 = Math.min(N, vw0 + ns); vw0 = Math.max(0, vw1 - ns);
  } else {
    const d = (Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY) / 400 * span;
    vw0 = Math.max(0, Math.min(N - span, vw0 + d)); vw1 = vw0 + span;
  }
  drawLanes();
}, { passive: false });
$("#fit").onclick = () => { vw0 = 0; vw1 = T().frames; drawLanes(); };
$("#iss").onchange = () => drawLanes();
function zoomBy(k) {
  if (!P || !tl) return;
  const N = T().frames, span = vw1 - vw0, f = curFrame(), c = f >= vw0 && f <= vw1 ? f : (vw0 + vw1) / 2;
  const ns = Math.max(45, Math.min(N, span * k)), r = (c - vw0) / span;
  vw0 = Math.max(0, Math.min(N - ns, c - r * ns)); vw1 = vw0 + ns; drawLanes();
}
$("#zoomin").onclick = () => zoomBy(0.6);
$("#zoomout").onclick = () => zoomBy(1 / 0.6);
function syncZoom() {   // the slider shows where the view is; it can only move once you've zoomed in
  if (!P || !tl) return;
  const N = T().frames, span = vw1 - vw0, s = $("#tlpos");
  s.disabled = span >= N - 1;
  if (document.activeElement !== s) s.value = N - span > 0 ? Math.round(1000 * vw0 / (N - span)) : 0;
}
$("#tlpos").addEventListener("input", e => {
  const N = T().frames, span = vw1 - vw0;
  if (span >= N - 1) return;
  vw0 = (N - span) * (+e.target.value / 1000); vw1 = vw0 + span; drawLanes();
});
$("#tlpos").addEventListener("change", () => $("#tlpos").blur());
// the bar between the picture and the tracks: drag it to trade one for the other
let splitDrag = null, splitRaf = 0;
$("#split").addEventListener("mousedown", e => { splitDrag = { y: e.clientY, h: cv.clientHeight }; $("#split").classList.add("drag"); e.preventDefault(); });
addEventListener("mousemove", e => {
  if (!splitDrag) return;
  UI.lanesH = Math.round(Math.max(70, Math.min(innerHeight * 0.75, splitDrag.h + (splitDrag.y - e.clientY))));
  if (!splitRaf) splitRaf = requestAnimationFrame(() => { splitRaf = 0; drawLanes(); drawOverlay(curFrame()); });
});
addEventListener("mouseup", () => { if (splitDrag) { splitDrag = null; $("#split").classList.remove("drag"); saveUI(); } });
$("#split").addEventListener("dblclick", () => { UI.lanesH = 0; saveUI(); drawLanes(); drawOverlay(curFrame()); toast("Track height reset", 1400); });
new ResizeObserver(() => { if (!P || !tl) return; if (Math.abs(cv.clientWidth - lastLW) > 1) { lastLW = cv.clientWidth; drawLanes(); } drawOverlay(curFrame()); }).observe($("#left"));

// ---------- overlay: guides and drawings ----------
const ZONES = {
  tiktok: [["TikTok buttons", .875, .40, 1, .83], ["TikTok caption + name", 0, .80, .83, 1], ["TikTok top bar", 0, 0, 1, .07]],
  reels: [["Reels buttons", .88, .52, 1, .87], ["Reels caption + audio", 0, .84, 1, 1], ["Reels top bar", 0, 0, 1, .07]],
  facebook: [["Facebook buttons", .86, .50, 1, .85], ["Facebook caption", 0, .82, 1, 1], ["Facebook top bar", 0, 0, 1, .06]],
};
function sizeOverlay() {
  const r = $("#vwA").getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
  if (ov.width !== Math.round(r.width * dpr) || ov.height !== Math.round(r.height * dpr)) { ov.width = Math.round(r.width * dpr); ov.height = Math.round(r.height * dpr); }
  return [r.width, r.height, dpr];
}
function drawShape(g, s, W, H) {
  const p = s.points.map(([x, y]) => [x * W, y * H]);
  g.strokeStyle = s.color; g.lineWidth = 3; g.lineJoin = g.lineCap = "round"; g.beginPath();
  if (s.type === "box") { const [a, b] = [p[0], p[p.length - 1]]; g.strokeRect(Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.abs(b[0] - a[0]), Math.abs(b[1] - a[1])); return; }
  if (s.type === "arrow") {
    const [a, b] = [p[0], p[p.length - 1]], ang = Math.atan2(b[1] - a[1], b[0] - a[0]);
    g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]);
    g.moveTo(b[0], b[1]); g.lineTo(b[0] - 14 * Math.cos(ang - .45), b[1] - 14 * Math.sin(ang - .45));
    g.moveTo(b[0], b[1]); g.lineTo(b[0] - 14 * Math.cos(ang + .45), b[1] - 14 * Math.sin(ang + .45));
    g.stroke(); return;
  }
  p.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.stroke();
}
// the guides' words ("4:5 frame", "caption max", the app zones) show only while the pointer is on the picture: the lines stay
// (cleaner player, 2026-12-14, the user: "improve the UI interface inside the player")
let OVHOVER = false;
["mouseenter", "mouseleave"].forEach(t => $("#vwA").addEventListener(t, () => { OVHOVER = t === "mouseenter"; if (P && $("#guides").value !== "off") drawOverlay(curFrame()); }));
function drawOverlay(f) {
  if (!P) return;
  const [W, H, dpr] = sizeOverlay(), g = ov.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
  const mode = $("#guides").value;
  if (mode !== "off" && SET) {
    const [cw, ch] = SET.canvas, y0 = SET.safe_y[0] / ch * H, y1 = SET.safe_y[1] / ch * H;
    g.fillStyle = "rgba(0,0,0,.22)"; g.fillRect(0, 0, W, y0); g.fillRect(0, y1, W, H - y1);
    g.setLineDash([6, 4]); g.strokeStyle = "rgba(255,255,255,.5)"; g.lineWidth = 1;
    g.beginPath(); g.moveTo(0, y0); g.lineTo(W, y0); g.moveTo(0, y1); g.lineTo(W, y1); g.stroke();
    const cx0 = (cw - SET.caption_max) / 2 / cw * W, cx1 = (cw + SET.caption_max) / 2 / cw * W;
    g.setLineDash([2, 4]); g.strokeStyle = "rgba(60,207,192,.55)";
    g.beginPath(); g.moveTo(cx0, y0); g.lineTo(cx0, y1); g.moveTo(cx1, y0); g.lineTo(cx1, y1); g.stroke(); g.setLineDash([]);
    g.font = "10px Segoe UI";
    if (OVHOVER) {
      g.fillStyle = "rgba(255,255,255,.9)";
      g.fillText(`4:5 frame · hook box top ≥ ${SET.hook_top_min} px`, 6, y0 - 4); g.fillText("4:5 frame", 6, y1 + 12);
      g.fillStyle = "rgba(60,207,192,.9)"; g.fillText(`caption max ${SET.caption_max} px`, cx0 + 3, y1 - 6);
    }
    for (const [name, x0, zy0, x1, zy1] of (ZONES[mode] || [])) {
      g.fillStyle = "rgba(255,59,48,.18)"; g.fillRect(x0 * W, zy0 * H, (x1 - x0) * W, (zy1 - zy0) * H);
      g.strokeStyle = "rgba(255,59,48,.7)"; g.strokeRect(x0 * W + .5, zy0 * H + .5, (x1 - x0) * W - 1, (zy1 - zy0) * H - 1);
      if (OVHOVER) { g.fillStyle = "rgba(255,180,170,.95)"; g.fillText(name + " (approx.)", x0 * W + 4, zy0 * H + 12); }
    }
  }
  if (selNote) {
    const n = P.notes.find(x => x.id === selNote);
    if (n && n.drawing && n.timeline === tl && f >= n.frame - 1 && f <= (n.end_frame ?? n.frame + Math.round(fps() * 2))) n.drawing.forEach(s => drawShape(g, s, W, H));
  }
  draft.forEach(s => drawShape(g, s, W, H));
  if (drawing) drawShape(g, drawing, W, H);
}
$("#guides").onchange = () => drawOverlay(curFrame());
function setDraw(on) {
  drawMode = on; ov.classList.toggle("draw", on); $("#drawbtn").classList.toggle("on", on); $("#drawbar").style.display = on ? "flex" : "none";
  if (on) v.pause();
  drawInfo(); drawOverlay(curFrame());
}
function drawInfo() { $("#dinfo").textContent = draft.length ? `✎ ${draft.length} mark${draft.length > 1 ? "s" : ""} go with this note` : ""; }
$("#drawbtn").onclick = () => setDraw(!drawMode);
document.querySelectorAll("#drawbar [data-tool]").forEach(b => b.onclick = () => { tool = b.dataset.tool; document.querySelectorAll("#drawbar [data-tool]").forEach(x => x.classList.toggle("on", x === b)); });
document.querySelectorAll("#drawbar [data-color]").forEach(b => b.onclick = () => { color = b.dataset.color; document.querySelectorAll("#drawbar [data-color]").forEach(x => x.classList.toggle("on", x === b)); });
$("#dundo").onclick = () => { draft.pop(); drawInfo(); drawOverlay(curFrame()); };
$("#dclear").onclick = () => { draft = []; drawInfo(); drawOverlay(curFrame()); };
const ovPt = e => { const r = ov.getBoundingClientRect(); return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))]; };
ov.addEventListener("mousedown", e => { if (!drawMode) return; e.preventDefault(); const p = ovPt(e); drawing = { type: tool, color, points: [p, p] }; });
addEventListener("mousemove", e => {
  if (!drawing) return;
  const p = ovPt(e);
  if (drawing.type === "pen") drawing.points.push(p); else drawing.points[1] = p;
  drawOverlay(curFrame());
});
addEventListener("mouseup", () => {
  if (!drawing) return;
  const [a, b] = [drawing.points[0], drawing.points[drawing.points.length - 1]];
  if (Math.hypot(a[0] - b[0], a[1] - b[1]) > 0.01 || drawing.points.length > 3) draft.push(drawing);
  drawing = null; drawInfo(); drawOverlay(curFrame());
});

// ---------- notes and review list ----------
function setListMode(m) { listMode = m; document.querySelectorAll(".ltabs .btn").forEach(b => b.classList.toggle("on", b.dataset.l === m)); drawList(); }
document.querySelectorAll(".ltabs .btn").forEach(b => b.onclick = () => setListMode(b.dataset.l));
function drawFilters() {
  if (listMode === "frameio") {   // the Frame.io tab: what's still to decide, or all; the newest upload, or every one
    $("#filters").innerHTML = [["open", "To decide"], ["all", "All"]].map(([k, t]) => `<button class="btn ${FIO.filter === k ? "on" : ""}" data-ff="${k}">${t}</button>`).join("")
      + `<button class="btn ${FIO.newest ? "on" : ""}" data-fn="1" title="Only the comments on the newest upload">Newest upload</button>`;
    $("#filters").querySelectorAll("[data-ff]").forEach(b => b.onclick = () => { FIO.filter = b.dataset.ff; drawList(); });
    $("#filters").querySelector("[data-fn]").onclick = () => { FIO.newest = !FIO.newest; drawList(); };
    return;
  }
  if (listMode === "strat") {   // the Strategist tab: one way out, to everyone on the start screen
    $("#filters").innerHTML = '<button class="btn" data-sall="" title="Every strategist and what they ask, with a search box (start screen)">All strategists ›</button>';
    $("#filters").querySelector("[data-sall]").onclick = () => strOpenHome("");
    return;
  }
  if (listMode === "history") {   // the History tab: your notes or every note; earliest or latest first
    $("#filters").innerHTML = [["you", "Yours"], ["all", "All"]].map(([k, t]) => `<button class="btn ${HIST.who === k ? "on" : ""}" data-hw="${k}">${t}</button>`).join("")
      + `<button class="btn" data-ho="1" title="Change the order">${HIST.newest ? "Latest first" : "Earliest first"}</button>`;
    $("#filters").querySelectorAll("[data-hw]").forEach(b => b.onclick = () => { HIST.who = b.dataset.hw; drawList(); });
    $("#filters").querySelector("[data-ho]").onclick = () => { HIST.newest = !HIST.newest; drawList(); };
    return;
  }
  if (listMode === "media") {   // the Media tab's sources
    $("#filters").innerHTML = [["lib", "Library"], ["pics", "Pics.io"], ["ai", "AI clip"]].map(([k, t]) => `<button class="btn ${MED.src === k ? "on" : ""}" data-ms="${k}">${t}</button>`).join("");
    $("#filters").querySelectorAll("[data-ms]").forEach(b => b.onclick = () => { MED.src = b.dataset.ms; try { localStorage.setItem("peeak.mediasrc", MED.src); } catch (e) {} drawList(); });
    return;
  }
  const f = listMode === "notes" ? [["open", "Open"], ["done", "Done"], ["all", "All"]].map(([k, t]) => `<button class="btn ${noteFilter === k ? "on" : ""}" data-nf="${k}">${t}</button>`).concat([ntlSelect()])
    : [["open", "To decide"], ["all", "All"]].map(([k, t]) => `<button class="btn ${reviewFilter === k ? "on" : ""}" data-rf="${k}">${t}</button>`)
      .concat([["all", "Every source"], ["gate", "Machine"], ["strategist", "Strategist"], ["frameio", "Frame.io"]].map(([k, t]) => `<button class="btn ${reviewSrc === k ? "on" : ""}" data-rs="${k}">${t}</button>`));
  $("#filters").innerHTML = f.join("");
  $("#filters").querySelectorAll("[data-nf]").forEach(b => b.onclick = () => { noteFilter = b.dataset.nf; drawList(); });
  $("#filters").querySelectorAll("[data-rf]").forEach(b => b.onclick = () => { reviewFilter = b.dataset.rf; drawList(); });
  $("#filters").querySelectorAll("[data-rs]").forEach(b => b.onclick = () => { reviewSrc = b.dataset.rs; drawList(); });
  const ntl = $("#ntl"); if (ntl) ntl.onchange = () => { noteTl = ntl.value; drawList(); };
}
function drawList() {
  if (!P) return;
  drawFilters();
  if (listMode === "frameio") return drawFrameio();
  if (listMode === "strat") return drawStrat();
  if (listMode === "media") return drawMedia();
  if (listMode === "notes") return drawNotes();
  if (listMode === "history") return drawNoteHistory();
  const order = P.order || Object.keys(P.timelines), rank = { FAIL: 0, MUST: 0, NOTE: 1, WARN: 2, SHOULD: 2 };
  const list = MK.filter(m => (reviewFilter === "all" || !m.decision) && (reviewSrc === "all" || m.src === reviewSrc))
    .sort((a, b) => (a.timeline === tl ? 0 : 1) - (b.timeline === tl ? 0 : 1) || order.indexOf(a.timeline) - order.indexOf(b.timeline) || (rank[a.level] ?? 3) - (rank[b.level] ?? 3) || a.frame - b.frame)
    .slice(0, 300);
  const srcName = { gate: "Machine check", strategist: "Strategist", frameio: "Frame.io" };
  loadWF();
  const fixable = WF && WF.items ? WF.items.filter(i => i.fixable && !(MK.find(m => m.key === i.key) || {}).decision) : [];
  const wfbar = reviewSrc === "all" || reviewSrc === "gate"
    ? (WF && WF.loading ? '<div class="wfbar muted">Checking which machine warnings can be fixed in one click…</div>'
      : fixable.length ? `<div class="wfbar"><b>⚡ ${fixable.length} machine warning${fixable.length > 1 ? "s" : ""} can be fixed in one click</b>
          <div class="muted">They go into this project, in place (one project per job, no new version), checked, and its previews render. CapCut must be closed.</div>
          <div class="row"><button class="btn primary" data-wfall="1">⚡ Fix all ${fixable.length}</button></div></div>`
      : WF && WF.error ? `<div class="wfbar muted">One-click fixes: ${esc(WF.error)}</div>` : "")
    : "";
  $("#list").innerHTML = wfbar + list.map(m => {
    const d = m.decision, dn = d ? (d.decision === "send" ? "sent" : "dismissed") : "";
    const wi = m.src === "gate" ? wfItem(m.key) : null;
    return `<div class="mk ${d ? "decided" : ""} ${selMk === m.key ? "sel" : ""}" data-k="${esc(m.key)}">
      <div class="top"><span class="t">${esc(m.tc)}</span><span class="pill">${esc(m.timeline)}</span><span class="pill ${esc(m.level)}">${esc(srcName[m.src] || m.src)} ${m.src === "frameio" ? "" : esc(m.level)}</span>
        <span class="muted">${esc(m.title)}</span><span style="flex:1"></span>${d ? `<span class="pill ${dn}">${dn === "sent" ? "sent to editor" : "dismissed"}</span>` : ""}</div>
      <div class="body">${esc(m.text)}</div>
      ${m.fix ? `<div class="fix">Fix: ${esc(m.fix)}</div>` : ""}${m.evidence ? `<div class="fix">Evidence: ${esc(m.evidence)}</div>` : ""}
      ${m.also && m.also.length ? `<div class="fix">Also on ${esc(m.also.join(", "))}</div>` : ""}${m.approx ? `<div class="fix">${esc(m.approx)}</div>` : ""}
      ${d && d.reason ? `<div class="fix">Your word: ${esc(d.reason)}</div>` : ""}
      ${wi ? (wi.fixable ? `<div class="wf">⚡ One click: ${esc(wi.plan || "")}</div>` : `<div class="wf no">Not a one-click fix: ${esc(wi.why || "")}</div>`) : ""}
      <div class="acts">${d ? '<button class="btn" data-a="undo">Undo</button>' : `${wi && wi.fixable ? '<button class="btn primary" data-a="wf">⚡ Auto-fix</button>' : ""}<button class="btn ${wi && wi.fixable ? "" : "primary"}" data-a="send">Send to editor</button><button class="btn" data-a="dismiss">Dismiss</button>`}</div>
      <div class="ask"><input type="text" placeholder="A word for the editor, or why it's fine (optional)"><div class="row"><button class="btn primary" data-a="ok">OK</button><button class="btn" data-a="cancel">Cancel</button></div></div>
    </div>`;
  }).join("") || `<div class="muted" style="padding:12px">${MK.length ? "Nothing left to decide." : "No review markers yet: they come from the machine check, the strategist's list and Frame.io comments."}</div>`;
  const fa = document.querySelector("[data-wfall]");
  if (fa) fa.onclick = () => runWarnfix(fixable.map(i => i.key));
  document.querySelectorAll(".mk").forEach(e => e.onclick = async ev => {
    const m = MK.find(x => x.key === e.dataset.k), a = ev.target.dataset.a;
    if (!m) return;
    if (a === "wf") return runWarnfix([m.key]);
    if (a === "send" || a === "dismiss") { e.dataset.pending = a; e.querySelector(".ask").style.display = "block"; e.querySelector("input").focus(); return; }
    if (a === "cancel") { e.querySelector(".ask").style.display = "none"; return; }
    if (a === "ok") { try { await api("/api/decide", { project: projName, key: m.key, decision: e.dataset.pending, reason: e.querySelector("input").value, marker: m }); } catch (err) { return toast("Couldn't: " + err.message, 4000); } return refresh(); }
    if (a === "undo") { try { await api("/api/decide", { project: projName, key: m.key, decision: "undo" }); } catch (err) { return toast("Couldn't undo it: " + err.message, 4000); } return refresh(); }
    if (ev.target.tagName === "INPUT") return;
    openMarker(m, true);
  });
  document.querySelectorAll(".mk input").forEach(i => i.addEventListener("keydown", ev => { if (ev.key === "Enter") ev.target.closest(".mk").querySelector('[data-a="ok"]').click(); if (ev.key === "Escape") ev.target.closest(".mk").querySelector('[data-a="cancel"]').click(); }));
}