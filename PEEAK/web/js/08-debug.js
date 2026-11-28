// ---------- debug mode (user, 2026-11-19: "add a debug mode, then after viewing I'll send you my upgrades") ----------
// 🐞 or ` : a readout on the video, a debug panel (what is at this frame, the player, auto-fix and the server, the files, a log
// of everything the page did, the server's requests and errors), 🎯 Name parts to point at a piece of the screen, and a
// report saved for Claude in PEEAK\debug\reports. Nothing here changes a project or a note.
function dlog(kind, text) {
  const d = new Date(), at = `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}.${String(d.getMilliseconds()).padStart(3, "0")}`;
  text = String(text).slice(0, 600);
  const last = DBG.log[DBG.log.length - 1];
  if (last && last.kind === kind && last.text === text) { last.n = (last.n || 1) + 1; last.at = at; }   // the same line again: count it
  else { DBG.log.push({ at, kind, text }); if (DBG.log.length > 500) DBG.log.splice(0, DBG.log.length - 500); }
  if (DBG.on) dbgDrawLog();
}
function shortPath(p) { try { p = decodeURIComponent(p); } catch (e) {} return p.length > 150 ? p.slice(0, 147) + "…" : p; }
const fmtBytes = b => b >= 1e6 ? (b / 1e6).toFixed(1) + " MB" : b >= 1e3 ? Math.round(b / 1e3) + " KB" : b + " B";
function fmtDur(s) { s = Math.round(s); return s < 60 ? s + " s" : s < 3600 ? `${Math.floor(s / 60)} min ${s % 60} s` : `${Math.floor(s / 3600)} h ${Math.floor(s / 60) % 60} min`; }
const dkv = (k, val, cls) => `<div${cls ? ` class="${cls}"` : ""}><b>${k}</b>${val}</div>`;
// problems anywhere on the page
addEventListener("error", e => dlog("err", `page error: ${e.message} (${String(e.filename || "").split("/").pop()}:${e.lineno})`));
addEventListener("unhandledrejection", e => dlog("err", `unhandled: ${(e.reason && e.reason.message) || e.reason}`));
["error", "warn"].forEach(k => { const orig = console[k].bind(console); console[k] = (...a) => { dlog("err", `console.${k}: ${a.map(x => x && x.message ? x.message : String(x)).join(" ")}`); orig(...a); }; });
// the two videos: loading, buffering, errors, slow seeks
function hookVideo(el, name) {
  ["loadstart", "loadedmetadata", "waiting", "stalled", "ended", "emptied"].forEach(ev => el.addEventListener(ev, () => {
    let t = `${name} ${ev}`;
    if (ev === "loadedmetadata") t += ` · ${el.videoWidth}×${el.videoHeight} · ${el.duration.toFixed(3)} s`;
    if (ev === "loadstart") t += ` · ${shortPath(el.getAttribute("src") || "")}`;
    dlog("video", t);
  }));
  el.addEventListener("error", () => { const er = el.error; if (er) dlog("err", `${name} error ${er.code}${er.message ? ": " + er.message : ""}`); });
  el.addEventListener("seeking", () => { if (el === v) DBG.seekT0 = performance.now(); });
  el.addEventListener("seeked", () => {
    if (el !== v || !DBG.seekT0) return;
    const ms = performance.now() - DBG.seekT0; DBG.seekT0 = 0; DBG.seekMs = ms; DBG.seeks++;
    if (ms > 150) { DBG.slowSeeks++; dlog("video", `slow seek: ${Math.round(ms)} ms to ${el.currentTime.toFixed(3)} s`); }
  });
}
hookVideo(v, "video"); hookVideo(vB, "video B");
// clicks, choices and keys (what you type in a box isn't logged)
document.addEventListener("click", e => {
  if (DBG.picking || !e.target.closest) return;
  const b = e.target.closest("button, .rt, summary, a");
  if (!b || b.closest("#dbgsec")) return;
  const p = partName(b), t = b.textContent.trim().replace(/\s+/g, " ").slice(0, 40);
  dlog("ui", `click${t ? ` “${t}”` : ""}${p ? ` · ${p.name}` : ""}${b.id ? ` (#${b.id})` : ""}`);
}, true);
document.addEventListener("change", e => {
  const s = e.target;
  if (!s.closest || s.closest("#dbgsec")) return;
  const nm = (partName(s) || {}).name || s.id || s.tagName.toLowerCase();
  if (s.tagName === "SELECT") dlog("ui", `${nm}: ${s.selectedOptions[0] ? s.selectedOptions[0].textContent : s.value}`);
  else if (s.type === "checkbox") dlog("ui", `${nm}: ${s.checked ? "ticked" : "unticked"}`);
  else if (s.type === "range") dlog("ui", `${nm}: ${s.value}`);
}, true);
addEventListener("keydown", e => {
  if (["Shift", "Control", "Alt", "Meta", "CapsLock"].includes(e.key)) return;
  const field = /^(TEXTAREA|INPUT|SELECT)$/.test(e.target.tagName) && e.target.type !== "checkbox" && e.target.type !== "range";
  if (field && e.key !== "Enter" && e.key !== "Escape") return;
  const name = e.key === " " ? "Space" : e.key;
  dlog("ui", `key ${e.ctrlKey ? "Ctrl+" : ""}${e.altKey ? "Alt+" : ""}${e.shiftKey && name.length > 1 ? "Shift+" : ""}${name}${field ? ` (in the ${((partName(e.target) || {}).name || e.target.id || "box").toLowerCase()})` : ""}`);
}, true);
cv.addEventListener("mousedown", e => { if (P && tl && !DBG.picking) dlog("ui", `tracks: click at frame ${frameAt(e)}${laneName(e)}`); });
// how long the tracks take to draw (the debug readout shows it)
const drawLanesInner = drawLanes;
drawLanes = function () {
  const t0 = performance.now();
  drawLanesInner();
  const ms = performance.now() - t0;
  DBG.lanesMs = DBG.lanesMs ? DBG.lanesMs * 0.8 + ms * 0.2 : ms;
  if (ms > 80) dlog("state", `the tracks took ${Math.round(ms)} ms to draw`);
};
// the readout on the video (it sits in the band above the 4:5 frame)
const RS = ["no data", "metadata", "this frame", "a little ahead", "enough"];
function dbgHud(f) {
  if (!P || !tl) return;
  const qv = v.getVideoPlaybackQuality ? v.getVideoPlaybackQuality() : null, buf = [];
  for (let i = 0; i < Math.min(3, v.buffered.length); i++) buf.push(`${v.buffered.start(i).toFixed(1)}–${v.buffered.end(i).toFixed(1)}`);
  let extra = "";
  if (vB.style.display !== "none" && vB.getAttribute("src")) {
    if (isRef()) extra = `\nref   ${vB.currentTime.toFixed(2)} s · off ${(vB.currentTime - (v.currentTime + refOffset)).toFixed(3)} s${refLinked ? "" : " · free"}`;
    else if (CMP) { const g = CMP.map[f] ?? -1, gb = Math.floor(vB.currentTime * fps() + 1e-4); extra = g < 0 ? "\nB     not in the other version" : `\nB     frame ${gb} · wants ${g} · off ${gb - g} f`; }
  }
  const el = $("#dbghud");
  el.textContent = `frame ${f}/${T().frames - 1} · ${tcOf(f, fps())}\n`
    + `time  ${v.currentTime.toFixed(3)} s · ${v.paused ? "paused" : "playing ×" + v.playbackRate.toFixed(2)}\n`
    + `data  ${RS[v.readyState] || v.readyState} · buf ${buf.join(" ") || "none"}\n`
    + `drop  ${qv ? qv.droppedVideoFrames + "/" + qv.totalVideoFrames : "-"} · seek ${Math.round(DBG.seekMs)} ms · tracks ${DBG.lanesMs.toFixed(1)} ms` + extra;
  el.style.top = $("#labA").style.display === "inline" ? "30px" : "4px";
}
function dbgTick(f) {
  dbgHud(f);
  const now = performance.now();
  if (f !== DBG.lastF && (v.paused || now - DBG.lastFrameDraw > 200)) { DBG.lastF = f; DBG.lastFrameDraw = now; dbgFrame(f); }
}
function dbgFrame(f) {   // every item on every track at this frame, with its CapCut segment id
  const rows = itemsAt(f).map(i => {
    const c = CLIPS.find(x => x.it === i), at = i.src != null ? ` · source ${(i.src + (f - i.a) / fps()).toFixed(3)} s` : "";
    return `<div><b>${esc(i.track_name || i.track_type)}${c ? ` #${c.index}/${c.of}` : ""}</b>f ${i.a}–${i.b - 1}${at}${i.kind !== "texts" && i.volume != null ? " · vol " + i.volume : ""}${i.speed != null && i.speed !== 1 ? " · " + i.speed + "×" : ""}<br><span class="muted">${esc(String(i.label || "").replace(/\n/g, " ⏎ "))} · seg ${esc(String(i.seg || "-").slice(0, 8))}</span></div>`;
  });
  const w = WD.filter(x => x.f0 <= f && f < x.f1).map(x => x.w);
  $("#dbgframe").innerHTML = dkv("frame", `${f} · ${tcOf(f, fps())} · ${(f / fps()).toFixed(3)} s`) + (rows.join("") || '<div class="muted">nothing on any track</div>')
    + (w.length ? dkv("word", esc(w.join(" "))) : "") + (WV ? dkv("VO level", `${WV[f] ?? "-"} dB`) : "");
}
function dbgPlayer() {
  if (!P || !tl) return;
  const t = T(), s = sprOf(projName, tl, t.rendered), c = CLIPS.find(x => x.id === selClip);
  $("#dbgplayer").innerHTML =
    dkv("page", DBG.build0 ? "saved " + new Date(DBG.build0 * 1000).toLocaleString() : "-")
    + dkv("version", esc(projName))
    + dkv("timeline", `${esc(tl)} · ${t.frames} frames · ${t.fps} fps · ${t.duration} s · rendered ${esc(t.rendered || "-")}`)
    + dkv("file", esc(shortPath(v.getAttribute("src") || "")))
    + dkv("pictures", s ? `${s.meta.n} frames, one every ${s.meta.step} s, ${s.meta.w}×${s.meta.h} px` : "not loaded")
    + dkv("voice wave", WV ? `${WV.length} frames` : "not loaded") + dkv("words", WD.length || "none")
    + dkv("markers", `${MK.length} (${MK.filter(m => m.timeline === tl).length} on ${esc(tl)})`) + dkv("clips", CLIPS.length)
    + dkv("compare", cmpName ? `${esc(cmpName)} · ${isRef() ? "reference" : $("#cmpmode").value}${CMP ? ` · ${CMP.spans.length} changes` : ""}` : "off")
    + dkv("picked", c ? `${esc(c.row)} #${c.index} (f ${c.it.a}–${c.it.b - 1})` : "nothing")
    + dkv("range", rangeIn != null ? `${rangeIn}–${rangeOut ?? "…"}` : "none") + dkv("loop", loopOn ? loopRange().join("–") : "off")
    + dkv("zoom", `${Math.round(vw0)}–${Math.round(vw1)} of ${t.frames}`)
    + dkv("layout", `${innerWidth}×${innerHeight} @${devicePixelRatio} · video ${$("#vwA").clientWidth}×${$("#vwA").clientHeight} · tracks ${cv.clientHeight} px · text ${Math.round(UI.ts * 100)}%${UI.focus ? " · focus" : ""}`)
    + dkv("memory", performance.memory ? (performance.memory.usedJSHeapSize / 1e6).toFixed(0) + " MB" : "-") + dkv("log", `${DBG.log.length} lines`);
}
function dbgServer() {
  const d = DBG.srv;
  if (!d) return;
  const s = d.server, b = d.build, w = d.watcher || {}, p = d.project, age = w.age_s;
  let h = dkv("server", `pid ${s.pid} · port ${s.port} · Python ${esc(s.python)} · up ${fmtDur(s.uptime_s)} · ${s.threads} threads`)
    + dkv("requests", `${s.requests} · ${s.errors} error${s.errors === 1 ? "" : "s"} · ${fmtBytes(s.bytes)} sent`, s.errors ? "warn" : "")
    + (b.restart_needed ? dkv("restart", "needed: review_server.py changed after the server started", "err") : "")
    + dkv("page", DBG.build0 && b.page !== DBG.build0 ? "changed on disk: reload to get it" : "up to date", DBG.build0 && b.page !== DBG.build0 ? "warn" : "")
    + dkv("brain", s.brain_mode === "debug" ? "debug mode (every change is logged in L7.6)" : esc(s.brain_mode || "-"))
    + dkv("watcher", age == null ? "has never checked in" : age < 20 ? `listening (checked in ${age} s ago, pid ${w.heartbeat.pid})${w.heartbeat.busy ? " · busy" : ""}` : `not listening (last seen ${fmtDur(age)} ago)`, age != null && age < 20 ? "" : "warn");
  if (p) {
    h += dkv("auto-fix", `${p.autofix.on ? "on" : "off"} for this version${p.autofix.newest ? " (the newest)" : ""}`)
      + dkv("notes", Object.entries(p.notes).map(([k, n]) => `${n} ${esc(k)}`).join(" · ") || "none")
      + dkv("job folder", esc(p.job || "not found"))
      + dkv("CapCut", esc(p.source || "-"))
      + dkv("previous", p.prev ? `render kept (${esc(p.prev.rendered)})` : "none kept yet")
      + dkv("render", Object.entries(p.timelines).map(([k, t]) => `${esc(k)} ${t.frames} f · ${t.items} items · ${esc(shortTime(t.rendered))}`).join("<br>"));
    $("#dbgfiles").innerHTML = p.files.map(f => `<div>${esc(f.name)} <span class="muted">· ${f.kb >= 1024 ? (f.kb / 1024).toFixed(1) + " MB" : f.kb + " KB"} · ${esc(shortTime(f.mtime))}</span></div>`).join("") || '<div class="muted">none</div>';
  }
  h += dkv("reports", d.reports.length ? `${d.reports.length} saved · newest ${esc(d.reports[0].file)}` : "none saved yet");
  $("#dbgserver").innerHTML = h;
  $("#dbgreqs").innerHTML = d.errors.map(e => `<div class="err"><i>${esc(e.at)}</i> ${esc(e.path)} · ${esc(e.error)}<br><i>${esc(e.trace.trim().split("\n").slice(-3).join(" ⏎ "))}</i></div>`).join("")
    + d.requests.slice(0, 120).map(r => `<div class="${r.code >= 400 ? "err" : "api"}"><i>${esc(r.at)}</i> ${r.m} ${esc(shortPath(r.path))} → ${r.code} · ${r.ms} ms${r.bytes ? " · " + fmtBytes(r.bytes) : ""}</div>`).join("")
    || '<div class="muted">No requests yet.</div>';
}
function dbgDrawLog() {   // at most four times a second
  if (dbgDrawLog.t) return;
  dbgDrawLog.t = setTimeout(() => {
    dbgDrawLog.t = 0;
    if (!DBG.on) return;
    const f = DBG.filter, rows = DBG.log.filter(x => f === "all" || x.kind === f).slice(-250).reverse(), errs = DBG.log.filter(x => x.kind === "err").length;
    $("#dbglog").innerHTML = rows.map(x => `<div class="${x.kind}"><i>${x.at}</i> ${esc(x.text)}${x.n > 1 ? ` <i>×${x.n}</i>` : ""}</div>`).join("") || '<div class="muted">Nothing yet.</div>';
    $("#dbglogn").textContent = `(${DBG.log.length} line${DBG.log.length === 1 ? "" : "s"}${errs ? `, ${errs} problem${errs === 1 ? "" : "s"}` : ""})`;
  }, 250);
}
$("#dbglogf").addEventListener("click", e => {
  const k = e.target.dataset.f;
  if (!k) return;
  if (k === "clear") { DBG.log = []; dbgDrawLog(); return; }
  DBG.filter = k; $("#dbglogf").querySelectorAll("[data-f]").forEach(x => x.classList.toggle("on", x.dataset.f === k)); dbgDrawLog();
});
async function dbgPoll() {   // the server side, every 3 s while debug mode is on
  clearTimeout(DBG.timer); DBG.timer = null;
  if (!DBG.on) return;
  try { DBG.srv = await api("/api/debug" + (projName ? "?name=" + encodeURIComponent(projName) : "")); dbgServer(); }
  catch (e) { $("#dbgserver").innerHTML = dkv("server", `not answering: ${esc(e.message)}`, "err"); }
  if (P && tl) { dbgPlayer(); dbgHud(curFrame()); }
  clearTimeout(DBG.timer);
  if (DBG.on) DBG.timer = setTimeout(dbgPoll, 3000);
}
function setDebug(on) {
  DBG.on = on; UI.debug = on; saveUI();
  document.body.classList.toggle("debug", on); document.title = on ? "peeak. · debug" : "peeak.";
  $("#dbgbtn").classList.toggle("on", on); $("#dbgbtn").title = on ? "Debug mode is on: click or press ` to turn it off" : "Debug mode (`)";
  if (on) { dbgDrawLog(); dbgPoll(); if (P && tl) { DBG.lastF = -1; update(); } }
  else { clearTimeout(DBG.timer); DBG.timer = null; if (DBG.picking) setPicking(false); }
  if (P && tl) drawLanes();
  dlog("ui", "debug mode " + (on ? "on" : "off"));
}
$("#dbgbtn").onclick = () => setDebug(!DBG.on);
// the Overlay switches (user, 2026-11-20: "add the option to turn on/off the frame, time, data, etc overlay"): the readout on
// the video, clip numbers on the tracks, frame ticks; each works with or without debug mode and is remembered
const OVL = { ovHud: "#ovhud", ovClip: "#ovclip", ovTicks: "#ovticks", ovFio: "#ovfio" };
$("#ovfio").checked = UI.ovFio !== false;   // on by default: the Frame.io comments' lines through the tracks
function setOverlay(k, on) {
  UI[k] = on; saveUI();
  $(OVL[k]).checked = on; if (k === "ovHud") $("#dbghudon").checked = on;
  document.body.classList.toggle("hudon", !!UI.ovHud);
  $("#ovlbtn").classList.toggle("on", !!(UI.ovHud || UI.ovClip || UI.ovTicks));
  if (P && tl) { if (k === "ovHud" && on) dbgHud(curFrame()); drawLanes(); }
}
for (const k in OVL) $(OVL[k]).onchange = e => setOverlay(k, e.target.checked);
$("#dbghudon").onchange = e => setOverlay("ovHud", e.target.checked);
$("#ovlbtn").onclick = e => { e.stopPropagation(); $("#ovlmenu").classList.toggle("show"); };
document.addEventListener("click", e => { if (!e.target.closest || !e.target.closest("#ovlwrap")) $("#ovlmenu").classList.remove("show"); });
document.querySelectorAll("#dbgsec details").forEach(d => {
  d.open = (UI.dbgOpen || []).includes(d.dataset.k);
  d.addEventListener("toggle", () => {
    UI.dbgOpen = [...document.querySelectorAll("#dbgsec details")].filter(x => x.open).map(x => x.dataset.k); saveUI();
    if (d.open && d.dataset.k === "log") dbgDrawLog();
    if (d.open && d.dataset.k === "player") dbgPlayer();
  });
});
// the report: your words + what is on screen + the log, saved for Claude or copied for the chat
function dbgSnapshot() {
  const f = P && tl ? curFrame() : null, qv = v.getVideoPlaybackQuality ? v.getVideoPlaybackQuality() : null, by = {};
  (P ? P.notes : []).forEach(n => by[n.status] = (by[n.status] || 0) + 1);
  return {
    project: projName, timeline: tl, frame: f, tc: f != null ? tcOf(f, fps()) : null, text: $("#dbgtext").value.trim(), parts: DBG.parts.slice(),
    client: {
      page_build: DBG.build0, url: location.href, window: [innerWidth, innerHeight], dpr: devicePixelRatio, ui: UI, browser: navigator.userAgent,
      state: { compare: cmpName || null, compare_mode: isRef() ? "reference" : $("#cmpmode").value, guides: $("#guides").value, loop: loopOn, range: [rangeIn, rangeOut],
               picked: selClip, list: listMode, note_filter: noteFilter, draw: drawMode, paused: v.paused, rate: v.playbackRate, time: +v.currentTime.toFixed(3),
               zoom: [Math.round(vw0), Math.round(vw1)] },
      video: { ready: v.readyState, network: v.networkState, size: [v.videoWidth, v.videoHeight], dropped: qv ? [qv.droppedVideoFrames, qv.totalVideoFrames] : null,
               seek_ms: Math.round(DBG.seekMs), seeks: DBG.seeks, slow_seeks: DBG.slowSeeks, tracks_ms: +DBG.lanesMs.toFixed(1) },
      autofix: P ? P.autofix : null, notes: by,
    },
    at_frame: f != null ? itemsAt(f).map(i => ({ track: i.track_name, a: i.a, b: i.b, label: i.label, src: i.src, seg: i.seg })) : [],
    log: DBG.log.slice(-300),
  };
}
function dbgText(s) {   // the same report as plain text, for the chat
  const c = s.client, st = c.state, L = [`peeak. debug report · ${new Date().toLocaleString()}`, `${s.project || "-"} · ${s.timeline || "-"} · frame ${s.frame} (${s.tc})`];
  if (s.text) L.push("", "Note: " + s.text);
  if (s.parts.length) L.push("Parts: " + s.parts.join(", "));
  L.push("", "At this frame:", ...s.at_frame.map(i => `  ${i.track} f ${i.a}-${i.b - 1} · ${String(i.label || "").replace(/\n/g, " / ")}${i.src != null ? " · source " + i.src : ""}`));
  L.push("", `Player: window ${c.window.join("x")} @${c.dpr} · compare ${st.compare || "off"} · guides ${st.guides} · loop ${st.loop ? "on" : "off"} · picked ${st.picked || "-"} · ${st.paused ? "paused" : "playing"} at ${st.time} s`);
  L.push(`Video: ready ${c.video.ready} · dropped ${c.video.dropped ? c.video.dropped.join("/") : "-"} · seek ${c.video.seek_ms} ms (${c.video.slow_seeks} slow of ${c.video.seeks}) · tracks ${c.video.tracks_ms} ms`);
  if (DBG.srv) { const sv = DBG.srv.server; L.push(`Server: pid ${sv.pid} · up ${fmtDur(sv.uptime_s)} · ${sv.requests} requests · ${sv.errors} errors${DBG.srv.build.restart_needed ? " · RESTART NEEDED" : ""}`); }
  L.push("", "Log (newest last):", ...s.log.slice(-60).map(x => `  ${x.at} ${x.kind} ${x.text}${x.n > 1 ? " ×" + x.n : ""}`));
  return L.join("\n");
}
$("#dbgsave").onclick = async () => {
  const s = dbgSnapshot(), out = $("#dbgsaved");
  if (!s.text && !s.parts.length) { $("#dbgtext").focus(); out.textContent = "Write what's wrong or what you want first (or point at a part with 🎯)."; return; }
  try {
    const r = await api("/api/debug/report", s);
    out.textContent = `Saved as ${r.file}. Tell Claude “check my debug reports”.`;
    $("#dbgtext").value = ""; DBG.parts = []; dlog("state", "report saved: " + r.file); dbgPoll();
  } catch (e) { out.textContent = `Not saved: ${e.message}. Your words are still in the box.`; }
};
$("#dbgcopy").onclick = async () => {
  const txt = dbgText(dbgSnapshot());
  try { await navigator.clipboard.writeText(txt); toast("Report copied: paste it in the chat", 2600); }
  catch (e) {
    const ta = document.createElement("textarea"); ta.value = txt; document.body.appendChild(ta); ta.select();
    try { document.execCommand("copy"); toast("Report copied: paste it in the chat", 2600); } catch (e2) { toast("Couldn't copy the report", 3000); }
    ta.remove();
  }
};
$("#dbgtext").addEventListener("keydown", e => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); $("#dbgsave").click(); } });
// 🎯 Name parts: point at any part of the screen to see what it's called; a click adds the name to your report
const PARTS = [
  ["#dbghud", "Readout on the video"], ["#hover", "Hover preview"], ["#toast", "Message pop-up"], ["#keys .box", "Keys sheet"],
  ["#proj", "Project menu"], ["#rendered", "Render time"], ["#banner", "“New render ready” button"], ["#updbanner", "“Player updated” button"],
  ["#cmp", "Compare menu"], ["#cmpmode", "Side by side / wipe menu"], ["#guides", "Guides menu"], ["#drawbtn", "Draw button"], ["#afbtn", "Auto-fix switch"],
  ["#chimebtn", "Chime button"], ["#tsbtn", "Text size button"], ["#focusbtn", "Focus mode button"], ["#keysbtn", "Keys button"], ["#dbgbtn", "Debug button"],
  [".logo", "Logo"], ["header", "Top bar"],
  [".rt", "Timeline tab"], ["#rail", "Timeline rail"], ["#rscrub", "Reference scrub bar"], ["#refnote", "Reference message"], ["#drawbar", "Drawing tools"],
  ["#cliptag", "Picked clip tag"], ["#labA", "Left video label"], ["#labB", "Right video label"], ["#labB2", "Right video label"], ["#wipe", "Wipe handle"],
  ["#nomatch", "“Not in the other version” message"], ["#vwB", "Right video (compare or reference)"], ["#vwA", "Video"],
  ["#play", "Play button"], ["#back", "One frame back button"], ["#fwd", "One frame forward button"], ["#tc", "Timecode"], ["#fr", "Frame counter"],
  ["#shuttle", "J / L speed readout"], ["#loopbtn", "Loop button"], ["#rlink", "Ref linked button"], ["#ralign", "Align ref here button"], ["#rhear", "Hear ref button"],
  ["#rtime", "Reference time"], ["#refbar", "Reference buttons"], ["#range", "Range readout"], ["#rate", "Speed menu"], [".ctl", "Play controls"],
  ["#split", "Track height bar"], ["#cv", "Tracks"], ["#zoomtxt", "Zoom readout"], ["#tlpos", "Timeline position slider"], ["#zoomin", "Zoom in button"], ["#zoomout", "Zoom out button"],
  ["#snapbtn", "Snap button"], ["#fit", "Fit button"], ["#iss", "Issues on clips menu"], ["#lanebar", "Track tools"],
  ["#ovlbtn", "Overlay button"], ["#ovlmenu", "Overlay menu"], ["#exportbtn", "Export button"], ["#sendbtn", "Send to Claude button"],
  ["#jobstrip", "Export and fix progress"], ["#asksheet .box", "Confirm box"], [".wfbar", "Fix warnings bar"],
  ["#afstrip", "Auto-fix strip"], ["#clipsec .acts", "Picked clip buttons"], ["#clipsec .iss", "Picked clip issues"], ["#clipsec", "Picked clip panel"], ["#now", "On screen panel"],
  ["#ntext", "Note box"], ["#nall", "“Every timeline” tick box"], ["#nsave", "Add note button"], ["#composer", "Note panel"], ["#cbox .cmode", "Note / Ask peeak. switch"],
  [".ltabs", "Notes / Review tabs"], ["#filters", "List filters"], [".note .acts", "Note card buttons"], [".note .thread", "Claude's reply"], [".nthumb", "Note picture"],
  [".scard .schk", "Strategist pre-check"], [".scard", "Strategist card"], [".sprof", "Strategist profile"], ["#hstrq", "Strategists search"], ["#haccstr", "Strategists tab"],
  [".note", "Note card"], [".mk .acts", "Marker buttons"], [".mk", "Review marker card"], ["#list", "Notes list"], ["#dbgsec", "Debug panel"], ["#right", "Side panel"],
];
function laneName(e) {   // which lane of the tracks the mouse is on
  const r = cv.getBoundingClientRect(), y = e.clientY - r.top, x = e.clientX - r.left;
  if (y < RULER) return " · ruler";
  const L = layout.find(l => y >= l.y - 1 && y <= l.y + l.h + GAP);
  return L ? ` · ${L.kind === "track" ? L.tr[0] : L.kind.toUpperCase()} lane${x < GUT ? " (its name)" : ""}` : "";
}
function partName(el, e) {
  for (let x = el; x && x.nodeType === 1 && x !== document.body; x = x.parentElement) {
    const p = PARTS.find(([s]) => x.matches(s));
    if (p) return { el: x, name: p[1] + (p[0] === "#cv" && e ? laneName(e) : "") + (p[0] === ".rt" ? " " + x.dataset.t : "") };
  }
  return null;
}
function setPicking(on) {
  DBG.picking = on; document.body.classList.toggle("picking", on); $("#dbgpickbtn").classList.toggle("on", on);
  if (!on) $("#dbgpick").style.display = "none";
  toast(on ? "Point at any part of the screen to see its name · a click adds it to your report · Esc stops" : "Stopped naming parts", 2800);
}
$("#dbgpickbtn").onclick = () => setPicking(!DBG.picking);
document.addEventListener("mousemove", e => {
  if (!DBG.picking) return;
  const box = $("#dbgpick"), p = e.target.closest && !e.target.closest("#dbgsec") ? partName(e.target, e) : null;
  if (!p) { box.style.display = "none"; return; }
  const r = p.el.getBoundingClientRect(), lab = box.firstChild, inside = r.top < 28;
  Object.assign(box.style, { display: "block", left: r.left - 2 + "px", top: r.top - 2 + "px", width: r.width + 4 + "px", height: r.height + 4 + "px" });
  lab.textContent = p.name; lab.style.top = inside ? "3px" : "-23px"; lab.style.left = inside ? "3px" : "-2px";
}, true);
["mousedown", "mouseup", "dblclick"].forEach(t => document.addEventListener(t, e => { if (DBG.picking && e.target.closest && !e.target.closest("#dbgsec")) { e.preventDefault(); e.stopPropagation(); } }, true));
document.addEventListener("click", e => {
  if (!DBG.picking || !e.target.closest || e.target.closest("#dbgsec")) return;
  e.preventDefault(); e.stopPropagation();
  const p = partName(e.target, e);
  if (!p) return;
  DBG.parts.push(p.name);
  const t = $("#dbgtext"); t.value = (t.value.trim() ? t.value.replace(/\s*$/, " ") : "") + `[${p.name}] `;
  toast(`Added “${p.name}” to your report`, 1800);
}, true);
// Try it: the chime and the auto-fix strips with sample notes that live only on this page
$("#dbgtry").addEventListener("click", e => {
  const k = e.target.dataset.t;
  if (!k) return;
  if (k === "chime") { chime(true); toast("Played the chime. Nothing heard? Check the volume; browsers keep sound off until you click once in the window.", 4500); return; }
  if (k === "cooking") { CK.sample(); toast("Three sample jobs are cooking in the corner (Customization switches one card / a card per job)", 3200); return; }
  demoStrip(k);
});
function demoStrip(kind) {
  if (!P || !tl) return;
  const f = curFrame(), d = new Date(), st = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  const base = { id: "sample", timeline: tl, frame: f, tc: tcOf(f, fps()), text: "Sample note", scope: "all", reply: "" };
  const fake = kind === "progress" ? { ...base, status: "working", progress: { step: 2, of: 5, text: `Fixing in CapCut (v${verNum(projName) + 1})`, at: st } }
    : kind === "done" ? { ...base, status: "done", status_at: st, reply: "Sample reply" } : { ...base, status: "open" };
  const keepNotes = P.notes, keepAf = P.autofix;
  P.notes = [fake];
  if (kind === "deaf") P.autofix = { ...(keepAf || {}), on: true, listening: false };
  delete doneShown.sample;
  try { drawAutofix(); } finally { P.notes = keepNotes; P.autofix = keepAf; }
  $("#afstrip").querySelectorAll("button").forEach(b => b.onclick = () => toast("Sample only: nothing happens", 1800));
  DBG.demoUntil = Date.now() + 10000;
  if (kind === "done" && UI.chime) chime(true);
  toast("Sample strip for 10 seconds; nothing is saved", 2600);
  setTimeout(() => { if (Date.now() >= DBG.demoUntil) drawAutofix(); }, 10100);
}
$("#updbanner").onclick = () => { const f = P && tl ? curFrame() : 0; location.href = `?project=${encodeURIComponent(projName || "")}&timeline=${encodeURIComponent(tl || "")}&f=${f}${$("#home").classList.contains("show") ? "&home=1" : ""}`; };

applyUI();
for (const k in OVL) $(OVL[k]).checked = !!UI[k];
$("#dbghudon").checked = !!UI.ovHud; document.body.classList.toggle("hudon", !!UI.ovHud);
$("#ovlbtn").classList.toggle("on", !!(UI.ovHud || UI.ovClip || UI.ovTicks));
setSnap(UI.snap !== false);
if (UI.debug || q.get("debug") === "1") setDebug(true);