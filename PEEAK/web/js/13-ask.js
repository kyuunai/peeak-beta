// ---------- Ask peeak. (2026-11-23, user: "start making the video AI editor or an AI itself inside Peak"): talk to peeak.'s AI
// editor about the frame on screen. Ask = a read-only answer; Do it = the change in V1 by the fast lane, then fresh previews.
// The conversation lives in previews\<project>\chat.json (peeak_editor_ai.py); the file watcher's peeakfiles event redraws it.
const ASK = { proj: null, data: null, t: 0, busy: false };
async function askLoad() {
  if (!projName || !$("#asksec")) return;
  if (ASK.proj !== projName) { ASK.proj = projName; ASK.data = null; drawAsk(); }
  try { ASK.data = await api("/api/ask?name=" + encodeURIComponent(projName)); } catch (e) { return; }
  drawAsk();
}
// peeak.'s replies come in light markdown: **bold**, `code` and "- " bullets, drawn after escaping (never raw HTML)
const askMd = t => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>")
  .replace(/^(\s*)- (.*)$/gm, (m, sp, x) => `<span class="askli" style="margin-left:${sp.length * 6}px">• ${x}</span>`);
function drawAsk() {
  const log = $("#asklog"); if (!log) return;
  const ms = (ASK.data && ASK.data.messages) || [];
  if (!ms.length) { log.innerHTML = `<div class="muted askempty">Pause on a moment and ask. peeak. knows this job's memory, the strategist's notes and what's on every track here.</div>`; }
  else log.innerHTML = ms.map(m => `<div class="askm ${m.role} ${m.state || ""}">
      <div class="askh">${m.role === "user" ? (m.mode === "do" ? "You · change" : "You · question") : "peeak."}<small>${esc(m.tc ? m.timeline + " " + m.tc : String(m.at || "").slice(11, 16))}</small></div>
      <div class="askb">${m.state === "working" ? `<span class="wdot"></span>${esc(m.live || "Working…")}` : (m.role === "peeak" ? askMd(m.text || "") : esc(m.text || ""))}</div></div>`).join("");
  log.scrollTop = log.scrollHeight;
  const working = ms.some(m => m.state === "working");
  ["#askq", "#askdo"].forEach(s => { const b = $(s); if (b) b.disabled = working || ASK.busy; });
  clearTimeout(ASK.t);
  if (working) ASK.t = setTimeout(askLoad, 2500);       // the watcher pushes too; this is the safety net
}
async function askSend(mode) {
  const ta = $("#asktext"), text = (ta.value || "").trim();
  if (!text) return toast("Type a question or a change first", 2500);
  if (!projName || !tl) return;
  if (mode === "do" && !confirm("peeak. will change the CapCut project V1 in place, then re-render the previews. Go?")) return;
  ASK.busy = true; drawAsk();
  const r = await api("/api/ask", { project: projName, timeline: tl, frame: curFrame(), text, mode }).catch(e => ({ ok: false, error: e.message }));
  ASK.busy = false;
  if (!r.ok) { drawAsk(); return toast(r.error || "Couldn't send it", 5000); }
  ta.value = ""; askLoad();
}
(function askWire() {
  const ta = $("#asktext"); if (!ta) return;
  ta.addEventListener("keydown", e => {
    e.stopPropagation();                                 // not the player's shortcuts
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); askSend(e.ctrlKey ? "do" : "ask"); }
  });
  $("#askq").onclick = () => askSend("ask");
  $("#askdo").onclick = () => askSend("do");
  $("#askclear").onclick = async () => {
    if (!projName || !confirm("Clear this video's conversation with peeak.? (peeak.'s memory of the job keeps what happened)")) return;
    const r = await api("/api/ask/clear", { project: projName }).catch(e => ({ ok: false, error: e.message }));
    if (!r.ok) return toast(r.error || "Couldn't clear it", 3000); askLoad();
  };
})();
// the timecode it will ask about follows the playhead; the conversation follows the project
setInterval(() => {
  if (peeakAway() || !projName || !tl || !$("#asksec")) return;
  try { const at = $("#askat"), s = tcOf(curFrame(), fps()); if (at.textContent !== s) at.textContent = s; } catch (e) {}
  if (ASK.proj !== projName) askLoad();
}, 500);
addEventListener("peeakfiles", () => { if (projName) { clearTimeout(ASK.t); ASK.t = setTimeout(askLoad, 400); } });
