// ---------- the start screen: login, Start a job, Review, Notion (peeak_jobs.py on the server) ----------
// Opens first in the app (?home=1) and from the peeak. logo. The login is asked once per PC and editor (remembered in
// localStorage "peeak.login"); the editor is saved through tools\set_editor.py, so Claude's tools follow the same one.
const HOME = { ed: null, list: null, timer: null, reqTimer: null };
// the login is kept by the server too (peeak_wizard.py "login"): localStorage belongs to one port, and peeak. moves to another
// port when 8765 is taken, which used to log you out and send you back through setup (2026-12-04)
const homeLogin = () => { if (FIRSTRUN) return FR.login; let v = null; try { v = JSON.parse(localStorage.getItem("peeak.login") || "null"); } catch (e) {}
  return v || (HOME.wzs && HOME.wzs.login ? { id: HOME.wzs.login, at: 0 } : null); };
const setLogin = v => { if (FIRSTRUN) { FR.login = v; return; } if (v) localStorage.setItem("peeak.login", JSON.stringify(v)); else localStorage.removeItem("peeak.login");
  wzSave({ login: v ? v.id : null }); };
// a Notion user id typed where the name goes (a team member's bug report, 2026-12-01: the name was once saved as the id)
const isNotionId = s => /^[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}$/i.test(String(s || "").trim());
const NOT_ID = "That's a Notion user ID, not a name: type your name as it shows in the Editor column";
// ---------- short names on the menu (menu redesign 2026-11-26, user: "fix the clutter"); the full name stays in the tooltip ----------
// "Batch 49_CR-053 a team member v1 · handed over ..." -> "a team member v1 · handed over ..." (the row already says CR-053)
const hShort = s => String(s || "").replace(/\b(?:Batch\s*\d+|[A-Z][a-z]{2}\d{2})_(?:(?:CR|C)-\d+)\s*/g, "");
const H_COUNTRY = /^(?:USA|US|UK|Australia|AU|Canada|CA|NZ|New Zealand)(?:\s*,\s*(?:USA|US|UK|Australia|AU|Canada|CA|NZ|New Zealand))*$/i;
function hTitle(title, code) {
  // A Notion name is "Batch 46_CR-102_USA_AI Song Animation_TOF_..._<idea>_TierA_Gwp-..._<creator>_..." (a Creator Program one
  // "Oct26_C-54 _<creator>_USA_UGC_TOF_<pain>_<persona>_<idea>"): show "<format> · <idea>", else the creator, else the pain point
  const s = String(title || ""), m = s.match(/(?:^|_|\s)((?:CR|C)-\d+)\s*_?(.*)$/);
  if (!m) return s.replace(/^\s*(?:Batch\s*\d+|[A-Z][a-z]{2}\d{2})\s*_/i, "").trim() || s;
  const rest = m[2].trim();
  if (!rest.includes("_")) return rest || s;                       // a preview's name: "a team member v1"
  const p = rest.split("_").map(x => x.trim()), ci = p.findIndex(x => H_COUNTRY.test(x));
  if (ci < 0 || !p[ci + 1]) return s;
  const fmt = p[ci + 1], g = p.findIndex(x => /^Gwp-/i.test(x));
  let idea = "", who = "";
  if (g > 0) { idea = /^Tier[A-Z]?$/i.test(p[g - 1]) ? p[g - 2] : p[g - 1]; who = p[g + 1] || ""; }
  else { idea = p[ci + 5] || ""; who = ci === 1 ? p[0] : ""; }
  if (/(?:^|\s)(?:Body Wash|Shower Kit|Kit)$/i.test(idea || "")) idea = "";   // the product, not the idea
  const what = idea || who || p[ci + 3] || "";
  return what ? `${fmt} · ${what}` : fmt;
}
function showHome(on = true) {
  $("#home").classList.toggle("show", on);
  // loadControl after the whole script has loaded (CTL lives in 12-control.js). The else was inside that comment until
  // 2026-12-04, so leaving the menu never stopped its timers.
  if (on) { v.pause(); if (!HOME.shownAt) HOME.shownAt = Date.now(); homeLoad(); nudgeNotion("menu"); drawGreeting(true); setTimeout(loadControl, 0); }
  else { clearInterval(HOME.timer); clearTimeout(HOME.reqTimer); }
}
// coming back to peeak. (window focus, the menu): Notion is read again if the last read is over 2 min old, and the job
// list redraws when the answer is in (a read takes about 30 s), so a Status changed in Notion shows without waiting
let NUDGE_T = 0;
function nudgeNotion(why) {
  if (Date.now() - NUDGE_T < 60000) return;
  NUDGE_T = Date.now();
  fetch("/api/engine/nudge", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ why }) })
    .then(r => r.json()).then(r => {
      if (r && r.skipped) return;
      [35000, 60000, 90000].forEach(ms => setTimeout(() => { if ($("#home").classList.contains("show")) homeJobs(true); }, ms));
    }).catch(() => {});
}
window.addEventListener("focus", () => nudgeNotion("focus"));
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") nudgeNotion("focus"); });
async function homeLoad() {
  try { HOME.ed = await api("/api/editor"); } catch (e) { HOME.ed = { editor: null }; }
  try { const b = await api("/api/build"); $("#hver").textContent = b.version || ""; document.querySelectorAll(".hcver").forEach(e => e.textContent = b.version ? `peeak. ${b.version}` : ""); } catch (e) {}
  const onScreen = HOME.wz.active && $("#hlogin .wz");
  if (!onScreen) await wzLoad();             // the setup as the server keeps it (peeak_wizard.py): after a reload or a restart too
  const cur = HOME.ed.editor, lg = homeLogin();
  const loggedIn = cur && lg && lg.id === cur.id;
  drawNotionTile();
  if (HOME.wz.active || (!loggedIn && !cur && !HOME.ed.default)) {   // a first run, or a setup not finished yet: the welcome
    // the setup screen, whatever the login says (2026-12-04: the menu class went on first and hid a setup still under way)
    $("#home").classList.add("login"); $("#home").classList.remove("menu");
    // already on screen (peeak. brought forward mid-setup: a second launch, tray ▸ Open peeak.): it stays where it is
    if (onScreen) return;
    if (!HOME.wz.active) { HOME.wz.active = true; wzSave({ active: true }); }
    return HOME.wz.auto ? drawAuto() : drawWelcome();
  }
  $("#home").classList.toggle("login", !loggedIn); $("#home").classList.toggle("menu", !!loggedIn);
  if (!loggedIn) return drawLogin();
  HOME.first = cur.name.split(" ")[0]; drawGreeting();
  loadSetup();   // the Setup tile says if this PC still needs something (a friend's first run)
  await homeJobs();
  clearInterval(HOME.timer); HOME.timer = setInterval(() => { if ($("#home").classList.contains("show")) homeJobs(true); }, 30000);
}
// ---------- the welcome (user, 2026-11-23: "make the first time setup screen much better and user friendly"): a friend's
// first run, one step a screen. 2026-12-14 (user: "make it simpler ... Claude sign in as the first, and then for Notion"):
// Claude sign-in, Connect Notion and find yourself by name (no key, no admin, no ID), where B-roll comes from (Pics.io or a
// folder; nothing chosen for you), phone pings, done. No Frame.io step. Setup's Get started list shows what's left. ----------
const WZ_STEPS = ["hi", "claude", "notion", "broll", "phone", "done"];
const WZ_OLD = { 3: 3, 4: 3, 5: 4, 6: 5 };   // a 1.0.28 step number (… me, frameio, broll, phone, done) on the new list
HOME.wz = { active: false, step: 0, data: {} };
// the setup's state lives on the server (peeak_wizard.py, 2026-12-04 root-cause fix): it used to be only in this page's memory
// and its boxes, so a redraw, a reload (tray ▸ Restart, the page's own refresh after an update) or another port lost the
// checklist, what was typed, and "Let Claude handle it". The page reads it at load and writes every change as it happens.
const WZ_MAP = { name: "name", fio: "fio", broll: "broll", bsrc: "bsrc", picked: "picked", prev: "prev", signed: "signed", fioOk: "fio_ok", brollOk: "broll_ok", tgOk: "tg_ok", notionOk: "notion_ok" };
async function wzLoad() {
  let s = {};
  try { s = await api("/api/setup/wizard"); } catch (e) { return; }   // unreadable: keep what this page has
  HOME.wzs = s || {};
  const W = HOME.wz;
  let step = +s.step || 0;
  if (!s.steps5) { if (step in WZ_OLD) step = WZ_OLD[step]; api("/api/setup/wizard", { steps5: true, step }).catch(() => null); }
  W.active = !!s.active; W.auto = !!s.auto; W.step = Math.max(0, Math.min(WZ_STEPS.length - 1, step));
  W.data = {};
  for (const [k, sk] of Object.entries(WZ_MAP)) if (s[sk] != null) W.data[k] = s[sk];
}
function wzSave(patch) {     // patch in the page's names (fioOk) or the server's (fio_ok), both accepted; nothing in the preview
  const out = {};
  for (const [k, v] of Object.entries(patch || {})) out[WZ_MAP[k] || k] = v === undefined ? null : v;
  HOME.wzs = Object.assign(HOME.wzs || {}, out);
  return api("/api/setup/wizard", out).catch(() => null);
}
const WZ_TYPED = {};
function wzTyped(k, v) {     // a box being typed in: kept on the server half a second after the last key
  HOME.wz.data[k] = v; clearTimeout(WZ_TYPED[k]);
  WZ_TYPED[k] = setTimeout(() => wzSave({ [k]: v || null }), 500);
}
function wzGo(step) { HOME.wz.step = step; wzSave({ step, steps5: true }); }
// "not you?": the wrong person goes again on the server too (it stayed saved as the editor, so a reload said
// "Continue as <them>" and the jobs read were theirs). The editor from before the pick comes back, or none.
async function wzNotMe() {
  const W = HOME.wz, prev = W.data.prev && (!W.data.picked || W.data.prev.id !== W.data.picked.id) ? W.data.prev : null;
  const r = await api("/api/editor", prev ? { name: prev.name, id: prev.id, email: prev.email || "" } : { clear: true }).catch(x => ({ ok: false, error: x.message }));
  if (!r.ok) { toast(r.error || "Couldn't undo that", 4000); return false; }
  HOME.ed = Object.assign(HOME.ed || {}, { editor: r.editor || null });
  W.data.picked = null; W.data.prev = null; W.data.name = "";
  setLogin(null);
  await wzSave({ picked: null, prev: null, name: null });
  return true;
}
async function wzPicked(u) {  // you said yes to who you are: saved as the editor now, with who was saved before (for "not you?")
  const before = HOME.ed && HOME.ed.editor;
  const r = await api("/api/editor", { name: u.name, id: u.id, email: u.email || "" }).catch(x => ({ ok: false, error: x.message }));
  if (!r.ok) { toast(r.error || "Couldn't save you as the editor", 4000); return false; }
  HOME.ed = Object.assign(HOME.ed || {}, { editor: r.editor || u });
  const W = HOME.wz;
  if (!W.data.picked) W.data.prev = before && before.id !== u.id ? before : null;
  W.data.picked = u; W.data.name = u.name;
  await wzSave({ picked: u, prev: W.data.prev || null, name: u.name });
  return true;
}
function wzKnown() {         // "already found you": someone is saved as the editor before this setup asked (a reinstall, set up
  const W = HOME.wz, e = HOME.ed && HOME.ed.editor;   // peeak), so the step shows them with "not you?" instead of asking again
  if (!W.data.picked && e) { W.data.picked = { id: e.id, name: e.name, email: e.email || "" }; W.data.prev = null; wzSave({ picked: W.data.picked, prev: null }); }
}
function wzStart(step) { HOME.wz.active = true; HOME.wz.step = step || 0; HOME.wz.auto = false; wzSave({ active: true, step: HOME.wz.step, steps5: true, auto: false });
  $("#home").classList.add("login"); $("#home").classList.remove("menu"); drawWelcome(); }
async function wzFinish() {
  HOME.wz.active = false;
  await wzSave({ active: false, finished: new Date().toISOString().slice(0, 19).replace("T", " ") });
  if (FULL && !FR.demoT0) FR.demoT0 = Date.now();   // ▶ Preview ▸ A full run: the made-up work starts now
  const ed = (await api("/api/editor").catch(() => ({}))).editor;
  if (ed) { setLogin({ id: ed.id, at: Date.now() }); HOME.tab = "new"; try { localStorage.setItem("peeak.hometab", "new"); } catch (e) {} }
  homeLoad();
}
function drawWelcome() {
  const W = HOME.wz, k = WZ_STEPS[W.step], box = $("#hlogin");
  if (k === "notion") wzKnown();
  const dots = WZ_STEPS.slice(1, -1).map((s, i) => `<i class="${i + 1 < W.step ? "done" : i + 1 === W.step ? "on" : ""}"></i>`).join("");
  const nav = (next, opts = {}) => `<div class="wzbar">${W.step > 0 ? '<button class="btn" data-wz="back">← Back</button>' : ""}<span class="grow"></span>
    ${opts.skip ? `<button class="btn" data-wz="skip">${opts.skip}</button>` : ""}${next ? `<button class="btn primary" data-wz="next"${opts.dis ? " disabled" : ""}>${next}</button>` : ""}</div>`;
  const fld = 'class="wzin"';
  let body = "";
  if (k === "hi") body = `<div class="wzemoji">👋</div><h2>Welcome to peeak.</h2>
      <p>peeak. finds your editing jobs in Notion, builds them, fixes revisions when the strategist comments, and keeps you posted, mostly by itself.</p>
      <p class="muted">Four short steps: sign in to Claude, connect Notion, choose where B-roll comes from, and (if you like) phone pings.</p>
      <div class="wzbar"><button class="btn" id="wzauto">✨ Let Claude handle it</button><span class="grow"></span><button class="btn primary" data-wz="next">Get started →</button></div>`;
  else if (k === "claude") body = `<div class="wzemoji">🤖</div><h2>Sign in to Claude</h2>
      <p>peeak. uses Claude in the background to read your Notion jobs and do the editing work. Use the same Claude account as your team.</p>
      <div class="wzstat" id="wzcl">Checking…</div>
      <div class="row" style="margin-top:10px"><button class="btn primary" id="wzsign">Sign in to Claude</button><span class="muted" style="font-size:12.5px">A small window opens, then your browser: sign in there, come back here.</span></div>
      ${nav("Next →", { skip: "Skip for now", dis: !W.data.signed })}`;
  else if (k === "notion") body = `<div class="wzemoji">📒</div><h2>Connect Notion</h2>
      <p>peeak. reads your jobs from Notion, signed in as you. No admin and no key: Notion's own page opens in your browser, you press <b>Allow</b>, then come back here.</p>
      <div class="wzstat" id="wznst">Checking…</div>
      <div class="row" id="wznrow" style="margin-top:8px;display:none"><button class="btn primary" id="wzncon">Connect Notion</button><span class="muted" style="font-size:12.5px">Already set up Notion in Claude? It's fine to skip this: Claude reads your jobs instead.</span></div>
      <h3 class="wzsub">Who are you on Notion?</h3>
      <p class="muted" style="margin-top:0">Type your name the way it shows in the <b>Editor</b> column of your job board.</p>
      <div class="row"><input ${fld} id="wzname" placeholder="e.g. Sam" value="${esc(W.data.name || "")}" autocomplete="off"><button class="btn primary" id="wzfind">Find me</button></div>
      <div id="wzfound" class="wzfound">${W.data.picked ? `<div class="wzok">✓ ${esc(W.data.picked.name)}${W.data.picked.email ? ` · ${esc(W.data.picked.email)}` : ""} <a href="#" class="hlink" id="wznot">not you?</a></div>` : ""}</div>
      <details class="wzmore"><summary>Know your Notion user ID? Paste it instead</summary><div class="row" style="margin-top:6px"><input ${fld} id="wzid" placeholder="8-4-4-4-12 characters"><button class="btn" id="wzidok">Use it</button></div></details>
      ${nav("Next →", { dis: !W.data.picked })}`;
  else if (k === "broll") { const src = W.data.bsrc || "";
    body = `<div class="wzemoji">🎬</div><h2>Where should B-roll come from?</h2>
      <p>Pick one. The other is the backup when nothing fits a line. You can change it any time in Setup ▸ B-roll.</p>
      <div class="wzopts">
        <button class="wzopt${src === "picsio" ? " on" : ""}" data-src="picsio"><b>Pics.io <span class="wzrec">recommended</span></b><span>Your team's library, newest uploads first</span></button>
        <button class="wzopt${src === "folder" ? " on" : ""}" data-src="folder"><b>A folder on this PC</b><span>A drive or folder that holds your B-roll</span></button></div>
      <div id="wzfold" style="margin-top:10px;${src === "folder" ? "" : "display:none"}"><div class="row">${window.pywebview && window.pywebview.api && window.pywebview.api.pick_folder ? '<button class="btn" id="wzpick">Choose a folder…</button><span class="muted" style="font-size:12px">or</span>' : ""}
        <input ${fld} id="wzpath" placeholder="Paste a folder path, e.g. D:\\B-roll" value="${esc(W.data.broll || "")}" style="flex:1"></div></div>
      <div class="hmsg" id="wzbmsg"></div>${nav("Save and next →", { skip: "Skip for now", dis: !src })}`; }
  else if (k === "phone") body = `<div class="wzemoji">📱</div><h2>Pings on your phone <span class="muted" style="font-size:14px;font-weight:400">(optional)</span></h2>
      <p>Get a message on Telegram when a video is ready, and answer peeak.'s questions from your phone with one tap.</p>
      <ol class="wzsteps"><li>In Telegram, message <b>@BotFather</b> and send <b>/newbot</b> (any name works).</li><li>Paste the token it gives you here.</li><li>Send your new bot one message (e.g. “hi”), then press <b>Test</b>.</li></ol>
      <div class="row"><input ${fld} id="wztok" type="password" placeholder="Bot token from @BotFather" autocomplete="off" style="flex:1"><button class="btn" id="wztsave">Save</button><button class="btn" id="wzttest">Test</button></div>
      <div class="hmsg" id="wztmsg"></div>${nav("Next →", { skip: "Skip for now" })}`;
  else body = `<div class="wzemoji">🎉</div><h2>You're all set${W.data.picked ? ", " + esc(W.data.picked.name.split(" ")[0]) : ""}!</h2>
      <div class="wzsum">${[["Claude", W.data.signed], ["Notion", !!(W.data.notionOk || W.data.picked)], ["You on Notion", !!W.data.picked], [W.data.bsrc === "folder" ? "B-roll folder" : "B-roll from Pics.io", !!W.data.brollOk], ["Phone pings", !!W.data.tgOk]]
        .map(([n, ok]) => `<div><span class="wzmk ${ok ? "ok" : "no"}">${ok ? "✓" : "–"}</span>${n}${ok ? "" : ' <span class="muted">· later in Setup</span>'}</div>`).join("")}</div>
      <p class="muted">peeak. now reads your jobs from Notion (about half a minute the first time). Anything skipped is in Setup ▸ Get started.</p>
      <div class="wzbar"><button class="btn" data-wz="back">← Back</button><span class="grow"></span><button class="btn primary hbig" style="width:auto;margin:0" id="wzgo">Open peeak. →</button></div>`;
  box.innerHTML = `<div class="wz">${k !== "hi" && k !== "done" ? `<div class="wzdots">${dots}<span>Step ${W.step} of ${WZ_STEPS.length - 2}</span></div>` : ""}${body}</div>`;
  box.querySelectorAll("input").forEach(i => i.addEventListener("keydown", e => { e.stopPropagation(); if (e.key === "Enter") { const b = box.querySelector("#wzfind, #wzidok") && i.id === "wzname" ? $("#wzfind") : i.id === "wzid" ? $("#wzidok") : box.querySelector('[data-wz="next"]'); if (b && !b.disabled) b.click(); } }));
  const go = d => { wzGo(Math.max(0, Math.min(WZ_STEPS.length - 1, W.step + d))); drawWelcome(); };
  [["wzname", "name"], ["wzpath", "broll"]].forEach(([id, key]) => { const i = $("#" + id); if (i) i.addEventListener("input", () => wzTyped(key, i.value)); });
  box.querySelectorAll("[data-wz]").forEach(b => b.onclick = async () => {
    const a = b.dataset.wz;
    if (a === "back") return go(-1);
    if (a === "skip") return go(1);
    if (k === "broll") {
      const src = W.data.bsrc, msg = t => { $("#wzbmsg").className = "hmsg bad"; $("#wzbmsg").textContent = t; };
      if (src === "folder") {
        const v = ($("#wzpath").value || "").trim();
        if (!v) return msg("Choose or paste the folder first, or pick Pics.io");
        const r = await api("/api/media/folders", { folders: [v] }).catch(x => ({ ok: false, error: x.message }));
        if (r.ok === false || r.error) return msg(r.error || "peeak. can't open that folder");
        W.data.broll = v;
      }
      const r2 = await api("/api/engine/settings", { settings: { broll_source: src } }).catch(x => ({ ok: false, error: x.message }));
      if (!r2.ok) return msg(r2.error || "Couldn't save that");
      W.data.brollOk = true; wzSave({ broll: W.data.broll || null, bsrc: src, brollOk: true });
    }
    go(1);
  });
  if (k === "claude") {
    const show = s => { const was = !!W.data.signed; W.data.signed = !!(s && s.signed_in); if (was !== W.data.signed) wzSave({ signed: W.data.signed }); $("#wzcl").innerHTML = W.data.signed ? '<span class="wzok">✓ Signed in to Claude</span>' : s && s.found === false ? "Claude Code isn't installed on this PC yet: the peeak. installer can add it." : "Not signed in yet.";
      const nx = box.querySelector('[data-wz="next"]'); if (nx) nx.disabled = !W.data.signed; $("#wzsign").parentElement.style.display = W.data.signed ? "none" : ""; };
    api("/api/worker/auth?fresh=1").then(show).catch(() => show(null));
    $("#wzsign").onclick = async () => {
      const r = await api("/api/worker/signin", {}).catch(x => ({ ok: false, error: x.message }));
      if (!r.ok) return toast("Couldn't start the sign-in: " + (r.error || ""), 4000);
      $("#wzcl").textContent = "Waiting for you to sign in in your browser…";
      clearInterval(W.poll); let n = 0;
      W.poll = setInterval(async () => { n++; if (WZ_STEPS[W.step] !== "claude" || n > 90) return clearInterval(W.poll);
        const s = await api("/api/worker/auth?fresh=1").catch(() => null); if (s && s.signed_in) { clearInterval(W.poll); show(s); toast("Signed in to Claude ✓", 2000); } }, 3000);
    };
  }
  if (k === "notion") {
    const nshow = x => { const on = !!(x && x.connected); if (on !== !!W.data.notionOk) { W.data.notionOk = on; wzSave({ notionOk: on }); }
      $("#wznst").innerHTML = on ? '<span class="wzok">✓ Notion connected</span>' : x && x.last_error ? "Not connected: " + esc(x.last_error.slice(0, 160)) : "Not connected yet.";
      $("#wznrow").style.display = on ? "none" : ""; };
    api("/api/notion/mcp").then(nshow).catch(() => nshow(null));
    $("#wzncon").onclick = async () => {
      const r = await api("/api/notion/mcp/connect", {}).catch(x => ({ ok: false, error: x.message }));
      if (!r.ok) return toast("Couldn't start the sign-in: " + (r.error || ""), 5000);
      $("#wznst").textContent = "Notion's page opened in your browser: press Allow there, then come back…";
      let n = 0; clearInterval(notionWait);
      const t = notionWait = setInterval(async () => { n++; const x = await api("/api/notion/mcp").catch(() => null);
        if ((x && x.connected) || n > 100 || WZ_STEPS[W.step] !== "notion") { clearInterval(t); if (notionWait === t) notionWait = null; if ($("#wznst")) nshow(x); } }, 3000);
    };
    const pick = async u => { if (await wzPicked(u)) drawWelcome(); };     // a person you clicked: that's your yes
    if ($("#wznot")) $("#wznot").onclick = async e => { e.preventDefault(); if (await wzNotMe()) drawWelcome(); };
    $("#wzfind").onclick = async () => {
      const name = $("#wzname").value.trim(); W.data.name = name;
      if (name.length < 2) return toast("Type at least 2 letters of your name", 2200);
      if (isNotionId(name)) return toast(NOT_ID, 3500);
      $("#wzfound").innerHTML = `<div class="muted">Looking you up in Notion… (${W.data.notionOk ? "a few seconds" : "about 10 seconds"})</div>`; $("#wzfind").disabled = true;
      const r = await api("/api/notion/findme", { name }).catch(x => ({ ok: false, error: x.message }));
      $("#wzfind").disabled = false;
      if (!r.ok) { $("#wzfound").innerHTML = `<div class="hmsg bad">${esc(r.error || "Couldn't look you up")}</div>`; return; }
      if (!r.users.length) { $("#wzfound").innerHTML = '<div class="hmsg bad">Nobody by that name in Notion. Try your first name only, or paste your ID below.</div>'; return; }
      $("#wzfound").innerHTML = `<div class="muted" style="margin-bottom:4px">${r.users.length > 1 ? "Which one is you?" : "Is this you?"}</div>` +
        r.users.map((u, i) => `<button class="wzuser" data-u="${i}"><b>${esc(u.name)}</b><span>${esc(u.email || "no email shown")}</span></button>`).join("");
      $("#wzfound").querySelectorAll("[data-u]").forEach(b => b.onclick = () => pick(r.users[+b.dataset.u]));
    };
    $("#wzidok").onclick = () => { const id = $("#wzid").value.trim(); if (!/^[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}$/i.test(id)) return toast("That doesn't look like a Notion user ID", 2500);
      if (isNotionId($("#wzname").value)) return toast(NOT_ID + " (in the box above)", 3500);
      pick({ id, name: $("#wzname").value.trim() || "Editor", email: "" }); };
  }
  if (k === "broll") {
    box.querySelectorAll("[data-src]").forEach(b => b.onclick = () => { W.data.bsrc = b.dataset.src; wzSave({ bsrc: W.data.bsrc });
      box.querySelectorAll("[data-src]").forEach(o => o.classList.toggle("on", o === b)); $("#wzfold").style.display = W.data.bsrc === "folder" ? "" : "none";
      const nx = box.querySelector('[data-wz="next"]'); if (nx) nx.disabled = false; $("#wzbmsg").textContent = ""; });
    if ($("#wzpick")) $("#wzpick").onclick = async () => { try { const p = await window.pywebview.api.pick_folder(); if (p) { $("#wzpath").value = p; wzTyped("broll", p); } } catch (e) {} };
  }
  if (k === "phone") {
    const tm = (t, ok) => { $("#wztmsg").className = "hmsg " + (ok ? "ok" : "bad"); $("#wztmsg").textContent = t; };
    $("#wztsave").onclick = async () => { const r = await api("/api/telegram", { token: $("#wztok").value }).catch(x => ({ ok: false, error: x.message })); $("#wztok").value = "";
      tm(r.ok ? `Saved: bot ${r.telegram.bot || ""}. Now send it one message, then press Test.` : "Telegram: " + (r.error || "didn't work"), r.ok); };
    $("#wzttest").onclick = async () => { const r = await api("/api/telegram/test", {}).catch(x => ({ ok: false, error: x.message }));
      if (r.ok) { W.data.tgOk = true; wzSave({ tgOk: true }); } tm(r.ok ? "✓ Sent a test to your phone" : "Telegram: " + (r.error || "didn't work"), r.ok); };
  }
  if (k === "done") $("#wzgo").onclick = wzFinish;
  if (k === "hi") $("#wzauto").onclick = () => { W.auto = true; wzSave({ auto: true }); drawAuto(); };
}
// "✨ Let Claude handle it" (2026-11-23): one live checklist. The friend signs in and says who they are; peeak.'s server
// finds the B-roll library, checks the connections and sets the defaults (POST /api/autosetup), and the rows fill in.
let autoPollT = null;   // the one /api/autosetup poll: each redraw of drawAuto would otherwise start another chain
function drawAuto() {
  const W = HOME.wz, box = $("#hlogin");
  clearTimeout(autoPollT);
  box.innerHTML = `<div class="wz"><div class="wzemoji">✨</div><h2>Claude is setting you up</h2>
    <p class="muted">Three things need you: signing in, connecting Notion, and saying who you are. Claude does the rest.</p>
    <div class="wzlist">
      <div class="wzrow" id="ar-claude"><span class="wzst">⏳</span><div class="wzrt"><b>Sign in to Claude</b><div class="wzd">Checking…</div>
        <button class="btn primary" id="arsign" style="display:none;margin-top:6px">Sign in to Claude</button></div></div>
      <div class="wzrow" id="ar-notion"><span class="wzst">○</span><div class="wzrt"><b>Connect Notion</b><div class="wzd">Checking…</div>
        <button class="btn primary" id="arncon" style="display:none;margin-top:6px">Connect Notion</button></div></div>
      <div class="wzrow" id="ar-me"><span class="wzst">○</span><div class="wzrt"><b>You on Notion</b><div class="wzd">Your name as in the Editor column of your job board</div>
        <div class="row" style="margin-top:6px"><input class="wzin" id="arname" placeholder="e.g. Sam" autocomplete="off" value="${esc(W.data.name || "")}"><button class="btn" id="arfind">Find me</button></div>
        <div id="arfound" class="wzfound"></div></div></div>
      <div class="wzrow" id="ar-broll"><span class="wzst">○</span><div class="wzrt"><b>Where B-roll comes from</b><div class="wzd">After you sign in</div></div></div>
      <div class="wzrow" id="ar-connect"><span class="wzst">○</span><div class="wzrt"><b>Your connections</b><div class="wzd">After you sign in</div></div></div>
      <div class="wzrow" id="ar-boards"><span class="wzst">○</span><div class="wzrt"><b>Your job boards in Notion</b><div class="wzd">After you sign in</div></div></div>
      <div class="wzrow" id="ar-defaults"><span class="wzst">○</span><div class="wzrt"><b>Good defaults</b><div class="wzd">After you sign in</div></div></div>
    </div>
    <div class="wzbar"><button class="btn" data-ar="back">← Back</button><span class="grow"></span><button class="btn primary" id="argo" disabled>Open peeak. →</button></div></div>`;
  box.querySelectorAll("input").forEach(i => i.addEventListener("keydown", e => { e.stopPropagation(); if (e.key === "Enter" && i.id === "arname") $("#arfind").click(); }));
  $("#arname").addEventListener("input", () => wzTyped("name", $("#arname").value));     // kept while you type (peeak_wizard.py)
  wzKnown();                  // someone already saved as the editor: shown as found, with "not you?"
  const row = (id, st, txt) => { const r = $("#ar-" + id); if (!r) return; r.querySelector(".wzst").textContent = st; r.querySelector(".wzd").innerHTML = txt; r.classList.toggle("ok", st === "✓"); };
  const ready = () => { $("#argo").disabled = !(W.data.signed && W.data.picked); };
  let started = false;
  const poll = async () => {
    const s = await api("/api/autosetup").catch(() => null); if (!s || !$("#ar-broll")) return;
    for (const k of ["broll", "connect", "boards", "defaults"]) { const x = (s.steps || {})[k]; if (x) row(k, x.state === "running" ? "⏳" : x.ok ? "✓" : x.ok === null ? "–" : "!", esc(x.detail || "")); }
    clearTimeout(autoPollT); if (s.state === "running") autoPollT = setTimeout(poll, 1500);
    else if (s.state === "failed") row("defaults", "!", esc(s.error || "Something went wrong: finish in Setup"));
  };
  // drawn again (a reload, peeak. brought forward): a setup that already ran or runs is shown, never started over (2026-12-04:
  // every redraw wiped the rows and asked Claude about the connections again)
  const begin = async () => { if (started) return; started = true;
    const now = await api("/api/autosetup").catch(() => null);
    if (!now || !["running", "done"].includes(now.state)) {
      ["broll", "connect", "boards", "defaults"].forEach(k => row(k, "⏳", "Working…"));
      await api("/api/autosetup", {}).catch(() => null);
    }
    poll(); };
  const signed = s => { const was = !!W.data.signed; W.data.signed = !!(s && s.signed_in); if (was !== W.data.signed) wzSave({ signed: W.data.signed });
    row("claude", W.data.signed ? "✓" : "○", W.data.signed ? "Signed in" : s && s.found === false ? "Claude Code isn't on this PC yet: the peeak. installer adds it" : "One click: your browser opens, sign in there, then come back");
    $("#arsign").style.display = W.data.signed ? "none" : ""; $("#arfind").disabled = !W.data.signed; ready(); if (W.data.signed) begin(); };
  api("/api/worker/auth?fresh=1").then(signed).catch(() => signed(null));
  $("#arsign").onclick = async () => {
    const r = await api("/api/worker/signin", {}).catch(x => ({ ok: false, error: x.message }));
    if (!r.ok) return toast("Couldn't start the sign-in: " + (r.error || ""), 4000);
    row("claude", "⏳", "Waiting for you to sign in in your browser…");
    clearInterval(W.poll); let n = 0;
    W.poll = setInterval(async () => { n++; if (!$("#ar-claude") || n > 90) return clearInterval(W.poll);
      const s = await api("/api/worker/auth?fresh=1").catch(() => null); if (s && s.signed_in) { clearInterval(W.poll); signed(s); } }, 3000);
  };
  const pick = async u => { if (await wzPicked(u)) shown(u); };     // only on your click: never saved without your yes
  const shown = u => {
    row("me", "✓", `${esc(u.name)}${u.email ? " · " + esc(u.email) : ""} <a href="#" class="hlink" id="arnot">not you?</a>`);
    $("#ar-me .row").style.display = "none"; $("#arfound").innerHTML = "";
    $("#arnot").onclick = async e => { e.preventDefault(); if (!(await wzNotMe())) return;
      $("#arname").value = ""; $("#ar-me .row").style.display = ""; row("me", "○", "Your name as in the Editor column of your job board"); ready(); };
    ready();
  };
  $("#arfind").onclick = async () => {
    const name = $("#arname").value.trim(); W.data.name = name;
    if (name.length < 2) return toast("Type at least 2 letters of your name", 2200);
    if (isNotionId(name)) return toast(NOT_ID, 3500);
    row("me", "⏳", "Looking you up in Notion… (about 10 seconds)"); $("#arfind").disabled = true;
    const r = await api("/api/notion/findme", { name }).catch(x => ({ ok: false, error: x.message }));
    $("#arfind").disabled = false;
    if (!r.ok || !r.users.length) { row("me", "!", esc(!r.ok ? r.error || "Couldn't look you up" : "Nobody by that name: try your first name only")); return; }
    // one match is asked too, never saved by itself (2026-12-04: a wrong single match was saved at once; "not you?" then left
    // it saved). Your click on the person is the yes, as set_editor.py's own steps say.
    row("me", "?", r.users.length > 1 ? "Which one is you?" : "Is this you? Click it to say yes");
    $("#arfound").innerHTML = r.users.map((u, i) => `<button class="wzuser" data-u="${i}"><b>${esc(u.name)}</b><span>${esc(u.email || "no email shown")}</span></button>`).join("");
    $("#arfound").querySelectorAll("[data-u]").forEach(b => b.onclick = () => pick(r.users[+b.dataset.u]));
  };
  const nrow = x => { const on = !!(x && x.connected); row("notion", on ? "✓" : "○", on ? "Connected, signed in as you" : "One click: Notion opens in your browser, press Allow, come back · no admin or key needed");
    $("#arncon").style.display = on ? "none" : ""; if (on && !W.data.notionOk) { W.data.notionOk = true; wzSave({ notionOk: true }); } };
  api("/api/notion/mcp").then(nrow).catch(() => nrow(null));
  $("#arncon").onclick = async () => {
    const r = await api("/api/notion/mcp/connect", {}).catch(x => ({ ok: false, error: x.message }));
    if (!r.ok) return toast("Couldn't start the sign-in: " + (r.error || ""), 5000);
    row("notion", "⏳", "Notion's page opened in your browser: press Allow there, then come back…");
    let n = 0; clearInterval(notionWait);
    const t = notionWait = setInterval(async () => { n++; const x = await api("/api/notion/mcp").catch(() => null);
      if ((x && x.connected) || n > 100 || !$("#ar-notion")) { clearInterval(t); if (notionWait === t) notionWait = null; if ($("#ar-notion")) { nrow(x); if (x && x.connected) { row("boards", "⏳", "Finding your job boards in Notion…");
          api("/api/notion/views", { force: true }).then(v => row("boards", v.ok ? "✓" : "!", esc(v.ok ? `Found ${(v.views || []).length} job views` : v.error || "Not found · Setup ▸ Find my job boards tries again"))).catch(() => null); } } } }, 3000);
  };
  box.querySelector('[data-ar="back"]').onclick = () => { W.auto = false; W.step = 0; wzSave({ auto: false, step: 0 }); drawWelcome(); };
  $("#argo").onclick = wzFinish;
  if (W.data.picked) shown(W.data.picked);   // drawn again: who you are was already found and saved
}
function drawLogin() {
  const cur = HOME.ed.editor, def = cur || HOME.ed.default;   // the saved editor first, else the default one
  const keyOn = HOME.ed.key && HOME.ed.key.set;
  $("#hlogin").innerHTML = `
    <h2>Who's editing?</h2>
    <div class="muted" style="margin-top:4px">peeak. shows the Notion jobs where you're the Editor, oldest first.</div>
    ${def ? `<button class="btn primary hbig" id="hcont">Continue as ${esc(def.name)}</button>` : ""}
    <details class="hlogin-other" ${def ? "" : "open"}><summary>${def ? "Another editor" : "Log in"}</summary>
      <label class="hfield">Your name on Notion (as in the Editor column)<input type="text" id="hname" autocomplete="off"></label>
      ${keyOn ? `<button class="btn" id="hfind" style="margin-top:8px">Find my Notion ID by name</button><div class="hfound" id="hfound"></div>` : ""}
      <label class="hfield">Notion user ID<input type="text" id="hid" placeholder="8-4-4-4-12 characters" autocomplete="off"></label>
      <div class="muted hsub">${keyOn ? "Find it by name above, or" : "No ID yet? Connect a Notion key (⚙ Notion, after logging in as anyone) to find it by name, or"} ask Claude in your “${esc(TABS.clip)}” tab: “set editor”.</div>
      <button class="btn primary" id="hsave" style="margin-top:12px">Log in</button>
    </details>
    <div class="hmsg" id="hloginmsg"></div>`;
  const msg = (t, ok) => { $("#hloginmsg").textContent = t; $("#hloginmsg").className = "hmsg " + (ok ? "ok" : "bad"); };
  const login = async (name, id, email) => {
    if (cur && cur.id === id) { setLogin({ id, at: Date.now() }); return homeLoad(); }
    if (isNotionId(name)) return msg(NOT_ID);
    msg("Saving…", true);
    const r = await api("/api/editor", { name, id, email }).catch(e => ({ ok: false, error: e.message }));
    if (!r.ok) return msg(r.error || "Couldn't save the editor");
    setLogin({ id: r.editor.id, at: Date.now() }); homeLoad();
  };
  if ($("#hcont")) $("#hcont").onclick = () => login(def.name, def.id, def.email);
  $("#hsave").onclick = () => login($("#hname").value, $("#hid").value, HOME.email);
  if ($("#hfind")) $("#hfind").onclick = async () => {
    const r = await api("/api/notion/users?q=" + encodeURIComponent($("#hname").value)).catch(e => ({ ok: false, error: e.message }));
    if (!r.ok) return msg(r.error);
    $("#hfound").innerHTML = r.users.length ? r.users.map((u, i) => `<button class="btn" data-u="${i}">${esc(u.name)} <span class="muted">${esc(u.email || "")}</span></button>`).join("") : '<div class="muted">Nobody by that name.</div>';
    $("#hfound").querySelectorAll("[data-u]").forEach(b => b.onclick = () => { const u = r.users[+b.dataset.u]; $("#hname").value = u.name; $("#hid").value = u.id; HOME.email = u.email; });
  };
}
// the job tabs: a static bar with a sliding highlight; switching animates the rows in (a refresh doesn't)
const HTABS = [["new", "New"], ["doing", "Working"], ["lead_review", "Lead Editor Review"], ["strat_review", "Strategist Review"], ["revision", "Revisions"], ["upload", "To upload"], ["uploaded", "Uploaded"], ["decided", "Decided for you"], ["standing", "Standing answers"], ["history", "Job history"]];
const HTABS_MAIN = 7;   // the rest sit behind More (menu redesign 2026-11-26), and show while one of them is open
// Standing answers (roadmap item 1, 2026-11-23): the questions waiting for you (answer, maybe "Always answer this way"),
// your standing answers (background work follows them instead of asking), and the topics that always come to you.
async function drawStanding(box) {
  // the menu redraws every 30 s: never under your hands (a field in use or with text in it)
  const busy = [...box.querySelectorAll("textarea, input:not([type=checkbox]), select")].some(e => e === document.activeElement || (e.tagName !== "SELECT" && e.id !== "saalw" && e.value.trim() && !e.dataset.e))
    || box.querySelector("[data-save]");
  if (busy) return;
  let s; try { s = await api("/api/standing"); } catch (x) { box.innerHTML = `<div class="hempty">Couldn't read them: ${esc(x.message)}</div>`; return; }
  const strat = t => { const p = String(t || "").split("_").map(x => x.trim()).filter(Boolean); return p.length > 2 ? p[p.length - 1] : ""; };
  const scopeTag = a => a.scope === "all" ? "everywhere" : a.scope === "job" ? `only ${a.value}` : `only strategist ${a.value}`;
  const fld = "width:100%;box-sizing:border-box;background:var(--bg2,#1b1b1b);color:inherit;border:1px solid var(--line,#333);border-radius:8px;padding:7px 9px;font:inherit;line-height:1.3;min-height:34px";
  const qs = s.questions || [];
  box.innerHTML =
    (qs.length ? `<div class="hsub" style="margin:4px 0 8px"><b>Waiting for your answer</b> · background work stopped here; your answer runs it again.</div>` +
      qs.map((q, i) => `<div class="hjob" style="--i:${i};display:block"><div class="hjm"><span class="hjc">${esc(q.code || "")}</span><span class="tag">${esc(q.kind || "")}</span>
        <div class="hjt" style="white-space:normal">${esc(q.question)}</div>
        <textarea data-qa="${i}" rows="2" style="${fld};margin-top:8px" placeholder="Your answer"></textarea>
        <div class="row" style="margin-top:6px;gap:10px;align-items:center;flex-wrap:wrap">
          <label style="display:flex;gap:6px;align-items:center"><input type="checkbox" data-qalw="${i}"> Always answer this way</label>
          <select data-qsc="${i}" style="${fld};width:auto">
            <option value="all">everywhere</option>${strat(q.title) ? `<option value="strategist">only strategist ${esc(strat(q.title))}</option>` : ""}<option value="job">only ${esc(q.code || "this job")}</option></select>
          <button class="btn primary" data-qgo="${i}">Answer</button></div></div></div>`).join("") : "") +
    `<div class="hsub" style="margin:14px 0 8px"><b>Your standing answers</b> · background fixes and builds follow these instead of asking you, and list each use in Decided for you.</div>
     <div class="hjob" style="display:block"><div class="hjm" style="width:100%">
       <input id="sawhen" style="${fld}" placeholder="When… (e.g. a strategist asks for a clip the library doesn't have)">
       <input id="saans" style="${fld};margin-top:6px" placeholder="Then… (what to do)">
       <div class="row" style="margin-top:6px;gap:8px;align-items:center"><select id="sascope" style="${fld};width:auto"><option value="all">everywhere</option><option value="strategist">only a strategist</option><option value="job">only a job</option></select>
         <input id="saval" style="${fld};width:180px;display:none" placeholder="a strategist · or Batch 44_CR-111"><button class="btn primary" id="saadd">Add</button></div></div></div>` +
    (s.answers || []).map((a, i) => `<div class="hjob" style="--i:${i}"><div class="hjm"><span class="hjc">${esc(a.id)}</span><span class="tag">${esc(scopeTag(a))}</span>${a.uses ? `<span class="tag">used ${a.uses}×</span>` : ""}
        <div class="hjt" style="white-space:normal;color:var(--text)">When ${esc(a.when.charAt(0).toLowerCase() + a.when.slice(1))} → ${esc(a.answer)}</div>
        <div class="hsub" style="margin-top:2px">${esc(a.source || "")}</div></div>
        <button class="btn" data-sedit="${i}">Edit</button><button class="btn" data-sdel="${i}">Delete</button></div>`).join("") +
    `<div class="hsub" style="margin:14px 0 8px"><b>Always ask me</b> · never answered for you, one per line.</div>
     <textarea id="saalw" rows="${Math.max(4, (s.always_ask || []).length + 1)}" style="${fld}">${esc((s.always_ask || []).join("\n"))}</textarea>
     <div class="row" style="margin-top:6px;justify-content:flex-end"><button class="btn" id="saalwsave">Save the list</button></div>`;
  const again = () => drawStanding(box);
  $("#sascope").onchange = () => { $("#saval").style.display = $("#sascope").value === "all" ? "none" : ""; };
  $("#saadd").onclick = async () => {
    const r = await api("/api/standing/add", { when: $("#sawhen").value, answer: $("#saans").value, scope: $("#sascope").value, value: $("#saval").value }).catch(x => ({ error: x.message }));
    if (!r.ok) return toast(r.error || "Couldn't add it", 4000);
    toast(`Added ${r.answer.id}`, 2500); again();
  };
  box.querySelectorAll("[data-sdel]").forEach(b => b.onclick = async () => {
    const a = s.answers[+b.dataset.sdel];
    if (!confirm(`Delete ${a.id}? Background work will ask you about this again.`)) return;
    await api("/api/standing/delete", { id: a.id }).catch(x => toast(x.message, 4000)); again();
  });
  box.querySelectorAll("[data-sedit]").forEach(b => b.onclick = () => {
    const a = s.answers[+b.dataset.sedit], row = b.closest(".hjob");
    row.style.display = "block";
    row.innerHTML = `<div class="hjm" style="width:100%"><span class="hjc">${esc(a.id)}</span>
      <input data-e="when" style="${fld};margin-top:6px" value="${esc(a.when)}"><input data-e="answer" style="${fld};margin-top:6px" value="${esc(a.answer)}">
      <div class="row" style="margin-top:6px;gap:8px"><select data-e="scope" style="${fld};width:auto"><option value="all">everywhere</option><option value="strategist">only a strategist</option><option value="job">only a job</option></select>
      <input data-e="value" style="${fld};width:180px" value="${esc(a.value || "")}" placeholder="a strategist · or Batch 44_CR-111"><button class="btn primary" data-save>Save</button><button class="btn" data-cancel>Cancel</button></div></div>`;
    row.querySelector('[data-e="scope"]').value = a.scope;
    row.querySelector("[data-cancel]").onclick = again;
    row.querySelector("[data-save]").onclick = async () => {
      const v = k => row.querySelector(`[data-e="${k}"]`).value;
      const r = await api("/api/standing/update", { id: a.id, when: v("when"), answer: v("answer"), scope: v("scope"), value: v("value") }).catch(x => ({ error: x.message }));
      if (!r.ok) return toast(r.error || "Couldn't save it", 4000);
      again();
    };
  });
  $("#saalwsave").onclick = async () => {
    await api("/api/standing/always", { items: $("#saalw").value.split("\n") }).catch(x => toast(x.message, 4000));
    toast("Saved: these always come to you", 2500);
  };
  box.querySelectorAll("[data-qgo]").forEach(b => b.onclick = async () => {
    const i = +b.dataset.qgo, q = qs[i], text = box.querySelector(`[data-qa="${i}"]`).value.trim();
    if (!text) return toast("Write your answer first", 2500);
    const sc = box.querySelector(`[data-qsc="${i}"]`).value;
    // "only this job" is its batch AND code (the server keeps "Batch 44_CR-036"): codes repeat across batches
    const jobVal = q => (jkBatch(q.title) && jkCode(q.title) === jkCode(q.code)) ? q.title : q.code;
    const r = await api("/api/engine/answer", { kind: q.kind, key: q.key, answer: text, always: box.querySelector(`[data-qalw="${i}"]`).checked,
      scope: sc, value: sc === "job" ? jobVal(q) : sc === "strategist" ? strat(q.title) : null }).catch(x => ({ error: x.message }));
    if (!r.ok) return toast(r.error || "Couldn't send it", 4000);
    toast(r.saved ? `Thanks: it runs again, and ${r.saved.id} is saved as a standing answer` : "Thanks: it runs again with your answer", 4000);
    if (r.suggest && confirm("You've answered this way before. Make it a standing answer, so peeak. stops asking?"))
      await api("/api/standing/add", { when: q.question.slice(0, 300), answer: text, scope: sc, value: sc === "job" ? jobVal(q) : sc === "strategist" ? strat(q.title) : null }).catch(() => {});
    again();
  });
}
// Decided for you (ENGINE_PLAN.md section 1): every choice the engine made instead of asking, with Overrule, which
// turns "do it the other way" into an open note on that project (send it like any note).
async function drawDecided(box) {
  let e = {}; try { e = await api("/api/engine"); } catch (x) { box.innerHTML = `<div class="hempty">Couldn't read it: ${esc(x.message)}</div>`; return; }
  const rows = e.decided || [];
  box.innerHTML = rows.length ? `<div class="hsub" style="margin:4px 0 8px">Choices peeak.'s background work made instead of asking you, from each job's strategist profile and brief. Overrule adds a note to that version, open for you to send.</div>` +
    rows.map((d, i) => `<div class="hjob" style="--i:${i}"><div class="hjm"><span class="hjc">${esc(d.code || "")}</span><span class="tag">${d.kind === "build" ? "build" : "revision"}</span><span class="tag">${esc(String(d.at || "").slice(5, 16))}</span>
      <div class="hjt">${esc(d.what || "")}</div>${d.why ? `<div class="hsub">Why: ${esc(d.why)}${d.from ? ` · from ${esc(d.from)}` : ""}</div>` : ""}</div>
      ${d.project ? `<button class="btn" data-over="${i}">Overrule</button>` : ""}</div>`).join("")
    : `<div class="hempty">Nothing decided for you yet: choices show here once peeak. builds or fixes a job by itself.</div>`;
  box.querySelectorAll("[data-over]").forEach(b => b.onclick = async () => {
    const d = rows[+b.dataset.over];
    const r = await api("/api/engine/overrule", { project: d.project, what: d.what, why: d.why }).catch(x => ({ error: x.message }));
    if (r.error) return toast("Couldn't add it: " + r.error, 4000);
    b.disabled = true; b.textContent = "Added as a note";
    toast(`Added to ${d.project} as an open note: send it when you're ready`, 3500);
  });
}
// Job history (ENGINE_PLAN.md section 5): every job peeak. has seen, with Posted (first time it went In Review on Frame.io)
// and Uploaded (the day its Status/Stage turned Uploaded). Kept per PC in %APPDATA%\peeak\history.json.
async function drawHistory(box) {
  let h = { jobs: {} };
  try { h = await api("/api/history"); } catch (e) { box.innerHTML = `<div class="hempty">Couldn't read the history: ${esc(e.message)}</div>`; return; }
  const rows = Object.values(h.jobs || {}).sort((a, b) => String(b.uploaded || b.posted || b.first_seen || "").localeCompare(String(a.uploaded || a.posted || a.first_seen || "")));
  const d = s => s ? esc(String(s).slice(0, 16)) : '<span class="muted">—</span>';
  box.innerHTML = rows.length ? `<div class="hsub" style="margin:4px 0 8px">Posted = the first time it went to Frame.io for review · Uploaded = the day its Status turned Uploaded. Dates start from when peeak. began keeping history.</div>` +
    rows.map((j, i) => `<div class="hjob" style="--i:${i}"><div class="hjm"><span class="hjc">${esc(j.code || "Job")}</span><span class="tag">${esc(j.status || j.stage || "")}</span>
      <div class="hjt" title="${esc(j.title || "")}">${esc(j.title || "")}</div>
      <div class="hsub">Posted ${d(j.posted)} · Uploaded ${d(j.uploaded)}${(j.frameio_posts || []).length > 1 ? ` · ${j.frameio_posts.length} posts (revisions)` : ""}</div></div>
      ${j.url ? `<a class="hlink" data-nurl="${esc(j.url)}" href="#">Notion</a>` : ""}</div>`).join("")
    : `<div class="hempty">No history yet: peeak. starts it with the next Notion read.</div>`;
  box.querySelectorAll("[data-nurl]").forEach(a => a.onclick = e => { e.preventDefault(); api("/api/open_url", { url: a.dataset.nurl }).catch(x => toast(x.message, 4000)); });
}
function hSlide(nav) {   // move the highlight under the active tab
  const on = nav.querySelector("button.on"), ind = nav.querySelector(".hind");
  if (!on || !ind) return;
  ind.style.left = on.offsetLeft + "px"; ind.style.width = on.offsetWidth + "px";
  ind.style.top = on.offsetTop + "px"; ind.style.height = on.offsetHeight + "px"; ind.style.bottom = "auto";   // the tabs wrap: follow the row
}
function hTabs() {
  const nav = $("#hjtabs");
  if (!nav.querySelector("button")) {
    nav.insertAdjacentHTML("beforeend", HTABS.map(([k, n], i) => `<button data-tab="${k}"${i >= HTABS_MAIN ? ' class="hx"' : ""}>${n}<span class="hn"></span></button>`).join("")
      + `<button class="hmore" data-more aria-expanded="false">More ▾</button>`);
    nav.querySelectorAll("button[data-tab]").forEach(b => b.onclick = () => {
      if (HOME.tab === b.dataset.tab) return;
      HOME.tab = b.dataset.tab; try { localStorage.setItem("peeak.hometab", HOME.tab); } catch (e) {}
      HOME.animate = true; homeDraw();
    });
    const more = nav.querySelector("[data-more]");
    more.onclick = () => { const o = nav.classList.toggle("more"); more.setAttribute("aria-expanded", String(o)); more.textContent = o ? "Less ▴" : "More ▾"; hSlide(nav); };
    addEventListener("resize", () => hSlide(nav));
  }
  nav.querySelectorAll("button[data-tab]").forEach(b => b.classList.toggle("on", b.dataset.tab === HOME.tab));
  hSlide(nav); requestAnimationFrame(() => hSlide(nav));   // now (a hidden window has no frames), and again once laid out
}
async function homeJobs(quiet) {
  let r;
  try { r = await api("/api/jobs/list"); } catch (e) { if (!quiet) $("#hjobs").innerHTML = `<div class="hempty">Couldn't read the jobs: ${esc(e.message)}</div>`; return; }
  if (!HOME.list) HOME.animate = true;   // the first time the list shows, it comes in animated
  loadTally();                           // the points follow the list (an upload lands with it); redrawn only when they changed
  HOME.list = r;
  homeDraw();
  homeReqs();
  const v0 = STR.v; loadStr().then(() => { if (STR.v !== v0 || !$("#hstrsum").textContent) drawHomeStr(); });   // the strategist notes, when they changed
}
// ---------- the greeting (a new one every hour) and the nudges under it ----------
// user, 2026-11-20: "make it change every day? or every hour? ... cycle through positive, cheerful, playful greetings,
// also do reminders like, this project isnt done yet or a new comment in frame.io dropped"
// 2026-11-23 (user: "more greetings on startup ... add emojis to the greetings too make it feel alive"): a new one each
// time peeak. comes to the front on the menu (not while it sits in the background), never the same twice in a row.
const GREET = {
  morning: ["Good morning, {n} ☀️", "Rise and shine, {n} 🌅", "Morning, {n}! Coffee first? ☕", "Top of the morning, {n} 🍀", "Fresh start, {n} 🌱",
            "Early bird gets the cut, {n} 🐦", "Morning, {n}! Let's make today pop 🎬", "Bright and early, {n} 🌤️", "Breakfast and B-roll, {n}? 🥞"],
  afternoon: ["Good afternoon, {n} 🌞", "Hey {n}, back at it? 💪", "Afternoon, {n}! 👋", "Hiya {n} 😄", "Keep that streak going, {n} 🔥",
              "Lunch done? Let's cook, {n} 🍳", "Halfway there, {n} 🚀", "Afternoon vibes, {n} 🎧", "Peak productivity hours, {n} 📈"],
  evening: ["Good evening, {n} 🌇", "Evening, {n}! ✨", "Still going strong, {n}? 💫", "Golden hour, {n} 🌆", "Last stretch, {n} 🏁",
            "Evening session, {n} 🎞️", "Sunset edits hit different, {n} 🌄", "Wind-down cuts, {n} 🕯️"],
  night: ["Burning the midnight oil, {n}? 🌙", "Night owl mode, {n} 🦉", "Late one, {n}? 🌌", "Hey {n}, don't forget to rest 😴",
          "The quiet hours, {n} 🌠", "Lo-fi and late cuts, {n} 🎶", "Stars are out, {n} ⭐"],
  any: ["Hi {n} 👋", "Hey {n} 😊", "Hello {n} 🙌", "Welcome back, {n} 🎉", "Yo {n}! 🤙", "Hey hey, {n}! ✌️", "Look who's here, {n} 👀",
        "Ready to make magic, {n}? 🪄", "Let's cut something great, {n} ✂️", "Good to see you, {n} 💛", "Lights, camera, {n} 🎥",
        "What are we cooking today, {n}? 🍲", "The timeline missed you, {n} 🎞️", "Let's get those views, {n} 📊", "Another day, another banger, {n} 💥",
        "Hooks ready, {n}? 🪝", "Smooth cuts only, {n} 🧈", "Let's ship it, {n} 📦", "Vibe check passed, {n} ✅", "Back in the chair, {n} 🪑",
        "Let's make the strategist smile, {n} 😁", "Clean cuts, {n} ✨", "Let's go, {n}! 🏃"],
};
let GREET_LAST = "", GREET_AT = 0;
function greeting(name, d = new Date()) {
  const h = d.getHours(), dow = d.getDay();
  const part = h >= 5 && h < 12 ? "morning" : h >= 12 && h < 18 ? "afternoon" : h >= 18 && h < 23 ? "evening" : "night";
  const pool = GREET[part].concat(GREET.any);
  if (dow === 5 && h >= 9) pool.push("Happy Friday, {n}! 🎊", "Friday energy, {n}! 🕺");
  if (dow === 1 && h < 13) pool.push("New week, new cuts, {n} 🗓️", "Happy Monday, {n} ☕");
  if (dow === 0 || dow === 6) pool.push("Weekend grind, {n} 🛋️", "Weekend edits, {n}? Respect 🫡");
  let t; do { t = pool[Math.floor(Math.random() * pool.length)].replace("{n}", name); } while (t === GREET_LAST && pool.length > 1);
  return t;
}
function drawGreeting(fresh) {
  if (!HOME.first) return;
  const cur = $("#hhi").textContent;
  if (!fresh && cur && cur.includes(HOME.first)) return;            // the hourly tick keeps it; a new one comes with you
  if (fresh && Date.now() - GREET_AT < 15000 && cur.includes(HOME.first)) return;   // not twice in a few seconds
  const t = greeting(HOME.first);
  GREET_LAST = t; GREET_AT = Date.now();
  $("#hhi").textContent = t; $("#hhi").classList.remove("hpopin"); void $("#hhi").offsetWidth; $("#hhi").classList.add("hpopin");
}
setInterval(() => { if ($("#home").classList.contains("show")) { drawGreeting(); drawNudges(); } }, 60000);
window.addEventListener("focus", () => { if ($("#home").classList.contains("show")) drawGreeting(true); });
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && $("#home").classList.contains("show")) drawGreeting(true); });
const fioSeen = () => { try { return JSON.parse(localStorage.getItem("peeak.fioseen") || "{}"); } catch (e) { return {}; } };
function drawNudges() {
  const r = HOME.list, box = $("#hnudges");
  if (!r || !box) return;
  const out = [], seen = fioSeen(), h = new Date().getHours();
  const jobs = r.jobs || [], by = k => jobs.filter(j => j.kind === k);
  // 1 a new Frame.io comment (more comments on the newest upload than when you last looked)
  const fio = jobs.filter(j => j.frameio && j.frameio.comments && j.kind !== "uploaded");
  if (localStorage.getItem("peeak.fioseen") === null) {   // the first look: what's already there isn't news
    const s = {}; fio.forEach(j => s[j.code] = j.frameio.comments); try { localStorage.setItem("peeak.fioseen", JSON.stringify(s)); } catch (e) {}
    Object.assign(seen, s);
  }
  const fresh = fio.filter(j => (seen[j.code] || 0) < j.frameio.comments);
  if (fresh.length) out.push({ icon: "💬", cls: "hot", text: fresh.length === 1 ? `A new comment dropped on Frame.io for ${fresh[0].code} (${fresh[0].frameio.comments} on v${fresh[0].frameio.version})`
    : `New Frame.io comments on ${fresh.map(j => j.code).join(", ")}`, act: "fio", tab: fresh.some(j => j.kind === "revision") ? "revision" : fresh[0].kind });
  // 2 a project that isn't done: notes still open on its newest version
  const names = (PROJECTS || []).map(p => p.name), newest = new Map();   // each job's newest version (its batch and code, jkNewest)
  jobs.forEach(j => { const n = jkNewest(names, j.code, j.title), p = n && PROJECTS.find(x => x.name === n); if (p) newest.set(n, { p, code: j.code || jkCode(n) }); });
  const open = [...newest.values()].filter(x => x.p.open > 0).sort((a, b) => b.p.open - a.p.open);
  if (open.length) { const { p, code } = open[0];
    out.push({ icon: "✎", text: `${code} ${verLabel(p.name)} isn't done yet: ${p.open} open note${p.open > 1 ? "s" : ""} to send to Claude`, act: "open", project: p.name }); }
  // 3 what's next
  const fr = by("new"), next = fr.find(j => !j.ai);
  if (next) out.push({ icon: "▶", text: fr.length > 1 ? `${next.code} is up next · ${fr.length} new jobs waiting` : `${next.code} is up next`, act: "tab", tab: "new" });
  // 4 revisions and reviews
  const rev = by("revision");
  if (rev.length && !fresh.length) out.push({ icon: "↻", text: `${rev.length} revision${rev.length > 1 ? "s" : ""} to work on: ${rev.map(j => j.code).join(", ")}`, act: "tab", tab: "revision" });
  const inrev = by("lead_review").concat(by("strat_review"));
  if (inrev.length && out.length < 4) out.push({ icon: "⏳", text: `${inrev.map(j => j.code).join(" and ")} ${inrev.length > 1 ? "are" : "is"} with the reviewer: fingers crossed`, act: "tab", tab: by("lead_review").length ? "lead_review" : "strat_review" });
  // 5 ready to go out, and the wins
  const up = by("upload");
  if (up.length && out.length < 4) out.push({ icon: "⤓", text: `${up.length} job${up.length > 1 ? "s" : ""} ready for upload`, act: "tab", tab: "upload" });
  const wk = by("uploaded").filter(j => j.uploaded && (Date.now() - new Date(j.uploaded + "T12:00:00").getTime()) < 7 * 864e5);
  if (wk.length && out.length < 4) out.push({ icon: "🎉", cls: "win", text: `${wk.length} uploaded this week. Nice work!`, act: "tab", tab: "uploaded" });
  // the week's points live in their own tab (Points); News only cheers when the quota is reached
  const tal = HOME.tally && HOME.tally.ok ? HOME.tally : null;
  if (tal && tal.week.met) out.splice(Math.min(1, out.length), 0, { icon: "🏆", cls: "win", text: `Quota reached: ${tal.week.points}/${tal.week.quota} points this week. Keep it rolling!`, act: "tally" });
  // 6 Claude can't hear the buttons right now
  // only when it matters (2026-11-23): new jobs waiting, the engine not building them, and no Claude tab to start them
  if (!r.listening && by("new").some(j => !j.ai) && !((r.engine || {}).auto_builds)) out.unshift({ icon: "▶", cls: "warn", text: `New jobs are waiting: press Start on one, or turn on “Build new jobs by themselves” in Setup. Their own tabs open from your “${TABS.clip}” tab in Claude once it listens`, act: "setup" });
  // 7 a little push for the time of day when there's room
  if (out.length < 3) out.push({ icon: "✦", cls: "soft", text: h < 12 ? "Fresh eyes catch the best cuts. Start with the hardest one." : h < 15 ? "Small fixes, big wins. One note at a time."
    : h < 18 ? "Afternoon push: one more revision and you're flying." : h < 23 ? "Wrap one thing up before you call it a day." : "Late one? Save your work and get some rest." });
  const html = out.slice(0, 4).map((n, i) => `<button class="hnudge ${n.cls || ""}" data-i="${i}" style="--i:${i}"${n.act ? "" : " disabled"}><i>${n.icon}</i><span>${esc(n.text)}</span>${n.act ? '<b>›</b>' : ""}</button>`).join("");
  newsHead(out.slice(0, 4));
  if (box.dataset.html === html) return;          // nothing changed: leave them be (no re-animation on each refresh)
  box.dataset.html = html; box.innerHTML = html;
  box.querySelectorAll(".hnudge").forEach(b => b.onclick = () => {
    const n = out[+b.dataset.i];
    if (n.act === "fio") { const s = fioSeen(); fio.forEach(j => s[j.code] = j.frameio.comments); try { localStorage.setItem("peeak.fioseen", JSON.stringify(s)); } catch (e) {} }
    if (n.act === "open") { showHome(false); if (n.project !== projName) openProject(n.project); return; }
    if (n.act === "tally") { accSet("pts", true); setTimeout(() => $("#haccpts").scrollIntoView({ behavior: "smooth", block: "center" }), 200); return; }
    if (n.act === "setup") { const sb = $("#hsetupbox"); if (!sb.classList.contains("show")) $("#hsetup").click(); sb.scrollIntoView({ behavior: "smooth", block: "start" }); return; }
    if (n.tab) { HOME.tab = n.tab; try { localStorage.setItem("peeak.hometab", HOME.tab); } catch (e) {} HOME.animate = true; homeDraw(); $("#hjtabs").scrollIntoView({ behavior: "smooth", block: "center" }); }
    if (n.act === "fio") drawNudges();
  });
}
// ---------- News and Points fold-out tabs (user, 2026-11-20: "one click and it shows everything, reclick and it hides it") ----
const ACC = { news: "#haccnews", pts: "#haccpts", str: "#haccstr" };
const accState = () => { try { return JSON.parse(localStorage.getItem("peeak.acc") || "{}"); } catch (e) { return {}; } };
function accSet(which, open) {
  const el = $(ACC[which]); el.classList.toggle("open", open); el.querySelector(".hacch").setAttribute("aria-expanded", open);
  const s = accState(); s[which] = open; try { localStorage.setItem("peeak.acc", JSON.stringify(s)); } catch (e) {}
  if (which === "news" && open) {   // they slide in again, and the dot clears
    delete $("#hnudges").dataset.html; delete $("#hfeed").dataset.html; drawHomeFeed(); drawNudges();
    if (!HOME.list) $("#haccnews").classList.toggle("new", newsFeedHead());
  }
  if (which === "pts" && open) animateTally();
  if (which === "str" && open) { drawHomeStr(); const v0 = STR.v; loadStr(true).then(() => { if (STR.v !== v0) drawHomeStr(); }); }   // opening it reads the file again
}
$("#hnewsbtn").onclick = () => accSet("news", !$("#haccnews").classList.contains("open"));
$("#hptsbtn").onclick = () => accSet("pts", !$("#haccpts").classList.contains("open"));
$("#hstrbtn").onclick = () => accSet("str", !$("#haccstr").classList.contains("open"));
// the top bar's bell (menu redesign 2026-11-26): opens News where it sits and brings it into view; its dot is News's dot
$("#hbell").onclick = () => { accSet("news", true); $("#haccnews").scrollIntoView({ behavior: "smooth", block: "center" }); };
(() => { const s = accState(); for (const k in ACC) if (s[k]) { $(ACC[k]).classList.add("open"); $(ACC[k]).querySelector(".hacch").setAttribute("aria-expanded", true); } })();
function newsHead(items) {   // News's header: the top item at a glance, and a red dot when something changed since you looked
  const real = items.filter(n => n.cls !== "soft"), acc = $("#haccnews");
  $("#hnewssum").textContent = real.length ? real[0].text + (real.length > 1 ? `  · +${real.length - 1} more` : "") : "All quiet";
  const key = real.map(n => n.text.replace(/ · (\d+ days? left|last day!)$/, "")).join("|");
  let seen = null; try { seen = localStorage.getItem("peeak.newsseen"); } catch (e) {}
  // first look ever, the start screen still filling in (jobs, then points and projects arrive in turn), or News is open:
  // what's there counts as seen; only later changes light the dot
  const settling = !HOME.shownAt || Date.now() - HOME.shownAt < 8000;
  if (seen === null || settling || acc.classList.contains("open")) { seen = key; try { localStorage.setItem("peeak.newsseen", key); } catch (e) {} }
  // a new Frame.io comment always lights the dot until News is opened, even if it arrived while peeak. was closed
  const hotKey = real.filter(n => n.cls === "hot").map(n => n.text).join("|");
  let hotSeen = ""; try { hotSeen = localStorage.getItem("peeak.newshotseen") || ""; } catch (e) {}
  if (acc.classList.contains("open")) { hotSeen = hotKey; try { localStorage.setItem("peeak.newshotseen", hotKey); } catch (e) {} }
  acc.classList.toggle("new", (!!key && key !== seen) || (!!hotKey && hotKey !== hotSeen) || newsFeedHead());
}
function newsFeedHead() {   // the notifications feed's part of News's header (2026-11-21): anything unseen leads it and lights the dot
  const acc = $("#haccnews"), open = acc.classList.contains("open"), fseen = notifSeen();
  const fresh = NOTIF.items.filter(i => i.id > fseen && i.level !== "info");
  if (fresh.length && !open) $("#hnewssum").textContent = fresh[0].title + (fresh.length > 1 ? `  · +${fresh.length - 1} more` : "");
  if (open && NOTIF.items.some(i => i.id > fseen)) setTimeout(notifMarkSeen, 1500);   // News is open: it's been seen
  return !!fresh.length && !open;
}
// ---------- the weekly tally: 3 points a clip/UGC ad, 5 an AI ad or VSL, once it's Uploaded in Notion, in the week of its
// Uploaded Date (2026-11-26: not when it's posted on Frame.io or goes to In Revision); quota 15, weeks Monday to Sunday
async function loadTally() {
  let t; try { t = await api("/api/tally"); } catch (e) { t = null; }
  const sig = JSON.stringify(t);
  if (sig === HOME.tallySig) return;                 // read with every job list; drawn only when it changed
  HOME.tallySig = sig; HOME.tally = t;
  drawTally(); drawNudges();
}
const fmtDay = s => { const d = new Date(s + "T12:00:00"); return d.toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" }); };
function tallyNeed(left, r) {   // what still gets you there: clip jobs, AI ads, or a mix
  if (left <= 0) return "";
  const clips = Math.ceil(left / r.clip), ais = Math.ceil(left / r.ai);
  const mix = left > r.ai ? `, or 1 AI ad + ${Math.ceil((left - r.ai) / r.clip)} clip job${Math.ceil((left - r.ai) / r.clip) > 1 ? "s" : ""}` : "";
  return `${left} more point${left > 1 ? "s" : ""}: ${clips} clip job${clips > 1 ? "s" : ""}${ais < clips ? `, or ${ais} AI ad${ais > 1 ? "s" : ""}` : ""}${mix}`;
}
function drawTally() {
  const t = HOME.tally, box = $("#htally");
  if (!t || !t.ok) { box.innerHTML = ""; return; }
  const w = t.week, r = t.rules, pct = Math.min(100, Math.round(w.points / w.quota * 100)), left = w.quota - w.points;
  const hist = [...t.history].reverse().concat([w]), top = Math.max(w.quota, ...hist.map(h => h.points));
  box.classList.toggle("met", w.met);
  box.innerHTML = `<div class="hrow"><h2>This week</h2><span class="grow"></span><span class="muted" style="font-size:12px">${fmtDay(w.start)} – ${fmtDay(w.end)} · ${t.days_left ? `${t.days_left} day${t.days_left > 1 ? "s" : ""} left` : "last day"}</span></div>
    <div class="tbig"><b id="tpts">0</b><span>/ ${w.quota} points</span></div>
    <div class="tbar"><i style="width:0"></i></div>
    <div class="tsub">${w.videos ? `${w.videos} video${w.videos > 1 ? "s" : ""} uploaded: ${w.clips} clip${w.clips === 1 ? "" : "s"} (${w.clips * r.clip} pts)${w.ai ? ` · ${w.ai} AI or VSL (${w.ai * r.ai} pts)` : ""}` : "Nothing uploaded yet this week"} · ${r.clip} a clip, ${r.ai} an AI ad or VSL, once it's Uploaded in Notion</div>
    <div class="tneed">${w.met ? `Quota reached${w.points > w.quota ? ` with ${w.points - w.quota} to spare` : ""}! 🎉 Great week.` : tallyNeed(left, r)}</div>
    ${w.jobs.length ? `<details class="tlist"><summary>What scored this week</summary>${w.jobs.map(j => `<div class="trow"><span class="tc">${esc(j.code)}</span><span class="tt" title="${esc(j.title)}">${esc(hTitle(j.title, j.code))}</span><span class="muted">${fmtDay(j.date)}</span><span class="tp${j.ai ? " ai" : ""}">+${j.points}${j.ai ? " AI" : ""}</span></div>`).join("")}</details>` : ""}
    <div class="thist"><span class="tq" style="bottom:${Math.round(w.quota / top * 38) + 16}px" title="the quota: ${w.quota} points"></span>${hist.map(h => `<div title="${fmtDay(h.start)}: ${h.points} points, ${h.videos} video${h.videos === 1 ? "" : "s"}"><i class="${h === w ? "now" : h.met ? "met" : ""}" style="height:0" data-h="${Math.max(2, Math.round(h.points / top * 38))}"></i><span>${h === w ? "this wk" : new Date(h.start + "T12:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" })}</span></div>`).join("")}</div>
    ${t.undated.length ? `<div class="muted hsub">${t.undated.length} uploaded job${t.undated.length > 1 ? "s" : ""} without an Uploaded Date in Notion (${esc(t.undated.slice(0, 4).join(", "))}${t.undated.length > 4 ? "…" : ""}): they count once Notion has the date.</div>` : ""}`;
  box.dataset.pct = pct; box.dataset.pts = w.points;
  // Points's header: the score and a mini bar, so it says how the week goes even folded
  $("#hptssum").innerHTML = `<span>${w.met ? "Quota reached 🎉" : `${w.points} / ${w.quota} this week`}${t.days_left ? ` · ${t.days_left}d left` : ""}</span><span class="mini"><i class="${w.met ? "met" : ""}" style="width:${pct}%"></i></span>`;
  if ($("#haccpts").classList.contains("open")) animateTally();
}
function animateTally() {   // the bar fills, the history grows and the number counts up, each time Points opens
  const box = $("#htally"), bar = box.querySelector(".tbar i"), el = $("#tpts");
  if (!bar || !el) return;
  const pct = +box.dataset.pct || 0, pts = +box.dataset.pts || 0;
  bar.style.transition = "none"; bar.style.width = "0"; box.querySelectorAll(".thist i").forEach(i => { i.style.transition = "none"; i.style.height = "0"; });
  void bar.offsetWidth; bar.style.transition = ""; box.querySelectorAll(".thist i").forEach(i => i.style.transition = "");
  setTimeout(() => { bar.style.width = pct + "%"; box.querySelectorAll(".thist i").forEach(i => i.style.height = i.dataset.h + "px"); }, 40);
  const t0 = performance.now(), dur = 900;
  const step = now => { const k = Math.min(1, (now - t0) / dur); el.textContent = Math.round(pts * (1 - Math.pow(1 - k, 3))); if (k < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step); setTimeout(() => { el.textContent = pts; }, dur + 100);   // a hidden window has no frames
}
const rvSeen = j => !!(j && j.ready && (UI.rvSeen || {})[j.code + "|" + j.ready.at]);
// a job being worked on changed on disk (its hand-over file, a "ready" ping): the menu's list is read again within ~1.5 s,
// so its Review button lights up right away (not on the 30-second refresh)
addEventListener("peeakfiles", e => {
  const codes = e.detail || [], mine = (HOME.list && HOME.list.jobs || []).filter(j => j.kind === "doing" || j.kind === "revision").map(j => j.code);
  if (!$("#home").classList.contains("show") || !(codes.includes("*") || codes.some(c => mine.includes(c)))) return;
  clearTimeout(HOME.fileT); HOME.fileT = setTimeout(() => homeJobs(true), 1500);
});
function homeDraw() {
  const r = HOME.list; if (!r) return;
  setTimeout(drawNudges, 0);
  const live = r.source === "notion";
  $("#hsrc").textContent = live ? `Live from Notion · ${(r.updated || "").slice(11, 16)}` : r.updated ? `Claude's check · ${esc(r.updated.slice(5))}` : "";
  $("#hsrc").title = live ? "Read just now with your Notion key" : "The list Claude's new-job check keeps (8, 11, 14 and 17 h). ⟳ asks Claude for a fresh one.";
  // tabs (user, 2026-11-20: "a tab for jobs being worked on, jobs with revisions in frame.io, and jobs ready for upload";
  // then uploaded ones too)
  const by = k => r.jobs.filter(j => j.kind === k), fresh = by("new"), next = fresh.find(j => !j.ai);
  if (!HTABS.some(t => t[0] === HOME.tab)) HOME.tab = (() => { try { const t = localStorage.getItem("peeak.hometab"); return HTABS.some(x => x[0] === t) ? t : "new"; } catch (e) { return "new"; } })();
  hTabs();
  $("#hjtabs").querySelectorAll("button[data-tab]").forEach(b => {   // the counts; a changed count pops; a tab with a job to review glows
    const n = by(b.dataset.tab).length, s = b.querySelector(".hn"), was = s.textContent;
    b.classList.toggle("hasready", by(b.dataset.tab).some(j => j.ready && !rvSeen(j)));
    s.textContent = n || ""; if (was !== s.textContent && was !== "") { s.classList.remove("pop"); void s.offsetWidth; s.classList.add("pop"); }
  });
  // its newest preview, if any: the exact code and the title's batch (2026-12-04: "includes" took CR-050's for CR-05, and a
  // text sort took Batch 48's for Batch 44 and v9 over v10)
  const proj = j => jkNewest((PROJECTS || []).map(p => p.name), j.code, j.title);
  const ck = j => j.title || j.code;     // the comments box is per job (batch + code), not per code
  let i = 0;
  const row = j => {
    const f = j.frameio, pv = j.code && proj(j);
    return `<div class="hjob${j === next ? " next" : ""}" style="--i:${i++}">
      <div class="hjm"><span class="hjc">${esc(j.code || "Job")}</span>${j === next ? '<span class="tag up">Up next</span>' : ""}${j.ai ? `<span class="tag ai" title="An AI ad: it runs in its own Claude tab, with the AI brain and Revana">AI</span>` : ""}${j.priority ? `<span class="tag">${esc(j.priority)}</span>` : ""}${j.kind === "uploaded" ? `<span class="tag">Uploaded${j.uploaded ? " " + esc(j.uploaded.slice(5)) : ""}</span>` : j.kind !== "new" && (j.label || j.status) ? `<span class="tag" title="What Notion says">${esc(j.label || j.status)}</span>` : ""}${j.work ? `<span class="tag work" title="Being worked on now">${esc(j.work)}</span>` : ""}${f && f.comments ? `<span class="tag" title="${esc(f.uploads.join(", "))}">${f.comments} comment${f.comments === 1 ? "" : "s"} on v${f.version}</span>` : ""}${j.code && HOME.tabs && HOME.tabs[j.code] ? `<span class="tag" title="This job runs in its own Claude tab, under its mother tab in Claude's sidebar">Tab ${esc(HOME.tabs[j.code].name)}</span>` : ""}
        <div class="hjt" title="${esc(j.title)}">${esc(hTitle(j.title, j.code))}</div></div>
      ${j.kind === "new" && j.build && j.build.state === "working" ? `<span class="tag" title="${esc(j.build.step || "")}">Building in the background</span>`
        : j.kind === "new" && j.build && j.build.state === "done" && j.build.project ? `<button class="btn primary" data-open="${esc(j.build.project)}" title="Built in the background: open it in the player">View</button>`
        : j.kind === "new" && pv && !j.ai ? ""     /* already built (it has previews): View below, no Start (user, 2026-11-22) */
        : j.kind === "new" ? (j.build && j.build.state === "failed" ? `<span class="tag warn" title="${esc(j.build.step || "")}">Needs you</span>` : "") + (j.ai ? ((r.engine || {}).ai_jobs ? (j.ai_state && ["quoting", "refs", "generating"].includes(j.ai_state.state)
            ? `<span class="tag" title="${esc(j.ai_state.step || "")}">${j.ai_state.state === "quoting" ? "Quoting (free)" : j.ai_state.state === "refs" ? "Making references" : "Generating"}</span>`
            : `<button class="btn aiquote" data-aiq="${esc(j.code)}" data-aiqu="${esc(j.url || "")}" title="peeak.'s background Claude plans it and prices it on Revana. Free: nothing is generated until you approve the quote in Control">${j.ai_state && j.ai_state.state === "quoted" ? "Quote ready: see Control" : "Get a quote"}</button>`) : "")
            + `<button class="btn aistart" data-start="${esc(j.url)}" title="Opens this AI ad in its own Claude tab: a card in your ${esc(TABS.ai)} tab in Claude, one click">Start in its own tab</button>`
        : (j.prep && j.prep.state === "working" ? `<span class="tag prep" title="${esc(j.prep.step || "")}">Prepping</span>`
            : j.prep && j.prep.state === "done" ? `<span class="tag prep done" title="${esc(j.prep.step || "")}">✓ Prepped</span>` : "")
          + `<button class="btn ${j === next ? "primary" : ""}" data-start="${esc(j.url)}">Start</button>`) : ""}
      ${j.ready ? (() => { const fresh = !rvSeen(j); return `${fresh ? `<span class="tag rvtag">Ready to review</span>` : ""}<button class="btn primary rvbtn${fresh ? " fresh" : ""}" data-rv="${esc(j.code + "|" + j.ready.at)}" data-rvp="${esc(j.ready.project)}" title="${j.ready.what === "revision" ? "The fix is done" : "Built and handed over"} (${esc(j.ready.at.slice(5, 16))}): open ${esc(j.ready.project)} in the player, H1 first">Review</button>`; })()
        : pv && (j.kind !== "new" || (!j.build && !j.ai)) && !(j.build && j.build.state === "done") ? `<button class="btn" data-open="${esc(pv)}" title="Open ${esc(pv)} in the player">${j.kind === "new" ? "View" : "Review"}</button>` : ""}
      ${j.code && (j.kind === "revision" || ((j.kind === "lead_review" || j.kind === "strat_review") && f)) ? `<button class="btn hcmbtn${HOME.cmOpen.has(ck(j)) ? " on" : ""}" data-cm="${esc(ck(j))}" title="The strategist's Frame.io comments, and what peeak. did about each">Comments <span class="hcmar">▾</span></button>` : ""}
      ${f && f.link && j.kind !== "new" ? `<a class="hlink" href="${esc(safeUrl(f.link))}" target="_blank" title="Open its Frame.io share">Frame.io</a>` : ""}
      ${j.url ? `<a class="hlink" href="${esc(safeUrl(j.url))}" target="_blank">Notion</a>` : ""}</div>` +
      (j.code && HOME.cmOpen.has(ck(j)) ? `<div class="hcm" data-cmbox="${esc(ck(j))}">${HOME.cm[ck(j)] ? cmHtml(HOME.cm[ck(j)]) : '<div class="hsub">Reading the comments…</div>'}</div>` : "");
  };
  const empty = { new: "No new jobs for you right now.", doing: "Nothing being worked on.", review: "Nothing in review right now.", revision: "No revisions waiting.",
    upload: r.source === "notion" ? "Nothing ready for upload." : "Nothing ready for upload in Claude's list (it reads the editing views; ⟳ asks for a fuller one).",
    uploaded: "Nothing uploaded yet." };
  const box = $("#hjobs");
  if (HOME.tab === "history") { drawHistory(box); return; }
  if (HOME.tab === "decided") { drawDecided(box); return; }
  if (HOME.tab === "standing") { drawStanding(box); return; }
  box.innerHTML = (r.error ? `<div class="hempty">${esc(r.error)}</div>` : "") +
    (by(HOME.tab).length ? by(HOME.tab).map(row).join("") : `<div class="hempty">${empty[HOME.tab]}</div>`) +
    (r.live_error ? `<div class="hsub" style="color:var(--danger)">Notion key: ${esc(r.live_error)} (showing Claude's list)</div>` : "") +
    (!r.listening && HOME.tab === "new" && by("new").some(j => !j.ai) && !((r.engine || {}).auto_builds) ? `<div class="hsub">Start builds a job in peeak. and opens its own Claude tab from your “${esc(TABS.clip)}” tab, which isn't listening right now (in it, type “be the peeak. mother tab for clip jobs”; Setup ▸ Claude for clip jobs has its name). Or let peeak. build new jobs by itself (Setup ▸ Jobs).</div>` : "");
  if (HOME.animate) { box.classList.remove("anim"); void box.offsetWidth; box.classList.add("anim"); HOME.animate = false; clearTimeout(HOME.animT); HOME.animT = setTimeout(() => box.classList.remove("anim"), 900); }
  box.querySelectorAll("[data-start]").forEach(b => b.onclick = () => startJob(r.jobs.find(j => j.url === b.dataset.start)));
  box.querySelectorAll("[data-aiq]").forEach(b => b.onclick = async () => {   // AI jobs in peeak.: the free quote (peeak_ai.py)
    // this job (its Notion page, else its batch + code), never the first job with the code: codes repeat across batches
    const j = r.jobs.find(x => b.dataset.aiqu && x.url === b.dataset.aiqu) || r.jobs.find(x => x.code === b.dataset.aiq && !b.dataset.aiqu);
    if (j && j.ai_state && j.ai_state.state === "quoted") { $("#hctl").scrollIntoView({ behavior: "smooth", block: "start" }); return; }
    b.disabled = true;
    const res = await api("/api/ai/quote", { code: b.dataset.aiq, title: j ? j.title : null, url: b.dataset.aiqu || null }).catch(e => ({ ok: false, error: e.message }));
    toast(res.ok ? "Getting a free quote: it shows in Control when it's ready" : "Couldn't: " + (res.error || ""), res.ok ? 3500 : 5000);
    homeJobs(true); loadControl();
  });
  box.querySelectorAll("[data-rv]").forEach(b => b.onclick = async () => {   // Review a finished job: seen from now on, H1 first
    UI.rvSeen = UI.rvSeen || {}; UI.rvSeen[b.dataset.rv] = Date.now(); saveUI();
    const p = b.dataset.rvp;
    if (!PROJECTS.some(x => x.name === p)) { try { PROJECTS = await api("/api/projects"); } catch (e) {} }
    if (!PROJECTS.some(x => x.name === p)) return toast("Its previews aren't there yet: give it a moment", 3000);
    showHome(false); $("#proj").value = p; tl = null; selMk = selNote = null; selClip = null; loadProject(p, "H1");
    homeDraw();
  });
  box.querySelectorAll("[data-open]").forEach(b => b.onclick = () => { if (FULL && /DEMO-/.test(b.dataset.open)) return toast("In a real run this opens the job in the player", 2600); showHome(false); if (b.dataset.open !== projName) openProject(b.dataset.open); });
  box.querySelectorAll("[data-cm]").forEach(b => b.onclick = () => { const c = b.dataset.cm; if (HOME.cmOpen.has(c)) HOME.cmOpen.delete(c); else HOME.cmOpen.add(c); homeDraw(); });
  HOME.cmOpen.forEach(c => loadCm(c));
  cmWire(box);
}
// Revision comments (user, 2026-11-23: "a drop down button on every single job going through revision, showing all the
// comments done by the strategist in frame.io" ... "at least we have a basis on what peeak. changed"): each comment with its
// hook and time, and what peeak. did about it (the reply on the note made from it); the engine's round on top.
HOME.cmOpen = new Set(); HOME.cm = {}; HOME.cmDet = new Set();
async function loadCm(code) {
  if (HOME.cmBusy && HOME.cmBusy[code]) return;
  HOME.cmBusy = HOME.cmBusy || {}; HOME.cmBusy[code] = true;
  try { HOME.cm[code] = await api("/api/jobs/comments?code=" + encodeURIComponent(jkCode(code) || code) + "&title=" + encodeURIComponent(code)); } catch (e) { HOME.cm[code] = { ok: false, error: e.message }; }
  HOME.cmBusy[code] = false;
  const el = document.querySelector(`#hjobs [data-cmbox="${CSS.escape(code)}"]`);
  if (el) { el.innerHTML = cmHtml(HOME.cm[code]); cmWire(el); }
}
function cmTc(tc) { const m = String(tc || "").match(/^(\d\d):(\d\d):(\d\d):\d\d/); if (!m) return ""; const s = +m[1] * 3600 + +m[2] * 60 + +m[3]; return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; }
function cmHtml(d) {
  if (!d || d.ok === false) return `<div class="hsub" style="color:var(--danger)">Couldn't read the comments: ${esc((d && d.error) || "")}</div>`;
  const hk = h => /^H\d+$/i.test(h || "") ? +h.slice(1) : 99;   // hooks in order, then the body
  const cs = (d.comments || []).slice().sort((a, b) => hk(a.hook) - hk(b.hook) || String(a.tc).localeCompare(String(b.tc)));
  const rd = d.round, mins = s => s ? `${Math.round(s / 60)} min` : "";
  const fixed = cs.filter(c => c.fix && c.fix.status === "done").length;
  let head = "";
  if (rd) head = rd.state === "done" ? `✓ peeak. fixed it${rd.round ? ` · round ${esc(rd.round)}` : ""}${rd.secs ? ` · ${mins(rd.secs)}` : ""}`
    : rd.state === "working" ? `⏳ peeak. is fixing it now · ${esc(rd.step || "")}`
    : rd.state === "waiting" ? "⏳ Waiting for the comments to settle, then peeak. starts the fix"
    : rd.state === "ready" ? "⏳ Starting the fix soon"
    : rd.needs_you ? `⚠ Needs you: ${esc(rd.needs_you)} <a href="#" class="hlink" data-cmstand>Answer it</a>` : rd.state === "failed" ? `⚠ The fix stopped: ${esc(rd.step || "")}` : "";
  const sub = d.last_round ? `The new upload has no comments yet: the last round's (${esc(d.last_round)}) and what peeak. did.` : cs.length ? `${cs.length} comment${cs.length > 1 ? "s" : ""} on v${d.version} · ${fixed} fixed` : "";
  const st = c => !c.fix ? `<span class="hcmst none">Not picked up yet</span>`
    : c.fix.status === "done" ? `<span class="hcmst ok">✓ Fixed</span>`
    : c.fix.status === "working" || c.fix.status === "queued" ? `<span class="hcmst wk">⏳ Fixing</span>` : `<span class="hcmst op">• Open</span>`;
  return (head ? `<div class="hcmhead">${head}</div>` : "") + (sub ? `<div class="hsub" style="margin-bottom:6px">${sub}</div>` : "") +
    (cs.length ? cs.map(c => `<details class="hcmi" data-k="${esc(c.upload + "#" + c.n)}"${HOME.cmDet.has(c.upload + "#" + c.n) ? " open" : ""}><summary><span class="hcmtc">${esc(c.hook || "")}${c.hook && c.tc ? " · " : ""}${esc(cmTc(c.tc))}</span>
        <span class="hcmtx">${esc(c.text || "(no words)")}</span>${st(c)}</summary>
        <div class="hcmd">${c.author ? `<div class="hsub">${esc(c.author)}${c.age ? ` · ${esc(c.age)} ago` : ""} · #${c.n}</div>` : ""}
          <div class="hcmfull">${esc(c.text || "")}</div>
          ${c.fix && c.fix.reply ? `<div class="hcmreply"><b>peeak.:</b> ${esc(c.fix.reply)}</div>` : c.fix ? `<div class="hsub">peeak. has this as a note on ${esc(c.fix.project || "the project")}, not fixed yet.</div>` : `<div class="hsub">No note for it yet: peeak. picks comments up once the job is In Revision.</div>`}
          ${c.fix && c.fix.project ? `<button class="btn" data-cmopen="${esc(c.fix.project)}" data-tc="${esc(c.tc)}">Open in the player</button>` : ""}</div></details>`).join("")
      : `<div class="hsub">${esc(d.note || "No comments on the newest upload.")}</div>`) +
    (rd && rd.decided && rd.decided.length ? `<div class="hsub" style="margin-top:8px">${rd.decided.length} choice${rd.decided.length > 1 ? "s" : ""} made for you this round: see <a href="#" class="hlink" data-cmdec>Decided for you</a></div>` : "");
}
function cmWire(root) {
  root.querySelectorAll("details.hcmi").forEach(d => d.ontoggle = () => { if (d.open) HOME.cmDet.add(d.dataset.k); else HOME.cmDet.delete(d.dataset.k); });
  root.querySelectorAll("[data-cmopen]").forEach(b => b.onclick = () => { showHome(false); if (b.dataset.cmopen !== projName) openProject(b.dataset.cmopen); });
  root.querySelectorAll("[data-cmstand]").forEach(a => a.onclick = e => { e.preventDefault(); HOME.tab = "standing"; HOME.animate = true; homeDraw(); });
  root.querySelectorAll("[data-cmdec]").forEach(a => a.onclick = e => { e.preventDefault(); HOME.tab = "decided"; HOME.animate = true; homeDraw(); });
}
function startJob(j) {
  // AI ads (the word "AI" in the title, or an AI ad format) go to the AI ads' mother tab (Setup ▸ Claude for AI ads, 2026-11-27)
  const ai = !!j.ai;
  ask(`Start ${j.code || "this job"}${ai ? " in its own tab" : ""}?`,
    `<div class="expname" style="margin-top:0">${esc(j.title)}</div>
     ${ai ? `<ol class="hsteps"><li>It's an AI ad, so it gets its own Claude tab with the AI brain and Revana: a card appears in your “${esc(TABS.ai)}” tab in Claude, click it once, and the job's tab opens under it.</li>
       <li>It makes the references first (characters, sets) and checks with you there, then the video from them.</li>
       <li>Revana uses credits: Claude tells you the cost there and waits for your OK before it generates.</li></ol>`
     : `<ol class="hsteps"><li>peeak.'s own team builds it in the background: the editor makes the whole video, the strategist reviews it against what this strategist usually wants, the editor fixes, then the final QA.</li>
       <li>When it starts, it also gets its own Claude tab, for anything you want to do on it by hand: a card appears in your “${esc(TABS.clip)}” tab in Claude, click it once, and the job's tab opens under it.</li>
       <li>It runs next to your other jobs (up to the number in Setup ▸ Jobs); if all are busy it waits for the next free one.</li>
       <li>Follow it in Control and the Working tab; when it's ready, Review lights up.</li></ol>`}
     <div class="muted hsub">Nothing changes on Notion, and nothing is exported or posted.</div>`,
    "Start", async () => {
      const r = await api("/api/jobs/request", { kind: ai ? "start_ai_job" : "start_job", job: j }).catch(e => ({ ok: false, error: e.message }));
      if (!r.ok) return toast("Couldn't start: " + (r.error || ""), 5000);
      if (ai) toast(r.already ? `${j.code || "This job"} is already on its way: click its card in your “${TABS.ai}” tab` : `Sent: click the ${j.code || "job"} card in your “${TABS.ai}” tab in Claude to open its own tab`, 3200);
      else toast(r.already ? `${j.code} is already in peeak.'s queue` : r.paused ? `${j.code} is queued: it starts when you resume peeak.`
        : r.working >= r.max_jobs ? `${j.code} is queued: it starts when one of the ${r.max_jobs} running jobs finishes` : `${j.code} is starting in peeak.`, 3500);
      homeReqs(); homeJobs(true); loadControl();
    });
}
async function homeReqs() {
  clearTimeout(HOME.reqTimer);
  let rs = [], lis = {};
  try { const d = await api("/api/requests"); rs = (d.requests || []).filter(r => ["start_job", "start_ai_job", "job_tab", "refresh_jobs"].includes(r.kind)); lis = d.listening || {}; } catch (e) {}
  // one Claude tab per job (user, 2026-11-23: "go with A, one new tab per job"): the tab that took each job, from its request
  const tabs = {};
  for (const r of rs.slice().reverse()) if (r.tab && r.tab.name && r.job && r.job.code && r.status !== "failed") tabs[r.job.code] = r.tab;
  if (JSON.stringify(tabs) !== JSON.stringify(HOME.tabs || {})) { HOME.tabs = tabs; if ($("#home").classList.contains("show")) setTimeout(homeDraw, 0); }
  const live = rs.filter(r => r.status === "waiting" || r.status === "taken"), last = rs[0];
  const show = live[0] || (last && (Date.now() - new Date((last.taken_at || last.at).replace(" ", "T")).getTime()) < 30 * 60000 ? last : null);
  const what = r => r.kind === "start_job" ? `Start ${esc((r.job || {}).code || "job")}` : r.kind === "start_ai_job" ? `Start ${esc((r.job || {}).code || "job")} · AI`
    : r.kind === "job_tab" ? `${esc((r.job || {}).code || "The job")}'s own tab` : "Refresh the list";
  const state = r => r.status === "waiting" ? (lis[roleOf(r)] ? "waiting for Claude…" : `waiting: your “${esc(motherOf(r))}” tab in Claude isn't listening yet`)
    : r.status === "taken" && r.tab_state === "waiting_click" ? `waiting for your click: open the “${esc((r.card && r.card.title) || ((r.job || {}).code || "") + " · build")}” card in your “${esc(motherOf(r))}” tab`
    : r.status === "taken" ? (r.tab && r.tab.name ? `Claude is on it in tab “${esc(r.tab.name)}”` : "Claude is on it")
    : r.status === "done" ? (r.tab_state === "built" && r.tab && r.tab.name ? `built in tab “${esc(r.tab.name)}”: ready to review` : r.tab && r.tab.name ? `building in tab “${esc(r.tab.name)}”` : "done") : busyAt(r) || "didn't go through";
  // Start job at the limit (2026-11-23: the user read Claude's "busy" answer as an error): say it plainly, and where to change it
  function busyAt(r) {
    if (!/busy|already (running|active)|at the limit|max_jobs|jobs? (are )?running/i.test(String(r.reply || ""))) return "";
    const lim = ((HOME.list || {}).engine || {}).max_jobs || 3, n = +((String(r.reply).match(/(\d+)\s+jobs?/) || [])[1] || lim);
    r._busy = true;
    return r.retried ? `sent again at ${String(r.retried).slice(11, 16)}: a slot was free`
      : `${n} job${n === 1 ? "" : "s"} already running (limit ${lim}): queued, peeak. starts it by itself when one finishes · or raise the limit in Setup ▸ Jobs`;
  }
  $("#hreq").innerHTML = show ? `<div class="hreq"><b>${what(show)}</b><span class="muted">${state(show)}</span><span class="grow"></span>${show.reply && !show._busy ? `<span class="muted">${esc(show.reply)}</span>` : ""}
      ${show.status === "waiting" ? `<button class="hlink" data-cancel="${esc(show.file)}">Cancel</button>` : ""}</div>` : "";
  const c = $("#hreq [data-cancel]"); if (c) c.onclick = async () => { try { await api("/api/jobs/cancel", { file: c.dataset.cancel }); } catch (e) { toast("Couldn't cancel it: " + e.message, 4000); } homeReqs(); };
  clearTimeout(HOME.reqTimer);
  if (live.length && $("#home").classList.contains("show")) HOME.reqTimer = setTimeout(() => { homeReqs(); if (live.some(r => r.kind === "refresh_jobs")) homeJobs(true); }, 3000);
}
function drawNotionTile() { const k = HOME.ed && HOME.ed.key; $("#hnotiontxt").textContent = k && k.set ? `Notion key: ${k.workspace || k.bot || "connected"}` : "Through Claude (no key)"; }
function drawNotionBox() {
  const k = (HOME.ed && HOME.ed.key) || {};
  $("#hnotionbox").innerHTML = `
    <h3>Sign in to Notion</h3>
    <div class="muted" style="font-size:13px">peeak. reads your job boards itself, as you: no key, no admin, no Claude run each minute. Notion's own page opens in your browser to approve it.</div>
    <div class="row" id="hmcp" style="margin-top:10px"><span class="muted">Checking…</span></div>
    <h3 style="margin-top:18px">How peeak. reads your jobs</h3>
    <div class="muted" style="font-size:13px">${k.set ? `Live from Notion with your key (<b>${esc(k.bot || "")}</b>${k.workspace ? " in " + esc(k.workspace) : ""}). Without it, the list comes from Claude's new-job check.`
      : "Through Claude: the list Claude's new-job check keeps (8, 11, 14 and 17 h); ⟳ asks Claude for a fresh one. Add a Notion key to read your jobs live, and to find editors by name."}</div>
    ${k.set ? `<button class="btn" id="hkeyoff" style="margin-top:12px">Remove the key</button>` : `
      <label class="hfield">Notion integration key<input type="password" id="hkey" placeholder="ntn_… or secret_…" autocomplete="off"></label>
      <button class="btn primary" id="hkeyon" style="margin-top:10px">Connect</button>
      <ol class="hsteps"><li>notion.so/my-integrations ▸ New integration (internal, your workspace) ▸ copy the secret.</li>
        <li>Give it “Read content” and “Read user information including email addresses”.</li>
        <li>In Notion, open each job board (Creator Program Pipeline, Content Pipeline) ▸ ··· ▸ Connections ▸ add it.</li>
        <li>Paste the secret here. It stays on this PC (in your user's app data), never in the BETA-01 folder.</li></ol>`}
    <div class="hmsg" id="hkeymsg"></div>`;
  const msg = (t, ok) => { $("#hkeymsg").textContent = t; $("#hkeymsg").className = "hmsg " + (ok ? "ok" : "bad"); };
  if ($("#hkeyon")) $("#hkeyon").onclick = async () => {
    msg("Checking the key with Notion…", true);
    const r = await api("/api/notion/key", { key: $("#hkey").value }).catch(e => ({ ok: false, error: e.message }));
    $("#hkey").value = "";
    if (!r.ok) return msg(r.error || "Notion didn't take the key");
    HOME.ed.key = r.key; drawNotionTile(); drawNotionBox(); msg("Connected.", true); homeJobs();
  };
  if ($("#hkeyoff")) $("#hkeyoff").onclick = async () => { const r = await api("/api/notion/key", { key: "" }).catch(e => ({ ok: false, error: e.message })); if (!r.ok) return msg("Couldn't remove the key: " + (r.error || "")); HOME.ed.key = r.key; drawNotionTile(); drawNotionBox(); homeJobs(); };
  drawNotionSignIn();
}
let notionWait = null;   // the Connect Notion wait for the sign-in
async function drawNotionSignIn() {   // peeak_notion_mcp.py: Notion's own MCP server, signed in as the editor (2026-11-26)
  const box = $("#hmcp"); if (!box) return;
  const s = await api("/api/notion/mcp").catch(() => null);
  if (!s) { box.innerHTML = `<span class="muted">peeak. couldn't check (is it running?)</span>`; return; }
  box.innerHTML = s.connected
    ? `<span>✓ Connected${s.since ? ` since ${esc(s.since.slice(0, 16))}` : ""}${s.last_read ? ` · last read ${esc(s.last_read.slice(11, 19))}` : ""}</span><span class="grow"></span><button class="btn" id="hmcpoff">Disconnect</button>`
    : `<button class="btn primary" id="hmcpon">Connect Notion</button><span class="muted" style="font-size:12.5px">${s.last_error ? esc(s.last_error) : "until then, Claude reads them"}</span>`;
  if ($("#hmcpon")) $("#hmcpon").onclick = async () => {
    const r = await api("/api/notion/mcp/connect", {}).catch(e => ({ ok: false, error: e.message }));
    if (!r.ok) return toast("Couldn't start the sign-in: " + (r.error || ""), 6000);
    toast("Notion's page opened in your browser: approve it there, then come back", 8000);
    let n = 0; clearInterval(notionWait);   // one wait at a time, however often Connect is clicked
    const t = notionWait = setInterval(async () => { n++; const x = await api("/api/notion/mcp").catch(() => null);
      if ((x && x.connected) || n > 100 || !$("#hmcp")) { clearInterval(t); if (notionWait === t) notionWait = null; drawNotionSignIn(); } }, 3000);
  };
  if ($("#hmcpoff")) $("#hmcpoff").onclick = async () => { try { await api("/api/notion/mcp/disconnect", {}); } catch (e) { toast("Couldn't disconnect: " + e.message, 4000); } drawNotionSignIn(); };
}
$("#hnotion").onclick = () => { const b = $("#hnotionbox"); b.classList.toggle("show"); if (b.classList.contains("show")) drawNotionBox(); };
// ---------- Setup: where the Media tab gets its clips, and is this PC ready (a friend's laptop too) ----------
let SETUP = null, setupTimer = null;
async function loadSetup() {
  try { SETUP = await api("/api/setup"); } catch (e) { SETUP = { ok: false, error: e.message }; }
  if (SETUP.ok) {
    const need = SETUP.checks.filter(c => c.need && !c.ok).length;
    $("#hsetuptxt").textContent = need ? `${need} thing${need > 1 ? "s" : ""} to set up` : "Ready · B-roll, checks";
    $("#hsetup").classList.toggle("warn", !!need);
  }
  if ($("#hsetupbox").classList.contains("show")) drawSetup();
}
// Setup ▸ Claude for clip jobs / Claude for AI ads (user, 2026-11-27: "put whatever tab name we want as long as its existing
// in claude"): the mother tab's name; the row then says whether Claude has that tab and whether it's listening
async function tabSave(k) {
  const v = (($(`[data-tabname="${k}"]`) || {}).value || "").trim();
  if (!v) return toast("Type the name of a Claude tab first", 2600);
  const r = await api("/api/engine/settings", { settings: { [k + "_tab"]: v } }).catch(e => ({ ok: false, error: e.message }));
  if (!r.ok) return toast("Couldn't save: " + (r.error || ""), 4000);
  setTabs(r.settings); toast(`Saved: ${k === "ai" ? "AI ads" : "clip jobs"} now go to your “${TABS[k]}” tab`, 2800); loadSetup();
}
// Setup ▸ Get started (2026-11-23): what a new PC still needs, in order, each with a button into that welcome step
async function drawGS() {
  const el = $("#hgs"); if (!el || !SETUP || !SETUP.ok) return;
  const [e, tg, nm] = await Promise.all([api("/api/engine").catch(() => ({})), api("/api/telegram").catch(() => ({})), api("/api/notion/mcp").catch(() => ({}))]);
  const ck = n => (SETUP.checks || []).find(c => n.test(c.name)) || {};
  const tab = k => (SETUP.checks || []).find(c => c.tab === k) || {}, tc = tab("clip"), ta = tab("ai"), aiOn = !!(e.settings || {}).ai_jobs;
  const items = [
    ["Sign in to Claude", !!ck(/Claude sign-in/i).ok, 1, "peeak.'s job list, fixes and builds run through it"],
    // 2026-12-14: Notion's own sign-in (no admin, no key) is the setup step; a key saved before counts too
    ["Connect Notion", !!(nm.connected || (e.notion || {}).key), 2, nm.connected ? "signed in as you" : "Notion's own sign-in · no admin or key needed"],
    ["You on Notion", !!(HOME.ed && HOME.ed.editor), 2, HOME.ed && HOME.ed.editor ? HOME.ed.editor.name : "so peeak. shows your jobs"],
    ["Where B-roll comes from", !!((HOME.wzs || {}).broll_ok || ((SETUP.media || {}).chosen || []).length), 3,
      (e.settings || {}).broll_source === "folder" ? "your folders" : "Pics.io or a folder on this PC"],
    // 2026-12-11: peeak.'s own Claude finds the boards' views; this row shows when it couldn't yet, with a button to try again
    ["Your job boards in Notion", !!(((e.notion || {}).views) || ((e.notion || {}).key)), "boards", ((e.notion || {}).views) ? `${e.notion.views} views` : "peeak. finds them by itself after you sign in"],
    // the mother tabs (2026-11-28): the step friends miss most. Clip jobs always, AI ads when AI jobs are on (Setup ▸ AI jobs)
    ["Your Claude mother tabs", !!tc.ok && (!aiOn || !!ta.ok), "tabs", [`“${tc.tab_name || "Clip jobs"}” ${tc.ok ? "listening" : "not listening yet"}`]
      .concat(aiOn ? [`“${ta.tab_name || "AI ads"}” ${ta.ok ? "listening" : "not listening yet"}`] : []).join(" · ")
      + (tc.ok && (!aiOn || ta.ok) ? "" : ": optional (jobs build in peeak. either way); for a Claude tab per job, type “be the peeak. mother tab” in it")],
    ["Pings on your phone", !!(tg.set && tg.chat), 4, "optional · Telegram"]];
  // all but the optional ones: the mother tabs (jobs build in peeak. without them, 2026-12-11) and the phone pings
  const done = items.filter(x => x[1]).length, need = items.filter(x => x[2] !== "tabs" && x[2] !== 4 && !x[1]).length;
  el.innerHTML = need === 0
    ? `<div class="hgsi"><span class="m ok">✓</span><b>You're set up</b><span class="muted">${items[items.length - 1][1] ? "" : "· phone pings are still off (optional)"}</span><span class="grow"></span><a href="#" class="hlink" data-gs="0">Open the setup guide</a>${window.__peeakDev === true ? ` · <a href="/?home=1&firstrun=1" class="hlink" title="See peeak. the way a friend does on a brand-new PC (nothing is saved)">Preview the first-time setup</a>` : ""}</div>`
    : `<h3 style="display:flex;align-items:center">Get started <span class="muted" style="font-weight:400;font-size:13px;margin-left:6px">· ${done} of ${items.length} done</span><span class="grow"></span><button class="btn primary" data-gsauto>✨ Let Claude handle it</button></h3>` +
      items.map(([n, ok, st, sub]) => `<div class="hgsi"><span class="m ${ok ? "ok" : "no"}">${ok ? "✓" : "○"}</span><div><div>${n}</div><div class="muted" style="font-size:12px">${esc(sub)}</div></div><span class="grow"></span>${ok ? "" : `<button class="btn${st === 1 ? " primary" : ""}" data-gs="${st}">Set up</button>`}</div>`).join("");
  el.querySelectorAll("[data-gs]").forEach(x => x.onclick = ev => {
    ev.preventDefault();
    if (x.dataset.gs === "boards") {    // find the job boards now (peeak.'s own Claude, about a minute)
      x.disabled = true; x.textContent = "Looking…";
      api("/api/notion/views", {}).catch(err => ({ ok: false, error: err.message })).then(r => {
        toast(r.ok ? `Found ${r.views.length} job views: your jobs come in at the next read` : "Job boards: " + (r.error || "not found"), 5000); drawGS(); });
      return;
    }
    if (x.dataset.gs === "tabs") {      // the mother tabs: their rows below, with the name box and what to type
      const box = document.querySelector('[data-tabname="clip"]');
      if (box) { box.closest(".hcheck").scrollIntoView({ behavior: "smooth", block: "center" }); box.focus(); }
      return;
    }
    $("#hsetupbox").classList.remove("show"); window.scrollTo(0, 0); wzStart(+x.dataset.gs);
  });
  el.querySelectorAll("[data-gsauto]").forEach(x => x.onclick = () => { $("#hsetupbox").classList.remove("show"); window.scrollTo(0, 0); wzStart(0); HOME.wz.auto = true; wzSave({ auto: true }); drawAuto(); });
}
// Setup ▸ Claude account (user, 2026-11-26: "an option in peeak. where we can change the claude account signed in, or let
// sync automatically with the current claude account logged in on this laptop"): who peeak. runs on, Switch / Sign in.
// peeak_worker.auth() follows this PC's Claude login by itself; a switch clears a usage pause noted on the old account.
let ACCT_POLL = null;
function acctWatch(from) {             // after a sign-in window opens: look again every 3 s until it's done (5 min at most)
  clearInterval(ACCT_POLL); const t0 = Date.now();
  ACCT_POLL = setInterval(async () => {
    if (Date.now() - t0 > 300000) { clearInterval(ACCT_POLL); drawAcct(true); return; }
    const s = await api("/api/worker/auth?fresh=1").catch(() => null);
    if (s && s.signed_in && (!from || (s.email || "") !== from)) {
      clearInterval(ACCT_POLL); toast("Claude: signed in" + (s.email ? " as " + s.email : "") + " ✓", 3000); drawAcct(); loadSetup();
    } else drawAcct(false, s);
  }, 3000);
}
async function claudeSwitch() {
  if (!confirm("Switch Claude account?\n\nThis signs Claude out on this PC, then opens the sign-in. In your browser, make sure claude.ai is on the account you want before you approve.\n\nYour Claude sessions on this PC switch to that account too.")) return;
  const before = await api("/api/worker/auth").catch(() => ({}));
  const r = await api("/api/worker/switch", {}).catch(e => ({ ok: false, error: e.message }));
  if (!r.ok) return toast("Couldn't switch: " + (r.error || ""), 5000);
  toast("Signed out. A window opened: Claude opens your browser — approve the account you want there.", 6000);
  drawAcct(true); acctWatch(before && before.email);
}
async function claudeSignIn() {
  const r = await api("/api/worker/signin", {}).catch(e => ({ ok: false, error: e.message }));
  if (!r.ok) return toast("Couldn't start the sign-in: " + (r.error || ""), 4000);
  toast("A window opened: Claude opens your browser — sign in there. peeak. checks again in a moment.", 5000);
  acctWatch(null);
}
async function drawAcct(fresh, got) {
  const el = $("#hclacct"); if (!el) return;
  const s = got || await api("/api/worker/auth" + (fresh ? "?fresh=1" : "")).catch(() => null);
  if (!$("#hclacct")) return;
  if (!s) { el.innerHTML = '<span class="muted">Couldn\'t ask Claude right now.</span>'; return; }
  if (s.found === false) { el.innerHTML = `<span class="muted">${esc(s.detail || "Claude Code isn't installed on this PC")}</span>`; return; }
  const who = s.signed_in ? (s.email ? `<b>${esc(s.email)}</b>` : "<b>Signed in</b>") + (s.plan ? ` <span class="muted">· ${esc(s.plan)}</span>` : "") + (s.org ? ` <span class="muted">· ${esc(s.org)}</span>` : "")
    : '<span style="color:var(--bad, #e66)">Not signed in</span>';
  el.innerHTML = `<div class="hgsi"><span class="m ${s.signed_in ? "ok" : "no"}">${s.signed_in ? "✓" : "✗"}</span><div>${who}</div><span class="grow"></span>
    ${s.signed_in ? '<button class="btn" id="hclswitch">Switch Claude account</button>' : '<button class="btn primary" id="hclsign">Sign in to Claude</button>'}</div>`;
  const sw = $("#hclswitch"), sg = $("#hclsign");
  if (sw) sw.onclick = claudeSwitch;
  if (sg) sg.onclick = claudeSignIn;
}
function drawSetup() {
  const b = $("#hsetupbox"), s = SETUP;
  if (!s || !s.ok) { b.innerHTML = `<div class="hempty">${esc((s && s.error) || "Checking…")}</div>`; return; }
  const m = s.media, inApp = !!(window.pywebview && window.pywebview.api && window.pywebview.api.pick_folder);
  b.innerHTML = `<div id="hgs" class="hgs"><h3>Get started</h3><div class="hsub">Checking…</div></div>
    <h3>Claude account</h3>
    <div class="muted" style="font-size:13px">The account peeak.'s background work runs on: the job list, fixes and builds. It's this PC's Claude sign-in, so peeak. follows it by itself; switch here to use another account.</div>
    <div id="hclacct" class="hsub">Checking…</div><h3>B-roll</h3>
    <div class="muted" style="font-size:13px">Where builds, fixes and the player's Media tab get B-roll. The other source is the backup when nothing fits a line.</div>
    <div class="hsrc" role="radiogroup" aria-label="B-roll mainly from">
      <label class="hsrcopt"><input type="radio" name="hbsrc" value="picsio"><span><b>Pics.io</b> <span class="wzrec">recommended</span><small>Your team's library, newest uploads first</small></span></label>
      <label class="hsrcopt"><input type="radio" name="hbsrc" value="folder"><span><b>Your folders</b><small>The folders below, on this PC or another drive</small></span></label></div>
    <h4 class="hsub4">Folders</h4>
    ${m.roots.map((r, i) => `<div class="hfolder${r.ok ? "" : " bad"}"><span class="p" title="${esc(r.path)}">${esc(r.path)}</span>
      <span class="n">${r.ok ? (r.building ? "reading…" : `${r.count.toLocaleString()} files`) : "not reachable"}</span>
      ${m.using_default ? '<span class="n">from settings</span><button class="hlink" data-rmlib>Remove</button>' : `<button class="hlink" data-rm="${i}">Remove</button>`}</div>`).join("")
      || '<div class="hempty">No folder yet. Add the folder or drive where your B-roll lives, or use Pics.io.</div>'}
    <div class="row" style="margin-top:10px">${inApp ? '<button class="btn" id="hfadd">Choose a folder…</button><span class="muted" style="font-size:12px">or</span>' : ""}
      <input type="text" id="hfpath" placeholder="Paste a folder path, e.g. D:\\B-roll" style="flex:1;min-width:180px"><button class="btn" id="hfpadd">Add</button></div>
    <div class="hmsg" id="hfmsg"></div>
    <h4 class="hsub4">Pics.io key</h4>
    <div class="muted" style="font-size:12.5px" id="hpkst">${(s.checks.find(c => /Pics\.io key/i.test(c.name)) || {}).ok ? "✓ A key is saved on this PC" : "No key on this PC: Claude's Pics.io connector fetches the clips instead"}</div>
    <div class="row" style="margin-top:6px"><input type="password" id="hpkey" placeholder="Paste your Pics.io API key" autocomplete="off" style="flex:1;min-width:180px"><button class="btn" id="hpksave">Save</button><button class="btn" id="hpkdel">Remove</button></div>
    <div class="hmsg" id="hpkmsg"></div>
    <h3 style="margin-top:20px">Checks</h3>
    <div class="muted" style="font-size:13px">How hard peeak. checks a video before it's ready. The machine gate runs either way.</div>
    <div class="hsrc" role="radiogroup" aria-label="Checks">
      <label class="hsrcopt"><input type="radio" name="hchk" value="express"><span><b>Express</b><small>One quality check, no strategist rounds. Faster.</small></span></label>
      <label class="hsrcopt"><input type="radio" name="hchk" value="thorough"><span><b>Thorough</b><small>Strategist reviews, then a frame-by-frame check for anomalies</small></span></label></div>
    <h3 style="margin-top:20px">Ready on this PC?</h3>
    <div class="hready ${s.ready ? "ok" : "no"}">${s.ready ? "Everything peeak. needs is here." : "Some things are missing below: peeak. opens, but renders, fixes or exports won't work until they're in."}</div>
    ${s.checks.map(c => `<div class="hcheck"><span class="m ${c.ok ? "ok" : c.need ? "no" : "opt"}">${c.ok ? "✓" : c.need ? "✗" : "–"}</span><div><div>${esc(c.name)}${c.need ? "" : ' <span class="muted" style="font-size:11px">optional</span>'}</div><div class="d">${esc(c.detail)}</div>${c.action === "claude_signin" ? '<button class="btn primary" data-act="claude_signin" style="margin-top:6px">Sign in to Claude</button>' : c.action === "claude_switch" ? '<button class="btn" data-act="claude_switch" style="margin-top:6px">Switch Claude account</button>' : c.action === "workdir" ? `<div class="row" style="margin-top:6px"><input type="text" id="hwork" value="${esc(c.path || "")}" placeholder="e.g. D:\\MANLY WORKS" style="flex:1;min-width:200px" aria-label="Job folders: the folder"><button class="btn" id="hworksave">Save</button></div><div class="hmsg" id="hworkmsg"></div>` : ""}${c.tab ? `<div class="row" style="margin-top:6px"><input type="text" data-tabname="${c.tab}" value="${esc(c.tab_name || "")}" maxlength="40" style="width:200px" aria-label="${c.tab === "ai" ? "AI ads" : "Clip jobs"}: the Claude tab's name"><button class="btn" data-tabsave="${c.tab}">Save name</button></div>` : ""}</div></div>`).join("")}
    <h3 style="margin-top:20px">The engine</h3>
    <div class="muted" style="font-size:13px">What peeak. does by itself in the background. Every change saves straight away.</div>
    <div id="hengine" class="hsub">Loading…</div>
    <h3 style="margin-top:20px">Phone pings (Telegram)</h3>
    <div class="muted" style="font-size:13px">Everything that pings on this PC also goes to your phone. In Telegram, message <b>@BotFather</b>, send <b>/newbot</b>, paste the token it gives you here, then send your new bot one message (e.g. “hi”) and press Test.</div>
    <div id="htg" class="hsub">Checking…</div>
    <div class="row" style="margin-top:6px"><input type="password" id="htgtok" placeholder="Bot token from @BotFather" style="flex:1;min-width:180px" autocomplete="off"><button class="btn" id="htgsave">Save</button><button class="btn" id="htgtest">Test</button></div>
    <details class="hsecfold"><summary><h3 style="margin-top:20px;display:inline">Connections</h3> <span class="muted" style="font-size:12.5px">what Claude uses for you</span></summary>
    <div class="muted" style="font-size:13px">What Claude uses for you, like connectors. Claude checks them and connects what's missing with your own accounts${(s.connections || {}).checked ? ` (last checked ${esc(s.connections.checked)})` : ""}.</div>
    ${((s.connections || {}).services || []).map(c => { const st = c.status, ok = st === "connected", nn = st === "not needed";
      return `<div class="hcheck"><span class="m ${ok ? "ok" : nn ? "opt" : st === "missing" ? "no" : "opt"}">${ok ? "✓" : nn ? "–" : st === "missing" ? "✗" : "?"}</span><div><div>${esc(c.name)} <span class="muted" style="font-size:11px">${esc(c.how)}</span></div>
        <div class="d">${esc(c.why)} · ${ok ? "connected" : nn ? "not needed" : st === "missing" ? "not connected yet" : "not checked yet"}</div></div></div>`; }).join("")}
    <div class="row" style="margin-top:10px"><button class="btn primary" id="hclaude">Ask Claude to set up</button><span id="hclaudest" class="muted" style="font-size:12px"></span></div></details>
    <div class="muted hsub">peeak.'s folder: ${esc(s.home)}</div>`;
  $("#hclaude").onclick = async () => {
    const r = await api("/api/jobs/request", { kind: "setup" }).catch(e => ({ ok: false, error: e.message }));
    if (!r.ok) return toast("Couldn't ask Claude: " + (r.error || ""), 4000);
    toast(r.already ? "Claude already has a setup request" : `Asked Claude (your “${TABS.clip}” tab) to check and connect everything`, 2800); setupReq();
  };
  setupReq(); drawGS(); drawAcct();
  const tgShow = t => { const el = $("#htg"); if (!el) return; const done = t.set && t.chat;
    el.innerHTML = !t.set ? "Not set up yet." : done ? `<span style="color:var(--done)">✓ Connected</span> · bot ${esc(t.bot || "")} · your chat found${t.on ? "" : " · off"} · <a href="#" class="hlink" id="htgtest2">Send a test</a> · <a href="#" class="hlink" id="htgask">Try answering from your phone</a> · <a href="#" class="hlink" id="htgchange">Change bot</a>
      <div class="muted" style="font-size:12px;margin-top:4px">When a background fix or build needs you, the question comes to Telegram with answer buttons: tap one, or reply to it in your own words, and it runs again with your answer.</div>`
      : `Bot ${esc(t.bot || "")} · send your bot one message, then press Test${t.on ? "" : " · off"}`;
    const row = $("#htgtok") && $("#htgtok").closest(".row"); if (row) row.style.display = done && !HOME.tgEdit ? "none" : "";
    const ch = $("#htgchange"); if (ch) ch.onclick = e => { e.preventDefault(); HOME.tgEdit = true; tgShow(t); };
    const t2 = $("#htgtest2"); if (t2) t2.onclick = e => { e.preventDefault(); $("#htgtest").click(); };
    const ta = $("#htgask"); if (ta) ta.onclick = async e => { e.preventDefault();
      const r = await api("/api/telegram/ask_test", {}).catch(x => ({ ok: false, error: x.message }));
      toast(r.ok ? "A test question is on your phone: tap an answer, or reply in your own words" : "Telegram: " + (r.error || "didn't work"), 4500); };
  };
  api("/api/telegram").then(tgShow).catch(() => {});
  api("/api/engine").then(e => { const src = (e.settings || {}).broll_source || "picsio";
    b.querySelectorAll('input[name="hbsrc"]').forEach(x => { x.checked = x.value === src; });
    const chk = ["express", "balanced", "fastest"].includes((e.settings || {}).checks) ? "express" : "thorough";
    b.querySelectorAll('input[name="hchk"]').forEach(x => { x.checked = x.value === chk; }); drawEngine(e); }).catch(() => {});
  b.querySelectorAll('input[name="hchk"]').forEach(x => x.onchange = async () => {
    const r = await api("/api/engine/settings", { settings: { checks: x.value } }).catch(e => ({ ok: false, error: e.message }));
    toast(r.ok ? (x.value === "express" ? "Express checks: one quality check per video" : "Thorough checks: reviews and a frame-by-frame check") : "Couldn't save: " + (r.error || ""), 2600); });
  b.querySelectorAll('input[name="hbsrc"]').forEach(x => x.onchange = async () => {
    const r = await api("/api/engine/settings", { settings: { broll_source: x.value } }).catch(e => ({ ok: false, error: e.message }));
    toast(r.ok ? (x.value === "folder" ? "B-roll comes from your folders first" : "B-roll comes from Pics.io first") : "Couldn't save: " + (r.error || ""), 2400); });
  const pk = (t, ok) => { $("#hpkmsg").textContent = t; $("#hpkmsg").className = "hmsg " + (ok ? "ok" : "bad"); };
  const pkSave = async v => { const r = await api("/api/media/picskey", { key: v }).catch(e => ({ ok: false, error: e.message })); $("#hpkey").value = "";
    if (!r.ok) return pk(r.error || "Couldn't save the key");
    $("#hpkst").textContent = r.set ? "✓ A key is saved on this PC" : "No key on this PC: Claude's Pics.io connector fetches the clips instead"; pk(r.set ? "Saved" : "Removed", true); };
  $("#hpksave").onclick = () => { const v = $("#hpkey").value.trim(); if (!v) return pk("Paste the key first"); pkSave(v); };
  $("#hpkdel").onclick = () => pkSave("");
  $("#hpkey").addEventListener("keydown", e => { e.stopPropagation(); if (e.key === "Enter") $("#hpksave").click(); });
  $("#htgtok").addEventListener("keydown", e => e.stopPropagation());
  $("#htgsave").onclick = async () => {
    const r = await api("/api/telegram", { token: $("#htgtok").value }).catch(e => ({ ok: false, error: e.message }));
    $("#htgtok").value = "";
    if (!r.ok) return toast("Telegram: " + (r.error || "didn't work"), 5000);
    tgShow(r.telegram); toast("Saved", 1800);
  };
  $("#htgtest").onclick = async () => {
    const r = await api("/api/telegram/test", {}).catch(e => ({ ok: false, error: e.message }));
    if (!r.ok) return toast("Telegram: " + (r.error || "didn't work"), 5000);
    tgShow(r.telegram); toast("Sent a test ping to your phone", 2500);
  };
  b.querySelectorAll('[data-act="claude_switch"]').forEach(x => x.onclick = claudeSwitch);
  b.querySelectorAll('[data-act="claude_signin"]').forEach(x => x.onclick = claudeSignIn);
  if ($("#hworksave")) {     // Setup ▸ Job folders (2026-12-11): where this PC's job folders go
    const wsave = async () => {
      const r = await api("/api/setup/workdir", { path: $("#hwork").value }).catch(e => ({ ok: false, error: e.message }));
      $("#hworkmsg").className = "hmsg " + (r.ok ? "ok" : "bad");
      $("#hworkmsg").textContent = r.ok ? "Saved: new jobs go in " + r.path : (r.error || "Couldn't save that folder");
      if (r.ok) setTimeout(loadSetup, 1200);
    };
    $("#hworksave").onclick = wsave;
    $("#hwork").addEventListener("keydown", k => { k.stopPropagation(); if (k.key === "Enter") wsave(); });
  }
  b.querySelectorAll("[data-tabname]").forEach(x => x.addEventListener("keydown", k => { k.stopPropagation(); if (k.key === "Enter") tabSave(x.dataset.tabname); }));
  b.querySelectorAll("[data-tabsave]").forEach(x => x.onclick = () => tabSave(x.dataset.tabsave));
  const msg = (t, ok) => { $("#hfmsg").textContent = t; $("#hfmsg").className = "hmsg " + (ok ? "ok" : "bad"); };
  const save = async list => {
    const r = await api("/api/media/folders", { folders: list }).catch(e => ({ ok: false, error: e.message }));
    if (!r.ok) return msg(r.error || "Couldn't save the folders");
    msg(list.length ? "Saved. Reading the folder…" : "Saved: no folders now", true);
    MED.shell = null; await loadSetup(); clearTimeout(setupTimer); setupTimer = setTimeout(loadSetup, 4000);
  };
  const cur = () => m.using_default ? [] : m.roots.map(r => r.path);
  const add = p => { p = (p || "").trim().replace(/^"|"$/g, ""); if (!p) return; if (cur().includes(p)) return msg("That folder is already in the list"); save(cur().concat([p])); };
  if ($("#hfadd")) $("#hfadd").onclick = async () => { try { const p = await window.pywebview.api.pick_folder(); if (p) add(p); } catch (e) { msg("The folder picker didn't open: paste the path instead"); } };
  $("#hfpadd").onclick = () => add($("#hfpath").value);
  $("#hfpath").addEventListener("keydown", e => { e.stopPropagation(); if (e.key === "Enter") add($("#hfpath").value); });
  b.querySelectorAll("[data-rm]").forEach(x => x.onclick = () => save(cur().filter((_, i) => i !== +x.dataset.rm)));
  b.querySelectorAll("[data-rmlib]").forEach(x => x.onclick = async () => {    // the library from settings (2026-12-14): it can go too
    const r = await api("/api/media/library", { clear: true }).catch(e => ({ ok: false, error: e.message }));
    if (!r.ok) return msg(r.error || "Couldn't remove it");
    msg("Removed", true); MED.shell = null; loadSetup(); });
  if (m.roots.some(r => r.building)) {   // a folder is still being read: look again, but never over what's being typed
    clearTimeout(setupTimer);
    const again = () => { const a = document.activeElement; if (a && b.contains(a) && /INPUT|TEXTAREA|SELECT/.test(a.tagName)) { setupTimer = setTimeout(again, 3000); return; } loadSetup(); };
    setupTimer = setTimeout(again, 3000);
  }
}
async function setupReq() {   // the latest "Ask Claude to set up" and what Claude replied
  const el = $("#hclaudest"); if (!el) return;
  let d = { requests: [], listening: {} };
  try { d = await api("/api/requests"); } catch (e) {}
  const r = (d.requests || []).find(x => x.kind === "setup");
  if (setupReq.done === undefined) setupReq.done = r && r.status === "done" ? r.file : null;   // what was already answered when the panel opened
  if (!r) { el.textContent = d.listening && d.listening.clip ? "" : `Your “${TABS.clip}” tab in Claude isn't listening right now: in it, type “be the peeak. mother tab for clip jobs”.`; return; }
  el.textContent = r.status === "waiting" ? (d.listening && d.listening.clip ? "Waiting for Claude…" : `Waiting: your “${TABS.clip}” tab in Claude isn't listening yet`)
    : r.status === "taken" ? "Claude is checking…" : (r.reply || (r.status === "done" ? "Done" : "Didn't go through"));
  if (r.status === "waiting" || r.status === "taken") { clearTimeout(setupReq.t); setupReq.t = setTimeout(() => { setupReq(); }, 3000); }
  else if (r.status === "done" && setupReq.done !== r.file) { setupReq.done = r.file; loadSetup(); }   // a fresh answer: show the new connections
}
$("#hsetup").onclick = () => { const b = $("#hsetupbox"); b.classList.toggle("show"); if (b.classList.contains("show")) { drawSetup(); loadSetup(); } };
$("#hreview").onclick = () => showHome(false);
$("#hswitch").onclick = () => { setLogin(null); homeLoad(); };
$("#hrefresh").onclick = async () => {
  { const v0 = STR.v; loadStr(true).then(() => { if (STR.v !== v0) drawHomeStr(); }); }   // the strategist notes too
  if (HOME.list && HOME.list.source === "notion") return homeJobs();
  // peeak. reads Notion itself now (2026-11-23): ⟳ asks its own background Claude, no Claude tab needed
  { const r = await api("/api/engine/sync", {}).catch(() => null);
    if (r && r.notion) { toast(r.notion.reading ? "Reading your jobs from Notion now (about half a minute)" : "Asked for a fresh read", 2600);
      [20000, 35000, 60000].forEach(ms => setTimeout(() => homeJobs(true), ms)); return; } }
  // a refresh Claude answered in the last 2 minutes is fresh enough: no second ask (Notion allows only a few an hour)
  try {
    const last = ((await api("/api/requests")).requests || []).find(x => x.kind === "refresh_jobs");
    if (last && last.status === "done" && Date.now() - new Date((last.taken_at || last.at).replace(" ", "T")).getTime() < 120000)
      return toast(`Just refreshed (${(last.taken_at || last.at).slice(11, 16)}): the list is up to date`, 2400);
  } catch (e) {}
  const r = await api("/api/jobs/request", { kind: "refresh_jobs" }).catch(e => ({ ok: false, error: e.message }));
  toast(r.ok ? (r.already ? "Already asked Claude for a fresh list" : "Asked Claude for a fresh list") : "Couldn't ask: " + r.error, 2200); homeReqs();
};
// ---------- updates without restarting (user, 2026-11-23: "no restarting peeak. for updates ... sync automatically like a
// news feed"): the server reloads itself in place (peeak_app.watch_server_file); the page checks its own code every 15 s and
// refreshes when it changed, but only on the menu with nothing typed, never in the middle of a review (then it waits for the menu)
const PAGEV = { first: null, pending: false };
function pageSafeToRefresh() {
  const a = document.activeElement;
  // never in the middle of the setup (2026-12-04: with you away signing in to Claude in the browser, nothing was focused, so
  // the page counted as idle and refreshed under the setup)
  return $("#home").classList.contains("show") && !HOME.wz.active && !(a && ["TEXTAREA", "INPUT", "SELECT"].includes(a.tagName))
    && !document.querySelector("dialog[open], .modal.show");
}
async function checkPageVersion() {
  try {
    const b = await api("/api/build");
    if (PAGEV.first == null) { PAGEV.first = b.page; return; }
    if (b.page > PAGEV.first + 0.5) PAGEV.pending = true;
  } catch (e) { return; }
  if (PAGEV.pending && pageSafeToRefresh()) { try { saveUI(); } catch (e) {} location.reload(); }
}
(function pageLoop() { if (!peeakAway()) checkPageVersion(); setTimeout(pageLoop, 15000); })();
