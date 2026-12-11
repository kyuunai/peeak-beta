// ---------- the first-time preview (user, 2026-11-23: "show me the setup page ... like when my friends use peeak. for the
// first time"): ?firstrun=1 shows peeak. as on a brand-new PC (no editor, no Claude sign-in, no media folder, no Telegram,
// no Frame.io link, no jobs yet). It reads the real server for the rest and saves nothing: every Save is refused. ----------
// only on the developer's PC (the server marks the page there: %APPDATA%\peeak\dev.json); friends' peeak. ignores ?firstrun
const FIRSTRUN = (() => { try { return window.__peeakDev === true && new URLSearchParams(location.search).get("firstrun") === "1"; } catch (e) { return false; } })();
const FULL = FIRSTRUN && new URLSearchParams(location.search).get("full") === "1";   // ▶ Preview ▸ A full run
const FR = { login: null, editor: null };
if (FULL && new URLSearchParams(location.search).get("skip") === "1") {   // ▶ Preview ▸ A full run, skip the setup
  Object.assign(FR, { signed: true, editor: { id: "preview-friend", name: "Sam", email: "" }, login: { id: "preview-friend", at: Date.now() },
    broll: "D:\\MANLY CONTENTS (pretend)", demoT0: Date.now() });
}
// ---------- ▶ Preview ▸ A full run (2026-11-23: "a fake full run of the app anytime"): about two minutes of made-up work on
// a clock: a new job builds (the pot cooks), a revision comes in, waits, gets fixed, a second build stops with a question for
// you (answer it in Standing answers), and News pings along. Nothing real runs, nothing is saved, no Claude is used. ----------
const DJ = {
  a: { code: "DEMO-201", id: "demo201", title: "Batch 50_DEMO-201_USA_UGC_TOF_Body Odor_Mum_Son_Body Wash_Gym bag disaster_TierA_Gwp-mof_Jess Carter_Sam_a strategist" },
  b: { code: "DEMO-202", id: "demo202", title: "Batch 50_DEMO-202_USA_UGC_MOF_Gifting_Mum_Son_Shower Kit_The gift he didn't ask for_TierB_Gwp-mof_Rosa Diaz_Sam_a strategist" },
  r: { code: "DEMO-187", id: "demo187", title: "Batch 49_DEMO-187_AU_UGC_TOF_Body Odor_Mum_Teen_Deodorant_Locker room talk_TierA_Gwp-mof_Mia Chen_Sam_a strategist" } };
const BUILD_STEPS = ["Downloading the footage", "Cutting the takes", "Drafting captions and hooks", "Picking B-roll from the shortlist", "Strategist and quality check", "Rendering previews"];
const FIX_STEPS = ["Reading the notes", "Fixing in CapCut", "Sync and join checks", "Rendering previews", "Replying on the notes"];
function dT() { return FR.demoT0 ? (Date.now() - FR.demoT0) / 1000 : -1; }
function demoB() {   // DEMO-202: builds from 30 s, stops with a question at 70 s, finishes 25 s after your answer
  const t = dT();
  if (t < 30) return null;
  if (t < 70) return { state: "working", p: (t - 30) / 60 };
  if (!FR.ansT) return { state: "failed", needs: true };
  const s = t - FR.ansT; return s < 25 ? { state: "working", p: 0.66 + 0.34 * s / 25 } : { state: "done" };
}
function demoJobs() {
  const t = dT(), out = [];
  if (t < 0) return out;
  const a = t < 4 ? null : t < 60 ? { state: "working", step: BUILD_STEPS[Math.min(5, Math.floor((t - 4) / 56 * 6))] } : { state: "done", project: "DEMO-201 (demo)" };
  out.push(Object.assign({}, DJ.a, { kind: "new", status: "Not started", stage: "Editing", build: a }));
  const b = demoB();
  out.push(Object.assign({}, DJ.b, { kind: "new", status: "Not started", stage: "Editing",
    build: !b ? null : b.state === "failed" ? { state: "failed", step: "Needs you: no real clip of a gym bag in the library" } : b.state === "done" ? { state: "done", project: "DEMO-202 (demo)" } : { state: "working", step: "Picking B-roll from the shortlist" } }));
  if (t >= 15) out.push(Object.assign({}, DJ.r, { kind: "revision", status: "In Revision", stage: "Editing", frameio: { link: "", version: 2, uploads: [], comments: 3 } }));
  return out;
}
function demoCooking() {
  const t = dT(), items = [];
  if (t < 0) return { items };
  const job = (id, j, kind, extra) => items.push(Object.assign({ id, kind, code: j.code, title: j.title, project: null, done: false, failed: false, started: FR.demoT0 / 1000 }, extra));
  if (t >= 4 && t < 70) { const p = Math.min(1, (t - 4) / 56), i = Math.min(5, Math.floor(p * 6)); job("demo-a", DJ.a, "build", t < 60 ? { step: i + 1, of: 6, text: BUILD_STEPS[i], progress: p } : { text: "Built: ready to view", progress: 1, done: true }); }
  const b = demoB();
  if (b && (b.state !== "done" || dT() - FR.ansT < 35)) job("demo-b", DJ.b, "build", b.state === "failed" ? { text: "Needs you: no real clip of a gym bag in the library", progress: 0.66, done: true, failed: true }
    : b.state === "done" ? { text: "Built: ready to view", progress: 1, done: true } : { step: Math.min(6, Math.floor(b.p * 6) + 1), of: 6, text: BUILD_STEPS[Math.min(5, Math.floor(b.p * 6))], progress: b.p });
  if (t >= 15 && t < 80) job("demo-r", DJ.r, "fix", t < 35 ? { text: `Waiting for the comments to settle · ${Math.ceil(35 - t)} s`, progress: null }
    : t < 70 ? { step: Math.min(5, Math.floor((t - 35) / 35 * 5) + 1), of: 5, text: FIX_STEPS[Math.min(4, Math.floor((t - 35) / 35 * 5))], progress: (t - 35) / 35 } : { text: "Fix ready: watch it, then Approve & post", progress: 1, done: true });
  return { items };
}
function demoNotes() {
  const t = dT(), base = FR.demoT0 || Date.now(), ev = [];
  const add = (at, title, text, level, chime) => { if (t >= at) ev.push({ id: "n" + Math.round(base + at * 1000) + "100", at: new Date(base + at * 1000).toISOString().slice(0, 19).replace("T", " "), level, title, text, chime, src: "peeak" }); };
  add(2, "2 new jobs", "DEMO-201 and DEMO-202 landed in Notion: peeak. starts building them", "info", false);
  add(15, "DEMO-187 is In Revision", "3 comments from a strategist: peeak. waits for them to settle, then fixes it", "info", false);
  add(60, "DEMO-201 is built", "Ready to view in peeak. · 2 decided for you", "done", true);
  add(70, "Fix ready · DEMO-187", "3 notes fixed in V1. Watch it in peeak., then Approve & post", "done", true);
  add(70, "DEMO-202 needs you", "No real clip of a gym bag in the library: answer in Standing answers (or on your phone)", "ask", true);
  if (FR.ansT) add(FR.ansT + 25, "DEMO-202 is built", "Ready to view in peeak.", "done", true);
  return { items: ev.sort((x, y) => x.id.localeCompare(y.id)), newest: ev.length ? ev.map(e => e.id).sort().pop() : null, errors: [] };
}
function demoComments() {
  const t = dT(), st = t < 35 ? null : t < 70 ? "working" : "done";
  const C = [["H1", "00:00:04:10", "the hook needs a faster first cut, he's waiting too long", "Trimmed 8 frames off the first shot so he speaks right away"],
    ["H1", "00:00:12:03", "show the gym bag here, not his face", "Swapped in a real gym-bag clip from the shortlist on 'gym bag'"],
    ["BODY", "00:00:21:16", "caption says 'odor' but she says 'smell'", "Caption now matches her words: 'smell'"]];
  return { ok: true, code: DJ.r.code, version: 2, last_round: null, comments: C.map(([hook, tc, text, reply], i) => ({ n: i + 1, tc, hook, author: "Manly Editors", age: "2m", text, upload: `demo_${hook}`,
    fix: st ? { status: st, reply: st === "done" ? reply : "", project: "DEMO-187 v2 (demo)" } : null })),
    round: { state: t < 35 ? "waiting" : t < 70 ? "working" : "done", step: t < 70 && t >= 35 ? FIX_STEPS[Math.min(4, Math.floor((t - 35) / 35 * 5))] : "", round: "R1", secs: 35, decided: t >= 70 ? [{ what: "Picked S0412 (real gym bag)", why: "the shortlist's best match", from: "standing answer S1" }] : [] } };
}
function frFake(path, body) {
  const p = path.split("?")[0];
  if (p === "/api/editor") {
    if (body && body.clear) { FR.editor = null; return { ok: true, editor: null }; }
    if (body) { FR.editor = { id: "preview-friend", name: String(body.name || "").trim() || "Your friend", email: "" }; return { ok: true, editor: FR.editor }; }
    return { editor: FR.editor, default: null, key: { set: false } };
  }
  // the welcome's steps, pretended (the Notion lookup runs for real: it only reads)
  if (p === "/api/notion/findme") return undefined;
  if (p === "/api/worker/auth") return { found: true, signed_in: !!FR.signed };
  if (p === "/api/notifications") return FULL ? demoNotes() : { items: [], newest: null, errors: [] };          // a new PC: no news yet
  if (FULL && p === "/api/jobs/comments") return path.includes("DEMO-187") ? demoComments() : { ok: true, comments: [] };
  if (FULL && p === "/api/engine/answer" && body) { FR.ansT = dT(); return { ok: true, saved: null, suggest: false }; }
  if (FULL && p === "/api/standing/add" && body) return { ok: true, answer: { id: "S7", when: body.when, answer: body.answer, scope: body.scope || "all" } };
  if (p === "/api/worker/signin") { setTimeout(() => { FR.signed = true; }, 4000); return { ok: true }; }
  if (p === "/api/engine/settings" && body) { const u = String((body.settings || {}).frameio_project_url || ""), ok = /^https:\/\/(next|app)\.frame\.io\/[\w\-/]+$/.test(u); if (ok) FR.fio = u; return { ok: true, settings: { frameio_project_url: ok ? u : "" } }; }
  if (p === "/api/media/folders") { FR.broll = ((body || {}).folders || [])[0] || FR.broll; return { ok: true }; }
  if (p === "/api/setup/wizard") {    // where the setup is: kept in the preview's memory only (nothing is saved)
    FR.wz = Object.assign(FR.wz || {}, body || {}); return Object.assign({ ok: true }, FR.wz);
  }
  if (p === "/api/autosetup") {       // the auto setup, pretended: the rows fill in over a few seconds
    if (body && !FR.autoT) FR.autoT = Date.now();
    const s = FR.autoT ? (Date.now() - FR.autoT) / 1000 : -1, st = {};
    if (s >= 0) {
      st.broll = s < 2 ? { state: "running", detail: "Looking for your B-roll library on this PC's drives…" } : { ok: true, detail: "Found and added: D:\\MANLY CONTENTS (pretend)" };
      if (s >= 2) FR.broll = FR.broll || "D:\\MANLY CONTENTS (pretend)";
      if (s >= 2) st.connect = s < 6 ? { state: "running", detail: "Checking which connections your Claude has…" } : { ok: true, detail: "Connected: Notion, Google Drive, Pics.io, Revana, Higgsfield" };
      if (s >= 6) st.defaults = { ok: true, detail: "Keeps Windows awake while work runs; fixes and builds stay off until you switch them on" };
    }
    return { state: s < 0 ? "idle" : s < 6.5 ? "running" : "done", steps: st };
  }
  if (p === "/api/telegram" && body) { FR.tg = true; return { ok: true, telegram: { bot: "@your_bot", set: true } }; }
  if (p === "/api/telegram/test") return { __err: "it's only the preview, so nothing is sent" };
  if (body) return p === "/api/engine/nudge" ? { ok: true, skipped: "preview" } : { __err: "First-time preview: nothing is saved here" };
  if (p === "/api/telegram") return { set: !!FR.tg, bot: FR.tg ? "@your_bot" : null, chat: false, on: true };
  if (p === "/api/jobs/list") return { ok: true, jobs: FULL ? demoJobs() : [], source: "claude", updated: FULL && dT() >= 0 ? (d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`)(new Date()) : null,
    listening: false, editor: FR.editor, engine: FULL ? { auto_builds: true, auto_revisions: true, max_jobs: 3 } : {} };
  if (p === "/api/requests") return { requests: [], listening: { clip: false, ai: false } };
  if (p === "/api/history") return { jobs: {} };
  if (p === "/api/projects") return [];
  return undefined;
}
function frShape(path, d) {
  const p = path.split("?")[0];
  if (p === "/api/setup" && d && d.checks) {
    for (const c of d.checks) {
      if (/Claude sign-in/i.test(c.name)) Object.assign(c, FR.signed ? { ok: true, detail: "Signed in (preview)", action: null } : { ok: false, detail: "Not signed in yet · peeak.'s job list, fixes and builds need it", action: "claude_signin" });
      else if (/Media folders/i.test(c.name)) Object.assign(c, FR.broll ? { ok: true, detail: FR.broll } : { ok: false, detail: "No media folder yet" });
      else if (/Pics\.io key/i.test(c.name)) Object.assign(c, { ok: false, detail: "No Pics.io key on this PC" });
      else if (/Claude for/i.test(c.name)) Object.assign(c, { ok: false, detail: "Not listening (that tab isn't open)" });
    }
    d.media = { roots: FR.broll ? [{ path: FR.broll, ok: true, count: 0, building: false }] : [], using_default: false };
    d.ready = d.checks.every(c => c.ok || !c.need);
    const conn = FR.autoT && Date.now() - FR.autoT > 6000;   // "Let Claude handle it" checked them
    if (d.connections) { d.connections.checked = conn ? "just now (preview)" : null; (d.connections.services || []).forEach(s => { s.status = /frame\.io/i.test(s.name) || (conn && /notion|drive|pics|revana|higgsfield/i.test(s.name)) ? "connected" : "unknown"; }); }
  }
  if (p === "/api/engine" && d && d.settings) {
    Object.assign(d.settings, { auto_builds: false, auto_revisions: false, max_jobs: 3, max_revisions: 1, test_codes: [], frameio_project_url: FR.fio || "", downloads_dir: "",
      start_with_windows: false, keep_awake: true, clip_tab: "Clip jobs", ai_tab: "AI ads" });
    d.notion = Object.assign({}, d.notion, { synced_at: null, error: null }); d.decided = []; d.questions = []; d.revisions = {};
  }
  if (p === "/api/standing" && d) {
    const b = FULL ? demoB() : null;
    d.questions = b && b.needs ? [{ kind: "build", key: "demo202", code: DJ.b.code, title: DJ.b.title, at: "",
      question: "DEMO-202's script says \"he left his gym bag in the car for a week\", and there's no real clip of a gym bag in the library or on Pexels. Choose: Keep the talking head, Use the closest real clip (a sports bag), or Ask the strategist." }] : [];
  }
  if (FULL && p === "/api/engine" && d && d.settings) { Object.assign(d.settings, { auto_builds: true, auto_revisions: true }); d.work = demoCooking().items.some(i => !i.done); }
  if (p === "/api/tally" && d && d.week) {                 // a new PC: no points yet
    const zero = w => Object.assign({}, w, { points: 0, videos: 0, clips: 0, ai: 0, jobs: [], met: false });
    d.week = zero(d.week); d.history = (d.history || []).map(zero); d.undated = [];
  }
  if (p === "/api/strategists" && d) {}                     // friends get the shared strategist notes too: shown as they are
  return d;
}
// ▶ Preview (the developer's PC only): first start-up, or a full run of made-up work
if (window.__peeakDev === true && !FIRSTRUN) addEventListener("DOMContentLoaded", () => {
  const logo = document.querySelector(".hlogo"); if (!logo) return;
  logo.insertAdjacentHTML("beforeend", `<span class="devwrap"><button class="btn devbtn" id="devprev" title="Developer: see peeak. the way a friend does, or a full made-up run (only on your PC)">▶ Preview</button>
    <div class="devmenu" id="devmenu">
      <a href="/?home=1&firstrun=1"><b>First start-up</b><small>the welcome and setup, as on a brand-new PC</small></a>
      <a href="/?home=1&firstrun=1&full=1"><b>A full run</b><small>setup, then 2 minutes of made-up jobs, a revision and a question</small></a>
      <a href="/?home=1&firstrun=1&full=1&skip=1"><b>A full run, skip the setup</b><small>straight to the made-up jobs</small></a>
      <div class="muted" style="font-size:11.5px;padding:6px 10px 2px">Nothing is saved or run for real · only on your PC</div></div></span>`);
  $("#devprev").onclick = e => { e.stopPropagation(); $("#devmenu").classList.toggle("show"); };
  document.addEventListener("click", () => $("#devmenu") && $("#devmenu").classList.remove("show"));
});
if (FIRSTRUN) addEventListener("DOMContentLoaded", () => {
  const b = document.createElement("div"); b.id = "frbanner";
  b.innerHTML = FULL ? `🎬 <b>Full run preview</b> · about two minutes of made-up work. Nothing real runs or is saved. <span id="frclock"></span> <a href="/?home=1">Leave the preview</a>`
    : `👀 <b>First-time preview</b> · peeak. as a friend sees it on a brand-new PC. Nothing here is saved. <a href="/?home=1">Leave the preview</a>`;
  document.body.appendChild(b);
  if (FULL) setInterval(() => {   // the demo moves faster than the usual 30 s refresh
    const t = dT(); if ($("#frclock")) $("#frclock").textContent = t >= 0 ? `· ${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}` : "";
    if (t >= 0 && $("#home").classList.contains("show") && HOME.list) homeJobs(true);
  }, 3000);
});
async function api(path, body) {   // every call is timed for the debug log; the regular polling only shows there when slow or failing
  if (FIRSTRUN) { const f = frFake(path, body); if (f !== undefined) { await new Promise(res => setTimeout(res, 120)); if (f && f.__err) throw new Error(f.__err); return f; } }
  const t0 = performance.now(), m = body ? "POST" : "GET";
  let r;
  try { r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}); }
  catch (e) { dlog("err", `${m} ${shortPath(path)} failed: ${e.message || e}`); throw e; }
  const ms = Math.round(performance.now() - t0);
  if (!r.ok) {
    let msg = r.status;
    try { msg = (await r.json()).error || r.status; } catch (e) {}
    dlog("err", `${m} ${shortPath(path)} → ${r.status} ${msg} · ${ms} ms`);
    throw new Error(msg);
  }
  if (body || ms >= 400 || !/^\/api\/(project|projects|markers|build|debug)(\?|$)/.test(path)) dlog("api", `${m} ${shortPath(path)} → ${r.status} · ${ms} ms`);
  const data = await r.json();
  return FIRSTRUN ? frShape(path, data) : data;
}
