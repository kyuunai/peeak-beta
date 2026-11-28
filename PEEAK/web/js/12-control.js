// ---------- Control (2026-11-23, user: "do the one control place"): ONE place for what needs you, what's ready for you and
// what's working, each with its button. The server gathers it (/api/control, peeak_control.py); this draws it at the top of
// the menu. Things you've dealt with on this PC (a Review opened, a finished run dismissed) stay hidden: UI.ctlSeen / UI.rvSeen.
const CTL = { data: null, open: { recent: false, wlist: false }, busy: false, t: 0, wtab: "" };
function ctlSeen(it) {
  if (it.seen_key) return !!(UI.rvSeen || {})[it.seen_key];
  return !!(UI.ctlSeen || {})[it.id];
}
function ctlHide(it) {
  if (it.seen_key) { UI.rvSeen = UI.rvSeen || {}; UI.rvSeen[it.seen_key] = Date.now(); }
  else { UI.ctlSeen = UI.ctlSeen || {}; UI.ctlSeen[it.id] = Date.now(); }
  saveUI();
}
async function loadControl() {
  if (CTL.busy || !$("#hctl") || !$("#home").classList.contains("show")) return;
  CTL.busy = true;
  try { CTL.data = await api("/api/control"); } catch (e) { CTL.data = CTL.data || { error: e.message }; }
  CTL.busy = false;
  drawControl();
}
function drawControl() {
  const box = $("#hctl"), d = CTL.data;
  if (!box || !d) return;
  if (box.contains(document.activeElement) && ["TEXTAREA", "INPUT"].includes(document.activeElement.tagName)) return;   // never under your hands
  if (d.error) { box.innerHTML = `<div class="ctlh"><b>Control</b><span class="muted">couldn't read it: ${esc(d.error)}</span></div>`; return; }
  const needs = (d.needs || []).filter(i => !ctlSeen(i)), ready = (d.ready || []).filter(i => !ctlSeen(i)), working = d.working || [];
  const mins = s => { const m = Math.round(s / 60); return m < 60 ? `~${m} min` : `~${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}`; };
  const btns = it => (it.actions || []).map((a, k) => `<button class="btn${k === 0 ? " primary" : ""}" data-ca="${k}">${esc(a.label)}</button>`).join("")
    + (it.dismiss ? `<button class="btn ctlx" data-cx title="Hide this">×</button>` : "");
  const row = (it, sec) => {
    const capBox = it.cap != null ? `<label class="ctlcap">Credit cap <input type="number" min="1" step="10" value="${esc(String(it.cap))}" data-cap>
        <small>${it.balance != null ? `balance ${it.balance}` : ""} · it stops before passing this</small></label>` : "";
    const ans = capBox + (it.answer ? `<div class="ctlans">${(it.options || []).map((o, k) => `<button class="btn ctlopt" data-co="${k}">${esc(o)}</button>`).join("")}
        <textarea rows="2" placeholder="Or type your answer" data-ct></textarea>
        <label class="ctlalw"><input type="checkbox" data-cw> Always answer this way</label></div>` : "");
    const bar = sec === "working" && it.progress != null ? `<span class="ckbar ctlbar"><i style="width:${Math.round(it.progress * 100)}%"></i></span>` : "";
    const sub = sec === "working" ? [it.of && it.progress != null ? `${Math.round(it.progress * it.of)} of ${it.of} steps done` : "", it.eta_s ? `${mins(it.eta_s)} left (estimate)` : "", it.hold ? "waiting for your click" : ""].filter(Boolean).join(" · ") : "";
    // menu redesign (2026-11-26): a small dot in the section's colour instead of an emoji; ready and working rows read on one
    // line with the batch prefix dropped ("a team member v1 · handed over ..."), the whole text in the tooltip
    return `<div class="ctlrow ${sec}" data-cid="${esc(it.id)}"><span class="ctli" aria-hidden="true"></span>
      <div class="ctlt"><b>${esc(it.title || "")}</b><span title="${esc(it.text || "")}">${esc(hShort(it.text || ""))}</span>${sub ? `<small>${esc(sub)}</small>` : ""}${bar}${ans}</div>
      <div class="ctla">${it.answer ? "" : btns(it)}</div></div>`;
  };
  const sec = (key, label, items) => items.length ? `<div class="ctlsec ${key}"><div class="ctlsh">${label}</div>${items.map(i => row(i, key)).join("")}</div>` : "";
  // peeak. works (user, 2026-11-23: "a peeak. jobs tab ... each job's tab shows its editor, strategist and final QA"): one tab
  // per running job; the open one shows who is on it (peeak_team.lanes), what its worker is doing this second, and its steps
  const works = items => {
    if (!items.length) return "";
    if (!items.some(i => i.id === CTL.wtab)) CTL.wtab = items[0].id;
    const tabs = items.length > 1 ? `<div class="wtabs">${items.map(i => `<button class="wtab${i.id === CTL.wtab ? " on" : ""}" data-wt="${esc(i.id)}">${esc(i.code || i.title || "job")}${i.hold ? " ⏳" : ""}</button>`).join("")}</div>` : "";
    const it = items.find(i => i.id === CTL.wtab);
    const lanes = (it.team || []).map(l => `<div class="wlane ${esc(l.state || "")}"><span class="wli">${esc(l.icon || "")}</span><b>${esc(l.title)}</b>
        <span class="wls">${l.state === "working" ? "working" : l.state === "done" ? "done ✓" : "waiting"}</span><small>${esc(l.text || "")}</small></div>`).join("");
    const live = it.live && !it.hold ? `<div class="wlive"><span class="wdot"></span>${esc(it.live)}</div>` : "";
    const list = (it.checklist || []).length ? `<details class="wlist"${CTL.open.wlist ? " open" : ""}><summary>All ${it.checklist.length} steps</summary>${it.checklist.map(c =>
        `<div class="wstep${c.done ? " done" : ""}">${c.done ? "✓" : "○"} ${esc(c.label || "")}${c.at ? `<small>${esc(String(c.at).slice(11, 16))}</small>` : ""}</div>`).join("")}</details>` : "";
    // the team lanes, the live line, the steps and the memory stay folded until Details (menu redesign 2026-11-26)
    const more = !!CTL.open.wdet;
    return `<div class="ctlsec working"><div class="ctlsh">peeak. works · ${items.length} job${items.length === 1 ? "" : "s"}<button class="hlink wdet" data-wdet aria-expanded="${more}">${more ? "Hide details" : "Details"}</button></div>${tabs}${row(it, "working")}`
      + (more ? (lanes ? `<div class="wlanes">${lanes}</div>` : "") + live + list
        + (it.code ? `<details class="wlist wmem" data-mem="${esc(it.code)}"${CTL.open.wmem ? " open" : ""}><summary>What peeak. remembers about ${esc(it.code)}</summary><div class="wmemb muted">Reading…</div></details>` : "") : "")
      + `</div>`;
  };
  const recent = d.recent || [];
  // the counts sit once, on the greeting's line (menu redesign 2026-11-26); Control's header keeps only "all clear"
  const counts = [needs.length ? `<span class="needs">${needs.length} need${needs.length === 1 ? "s" : ""} you</span>` : "", ready.length ? `${ready.length} ready` : "",
    working.length ? `${working.length} working` : ""].filter(Boolean).join(" · ") || "all clear";
  const sum = $("#hsum"); if (sum && sum.innerHTML !== counts) sum.innerHTML = counts;
  const clear = !needs.length && !ready.length && !working.length;
  // the checks behind everything (2026-11-26): when each last read fine, and its last error when the newest read failed
  const ago = t => { const s = Math.max(0, Math.round((Date.now() - new Date(String(t).replace(" ", "T"))) / 1000)); return s < 90 ? `${s} s ago` : s < 5400 ? `${Math.round(s / 60)} min ago` : `${Math.round(s / 3600)} h ago`; };
  const hc = (name, h) => !h ? "" : h.ok ? `<span title="${esc(h.text || "")}">${name} ✓ ${ago(h.ok_at)}</span>`
    : `<span class="bad" title="${esc(h.error || "")}">${name} ✗ ${h.ok_at ? `last good ${ago(h.ok_at)}` : "not read yet"}${h.fails > 1 ? ` · ${h.fails} fails` : ""}</span>`;
  const hl = d.health ? [hc("Notion", d.health.notion), hc("Frame.io", d.health.frameio)].filter(Boolean).join(" · ") : "";
  const hh = $("#hhealth"); if (hh && hh.innerHTML !== hl) hh.innerHTML = hl;   // in the top bar (menu redesign 2026-11-26)
  box.innerHTML = `<div class="ctlh"><b>Control</b>${clear ? '<span class="ctlc clear">All clear: nothing needs you</span>' : ""}</div>`
    + sec("needs", "Needs you", needs) + sec("ready", "Ready for you", ready) + works(working)
    + (recent.length ? `<details class="ctlrec"${CTL.open.recent ? " open" : ""}><summary>Recent pings</summary>${recent.map(r =>
      `<div class="ctlping ${esc(r.level || "")}"><b>${esc(r.title)}</b>${r.text ? ` · ${esc(r.text)}` : ""}<small>${esc(String(r.at || "").slice(5, 16))}</small></div>`).join("")}</details>` : "")
    + speedBox(d.speed);
  const rec = box.querySelector(".ctlrec"); if (rec) rec.ontoggle = () => { CTL.open.recent = rec.open; };
  const spd = box.querySelector(".ctlspd"); if (spd) spd.ontoggle = () => { CTL.open.speed = spd.open; };
  const wl = box.querySelector(".wlist:not(.wmem)"); if (wl) wl.ontoggle = () => { CTL.open.wlist = wl.open; };
  const wm = box.querySelector(".wmem");          // the job's persistent memory (peeak_memory.py), read when opened
  if (wm) { const fill = async () => { if (!wm.open) return; const d = await api("/api/memory?code=" + encodeURIComponent(wm.dataset.mem)).catch(() => null);
      const b = wm.querySelector(".wmemb"); if (!b) return;
      const ev = (d && d.events) || []; b.classList.toggle("muted", !ev.length);
      b.innerHTML = ev.length ? ev.slice(-12).map(e => `<div class="wstep done"><small>${esc(String(e.at).slice(5, 16))}</small> [${esc(e.kind)}] ${esc(e.text)}</div>`).join("") : "Nothing yet."; };
    wm.ontoggle = () => { CTL.open.wmem = wm.open; fill(); }; fill(); }
  box.querySelectorAll("[data-wt]").forEach(t => t.onclick = () => { CTL.wtab = t.dataset.wt; drawControl(); });
  const wd = box.querySelector("[data-wdet]"); if (wd) wd.onclick = () => { CTL.open.wdet = !CTL.open.wdet; drawControl(); };
  const all = [...(d.needs || []), ...(d.ready || []), ...(d.working || [])];
  box.querySelectorAll(".ctlrow").forEach(el => {
    const it = all.find(x => x.id === el.dataset.cid); if (!it) return;
    el.querySelectorAll("[data-ca]").forEach(b => b.onclick = () => ctlDo(it, it.actions[+b.dataset.ca], b));
    const x = el.querySelector("[data-cx]"); if (x) x.onclick = () => { ctlHide(it); drawControl(); };
    const capIn = el.querySelector("[data-cap]"); if (capIn) capIn.addEventListener("keydown", e => e.stopPropagation());   // not peeak.'s shortcuts
    if (it.answer) {
      const send = async text => {
        text = String(text || "").trim(); if (!text) return toast("Type an answer, or tap one of the choices", 2500);
        el.querySelectorAll("button, textarea").forEach(e => e.disabled = true);
        const r = await api("/api/engine/answer", Object.assign({ answer: text, always: el.querySelector("[data-cw]").checked, scope: "all" }, it.answer)).catch(e => ({ ok: false, error: e.message }));
        if (!r.ok) { el.querySelectorAll("button, textarea").forEach(e => e.disabled = false); return toast("Couldn't send it: " + (r.error || ""), 4000); }
        toast(r.saved ? "Answered, and kept as a standing answer" : "Answered: it runs again with your answer", 3000); loadControl();
      };
      el.querySelectorAll("[data-co]").forEach(b => b.onclick = () => send(it.options[+b.dataset.co]));
      const ta = el.querySelector("[data-ct]");
      ta.addEventListener("keydown", e => { e.stopPropagation(); if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(ta.value); } });
    }
  });
}
// roadmap 1.1 (2026-11-26): how long each notes round took, from the round's start to the fixed preview (peeak_engine.notes_times)
function speedBox(s) {
  const rows = (s && s.rows) || [];
  if (!rows.length) return "";
  const fast = m => m <= 5 ? "ok" : m <= 15 ? "warn" : "needs";
  return `<details class="ctlrec ctlspd"${CTL.open.speed ? " open" : ""}><summary>Fix round times · usually ${esc(String(s.median_min))} min (last ${rows.length})</summary>${rows.map(r =>
    `<div class="ctlping ${fast(r.min)}"><b>${esc(r.code || "")} · ${esc(String(r.min))} min</b> · ${r.notes} note${r.notes === 1 ? "" : "s"}<small>${esc(String(r.ended || "").slice(5, 16))}</small></div>`).join("")}</details>`;
}
async function ctlDo(it, a, b) {
  if (!a) return;
  const busy = () => { if (b) b.disabled = true; };
  if (a.do === "resume") { busy(); const r = await api("/api/engine/settings", { settings: { paused: false } }).catch(e => ({ ok: false, error: e.message }));
    toast(r.ok ? "peeak. is running again" : "Couldn't resume: " + (r.error || ""), 3000); return loadControl(); }
  if (a.do === "review" || a.do === "open") {
    if (a.do === "review") ctlHide(it);
    const p = a.project;
    if (!PROJECTS.some(x => x.name === p)) { try { PROJECTS = await api("/api/projects"); } catch (e) {} }
    if (!PROJECTS.some(x => x.name === p)) return toast("Its previews aren't there yet", 3000);
    showHome(false); $("#proj").value = p; tl = null; selMk = selNote = null; selClip = null; loadProject(p, "H1"); return;
  }
  if (a.do === "tab") { HOME.tab = a.tab; try { localStorage.setItem("peeak.hometab", a.tab); } catch (e) {} homeDraw(); $("#hjobs").scrollIntoView({ behavior: "smooth", block: "start" }); return; }
  if (a.do === "setup") { $("#hsetup").click(); return; }
  if (a.do === "post_folder") { api("/api/post/folder", {}).catch(e => toast("Couldn't open it: " + e.message, 3000)); return; }
  if (a.do === "post_uploaded") { busy(); const r = await api("/api/post/done", { project: a.project }).catch(e => ({ ok: false, error: e.message }));
    if (!r.ok) return toast("Couldn't save it: " + (r.error || ""), 4000); ctlHide(it); showStatusReminder(a.project, r.notion); return loadControl(); }
  if (a.do === "batch") { UI.batchSeen = ""; saveUI(); pollBatch(); $("#hbatch").scrollIntoView({ behavior: "smooth", block: "center" }); return; }
  if (a.do === "rerun") { busy(); const r = await api("/api/engine/rerun", it.rerun).catch(e => ({ ok: false, error: e.message }));
    toast(r.ok ? `${r.code} runs again: follow it in peeak. works` : "Couldn't: " + (r.error || ""), r.ok ? 3500 : 5000); return loadControl(); }
  if (a.do === "night_seen") { busy(); await api("/api/engine/night/seen", {}).catch(() => {}); return loadControl(); }
  // AI jobs (peeak_ai.py): every paid step is this click
  const aiCall = async (path, body, okText) => { busy(); const r = await api(path, body).catch(e => ({ ok: false, error: e.message }));
    toast(r.ok ? okText : "Couldn't: " + (r.error || ""), r.ok ? 3000 : 5000); if (b) b.disabled = false; return loadControl(); };
  if (a.do === "ai_folder") { api("/api/ai/folder", { key: it.ai_key }).catch(e => toast(e.message, 3000)); return; }
  if (a.do === "ai_decline") return aiCall("/api/ai/decline", { key: it.ai_key }, "Declined: nothing more is spent on it");
  if (a.do === "ai_go") return aiCall("/api/ai/go", { key: it.ai_key }, "Going on: every scene from the references, within your cap");
  if (a.do === "ai_approve") {
    const row = b && b.closest(".ctlrow"), cap = row ? +row.querySelector("[data-cap]").value : it.cap;
    if (!(cap > 0)) return toast("Give a credit cap first", 3000);
    return aiCall("/api/ai/approve", { key: it.ai_key, cap }, `Approved with a ${cap}-credit cap: making the references first`);
  }
  if (a.do === "ai_quote") return aiCall("/api/ai/quote", { code: a.code }, "Getting a free quote: it shows here when it's ready");
}
// fresh when the menu shows, every 15 s while it's on screen, and the moment a job's files change (peeakfiles)
(function ctlLoop() { if (!peeakAway()) loadControl(); setTimeout(ctlLoop, CTL.data ? 15000 : 1500); })();   // quick until the first answer
addEventListener("peeakfiles", () => { clearTimeout(CTL.t); CTL.t = setTimeout(loadControl, 1200); });
addEventListener("peeakback", () => loadControl());
