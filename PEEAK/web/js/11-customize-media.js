// ---------- Customization (user, 2026-11-21: "make a settings in the menu ui called customization and add those [one card or
// a card per job] and the color palette change option too ... these are the first few customization options we have") ----------
const CUSTOM_SW = ["--bg", "--panel2", "--text", "--accent", "--open", "--done"];
function drawCustom() {
  const b = $("#hcustombox"), lay = UI.potLayout === "cards" ? "cards" : "stove", potOn = UI.pot !== false;
  const sty = PAL.style || "classic";
  b.innerHTML = `<h3>Style</h3>
    <div class="muted" style="font-size:13px">How the panels look, over any palette below. The video and the timeline always stay solid.</div>
    <div class="clay">${[["classic", "Classic", "clean, solid panels"], ["glass", "🫧 Glass", "frosted panels over a soft glow from your palette"], ["material", "🎨 Material You", "tones from your palette's accent, rounder, pill buttons"]].map(([k, n, s]) =>
      `<button class="clo${sty === k ? " cur" : ""}" data-sty="${k}"><b>${n}</b><small>${s}</small></button>`).join("")}</div>
    ${sty === "glass" ? `<label class="ctog"><input type="checkbox" id="clite"${PAL.lite ? " checked" : ""}>Reduce effects <span>no blur or moving glow (lighter on older PCs)</span></label>` : ""}
    <h3 style="margin-top:22px">Colour palette</h3>
    <div class="muted" style="font-size:13px">The whole app follows it. Hover one to preview it, click to keep it (also ☰ Tools ▸ Palette, or P).</div>
    <div class="cpal">${PALETTES.map(p => { const sw = p.id === "custom" ? Object.entries(customVars(PAL.custom)).map(([k, x]) => `${k}:${x}`).join(";") : "";
      return `<button class="cpi${p.id === PAL.id ? " cur" : ""}" data-p="${p.id}"><span class="sw" data-pal="${p.id}" style="${sw}">${CUSTOM_SW.map(t => `<i style="background:var(${t})"></i>`).join("")}</span><b>${esc(p.name)}</b><small>${esc(p.sub)}</small></button>`; }).join("")}</div>
    <div class="cpcustom${PAL.id === "custom" ? " show" : ""}"><label>Accent <input type="color" id="cacc" value="${PAL.custom.accent}"></label><label>Background <input type="color" id="cbg" value="${PAL.custom.bg}"></label></div>
    <label class="ctog"><input type="checkbox" id="ccalm"${PAL.calm !== false ? " checked" : ""}>Calm style <span>quieter buttons, softer contrast (not with High contrast)</span></label>
    <h3 style="margin-top:22px">The cooking pot</h3>
    <div class="muted" style="font-size:13px">While Claude works on something (your notes, a new job, an export), a pot boils in the bottom-right corner: a light boil up to 50%, a rattling lid up to 75%, boiling over up to 100%. When it's done it settles, with the ping. Click it to open that version.</div>
    <label class="ctog"><input type="checkbox" id="cpot"${potOn ? " checked" : ""}>Show the pot</label>
    <div class="muted" style="font-size:12.5px;margin-top:14px">What cooks in the corner:</div>
    <div class="clay${potOn ? "" : " off"}">
      ${[["pot", "The pot", "boils, rattles, boils over"], ["gauge", "RPM gauge", "revs up into the red"], ["anvil", "Hammer & anvil", "heats up, then sparks fly"]].map(([k, n, s]) =>
        `<button class="clo${(UI.potArt || "pot") === k ? " cur" : ""}" data-art="${k}"><b>${n}</b><small>${s}</small></button>`).join("")}
    </div>
    <div class="muted" style="font-size:12.5px;margin-top:14px">When several jobs run at once:</div>
    <div class="clay${potOn ? "" : " off"}">
      <button class="clo${lay === "stove" ? " cur" : ""}" data-cl="stove"><span class="cmini"><i></i><i></i><i></i></span><b>One card</b><small>a pot for each job, side by side on one stove</small></button>
      <button class="clo${lay === "cards" ? " cur" : ""}" data-cl="cards"><span class="cmini cards"><span><i></i><em></em></span><span><i></i><em></em></span><span><i></i><em></em></span></span><b>A card per job</b><small>a small card each, stacked</small></button>
    </div>
    <div class="row" style="margin-top:12px"><button class="btn" id="ctry"${potOn ? "" : " disabled"}>Try it: 3 sample jobs</button><span class="muted" style="font-size:12px">Nothing real runs; they finish within a minute.</span></div>
    <h3 style="margin-top:22px">Updates</h3>
    <div id="cupd" class="cupd muted" style="font-size:13px">Looking…</div>`;
  drawUpdates();
  const list = b.querySelector(".cpal");
  b.querySelectorAll(".cpi").forEach(e => { e.onmouseenter = () => showPal(e.dataset.p); e.onclick = () => { keepPal(e.dataset.p); drawCustom(); }; });
  list.onmouseleave = () => showPal(PAL.id);
  b.querySelectorAll(".cpcustom input").forEach(inp => inp.oninput = () => {
    PAL.custom[inp.id === "cacc" ? "accent" : "bg"] = inp.value; PAL.id = "custom"; savePal(); showPal("custom");
    const s = b.querySelector('.cpi[data-p="custom"] .sw'), cv0 = customVars(PAL.custom); for (const k in cv0) s.style.setProperty(k, cv0[k]);
  });
  $("#ccalm").onchange = e => setCalm(e.target.checked);
  b.querySelectorAll("[data-sty]").forEach(e => { e.onmouseenter = () => { document.documentElement.setAttribute("data-style", e.dataset.sty); }; e.onmouseleave = () => showPal(PAL.id);
    e.onclick = () => { PAL.style = e.dataset.sty; savePal(); showPal(PAL.id); drawCustom(); toast({ classic: "Style: Classic", glass: "Style: Glass 🫧", material: "Style: Material You 🎨" }[PAL.style], 1600); }; });
  if ($("#clite")) $("#clite").onchange = e => { PAL.lite = e.target.checked; savePal(); showPal(PAL.id); };
  $("#cpot").onchange = e => { UI.pot = e.target.checked; saveUI(); CK.relayout(); drawCustom(); toast(UI.pot ? "The pot shows while Claude works" : "The pot stays hidden", 1800); };
  b.querySelectorAll("[data-cl]").forEach(e => e.onclick = () => { UI.potLayout = e.dataset.cl; saveUI(); CK.relayout(); drawCustom();
    toast(UI.potLayout === "cards" ? "Several jobs: a card per job" : "Several jobs: one card, a pot per job", 1800); });
  b.querySelectorAll("[data-art]").forEach(e => e.onclick = () => { UI.potArt = e.dataset.art; saveUI(); CK.relayout(); drawCustom();
    toast(`The corner shows ${{ pot: "the pot", gauge: "the RPM gauge", anvil: "the hammer & anvil" }[UI.potArt]}`, 1800); });
  $("#ctry").onclick = () => { CK.sample(); toast("Three sample jobs are cooking in the corner", 2200); };
}
// 1.0.6 updates (user, 2026-11-21: "when an update comes, peeak. will notify the user ... and let peeak. auto update itself"):
// the kit's private GitHub releases, read with the friend's own GitHub sign-in (GitHub CLI); nothing is typed into peeak.
async function drawUpdates(act, extra) {
  const box = $("#cupd");
  if (!box) return;
  let u;
  try { u = act ? await api("/api/update", Object.assign({ action: act }, extra || {})) : await api("/api/update"); }
  catch (e) { box.textContent = "Updates: " + e.message; return; }
  if (act === "install" && u && u.ok) { box.innerHTML = `<b>Updating to ${esc(u.version)}…</b> peeak. closes, installs it and opens again in about a minute.`; return; }
  const lt = u.latest || {}, btn = (a, t, p) => `<button class="btn${p ? " primary" : ""}" data-u="${a}">${t}</button>`;
  const head = `This copy: <b>${esc(u.current)}</b>${u.installed ? "" : " (runs from source)"}` + (u.checked ? ` · checked ${esc(String(u.checked).slice(5, 16))}` : "");
  let line = "", acts = [];
  const st = u.state || "";
  if (st === "no_gh") { line = "To get updates, peeak. reads the kit's private releases with your own GitHub sign-in. First get GitHub's sign-in tool (GitHub CLI):"; acts = [btn("get_gh", "Get GitHub CLI", 1), btn("check", "Check now")]; }
  else if (st === "sign_in") { line = "Sign in to GitHub once (in your browser), so peeak. can see the kit's releases. A window opens: follow it, then Check now."; acts = [btn("sign_in", "Sign in to GitHub", 1), btn("check", "Check now")]; }
  else if (st === "no_access") { line = esc(u.message); acts = [btn("check", "Check now")]; }
  else if (u.available && st === "ready") { line = `<b>peeak. ${esc(lt.version)} is downloaded</b>. It installs the next time peeak. starts.`; acts = u.installed ? [btn("install", "Restart and update", 1), btn("check", "Check now")] : [btn("check", "Check now")]; }
  else if (u.available) { line = `<b>peeak. ${esc(lt.version)} is available</b>${lt.title ? ": " + esc(lt.title) : ""}.`; acts = u.installed ? [btn("download", u.auto ? "Download now" : "Download", 1), btn("check", "Check now")] : [btn("check", "Check now")]; if (!u.installed) line += " This copy runs from source, so it doesn't install updates."; }
  else if (st === "downloading") { line = "Downloading the update…"; acts = [btn("check", "Check now")]; }
  else if (st === "error") { line = "Updates: " + esc(u.message || "something went wrong"); acts = [btn("check", "Check now")]; }
  else if (st === "current") { line = `✓ Up to date${lt.version ? ` (the newest is ${esc(lt.version)})` : ""}.`; acts = [btn("check", "Check now")]; }
  else { line = "Not checked yet."; acts = [btn("check", "Check now")]; }
  const notes = u.available && lt.notes ? `<details class="cupdnotes"><summary>What's new in ${esc(lt.version)}</summary><div>${esc(lt.notes.split("\n## What's inside")[0]).replace(/\n/g, "<br>")}</div></details>` : "";
  box.innerHTML = `<div>${head}</div><div style="margin-top:6px">${line}</div>${notes}
    <label class="ctog"><input type="checkbox" id="cupauto"${u.auto ? " checked" : ""}${u.installed ? "" : " disabled"}>Update automatically <span>download new versions by themselves and install them when peeak. starts</span></label>
    <div class="row" style="margin-top:8px">${acts.join("")}</div>`;
  box.querySelectorAll("[data-u]").forEach(b => b.onclick = async () => {
    b.disabled = true; const t = b.textContent; b.textContent = b.dataset.u === "check" ? "Checking…" : b.dataset.u === "download" ? "Downloading…" : t;
    await drawUpdates(b.dataset.u);
  });
  const au = $("#cupauto"); if (au) au.onchange = e => drawUpdates("auto", { on: e.target.checked });
}
$("#hcustom").onclick = () => { const b = $("#hcustombox"); b.classList.toggle("show"); if (b.classList.contains("show")) drawCustom(); };
$(".logo").style.cursor = "pointer"; $(".logo").title = "Home: your jobs (Start a job), Review, Notion";
$(".logo").onclick = () => showHome(true);
// user, 2026-11-22: "everytime i open peeak. it doesnt open automatically in the player or the reviewer instead open it on
// the menu screen": every load starts on the menu, also a reload whose address still names a project. Only the update
// banner's own reload (it carries &f=, the frame you were on) comes back to the player.
if (q.get("home") === "1" || window.__peeakHome || !q.get("f")) showHome(true);
api("/api/build").then(b => { if (b.version) document.querySelectorAll(".hcver").forEach(e => e.textContent = `peeak. ${b.version}`); }).catch(() => {});   // the credit's version
// ---------- the Media tab (user, 2026-11-20: "connect peeak. to pics.io, higssfield ... in case the revisions also need new
// b-rolls or ai generated content"): the media bin (Library: every B-roll source in one search, js/15-library.js), Pics.io
// (searched by Claude's connector, fetched with the key on this PC) and AI clips (Revana, from the AI ads' mother tab).
// "Use here" puts a PICS: / file line in the note box at this frame, so the fix uses it. Frame.io comments are already on
// the timeline (REVIEW row, Review ▸ Frame.io).
const MED = { src: (() => { try { return localStorage.getItem("peeak.mediasrc") || "lib"; } catch (e) { return "lib"; } })(),
  shell: null, timer: null, got: {} };
const medRef = r => encodeURIComponent(r);
function useHere(ref, label) {
  const t = ref.startsWith("pics:") ? `Use this B-roll here: PICS:${ref.slice(5)}${label ? ` (Pics.io ${label})` : ""}` : `Use this AI clip here: ${label}`;
  const box = $("#ntext"); box.value = (box.value.trim() ? box.value.trim() + "\n" : "") + t;
  if (UI.focus) document.body.classList.add("composing");
  setCMode("note");                                     // the box at the bottom may be on Ask peeak.
  box.focus(); toast(`In the note box at ${tcOf(rangeIn ?? curFrame(), fps())}: add any words, then Enter`, 3200);
}
function medPreview(ref, name, extra) {
  const p = $("#mprev"); if (!p) return;
  const isImg = /\.(png|jpe?g|webp|gif)$/i.test(name);
  p.innerHTML = `${isImg ? `<img src="/api/media/preview?ref=${medRef(ref)}" alt="">` : `<video src="/api/media/preview?ref=${medRef(ref)}" autoplay muted loop playsinline></video>`}
    <div class="mpname" title="${esc(name)}">${esc(name)}</div>${extra || ""}
    <div class="row"><button class="btn primary" data-use>Use at ${tcOf(rangeIn ?? curFrame(), fps())}</button><button class="btn" data-reveal>Show in folder</button><span class="grow"></span><button class="btn" data-close>✕</button></div>`;
  p.classList.add("show");
  p.querySelector("[data-use]").onclick = () => useHere(ref, extra ? p.dataset.label : name);
  p.querySelector("[data-reveal]").onclick = () => api("/api/media/reveal", { ref });
  p.querySelector("[data-close]").onclick = () => { p.classList.remove("show"); p.innerHTML = ""; };
}
function drawMedia() {
  const L = $("#list");
  if (MED.shell === MED.src && L.querySelector("#mshell")) return;    // built already: the poll leaves it alone
  MED.shell = MED.src; clearTimeout(MED.timer);
  if (MED.src === "lib") return binDraw();              // the media bin (js/15-library.js)
  if (MED.src === "pics") {
    L.innerHTML = `<div id="mshell"><div id="mprev"></div>
      <div class="medbar"><input type="text" id="pq" placeholder="Search Pics.io: product shots, gift wrap…"><button class="btn primary" id="pgo">Search</button></div>
      <div class="medhint muted">Claude searches Pics.io with its connector (your “${esc(TABS.clip)}” tab); a clip you pick is fetched with the Pics.io key on this PC.</div>
      <div id="preq"></div><div id="pres"></div></div>`;
    $("#pq").addEventListener("keydown", e => { e.stopPropagation(); if (e.key === "Enter") $("#pgo").click(); });
    $("#pgo").onclick = async () => {
      const query = $("#pq").value.trim(); if (!query) return $("#pq").focus();
      const r = await api("/api/jobs/request", { kind: "picsio_search", ask: { query, type: "video" } }).catch(e => ({ ok: false, error: e.message }));
      if (!r.ok) return toast(r.error || "Couldn't ask Claude", 4000);
      medReqs();
    };
    return medReqs();
  }
  L.innerHTML = `<div id="mshell"><div id="mprev"></div>
    <div class="medai"><textarea id="aip" placeholder="What should the clip show? e.g. close-up of a hand pumping body wash, warm bathroom light, slow push-in"></textarea>
      <div class="row"><select id="ais"><option>3</option><option selected>5</option><option>8</option><option>10</option></select><span class="muted">s</span>
        <select id="aia"><option>9:16</option><option>4:5</option><option>1:1</option></select><span class="grow"></span><button class="btn primary" id="aigo">Ask Claude</button></div>
      <div class="medhint muted">Goes to your “${esc(TABS.ai)}” tab in Claude, which opens it in the job's own tab. Revana uses credits: Claude tells you the cost there and waits for your OK before it makes anything.</div></div>
    <div id="preq"></div><div id="pres"></div></div>`;
  $("#aip").addEventListener("keydown", e => e.stopPropagation());
  $("#aigo").onclick = async () => {
    const prompt = $("#aip").value.trim();
    const r = await api("/api/jobs/request", { kind: "ai_clip", ask: { prompt, seconds: +$("#ais").value, aspect: $("#aia").value, project: projName, timeline: tl,
      frame: rangeIn ?? curFrame(), tc: tcOf(rangeIn ?? curFrame(), fps()) } }).catch(e => ({ ok: false, error: e.message }));
    if (!r.ok) return toast(r.error || "Couldn't ask Claude", 4000);
    toast(r.already ? "An AI clip request is already with Claude" : `Asked Claude in your “${TABS.ai}” tab`, 2600); if (!r.already) $("#aip").value = ""; medReqs();
  };
  medReqs();
}
async function medReqs() {
  clearTimeout(MED.timer);
  const kind = MED.src === "pics" ? "picsio_search" : "ai_clip";
  const d = await api("/api/requests").catch(() => ({ requests: [], listening: {} }));
  const rs = (d.requests || []).filter(r => r.kind === kind), lis = (d.listening || {})[kind === "ai_clip" ? "ai" : "clip"];
  const live = rs.find(r => r.status === "waiting" || r.status === "taken");
  const who = `your “${kind === "ai_clip" ? TABS.ai : TABS.clip}” tab`;
  const st = r => r.status === "waiting" ? (lis ? "waiting for Claude…" : `waiting: Claude in ${who} isn't listening yet`) : r.status === "taken" ? "Claude is on it…" : r.status === "done" ? "done" : "didn't go through";
  const pr = $("#preq"), res = $("#pres"); if (!pr) return;
  if (kind === "picsio_search") {
    const last = live || rs.find(r => r.status === "done" || r.status === "failed");
    pr.innerHTML = last ? `<div class="hreq"><b>“${esc((last.ask || {}).query || "")}”</b><span class="muted">${st(last)}</span><span class="grow"></span>${last.reply ? `<span class="muted">${esc(last.reply)}</span>` : ""}</div>` : "";
    const assets = last && last.status === "done" ? ((last.result || {}).assets || []) : [];
    res.innerHTML = assets.length ? assets.map((a, i) => `<div class="prow"><div class="hjm"><div class="mnm" title="${esc(a.name)}">${esc(a.name)}</div>
        <div class="mmeta">${esc(((a.collections || [])[0] || {}).path || "").replace("/root/", "")}</div></div>
        ${MED.got[a.id] ? `<button class="btn primary" data-see="${i}">Preview</button>` : `<button class="btn" data-get="${i}">Get it</button>`}
        ${a.asset_url ? `<a class="hlink" href="${esc(a.asset_url)}" target="_blank">Pics.io</a>` : ""}</div>`).join("")
      : last && last.status === "done" ? '<div class="hempty">Claude found nothing for that.</div>' : "";
    res.querySelectorAll("[data-get]").forEach(b => b.onclick = async () => {
      const a = assets[+b.dataset.get]; b.disabled = true; b.textContent = "Getting…";
      const g = await api("/api/media/picsio/get", { id: a.id }).catch(e => ({ ok: false, error: e.message }));
      if (!g.ok) { b.disabled = false; b.textContent = "Get it"; return toast(g.error || "Couldn't get it", 5000); }
      MED.got[a.id] = g; medReqs(); const p = $("#mprev"); if (p) p.dataset.label = a.id; medPreview(g.ref, g.name, " ");
    });
    res.querySelectorAll("[data-see]").forEach(b => b.onclick = () => { const a = assets[+b.dataset.see], g = MED.got[a.id]; const p = $("#mprev"); if (p) p.dataset.label = a.id; medPreview(g.ref, g.name, " "); });
  } else {
    pr.innerHTML = rs.length ? "" : '<div class="medhint muted">Your AI clip requests and what comes back show here.</div>';
    res.innerHTML = rs.slice(0, 8).map(r => {
      const files = ((r.result || {}).files || []);
      return `<div class="hreq" style="display:block"><div class="row" style="margin:0"><b>${esc(((r.ask || {}).prompt || "").slice(0, 70))}</b><span class="grow"></span><span class="muted">${st(r)}</span></div>
        ${r.reply ? `<div class="muted" style="margin-top:4px">${esc(r.reply)}</div>` : ""}
        ${files.length ? `<div class="medgrid" style="margin-top:8px">${files.map((f, i) => `<div class="mcard" data-ref="req:${esc(r.file)}#${i}" data-name="${esc(f.split(/[\\/]/).pop())}" data-path="${esc(f)}"><img loading="lazy" src="/api/media/thumb?ref=${medRef(`req:${r.file}#${i}`)}" alt=""><div class="mnm">${esc(f.split(/[\\/]/).pop())}</div></div>`).join("")}</div>` : ""}</div>`;
    }).join("");
    res.querySelectorAll(".mcard").forEach(c => c.onclick = () => { const p = $("#mprev"); if (p) p.dataset.label = c.dataset.path; medPreview(c.dataset.ref, c.dataset.name, " "); });
  }
  if (live && listMode === "media" && MED.src !== "lib") MED.timer = setTimeout(medReqs, 3000);
}
loadProjects().catch(e => { document.body.insertAdjacentHTML("beforeend", `<div id="empty">Could not load: ${esc(e.message)}</div>`); });
