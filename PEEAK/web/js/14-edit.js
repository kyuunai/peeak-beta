// ---------- peeak.'s own editing (the editor engine, stage 2, 2026-11-24; user: "can we build the video editor thing or
// engine inside Peak right now?"). Pick a clip, nudge it frame by frame (A-roll: trim its head or tail, with ripple; captions,
// B-roll, hook, emoji: move its start, end or the whole clip), see exactly what would change, then Apply: tools\quick_fix.py
// writes it into the CapCut project V1 in place (its snapshot, lock and read-back check) and the previews re-render.
// The server side is peeak_editops.py + /api/edit/preview + /api/edit; the pending edits are kept per project on this PC.
const EDIT = { proj: null, ops: [], every: true, busy: false, last: null, t: 0 };
const EDIT_MAX = 6;   // the fast lane's frame cap (studio.fast_lane_max_f); bigger changes are a note or Ask peeak.
function editLoad() {
  if (EDIT.proj === projName) return;
  EDIT.proj = projName; EDIT.last = null;
  try { EDIT.ops = JSON.parse(localStorage.getItem("peeak.edits." + projName) || "[]"); } catch (e) { EDIT.ops = []; }
}
function editSave() { try { localStorage.setItem("peeak.edits." + EDIT.proj, JSON.stringify(EDIT.ops)); } catch (e) {} }
function editMerged() {        // what the server will merge: per clip and edge, zeros dropped
  const m = new Map();
  for (const o of EDIT.ops) { const k = `${o.timeline}|${o.track}|${o.index}|${o.edge}`; const x = m.get(k) || Object.assign({}, o, { n: 0 }); x.n += o.n; m.set(k, x); }
  return [...m.values()].filter(o => o.n);
}
function editLine(o) {
  const a = Math.abs(o.n), fr = `${a} frame${a === 1 ? "" : "s"}`;
  return o.track === "A-ROLL" ? `${o.timeline} · A-ROLL ${o.index}: ${fr} ${o.n > 0 ? "off" : "back on"} the ${o.edge}`
    : `${o.timeline} · ${o.track} ${o.index}: ${o.edge === "both" ? "whole clip" : o.edge} ${fr} ${o.n > 0 ? "later" : "earlier"}`;
}
function editAdd(c, edge, n) {
  editLoad();
  const cur = editMerged().find(o => o.timeline === tl && o.track === c.row && o.index === c.index && o.edge === edge);
  if (cur && Math.abs(cur.n + n) > EDIT_MAX) return toast(`The fast lane moves up to ${EDIT_MAX} frames: for more, add a note or ask peeak.`, 3500);
  EDIT.ops.push({ timeline: tl, track: c.row, index: c.index, frame: Math.floor((c.it.a + c.it.b) / 2), edge, n });
  EDIT.last = null; editSave(); drawClipPanel();
}
function editPanel(sec, c) {
  editLoad();
  const aroll = c.row === "A-ROLL", movable = ["B-ROLL", "CAPTIONS", "HOOK", "EMOJI", "POP-UP"].includes(c.row) || c.type === "text";
  if (!aroll && !movable) return;
  const btn = (edge, n, label, tip) => `<button class="btn" data-ed="${edge}" data-en="${n}" title="${esc(tip)}">${label}</button>`;
  const ctl = aroll
    ? `<div class="edrow"><span>Head</span>${btn("head", -1, "◀ 1 f", "Give one frame back at the clip's start")}${btn("head", 1, "1 f ▶", "Trim one frame off the clip's start")}
       <span>Tail</span>${btn("tail", 1, "◀ 1 f", "Trim one frame off the clip's end")}${btn("tail", -1, "1 f ▶", "Give one frame back at the clip's end")}</div>
       <div class="muted edhint">A-roll is trimmed only; everything after it moves with it (picture, voice and captions stay together).</div>`
    : `<div class="edrow"><span>Start</span>${btn("start", -1, "◀", "Start one frame earlier")}${btn("start", 1, "▶", "Start one frame later")}
       <span>End</span>${btn("end", -1, "◀", "End one frame earlier")}${btn("end", 1, "▶", "End one frame later")}
       <span>Whole</span>${btn("both", -1, "◀", "The whole clip one frame earlier")}${btn("both", 1, "▶", "The whole clip one frame later")}</div>`;
  const list = editMerged();
  const box = document.createElement("div");
  box.className = "edbox";
  box.innerHTML = `<h2 style="margin-top:10px">✂ Edit in peeak. <span class="muted" style="font-weight:400">frame by frame, into V1</span></h2>${ctl}
    ${list.length ? `<div class="edlist">${list.map((o, k) => `<div class="edop">${esc(editLine(o))}<button class="btn ctlx" data-edx="${k}" title="Drop this edit">×</button></div>`).join("")}</div>
      <label class="muted edall"><input type="checkbox" id="edevery"${EDIT.every ? " checked" : ""}> Every timeline with this moment (a body edit lands in every hook too)</label>
      <div class="row"><span class="grow"></span><button class="btn" id="edprev" title="A dry run: exactly what would change, nothing written">Preview the change</button>
        <button class="btn primary" id="edapply" title="Write the edits into the CapCut project V1, then re-render the previews">Apply to V1</button></div>
      <pre class="edout" id="edout"${EDIT.last ? "" : ' style="display:none"'}>${esc(EDIT.last || "")}</pre>`
    : `<div class="muted edhint">Each click is one frame; nothing changes until you press Apply.</div>`}`;
  sec.appendChild(box);
  box.querySelectorAll("[data-ed]").forEach(b => b.onclick = () => editAdd(c, b.dataset.ed, +b.dataset.en));
  box.querySelectorAll("[data-edx]").forEach(b => b.onclick = () => {
    const o = list[+b.dataset.edx];
    EDIT.ops = EDIT.ops.filter(x => !(x.timeline === o.timeline && x.track === o.track && x.index === o.index && x.edge === o.edge));
    EDIT.last = null; editSave(); drawClipPanel();
  });
  const ev = box.querySelector("#edevery"); if (ev) ev.onchange = () => { EDIT.every = ev.checked; EDIT.last = null; };
  const send = async (path) => {
    const byTl = {};
    for (const o of editMerged()) (byTl[o.timeline] = byTl[o.timeline] || []).push(o);
    const tls = Object.keys(byTl);
    if (tls.length > 1) return toast("Apply one timeline's edits at a time (switch timelines to see each list)", 4000);
    return api(path, { project: projName, timeline: tls[0], every: EDIT.every, ops: byTl[tls[0]] }).catch(e => ({ ok: false, error: e.message }));
  };
  const pv = box.querySelector("#edprev");
  if (pv) pv.onclick = async () => {
    pv.disabled = true; const r = await send("/api/edit/preview"); pv.disabled = false;
    if (!r) return;
    EDIT.last = r.ok ? (r.out || "No change") : `It can't be made as it is: ${r.error || ""}\n\n${r.out || ""}`;
    drawClipPanel();
  };
  const ap = box.querySelector("#edapply");
  if (ap) ap.onclick = async () => {
    if (!confirm("Write these edits into the CapCut project V1 (a snapshot is kept), then re-render the previews?")) return;
    ap.disabled = true; const r = await send("/api/edit");
    if (!r) { ap.disabled = false; return; }   // send() already said why (more than one timeline)
    if (r.error || r.ok === false) { ap.disabled = false; return toast("Not applied: " + (r.error || ""), 6000); }
    toast("Applying: the previews re-render when it's written", 4000);
    editWatch(EDIT.proj);
  };
}
function editClear(proj) {       // the applied project's edits only: another project may be open by the time it's written
  try { localStorage.removeItem("peeak.edits." + proj); } catch (e) {}
  if (EDIT.proj === proj) { EDIT.ops = []; EDIT.last = null; }
}
async function editWatch(proj) { // the apply runs in the background; when it's done the edits are cleared and the video reloads
  clearTimeout(EDIT.t);
  let j; try { j = (await api("/api/jobs")).edit; } catch (e) { clearTimeout(EDIT.t); EDIT.t = setTimeout(() => editWatch(proj), 3000); return; }
  if (!j) return;
  if (j.state === "running") { clearTimeout(EDIT.t); EDIT.t = setTimeout(() => editWatch(proj), 2000); return; }
  const here = projName === proj;
  if (j.state !== "done" && j.written) {   // V1 has the edit; only the previews failed: never offer the same trims again
    editClear(proj);
    toast("Edited in V1, but the previews didn't render: " + (((j.result || {}).error) || j.stage || "") + ". Don't apply it again.", 9000);
    if (here) try { loadProject(projName, tl); } catch (e) {}
    return;
  }
  if (j.state === "done") { editClear(proj); toast("Edited in V1 and re-rendered", 4000); if (here) try { loadProject(projName, tl); } catch (e) {} }
  else toast("The edit didn't go through: " + (((j.result || {}).error) || j.stage || ""), 7000);
}
