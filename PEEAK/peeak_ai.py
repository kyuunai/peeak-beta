r"""AI jobs in peeak. (2026-11-23, user: "do the one control place, then ai"; the agreed spec, ENGINE_PLAN.md: "AI jobs ask
first, with a credit estimate. kyu decides whether to start"). Since 2026-11-27 everything is generated on Revana (the lead, the
Lead Editor: Seedance 2.5 at 480p only, then the Topaz upscale on Higgsfield, which does nothing else); AI BETA 0.01's
GENERATOR paragraph and A13 hold the details, tools\ai_rules_guard.py (a PreToolUse hook) refuses anything else.

AI work follows OPTIMUM PRIDE's own process (Desktop\OPTIMUM PRIDE\CLAUDE.md "AI job order", AI BETA 0.01 first) in a
headless Claude run started in that folder, never BETA 0.05. On a PC without OPTIMUM PRIDE (a friend's kit) the runs start
in the kit folder, which holds the AI ad brain, and save in its AI videos folder (AI_HOME, AI_VIDEOS).
peeak. adds one thing in front: a FREE quote, so nothing is
spent before the user says yes. Every step is the user's click; nothing here starts by itself (never overnight, never while
peeak. is paused), and only one AI job runs at a time (the credits are a race with the rest of the team).

    quote (free)  ->  quoted: Control shows the plan, the credits and the balance      [Approve with a cap] [Decline]
    refs          ->  refs_ready: the check gate (references + the quote for the rest)  [Approve] [Stop]
    generate      ->  done: the videos in AI videos\...\FULL, "Ready for you"; or needs_you / failed

The quote run may only read (the brief, the kit, AI BETA), look at the balances and use Revana's free get_quote and the
Higgsfield CLI's cost command: every tool that generates, uploads or edits is denied, so a wrong turn costs nothing. The paid runs carry the user's cap and must
stop before passing it. State: %APPDATA%\peeak\ai_jobs.json (one writer: this module).
"""
import glob, json, os, re, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
APPDATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak")
STATE = os.path.join(APPDATA, "ai_jobs.json")
OPTIMUM = os.path.join(os.path.expanduser("~"), "Desktop", "OPTIMUM PRIDE")
# friends' bug report, 2026-12-01: without OPTIMUM PRIDE every AI run failed to start (WinError 267, "Couldn't start Claude")
AI_HOME = OPTIMUM if os.path.isdir(OPTIMUM) else os.path.dirname(HERE)
AI_VIDEOS = os.path.join(AI_HOME, "AI videos")
_LOCK = globals().get("_LOCK") or threading.RLock()
_RUN = globals().get("_RUN") or {}               # survives the in-place reload (_fresh): the AI jobs running now
_RUN.setdefault("keys", set())


def _running():
    """The AI jobs this peeak. is running now (an older reload's single slot counts too)."""
    return _RUN["keys"] | ({_RUN["key"]} if _RUN.get("key") else set())

# Revana's tools, as a headless run names them (the claude.ai connector; checked 2026-11-27: "claude.ai Revana - connected",
# get_balance answered). The prefix is a setting (ai_gen_prefix), so a different name only makes the quote fail safely, never
# spend. The connectors arrive as deferred tools, so ToolSearch must stay allowed (OPTIMUM PRIDE session, 2026-11-23).
REVANA = "mcp__claude_ai_Revana"
READ_ONLY = ("list_models", "get_balance", "get_quote", "quote_nemesis", "get_video", "get_videos", "get_video_link")
SPENDING = ("generate_video", "make_nemesis", "upload_file", "buy_credits")
# Higgsfield is only for the Topaz upscale (its CLI) and its own balance (the connector, ai_mcp_prefix: read-only since 2026-11-27)
HIGGSFIELD = "mcp__claude_ai_Higgsfield_AI"
HF_READ = ("balance",)
TOPAZ_COST = ("Bash(higgsfield generate cost:*)", "Bash(higgsfield model:*)")      # the quote may price the upscale, nothing else
TOPAZ_RUN = ("Bash(higgsfield upload:*)", "Bash(higgsfield generate create topaz_video:*)",
             "Bash(higgsfield generate create topaz_hyperion_2_5:*)", "Bash(higgsfield generate wait:*)",
             "Bash(higgsfield generate get:*)", "Bash(higgsfield generate list:*)") + TOPAZ_COST
SPEND_ONLY_SERVERS = ("mcp__claude_ai_Sume", "mcp__claude_ai_ElevenLabs_2")   # other paid connectors: never in an AI job run
DRIVE_READ = ("mcp__claude_ai_Google_Drive__read_file_content", "mcp__claude_ai_Google_Drive__get_file_metadata",   # a script in a Doc
              "mcp__claude_ai_Google_Drive__search_files")   # one embedded on the Notion page with no link (CR-011, 2026-11-28): found by name

QUOTE_PROMPT = """You are pricing an AI ad for peeak. before anything is generated (no chat; the user approves in peeak.).
Job: {code} · Notion Concept Name: {title}
Notion page: {url}
Follow Desktop\\OPTIMUM PRIDE\\CLAUDE.md "AI job order" steps 1 and 2 only, with Desktop\\BETA-01\\MANLY AI AD BRAIN - shared copy.txt first (its
GENERATOR paragraph and A13 set the platform and the settings; the kit, AI Brain, is the guide for the generation craft): read
the brief and script in full, analyse the characters, locations, props and scenes, and plan every reference (character
sheets, set plates) and every scene clip with its model (Kling 4.0 for AI video, Seedance 2.5 only for lip-sync).
Then price it on Revana (the generator since 2026-11-27): get_balance, then get_quote (free) for every reference image, scene
still, clip and voice line (the whole video, references included). Seedance 2.5 is ALWAYS priced at resolution "480p"
(Revana's default is 720p; never draft_id). Every Seedance clip, and every clip A13 upscales, also gets the Topaz upscale on
Higgsfield: price it with the higgsfield CLI's cost command (`higgsfield generate cost topaz_video ...`) as its own line, in
Higgsfield credits. The upscale is priced by the seconds you give it (CR-108, 2026-11-28: about 0.3 Higgsfield credits a second,
15 for a 49.5 s chunk; a flat 5 a chunk priced it at 30 when it needed about 80), so price the real total seconds of every clip
that gets it. Run it with the Bash tool as one plain command (no cd, pipes or other commands joined to it): it is the
only shell command this run allows, so another refused command (python, cd) says nothing about it. Price a redo allowance as its own line too: CLAUDE.md step 5 redoes every clip that drifts, so estimate the
redos a job like this usually needs (models that drift more, speaking shots, hands, phones).
If the script is in a linked Google Doc, read it with the Google Drive read tools.
Character voices: the user makes them in ElevenLabs themselves (the kit's model-routing.md); the paid runs can't. Name every
voice the user must make before the job can run in "voices_needed" (empty when none is needed).
You CANNOT generate, upload or edit anything in this run: don't try. A setting you aren't sure of goes in needs_you: don't guess.
Write the plan and the price to the job folder (OPTIMUM PRIDE\\AI videos\\<MON> WORKS <YEAR>\\<Batch + CR>\\PEEAK_QUOTE.md,
creating the folders) with a short table: what, model, settings, count, credits each, credits total, and the redo allowance.
Credits are Revana credits (100 = $1) unless the line says Higgsfield.
At the very end print exactly one line:
ENGINE_RESULT {{"ok": true|false, "credits": <Revana credits for the whole video incl. references, without redos>, "refs_credits":
<references alone>, "redo_credits": <the redo allowance>, "topaz_credits": <Higgsfield credits for the Topaz upscales>,
"balance": <Revana balance now, in credits>, "scenes": <n>, "clips": <n>, "minutes": <video length>, "plan_file": "<full path>",
"folder": "<job folder>", "summary": "<one line: models and the main costs>", "voices_needed": ["<character: what the voice is
like>"], "needs_you": "<reason>" or null}}"""

REFS_PROMPT = """You are making the references for an approved AI ad (peeak., no chat; the user approved the quote).
Job: {code} · Notion Concept Name: {title}
Notion page: {url} · The approved plan and quote: {plan_file}
{points}
Follow Desktop\\OPTIMUM PRIDE\\CLAUDE.md "AI job order" steps 2 and 3 exactly (CONSISTENCY_LOCK.md, character sheets, empty set
plates, the real product; save each approved image in <job>\\REFS\\ and upload it with Revana's upload_file so later scenes can
use it as a reference picture, the link recorded in the lock), AI BETA 0.01 first. Generate on Revana only, with get_quote
before each generate_video and a new idempotency_key for each; anything on Seedance 2.5 is resolution "480p", never draft_id.
CREDIT CAP for this whole job: {cap} Revana credits (the user's limit). Check the balance before you start: if the balance now is below what's left to make, stop with needs_you before generating anything. Keep a running total of
what YOU spend (the pool is shared with the team, so the balance alone doesn't tell). Never start a generation that would take
your total past the cap: stop and say so in needs_you instead.
Stop after the references: this is the check gate (step 4; AI BETA 0.01 A0 step 6: the references, the shot list, the hooks
and the credit quote for the whole video); peeak. shows them to the user. Don't generate any scene.
At the very end print exactly one line:
ENGINE_RESULT {{"ok": true|false, "phase": "refs", "refs": <n>, "refs_folder": "<job>\\\\REFS", "lock_file": "<job>\\\\CONSISTENCY_LOCK.md
(it holds the scene list)", "hooks": ["<each of the 3-5 hook lines>"], "spent": <credits you spent>, "rest_credits": <quote
for everything still to make, redos included>, "balance": <balance now>, "folder": "<job folder>", "needs_you": "<reason>" or null}}"""

BUILD_PROMPT = """You are generating an approved AI ad to the end (peeak., no chat; the user approved the references).
Job: {code} · Notion Concept Name: {title}
Notion page: {url} · Job folder: {folder} (CONSISTENCY_LOCK.md and REFS are there)
Follow Desktop\\OPTIMUM PRIDE\\CLAUDE.md "AI job order" steps 5 and 6 and "Saving AI videos" exactly, AI BETA 0.01 first: every
scene from its references on Revana (Kling 4.0 for AI video, Seedance 2.5 only for lip-sync, and Seedance ALWAYS at resolution
"480p", never draft_id; get_quote before each generate_video, a new idempotency_key each), the lock's continuity checklist on
every clip, redo what drifts; then upscale every Seedance clip, and every clip AI BETA A13 upscales, on Higgsfield with Topaz
before it goes into the edit (the higgsfield CLI: upload, generate create topaz_video, wait, download; Higgsfield does nothing
else); then assemble, caption, QC and export FULL\\<Concept Name>_H1.mp4 ... with the standing rules.
Clips or upscales already in the folder from an earlier run of this job: keep each one that passes the lock's checklist and
make only what's missing.
Voices the user made in ElevenLabs are in {folder}\\VO\\ (one file per line): use those, split per line the way the kit's
model-routing.md does. If a voice the plan needs isn't there, stop with needs_you before generating anything.
CREDIT CAP: {left} Revana credits left of the user's {cap} (already spent: {spent}). Check the balance first: if it's below what's left to make, stop with needs_you before generating anything. Keep a running total of what you spend. Never
start a generation that would pass the cap: stop and say so in needs_you. The Topaz upscales spend Higgsfield credits (another
pool): stay within the quote's {topaz} Higgsfield credits plus a fifth, else stop with needs_you. Only stop otherwise for a real
decision.
At the very end print exactly one line:
ENGINE_RESULT {{"ok": true|false, "phase": "video", "files": ["<full path of each FULL\\\\..._H<n>.mp4>"], "spent": <Revana credits
you spent in this run>, "topaz_spent": <Higgsfield credits the upscales took>, "balance": <Revana balance now>, "folder": "<job
folder>", "needs_you": "<reason>" or null}}"""


def _jload(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def _jsave(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.{os.getpid()}.{os.urandom(4).hex()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def state():
    return _jload(STATE, {"jobs": {}}) or {"jobs": {}}


def _set(key, **kw):
    with _LOCK:
        st = state()
        j = st.setdefault("jobs", {}).setdefault(key, {})
        j.update(kw)
        _jsave(STATE, st)
        return dict(j)


def view():
    """Every AI job peeak. knows about, newest first, for Control and the job rows. in_tab: the Claude tab making or finishing
    it now (its claim, or Start in its own tab), while peeak. isn't running it."""
    jobs = []
    for k, v in (state().get("jobs") or {}).items():
        j = dict(v, key=k)
        if j.get("state") not in ("done", "quoting", "refs", "generating"):
            j["in_tab"] = _tab_holder(j.get("code") or k)
        jobs.append(j)
    return sorted(jobs, key=lambda j: j.get("updated") or "", reverse=True)


def finished(key):
    """The job's own Claude tab finished it (CR-108, 2026-11-28: the user chose to finish it there): its FULL\\*_H<n>.mp4 videos
    become the job's result, so peeak. shows it done. The tab calls POST /api/ai/finished after its export. Never while peeak.
    runs the job itself."""
    with _LOCK:
        j = state().get("jobs", {}).get(key)
        if not j:
            return {"ok": False, "error": "no such AI job"}
        if key in _running() or (j.get("state") in ("refs", "generating") and _alive(j)):
            return {"ok": False, "error": "peeak. is running this job itself: it finishes it"}
        f = folder_of(key)
        files = sorted(glob.glob(os.path.join(f, "FULL", "*_H*.mp4"))) if f else []
        if not files:
            return {"ok": False, "error": "no videos in its FULL folder yet (<Concept Name>_H1.mp4 ...)"}
        _set(key, state="done", files=files, finished_in="tab", step="Done in its own Claude tab: the videos are in its FULL folder",
             updated=now(), ended=now())
        return {"ok": True, "files": files}


def _result(txt):
    i = (txt or "").rfind("ENGINE_RESULT")
    if i < 0 or "{" not in txt[i:]:
        return None
    try:
        out, _ = json.JSONDecoder().raw_decode(txt[txt.index("{", i):])
        return out if isinstance(out, dict) else None
    except ValueError:
        return None


def _num(v):
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return None


def suggested_cap(q):
    """The cap Control offers: the quote plus its redo allowance, plus 10%, never above the balance at quote time (the
    OPTIMUM PRIDE session, 2026-11-23: redoing drifted clips is part of the process, and quote +10% alone would stop a normal
    job half way)."""
    total = (_num(q.get("credits")) or 0) + (_num(q.get("redo_credits")) or 0)
    cap = round(total * 1.1)
    bal = _num(q.get("balance"))
    return int(min(cap, bal)) if bal is not None else cap


def tools_for_quote(gen, hf=HIGGSFIELD):
    """gen: Revana's prefix, hf: the Higgsfield connector's. Bash isn't denied outright: dontAsk refuses every command but the
    Topaz cost lines (a deny would beat those allows)."""
    allowed = ["Read", "Glob", "Grep", "Write", "ToolSearch", "mcp__claude_ai_Notion__notion-fetch", "mcp__claude_ai_Notion__notion-search"]
    allowed += [f"{gen}__{t}" for t in READ_ONLY] + [f"{hf}__{t}" for t in HF_READ] + list(DRIVE_READ) + list(TOPAZ_COST)
    denied = [f"{gen}__{t}" for t in SPENDING] + list(SPEND_ONLY_SERVERS) + ["PowerShell", "Task", "Agent", "WebFetch"]
    return allowed, denied


def _job_dirs():
    """The AI videos folder as Claude's tools resolve it. On this PC it is a junction to another drive (OPTIMUM PRIDE\\AI videos
    -> D:\\LAPTOP STORAGE\\AI videos, 2026-11-28), outside the run's folder, so writes there were refused (CR-050's quote couldn't
    save PEEAK_QUOTE.md): every AI run gets that folder too. Last in the flags: --add-dir takes the words after it."""
    real = os.path.realpath(AI_VIDEOS)
    return ["--add-dir", real] if os.path.isdir(real) else []


def quote_args(gen, hf=HIGGSFIELD):
    """The quote run's flags: only the allowed tools, everything else refused without asking (dontAsk), spending denied."""
    allowed, denied = tools_for_quote(gen, hf)
    return allowed, ["--permission-mode", "dontAsk", "--disallowedTools", ",".join(denied)] + _job_dirs()


# Never in a paid run either (deny beats allow): buying credits charges the card saved at Revana, and a Nemesis restage isn't
# in the team's model choices (AI BETA 0.01 rule 7: never post or upload without the user's go)
PAID_DENY = ("buy_credits", "make_nemesis")


def paid_args(gen):
    """The paid runs (references, video): auto mode, with the Revana server and the Topaz upscale allowed outright so the
    classifier can't stop a paid generation half way; the user's cap is the guard (OPTIMUM PRIDE session, 2026-11-23), and
    tools\\ai_rules_guard.py refuses Seedance above 480p and any other Higgsfield generation. Buying credits, Nemesis and the
    other paid connectors are denied (their spend isn't under the cap)."""
    denied = [f"{gen}__{t}" for t in PAID_DENY] + list(SPEND_ONLY_SERVERS)
    return ["--permission-mode", "auto", "--allowedTools", ",".join((gen,) + TOPAZ_RUN), "--disallowedTools", ",".join(denied)] + _job_dirs()


def _folder_problem():
    """Why the AI runs can't use their folders, or None: Claude starts in AI_HOME, so a missing one is named here instead of
    failing as "Couldn't start Claude". Without OPTIMUM PRIDE the kit's own AI videos folder is made when missing."""
    if not os.path.isdir(AI_HOME):
        return f"the folder AI runs start in isn't on this PC: {AI_HOME}"
    if AI_HOME != OPTIMUM and not os.path.isdir(AI_VIDEOS):
        try:
            os.makedirs(AI_VIDEOS)
        except OSError as e:
            return f"the AI videos folder can't be made: {AI_VIDEOS} ({e.strerror or e.__class__.__name__})"
    return None


def _here(prompt):
    """The prompts name the author's folders; on a PC without OPTIMUM PRIDE they point at this kit and its AI videos folder."""
    if AI_HOME == OPTIMUM:
        return prompt
    return prompt.replace("Desktop\\BETA-01\\", os.path.dirname(HERE) + "\\").replace("OPTIMUM PRIDE\\AI videos", AI_VIDEOS)


def _guard(settings):
    """Why an AI step can't start now, or None."""
    if settings.get("paused"):
        return "peeak. is paused: resume it first (Setup ▸ The engine ▸ Pause)"
    if not settings.get("ai_jobs"):
        return "AI jobs in peeak. are off (Setup ▸ The engine ▸ AI jobs)"
    why = _folder_problem()
    if why:
        return why
    # how many at once: Setup ▸ AI jobs (user 2026-11-27: "set the default to 1 job and can be changed from 1 to 10")
    lim = max(1, min(10, int(settings.get("ai_max_jobs") or 1)))
    busy = _running() | {j.get("code") for j in (state().get("jobs") or {}).values()
                         if j.get("state") in ("refs", "generating") and _alive(j)}
    if len(busy) >= lim:
        return ("another AI job is running: one at a time (Setup ▸ AI jobs sets how many)" if lim == 1 else
                f"{len(busy)} AI jobs are running, the most Setup ▸ AI jobs allows at once ({lim})")
    return None


PAID_TIMEOUT = {"refs": 4 * 3600, "generating": 8 * 3600}   # the worker timeouts approve() and go_on() give their runs


def _alive(j):
    """Is this job's run still going? This process's current run is; so is a paid run a peeak. that closed left behind, until
    its worker timeout: quitting doesn't stop the headless Claude run, which keeps spending (audit 2026-11-26)."""
    if j.get("code") in _running():
        return True
    limit = PAID_TIMEOUT.get(j.get("state"))
    try:
        return bool(limit) and time.time() - time.mktime(time.strptime(str(j.get("updated"))[:19], "%Y-%m-%d %H:%M:%S")) < limit
    except ValueError:
        return False


def _launch(key, phase, fn, paid=False):
    with _LOCK:
        if key in _running():              # never the same job twice: two Approve clicks were two paid runs
            raise RuntimeError("this AI job is already running")
        _RUN["keys"].add(key)              # how many jobs at once is _guard's check, under the same lock
        if paid:                           # the job is peeak.'s while it spends: its own tab makes nothing meanwhile
            _claim(key, phase)

    def go():
        try:
            fn()
        except Exception as e:
            _set(key, state="failed", step=f"Didn't run: {e}"[:200], updated=now())
        finally:
            _RUN["keys"].discard(key)
            if paid:
                _release(key)
    threading.Thread(target=go, name=f"ai-{phase}-{key}", daemon=True).start()


def _claim(code, phase):
    """PEEAK\\engine\\claims\\<code>.json while a paid run spends (CR-108, 2026-11-28: peeak.'s video run and the CR-108 tab each
    made the whole job, about $45 twice; a job tab makes nothing while the claim is there, BETA 0.05 PR-BUILD-04 step 6)."""
    import peeak_engine as E
    E.claim(code, f"AI job: {'the references' if phase == 'refs' else 'the video'}", owner="ai")


def _release(code):
    import peeak_engine as E
    E.release(code, owner="ai")


def release_stale():
    """A paid run's claim outlives a peeak. that closed during it (its headless run goes on until the worker timeout, see
    _alive): released once the run can't be going any more. Every engine beat."""
    import peeak_engine as E
    for key, j in (state().get("jobs") or {}).items():
        p = os.path.join(E.CLAIMS, f"{key}.json")
        if os.path.isfile(p) and (_jload(p, {}) or {}).get("owner") == "ai" and not (j.get("state") in ("refs", "generating") and _alive(j)):
            E.release(key, owner="ai")


TAB_CLAIM_H = 12                   # a tab's claim counts this long after it was made or renewed (job_tab.py claim, again on resuming)


def _tab_holder(code):
    """The Claude tab holding the job now, or None: a tab that claimed it for paid work by hand (tools\\job_tab.py claim,
    renewed within TAB_CLAIM_H), or one running it from Start in its own tab (start_ai_job, tab_state "running", seen in the
    last 48 h as job_tab.py counts)."""
    import peeak_engine as E
    import peeak_jobs as J
    p = os.path.join(E.CLAIMS, f"{code}.json")
    c = _jload(p, {}) if os.path.isfile(p) else {}
    if c.get("owner") == "tab" and time.time() - os.path.getmtime(p) < TAB_CLAIM_H * 3600:
        return c.get("by") or "its own Claude tab"
    cut = time.time() - 48 * 3600
    for r in J.requests(80):
        f = os.path.join(J.REQ_DIR, r.get("file") or "")
        if (r.get("kind") == "start_ai_job" and (r.get("job") or {}).get("code") == code and r.get("tab_state") == "running"
                and os.path.isfile(f) and os.path.getmtime(f) >= cut):
            return f"its own Claude tab ({(r.get('tab') or {}).get('name') or code})"
    return None


def _tab_busy(code):
    """Why the job's own Claude tab holds it now, or None."""
    who = _tab_holder(code)
    return f"{code} is being made in {who}: finish or stop it there first, so nothing is made twice" if who else None


def quote(job, settings, worker=None):
    """Step 1 (free): the plan and the credit quote. job = the job row {code, title, url}."""
    with _LOCK:                            # the checks, the state and the launch as one step (two clicks = one run)
        return _quote(job, settings, worker)


def _quote(job, settings, worker):
    why = _guard(settings)
    if why:
        return {"ok": False, "error": why}
    code = job.get("code")
    if not code:
        return {"ok": False, "error": "this job has no code"}
    key = code
    cur = state().get("jobs", {}).get(key) or {}
    if cur.get("state") in ("quoting", "refs", "generating") and _alive(cur):
        return {"ok": False, "error": "it's already running"}
    _set(key, code=code, title=job.get("title"), url=job.get("url"), state="quoting", step="Reading the brief and pricing it (free)",
         started=now(), updated=now(), quote=None, result=None)
    allowed, extra = quote_args(settings.get("ai_gen_prefix") or REVANA, settings.get("ai_mcp_prefix") or HIGGSFIELD)

    def run():
        W = worker or __import__("peeak_worker")
        res = W.run(_here(QUOTE_PROMPT.format(code=code, title=job.get("title"), url=job.get("url"))), what="ai-quote", job=code, cwd=AI_HOME,
                    tools=allowed, extra=extra, timeout=1800)
        out = _result(res.get("text") or "")
        if out and out.get("ok") and _num(out.get("credits")):      # priced: open points ride along (the user's Approve says yes to them)
            q = {k: out.get(k) for k in ("credits", "refs_credits", "redo_credits", "topaz_credits", "balance", "scenes", "clips",
                                         "minutes", "plan_file", "folder", "summary")}
            q["topaz_credits"] = _num(q["topaz_credits"]) or 0
            q["credits"], q["balance"], q["redo_credits"] = _num(q["credits"]), _num(q["balance"]), _num(q["redo_credits"]) or 0
            # every one (CR-108, 2026-11-28: the card kept 12 of 19, so the run stopped again for the 7 left out)
            q["voices_needed"] = [str(v)[:160] for v in (out.get("voices_needed") or []) if str(v).strip()]
            q["needed"] = round((q["credits"] + q["redo_credits"]) * 1.1)
            q["covered"] = q["balance"] is None or q["needed"] <= q["balance"]
            q["suggested_cap"] = suggested_cap(q)
            # 2026-11-27: the first live quote (CR-102) came back priced with plan points to confirm (hooks as 4 Suno jobs, the
            # length); failing it left nothing to approve. Approving now means yes to the plan as quoted, points included.
            q["open_points"] = str(out.get("needs_you") or "").strip()[:600] or None
            _set(key, state="quoted", quote=q, updated=now(), ended=now(),
                 step="Quote ready: approve it with a credit cap, or decline" + (" (read its open points first)" if q["open_points"] else ""))
        else:
            why = (out or {}).get("needs_you") or res.get("error") or "the quote didn't come back (is Revana connected for peeak.'s background Claude?)"
            _set(key, state="failed", step=f"Quote: {why}"[:300], result=out, updated=now(), ended=now())
    _launch(key, "quote", run)
    return {"ok": True, "key": key}


def approve(key, cap, settings, worker=None):
    """Step 2: the user's yes, with a credit cap for the whole job: the references, then the check gate."""
    with _LOCK:
        return _approve(key, cap, settings, worker)


def _approve(key, cap, settings, worker):
    why = _guard(settings)
    if why:
        return {"ok": False, "error": why}
    j = state().get("jobs", {}).get(key)
    if not j or j.get("state") != "quoted" or not (j.get("quote") or {}).get("credits"):
        return {"ok": False, "error": "there's no quote waiting for this job"}
    cap = _num(cap)
    q = j["quote"]
    if not cap or cap <= 0:
        return {"ok": False, "error": "give a credit cap"}
    if q.get("balance") is not None and cap > q["balance"]:
        return {"ok": False, "error": f"the cap ({cap:g}) is more than the balance at quote time ({q['balance']:g})"}
    busy = _tab_busy(j.get("code") or key)
    if busy:
        return {"ok": False, "error": busy}
    prior = _num(j.get("spent")) or 0      # what earlier runs of this job spent: the cap is for the whole job, a retry included
    room = round(cap - prior, 2)
    if room <= 0:
        return {"ok": False, "error": f"{prior:g} credits are spent on this job already: the cap is for the whole job, so give more than that"}
    _set(key, state="refs", cap=cap, approved=now(), step="Making the references (character sheets, set plates)", updated=now(), spent=prior)

    def run():
        W = worker or __import__("peeak_worker")
        pts = q.get("open_points")
        points = (f"The user approved it as quoted, its open points included (each one as the plan proposes): {pts}" if pts
                  else "The user approved it as quoted.")
        res = W.run(_here(REFS_PROMPT.format(code=j.get("code"), title=j.get("title"), url=j.get("url"), plan_file=q.get("plan_file"), cap=room,
                                             points=points)),
                    what="ai-refs", job=j.get("code"), cwd=AI_HOME, timeout=PAID_TIMEOUT["refs"], extra=paid_args(settings.get("ai_gen_prefix") or REVANA))
        out = _result(res.get("text") or "") or {}
        ran = _num(out.get("spent"))
        spent = round(prior + (room if ran is None else ran), 2)   # no amount reported (killed, timed out): count all it could spend
        if out.get("ok") and not out.get("needs_you"):
            _set(key, state="refs_ready", refs=out, spent=spent, folder=out.get("folder") or q.get("folder"),
                 step="The check gate: look at the references, then go on (or stop)", updated=now(), ended=now())
        else:
            _set(key, state="failed", refs=out, spent=spent, step=f"References: {out.get('needs_you') or res.get('error') or 'stopped'}"[:300],
                 updated=now(), ended=now())
    _launch(key, "refs", run, paid=True)
    return {"ok": True}


def go_on(key, settings, worker=None):
    """Step 3: the references are approved: the whole video, within what's left of the cap."""
    with _LOCK:
        return _go_on(key, settings, worker)


def _go_on(key, settings, worker):
    why = _guard(settings)
    if why:
        return {"ok": False, "error": why}
    j = state().get("jobs", {}).get(key)
    again = bool(j) and j.get("state") == "failed" and "video" in j and (j.get("refs") or {}).get("ok")
    if not j or (j.get("state") != "refs_ready" and not again):     # again: a stopped video run goes on (CR-108, 2026-11-28)
        return {"ok": False, "error": "no references are waiting for this job"}
    busy = _tab_busy(j.get("code") or key)
    if busy:
        return {"ok": False, "error": busy}
    cap, spent = _num(j.get("cap")) or 0, _num(j.get("spent")) or 0
    left = round(cap - spent, 2)
    if left <= 0:
        return {"ok": False, "error": f"the cap ({cap:g}) is used up: raise it to go on"}
    _set(key, state="generating", step="Generating every scene from the references", updated=now())

    def run():
        W = worker or __import__("peeak_worker")
        res = W.run(_here(BUILD_PROMPT.format(code=j.get("code"), title=j.get("title"), url=j.get("url"), folder=j.get("folder"), cap=cap,
                                              spent=spent, left=left, topaz=_num((j.get("quote") or {}).get("topaz_credits")) or 0)),
                    what="ai-video", job=j.get("code"), cwd=AI_HOME, timeout=PAID_TIMEOUT["generating"], extra=paid_args(settings.get("ai_gen_prefix") or REVANA))
        out = _result(res.get("text") or "") or {}
        ran = _num(out.get("spent"))
        total = round(spent + (left if ran is None else ran), 2)   # no amount reported: count what was left as spent
        files = [f for f in out.get("files") or [] if isinstance(f, str)]
        topaz = _num(out.get("topaz_spent"))
        if out.get("ok") and files and not out.get("needs_you"):
            _set(key, state="done", video=out, files=files, spent=total, topaz_spent=topaz, step="Done: the videos are in its FULL folder",
                 updated=now(), ended=now())
        else:
            _set(key, state="failed", video=out, spent=total, step=f"Video: {out.get('needs_you') or res.get('error') or 'stopped'}"[:300],
                 updated=now(), ended=now())
    _launch(key, "video", run, paid=True)
    return {"ok": True}


def decline(key):
    j = state().get("jobs", {}).get(key)
    if not j:
        return {"ok": False, "error": "no such AI job"}
    if j.get("state") in ("quoting", "refs", "generating") and key in _running():
        return {"ok": False, "error": "it's running: it stops by itself at the next gate"}
    # a run a closed peeak. left behind can be declined (that's how a dead one is cleared); if it's still going, it isn't stopped
    _set(key, state="declined", step="Declined", updated=now())
    return {"ok": True}


def folder_of(key):
    """The job's folder in AI_VIDEOS (OPTIMUM PRIDE\\AI videos; only there), for Open folder."""
    j = state().get("jobs", {}).get(key) or {}
    f = j.get("folder") or (j.get("quote") or {}).get("folder")
    if not f:
        return None
    f = os.path.realpath(str(f))
    root = os.path.realpath(AI_VIDEOS)
    return f if f.startswith(root + os.sep) and os.path.isdir(f) else None


def is_ai(title):
    """The rule both sides use (BETA 0.05 PR-INTAKE-02): AI as a standalone capital word."""
    return bool(re.search(r"(?<![A-Za-z0-9])AI(?![A-Za-z0-9])", str(title or "")))
