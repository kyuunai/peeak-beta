// ---------- transport ----------
$("#proj").onchange = e => { tl = null; selMk = selNote = null; selClip = null; loadProject(e.target.value); };
function togglePlay() { if (shuttle) { stopShuttle(); v.pause(); return; } v.paused ? v.play().catch(() => {}) : v.pause(); }
$("#play").onclick = togglePlay;
$("#back").onclick = () => { stopShuttle(); v.pause(); seekFrame(curFrame() - 1); };
$("#fwd").onclick = () => { stopShuttle(); v.pause(); seekFrame(curFrame() + 1); };
$("#rate").onchange = e => { stopShuttle(); v.playbackRate = +e.target.value; vB.playbackRate = +e.target.value; };
$("#loopbtn").onclick = () => setLoop(!loopOn);
v.addEventListener("play", () => {
  $("#play").textContent = "❚❚"; if (drawMode) setDraw(false);
  if (loopOn && P && tl) { const [a, b] = loopRange(), f = curFrame(); if (f < a || f >= b - 1) v.currentTime = (a + 0.5) / fps(); }
});
v.addEventListener("pause", () => { $("#play").textContent = "▶"; vB.pause(); update(); });
v.addEventListener("seeked", () => update());
v.addEventListener("click", togglePlay);
vB.addEventListener("click", () => { if (isRef() && !refLinked) { vB.paused ? vB.play().catch(() => {}) : vB.pause(); } else togglePlay(); });
function checkLoop(f) {   // the loop and "Play clip" end; checked on every frame and on timeupdate (frame callbacks pause in a hidden window)
  if (v.paused || !P || !tl) return;
  if (loopOn) { const [a, b] = loopRange(); if (f >= b - 1) v.currentTime = (a + 0.5) / fps(); }
  else if (clipPlay && f >= clipPlay.b - 1) { v.pause(); clipPlay = null; }
}
const tick = () => {
  v.requestVideoFrameCallback ? v.requestVideoFrameCallback(tick) : requestAnimationFrame(tick);   // first: a throw below can't stop it
  if (P && tl && T()) { try { const f = curFrame(); checkLoop(f); follow(f); update(f); } catch (e) {} }
};
v.requestVideoFrameCallback ? v.requestVideoFrameCallback(tick) : requestAnimationFrame(tick);
v.addEventListener("timeupdate", () => { if (P && tl) checkLoop(curFrame()); update(); });
// J / K / L, the way editors scrub: L forward, J backward, again for 2x and 4x, K stops
function drawShuttle() { const s = $("#shuttle"); s.style.display = shuttle && shuttle !== 1 ? "inline-block" : "none"; s.textContent = shuttle < 0 ? `◀◀ ${-shuttle}×` : `▶▶ ${shuttle}×`; }
function stopShuttle() {
  if (!shuttle) return;
  shuttle = 0; if (revRaf) { clearTimeout(revRaf); revRaf = null; }
  v.playbackRate = +$("#rate").value; vB.playbackRate = v.playbackRate; drawShuttle();
}
function shuttleL() {
  if (revRaf) { clearTimeout(revRaf); revRaf = null; }
  shuttle = shuttle > 0 && !v.paused ? Math.min(4, shuttle * 2) : 1;
  v.playbackRate = shuttle * +$("#rate").value; vB.playbackRate = v.playbackRate; v.play().catch(() => {}); drawShuttle();
}
function revTick() {   // backward play: browsers can't play video in reverse, so step back about 25 times a second
  if (shuttle >= 0) { revRaf = null; return; }
  const now = performance.now();
  if (revLast) revT = Math.max(0, revT + shuttle * +$("#rate").value * (now - revLast) / 1000);
  revLast = now;
  if (!v.seeking) v.currentTime = revT;
  if (revT <= 0) { stopShuttle(); return; }
  revRaf = setTimeout(revTick, 40);
}
function shuttleJ() {
  const wasRev = shuttle < 0;
  if (!v.paused) v.pause();
  v.playbackRate = +$("#rate").value;
  shuttle = wasRev ? Math.max(-4, shuttle * 2) : -1;
  if (!wasRev) { revT = v.currentTime; revLast = 0; }
  if (!revRaf) revRaf = setTimeout(revTick, 0);
  drawShuttle();
}
// loop: the I-O range, else the picked clip, else the whole timeline
function loopRange() {
  if (rangeIn != null && rangeOut != null) return [rangeIn, rangeOut + 1];
  const c = CLIPS.find(x => x.id === selClip);
  return c ? [c.it.a, c.it.b] : [0, T().frames];
}
function setLoop(on) {
  loopOn = on; $("#loopbtn").classList.toggle("on", on);
  const r = P && tl ? loopRange() : null;
  $("#loopbtn").title = on && r ? `Looping ${tcOf(r[0], fps())} – ${tcOf(r[1] - 1, fps())} (R turns it off)` : "Loop the I–O range, else the picked clip, else the timeline (R)";
  if (P && tl) { drawClipPanel(); drawPlayhead(curFrame()); }
}
// the reference's own scrub bar, in place of the browser's video controls
function updScrub() {
  if (!isRef() || !isFinite(vB.duration) || !vB.duration) return;
  const p = Math.max(0, Math.min(1, vB.currentTime / vB.duration));
  $("#rsfill").style.width = p * 100 + "%"; $("#rsknob").style.left = p * 100 + "%";
}
let rsDrag = false;
const rsSeek = e => { const r = $("#rscrub").getBoundingClientRect(); vB.currentTime = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * vB.duration; updScrub(); };
$("#rscrub").addEventListener("mousedown", e => { if (!isFinite(vB.duration)) return; rsDrag = true; e.preventDefault(); e.stopPropagation(); rsSeek(e); });
$("#rscrub").addEventListener("click", e => e.stopPropagation());
addEventListener("mousemove", e => { if (rsDrag) rsSeek(e); });
addEventListener("mouseup", () => { rsDrag = false; });
vB.addEventListener("timeupdate", updScrub);
// layout: focus mode, text size, chime, the keys sheet
function applyUI() {
  document.documentElement.style.setProperty("--ts", UI.ts);
  document.body.classList.toggle("focus", !!UI.focus);
  $("#focusbtn").classList.toggle("on", !!UI.focus); $("#focusbtn").title = UI.focus ? "Show the side panel (\\)" : "Focus mode: hide the side panel (\\)";
  $("#sidetog").textContent = UI.focus ? "‹" : "›"; $("#sidetog").title = UI.focus ? "Show the notes panel (\\)" : "Hide the notes panel (\\)";
  $("#chimeico").textContent = UI.chime ? "🔔" : "🔕"; $("#chimebtn").title = `Notifications (sound ${UI.chime ? "on" : "off"})`;
  $("#notifsound").textContent = `Sound: ${UI.chime ? "on" : "off"}`; $("#notifsound").classList.toggle("on", !!UI.chime);
  $("#tsbtn").title = `Text size ${Math.round(UI.ts * 100)}%: click for bigger`; $("#tsval").textContent = Math.round(UI.ts * 100) + "%";
  $("#focustxt").textContent = UI.focus ? "Show the notes panel" : "Hide the notes panel";
}
function setFocus(on) { UI.focus = on; if (!on) document.body.classList.remove("composing"); saveUI(); applyUI(); }
$("#focusbtn").onclick = () => setFocus(!UI.focus);
$("#sidetog").onclick = () => { setFocus(!UI.focus); requestAnimationFrame(() => { if (P && tl) { drawLanes(); drawOverlay(curFrame()); } }); };
$("#chimebtn").onclick = ev => { ev.stopPropagation(); notifOpen(!$("#notifmenu").classList.contains("show")); };
$("#notifsound").onclick = () => { UI.chime = !UI.chime; saveUI(); applyUI(); if (inApp()) try { window.pywebview.api.set_ping(UI.chime); } catch (e) {}
  if (UI.chime) chime(true); toast(UI.chime ? (inApp() ? "Ping on: a sound and a notification when a fix or a revision is done" : "Chime on: you'll hear it when a fix is ready") : (inApp() ? "Ping off" : "Chime off"), 2600); };
$("#tsbtn").onclick = () => { const s = [1, 1.15, 1.3]; UI.ts = s[(s.indexOf(UI.ts) + 1) % s.length]; saveUI(); applyUI(); toast(`Text size ${Math.round(UI.ts * 100)}%`, 1500); if (P && tl) { drawLanes(); update(); } };
$("#keysbtn").onclick = () => { $("#keys").classList.add("show"); drawKeys(); };
$("#keyreset").onclick = () => { UI.keys = {}; KEYCAP.on = null; saveUI(); drawKeys(); toast("Keys are back to the defaults", 1800); };
$("#keys").addEventListener("click", e => { if (e.target === $("#keys") || e.target.hasAttribute("data-close")) $("#keys").classList.remove("show"); });
$("#ntext").addEventListener("blur", () => setTimeout(() => { if (!$("#composer").contains(document.activeElement)) document.body.classList.remove("composing"); }, 200));
addEventListener("keydown", e => {
  if ($("#asksheet").classList.contains("show")) { if (e.key === "Escape") $("#asksheet").classList.remove("show"); return; }
  if (e.key === "Escape" && $("#keys").classList.contains("show")) { $("#keys").classList.remove("show"); return; }
  if (e.key === "Escape" && DBG.picking) { setPicking(false); return; }
  if (e.target.tagName === "TEXTAREA" || e.target.tagName === "SELECT" || e.target.tagName === "INPUT") return;
  if (KEYCAP.on) return;                                    // the Keys sheet is waiting for a new key
  const onHome = $("#home").classList.contains("show");     // the menu covers the player: only the page-wide keys (no needsP) work
  if ((e.key === "z" || e.key === "Z") && (e.ctrlKey || e.metaKey)) { if (P && drawMode && !onHome) { e.preventDefault(); draft.pop(); drawInfo(); drawOverlay(curFrame()); } return; }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const act = keyAction(e);
  if (!act) return;
  const a = KEY_ACTIONS.find(x => x.id === act);
  if (a.needsP && (!P || onHome)) return;
  if (a.prevent) e.preventDefault();
  a.run(e);
});
// ---------- your own keys (user, 2026-11-23: "customize the hotkeys too, where me and my friends can remap any of the
// buttons so that it fits our style"): every player action has a name and a default key; changes live on this PC
// (UI.keys, in the app's own storage). ? opens the Keys sheet: click a key, press the new one; a key already in use swaps. ----------
const KEY_ACTIONS = [
  { id: "play", label: "Play / pause", def: "Space", prevent: true, needsP: true, run: () => togglePlay() },
  { id: "stop", label: "Stop", def: "k", needsP: true, run: () => { stopShuttle(); v.pause(); } },
  { id: "fwd", label: "Play forward · again for 2× and 4×", def: "l", needsP: true, run: () => shuttleL() },
  { id: "back", label: "Play backward · again for 2× and 4×", def: "j", needsP: true, run: () => shuttleJ() },
  { id: "prevf", label: "One frame back (with Shift: one second)", def: "ArrowLeft", prevent: true, needsP: true, run: e => { stopShuttle(); v.pause(); seekFrame(curFrame() - (e.shiftKey ? Math.round(fps()) : 1)); } },
  { id: "nextf", label: "One frame forward (with Shift: one second)", def: "ArrowRight", prevent: true, needsP: true, run: e => { stopShuttle(); v.pause(); seekFrame(curFrame() + (e.shiftKey ? Math.round(fps()) : 1)); } },
  { id: "start", label: "Start of the timeline", def: "Home", prevent: true, needsP: true, run: () => { stopShuttle(); v.pause(); seekFrame(0); } },
  { id: "end", label: "End of the timeline", def: "End", prevent: true, needsP: true, run: () => { stopShuttle(); v.pause(); seekFrame(T().frames - 1); } },
  { id: "prevc", label: "Previous clip on the track", def: "ArrowUp", prevent: true, needsP: true, run: () => { stopShuttle(); stepClip(-1); } },
  { id: "nextc", label: "Next clip on the track", def: "ArrowDown", prevent: true, needsP: true, run: () => { stopShuttle(); stepClip(1); } },
  { id: "unpick", label: "Unpick the clip", def: "Escape", needsP: true, run: () => { selClip = null; clipPlay = null; drawLanes(); drawClipPanel(); update(); } },
  { id: "in", label: "Range in", def: "i", needsP: true, run: () => { rangeIn = curFrame(); rangeOut = null; update(); } },
  { id: "out", label: "Range out", def: "o", needsP: true, run: () => { if (rangeIn != null && curFrame() > rangeIn) rangeOut = curFrame(); update(); } },
  { id: "clear", label: "Clear the range", def: "x", needsP: true, run: () => { rangeIn = rangeOut = null; update(); } },
  { id: "loop", label: "Loop the range, the picked clip or the timeline", def: "r", needsP: true, run: () => { setLoop(!loopOn); toast(loopOn ? "Loop on" : "Loop off", 1200); } },
  { id: "note", label: "Write a note (Enter saves)", def: "n", prevent: true, needsP: true, run: () => { if (UI.focus) document.body.classList.add("composing"); setCMode("note"); $("#ntext").focus(); } },
  { id: "draw", label: "Draw on the frame (Ctrl+Z undoes a mark)", def: "d", needsP: true, run: () => setDraw(!drawMode) },
  { id: "guides", label: "Cycle the guides", def: "g", needsP: true, run: () => { const s = $("#guides"), i = s.selectedIndex; s.selectedIndex = (i + 1) % s.options.length; drawOverlay(curFrame()); } },
  { id: "fit", label: "Fit the tracks to the whole timeline", def: "f", needsP: true, run: () => { vw0 = 0; vw1 = T().frames; drawLanes(); } },
  { id: "zin", label: "Zoom the tracks in", def: "=", alt: ["+"], prevent: true, needsP: true, run: () => zoomBy(0.6) },
  { id: "zout", label: "Zoom the tracks out", def: "-", alt: ["_"], prevent: true, needsP: true, run: () => zoomBy(1 / 0.6) },
  { id: "readout", label: "Frame / time readout on the video", def: "h", needsP: true, run: () => { setOverlay("ovHud", !UI.ovHud); toast(UI.ovHud ? "Readout on" : "Readout off", 1200); } },
  { id: "snap", label: "Snap the playhead to clip edges", def: "s", needsP: true, run: () => $("#snapbtn").click() },
  { id: "prevtl", label: "Previous timeline", def: "[", needsP: true, run: () => { const o = P.order || Object.keys(P.timelines), i = o.indexOf(tl); setTimeline(o[(i + o.length - 1) % o.length]); } },
  { id: "nexttl", label: "Next timeline", def: "]", needsP: true, run: () => { const o = P.order || Object.keys(P.timelines), i = o.indexOf(tl); setTimeline(o[(i + 1) % o.length]); } },
  { id: "focus", label: "Focus mode: hide the side panel", def: "\\", needsP: true, run: () => setFocus(!UI.focus) },
  { id: "palette", label: "Colour palette (↑ ↓ preview, Enter keeps)", def: "p", prevent: true, run: () => palOpen(true) },
  { id: "tools", label: "Tools menu", def: "t", prevent: true, run: () => toolsOpen(!toolsIsOpen()) },
  { id: "amb", label: "Ambient sound on / off", def: "m", run: () => $("#ambbtn").click() },
  { id: "debug", label: "Debug mode", def: "`", prevent: true, run: () => setDebug(!DBG.on) },
  { id: "keys", label: "This Keys sheet", def: "?", run: () => { $("#keys").classList.toggle("show"); if ($("#keys").classList.contains("show")) drawKeys(); } },
];
const KEYCAP = { on: null };
function keyName(e) { if (e.key === " ") return "Space"; return e.key.length === 1 ? e.key.toLowerCase() : e.key; }
function keyOf(id) { const a = KEY_ACTIONS.find(x => x.id === id); return (UI.keys && UI.keys[id]) || a.def; }
function keyAction(e) {
  const k = keyName(e);
  for (const a of KEY_ACTIONS) if (keyOf(a.id) === k) return a.id;
  for (const a of KEY_ACTIONS) if (!(UI.keys && UI.keys[a.id]) && (a.alt || []).includes(k)) return a.id;   // + and _ while the defaults stand
  if (e.code === "Backquote" && keyOf("debug") === "`") return "debug";
  return null;
}
const KEY_LOOK = { Space: "Space", ArrowLeft: "←", ArrowRight: "→", ArrowUp: "↑", ArrowDown: "↓", Escape: "Esc", Home: "Home", End: "End", PageUp: "PgUp", PageDown: "PgDn", Enter: "Enter", Tab: "Tab", Backspace: "⌫", Delete: "Del" };
const keyLook = k => KEY_LOOK[k] || (k.length === 1 ? k.toUpperCase() : k);
function drawKeys() {
  const box = $("#keys .keys");
  const changed = Object.keys(UI.keys || {}).length;
  box.className = "keys keyedit";
  box.innerHTML = KEY_ACTIONS.map(a => { const k = keyOf(a.id), mine = UI.keys && UI.keys[a.id];
    return `<div class="kact">${esc(a.label)}</div><button class="kchip${mine ? " mine" : ""}${KEYCAP.on === a.id ? " wait" : ""}" data-kid="${a.id}" title="Click, then press the key you want">${KEYCAP.on === a.id ? "press a key…" : esc(keyLook(k))}</button>`; }).join("");
  $("#keyreset").style.display = changed ? "" : "none";
  box.querySelectorAll("[data-kid]").forEach(b => b.onclick = () => { KEYCAP.on = KEYCAP.on === b.dataset.kid ? null : b.dataset.kid; drawKeys(); });
}
addEventListener("keydown", e => {   // the Keys sheet waiting for a new key: it takes this one (Esc cancels)
  if (!KEYCAP.on) return;
  if (!$("#keys").classList.contains("show")) { KEYCAP.on = null; return; }   // the sheet was closed while it waited
  if (["Shift", "Control", "Alt", "Meta", "CapsLock"].includes(e.key)) return;
  e.preventDefault(); e.stopImmediatePropagation();
  const id = KEYCAP.on; KEYCAP.on = null;
  if (e.key === "Escape") return drawKeys();
  const k = keyName(e), was = keyOf(id);
  UI.keys = UI.keys || {};
  const other = KEY_ACTIONS.find(a => a.id !== id && keyOf(a.id) === k);
  if (other) UI.keys[other.id] = was;                       // the key was taken: the two swap
  UI.keys[id] = k;
  for (const a of KEY_ACTIONS) if (UI.keys[a.id] === a.def) delete UI.keys[a.id];
  saveUI(); drawKeys();
  toast(other ? `${keyLook(k)} is now “${KEY_ACTIONS.find(a => a.id === id).label}”; “${other.label}” moved to ${keyLook(was)}` : `${keyLook(k)} is now “${KEY_ACTIONS.find(a => a.id === id).label}”`, 3200);
}, true);