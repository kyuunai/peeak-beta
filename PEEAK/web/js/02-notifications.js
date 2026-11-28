// ---------- notifications (user, 2026-11-21: "a notification feature ... when a job is done, a revision is done, something new
// is being added to the news tab, etc. anything related to the process of making the video"): the server's feed
// (peeak_notify.py) under the bell and in News. The app pings for them (also hidden in the tray); a plain browser chimes
// while the page is open. ----------
const NOTIF = { items: [], newest: null, polled: null };
const NICON = { done: "✓", ask: "✋", warn: "⚠", new: "✦", start: "▶", info: "•" };
const notifSeen = () => { try { return localStorage.getItem("peeak.notifseen") || ""; } catch (e) { return ""; } };
function notifMarkSeen() { if (!NOTIF.newest) return; try { localStorage.setItem("peeak.notifseen", NOTIF.newest); } catch (e) {} drawNotifBadge(); }
function agoText(at) {
  const t = Date.parse((at || "").replace(" ", "T"));
  if (!t) return "";
  const s = (Date.now() - t) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return new Date(t).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}
function notifRows(items, seen) {
  return items.map(n => `<div class="nrow ${esc(n.level || "info")}${n.id > seen ? " unseen" : ""}" data-p="${esc(n.project || "")}" title="${esc(n.at || "")}">
    <i>${NICON[n.level] || "•"}</i><div class="nt"><b>${esc(n.title)}</b>${n.text ? `<span>${esc(n.text)}</span>` : ""}</div><em>${agoText(n.at)}</em></div>`).join("");
}
function wireRows(box) {   // a line about a version opens it
  box.querySelectorAll(".nrow").forEach(r => r.onclick = () => {
    const p = r.dataset.p;
    if (!p || !PROJECTS.some(x => x.name === p)) return;
    notifOpen(false);
    if ($("#home").classList.contains("show")) showHome(false);
    if (p !== projName) openProject(p);
  });
}
function drawNotifBadge() {
  const seen = notifSeen(), n = NOTIF.items.filter(i => i.id > seen).length, b = $("#notifbadge");
  b.textContent = n > 9 ? "9+" : String(n); b.classList.toggle("on", n > 0);
}
function drawNotifMenu() {
  const box = $("#notiflist");
  box.innerHTML = NOTIF.items.length ? notifRows(NOTIF.items.slice(0, 40), notifSeen())
    : `<div class="muted" style="padding:14px 10px">Nothing yet. Fixes, revisions, new jobs, Frame.io comments and exports show up here.</div>`;
  wireRows(box);
}
function notifOpen(on) {
  const m = $("#notifmenu");
  if (on) {
    const r = $("#chimebtn").getBoundingClientRect();
    m.style.top = `${Math.round(r.bottom + 8)}px`; m.style.right = `${Math.max(8, Math.round(innerWidth - r.right))}px`;
    drawNotifMenu(); m.classList.add("show"); notifMarkSeen();   // the dots show what was new this time; the badge clears
  } else m.classList.remove("show");
}
document.addEventListener("click", e => { if ($("#notifmenu").classList.contains("show") && !e.target.closest("#notifmenu,#chimebtn")) notifOpen(false); });
document.addEventListener("keydown", e => { if (e.key === "Escape" && $("#notifmenu").classList.contains("show")) notifOpen(false); });
function drawHomeFeed() {   // News's "Latest": the newest six
  const box = $("#hfeed");
  if (!box) return;
  const items = NOTIF.items.slice(0, 6);
  const html = items.length ? `<div class="hfeedh">Latest</div>${notifRows(items, notifSeen())}` : "";
  if (box.dataset.html === html) return;
  box.dataset.html = html; box.innerHTML = html; wireRows(box);
}
async function loadNotifs() {
  let f;
  try { f = await api("/api/notifications?n=60"); } catch (e) { return; }
  const items = f.items || [], prev = NOTIF.polled;
  NOTIF.items = items; NOTIF.newest = f.newest || null;
  if (prev !== null && !inApp() && UI.chime && items.some(i => i.chime && i.id > prev)) chime();   // in the app, the app pings
  NOTIF.polled = f.newest || "";
  drawNotifBadge();
  if ($("#notifmenu").classList.contains("show")) drawNotifMenu();
  if ($("#home").classList.contains("show")) {
    drawHomeFeed();
    if (HOME.list) drawNudges();                                      // the header and the dot, with the nudges
    else $("#haccnews").classList.toggle("new", newsFeedHead());    // the job list isn't in yet: the feed alone
  }
}
// minimized or in the tray (peeak_app.set_away): the page reads less often; the tray's own pings don't depend on it
const peeakAway = () => document.hidden || !!window.__peeakAway;
let _notifN = 0;
setInterval(() => { if (!peeakAway() || ++_notifN % 6 === 0) loadNotifs(); }, 10000);
addEventListener("peeakback", () => { document.documentElement.classList.remove("away"); loadNotifs(); });
addEventListener("peeakaway", () => document.documentElement.classList.add("away"));
setTimeout(loadNotifs, 600);
// contact sheets: one small frame every 0.25 s of each preview (server /api/sprite)
function loadSprite(name, t, stamp) {
  const key = `${name}|${t}|${stamp || ""}`;
  if (SPR[key]) return SPR[key].ready;
  const s = SPR[key] = { meta: null, img: null };
  s.ready = api(`/api/sprite?name=${encodeURIComponent(name)}&timeline=${encodeURIComponent(t)}`)
    .then(m => new Promise(res => { const img = new Image(); img.onload = () => { s.meta = m; s.img = img; res(s); }; img.onerror = () => res(s); img.src = m.url; }))
    .catch(() => s);
  return s.ready;
}
const sprOf = (name, t, stamp) => { const s = SPR[`${name}|${t}|${stamp || ""}`]; return s && s.img ? s : null; };
const thumbIndex = (s, f, fpsv) => Math.max(0, Math.min(s.meta.n - 2, Math.round(f / fpsv / s.meta.step)));
function thumbCss(s, k, w, h) {
  const m = s.meta, sx = w / m.w, sy = h / m.h;
  return `background-image:url('${m.url}');background-size:${m.cols * m.w * sx}px ${m.rows * m.h * sy}px;background-position:${-(k % m.cols) * m.w * sx}px ${-Math.floor(k / m.cols) * m.h * sy}px`;
}
const isRef = () => cmpName.startsWith("ref:");
const fmtS = s => isFinite(s) ? `${Math.floor(s / 60)}:${pad(Math.floor(s % 60))}.${Math.floor((s % 1) * 10)}` : "-";
const q = new URLSearchParams(location.search);
const pad = n => String(n).padStart(2, "0");
function tcOf(f, fps) { fps = Math.round(fps); const s = Math.floor(f / fps), fr = f % fps; return `${pad(Math.floor(s / 3600))}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}:${pad(fr)}`; }
const T = () => P.timelines[tl];
const fps = () => T().fps;
function curFrame() { return Math.max(0, Math.min(T().frames - 1, Math.floor(v.currentTime * fps() + 1e-4))); }
function seekFrame(f) { f = Math.max(0, Math.min(T().frames - 1, f)); v.currentTime = (f + 0.5) / fps(); follow(f); update(f); }
function safeUrl(u) { return /^https?:\/\//i.test(String(u || "")) ? String(u) : "#"; }   // never javascript: from a team-editable link
function esc(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
const codeOf = n => (n.match(/(?<![A-Za-z])([A-Z]{1,3}-\d{2,4})(?!\d)/) || [])[1];