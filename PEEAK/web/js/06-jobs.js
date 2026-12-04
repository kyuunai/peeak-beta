// ---------- a confirm box (no browser dialogs: they block the page) ----------
function ask(title, html, okText, onOk) {
  $("#asktitle").textContent = title; $("#askbody").innerHTML = html; $("#askyes").textContent = okText || "OK";
  $("#asksheet").classList.add("show"); $("#askyes").focus();
  $("#askyes").onclick = () => { $("#asksheet").classList.remove("show"); onOk && onOk(); };
  $("#askno").onclick = () => $("#asksheet").classList.remove("show");
}
const nextVersion = name => { const m = /^(.*) v(\d+)$/.exec(name || ""); return m ? `${m[1]} v${+m[2] + 1}` : `${name} v2`; };
// ---------- background jobs: export from CapCut, one-click warning fixes (2026-11-20) ----------
let JOBS = {}, jobTimer = null;
async function pollJobs() {
  clearTimeout(jobTimer);
  try { JOBS = await api("/api/jobs"); }
  catch (e) { if (Object.values(JOBS).some(j => j && j.state === "running")) { clearTimeout(jobTimer); jobTimer = setTimeout(pollJobs, 4000); } return; }
  drawJobs();
  const wf = JOBS.warnfix;   // a warning fix just ended: the warnings list is out of date
  if (wf && wf.state !== "running" && pollJobs.wfSeen !== wf.started) { if (pollJobs.wfSeen !== undefined) loadWF(true); pollJobs.wfSeen = wf.started; }
  clearTimeout(jobTimer);
  if (Object.values(JOBS).some(j => j && j.state === "running")) jobTimer = setTimeout(pollJobs, 2000);
}
function drawJobs() {
  const s = $("#jobstrip"), seen = UI.jobSeen || {}, parts = [];
  let cls = "";
  const bj = JOBS.batch;   // Batch export runs from the menu; while it waits, the player shows what to do in CapCut too
  if (bj && bj.state === "running") {
    const inCap = ([...(bj.log || [])].reverse().map(l => (/IN CAPCUT:\s*(.*)$/.exec(l) || [])[1]).find(Boolean) || "");
    parts.push(`<b>⤓ Batch export · job ${(bj.at || 0) + 1} of ${(bj.items || []).length}</b><div class="prog">${esc(bj.stage || "")}</div>`
      + (inCap ? `<div class="expin"><span>In CapCut</span>${esc(inCap)}</div>` : "")
      + `<div class="acts"><button class="btn" data-bxs="skip">Skip this job</button><button class="btn" data-bxs="stop">Stop</button></div>`);
  }
  for (const [kind, icon, name] of [["post", "✓", "Approve & post"], ["export", "⤓", "Export"], ["warnfix", "⚡", "Warning fixes"]]) {
    const j = JOBS[kind];
    if (!j || seen[kind + j.started]) continue;
    if (kind === "post") {                      // ENGINE_PLAN.md section 4, Manual upload
      const r = j.result || {}, filed = Object.keys(j.filed || {});
      if (j.state === "running") {
        const inCap = ([...(j.log || [])].reverse().map(l => (/IN CAPCUT:\s*(.*)$/.exec(l) || [])[1]).find(Boolean) || "");
        parts.push(`<b>✓ Approve & post · ${esc(verLabel(j.project))}</b><div class="prog">${esc(j.stage || "")}</div>`
          + (inCap ? `<div class="expin"><span>In CapCut</span>${esc(inCap)}</div>` : "")
          + `<div class="log">${esc(filed.length ? "Filed: " + filed.join(", ") : "")}</div>`
          + `<div class="acts"><button class="btn" data-job="post" data-ja="stop">Stop waiting</button></div>`);
      } else if (j.state === "done") {
        cls = cls || "ok";
        parts.push(`<b>✓ ${filed.length} hook${filed.length === 1 ? "" : "s"} ready to upload: ${esc(filed.join(", "))}</b>
          ${POST_REVIEW ? `<div class="prog">First <a class="hlink" href="${esc(safeUrl(POST_REVIEW))}" target="_blank">Manly Review ↗</a>: drop these files on the job's project there (a new project: its Notion link, the brief and the files) and fix every Required note. Then Frame.io.</div>` : ""}
          <div class="prog">The folder${r.folder ? "" : ""} and your Frame.io project are open: drag the files into the job's folder (a revision goes on top of the old video so Frame.io stacks it). Then press Uploaded.</div>
          <div class="log">${esc(r.folder || "")}</div>
          <div class="acts"><button class="btn primary" data-job="post" data-ja="uploaded">Uploaded</button><button class="btn" data-job="post" data-ja="folder">Open folder</button><button class="btn" data-job="post" data-ja="ok">Later</button></div>`);
      } else if (j.state === "stopped") {
        parts.push(`<b>⏸ Approve & post stopped</b><div class="prog">${esc(r.error || "")}${filed.length ? " · filed so far: " + esc(filed.join(", ")) : ""}</div><div class="acts"><button class="btn" data-job="post" data-ja="ok">OK</button></div>`);
      } else {
        cls = "warn";
        parts.push(`<b>✗ Approve & post didn't finish</b><div class="prog">${esc(r.error || j.stage || "")}</div><div class="acts"><button class="btn" data-job="post" data-ja="ok">OK</button></div>`);
      }
      continue;
    }
    if (kind === "export" && j.state !== "running" && !expShown[j.started]) { expShown[j.started] = 1; showExportDone(j); }
    const r = j.result || {}, el = j.started ? Math.round((Date.now() - new Date(j.started.replace(" ", "T")).getTime()) / 1000) : 0;
    if (j.state === "running") {
      // an assisted export (2026-11-21): the tool's "IN CAPCUT:" line is what you do now, shown big; the rest stays small
      const inCap = kind === "export" ? ([...(j.log || [])].reverse().map(l => (/IN CAPCUT:\s*(.*)$/.exec(l) || [])[1]).find(Boolean) || "") : "";
      parts.push(`<b>${icon} ${name} · ${esc(j.project === projName ? verLabel(j.project) : j.project)}</b><div class="prog">${esc(j.stage || "")} · ${fmtDur(Math.max(0, el))}</div>`
        + (inCap ? `<div class="expin"><span>In CapCut</span>${esc(inCap)}</div>` : "")
        + `<div class="log">${esc((j.log || []).filter(l => !/IN CAPCUT:/.test(l)).slice(-3).join("\n"))}</div>`
        + (kind === "export" && j.stage !== "Stopping…" ? `<div class="acts"><button class="btn" data-job="export" data-ja="stop" title="Stop watching for the export; nothing is filed">Stop waiting</button></div>` : ""));
    } else if (j.state === "done") {
      cls = cls || "ok";
      if (kind === "export") parts.push(`<b>✓ Exported ${esc(j.timeline)}</b><div class="log">${esc(r.path || j.dest || "")}</div><div class="acts"><button class="btn" data-job="${kind}" data-ja="ok">OK</button></div>`);
      else { const same = r.in_place || !r.project || r.project === j.project;   // one project per job (2026-11-23): fixed in place
        parts.push(`<b>✓ ${(r.fixed || []).length} warning${(r.fixed || []).length === 1 ? "" : "s"} fixed ${same ? "in this project" : "in " + esc(verLabel(r.project || ""))}</b><div class="prog">${esc(r.gate || "")}${(r.skipped || []).length ? ` · ${(r.skipped || []).length} left as they were` : ""}</div>
        <div class="acts">${same ? `<button class="btn primary" data-job="${kind}" data-ja="reload">Show the fix</button>` : r.project && PROJECTS.some(p => p.name === r.project) ? `<button class="btn primary" data-job="${kind}" data-ja="open">Open ${esc(verLabel(r.project))}</button>` : ""}<button class="btn" data-job="${kind}" data-ja="ok">OK</button></div>`); }
    } else if (j.state === "stopped") {          // 1.0.5: waiting that ended without an export isn't an error
      parts.push(`<b>⏸ ${name} stopped</b><div class="prog">${esc(r.error || "nothing was filed")}</div><div class="acts"><button class="btn" data-job="${kind}" data-ja="ok">OK</button></div>`);
    } else {
      cls = "warn";
      parts.push(`<b>✗ ${name} didn't finish</b><div class="prog">${esc(r.error || j.stage || "")}</div><div class="log">${esc((j.log || []).slice(-3).join("\n"))}</div><div class="acts"><button class="btn" data-job="${kind}" data-ja="ok">OK</button></div>`);
    }
  }
  s.className = "sec" + (parts.length ? " show " + cls : "");
  s.innerHTML = parts.join('<div style="height:8px"></div>');
  s.querySelectorAll("[data-bxs]").forEach(b => b.onclick = async () => { b.disabled = true; await api("/api/batch/" + b.dataset.bxs, {}).catch(e => toast(e.message, 4000)); pollJobs(); });
  s.querySelectorAll("[data-job]").forEach(b => b.onclick = async () => {
    const j = JOBS[b.dataset.job];
    if (b.dataset.ja === "stop") {
      b.disabled = true; b.textContent = "Stopping…";
      try { await api("/api/export/stop", { kind: b.dataset.job }); } catch (e) { toast("Couldn't stop: " + e.message, 4000); }
      return pollJobs();
    }
    if (b.dataset.ja === "folder") { api("/api/post/folder", {}).catch(e => toast("Couldn't open it: " + e.message, 4000)); return; }
    if (b.dataset.ja === "uploaded") {
      const r = await api("/api/post/done", { project: j.project }).catch(e => ({ ok: false, error: e.message }));
      UI.jobSeen = UI.jobSeen || {}; UI.jobSeen["post" + j.started] = 1; saveUI(); drawJobs();
      if (!r.ok) return toast("Couldn't save it: " + (r.error || ""), 4000);
      showStatusReminder(j.project, r.notion);
      return;
    }
    UI.jobSeen = UI.jobSeen || {}; UI.jobSeen[b.dataset.job + j.started] = 1; saveUI();
    if (b.dataset.ja === "open" && j.result && j.result.project) openProject(j.result.project);
    if (b.dataset.ja === "reload" && projName) { const f = curFrame(); loadProject(projName, tl).then(() => v.addEventListener("loadedmetadata", () => seekFrame(f), { once: true })); }
    drawJobs();
  });
}
// 1.0.5: the export against peeak.'s preview. An older copy open in CapCut has the same length, so only the picture tells;
// zooms and effects the preview doesn't draw show up too, so it's shown side by side for you to judge, never blocking
function expMatchHtml(r) {
  const rows = [{ tl: r.timeline, m: r.match }].concat((r.also_filed || []).map(a => ({ tl: a.timeline, m: a.match }))).filter(x => x.m);
  const warn = (r.warnings || []).map(w => `<div class="expwarn">${esc(w)}</div>`).join("");
  if (!rows.length) return warn;
  let i = 0, html = "";
  for (const { tl: t, m } of rows) {
    if (m.ok) { html += `<div class="expmatch ok">✓ ${esc(t)} matches peeak.'s preview (${m.checked} moments checked)</div>`; continue; }
    if (m.ok == null) { html += `<div class="expmatch muted">${esc(t)}: ${esc(m.error || "not compared")}</div>`; continue; }
    html += `<div class="expmatch diff"><b>${esc(t)} looks different from peeak.'s preview at ${m.moments.map(x => esc(x.tc)).join(", ")}</b>
      <div class="muted">Left: your export · right: the preview. Zooms and effects the preview doesn't draw show up here too. If the export is an older version, go back to CapCut's home page, open the project again and export again.</div>
      <div class="expcmp">${m.moments.map(x => x.image ? `<figure><img loading="lazy" src="/api/export/compare?i=${i++}&r=${encodeURIComponent(r.log || "")}" alt="${esc(x.tc)}"><figcaption>${esc(x.tc)}</figcaption></figure>` : (i++, "")).join("")}</div></div>`;
  }
  return warn + html;
}
// the Export done page: which CapCut project and timeline, the file and where it went, its checks; open, play, copy
const expShown = {};
async function showExportDone(j) {
  const box = $("#expdone .box"), r = j.result || {}, ok = j.state === "done" && r.ok !== false, c = r.checks || {};
  let f = null;
  if (ok) { try { f = await api("/api/export/file", { action: "stat" }); } catch (e) {} }
  const path = (f && f.path) || r.path || j.dest || "", name = path.split(/[\\/]/).pop(), folder = path.slice(0, Math.max(0, path.length - name.length - 1));
  // calm layout (user, 2026-11-20: "not as cluttered"): a mark, the file name, the project and timeline, the folder, one
  // line of checks; the details (log, size, time) stay one click away
  const chips = c.width ? [`${c.width}×${c.height}`, `${c.fps} fps`, c.duration != null ? `${(+c.duration).toFixed(1)} s` : null, c.audio ? "sound" : "no sound", f ? fmtBytes(f.bytes) : null].filter(Boolean) : [];
  const took = j.started && j.ended ? fmtDur((new Date(j.ended.replace(" ", "T")) - new Date(j.started.replace(" ", "T"))) / 1000) : "";
  box.innerHTML = ok ? `
    <div class="expmark">✓</div>
    <div class="exptitle">${esc(name)}</div>
    <div class="expsub">${esc(j.project)} · ${esc(j.timeline)}</div>
    <div class="expfolder muted" title="${esc(folder)}">${esc(folder)}</div>
    ${chips.length ? `<div class="expchips">${chips.map(x => `<span class="${/no sound/.test(x) ? "bad" : ""}">${esc(x)}</span>`).join("")}</div>` : ""}
    ${(r.also_filed || []).length ? `<div class="expalso muted">Also filed, since they turned up too: ${r.also_filed.map(a => `<b>${esc(a.timeline)}</b> → ${esc(String(a.path || "").split(/[\\/]/).pop())}`).join(" · ")}</div>` : ""}
    ${expMatchHtml(r)}
    <div class="expacts"><button class="btn primary" data-x="reveal">Open folder</button><button class="btn" data-x="play">▶ Play</button><button class="btn" data-x="copy">Copy path</button>
      <span class="grow"></span><button class="btn" data-x="done">Done</button></div>
    ${took ? `<div class="expfoot muted">${r.mode === "assisted" ? "Found, checked and filed" : "Exported and checked"} in ${esc(took)}</div>` : ""}` : `
    <div class="expmark ${j.state === "stopped" ? "" : "bad"}">${j.state === "stopped" ? "⏸" : "✗"}</div>
    <div class="exptitle">${j.state === "stopped" ? "Export stopped" : "Export didn't finish"}</div>
    <div class="expsub">${esc(j.project || "")} · ${esc(j.timeline || "")}</div>
    <div class="experr">${esc(r.error || j.stage || "unknown")}</div>
    ${(j.log || []).length ? `<details class="expmore"><summary>What it did</summary><div class="explog">${esc(j.log.slice(-8).join("\n"))}</div>
      <div class="muted" style="margin-top:6px">The full log (and a screenshot on a failure) is in the job's _edit\\export_log folder.</div></details>` : ""}
    <div class="expacts"><span class="grow"></span><button class="btn" data-x="done">Close</button></div>`;
  box.querySelectorAll("[data-x]").forEach(b => b.onclick = async () => {
    const x = b.dataset.x;
    if (x === "done") { UI.jobSeen = UI.jobSeen || {}; UI.jobSeen["export" + j.started] = 1; saveUI(); $("#expdone").classList.remove("show"); drawJobs(); return; }
    if (x === "copy") { try { await navigator.clipboard.writeText(path); toast("Path copied", 1200); } catch (e) { toast("Couldn't copy: " + path, 4000); } return; }
    try { await api("/api/export/file", { action: x }); } catch (e) { toast("The file isn't there any more", 2500); }
  });
  $("#expdone").classList.add("show");
}
$("#expdone").addEventListener("click", e => { if (e.target === $("#expdone")) $("#expdone").classList.remove("show"); });
addEventListener("keydown", e => { if (e.key === "Escape" && $("#expdone").classList.contains("show")) { e.stopImmediatePropagation(); $("#expdone").classList.remove("show"); } }, true);
// Export (user, 2026-11-20): this timeline only, from CapCut, into the job's export folder, named for its hook
// Overnight builds (user, 2026-11-23): what the window means right now, in one line
function nightNote(n, s) {
  if (!n || n.error) return "Leave the PC on with peeak. running (Start peeak. with Windows helps); Windows stays awake through the window.";
  const w = (n.waiting || []), pre = w.filter(x => x.prepped).length;
  const wait = w.length ? `${w.length} new clip job${w.length === 1 ? "" : "s"} waiting${pre ? ` (${pre} prepped)` : ""}` : "no new clip jobs waiting right now";
  if (!n.on) return `Off. ${wait[0].toUpperCase() + wait.slice(1)}. Leave the PC on with peeak. running for it to work.`;
  if (n.now) return `🌙 On now until ${esc(n.to)}: ${(n.started || []).length} of ${n.cap} started tonight${(n.started || []).length ? " (" + esc(n.started.join(", ")) + ")" : ""}; ${wait}. Windows stays awake until ${esc(n.to)}.`;
  return `On: starts at ${esc(n.from)} tonight; ${wait}. Leave the PC on with peeak. running (Windows stays awake through the window).`;
}
// ---------- Setup ▸ The engine: its switches (peeak_engine.py settings, %APPDATA%\peeak\engine.json) ----------
function drawEngine(e) {
  const el = $("#hengine"); if (!el) return;
  const s = e.settings || {}, n = e.notion || {};
  const tog = (k, label, sub) => `<label class="ctog etog"><input type="checkbox" data-ek="${k}"${s[k] ? " checked" : ""}><span class="etx"><b>${label}</b><small>${sub}</small></span></label>`;
  // 2026-11-23 (user: "a proper revision setting in the setup, like how many revisions, same with the auto jobs setting"):
  // Jobs and Revisions each with their switch and their limit; every change saves by itself
  const num = (id, v, min, max, w = 60) => `<span class="hstep"><button class="btn" data-dec="${id}" aria-label="less">−</button><input type="number" min="${min}" max="${max}" id="${id}" value="${v}" style="width:${w}px;text-align:center"><button class="btn" data-inc="${id}" aria-label="more">+</button></span>`;
  el.innerHTML = `
    <div class="hset"><div class="hseth">⏸ Pause</div>
      ${tog("paused", "Pause peeak.", "nothing runs by itself: no Notion checks, builds, fixes, re-sent Starts, prep, Frame.io auto-fix, phone answers or update checks. Work already running finishes. You can still look at everything")}</div>
    <div class="hset"><div class="hseth">🎬 Jobs</div>
      ${tog("auto_prep", "Prep new jobs as they land", "every new clip job (not AI) is downloaded and prepped right away: every file, the takes checked, transcripts, B-roll options. Start then begins at the edit")}
      ${tog("auto_builds", "Build new jobs by themselves", "new clip jobs download and build in the background, oldest first (AI jobs always ask)")}
      <div class="hsetrow hsetpair"><span class="hsp"><span>Start up to</span>${num("hemax", s.max_jobs || 2, 1, 10)}<span>jobs at once</span></span>
        <span class="hsp"><span>Prep up to</span>${num("heprep", s.prep_max || 3, 1, 10)}<span>new jobs at once</span></span></div>
      <div class="muted" style="font-size:12px;margin:4px 0 0 39px">Both 1–10. Starting covers peeak.'s own builds and Start job; prepping is downloading and getting new jobs ready as they land.</div>
      <div class="hsetrow"><span>Checks per round</span><select id="hechecks" style="flex:1;min-width:220px">
        ${[["thorough", "Thorough: the strategist and the quality checker on every round"], ["balanced", "Balanced: full checks on new builds; your notes get the fast lane, or the editor, the gate and a quality check (no strategist)"], ["fastest", "Fastest: the gate only, no reviews"]]
          .map(([k, t]) => `<option value="${k}"${(s.checks || "thorough") === k ? " selected" : ""}>${t}</option>`).join("")}</select></div>
      <div class="muted" style="font-size:12px;margin:2px 0 0 39px">The machine gate always runs.</div>
      <div class="hsetrow"><span>B-roll mainly from</span><select id="hebroll" style="flex:1;min-width:220px">
        ${[["picsio", "Pics.io: the newest uploads first"], ["folder", "Your media folders (Media folders above; none chosen: the B-roll library)"]]
          .map(([k, t]) => `<option value="${k}"${(s.broll_source || "picsio") === k ? " selected" : ""}>${t}</option>`).join("")}</select></div>
      <div class="muted" style="font-size:12px;margin:2px 0 0 39px">Builds and fixes pick from here first; the other one is the fallback when nothing here fits a line.</div>
      ${+s.test_next_after > 0 ? `<div class="hsetrow" style="color:var(--accent)">🧪 Test armed: the next new clip job that lands builds here in the background (that one job only)</div>` : ""}</div>
    <div class="hset"><div class="hseth">🔁 Revisions</div>
      ${tog("auto_revisions", "Fix revisions by themselves", `when a job turns "In Revision" and its Frame.io comments have been quiet for ${s.revision_wait_min || 7} minutes`)}
      <div class="hsetrow"><span>At most</span>${num("hemaxr", s.max_revisions || 1, 1, 5)}<span>revisions fixing at once (1–5; they jump ahead of new jobs)</span></div>
      <div class="hsetrow"><span>Only these jobs while testing</span><input type="text" id="hetest" placeholder="e.g. CR-112 (empty = every clip job)" value="${esc((s.test_codes || []).join(", "))}" style="flex:1;min-width:140px"></div></div>
    <div class="hset"><div class="hseth">🤖 AI jobs</div>
      ${tog("ai_jobs", "Run AI jobs in peeak.", "an AI job gets a 🤖 Get a quote button: peeak.'s background Claude plans it with the AI brain (AI BETA) and prices it on Revana for free (Seedance at 480p, then Topaz on Higgsfield). Nothing is generated until its quote is approved with a credit cap (by you in Control, or by the switch below); then the references, the check gate (you look and say go), and the whole video, stopping before your cap. Never by itself")}
      ${tog("ai_auto_approve", "Approve AI quotes by themselves", "each new quote is approved as soon as it's ready, at its own cap (the quote, its redo allowance and 10%), with no click; peeak. pings you the amount. Quotes from before you switch it on stay for you. The references check still waits for you")}
      <div class="hsetrow"><span>Run up to</span>${num("heaimax", s.ai_max_jobs || 1, 1, 10)}<span>AI jobs at once (1–10; each one stays within its own cap)</span></div></div>
    <div class="hset"><div class="hseth">🌙 Overnight</div>
      ${tog("overnight", "Build new jobs overnight", "inside the hours below, new clip jobs build even with the switch above off: prepped ones first, then oldest first (AI jobs still ask). A summary waits for you in the morning, here and on your phone")}
      <div class="hsetrow hsetpair"><span class="hsp"><span>From</span><input type="time" id="hen1" value="${esc(s.night_from || "23:00")}"><span>to</span><input type="time" id="hen2" value="${esc(s.night_to || "07:00")}"></span>
        <span class="hsp"><span>Up to</span>${num("henmax", s.night_max_jobs || 3, 1, 10)}<span>at once</span></span></div>
      <div class="hsetrow"><span>At most</span>${num("hencap", s.night_cap || 6, 1, 30)}<span>jobs started per night (the rest wait for the day)</span></div>
      <div class="muted" style="font-size:12px;margin:4px 0 0 39px" id="hennote">${nightNote(e.night, s)}</div></div>
    <div class="hset"><div class="hseth">⚙ Background</div>
      ${tog("keep_awake", "Keep Windows awake while work runs", "the PC won't sleep in the middle of a build or a fix")}
      ${tog("start_with_windows", "Start peeak. with Windows", "so jobs sync and build without you opening it")}
      ${tog("cache_cleanup", "Clean up the cache by itself", "once a day: video proxies and contact-sheet frames nothing used for the days below (they're rebuilt if a render needs them again). Never previews, footage or projects")}
      <div class="hsetrow"><span>Keep unused cache for</span>${num("hecache", s.cache_keep_days || 7, 1, 60)}<span>days</span><button class="btn" id="hecachego">Clean now</button></div>
      <div class="muted" style="font-size:12px;margin:2px 0 0 39px" id="hecachemsg">${(() => { const l = (e.cache || {}).last; return l ? (l.ok ? `Last cleanup ${esc(String(l.at).slice(5, 16))}: ${l.removed} files, ${(l.freed_mb / 1000).toFixed(1)} GB freed · ${(l.left_mb / 1000).toFixed(1)} GB kept` : esc(l.skipped || "")) : "Not cleaned yet"; })()}</div>
      <div class="hsetrow"><span>Upload</span><select id="heup"><option value="manual"${s.upload_mode !== "auto" ? " selected" : ""}>Manual: peeak. exports and opens Frame.io, you drag</option><option value="auto" disabled>Auto: needs Frame.io API access</option></select></div>
      <div class="hsetrow"><span>Manly Review link</span><input type="text" id="herev" placeholder="https://… (from the lead's message): finished ads are checked there before Frame.io" value="${esc(s.review_url || "")}" style="flex:1;min-width:200px"></div>
      <div class="hsetrow"><span>Downloads folder</span><input type="text" id="hedl" placeholder="pictures and emojis that aren't in the library (empty = your Downloads)" value="${esc(s.downloads_dir || "")}" style="flex:1;min-width:200px"></div>
      <div class="hsetrow"><span>Check Notion every</span>${num("henot", s.notion_every_min || 1, 1, 60)}<span>min · last read ${esc(n.synced_at || "not yet")}${n.error ? ` · <span style="color:var(--danger)">${esc(n.error)}</span>` : ""}</span></div></div>
    <div class="hset"><div class="hseth">🧠 What peeak. learned</div>
      ${tog("learn", "Learn from every revision", "after a round is fixed, a small worker turns the strategist's notes into lessons; every next build and fix reads them so the same mistake isn't made twice")}
      <div id="helearn" class="hlearn muted">Reading the lessons…</div></div>
    <div class="row" style="margin-top:6px"><span id="hemsg" class="muted" style="font-size:12px"></span></div>`;
  el.querySelectorAll("input").forEach(x => x.addEventListener("keydown", k => k.stopPropagation()));
  let t0;
  const save = async () => {
    const st = {};
    el.querySelectorAll("[data-ek]").forEach(c => st[c.dataset.ek] = c.checked);
    st.max_jobs = Math.max(1, Math.min(10, parseInt($("#hemax").value, 10) || 2));
    st.prep_max = Math.max(1, Math.min(10, parseInt($("#heprep").value, 10) || 3));
    st.max_revisions = Math.max(1, Math.min(5, parseInt($("#hemaxr").value, 10) || 1));
    st.ai_max_jobs = Math.max(1, Math.min(10, parseInt($("#heaimax").value, 10) || 1));
    st.test_codes = $("#hetest").value.split(/[\s,]+/).filter(Boolean);
    st.upload_mode = $("#heup").value; st.notion_every_min = Math.max(1, Math.min(60, parseInt($("#henot").value, 10) || 1));
    st.review_url = $("#herev").value.trim();
    st.downloads_dir = $("#hedl").value.trim();   // the Claude tabs' names: Setup ▸ Claude for clip jobs / AI ads (09-home.js)
    st.checks = $("#hechecks").value || "thorough";
    st.broll_source = $("#hebroll").value || "picsio";
    st.cache_keep_days = Math.max(1, Math.min(60, parseInt($("#hecache").value, 10) || 7));
    st.night_from = $("#hen1").value || "23:00"; st.night_to = $("#hen2").value || "07:00";
    st.night_max_jobs = Math.max(1, Math.min(10, parseInt($("#henmax").value, 10) || 3));
    st.night_cap = Math.max(1, Math.min(30, parseInt($("#hencap").value, 10) || 6));
    const r = await api("/api/engine/settings", { settings: st }).catch(x => ({ ok: false, error: x.message }));
    const m = $("#hemsg"); if (!m) return;
    m.textContent = r.ok ? "✓ Saved" : "Couldn't save: " + (r.error || ""); m.style.color = r.ok ? "var(--done)" : "var(--danger)";
    if (r.ok) { setTabs(r.settings); clearTimeout(m._t); m._t = setTimeout(() => { m.textContent = ""; }, 2200);
      api("/api/engine").then(x => { const nn = $("#hennote"); if (nn) nn.innerHTML = nightNote(x.night, x.settings || {}); }).catch(() => {}); }
  };
  const later = () => { clearTimeout(t0); t0 = setTimeout(save, 600); };
  el.querySelectorAll("[data-ek], select").forEach(c => c.onchange = save);
  el.querySelectorAll('input[type=number], input[type=text], input[type=time]').forEach(c => { c.oninput = later; c.onchange = save; });
  el.querySelectorAll("[data-inc],[data-dec]").forEach(b => b.onclick = () => {
    const inp = $("#" + (b.dataset.inc || b.dataset.dec)), v = (parseInt(inp.value, 10) || 0) + (b.dataset.inc ? 1 : -1);
    inp.value = Math.max(+inp.min, Math.min(+inp.max, v)); later();
  });
  loadLessons();
  const cg = $("#hecachego");
  if (cg) cg.onclick = async () => {          // Clean now: a dry run first, so you see what goes before anything does
    cg.disabled = true;
    const d = await api("/api/cache/clean", { dry: true }).catch(x => ({ ok: false, skipped: x.message }));
    if (!d.ok) { cg.disabled = false; return toast(d.skipped || "Couldn't check the cache", 4000); }
    if (!d.removed) { cg.disabled = false; return toast(`Nothing to clean: everything was used in the last ${d.keep_days} days`, 3500); }
    if (!confirm(`Remove ${d.removed} cache files (${(d.freed_mb / 1000).toFixed(1)} GB) nothing used in ${d.keep_days} days? They're rebuilt if a render needs them again.`)) { cg.disabled = false; return; }
    const r = await api("/api/cache/clean", {}).catch(x => ({ ok: false, skipped: x.message }));
    cg.disabled = false;
    const m = $("#hecachemsg"); if (m) m.textContent = r.ok ? `Cleaned just now: ${r.removed} files, ${(r.freed_mb / 1000).toFixed(1)} GB freed · ${(r.left_mb / 1000).toFixed(1)} GB kept` : (r.skipped || "Didn't run");
  };
}
// Setup ▸ What peeak. learned (peeak_learn.py): every lesson by kind, how often it came up, and × to drop a wrong one
async function loadLessons() {
  const box = $("#helearn"); if (!box) return;
  const d = await api("/api/lessons").catch(e => ({ error: e.message }));
  if (d.error) { box.textContent = "Couldn't read them: " + d.error; return; }
  if (!d.count) { box.textContent = "Nothing yet: the first lessons come after the first fixed revision."; return; }
  const cats = d.cats || {}, by = {};
  d.lessons.forEach(l => (by[l.category] = by[l.category] || []).push(l));
  box.classList.remove("muted");
  box.innerHTML = `<div class="muted" style="font-size:12px;margin-bottom:4px">${d.count} lesson${d.count === 1 ? "" : "s"}${d.last ? ` · last learned ${esc(String(d.last).slice(5, 16))}` : ""}</div>`
    + Object.keys(by).map(c => `<div class="hlcat">${esc(cats[c] || c)}</div>` + by[c].map(l => `<div class="hlrow" title="${esc(l.evidence || "")}">
      <span>${esc(l.lesson)}${l.count > 1 ? ` <b class="hlx">×${l.count}</b>` : ""}${l.strategist ? ` <small>(${esc(l.strategist)} only)</small>` : ""}</span>
      <button class="btn ctlx" data-ld="${esc(l.id)}" title="Delete this lesson">×</button></div>`).join("")).join("");
  box.querySelectorAll("[data-ld]").forEach(b => b.onclick = async () => {
    b.disabled = true;
    const r = await api("/api/lessons/delete", { id: b.dataset.ld }).catch(e => ({ ok: false, error: e.message }));
    if (!r.ok) { b.disabled = false; return toast("Couldn't delete it: " + (r.error || ""), 3000); }
    loadLessons();
  });
}
// the Claude tabs' names (Setup ▸ Claude tabs), used wherever peeak. says which tab takes the work
const TABS = { clip: "Clip jobs", ai: "AI ads" };   // the two mother tabs' names (Setup ▸ Claude for clip jobs / AI ads)
const roleOf = r => (r && r.role) || (["start_ai_job", "ai_clip"].includes(r && r.kind) ? "ai" : "clip");
const motherOf = r => (r && r.mother) || TABS[roleOf(r)];   // the mother tab a request went to, by its name
function setTabs(s) { if (!s) return; TABS.clip = s.clip_tab || TABS.clip; TABS.ai = s.ai_tab || TABS.ai; if (HOME.list && $("#home").classList.contains("show")) homeDraw(); }
api("/api/engine").then(e => setTabs(e.settings)).catch(() => {});
// ---------- the engine's banner: "keep CapCut closed" while work runs, and the usage heads-up ----------
(function engBanner() {
  const b = document.createElement("div"); b.id = "engbanner"; b.setAttribute("role", "status"); ($("#banners") || document.body).appendChild(b);
  const tick = async () => {
    let e = null; try { e = await api("/api/engine"); } catch (x) {}
    let t = "", warn = false;
    if (e && e.settings && e.settings.paused) { t = "⏸ peeak. is paused: it does nothing by itself until you resume it (Setup ▸ The engine ▸ Pause)"; warn = true; }
    else if (e && e.usage && e.usage.limited) { t = "⏸ Claude's usage limit is reached on this account: background work is paused until it resets"; warn = true; }
    else if (e && e.work && e.capcut_open) { t = "⚠ CapCut is open while peeak. is working: close it so the work isn't overwritten"; warn = true; }
    else if (e && e.work) t = "⏳ Jobs running: please keep CapCut closed until they finish";
    b.textContent = t; b.classList.toggle("show", !!t); b.classList.toggle("warn", warn);
    setTimeout(tick, peeakAway() ? 60000 : e && e.work ? 8000 : 20000);
  };
  setTimeout(tick, 3000);
})();
// ---------- the 🍃 changelog: new first, then adjustments, then fixes (changelog.json) ----------
(function leaf() {
  const b = document.createElement("button"), box = document.createElement("div");
  b.id = "leafbtn"; b.title = "What's new in peeak."; b.setAttribute("aria-label", "What's new in peeak."); b.innerHTML = '🍃<span class="dot"></span>';
  box.id = "leafbox"; box.setAttribute("role", "dialog");
  document.body.append(b, box);
  let seen = null; try { seen = localStorage.getItem("peeak.leafseen"); } catch (e) {}
  let data = null;
  const draw = async () => {
    if (!data) { try { data = await api("/api/changelog"); } catch (e) { box.innerHTML = `<div class="muted">Couldn't read the changelog: ${esc(e.message)}</div>`; return; } }
    const grp = (cls, name, items) => items && items.length ? `<div class="lg ${cls}">${name}</div><ul>${items.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : "";
    box.innerHTML = `<h3>🍃 What's new in peeak.</h3><div class="muted" style="font-size:12px">Newest first: new things, then adjustments, then fixes.</div>` +
      (data.versions || []).map(v => `<div class="lv"><div class="lvh"><b>${esc(v.version)}</b><span class="muted" style="font-size:12px">${esc(v.date || "")}</span>${v.status ? `<span class="tag">${esc(v.status)}</span>` : ""}</div>
        ${v.headline ? `<div class="lhead">${esc(v.headline)}</div>` : ""}${grp("new", "New", v.new)}${grp("adj", "Adjustments", v.adjusted)}${grp("fix", "Fixes", v.fixed)}</div>`).join("");
  };
  api("/api/changelog").then(d => { data = d; const top = ((d.versions || [])[0] || {}).version; if (top && top !== seen) b.classList.add("new"); }).catch(() => {});
  b.onclick = async e => {
    e.stopPropagation();
    const on = !box.classList.contains("show");
    box.classList.toggle("show", on);
    if (on) { await draw(); const top = ((data && data.versions) || [])[0]; if (top) { try { localStorage.setItem("peeak.leafseen", top.version); } catch (x) {} b.classList.remove("new"); } }
  };
  document.addEventListener("click", e => { if (box.classList.contains("show") && !box.contains(e.target) && e.target !== b) box.classList.remove("show"); });
  addEventListener("keydown", e => { if (e.key === "Escape") box.classList.remove("show"); });
})();
// ---------- Approve & post (Manual upload, ENGINE_PLAN.md section 4) ----------
let POST_REVIEW = "";   // Manly Review's link (Setup ▸ Background), read when Approve & post starts
$("#postbtn").onclick = async () => {
  if (!projName) return;
  const hooks = (typeof P !== "undefined" && P && P.timelines ? (P.order || Object.keys(P.timelines)) : []).filter(t => /^H\d+$/i.test(t));
  POST_REVIEW = await api("/api/engine").then(e => (e.settings || {}).review_url || "").catch(() => "");
  if (!confirm(`Approve & post ${verLabel(projName)}?\n\npeeak. waits while you export ${hooks.join(", ") || "every hook"} in CapCut, one after another (Ctrl+M, any name or folder). Each is named <Notion name>_H1… and filed in the job's folder.`
    + (POST_REVIEW ? " Then run them through Manly Review and fix every Required note before Frame.io." : "")
    + ` Then the folder and your Frame.io project open so you can drag them in.`)) return;
  const r = await api("/api/post", { project: projName }).catch(e => ({ error: e.message }));
  if (r.error) return toast("Approve & post: " + r.error, 5000);
  pollJobs();
};
// ---------- Batch export (user, 2026-11-23: "Batch export first"; bulk uploads before December) ----------
// Pick the finished jobs (and their hooks), then export them in CapCut one job after another; peeak. names and files every
// hook as <Notion name>_H1…, then opens your Frame.io project once. Uploaded per job (or all) marks the posted dates.
const BX = { cands: [], pick: {}, timer: null, last: null };
const bxIsAI = c => /(^|[^A-Za-z])AI([^A-Za-z]|$)/.test(c.title || "");
async function openBatch() {
  const sh = $("#batch"), box = sh.querySelector(".box");
  box.innerHTML = `<h3>⤓ Batch export<span class="grow"></span><button class="btn" data-bx="close">✕</button></h3><div class="muted">Finding the jobs that are ready…</div>`;
  sh.classList.add("show");
  box.querySelector('[data-bx="close"]').onclick = () => sh.classList.remove("show");
  const r = await api("/api/batch/candidates").catch(e => ({ error: e.message }));
  if (r.error) { box.querySelector(".muted").textContent = "Couldn't list them: " + r.error; return; }
  if (r.running && r.running.state === "running") { sh.classList.remove("show"); return pollBatch(); }
  BX.cands = r.jobs || []; BX.pick = {};
  for (const c of BX.cands) BX.pick[c.project] = bxIsAI(c) ? [] : [...c.go];   // AI jobs start unticked
  drawBatchPick();
}
function drawBatchPick() {
  const sh = $("#batch"), box = sh.querySelector(".box");
  const others = (PROJECTS || []).filter(p => !BX.cands.some(c => c.project === p.name) && (p.timelines || []).some(t => /^H\d+$/i.test(t)));
  const rows = BX.cands.map((c, i) => {
    const on = BX.pick[c.project] || [], hooks = (PROJECTS.find(p => p.name === c.project) || {}).timelines?.filter(t => /^H\d+$/i.test(t)) || c.hooks;
    return `<div class="bxrow${on.length ? "" : " off"}" data-i="${i}"><input type="checkbox" ${on.length ? "checked" : ""} data-bx="job" style="margin-top:3px">
      <div class="bxt"><b title="${esc(c.title)}">${esc(c.code)} · ${esc(c.title)}</b>
      <small>${esc(verLabel(c.project))} · ${esc(c.why)}${c.subset ? " · only the hooks the fix touched" : ""}${bxIsAI(c) ? " · AI job" : ""}${c.posted_before ? " · posted before (this goes up as a new version)" : ""}</small>
      <div class="bxhooks">${hooks.map(h => `<span class="bxhook${on.includes(h) ? " on" : ""}" data-h="${esc(h)}" title="Tick the hooks that go up">${esc(h)}</span>`).join("")}</div></div></div>`;
  }).join("");
  const n = Object.values(BX.pick).filter(a => a.length).length, hk = Object.values(BX.pick).reduce((s, a) => s + a.length, 0);
  box.innerHTML = `<h3>⤓ Batch export<span class="grow"></span><button class="btn" data-bx="close">✕</button></h3>
    <div class="muted" style="font-size:calc(12.5px * var(--ts))">Jobs being worked on or in revision that have a peeak. project. peeak. takes them one at a time: you open each project in CapCut and export its hooks (Ctrl+M, any name or folder); peeak. names and files every one as &lt;Notion name&gt;_H1…, then opens your Frame.io project once. Nothing is uploaded for you, and Notion isn't touched.</div>
    ${rows || `<div class="bxrow off"><div class="bxt"><b>No jobs are waiting to be posted</b><small>Jobs show here while they're being worked on or in revision and have a peeak. project. You can still add one below.</small></div></div>`}
    ${others.length ? `<div class="bxfoot"><select data-bx="add" style="flex:1;min-width:0"><option value="">+ Add another project…</option>${others.map(p => `<option value="${esc(p.name)}">${esc(p.name)}</option>`).join("")}</select></div>` : ""}
    <div class="bxfoot"><span class="muted grow">${n ? `${n} job${n === 1 ? "" : "s"}, ${hk} video${hk === 1 ? "" : "s"}` : "Nothing picked"}</span><button class="btn" data-bx="close">Cancel</button><button class="btn primary" data-bx="go" ${n ? "" : "disabled"}>Start the batch</button></div>`;
  box.querySelectorAll('[data-bx="close"]').forEach(b => b.onclick = () => sh.classList.remove("show"));
  box.querySelectorAll(".bxrow[data-i]").forEach(row => {
    const c = BX.cands[+row.dataset.i];
    row.querySelector('[data-bx="job"]').onchange = e => { BX.pick[c.project] = e.target.checked ? [...c.go] : []; drawBatchPick(); };
    row.querySelectorAll(".bxhook").forEach(h => h.onclick = () => {
      const a = BX.pick[c.project] || [], k = h.dataset.h;
      BX.pick[c.project] = a.includes(k) ? a.filter(x => x !== k) : [...a, k].sort((x, y) => +x.slice(1) - +y.slice(1)); drawBatchPick(); });
  });
  const add = box.querySelector('[data-bx="add"]');
  if (add) add.onchange = () => { const p = PROJECTS.find(x => x.name === add.value); if (!p) return;
    const hooks = p.timelines.filter(t => /^H\d+$/i.test(t));
    BX.cands.push({ project: p.name, code: (/[A-Z]{1,3}-\d{2,4}/.exec(p.name) || [p.name])[0], title: p.name, why: "added by you", go: hooks, hooks, subset: false });
    BX.pick[p.name] = [...hooks]; drawBatchPick(); };
  const go = box.querySelector('[data-bx="go"]');
  if (go) go.onclick = async () => {
    const items = BX.cands.filter(c => (BX.pick[c.project] || []).length).map(c => ({ project: c.project, timelines: BX.pick[c.project] }));
    go.disabled = true; go.textContent = "Starting…";
    const r = await api("/api/batch", { items }).catch(e => ({ error: e.message }));
    if (r.error) { go.disabled = false; go.textContent = "Start the batch"; return toast("Batch export: " + r.error, 5000); }
    sh.classList.remove("show"); UI.batchSeen = ""; saveUI(); pollBatch();
  };
}
async function pollBatch() {
  clearTimeout(BX.timer);
  let r; try { r = await api("/api/jobs"); } catch (e) { clearTimeout(BX.timer); BX.timer = setTimeout(pollBatch, 4000); return; }
  BX.last = r.batch; drawBatch(r.batch);
  clearTimeout(BX.timer);
  if (r.batch && r.batch.state === "running") BX.timer = setTimeout(pollBatch, 2000);
}
function drawBatch(j) {
  const el = $("#hbatch"); if (!el) return;
  if (!j || (UI.batchSeen && UI.batchSeen === j.started)) { el.innerHTML = ""; return; }
  const run = j.state === "running", items = j.items || [];
  const inCap = run ? ([...(j.log || [])].reverse().map(l => (/IN CAPCUT:\s*(.*)$/.exec(l) || [])[1]).find(Boolean) || "") : "";
  const ST = { waiting: ["Waiting", ""], running: ["Exporting…", "run"], done: ["✓ Filed", "ok"], part: ["Partly filed", "bad"], skipped: ["Skipped", ""], failed: ["✗ Didn't finish", "bad"] };
  const rows = items.map((it, i) => {
    const [lab, cls] = ST[it.state] || [it.state, ""], filed = Object.keys(it.filed || {});
    return `<div class="bxrow${it.state === "skipped" ? " off" : ""}"><div class="bxt"><b title="${esc(it.title)}">${esc(it.code)} · ${esc(it.title)}</b>
      <small>${it.error ? esc(it.error) : esc(verLabel(it.project))}</small>
      <div class="bxhooks">${it.timelines.map(h => `<span class="bxhook${filed.includes(h) ? " filed" : ""}">${esc(h)}</span>`).join("")}</div></div>
      <div class="bxacts" style="flex-direction:column;align-items:flex-end"><span class="bxst ${cls}">${it.uploaded ? "✓ Uploaded" : lab}</span>
      ${!run && filed.length ? `<div class="bxacts"><button class="btn" data-bxf="${i}">Open folder</button>${it.uploaded ? "" : `<button class="btn primary" data-bxu="${i}">Uploaded</button>`}</div>` : ""}</div></div>`;
  }).join("");
  const left = items.filter(it => Object.keys(it.filed || {}).length && !it.uploaded).length;
  el.innerHTML = `<div class="hrow" style="margin:0"><b>⤓ Batch export${run ? ` · job ${(j.at || 0) + 1} of ${items.length}` : ""}</b><span class="grow"></span>
      ${run ? `<button class="btn" data-bx="skip" title="Stop waiting for this job's exports and go on to the next one">Skip this job</button><button class="btn" data-bx="stop">Stop</button>`
            : `${left > 1 ? `<button class="btn primary" data-bx="upall">Uploaded all (${left})</button>` : ""}<button class="btn" data-bx="hide">Done</button>`}</div>
    <div class="muted" style="font-size:calc(12px * var(--ts));margin-top:4px">${esc(j.stage || "")}</div>
    ${inCap ? `<div class="expin"><b>In CapCut:</b> ${esc(inCap)}</div>` : ""}${rows}`;
  el.querySelectorAll('[data-bx="skip"],[data-bx="stop"]').forEach(b => b.onclick = async () => {
    b.disabled = true; await api("/api/batch/" + b.dataset.bx, {}).catch(e => toast(e.message, 4000)); pollBatch(); });
  const hide = el.querySelector('[data-bx="hide"]'); if (hide) hide.onclick = () => { UI.batchSeen = j.started; saveUI(); drawBatch(j); };
  el.querySelectorAll("[data-bxf]").forEach(b => b.onclick = () => api("/api/batch/folder", { i: +b.dataset.bxf }).catch(e => toast(e.message, 4000)));
  const mark = async i => {
    const r = await api("/api/batch/uploaded", i == null ? {} : { i }).catch(e => ({ error: e.message }));
    if (r.error) return toast("Couldn't save it: " + r.error, 4000);
    pollBatch(); showBatchReminder(r.marked || []);
  };
  el.querySelectorAll("[data-bxu]").forEach(b => b.onclick = () => mark(+b.dataset.bxu));
  const all = el.querySelector('[data-bx="upall"]'); if (all) all.onclick = () => mark(null);
}
function showBatchReminder(marked) {   // peeak. never writes to Notion: one reminder for the jobs just marked
  if (!marked.length) return;
  if (marked.length === 1) return showStatusReminder(marked[0].title, marked[0].notion);
  const el = document.createElement("div");
  el.className = "statusrem";
  el.innerHTML = `<b>Posted ✓ Now set Status to <u>In Review</u> in Notion for these ${marked.length} jobs</b>
    <div class="muted" style="margin:6px 0 8px">peeak. doesn't change Notion itself.</div>
    ${marked.map((m, i) => `<div class="row" style="margin-top:4px"><span class="grow" style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(m.code)}</span>${m.notion ? `<button class="btn" data-n="${i}">Open in Notion</button>` : '<span class="muted">not in history yet</span>'}</div>`).join("")}
    <div class="row" style="margin-top:10px"><span class="grow"></span><button class="btn primary" data-a="close">Done</button></div>`;
  document.body.appendChild(el);
  el.querySelector('[data-a="close"]').onclick = () => el.remove();
  el.querySelectorAll("[data-n]").forEach(b => b.onclick = () => api("/api/open_url", { url: marked[+b.dataset.n].notion }).catch(e => toast(e.message, 4000)));
}
$("#hbatchbtn").onclick = openBatch;
pollBatch();
// ---------- the morning summary (overnight builds, 2026-11-23): what the night did, until Got it ----------
function drawNight(n) {
  const el = $("#hnight"); if (!el) return;
  if ($("#hctl")) { el.innerHTML = ""; return; }   // the morning summary lives in Control now (one control place, 2026-11-23)
  const s = n && n.summary;
  if (!s || !s.rows || !s.rows.length || n.seen === s.night) { el.innerHTML = ""; return; }
  const icon = x => x.state === "built" || x.state === "fixed" ? "✓" : x.state === "running" ? "…" : x.state === "paused" ? "⏸" : "❗";
  el.innerHTML = `<div class="hrow" style="margin:0"><b>☀️ While you slept: ${s.built} ready to view${s.needs_you ? `, ${s.needs_you} need${s.needs_you === 1 ? "s" : ""} you` : ""}${s.running ? `, ${s.running} still running` : ""}</b><span class="grow"></span><button class="btn" data-n="seen">Got it</button></div>
    ${s.rows.map((x, i) => `<div class="nrow"><span style="width:16px;text-align:center">${icon(x)}</span><span class="grow"><b>${esc(x.code)}</b> ${x.kind === "revision" ? "revision" : "build"}: ${esc(x.state)}${x.why ? ` <small>· ${esc(x.why)}</small>` : ""}${x.decided ? ` <small>· ${x.decided} decided for you</small>` : ""}</span>
      ${x.project && PROJECTS.some(p => p.name === x.project) ? `<button class="btn" data-nv="${i}">View</button>` : ""}</div>`).join("")}`;
  el.querySelector('[data-n="seen"]').onclick = async () => { el.innerHTML = ""; await api("/api/engine/night/seen", {}).catch(() => {}); };
  el.querySelectorAll("[data-nv]").forEach(b => b.onclick = () => { const p = s.rows[+b.dataset.nv].project; showHome(false); openProject(p); });
}
(function nightLoop() { api("/api/engine").then(e => drawNight(e.night)).catch(() => {}); setTimeout(nightLoop, 60000); })();
function showStatusReminder(project, notionUrl) {   // peeak. never writes to Notion: the user sets Status (user, 2026-11-22)
  const el = document.createElement("div");
  el.className = "statusrem";
  el.innerHTML = `<b>Posted ✓ Now set Status to <u>In Review</u> in Notion</b><div class="muted" style="margin:6px 0 10px">${esc(verLabel(project))}: peeak. doesn't change Notion itself.</div>
    <div class="row">${notionUrl ? '<button class="btn primary" data-a="open">Open the Notion page</button>' : '<span class="muted">This job isn\'t in peeak.\'s history yet: open it from the Jobs tab.</span>'}<button class="btn" data-a="close">Done</button></div>`;
  document.body.appendChild(el);
  el.querySelector('[data-a="close"]').onclick = () => el.remove();
  const o = el.querySelector('[data-a="open"]');
  if (o) o.onclick = () => { api("/api/open_url", { url: notionUrl }).catch(e => toast(e.message, 4000)); };
}
$("#exportbtn").onclick = async () => {
  if (!P || !tl) return;
  const b = $("#exportbtn"), was = b.textContent;
  b.textContent = "⤓ Checking…";
  let plan;
  try { plan = await api(`/api/export/plan?name=${encodeURIComponent(projName)}&timeline=${encodeURIComponent(tl)}`); }
  catch (e) { plan = { ok: false, error: e.message }; }
  b.textContent = was;
  if (!plan || plan.ok === false) return toast("Export can't start: " + ((plan && plan.error) || "no plan"), 7000);
  const opts = plan.options || {}, keys = Object.keys(opts).sort((a, b) => (a === plan.default ? -1 : b === plan.default ? 1 : 0));
  const timeline = tl;
  // a calm confirm (user, 2026-11-20: "not as cluttered"): the file name, its folder, the naming switch, one line of advice
  const split = p => { const n = p.split(/[\\/]/).pop(); return [n, p.slice(0, Math.max(0, p.length - n.length - 1))]; };
  let style = keys[0];
  ask(`Export ${timeline}`,
    `<div class="expask">
       <div class="muted">${esc(projName)} · ${esc(timeline)}</div>
       <div class="expname" id="expname"></div>
       <div class="expfolder muted" id="expfolder"></div>
       <div id="expwarn" class="expwarn"></div>
       ${keys.length > 1 ? `<div class="expnaming">${keys.map(k => `<button class="btn${k === style ? " on" : ""}" data-style="${k}" title="${esc(opts[k].label)}">${k === "yours" ? "CapCut name" : "Notion name"}</button>`).join("")}</div>` : ""}
       <div class="muted expnote">Then export ${esc(timeline)} in CapCut yourself, with any name and folder. peeak. finds the video, checks it and files it here under this name.</div>
     </div>`,
    "Export",
    async () => {
      try { await api("/api/export", { project: projName, timeline, style, replace: !!(opts[style] && opts[style].exists) }); }
      catch (e) { return toast("Export didn't start: " + e.message, 6000); }
      pollJobs();
    });
  const show = () => {
    const [n, f] = split(opts[style].path);
    $("#expname").textContent = n; $("#expfolder").textContent = f; $("#expfolder").title = f;
    $("#expwarn").textContent = opts[style].exists ? "A file with this name is already there: exporting replaces it." : "";
    document.querySelectorAll(".expnaming [data-style]").forEach(b => b.classList.toggle("on", b.dataset.style === style));
  };
  document.querySelectorAll(".expnaming [data-style]").forEach(b => b.onclick = () => { style = b.dataset.style; show(); });
  show();
};
// one-click fixes for the machine check's warnings (user, 2026-11-20: "an auto fix for all the machine check WARN tabs in
// the timeline, just one click and it fixes itself, removing the need to manually send it to the editor")
let WF = null, WFfor = null;
async function loadWF(force) {
  if (!P || (!force && WFfor === projName)) return;
  WFfor = projName; WF = { loading: true, items: [] };
  try { WF = await api("/api/warnfix/list?name=" + encodeURIComponent(projName)); } catch (e) { WF = { ok: false, items: [], error: e.message }; }
  if (listMode === "review") drawList();
}
const wfItem = key => WF && WF.items ? WF.items.find(i => i.key === key) : null;
async function runWarnfix(keys) {
  if (!keys.length) return;
  let cc = { open: false };
  try { cc = await api("/api/capcut"); } catch (e) {}
  const n = keys.length;
  ask(`Fix ${n} machine warning${n > 1 ? "s" : ""}?`,
    `<div>Fixes <b>${esc(verLabel(projName))}</b> in place (one project per job, no new version), checks it (the machine gate, and a before / after check that nothing else changed), then renders its previews.</div>
     ${cc.open ? '<div style="color:var(--danger);margin-top:6px">CapCut is open: save and close it first, or the fix stops.</div>' : ""}
     ${(() => { const per = {}; keys.filter(k => /^gate\|jitter\|/.test(k)).forEach(k => { const t = k.split("|")[2]; per[t] = (per[t] || 0) + 1; }); const most = Math.max(0, ...Object.values(per));
        return most ? `<div style="margin-top:6px">Jitter fixes bring the skipped frames back on the picture and the voice together, so the timeline gets a little longer: up to ${most} join${most > 1 ? "s" : ""} per timeline, up to 3 frames each (about ${(most * 3 / 30).toFixed(1)} s at most).</div>` : ""; })()}
     <div class="muted" style="margin-top:6px">A fix on one marker also fixes the same moment on the other timelines.</div>
     <div class="path">${keys.slice(0, 8).map(k => esc((wfItem(k) || {}).plan || k)).join("<br>")}${n > 8 ? `<br>… and ${n - 8} more` : ""}</div>`,
    "Fix",
    async () => {
      try { await api("/api/warnfix", { project: projName, keys }); } catch (e) { return toast("The fix didn't start: " + e.message, 6000); }
      pollJobs();
    });
}
function openProject(name) { if (!PROJECTS.some(p => p.name === name)) return; $("#proj").value = name; tl = null; selMk = selNote = null; selClip = null; loadProject(name); }
async function beforeAfter(n) {   // the moment of a fixed note, before and after, side by side
  if (!n) return;
  const code = codeOf(projName), me = verNum(projName);
  let other = null, labels = null;
  if (n.fixed_in && PROJECTS.some(p => p.name === n.fixed_in)) { other = n.fixed_in; labels = { a: "before · " + verLabel(projName), b: "after · " + verLabel(other) }; }
  else if (P.prev && P.prev.timelines && P.prev.timelines[n.timeline]) { other = P.prev.name; labels = { a: "after · now", b: "before · " + shortTime(P.prev.timelines[n.timeline]) }; }
  else {
    const newer = PROJECTS.filter(p => code && codeOf(p.name) === code && verNum(p.name) > me).sort((x, y) => verNum(x.name) - verNum(y.name))[0];
    if (newer) { other = newer.name; labels = { a: "before · " + verLabel(projName), b: "after · " + verLabel(other) }; }
  }
  if (!other) return toast("No earlier render of this moment is kept yet. From the next fix on, the player keeps one to compare.", 5000);
  try { PB = await api("/api/project?name=" + encodeURIComponent(other)); } catch (e) { return toast("Couldn't open the other render: " + e.message, 4000); }
  cmpName = other; cmpLabels = labels;
  if (![...$("#cmp").options].some(o => o.value === other)) { const o = document.createElement("option"); o.value = other; o.textContent = other.endsWith("/prev") ? "Previous render" : "Version " + verLabel(other); $("#cmp").appendChild(o); }
  $("#cmp").value = other; $("#cmpmode").value = "side";
  selNote = n.id; selMk = null;
  if (n.timeline !== tl) { setTimeline(n.timeline); v.addEventListener("loadedmetadata", () => setTimeout(() => { v.pause(); seekFrame(n.frame); }, 80), { once: true }); }
  else { await setupCompare(); v.pause(); seekFrame(n.frame); }
  drawList();
}
function ntlSelect() {
  const order = P.order || Object.keys(P.timelines);
  if (noteTl !== "all" && !order.includes(noteTl)) noteTl = "all";
  return `<select id="ntl" title="Show the notes of one timeline">${["all", ...order].map(t => `<option value="${esc(t)}" ${noteTl === t ? "selected" : ""}>${t === "all" ? "All timelines" : esc(t)}</option>`).join("")}</select>`;
}
// History (user 2026-11-27: "show the history of the revisions sent by the user based on earliest and latest revisions ...
// so that we can trace back what we wanted to change"): every note on this job, every version (archived too), from
// GET /api/notes/history; yours by default (not Frame.io or review markers), earliest first. A note on the open version
// jumps to its frame.
const HIST = { proj: null, rows: [], at: 0, who: "you", newest: false, busy: false };
const histYours = n => !n.source && !String(n.text || "").startsWith("[");
async function drawNoteHistory() {   // (not drawHistory: the start screen's Job history tab has that name)
  if ((HIST.proj !== projName || Date.now() - HIST.at > 20000) && !HIST.busy) {
    HIST.busy = true;
    try { const r = await api("/api/notes/history?project=" + encodeURIComponent(projName)); HIST.rows = r.notes || []; } catch (e) { HIST.rows = []; }
    HIST.proj = projName; HIST.at = Date.now(); HIST.busy = false;
    if (listMode !== "history") return;
  }
  const mine = HIST.rows.filter(n => HIST.who === "all" || histYours(n)), rows = HIST.newest ? mine.slice().reverse() : mine;
  const span = mine.length ? `${esc(shortTime(mine[0].created || ""))} → ${esc(shortTime(mine[mine.length - 1].created || ""))}` : "";
  $("#list").innerHTML = (rows.length ? `<div class="muted" style="padding:6px 10px">${rows.length} note${rows.length > 1 ? "s" : ""} on this job · ${span}</div>` : "")
    + rows.map(n => `<div class="note hist ${n.status === "done" ? "done" : ""}" data-p="${esc(n.project)}" data-tl="${esc(n.timeline || "")}" data-f="${+n.frame || 0}"><div class="nmain">
        <div class="top"><span class="t">${esc(shortTime(n.created || ""))}</span><span class="pill">${esc(verLabel(n.project))}${n.archived ? " · old" : ""}</span>
          <span class="pill">${esc(n.timeline || "")}</span><span class="t">${esc(n.tc || "")}${n.end_tc ? " → " + esc(n.end_tc) : ""}</span>
          <span class="grow"></span><span class="pill ${esc(n.status in STATUS ? n.status : "open")}">${esc(STATUS[n.status] || n.status || "open")}</span></div>
        <div class="body">${esc(n.text || "")}</div>
        ${n.reply ? `<div class="thread"><span class="who">Claude${n.status_at ? " · " + esc(shortTime(n.status_at)) : ""}</span>${esc(n.reply)}</div>` : ""}
      </div></div>`).join("")
    || `<div class="muted" style="padding:12px">${HIST.busy ? "Reading the notes…" : `No ${HIST.who === "you" ? "notes from you" : "notes"} on this job yet.`}</div>`;
  $("#list").querySelectorAll(".note.hist").forEach(e => e.onclick = () => {
    if (e.dataset.p !== projName || !P.timelines[e.dataset.tl]) return toast(`That note is on ${verLabel(e.dataset.p)}, not the version open now`, 2500);
    goTo(e.dataset.tl, +e.dataset.f);
  });
}
function drawNotes() {   // the notes as comment cards: the frame, where it is, status, Claude's reply, actions
  editing = false;
  const list = P.notes.filter(n => (noteFilter === "all" || (noteFilter === "done" ? n.status === "done" : n.status !== "done")) && (noteTl === "all" || n.timeline === noteTl))
    .sort((a, b) => (a.timeline === tl ? 0 : 1) - (b.timeline === tl ? 0 : 1) || a.timeline.localeCompare(b.timeline) || a.frame - b.frame);
  for (const t of new Set(list.map(n => n.timeline))) {
    const tt = P.timelines[t];
    if (tt && !sprOf(projName, t, tt.rendered)) loadSprite(projName, t, tt.rendered).then(s => { if (s && s.img && listMode === "notes" && !editing) drawNotes(); });
  }
  $("#list").innerHTML = list.map(n => {
    const tt = P.timelines[n.timeline], s = tt ? sprOf(projName, n.timeline, tt.rendered) : null;
    const thumb = `<div class="nthumb" ${s ? `style="${thumbCss(s, thumbIndex(s, n.frame, tt.fps), 54, 96)}"` : ""}></div>`;
    const st = n.status in STATUS ? n.status : "open";
    const prog = (n.status === "working" || n.status === "queued") && n.progress ? `<div class="prog">⚡ Step ${n.progress.step} of ${n.progress.of}: ${esc(n.progress.text)}</div>` : "";
    const who = `Claude${n.status_at ? " · " + esc(shortTime(n.status_at)) : ""}${n.fixed_in ? " · fixed in " + esc(verLabel(n.fixed_in)) : ""}`;
    return `<div class="note ${n.status === "done" ? "done" : ""} ${selNote === n.id ? "sel" : ""}" data-id="${esc(String(n.id))}">
      <div class="ncard">${thumb}<div class="nmain">
        <div class="top"><span class="t">${esc(n.tc)}${n.end_tc ? " → " + esc(n.end_tc) : ""}</span><span class="pill">${esc(n.timeline)}</span>
          ${n.clip ? `<span class="pill">${esc(n.clip.track_name)} ${esc(n.clip.index)}</span>` : ""}${n.scope === "all" ? '<span class="pill">all timelines</span>' : ""}${n.drawing ? '<span class="pill">✎</span>' : ""}${n.source ? '<span class="pill">from review</span>' : ""}
          <span class="grow"></span><span class="pill ${esc(st)}">${esc(STATUS[n.status] || n.status)}</span></div>
        <div class="body">${esc(n.text)}</div>
        <div class="edit" style="display:none"><textarea>${esc(n.text)}</textarea><div class="row"><button class="btn primary" data-a="esave">Save</button><button class="btn" data-a="ecancel">Cancel</button></div></div>
        ${prog}${n.reply ? `<div class="thread"><span class="who">${who}</span>${esc(n.reply)}</div>` : ""}
        <div class="acts">${n.status === "done" ? '<button class="btn" data-a="ba">⇆ Before / after</button>' : ""}<button class="btn" data-a="status">${n.status === "done" ? "Reopen" : "Mark done"}</button><button class="btn" data-a="edit">Edit</button><button class="btn" data-a="del">Delete</button>
          <span class="delask">Delete it? <button class="btn" data-a="dyes" style="border-color:var(--danger);color:var(--danger)">Delete</button> <button class="btn" data-a="dno">Keep</button></span></div>
      </div></div>
    </div>`;
  }).join("") || `<div class="muted" style="padding:12px">No ${noteFilter === "all" ? "" : noteFilter + " "}notes${noteTl !== "all" ? " on " + esc(noteTl) : ""}.</div>`;
  document.querySelectorAll(".note").forEach(e => e.onclick = async ev => {
    const n = P.notes.find(x => x.id === e.dataset.id), a = ev.target.dataset.a;
    if (!n) return;
    if (a === "status") { await api("/api/notes/update", { project: projName, id: n.id, status: n.status === "done" ? "open" : "done" }); return refresh(); }
    if (a === "ba") return beforeAfter(n);
    if (a === "edit") { editing = true; e.querySelector(".body").style.display = "none"; e.querySelector(".edit").style.display = "block"; const t = e.querySelector(".edit textarea"); t.focus(); t.setSelectionRange(t.value.length, t.value.length); return; }
    if (a === "ecancel") { editing = false; e.querySelector(".edit").style.display = "none"; e.querySelector(".body").style.display = ""; return; }
    if (a === "esave") { const t = e.querySelector(".edit textarea").value.trim(); editing = false; if (t && t !== n.text) await api("/api/notes/update", { project: projName, id: n.id, text: t }); return refresh(); }
    if (a === "del") { e.querySelector(".delask").style.display = "inline"; return; }
    if (a === "dno") { e.querySelector(".delask").style.display = "none"; return; }
    if (a === "dyes") { await api("/api/notes/update", { project: projName, id: n.id, delete: true }); return refresh(); }
    if (ev.target.closest(".edit") || ev.target.closest(".delask")) return;
    openNote(n);
  });
  document.querySelectorAll(".note .edit textarea").forEach(t => t.addEventListener("keydown", ev => {
    if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); t.closest(".note").querySelector('[data-a="esave"]').click(); }
    if (ev.key === "Escape") t.closest(".note").querySelector('[data-a="ecancel"]').click();
  }));
}
async function saveNote() {
  const text = $("#ntext").value.trim();
  if (!text) return $("#ntext").focus();
  const f = rangeIn ?? curFrame(), c = noteClip(f);
  const clip = c ? { track: c.track, track_name: c.row, index: c.index, of: c.of, a: c.it.a, b: c.it.b, label: c.it.label, src: c.it.src, src_end: c.it.src_end, seg: c.it.seg, volume: c.it.volume, speed: c.it.speed } : null;
  for (const k in clip || {}) if (clip[k] == null) delete clip[k];
  const sv = $("#saved");
  try {
    await api("/api/notes", { project: projName, timeline: tl, frame: f, end_frame: rangeIn != null ? (rangeOut ?? null) : null, text,
      scope: $("#nall").checked ? "all" : "this", drawing: draft, clip });
  } catch (err) {   // the note stays in the box, so Enter again just retries
    sv.textContent = `Not saved: ${err.message || err}. Your note is still in the box; press Enter to try again.`;
    sv.style.display = "block"; clearTimeout(sv._t); sv._t = setTimeout(() => sv.style.display = "none", 9000);
    return;
  }
  $("#ntext").value = ""; rangeIn = rangeOut = null; draft = []; $("#ntext").blur(); if (drawMode) setDraw(false); drawInfo(); document.body.classList.remove("composing");
  await refresh();
  const a = P.autofix || {};
  sv.textContent = !a.on ? "Saved. Add the rest of your notes, then press Send to Claude: they go in one round."
    : a.listening ? "Saved. Auto-send is on: Claude starts a few seconds after your last note; notes you add meanwhile go in the same round."
    : "Saved. Claude isn't listening right now: say \"check my notes\" in the chat.";
  sv.style.display = "block"; clearTimeout(sv._t); sv._t = setTimeout(() => sv.style.display = "none", 9000);
}
$("#nsave").onclick = saveNote;
// the box at the bottom of the side panel (player redesign 2026-11-26): a note or a question for peeak., one at a time,
// remembered on this PC; switching doesn't take the focus (the note box pauses the video when it gets it)
function setCMode(m) {
  const box = $("#cbox"); if (!box) return;
  box.classList.toggle("ask", m === "ask");
  box.querySelectorAll("[data-cm]").forEach(b => { const on = b.dataset.cm === m; b.classList.toggle("on", on); b.setAttribute("aria-selected", String(on)); });
  try { localStorage.setItem("peeak.cmode", m); } catch (e) {}
}
document.querySelectorAll("#cbox [data-cm]").forEach(b => b.onclick = () => setCMode(b.dataset.cm));
setCMode((() => { try { return localStorage.getItem("peeak.cmode") === "ask" ? "ask" : "note"; } catch (e) { return "note"; } })());
$("#ntext").addEventListener("focus", () => v.pause());
$("#ntext").addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); saveNote(); } if (e.key === "Escape") { document.body.classList.remove("composing"); e.target.blur(); } });

async function refresh() {
  const asked = projName;
  const fresh = await api("/api/project?name=" + encodeURIComponent(asked));
  if (projName !== asked || !P) return;   // the user opened another project meanwhile: this answer is the old one's
  const before = lastStatus || {};
  const newlyDone = fresh.notes.filter(n => n.status === "done" && before[n.id] && before[n.id] !== "done");
  for (const n of fresh.notes) if (before[n.id] !== n.status) dlog("state", `note ${n.id} at ${n.tc}: ${before[n.id] || "new"} → ${n.status}${n.progress ? ` (step ${n.progress.step} of ${n.progress.of})` : ""}`);
  for (const id in before) if (!fresh.notes.some(n => n.id === id)) dlog("state", `note ${id} deleted`);
  if (JSON.stringify(fresh.autofix) !== JSON.stringify(P.autofix)) { const a = fresh.autofix || {}; dlog("state", `auto-fix ${a.on ? "on" : "off"} · ${a.listening ? "Claude listening" : "Claude not listening"}${a.busy ? " · busy" : ""}`); }
  lastStatus = Object.fromEntries(fresh.notes.map(n => [n.id, n.status]));
  const prevChanged = JSON.stringify(fresh.prev || null) !== JSON.stringify(P.prev || null);
  P.notes = fresh.notes; P.autofix = fresh.autofix; P.prev = fresh.prev;
  if (fresh.rendered !== lastRendered) {   // a new render on disk: reload it by itself when paused (View ▸ New renders), else the button
    if (UI.autoRender !== false && v.paused) { dlog("state", "new render on disk, reloaded by itself: " + fresh.rendered); reloadRender(); }
    else if ($("#banner").style.display !== "inline-block") { $("#banner").style.display = "inline-block"; dlog("state", "new render on disk: " + fresh.rendered); }
  }
  try { MK = (await api("/api/markers?name=" + encodeURIComponent(projName))).markers || MK; } catch (e) {}
  const list = await api("/api/projects");
  const changed = list.map(p => p.name).join("|") !== PROJECTS.map(p => p.name).join("|");
  PROJECTS = list;
  if (changed) { $("#proj").innerHTML = PROJECTS.map(p => `<option value="${esc(p.name)}"></option>`).join(""); $("#proj").value = projName; }
  [...$("#proj").options].forEach(o => { const p = list.find(x => x.name === o.value); if (p) o.textContent = p.name + (p.open ? ` (${p.open} open)` : ""); });
  if (changed || prevChanged) buildCmp();
  try {   // the player itself changed on disk (an upgrade): offer a reload that keeps this frame
    const b = await api("/api/build");
    if (DBG.build0 == null) DBG.build0 = b.page;
    else if (b.page !== DBG.build0 && $("#updbanner").style.display !== "inline-block") { $("#updbanner").style.display = "inline-block"; dlog("state", "the player page changed on disk: reload to get it"); }
  } catch (e) {}
  if (!(DBG.demoUntil > Date.now())) drawAutofix();
  pollJobs();
  buildIssues(); drawTabs(); drawList(); drawLanes(); drawClipPanel(); update();
  if (newlyDone.length) { toast(`✓ ${newlyDone.length} note${newlyDone.length > 1 ? "s" : ""} fixed`, 4000); }
}
// New renders reload by themselves (user 2026-11-27: "auto refreshes itself" instead of the button), on the same frame:
// while paused and not typing, or the moment you pause a playing video. View ▸ New renders switches it off (UI.autoRender).
const uiBusy = () => editing || document.querySelector(".ask[style*='block']") || document.querySelector(".delask[style*='inline']") || document.activeElement === $("#ntext");
function reloadRender() { const f = curFrame(); loadProject(projName, tl).then(() => v.addEventListener("loadedmetadata", () => seekFrame(f), { once: true })); }
$("#banner").onclick = reloadRender;
v.addEventListener("pause", () => { if (UI.autoRender !== false && $("#banner").style.display === "inline-block" && !uiBusy()) reloadRender(); });
function drawAutoRender() { const b = $("#autorender"); if (!b) return; const on = UI.autoRender !== false; b.textContent = on ? "Auto-refresh: on" : "Auto-refresh: off"; b.classList.toggle("on", on); }
if ($("#autorender")) $("#autorender").onclick = () => { UI.autoRender = UI.autoRender === false; saveUI(); drawAutoRender();
  toast(UI.autoRender ? "New renders reload by themselves, on the same frame" : "New renders wait for the ⟳ button", 2500); };
drawAutoRender();
const pollDelay = () => P && P.notes.some(n => n.status === "working" || n.status === "queued") ? 3000 : 8000;
(function poll() {   // every 8 s, every 3 s while Claude is working on your notes
  setTimeout(async () => {
    const busyUi = uiBusy();
    if (projName && !busyUi) { try { await refresh(); } catch (e) {} }
    poll();
  }, pollDelay());
})();
