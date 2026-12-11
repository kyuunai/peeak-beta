const $ = s => document.querySelector(s);
const v = $("#v"), vB = $("#vB"), cv = $("#cv"), ov = $("#ov");
let P = null, projName = null, tl = null, rangeIn = null, rangeOut = null, lastRendered = null, PROJECTS = [];
let listMode = "notes", noteFilter = "open", reviewFilter = "open", reviewSrc = "all";
let MK = [], WV = null, WD = [], SET = null, PB = null, cmpName = "", CMP = null, wipeX = 0.5;
let drawMode = false, tool = "pen", color = "#ff3b30", draft = [], drawing = null, selNote = null, selMk = null;
let vw0 = 0, vw1 = 1, hits = [], CLIPS = [], ISS = {}, selClip = null, clipPlay = null;
let REFS = { files: [], links: [] }, refLinked = true, refOffset = 0, hearRef = false, refSeekByMe = false;
let SPR = {}, hoverF = null, loopOn = false, shuttle = 0, revRaf = null, revT = 0, revLast = 0, cmpLabels = null;
let lastStatus = null, doneShown = {}, editing = false, noteTl = "all";
const UI = (() => { const d = { lanesH: 0, focus: false, ts: 1, chime: true, debug: false, hud: true, dbgOpen: ["frame"],
  ovHud: false, ovClip: false, ovTicks: false, ovFio: true, snap: true, doneSeen: {} }; try { return Object.assign(d, JSON.parse(localStorage.getItem("rp.ui") || "{}")); } catch (e) { return d; } })();
function saveUI() { try { localStorage.setItem("rp.ui", JSON.stringify(UI)); } catch (e) {} }
// ---------- colour palettes (user, 2026-11-20: "like a monochrome palette, or something similar") ----------
// The palettes live in the CSS ([data-pal=...] blocks). ◐ Palette or P opens the picker: hover or ↑ ↓ previews live,
// click or Enter keeps it, Esc or moving away goes back. Only the app around the video changes colour.
const PALETTES = [
  { id: "default", name: "Default dark", sub: "the peeak. look" },
  { id: "mono", name: "Monochrome", sub: "greys only · status by shape and lightness", shapes: true },
  { id: "light", name: "Light", sub: "for bright rooms" },
  { id: "contrast", name: "High contrast", sub: "black, white, strong borders" },
  { id: "charcoal", name: "Charcoal", sub: "CapCut-like greys, cyan accent" },
  { id: "pastel", name: "Pastel", sub: "soft and light, lavender" },
  { id: "violet", name: "Black & violet", sub: "near-black with a violet glow" },
  { id: "lofi", name: "Lofi", sub: "a dusky room, pastel lamps" },
  { id: "teal", name: "Midnight teal", sub: "deep sea greens, mint accent" },
  { id: "sunset", name: "Sunset", sub: "warm dark, coral accent" },
  { id: "paper", name: "Paper", sub: "warm off-white and ink" },
  { id: "custom", name: "Custom", sub: "your own accent and background" },
];
const PAL_KEY = "peeak.palette", PAL_SW = ["--bg", "--panel2", "--text", "--accent", "--danger", "--note", "--open", "--fio", "--done"];
const PAL = (() => { const d = { id: "default", custom: { bg: "#16181d", accent: "#6c8cff" } };
  try { const s = JSON.parse(localStorage.getItem(PAL_KEY) || "{}"); return { id: PALETTES.some(p => p.id === s.id) ? s.id : "default", custom: Object.assign(d.custom, s.custom || {}), calm: s.calm !== false,
    style: ["classic", "glass", "material"].includes(s.style) ? s.style : "classic", lite: !!s.lite }; } catch (e) { return Object.assign(d, { calm: true, style: "classic", lite: false }); } })();
function savePal() { try { localStorage.setItem(PAL_KEY, JSON.stringify(PAL)); } catch (e) {} if (window.peeakSavePalette) window.peeakSavePalette(PAL); }
const COLS = {}; let colProbe = null;
function col(name) {   // a token as a colour the canvas can use (rgb() or rgba()), cached until the palette changes
  if (COLS[name]) return COLS[name];
  if (!colProbe) { colProbe = document.createElement("i"); colProbe.style.display = "none"; document.body.appendChild(colProbe); }
  colProbe.style.color = ""; colProbe.style.color = `var(${name})`;
  const s = getComputedStyle(colProbe).color || "rgb(128,128,128)";
  const m = s.match(/^color\(srgb ([\d.e-]+) ([\d.e-]+) ([\d.e-]+)(?: \/ ([\d.]+))?\)$/);   // color-mix() results come back this way
  return COLS[name] = m ? `rgba(${m.slice(1, 4).map(x => Math.round(Math.min(1, Math.max(0, +x)) * 255)).join(",")},${m[4] ?? 1})` : s;
}
function colA(name, a) { const m = col(name).match(/[\d.]+/g); return m && m.length >= 3 ? `rgba(${m[0]},${m[1]},${m[2]},${a * (m[3] != null ? +m[3] : 1)})` : col(name); }
const palNow = () => document.documentElement.getAttribute("data-pal") || "default";
const palShapes = () => !!(PALETTES.find(p => p.id === palNow()) || {}).shapes;
function lum(hex) { const n = parseInt(String(hex).replace("#", "").padEnd(6, "0").slice(0, 6), 16), c = [n >> 16, (n >> 8) & 255, n & 255].map(x => { x /= 255; return x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; }); return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]; }
// white text on a mid-tone accent needs a darker fill to reach 4.5:1, with room for the 8% hover brightening (audit 2026-11-27)
function accentFill(hex) { const L = lum(hex); return L > .45 || L <= .15 ? hex : `color-mix(in srgb,${hex} ${Math.floor(100 * (.15 / L) ** (1 / 2.2))}%,#000)`; }
function customVars(c) { return { "--bg": c.bg, "--accent": c.accent, "--accent-fill": accentFill(c.accent), "--cfg": lum(c.bg) > .4 ? "#16181f" : "#eef0f4", "--on-accent": lum(c.accent) > .45 ? "#111111" : "#ffffff",
  "--playhead": lum(c.bg) > .4 ? "#111111" : "#ffffff" }; }
function showPal(id) {   // put a palette on the page (a preview or the kept one)
  const r = document.documentElement;
  if (id === "default") r.removeAttribute("data-pal"); else r.setAttribute("data-pal", id);
  r.classList.toggle("calm", PAL.calm !== false && id !== "contrast");
  r.setAttribute("data-style", PAL.style || "classic"); r.classList.toggle("lite", !!PAL.lite);   // Glass / Material You over the palette
  const cv0 = customVars(PAL.custom);
  for (const k in cv0) { if (id === "custom") r.style.setProperty(k, cv0[k]); else r.style.removeProperty(k); }
  for (const k in COLS) delete COLS[k];
  if (typeof P !== "undefined" && P && tl) { try { drawLanes(); } catch (e) {} }
  const p = PALETTES.find(x => x.id === id); $("#palbtn").title = `Colour palette: ${p ? p.name : id} (P)`;
}
function keepPal(id, quiet) { PAL.id = id; savePal(); showPal(id); palDraw(); if (!quiet) toast(`Palette: ${PALETTES.find(p => p.id === id).name}`, 1400); }
let palHov = -1;
function palDraw() {
  const m = $("#palmenu");
  m.innerHTML = PALETTES.map((p, i) => {
    const sw = p.id === "custom" ? Object.entries(customVars(PAL.custom)).map(([k, x]) => `${k}:${x}`).join(";") : "";
    return `<div class="pi${p.id === PAL.id ? " cur" : ""}${i === palHov ? " hov" : ""}" data-i="${i}"><span class="tick">${p.id === PAL.id ? "✓" : ""}</span>
      <span class="nm">${esc(p.name)}<small>${esc(p.sub)}</small></span>
      <span class="sw" data-pal="${p.id}" style="${sw}">${PAL_SW.map(t => `<i style="background:var(${t})"></i>`).join("")}</span></div>` +
      (p.id === "custom" ? `<div id="palcustom" class="${PAL.id === "custom" || PALETTES[palHov]?.id === "custom" ? "show" : ""}"><label>Accent <input type="color" id="palacc" value="${PAL.custom.accent}"></label><label>Background <input type="color" id="palbg" value="${PAL.custom.bg}"></label></div>` : "");
  }).join("") + `<div class="foot">Hover or <kbd>↑</kbd> <kbd>↓</kbd> to preview · click or <kbd>Enter</kbd> to keep · <kbd>Esc</kbd> goes back</div>`;
  m.querySelectorAll(".pi").forEach(e => {
    e.onmouseenter = () => palHover(+e.dataset.i);
    e.onclick = () => { keepPal(PALETTES[+e.dataset.i].id); if (PALETTES[+e.dataset.i].id !== "custom") palOpen(false); };
  });
  m.querySelectorAll("#palcustom input").forEach(inp => inp.oninput = () => {
    PAL.custom[inp.id === "palacc" ? "accent" : "bg"] = inp.value; PAL.id = "custom"; savePal(); showPal("custom");
    m.querySelectorAll('.sw[data-pal="custom"]').forEach(s => { const cv0 = customVars(PAL.custom); for (const k in cv0) s.style.setProperty(k, cv0[k]); });
    m.querySelectorAll(".pi").forEach(e => { const cur = PALETTES[+e.dataset.i].id === "custom"; e.classList.toggle("cur", cur); e.querySelector(".tick").textContent = cur ? "✓" : ""; });
  });
}
function palHover(i) {
  palHov = i; showPal(PALETTES[i].id);
  $("#palmenu").querySelectorAll(".pi").forEach(e => e.classList.toggle("hov", +e.dataset.i === i));
  const pc = $("#palcustom"); if (pc) pc.classList.toggle("show", PALETTES[i].id === "custom" || PAL.id === "custom");
}
function palOpen(on) {
  const m = $("#palmenu");
  if (on) { toolsOpen(true); $("#ovlmenu").classList.remove("show"); palHov = PALETTES.findIndex(p => p.id === PAL.id); palDraw(); m.classList.add("show"); $("#palbtn").classList.add("on"); }
  else { m.classList.remove("show"); $("#palbtn").classList.remove("on"); palHov = -1; showPal(PAL.id); }
}
const palIsOpen = () => $("#palmenu").classList.contains("show");
$("#palbtn").onclick = e => { e.stopPropagation(); palOpen(!palIsOpen()); };
$("#palmenu").addEventListener("mouseleave", () => { if (document.activeElement && document.activeElement.type === "color") return; showPal(PAL.id); palHov = -1; $("#palmenu").querySelectorAll(".pi").forEach(e => e.classList.remove("hov")); });
$("#palmenu").addEventListener("click", e => e.stopPropagation());
document.addEventListener("click", () => { if (palIsOpen()) palOpen(false); });
addEventListener("keydown", e => {   // while the picker is open it has the arrows, Enter and Esc
  if (!palIsOpen() || (e.target && e.target.type === "color")) return;
  const n = PALETTES.length;
  if (e.key === "ArrowDown" || e.key === "ArrowUp") { palHover(((palHov < 0 ? PALETTES.findIndex(p => p.id === PAL.id) : palHov) + (e.key === "ArrowDown" ? 1 : n - 1)) % n); }
  else if (e.key === "Enter") { if (palHov >= 0) keepPal(PALETTES[palHov].id); if (PAL.id !== "custom") palOpen(false); }
  else if (e.key === "Escape" || e.key === "p" || e.key === "P") palOpen(false);
  else return;
  e.preventDefault(); e.stopImmediatePropagation();
}, true);
showPal(PAL.id);
// ---------- the Tools menu (☰ Tools or T, under the logo) ----------
// It holds the view tools that used to sit in the header; their buttons keep their ids and handlers. Overlay and Palette
// open beside it. A dot on ☰ Tools shows that one of them is on (drawing, focus, debug, an overlay).
function toolsOpen(on) {
  const m = $("#toolmenu"), b = $("#toolsbtn");
  if (on && !m.classList.contains("show")) {
    const r = b.getBoundingClientRect();
    m.style.left = Math.round(r.left) + "px"; m.style.top = Math.round(r.bottom + 4) + "px";
    m.classList.add("show"); b.classList.add("on");
  } else if (!on && m.classList.contains("show")) {
    if (palIsOpen()) palOpen(false);
    $("#ovlmenu").classList.remove("show");
    m.classList.remove("show"); b.classList.remove("on");
  }
}
const toolsIsOpen = () => $("#toolmenu").classList.contains("show");
$("#toolsbtn").onclick = e => { e.stopPropagation(); toolsOpen(!toolsIsOpen()); };
$("#toolmenu").addEventListener("click", e => {
  e.stopPropagation();
  if (e.target.closest("#palbtn")) { $("#ovlmenu").classList.remove("show"); return; }
  if (e.target.closest("#ovlbtn")) { if (palIsOpen()) palOpen(false); return; }
  if (e.target.closest("#drawbtn, #focusbtn, #keysbtn, #dbgbtn")) toolsOpen(false);   // these act at once; Text size stays open to click again
});
document.addEventListener("click", e => { if (toolsIsOpen() && !(e.target.closest && e.target.closest("#toolwrap"))) toolsOpen(false); });
addEventListener("resize", () => { if (!toolsIsOpen()) return; const r = $("#toolsbtn").getBoundingClientRect(); $("#toolmenu").style.left = Math.round(r.left) + "px"; $("#toolmenu").style.top = Math.round(r.bottom + 4) + "px"; });
addEventListener("keydown", e => {
  if (toolsIsOpen() && e.key === "Escape" && !palIsOpen()) { e.preventDefault(); e.stopImmediatePropagation(); toolsOpen(false); }
}, true);
new MutationObserver(() => $("#toolsbtn").classList.toggle("act", ["#drawbtn", "#focusbtn", "#dbgbtn", "#ovlbtn"].some(s => $(s).classList.contains("on"))))
  .observe($("#toolmenu"), { subtree: true, attributes: true, attributeFilter: ["class"] });
// ---------- Calm style (on by default; Tools ▸ Calm style switches it) ----------
function setCalm(on) { PAL.calm = on; savePal(); showPal(PAL.id); syncCalm(); if (P && tl) update(); }
function syncCalm() { $("#calmval").textContent = PAL.calm === false ? "off" : PAL.id === "contrast" ? "on (not with High contrast)" : "on"; $("#calmbtn").classList.toggle("on", PAL.calm !== false); }
$("#calmbtn").onclick = () => { setCalm(PAL.calm === false); toast(PAL.calm ? "Calm style on" : "Calm style off", 1300); };
syncCalm();
$("#now").addEventListener("click", e => { if (e.target.closest("h2")) { UI.nowOpen = !UI.nowOpen; saveUI(); update(); } });// One job key (peeak_key.py, 2026-12-04): a job is its batch AND its code, matched exactly. "CR-05" is never inside "CR-050",
// and Batch 44's CR-036 is not Batch 48's (codes repeat across batches).
const JK_CODE = /(?<![A-Za-z0-9])([A-Za-z]{1,3}-\d{1,5})(?!\d)/, JK_BATCH = /(?<![A-Za-z0-9])(Batch\s*\d+|[A-Z][a-z]{2}\d{2})\s*_\s*(?=[A-Za-z]{1,3}-\d)/i;
function jkCode(t) { const m = JK_CODE.exec(String(t || "")); return m ? m[1].toUpperCase() : null; }
function jkBatch(t) { const m = JK_BATCH.exec(String(t || "")); return m ? m[1].replace(/\s+/g, "").toLowerCase() : null; }
function jkVer(n) { const m = /\bv(\d+)$/.exec(n || ""); return m ? +m[1] : 1; }
// The names (preview projects) that are this job: same code, the title's batch when it has one; two batches and no title: none.
function jkPick(names, code, title) {
  const c = jkCode(code) || jkCode(title); if (!c) return [];
  const hits = names.filter(n => jkCode(n) === c), b = jkBatch(title);
  if (b) { const same = hits.filter(n => jkBatch(n) === b); return same.length ? same : hits.filter(n => jkBatch(n) === null); }
  return new Set(hits.map(jkBatch).filter(Boolean)).size <= 1 ? hits : [];
}
function jkNewest(names, code, title) { return jkPick(names, code, title).sort((a, b) => jkVer(a) - jkVer(b)).pop(); }
