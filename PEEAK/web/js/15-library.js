// ---------- the media bin (roadmap 2c, 2026-11-27; from the lead's Review Room Library, made ours): the Media tab's Library is
// one search box over Pics.io's B-ROLL (newest upload first), the PHAT BOI library and the Setup media folders, with filters.
// Hover a card to play it, click it for its tags. "Attach to note" puts the clip in the picked note's text (else in the note
// box at this frame); "Add here" puts it on B-ROLL over the A-roll clip at the playhead, into V1 in place (quick_fix --add,
// then the gate and the changed previews). Banned clips never show, clips the last jobs used are greyed and come last, AI
// clips only in an AI job (CO-AI-01). Server side: peeak_library.py, /api/library, /api/library/thumb|preview, /api/library/add.
const BIN = { q: "", f: { src: "", who: "", shot: "", beat: "", ai: "", len: "" }, rows: [], total: 0, sel: null, every: true, seq: 0, t: null, wt: null };
const BIN_SRC = { pics: "Pics.io", lib: "Library", folder: "Folder" };
const BIN_SEL = {
  who: [["", "Anyone"], ["son", "Son / teen boy"], ["mum", "Mum"], ["grandma", "Grandma"], ["dad", "Dad / man"], ["hands", "Hands only"], ["none", "No people"], ["cgi", "CGI / science"]],
  shot: [["", "Any shot"], ["close", "Close"], ["medium", "Medium"], ["wide", "Wide"], ["top-down", "Top-down"], ["macro", "Macro"], ["handheld", "Handheld"], ["static", "Static"], ["cgi", "CGI"]],
  beat: [["", "Any beat"]].concat(["hook", "problem", "villain", "mechanism", "solution", "product", "benefit", "proof", "social-proof", "transformation", "offer", "cta"].map(b => [b, b])),
  ai: [["", "Real + AI"], ["hide", "Real only"], ["only", "AI only"]],
  len: [["", "Any length"], ["short", "Under 3 s"], ["mid", "3–10 s"], ["long", "Over 10 s"]],
};
function binDraw() {
  $("#list").innerHTML = `<div id="mshell"><div id="mprev"></div>
    <div class="medbar"><input type="text" id="bq" placeholder="Describe the shot: boy sniffs armpit · mum hands green box" value="${esc(BIN.q)}"></div>
    <div class="binsrc" id="bsrc"></div>
    <div class="binfil">${Object.entries(BIN_SEL).map(([k, o]) => `<select data-bf="${k}" title="${k === "ai" ? "Real or AI clips (AI only in AI jobs)" : ""}">${o.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join("")}</select>`).join("")}</div>
    <div class="medopts"><span id="bcount" class="muted"></span></div>
    <div class="medgrid" id="bgrid"></div><div id="bmore"></div></div>`;
  const q = $("#bq");
  q.addEventListener("keydown", e => e.stopPropagation());
  q.oninput = () => { clearTimeout(BIN.t); BIN.t = setTimeout(() => { BIN.q = q.value; binSearch(); }, 280); };
  document.querySelectorAll("#list [data-bf]").forEach(s => { s.value = BIN.f[s.dataset.bf]; s.onchange = () => { BIN.f[s.dataset.bf] = s.value; binSearch(); }; });
  binSearch();
}
async function binSearch(more) {
  const seq = ++BIN.seq;
  clearTimeout(BIN.t);
  const p = new URLSearchParams({ project: projName || "", q: BIN.q, offset: more ? BIN.rows.length : 0, limit: 60 });
  for (const [k, v] of Object.entries(BIN.f)) if (v) p.set(k, v);
  const r = await api("/api/library?" + p).catch(e => ({ ok: false, error: e.message }));
  const g = $("#bgrid");
  if (seq !== BIN.seq || !g) return;                     // a newer search is on its way, or the tab changed
  if (!r.ok) { g.innerHTML = `<div class="hempty">${esc(r.error || "The media bin didn't answer")}</div>`; return; }
  BIN.rows = more ? BIN.rows.concat(r.rows) : r.rows; BIN.total = r.total;
  const c = r.counts || {}, all = (c.pics || 0) + (c.lib || 0) + (c.folder || 0);
  $("#bsrc").innerHTML = [["", "All", all], ["pics", "Pics.io", c.pics], ["lib", "Library", c.lib], ["folder", "Folders", c.folder]]
    .filter(([k, , n]) => !k || n || BIN.f.src === k)
    .map(([k, t, n]) => `<button class="btn ${BIN.f.src === k ? "on" : ""}" data-bs="${k}">${t} <span class="muted">${(n || 0).toLocaleString()}</span></button>`).join("");
  document.querySelectorAll("#bsrc [data-bs]").forEach(b => b.onclick = () => { BIN.f.src = b.dataset.bs; binSearch(); });
  const ai = document.querySelector("#list [data-bf='ai']");
  if (ai) { ai.style.display = r.ai_job ? "" : "none"; if (!r.ai_job) BIN.f.ai = ""; }
  const state = [r.lib_state, r.pics && /not reachable|reading/.test(r.pics.state || "") ? "Pics.io: " + r.pics.state : ""].filter(Boolean);
  $("#bcount").textContent = [`${r.total.toLocaleString()} clip${r.total === 1 ? "" : "s"}`, r.used ? `${r.used} used lately (greyed, last)` : "",
    !r.ai_job && r.hidden && r.hidden.ai ? "no AI (clip job)" : "", r.recent_known ? "" : "checking what the last jobs used…"].concat(state).filter(Boolean).join(" · ");
  g.innerHTML = BIN.rows.length ? BIN.rows.map(binCard).join("") : `<div class="hempty">${BIN.q || Object.values(BIN.f).some(Boolean) ? "Nothing fits: try fewer words or clear a filter." : "No clips reachable yet."}</div>`;
  g.querySelectorAll(".bcard").forEach(el => binHook(el, BIN.rows[+el.dataset.i]));
  $("#bmore").innerHTML = BIN.rows.length < BIN.total ? `<button class="btn" id="bmorebtn">More (${(BIN.total - BIN.rows.length).toLocaleString()})</button>` : "";
  if ($("#bmorebtn")) $("#bmorebtn").onclick = () => binSearch(true);
  if (!more && ((r.pics && r.pics.busy) || !r.recent_known))   // the Pics.io list or the recent list is still being read
    BIN.t = setTimeout(() => { if (listMode === "media" && MED.src === "lib" && seq === BIN.seq) binSearch(); }, 4000);
}
function binCard(x, i) {
  return `<div class="mcard bcard${x.recent ? " used" : ""}${BIN.sel === x.ref ? " sel" : ""}" data-i="${i}" title="${esc(x.folder ? x.folder + "\\" + x.name : x.name)}">
    <div class="bth"><img loading="lazy" src="${esc(x.thumb)}" alt="" onerror="this.style.visibility='hidden'"><span class="bsrc b-${esc(x.src)}">${BIN_SRC[x.src] || esc(x.src)}</span>
      ${x.dur ? `<span class="bdur">${x.dur.toFixed(1)} s</span>` : ""}${x.recent ? '<span class="bused">used lately</span>' : ""}${x.uses ? `<span class="bwin" title="Used in ${x.uses} winning ad${x.uses > 1 ? "s" : ""}">★ ${x.uses}</span>` : ""}</div>
    <div class="mnm">${esc(x.action || x.name)}</div>
    <div class="mmeta">${x.lid ? esc(x.lid) + " · " : ""}${esc(x.src === "pics" ? (x.uploaded ? "uploaded " + x.uploaded : "Pics.io") : x.people || x.folder)}</div></div>`;
}
function binHook(el, x) {
  el.onclick = () => binDetail(x);
  if (x.kind !== "video") return;
  let h = null;
  el.onmouseenter = () => { h = setTimeout(() => {                 // hover-play: the first 8 s, made once and kept
    if (el.querySelector(".bth video")) return;
    const v = document.createElement("video");
    Object.assign(v, { src: x.preview, muted: true, loop: true, autoplay: true, playsInline: true });
    el.querySelector(".bth").appendChild(v);
  }, 300); };
  el.onmouseleave = () => { clearTimeout(h); const v = el.querySelector(".bth video"); if (v) { v.pause(); v.removeAttribute("src"); v.load(); v.remove(); } };
}
function binNote() {   // the picked note (click one in Notes) that isn't done yet
  return selNote != null && P && P.notes ? P.notes.find(n => n.id === selNote && n.status !== "done") || null : null;
}
function binDetail(x) {
  BIN.sel = x.ref;
  document.querySelectorAll("#bgrid .bcard").forEach(el => el.classList.toggle("sel", BIN.rows[+el.dataset.i] === x));
  const p = $("#mprev"); if (!p) return;
  const n = binNote();
  const kv = [["Source", (BIN_SRC[x.src] || x.src) + (x.source && !/^(pics\.io|folder)$/.test(x.source) ? " · " + x.source : "")], ["Who", x.src !== "pics" && !/^(folder|ai)$/.test(x.source || "") ? x.people : ""], ["Action", x.action],
    ["Setting", x.setting], ["Objects", x.objects], ["Emotion", x.emotion], ["Shot", x.shot], ["Beats", x.beats], ["Keywords", x.src === "pics" ? "" : (x.keywords || "").replace(/;/g, " · ")],
    ["Quality", x.quality], ["Winners", x.uses ? `${x.uses} ad${x.uses > 1 ? "s" : ""}${x.editors ? " · " + x.editors : ""}` : ""], ["Note", x.note],
    ["Uploaded", x.uploaded], ["Length", x.dur ? x.dur.toFixed(1) + " s" : ""], ["Used lately", x.recent ? "yes: the last jobs used it, so pick a fresh one if you can (R-BROLL-03)" : ""],
    ["File", x.folder ? x.folder + "\\" + x.name : x.name]].filter(k => k[1]);
  p.innerHTML = `${x.kind === "video" ? `<video src="${esc(x.preview)}" autoplay muted loop playsinline></video>` : `<img src="${esc(x.preview)}" alt="">`}
    <div class="mpname" title="${esc(x.name)}">${esc(x.name)}</div>
    <div class="bkv">${kv.map(([k, v]) => `<div>${esc(k)}</div><div>${esc(v)}</div>`).join("")}</div>
    <div class="row"><button class="btn primary" data-batt title="${n ? "Adds the clip to that note's text" : "Pick a note in Notes to attach it there instead"}">${n ? `Attach to note at ${esc(n.tc)}` : "Put in the note box"}</button>
      <button class="btn" data-badd title="On B-ROLL over the A-roll clip at the playhead, into V1 in place, then the gate and the previews">Add here</button>
      ${x.page ? `<a class="hlink" href="${esc(safeUrl(x.page))}" target="_blank" rel="noopener">Open in Pics.io</a>` : '<button class="btn" data-brev>Show in folder</button>'}
      <span class="grow"></span><button class="btn" data-bx>✕</button></div>
    <label class="muted edall"><input type="checkbox" data-bev${BIN.every ? " checked" : ""}> Every timeline with this moment (a body clip lands in every hook too)</label>`;
  p.classList.add("show");
  p.querySelector("[data-batt]").onclick = () => binAttach(x);
  p.querySelector("[data-badd]").onclick = () => binAdd(x);
  const rv = p.querySelector("[data-brev]"); if (rv) rv.onclick = () => api("/api/media/reveal", { ref: x.ref }).catch(() => {});
  p.querySelector("[data-bev]").onchange = e => { BIN.every = e.target.checked; };
  p.querySelector("[data-bx]").onclick = () => { p.classList.remove("show"); p.innerHTML = ""; BIN.sel = null; };
}
async function binAttach(x) {
  const line = `Use this B-roll here: ${x.noteline}`, n = binNote();
  if (n) {
    if ((n.text || "").includes(x.noteline)) return toast("That clip is in the note already");
    try { await api("/api/notes/update", { project: projName, id: n.id, text: `${(n.text || "").trim()}\n${line}` }); }
    catch (e) { return toast("Not attached: " + e.message, 5000); }
    toast(`Attached to the note at ${n.tc}`, 3000);
    return refresh();
  }
  const box = $("#ntext"); box.value = (box.value.trim() ? box.value.trim() + "\n" : "") + line;
  if (UI.focus) document.body.classList.add("composing");
  setCMode("note");                                     // the box at the bottom may be on Ask peeak.
  box.focus(); toast(`In the note box at ${tcOf(rangeIn ?? curFrame(), fps())}: add any words, then Enter`, 3200);
}
async function binAdd(x) {
  const a = clipAt("A-ROLL", curFrame());
  if (!a) return toast("Put the playhead on an A-roll clip first: the new clip covers that A-roll clip", 4500);
  if (x.recent && !confirm(`${x.name} was used in the last jobs (fresh B-roll, R-BROLL-03). Add it anyway?`)) return;
  if (!confirm(`Add ${x.name} on B-ROLL over A-ROLL ${a.index} (${tcOf(a.it.a, fps())} → ${tcOf(a.it.b - 1, fps())})${BIN.every ? ", in every timeline with this moment" : ` in ${tl} only`}?\n\n`
    + "It goes into the CapCut project V1 in place (a snapshot is kept), then the gate and the previews run.")) return;
  const r = await api("/api/library/add", { project: projName, timeline: tl, ref: x.ref, aroll: a.index, every: BIN.every }).catch(e => ({ error: e.message }));
  if (!r || r.error || r.ok === false) return toast("Not added: " + ((r && r.error) || ""), 8000);
  toast(x.src === "pics" ? "Getting it from Pics.io into the job, then adding it: the previews re-render when it's in" : "Adding it: the previews re-render when it's in", 4500);
  binWatch(projName);
}
async function binWatch(proj) {  // the add runs in the background; when it's in, the gate's line shows and the video reloads
  clearTimeout(BIN.wt);
  let j; try { j = (await api("/api/jobs")).edit; } catch (e) { BIN.wt = setTimeout(() => binWatch(proj), 3000); return; }
  if (!j || j.what !== "add") return;
  if (j.state === "running") { BIN.wt = setTimeout(() => binWatch(proj), 2000); return; }
  const r = j.result || {}, skip = (r.skipped || []).length ? ` Not in ${r.skipped.join(", ")}: a B-roll is there already.` : "";
  if (j.state === "done") toast(`Added: ${r.added} in ${(r.timelines || []).join(", ")}.${skip} ${r.gate_ok === false ? "The gate FAILs: see Review. " : ""}Gate: ${r.gate}`, 10000);
  else if (j.written) toast(`Added in V1, but the previews didn't render: ${r.previews || r.error || j.stage}. Don't add it again.`, 10000);
  else toast("Not added: " + (r.error || j.stage || ""), 9000);
  if (projName === proj && (j.state === "done" || j.written)) try { loadProject(projName, tl); } catch (e) {}
}
