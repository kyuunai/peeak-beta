r"""peeak. engine (Phase 1 of PEEAK\ENGINE_PLAN.md, user 2026-11-22: "a machine inside a machine", so peeak. no longer
waits on a Claude tab for refreshes).

This module is plain peeak. code. It never asks Claude anything itself. review_server.engine_loop() calls tick() every
few seconds, and tick() does what is due:
- Notion sync (every SYNC_S, needs the Notion key in %APPDATA%\peeak\notion.json): the editor's jobs straight from both
  boards into PEEAK\jobs.json (the Jobs tab), no "refresh" request to Claude.
- Job history (%APPDATA%\peeak\history.json, per PC, never shipped): each Status/Stage change, the "posted" date (the
  first time a job's Status became In Review) and the "uploaded" date (the first time its Status or Stage said Uploaded).
- Revisions: a job whose Status turns "In Revision" (the strategist sets it) gets a revision entry. It waits until there
  have been no new comments for revision_wait_min (7) minutes, so every comment lands in one round, and only then is it
  "ready" for the revision worker. Revisions have their own lane: they never count toward max_jobs.
- Status writes: only the Status property, never Stage (user, 2026-11-22), and only to "In Review" (after every video is
  posted). "In Revision" is the strategist's, so peeak. never sets it.

Settings (%APPDATA%\peeak\engine.json): max_jobs 1-10 (default 3), upload_mode "manual" | "auto", keep_awake,
revision_wait_min, auto_revisions (off until we've tested it together).
"""
import json, os, re, time, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
APPDATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak")
SETTINGS = os.path.join(APPDATA, "engine.json")
HISTORY = os.path.join(APPDATA, "history.json")
STATE = os.path.join(APPDATA, "engine_state.json")
SYNC_S = 60                       # Notion: once a minute (2 board queries; Notion allows about 3 requests a second)
DEFAULTS = {"fast_revisions": True, "chrome_profile": "Default", "notes_settle_s": 30, "max_jobs": 2,"upload_mode": "manual", "keep_awake": True, "revision_wait_min": 2, "auto_revisions": False,
            "start_with_windows": False, "notion_every_min": 1, "frameio_project_url": "", "test_codes": [],
            "auto_builds": False, "downloads_dir": "", "max_revisions": 1, "prep_max": 3, "test_next_after": 0, "clip_tab": "Clip jobs", "ai_tab": "AI ads", "tabs_named": False,
            "overnight": False, "night_from": "23:00", "night_to": "07:00", "night_max_jobs": 3, "night_cap": 6,
            "checks": "thorough",   # checks per round (below)
            "paused": False,        # user, 2026-11-23: "pause any peeak. activity for now": nothing runs by itself while True
            "ai_jobs": False,       # AI jobs in peeak. (peeak_ai.py): a free quote first, then only on the user's approval
            "ai_max_jobs": 1,       # AI jobs running at once in peeak., 1-10 (Setup ▸ AI jobs, user 2026-11-27)
            "ai_auto_approve": False,   # approve each new AI quote at its own cap, no click (Setup ▸ AI jobs, user 2026-11-28)
            "ai_auto_at": "",       # when that switch last went on: only quotes made after it are approved by themselves
            "review_url": "",       # Manly Review (the lead's pre-check of finished ads, 2026-12-04): this PC's link, https only
            "ai_queue": [],         # AI jobs waiting for their free quote, oldest first: [{code, title, url}] (ai_queue_tick)
            "cache_cleanup": True, "cache_keep_days": 7,   # peeak_cache.py: unused proxies and frames go after N days
            "engine_start": True,   # Start job builds in peeak.'s own workers (no Claude tab); False = the old request to the tab
            "learn": True,
            "auto_prep": True,      # peeak_engine.intake_tick: every new clip job is downloaded and prepped as it lands (user, 2026-11-24)          # peeak_learn.py: after each fixed revision, a small worker turns the notes into lessons
            "ai_mcp_prefix": "mcp__claude_ai_Higgsfield_AI",   # the Higgsfield connector, as a headless run names it (its balance; Topaz goes through the CLI)
            "ai_gen_prefix": "mcp__claude_ai_Revana",   # the generator since 2026-11-27 (the lead): every AI image and video on Revana
            "broll_source": "picsio"}   # B-roll mainly from (user 2026-11-26): picsio | folder (Setup ▸ B-roll); the other is the fallback
# "checks": Setup ▸ Checks (2026-12-14): express | thorough (balanced/fastest of before read as express); tools\job_limits.py
# reads it too. checks_text() turns it into the build's and the fix round's QA instructions.
import threading as _th
_STATE_LOCK = globals().get("_STATE_LOCK", _th.RLock())          # several revisions or builds at once write the same state file: one writer at a time
HOOKS = {}                         # set by review_server each beat: "prep" (get a revision round ready while its comments settle)
_PREP = globals().get("_PREP", {"running": set()})
_RT = globals().get("_RT", {"last_sync": 0, "sync_error": None, "synced_at": None})


def jload(p, default=None):
    """For showing things: a busy file is read again for ~2 s, a missing or broken one gives default. A read-change-save
    uses peeak_store.edit / load_strict instead, never this (2026-12-04: a failed read saved as empty)."""
    import peeak_store
    return peeak_store.read(p, default)


def jsave(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    # one temp file per writer (2026-11-24: two threads sharing "<file>.tmp" could cut each other's file short, a reader then
    # saw a broken engine record, took it as empty, and the next save wiped builds, preps and notes rounds)
    tmp = f"{p}.{os.getpid()}.{_th.get_ident()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())           # on disk before it replaces the old file: a power cut can't leave it half written
        for i in range(40):
            try:
                os.replace(tmp, p)
                break
            except PermissionError:
                if i == 39:
                    raise
                time.sleep(0.05)
    except BaseException:                  # a failed save takes its temp file away (friends' bug report, 2026-12-01)
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    if p == STATE and time.time() - _BAK["t"] > BAK_EVERY_S:
        _BAK["t"] = time.time()            # a copy at most once a minute: what a broken record comes back from
        try:
            shutil.copyfile(p, p + ".bak.tmp")
            os.replace(p + ".bak.tmp", p + ".bak")
        except OSError:
            pass


_BAK = globals().get("_BAK", {"t": 0})
BAK_EVERY_S = 60


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _paths():
    """peeak_paths: the job folders and the tools' Python, from one place (fix #11)."""
    import peeak_paths
    return peeak_paths


# ---------- settings ----------
def _brain(key, default):
    """A brain L1 setting (tools\\brain_settings.py), e.g. engine.revision_quiet_min from PR-ENGINE-01."""
    try:
        import sys
        tools = os.path.join(os.path.dirname(HERE), "tools")
        if tools not in sys.path:
            sys.path.insert(0, tools)
        from brain_settings import S
        v = S(key, None)
        return default if v is None else v
    except Exception:
        return default


def settings(saved=None):
    """The engine's settings: DEFAULTS, the brain's, then engine.json (or saved: the file as set_settings read it)."""
    s = dict(DEFAULTS)
    s["revision_wait_min"] = _brain("engine.revision_quiet_min", DEFAULTS["revision_wait_min"])   # the brain's value unless set here
    s.update({k: v for k, v in ((jload(SETTINGS, {}) if saved is None else saved) or {}).items() if k in DEFAULTS})
    try:
        s["max_jobs"] = max(1, min(10, int(s["max_jobs"])))
    except (TypeError, ValueError):
        s["max_jobs"] = DEFAULTS["max_jobs"]
    if s["upload_mode"] not in ("manual", "auto"):
        s["upload_mode"] = "manual"
    ru = str(s.get("review_url") or "").strip()
    s["review_url"] = ru if re.match(r"^https://[\w.-]+(:\d+)?(/\S*)?$", ru) else ""
    dd = str(s.get("downloads_dir") or "").strip()
    s["downloads_dir"] = dd if dd and os.path.isabs(dd) else ""
    s["test_codes"] = [str(c).strip().upper() for c in (s.get("test_codes") if isinstance(s.get("test_codes"), list) else [])
                       if re.match(r"^(CR|C)-\d+$", str(c).strip(), re.I)][:20]
    if not re.match(r"^https://(next|app)\.frame\.io/[\w\-/]+$", str(s.get("frameio_project_url") or "")):
        s["frameio_project_url"] = ""          # only a Frame.io project link (it is opened in the browser)
    try:
        s["revision_wait_min"] = max(1, min(60, float(s["revision_wait_min"])))
    except (TypeError, ValueError):
        s["revision_wait_min"] = DEFAULTS["revision_wait_min"]
    try:
        s["notion_every_min"] = max(1, min(60, int(s["notion_every_min"])))
    except (TypeError, ValueError):
        s["notion_every_min"] = DEFAULTS["notion_every_min"]
    try:                                   # new jobs the new-job check preps per run (user via BETA-01, 2026-11-23: "prep 3 as default ... 1-10")
        s["prep_max"] = max(1, min(10, int(s["prep_max"])))
    except (TypeError, ValueError):
        s["prep_max"] = DEFAULTS["prep_max"]
    try:                                   # revisions at once (user, 2026-11-23: "lets add that to revisions too")
        s["max_revisions"] = max(1, min(5, int(s["max_revisions"])))
    except (TypeError, ValueError):
        s["max_revisions"] = DEFAULTS["max_revisions"]
    for k, d in (("night_from", "23:00"), ("night_to", "07:00")):   # overnight builds: the window, HH:MM
        m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", str(s.get(k) or ""))
        s[k] = f"{int(m.group(1)):02d}:{m.group(2)}" if m and int(m.group(1)) < 24 and int(m.group(2)) < 60 else d
    for k, lo, hi in (("night_max_jobs", 1, 10), ("night_cap", 1, 30), ("ai_max_jobs", 1, 10)):
        try:
            s[k] = max(lo, min(hi, int(s[k])))
        except (TypeError, ValueError):
            s[k] = DEFAULTS[k]
    s["overnight"] = bool(s.get("overnight"))
    s["paused"] = bool(s.get("paused"))
    s["ai_jobs"] = bool(s.get("ai_jobs"))
    s["ai_auto_approve"] = bool(s.get("ai_auto_approve"))
    s["engine_start"] = bool(s.get("engine_start"))
    s["learn"] = bool(s.get("learn"))
    s["auto_prep"] = bool(s.get("auto_prep"))
    s["cache_cleanup"] = bool(s.get("cache_cleanup"))
    try:
        s["cache_keep_days"] = max(1, min(60, int(s["cache_keep_days"])))
    except (TypeError, ValueError):
        s["cache_keep_days"] = DEFAULTS["cache_keep_days"]
    if not re.match(r"^mcp__[A-Za-z0-9_\-]+$", str(s.get("ai_mcp_prefix") or "")):
        s["ai_mcp_prefix"] = DEFAULTS["ai_mcp_prefix"]
    s["checks"] = _clean_checks(s.get("checks"))
    if s.get("broll_source") not in ("picsio", "folder"):   # tools\job_limits.py and broll_suggest.py read it (R-BROLL-04)
        s["broll_source"] = "picsio"
    # the two mother tabs' names (Setup ▸ Claude tabs, user 2026-11-27: "whatever tab name we want as long as its existing in
    # claude"); requests go only to the tab of that name. The old built-in names (before 1.0.11, never typed by anyone) give
    # way to the new ones, so no one is sent to a BETA-01 or OPTIMUM PRIDE tab they don't have.
    for k, old in (("clip_tab", "BETA-01"), ("ai_tab", "OPTIMUM PRIDE")):
        v = re.sub(r"[^\w .\-&']+", "", str(s.get(k) or "")).strip()[:40]
        s[k] = DEFAULTS[k] if not v or (v == old and not s.get("tabs_named")) else v
    return s


def set_settings(changes):
    # the file is read strictly and saved under its lock (2026-12-04): a read that failed for a moment gave the defaults,
    # and this save wrote them over every setting the user had made (peeak_store.py)
    import peeak_store
    with peeak_store.edit(SETTINGS, {}) as saved:
        cur = settings(saved)
        before = cur.get("start_with_windows")
        if (changes or {}).get("overnight") and not cur.get("overnight"):   # overnight builds switched on now
            with peeak_store.edit(NIGHT_FILE, {}) as nf:
                nf["enabled_at"] = time.time()
        if (changes or {}).get("ai_auto_approve") and not cur.get("ai_auto_approve"):   # switched on now: older quotes stay manual
            cur["ai_auto_at"] = now()
        for k, v in (changes or {}).items():
            if k in DEFAULTS:
                cur[k] = v
        if "clip_tab" in (changes or {}) or "ai_tab" in (changes or {}):
            cur["tabs_named"] = True           # names someone typed stay as typed, even an old built-in one
        saved.clear()
        saved.update(cur)
    s = settings()
    if bool(s.get("start_with_windows")) != bool(before):
        startup(bool(s.get("start_with_windows")))
    return s


def startup(on):
    """Start with Windows: a shortcut to peeak. in the user's Startup folder (no admin, removed when switched off)."""
    import subprocess, sys
    folder = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup")
    lnk = os.path.join(folder, "peeak.lnk")
    if not on:
        try:
            os.remove(lnk)
        except OSError:
            pass
        return False
    exe = os.path.join(HERE, "app", "peeak.exe")
    if os.path.isfile(exe):
        target, args, wd = exe, "", os.path.dirname(exe)
    else:                                   # the source copy: the venv's pythonw with peeak_app.py
        pyw = os.path.join(HERE, ".venv", "Scripts", "pythonw.exe")
        target, args, wd = (pyw if os.path.isfile(pyw) else sys.executable), f'"{os.path.join(HERE, "peeak_app.py")}"', HERE
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:PEEAK_LNK);$s.TargetPath=$env:PEEAK_T;"
          "$s.Arguments=$env:PEEAK_A;$s.WorkingDirectory=$env:PEEAK_W;$s.Save()")
    env = dict(os.environ, PEEAK_LNK=lnk, PEEAK_T=target, PEEAK_A=args, PEEAK_W=wd)
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], env=env, capture_output=True, timeout=30, creationflags=0x08000000)
    return os.path.isfile(lnk)


# ---------- history ----------
def _has(text, word):
    return bool(re.search(r"(?i)(?<![a-z])" + re.escape(word) + r"(?![a-z])", text or ""))


def jkey(j):
    """One key per Notion page: its 32-hex id, whether it came as an id with dashes, without, or inside a URL."""
    raw = re.sub(r"[^0-9a-f]", "", str(j.get("id") or j.get("url") or "").lower())
    return raw[-32:] if len(raw) >= 32 else (j.get("url") or j.get("title"))


_HIST_LOCK = globals().get("_HIST_LOCK") or _th.RLock()   # fix #8: the sync and the posted watch both rewrote it


def _hist_locked(fn):
    import functools

    @functools.wraps(fn)
    def run(*a, **k):
        with _HIST_LOCK:
            return fn(*a, **k)
    return run


def history(strict=False):
    """The job history. strict (every writer): read with peeak_store.load_strict, so a read that failed for a moment can't be
    saved back as an empty history (2026-12-04)."""
    if strict:
        import peeak_store
        h = peeak_store.load_strict(HISTORY, {"jobs": {}}) or {"jobs": {}}
    else:
        h = jload(HISTORY, {"jobs": {}}) or {"jobs": {}}
    jobs, merged = h.get("jobs") or {}, {}
    for k, e in jobs.items():                    # older entries used other key shapes: fold them into one per page
        nk = jkey({"id": k}) if re.search(r"[0-9a-f]{8}", k or "") else k
        if nk in merged:
            m = merged[nk]
            for f in ("posted", "uploaded", "first_seen"):
                if e.get(f) and (not m.get(f) or str(e[f]) < str(m[f])):
                    m[f] = e[f]
            m["events"] = sorted((m.get("events") or []) + (e.get("events") or []), key=lambda x: x.get("at") or "")[-60:]
        else:
            merged[nk] = e
    h["jobs"] = merged
    return h


def _save_history(h):
    """With the previous good file kept as history.json.bak: what history(strict=True) comes back from when the file is broken."""
    import peeak_store
    peeak_store.save(HISTORY, h, backup=True)


@_hist_locked
def record(jobs, at=None):
    """Compare the jobs from Notion with what history saw last time; note each Status/Stage change and the posted /
    uploaded dates. Returns the list of changes [(code, field, old, new)]."""
    at = at or now()
    h = history(strict=True)
    hj = h.setdefault("jobs", {})
    changes = []
    for j in jobs:
        key = jkey(j)
        if not key:
            continue
        e = hj.setdefault(key, {"code": j.get("code"), "title": j.get("title"), "url": j.get("url"), "board": j.get("board"),
                                "first_seen": at, "events": []})
        e.update(code=j.get("code") or e.get("code"), title=j.get("title") or e.get("title"), url=j.get("url") or e.get("url"))
        for field in ("status", "stage"):
            old, new = e.get(field), j.get(field)
            if new != old:
                if old is not None or e["events"]:
                    e["events"].append({"at": at, "field": field, "from": old, "to": new})
                    e["events"] = e["events"][-60:]
                    changes.append((j.get("code"), field, old, new))
                e[field] = new
        if not e.get("posted") and (_has(j.get("status"), "in review") or _has(j.get("status"), "lead editor review")
                                         or _has(j.get("status"), "strategist review")) and e["events"]:
            e["posted"] = at              # first seen turning In Review (by peeak. or by hand)
        if not e.get("uploaded") and (_has(j.get("status"), "uploaded") or _has(j.get("stage"), "uploaded")) and e["events"]:
            e["uploaded"] = at
    h["updated"] = at
    _save_history(h)
    return changes


@_hist_locked
def backfill(pj):
    """Job history for past work (user, 2026-11-22: "yes fill the job history tab with past work"): every job the job
    lists know, with Posted = its first Frame.io upload on record (the hourly check's first_upload) and Uploaded = the
    job list's uploaded date when it has one. Only fills what's empty; dates from records are marked as such."""
    h = history(strict=True)
    hj = h.setdefault("jobs", {})
    known = list((jload(os.path.join(HERE, "jobs.json"), {}) or {}).get("jobs") or [])
    try:
        known += pj.jobs_claude()[0]
    except Exception:
        pass
    import peeak_key as K
    first = {}                         # {job key (batch + code, from the name the share was read for): first upload}
    for link, e in ((jload(FIO_WATCH, {}) or {}).get("jobs") or {}).items():
        c = pj.code_of((e or {}).get("job"))
        lb = K.label_of((e or {}).get("job"), c)
        fu = str((e or {}).get("first_upload") or "")[:16]
        if lb and fu and (lb not in first or fu < first[lb]):
            first[lb] = fu
    ch = 0
    for j in known:
        key = jkey(j)
        if not key or not j.get("code"):
            continue
        e = hj.get(key)
        if e is None:
            e = hj[key] = {"code": j.get("code"), "title": j.get("title"), "url": j.get("url"), "board": j.get("board"),
                           "first_seen": now(), "events": [], "status": j.get("status"), "stage": j.get("stage")}
            ch += 1
        fu = K.find(first, j.get("title"), j["code"])      # this batch's share only (codes repeat across batches)
        if fu and (not e.get("posted") or fu < str(e["posted"])[:16]):     # the first Frame.io upload on record wins if earlier
            e["posted"], e["posted_from"] = fu, "Frame.io first upload (records)"
            ch += 1
        up = str(j.get("uploaded") or "")[:16]
        if not e.get("uploaded") and up:
            e["uploaded"], e["uploaded_from"] = up, "job list (records)"
            ch += 1
    if ch:
        h["backfilled"] = now()
        _save_history(h)
    return ch


def mark_posted_code(code, at=None, title=None):
    _RT["posted_at"] = time.time()
    nudge("uploaded", follow=(0, 120, 300, 600, 900))     # the user sets the Status right after: catch it within minutes
    return _mark_posted_code(code, at, title)


@_hist_locked
def _mark_posted_code(code, at=None, title=None):
    """The user pressed Uploaded after Approve & post: the posted date (first time only) and an "uploaded_to_frameio" mark
    for this round; returns the job's Notion page so the page can offer "Set Status to In Review"."""
    h = history(strict=True)
    # this job: its code AND, with a project name or title, its batch (2026-12-04: the last entry with the code won, so posting
    # Batch 44's CR-036 marked Batch 48's as posted). Two batches and nothing to tell them apart: nothing is marked.
    import peeak_key as K
    hits = [(key, e) for key, e in (h.get("jobs") or {}).items() if K.same_code(e.get("code"), code)]
    if title and K.batch(title):
        hits = [(key, e) for key, e in hits if K.batch(e.get("title")) in (K.batch(title), None)]
    if len({K.batch(e.get("title")) for _, e in hits} - {None}) > 1:
        return {"ok": False, "notion": None, "error": f"two batches have {code}: say which project was uploaded"}
    if not hits:
        return {"ok": True, "notion": None, "note": "this job isn't in the history yet (the next Notion read adds it)"}
    key, e = hits[-1]
    if not e.get("posted"):
        e["posted"] = at or now()
    e.setdefault("frameio_posts", []).append(at or now())
    e["frameio_posts"] = e["frameio_posts"][-20:]
    _save_history(h)
    with _STATE_LOCK:
        st = _state()                 # a fixed revision that's now posted is over on our side
        r = (st.get("revisions") or {}).get(key)
        if r and r.get("state") == "done":
            r["posted"] = at or now()
            jsave(STATE, st)
    return {"ok": True, "notion": e.get("url"), "posted": e.get("posted"), "status": e.get("status")}


# ---------- claims: one producer per job (PR-ENGINE-01 step 0) ----------
CLAIMS = os.path.join(HERE, "engine", "claims")


def handles(code, ai=False):
    """Does the engine fix this job's revisions? Only with auto_revisions on, never an AI job (they ask first), and while
    testing only the codes in test_codes (empty = every clip job)."""
    s = settings()
    if not s.get("auto_revisions") or ai or not code:
        return False
    tc = [c.strip().upper() for c in (s.get("test_codes") or []) if str(c).strip()]
    return not tc or code.upper() in tc


BOOT = globals().get("BOOT") or f"{os.getpid()}-{int(time.time() * 1000)}"   # this peeak. run (kept across reloads)


def _mine(r):
    """A row started by this peeak. run. A pid alone isn't enough: Windows reuses pids, so after a restart a dead round could
    share the new run's pid and look alive forever (scan 2026-11-25, E9). Rows from before the token keep the pid check."""
    return r.get("pid") == os.getpid() and r.get("boot", BOOT) == BOOT


def claim(code, why, owner=None, title=None):
    """owner ("revision", "notes", "build"): release(code, owner) then only removes a claim that is still its own, so a notes
    round ending can't delete the claim a revision round took meanwhile (stress-test review 2026-11-25). title: the job's
    Notion name or project, kept in the claim so a reader can tell which batch's job holds it (2026-12-04)."""
    os.makedirs(CLAIMS, exist_ok=True)
    jsave(os.path.join(CLAIMS, f"{code}.json"), {"code": code, "by": "peeak. engine", "pid": os.getpid(), "boot": BOOT, "at": now(), "why": why,
                                                 "owner": owner, **({"title": str(title)} if title else {})})


def _claim_by(code):
    """Who holds the job's claim ("peeak. engine", a tab ...), or "" when nobody does."""
    p = os.path.join(CLAIMS, f"{code}.json")
    if not os.path.isfile(p):
        return ""
    return str((jload(p, {}) or {}).get("by") or "someone")


def _busy_names():
    """What something in this peeak. is writing right now (a notes round, a build, a prep), as names that carry the job's batch
    when it's known (a project or Notion name, a "batch44|CR-036" key): compare them with peeak_key.match / same."""
    names = [p for p in _NOTES["running"] if p]
    names += [r.get("project") or r.get("title") or r.get("code") for r in notes_view() if r.get("state") == "working" and _mine(r)]
    names += [_label(b.get("title"), b.get("code")) for b in builds_view() if b.get("state") == "working" and _mine(b)]
    names += list(_INTAKE["running"])
    return [n for n in names if n]


def _label(title, code):
    import peeak_key as K
    return K.label_of(title, code)


def _codes_of(keys):
    import peeak_key as K
    return {K.split(k)[1] for k in keys} - {None}


def busy_job(code, title=None):
    """Is this job (its batch + code) being written by this peeak. now? A busy name without a batch counts for every batch."""
    import peeak_key as K
    return any(K.match(n, title, code) for n in _busy_names())


def _codes_busy():
    """The codes of the jobs whose project something in this peeak. is writing right now: a notes round, a build, a prep
    (by code: the engine's own checks hold off every batch of a code while one is written)."""
    import peeak_key as K
    return {K.split(n)[1] for n in _busy_names()} - {None}


def clean_dead():
    """Rounds and builds marked "working" by a peeak. process that's gone (closed, crashed, restarted) are never left
    looking busy (2026-11-24: CR-007 and CR-019 showed "working" for an hour after a restart, blocking the user's note).
    With auto revisions on, a cut-off round runs again once (resumed); otherwise it stops with Run again in Control."""
    for key, r in list((_state().get("revisions") or {}).items()):
        if r.get("state") != "working" or _mine(r):
            continue
        if int(r.get("resumed") or 0) < 1:
            _set_rev(key, state="ready", resumed=int(r.get("resumed") or 0) + 1, result=None, pid=None,
                     step="peeak. closed during the fix: it runs again by itself")
        else:
            _set_rev(key, state="failed", ended=now(), pid=None, step="Stopped: peeak. closed during the fix; press Run again in Control")
        _mem(r.get("code"), "revision", "The fix was cut off by peeak. closing", r.get("title"))


def release(code, owner=None):
    p = os.path.join(CLAIMS, f"{code}.json")
    if owner:
        held = (jload(p, {}) or {}).get("owner")
        if held and held != owner:
            return                         # someone else's claim now (a revision round took it): leave it
    try:
        os.remove(p)
    except OSError:
        pass


def claimed(code, title=None):
    """Read by review_server's Frame.io auto-fix and by autofix_watch.py: a claimed job's notes are the engine's.
    title (a project or Notion name): only when the claim is this batch's job; a claim that doesn't say its batch counts for
    every batch of the code. Without title (the engine itself, before it claims): any claim on the code, since the claim file
    is one per code (2026-12-04)."""
    p = os.path.join(CLAIMS, f"{code}.json")
    if not code or not os.path.isfile(p):
        return False
    if not title:
        return True
    import peeak_key as K
    held = (jload(p, {}) or {}).get("title")
    return not held or K.same(held, title) or not (K.batch(held) and K.batch(title))


# ---------- revisions ----------
_LIVE = globals().get("_LIVE", {})   # (kind, key) -> {"t": last disk write, "kw": steps not on disk yet}
LIVE_KEYS = {"step", "actions"}
LIVE_WRITE_S = 15


def _live(kind, key, kw):
    """A round's step line changes on every tool call; each change rewrote the whole engine record (self-diagnosis
    2026-11-25, fix #8). Step-only updates now stay in memory (_state lays them over what it reads) and reach the disk
    at most every LIVE_WRITE_S, or with the next real update. True when this one stayed in memory."""
    k = (kind, key)
    if not kw or not set(kw) <= LIVE_KEYS:
        _LIVE.pop(k, None)
        return False
    rec = _LIVE.setdefault(k, {"t": 0, "kw": {}})
    if time.time() - rec["t"] < LIVE_WRITE_S:
        rec["kw"].update(kw)
        try:                               # the pot wakes on file changes; a step kept in memory wakes it here
            (HOOKS.get("poke") or (lambda: None))()
        except Exception:
            pass
        return True
    rec.update(t=time.time(), kw={})
    return False


def _overlay(d):
    for (kind, key), rec in list(_LIVE.items()):
        row = (d.get(kind) or {}).get(key)
        if row is not None and rec.get("kw"):
            row.update(rec["kw"])
    return d


class StateUnreadable(RuntimeError):
    pass


def _state():
    """The engine's record. A file that exists but won't read (mid-save, busy) is read again for up to ~2 s; if it still
    won't, this raises instead of handing back an empty record, so no caller can save the emptiness over real work."""
    if not os.path.isfile(STATE):
        return {"revisions": {}}
    broken = True
    for i in range(40):
        try:
            with open(STATE, encoding="utf-8-sig") as f:
                d = json.load(f)
            if isinstance(d, dict):
                d.setdefault("revisions", {})
                return _overlay(d)
        except OSError:
            broken = False                 # locked or busy, not broken: never swap it for the backup
        except ValueError:
            pass
        time.sleep(0.05)
    if broken:
        d = _restore_state()
        if d is not None:
            return d
    raise StateUnreadable(f"the engine record {STATE} won't read: left as it is")


def _restore_state():
    """The record reads but isn't valid JSON for 2 s (cut short, or garbage): it's kept aside as engine_state.broken-<time>
    .json and the backup (at most a minute old) takes its place, so the engine works again instead of stopping on every
    beat (self-diagnosis 2026-11-25, fix #6). None when there's no good backup."""
    bak = jload(STATE + ".bak", None)
    if not isinstance(bak, dict):
        return None
    with _STATE_LOCK:
        try:
            os.replace(STATE, STATE.replace(".json", "") + time.strftime(".broken-%Y%m%d-%H%M%S.json"))
        except OSError:
            return None
        jsave(STATE, bak)
    import glob as _g
    for old in sorted(_g.glob(STATE.replace(".json", "") + ".broken-*.json"))[:-5]:   # keep the newest 5 (scan E11)
        try:
            os.remove(old)
        except OSError:
            pass
    bak.setdefault("revisions", {})
    _RT["record_restored"] = now()
    _ping("peeak. repaired its record", "Its engine record was broken, so it came back from the backup made a minute "
          "earlier. A step from that last minute may run again.", "warn")
    return bak


def revisions_update(jobs, comment_count=None, t=None):
    with _STATE_LOCK:
        return _revisions_update(jobs, comment_count, t)


def _revisions_update(jobs, comment_count=None, t=None):
    """Keep one revision entry per job whose Status is In Revision. comment_count(job) -> the number of comments seen on
    its newest Frame.io version, or None when peeak. can't see them yet; each change restarts the quiet timer.
    An entry is "waiting" until there have been no new comments for revision_wait_min, then "ready"."""
    t = t or time.time()
    wait = settings()["revision_wait_min"] * 60
    st = _state()
    revs = st.setdefault("revisions", {})
    live = set()
    for j in jobs:
        key = jkey(j)
        if not key:
            continue
        if not _has(j.get("status"), "in revision"):
            continue
        live.add(key)
        r = revs.get(key)
        if r and r.get("state") in ("working", "done", "failed"):
            continue              # this round is being fixed or is fixed: a new round starts only after Status leaves In Revision
        if r and not r.get("engine") and handles(j.get("code"), bool(j.get("ai"))):
            r["engine"] = True    # auto-fix was switched on (or this job added to the test list) while it waited
            claim(j.get("code"), "In Revision: the engine fixes this round", owner="revision", title=j.get("title"))
        n = comment_count(j) if comment_count else None
        if not r:
            r = revs[key] = {"code": j.get("code"), "title": j.get("title"), "url": j.get("url"), "since": t,
                             "last_change": t, "comments": n, "state": "waiting", "ai": bool(j.get("ai")),
                             "engine": handles(j.get("code"), bool(j.get("ai")))}
            if r["engine"]:
                claim(j.get("code"), "In Revision: the engine fixes this round", owner="revision", title=j.get("title"))
        if j.get("frame_link"):
            r["frame_link"] = j["frame_link"]
        if r.get("state") == "waiting":
            if n is not None and n != r.get("comments"):
                r.update(comments=n, last_change=t)
            # ready after the quiet wait, once its comments were read at least once (no share link known: time alone)
            if t - float(r.get("last_change") or t) >= wait and (r.get("read_at") or not r.get("frame_link")):
                r["state"] = "ready"
    for key, r in list(revs.items()):
        if key in live:
            continue
        if r.get("state") in ("waiting", "ready", "done", "failed"):
            # waiting/ready: the Status moved on before we started; done/failed: the round is over (back to In Review),
            # so the next In Revision is a new round
            if r.get("engine"):
                release(r.get("code"), owner="revision")
            del revs[key]
    st["revisions"] = revs
    jsave(STATE, st)
    return st["revisions"]


FIO_WATCH = os.path.join(os.path.expanduser("~"), ".claude", "manly-frameio-watch.json")
FIO_EVERY_S = 60                  # while a revision waits, its share is read again every minute (was 2.5; the user,
                                  # 2026-11-25: "no more hourly checks ... as fast as possible")
_FIO = globals().get("_FIO", {"last": {}})
_FIO.setdefault("busy", {})              # {share link: when its read took the slot}: up to the reader's slots at once
if not isinstance(_FIO["busy"], dict):     # a set before 2026-11-28 (it survives the in-place reload)
    _FIO["busy"] = {k: time.time() for k in _FIO["busy"]}
_FIO_LOCK = globals().get("_FIO_LOCK") or _th.Lock()
FIO_SLOT_MAX_S = 1200   # a read holding its slot longer never came back (the app itself gives up at 18 min, peeak_app.FIO_READ_MAX_S)


def _fio_slot(reader, link):
    """Take a reader slot for this share: its start time, or False. Never the same share twice, never more reads than the
    app's reader runs at once (peeak_app.frameio_read.slots; 1 for an app started before 2026-11-26). The pollers ask in
    priority order each beat (a waiting revision's comments, then a posted video, then In Review shares). A slot held past
    FIO_SLOT_MAX_S is freed, with one ping (Clip jobs tab, 2026-11-28: two reads that never came back stopped every read
    from 21:14 to 21:50, and CR-053's comments came in late)."""
    stuck = []
    with _FIO_LOCK:
        busy, t = _FIO["busy"], time.time()
        for k, since in list(busy.items()):
            if t - since > FIO_SLOT_MAX_S:
                busy.pop(k, None)
                stuck.append((k, since))
        took = not (link in busy or len(busy) >= int(getattr(reader, "slots", 1) or 1))
        if took:
            busy[link] = t
            _FIO["since"] = now()
    for k, since in stuck:
        at = time.strftime("%H:%M", time.localtime(since))
        _health("frameio", False, f"the reader got stuck on {k} (since {at}): its slot is free again")
        _ping("Frame.io reader stuck", f"A Frame.io read hasn't come back since {at} ({k}): it's skipped and the other shares "
              "are read again. If this keeps happening, restart peeak.", "warn")
    return t if took else False


def _fio_done(link, t=None):
    """t: the start time _fio_slot gave. A read freed as stuck that comes back late doesn't free a newer read of the same share."""
    with _FIO_LOCK:
        if t is None or _FIO["busy"].get(link) == t:
            _FIO["busy"].pop(link, None)


def count_comments(assets):
    """Comments on the newest version's uploads of a share read: the "#n" lines (the same count the Jobs tab uses)."""
    ver = lambda n: int((re.search(r"(?i)(?<![a-z0-9])v(\d+)(?![0-9])", n or "") or [0, 1])[1])
    named = [a for a in assets or [] if isinstance(a, dict)]
    if not named:
        return 0
    # the current files: Frame.io's older versions are read as "<file> [Vn]" (CR-051, 2026-11-28: their "V3" counted as newest)
    cur = [a for a in named if not re.search(r" \[V\d+\]$", a.get("name") or "")] or named
    top = max(ver(a.get("name")) for a in cur)
    return sum(len(re.findall(r"(?m)^#\d+\s*$", a.get("comments") or "")) for a in cur if ver(a.get("name")) == top)


FIO_READS = os.path.join(HERE, "cache", "frameio_reads.json")   # the engine's own reads (one writer: this file)


def save_share(link, title, res):
    """Keep the read in peeak.'s own file (the hourly check owns manly-frameio-watch.json; two writers of one file lose
    each other's changes: the BETA-01 session, 2026-11-22). fio_watch() lays these over the watch file for every reader.
    Read strictly and saved under the file's lock (2026-12-04): two reads finishing together each saved the file as they had
    read it, and the later one dropped the other's comments; a read that failed for a moment saved every share as gone."""
    import peeak_store
    with peeak_store.edit(FIO_READS, {}) as w:
        _save_share(w, link, title, res)


def _save_share(w, link, title, res):
    e = w.setdefault("jobs", {}).setdefault(link, {"job": title})
    e["job"] = e.get("job") or title
    ups = e.setdefault("uploads", {})
    atts = e.setdefault("attachments", {})   # {upload: [{n, name, url}]}: files attached to its comments (B8, 2026-11-25)
    shown = {a.get("name") for a in res.get("assets") or [] if isinstance(a, dict) and a.get("name")}
    if shown and not res.get("partial"):   # a whole read: a name it no longer shows was renamed or is "<file> [Vn]" now
        for k in [k for k in ups if k not in shown]:   # (CR-051, 2026-11-28: kept, they showed every comment twice)
            ups.pop(k, None)
            atts.pop(k, None)
        e["whole_read"] = now()
    for a in res.get("assets") or []:
        if isinstance(a, dict) and a.get("name") and a.get("comments") not in (None, "card not found", "(comment panel not read)"):
            ups[a["name"]] = a["comments"]
            if isinstance(a.get("attachments"), list):
                atts[a["name"]] = [x for x in a["attachments"] if isinstance(x, dict) and x.get("url")]
    e["peeak_read"] = now()


def fio_watch(watch_path=FIO_WATCH):
    """The Frame.io watch file with peeak.'s own reads laid over it: for each share, peeak.'s uploads win when its read is
    newer than the hourly check's last_check. Read-only: neither file is written here."""
    w = jload(watch_path, {}) or {}
    mine = (jload(FIO_READS, {}) or {}).get("jobs") or {}
    if not mine:
        return w
    last = str(w.get("last_check") or "")[:16]
    jobs = dict(w.get("jobs") or {})
    for link, e in mine.items():
        cur = dict(jobs.get(link) or {"job": e.get("job")})
        if str(e.get("peeak_read") or "")[:16] >= last or link not in jobs:
            ups = dict(cur.get("uploads") or {}) if not e.get("whole_read") else {}   # after a whole read, its names are the share
            ups.update(e.get("uploads") or {})
            cur["uploads"], cur["peeak_read"] = ups, e.get("peeak_read")
            cur["attachments"] = dict(cur.get("attachments") or {}, **(e.get("attachments") or {}))
        jobs[link] = cur
    return dict(w, jobs=jobs)


def _read_share(reader, key, link, title, t=None):
    try:
        res = reader(link) or {}
        if res.get("error"):
            raise RuntimeError(res["error"])
        save_share(link, title, res)
        n = count_comments(res.get("assets"))
        with _STATE_LOCK:                  # read, change, save as one step: no other writer in between
            st = _state()
            r = (st.get("revisions") or {}).get(key)
            if r and r.get("state") == "waiting":
                if n != r.get("comments"):
                    r.update(comments=n, last_change=time.time())   # not t: that's the slot's start, _fio_done needs it
                r["read_at"], r["read_error"], r["read_fail_since"] = now(), None, None
                jsave(STATE, st)
        _health("frameio", True, f"{title or link}: {n} comment(s)")
    except Exception as e:
        _health("frameio", False, f"{title or link}: {e}")
        stuck = None
        with _STATE_LOCK:
            st = _state()
            r = (st.get("revisions") or {}).get(key)
            if r:
                r["read_error"] = str(e)[:200]
                r["read_fail_since"] = r.get("read_fail_since") or time.time()
                if time.time() - float(r["read_fail_since"]) > 1800 and not r.get("read_fail_pinged"):
                    r["read_fail_pinged"] = True
                    r["read_at"] = r.get("read_at") or now()   # the quiet wait alone decides from here (review 2026-11-25)
                    stuck = r.get("code")
                jsave(STATE, st)
        if stuck:
            _ping(f"{stuck}: can't read its Frame.io share", f"For 30 min peeak. couldn't read the share ({str(e)[:120]}). The round "
                  "goes on by the quiet wait alone; check the share link in Notion.", "warn")
    finally:
        _fio_done(link, t)


# ---------- always in sync (user, 2026-11-24: "automatically sync Peak to everything. No lapses ... once frame.io gets an
# update ... or in the Notion, something gets put from nothing to in review, automatically put that job here in Peak to in
# review") ----------
POSTED_EVERY_S = 60               # a built job's Frame.io share is read every minute until something is posted on it
_POSTED = globals().get("_POSTED", {"last": {}})


def read_only_tick(pj, reader=None):
    """What still runs while peeak. is paused: reading, never working. Notion's statuses, the Frame.io shares (comments on a
    waiting revision, a video posted for a built job) and the revision timers' state. No build, fix, prep or post starts."""
    out = sync(pj)
    try:
        poll_comments(pj, reader)
    except Exception as e:
        _RT["poll_error"] = str(e)[:200]
    try:
        poll_posted(pj, reader)
    except Exception as e:
        _RT["posted_error"] = str(e)[:200]
    try:
        revisions_tick()
    except Exception:
        pass
    try:
        notes_tick()
    except Exception as e:
        _RT["notes_error"] = str(e)[:200]
    return out


def posted_view():
    """{job key (peeak_key.label, "batch44|CR-036"): when peeak. saw a video posted on its Frame.io share} for jobs Notion still
    has before In Review. Marks saved before 2026-12-04 are keyed by the bare code (peeak_key.find reads both)."""
    return dict(_state().get("posted") or {})


def _built(code, title=None):
    """The job has been built (a finished engine build, or the producer's hand-over file): posting it is the next step."""
    import peeak_key as K
    if any(b.get("code") == code and b.get("state") == "done" and (not title or not b.get("title") or K.same(b["title"], title))
           for b in builds_view()):
        return True
    d = _job_dir(code, title)
    return bool(d and os.path.isfile(os.path.join(d, "_analysis", "studio", "HANDOVER.json")))


def poll_posted(pj, reader):
    """For each built job Notion still has as new or in progress, read its Frame.io share every POSTED_EVERY_S (one read at a
    time, in peeak.'s own window): a video on it means the user posted it, so the job moves to In Review right away and
    Notion is read again now and over the next few minutes (the Status change usually follows)."""
    if not reader:
        return
    import peeak_key as K
    jobs = (jload(os.path.join(HERE, "jobs.json"), {}) or {}).get("jobs") or []
    posted = posted_view()
    for j in jobs:
        code, link = j.get("code"), j.get("frame_link")
        if not code or not link or j.get("kind") not in ("new", "doing") or K.find(posted, j.get("title"), code) is not None or j.get("ai"):
            continue
        if time.time() - _POSTED["last"].get(jkey(j), 0) < POSTED_EVERY_S or not _built(code, j.get("title")):
            continue                       # (timed per Notion page: two batches of one code are two jobs)
        t = _fio_slot(reader, link)
        if not t:
            return
        _POSTED["last"][jkey(j)] = time.time()
        _th.Thread(target=_read_posted, args=(reader, code, link, j.get("title"), t), name="frameio-posted", daemon=True).start()
        return


REVIEW_EVERY_S = 300              # an In Review job's share: every 5 min (a waiting revision's share stays every minute)
REVISION_READ_S = 120             # an In Revision job whose round isn't waiting (fixed, or not the engine's): every 2 min
_REVIEW = globals().get("_REVIEW", {"last": {}})


def poll_review(pj, reader):
    """Every job In Review or In Revision (not AI) has its Frame.io share read about once a minute, one read at a time in
    peeak.'s own window, oldest read first, so a reviewer's comment reaches peeak. within a minute or two instead of at
    the next hourly check (the user, 2026-11-25: "no more hourly checks ... check frame.io every single minute").
    The auto-fix and the revision rounds take it from there."""
    if not reader:
        return
    jobs = (jload(os.path.join(HERE, "jobs.json"), {}) or {}).get("jobs") or []
    due = []
    for j in jobs:
        code, link = j.get("code"), j.get("frame_link")
        if not code or not link or j.get("ai") or j.get("kind") not in ("review", "lead_review", "strat_review", "revision"):
            continue
        last = _REVIEW["last"].get(link, 0)     # per share (each batch's job has its own), not per code
        if time.time() - last >= (REVIEW_EVERY_S if j.get("kind") != "revision" else REVISION_READ_S):
            due.append((last, code, link, j.get("title")))
    if not due:
        return
    last, code, link, title = min(due)
    t = _fio_slot(reader, link)
    if not t:
        return
    _REVIEW["last"][link] = time.time()

    def go():
        try:
            res = reader(link) or {}
            if not res.get("error"):
                save_share(link, title, res)
                _RT.setdefault("review_reads", {})[code] = now()
                _health("frameio", True, f"{code}: read")
            else:
                _RT.setdefault("review_read_errors", {})[code] = str(res.get("error"))[:160]
                _health("frameio", False, f"{code}: {res.get('error')}")
        except Exception as e:
            _RT.setdefault("review_read_errors", {})[code] = f"{e.__class__.__name__}: {e}"[:160]
            _health("frameio", False, f"{code}: {e.__class__.__name__}: {e}")
        finally:
            _fio_done(link, t)
    _th.Thread(target=go, name="frameio-review", daemon=True).start()


def _read_posted(reader, code, link, title, t=None):
    try:
        res = reader(link) or {}
        if res.get("error"):
            raise RuntimeError(res["error"])
        save_share(link, title, res)
        names = [a.get("name") for a in res.get("assets") or [] if isinstance(a, dict) and a.get("name")]
        if names:
            seen_posted(code, title, names)
        _health("frameio", True, f"{code}: posted check")
    except Exception as e:
        _RT["posted_error"] = f"{code}: {e}"[:200]
        _health("frameio", False, f"{code}: {e}")
    finally:
        _fio_done(link, t)


def seen_posted(code, title=None, names=()):
    """The job's video is on Frame.io: In Review in peeak. now (Notion catches up on its own Status change). Kept under the
    job's batch + code (peeak_key.label_of): Batch 48's CR-036 posted doesn't move Batch 44's."""
    import peeak_key as K
    with _STATE_LOCK:
        st = _state()
        p = st.setdefault("posted", {})
        if K.find(p, title, code) is not None:
            return False
        p[K.label_of(title, code)] = {"at": now(), "files": list(names)[:10], **({"title": title} if title else {})}
        jsave(STATE, st)
    nudge("posted on Frame.io", (0, 60, 180, 420))
    _ping(f"{code} is on Frame.io", "peeak. saw the video on its Frame.io share: it's in In Review now.", "info")
    _mem(code, "status", f"Posted on Frame.io ({', '.join(list(names)[:3])}): moved to In Review", title)
    return True


def prune_posted(js):
    """Once Notion has moved a posted job on (In Review, In Revision, Ready for Upload, Done), Notion decides its tab again."""
    import peeak_key as K
    early = [j for j in js or [] if j.get("code") and j.get("kind") in ("new", "doing")]
    with _STATE_LOCK:
        st = _state()
        p = st.get("posted") or {}
        # a mark stays while its own job (same code, same batch when both say one) is still new or in progress in Notion
        gone = [k for k in p if not any(K.match(k, j.get("title"), j.get("code")) for j in early)]
        for c in gone:
            p.pop(c, None)
        if gone:
            jsave(STATE, st)
    return gone


def poll_comments(pj, reader):
    """While a revision waits, read its Frame.io share every FIO_EVERY_S in peeak.'s own window (one at a time), so the
    7-minute quiet timer restarts on every new comment."""
    if not reader:
        return
    import peeak_key as K
    links = {k: v.get("link") for k, v in (pj.frameio() or {}).items()}     # keyed by batch + code (peeak_key.label)
    for key, r in (_state().get("revisions") or {}).items():
        if r.get("state") != "waiting":
            continue
        link = r.get("frame_link") or K.find(links, r.get("title"), r.get("code"))
        if not link or time.time() - _FIO["last"].get(key, 0) < FIO_EVERY_S:
            continue
        t = _fio_slot(reader, link)
        if not t:
            continue
        _FIO["last"][key] = time.time()
        _th.Thread(target=_read_share, args=(reader, key, link, r.get("title"), t), name="frameio-read", daemon=True).start()


# ---------- the revision worker (PR-ENGINE-01: V1 in place, no questions) ----------
REV_PROMPT = """You are the producer of a headless PR-ENGINE-01 revision round, started by peeak.'s engine (no chat, no user to ask).
Job: {code} · Notion name: {title}
Notion page: {url}
Frame.io share with the strategist's comments: {link}
The job's Notion Status is "In Revision" and its comments have been quiet for {wait} minutes: that is the go (PR-ENGINE-01 step 1).
Follow BETA 0.05 card PR-ENGINE-01 exactly: claim already taken by peeak. (PEEAK\\engine\\claims\\{code}.json), fix the CapCut V1
project IN PLACE (quick_fix --write --in-place; read hand edits first), instant lane by default, the editor agent only for
judgement notes with "FIX mode: V1 in place, PR-ENGINE-01", no questions (decide from the strategist profile and list each
as "Decided for you"), never write to Notion or Frame.io, never export.
The round's folder is <job folder>\\_analysis\\studio\\R<n>_engine: its debug notes, stills and engine_result.json go there.
The project to fix in place is this job's NEWEST CapCut version: a job from before the engine has v2, v3... (e.g. "<name> v4");
fix that one, never an older one ("V1" in the card means the job's one working project).
peeak. notes on that version that carry the same Frame.io comments (text starting "[Frame.io auto-fix") are this round's notes
(BETA 0.05 PR-REVISION-05). The MOMENT each one is fixed, before the reviews and QA, reply on it via POST
http://127.0.0.1:{port}/api/notes/update {{"project": "<preview project name>", "id": "<note id>", "status": "working",
"progress": {{"text": "fixed, in QA"}}, "reply": "<what you did, one plain sentence>"}}; once QA passes set each "done" with its reply.
A note you can't do (only what nobody but the user can provide: a sign-in, a file only they have, an always-ask topic; every craft
choice is yours, decided and listed) ends {{"status": "open", "reply": "<why>"}}: never skipped, never
"accepted" against a reviewer's "I won't accept". peeak. answers any note you leave untouched for you, as not done.
The preview projects and their notes are in PEEAK\\previews\\<project>\\notes.json. After the fix, re-render that version's previews
(PEEAK\\review_render.py "<project>").
{stock}
{standing}{answer}{prep}{brief}
If CapCut is open with this project, stop and say so (needs_you). Check again (tasklist) before each write and before QA: if CapCut
opened meanwhile, wait for it to close (up to 10 min), then stop with needs_you; never write or check a project while CapCut is open.
At the very end print exactly one line (the same JSON you save as engine_result.json):
ENGINE_RESULT {{"ok": true|false, "notes_done": [...], "needs_you": "<reason>" or null, "options": ["2-4 short answers the user can tap, when needs_you"], "upload": "all" (the full hook set, every revision: carry each note to every hook it applies to),
"decided": [{{"what": "...", "why": "...", "from": "..."}}], "project": "<the V1 CapCut project name>", "round": "R<n>"}}"""
_WORK = globals().get("_WORK", {"keys": set()})               # the revision rounds running now (up to max_revisions)


def _capcut_open():
    """Is CapCut running? If Windows can't tell (tasklist failed), the last answer stands, and with none it counts as open:
    a write with CapCut open can be overwritten (review 2026-11-25)."""
    try:
        import subprocess
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/NH"], capture_output=True, text=True, timeout=20,
                             creationflags=0x08000000).stdout
        _RT["capcut_seen"] = "capcut.exe" in out.lower()
        return _RT["capcut_seen"]
    except Exception:
        return _RT.get("capcut_seen", True)


def _set_rev(key, **kw):
    if _live("revisions", key, kw):
        return dict(kw)
    with _STATE_LOCK:
        st = _state()
        r = (st.get("revisions") or {}).get(key)
        if r is not None:
            r.update(kw)
            jsave(STATE, st)
        return r


def _mem(code, kind, text, title=None, **facts):
    """Remember it in the job's persistent memory (peeak_memory.py, user 2026-11-23); never stops the work if it can't."""
    try:
        import peeak_memory, peeak_standing
        peeak_memory.record(code, kind, text, title=title, strategist=peeak_standing.strategist_of(title) if title else None, **facts)
    except Exception:
        pass


def _ping(title, text, level, tg=None, project=None):
    """project: the preview project a round finished on. With it the notifier knows the round ("CR-007|v3") and pings
    once per round: its own "Fix ready" (notes seen done) and this line no longer both ping (self-diagnosis
    2026-11-25, fix #4: 7 rounds pinged twice). Only for "done": a question after a partial fix still pings."""
    try:
        import peeak_notify
        peeak_notify.post(title, text, level, _code_in(project), project if level == "done" else None,
                          "peeak", None, tg)
    except Exception:
        pass


def _result_file(code, since=None, title=None):
    """<job>\\_analysis\\studio\\R<n>_engine\\engine_result.json (PR-ENGINE-01 step 6), the newest one written after the
    round began."""
    import glob
    files = [f for d in _job_dirs(code, title) for f in glob.glob(os.path.join(d, "_analysis", "studio", "R*_engine", "engine_result.json"))]
    files = [f for f in files if not since or os.path.getmtime(f) >= float(since)]
    if not files:
        return None
    return jload(max(files, key=os.path.getmtime), None)


def _run_revision(key, r):
    import peeak_worker as W
    code, t_run = r.get("code"), time.time()
    try:
        _set_rev(key, state="working", started=now(), pid=os.getpid(), boot=BOOT, step="Claude is reading the notes and the project")
        _mem(code, "revision", "Revision round started (Frame.io notes)", r.get("title"))
        steps = {"n": 0}

        def on(ev):                        # a short live line for the pot: the last thing the worker said or ran
            if ev.get("type") == "assistant":
                for c in (ev.get("message") or {}).get("content") or []:
                    if c.get("type") == "tool_use":
                        steps["n"] += 1
                        nm = c.get("name") or ""
                        inp = c.get("input") or {}
                        what = inp.get("description") or inp.get("command") or inp.get("file_path") or nm
                        _set_rev(key, step=f"{nm}: {str(what)[:120]}", actions=steps["n"])
        res = W.run(REV_PROMPT.format(code=code, title=r.get("title"), url=r.get("url"), link=r.get("frame_link") or "(see the Frame.io watch)",
                                      wait=int(settings()["revision_wait_min"]), port=_port(), stock=stock_text(code),
                                      standing=_standing(code, r.get("title")), answer=_answer_text(r), prep=_prep_text(r),
                                      brief=_brief_text(code, r.get("title"))) + _retry_text(r.get("auto_retries"), r.get("last_stop"))
                    + _where(code, r.get("title"))
                    + _fast()[0] + checks_text("revision"),
                    what="revision", job=code, timeout=3 * 3600, on_line=on, extra=["--permission-mode", "auto"], finish="ENGINE_RESULT",
                    model=_fast()[1] or ("sonnet" if r.get("prep_all_quick") and not r.get("answer") else None), env=_fast()[2])
        txt = res.get("text") or ""
        out, i = None, txt.rfind("ENGINE_RESULT")
        if i >= 0 and "{" in txt[i:]:
            try:
                out, _ = json.JSONDecoder().raw_decode(txt[txt.index("{", i):])
            except ValueError:
                out = None
        if not isinstance(out, dict):      # the line got lost (or wasn't an object): the card saves the same JSON in the round folder
            out = _result_file(code, since=t_run, title=r.get("title"))
        out = out if isinstance(out, dict) else None   # this run's file only (an earlier try's would be read as this one's)
        _count_standing(out)
        if res.get("limited"):
            _set_rev(key, state="ready", step="Paused: Claude's usage limit is reached; it resumes when the limit resets")
            _ping(f"{code}: revision paused", "Claude's usage limit is reached on this account; peeak. picks it up again later.", "warn")
            return
        ok = bool(out and out.get("ok") and not out.get("needs_you"))
        nd = out.get("notes_done") if out else None
        if isinstance(nd, list):
            out["notes_done_n"] = len(nd)
        try:
            unanswered = _sweep_round_notes(r, out, ok, (out or {}).get("needs_you") or _ended_why(res))
        except Exception as e:
            unanswered, _RT["sweep_error"] = [], str(e)[:200]
        if out is not None and unanswered:
            out["unanswered"] = unanswered
        miss = f" · {len(unanswered)} note(s) it didn't answer are open in peeak." if unanswered else ""
        _set_rev(key, state="done" if ok else "failed", ended=now(), result=out or {"ok": False, "error": res.get("error") or txt[-400:]},
                 secs=res.get("secs"), step=("Fixed in V1: watch it, then export it (Batch export)" + miss) if ok else f"Needs you: {(out or {}).get('needs_you') or _ended_why(res)}")
        final = True                       # written: what follows only reports, it can't undo the round
        _mem(code, "revision", _mem_result("Revision round", ok, out, res), r.get("title"), project=(out or {}).get("project"))
        if ok:
            _learn_from(key, r, out)
            n = out.get("notes_done_n", out.get("notes_done", "?"))
            dec = len(out.get("decided") or [])
            _ping(f"Fix ready · {code}", f"{n} note(s) fixed in V1{f', {dec} decided for you' if dec else ''}"
                  f"{f', {len(unanswered)} not answered (open in peeak.)' if unanswered else ''}. Watch it in peeak., then export it (Batch export).", "done",
                  project=_round_project(r, out))
        else:
            _ask_phone("revision", key, code, out, str((out or {}).get("needs_you") or res.get("error") or "the revision didn't finish"))
    except Exception as e:
        if locals().get("final"):
            _RT["after_round_error"] = f"{code}: {e.__class__.__name__}: {e}"[:200]
        else:
            _set_rev(key, state="failed", ended=now(), step=f"Didn't run: {e}"[:200])
    finally:
        _WORK["keys"].discard(key)


def _code_in(name):
    m = re.search(r"(?<![A-Za-z])((?:CR|C)-\d{2,5})(?!\d)", str(name or ""))
    return m.group(1) if m else None


def _round_project(r, out):
    """The preview project a Frame.io round's notes live in (its prep file's folder), else the project it reports."""
    pf = str((r or {}).get("prep_file") or "")
    if pf:
        return os.path.basename(os.path.dirname(os.path.dirname(pf)))
    return str((out or {}).get("project") or "") or None


def _fixed_in_qa(n):
    return n.get("status") == "working" and str((n.get("progress") or {}).get("text") or "").lower().startswith("fixed") \
        and bool(str(n.get("reply") or "").strip())


def _sweep_round_notes(r, out, ok, why=None):
    """PR-REVISION-05 step 2 (REVISION PROBLEMS B1, 2026-11-24: four of a strategist's asks were skipped without a word): after a
    Frame.io round, every one of its notes ends done or open with a reply. A note the round fixed and replied on ("fixed,
    in QA") is set done when the round ended ok; one it never answered (no reply, or still working) is set open with a
    reply that says so. Returns the ids left open that way."""
    pf = str(r.get("prep_file") or "")
    pdir = os.path.dirname(os.path.dirname(pf)) if pf else ""
    if not pdir and (out or {}).get("project"):
        pdir = os.path.join(PREVIEWS_DIR, str(out["project"]))
    if not pdir or not os.path.isfile(os.path.join(pdir, "notes.json")):
        return []
    project, left = os.path.basename(pdir), []
    for n in jload(os.path.join(pdir, "notes.json"), []) or []:
        if not n.get("engine_round") or n.get("status") == "done":
            continue
        if ok and _fixed_in_qa(n):
            _note_post(project, n["id"], status="done", progress=None)
        elif n.get("status") == "working" or not str(n.get("reply") or "").strip():
            _note_post(project, n["id"], status="open", progress=None,
                       reply=("peeak.'s fix round ended without an answer on this one" + (f" ({why})" if why and not ok else "")
                              + ", so it wasn't changed. Send it again, or say what you want.")[:300])
            left.append(n["id"])
    return left


def _learn_from(key, r, out):
    """peeak. learns from this fixed round (peeak_learn.py, user 2026-11-23), on its own thread: the hand-over never waits."""
    if not settings().get("learn") or paused():
        return
    try:
        import peeak_learn, peeak_standing
        code, title = r.get("code"), r.get("title")
        who = peeak_standing.strategist_of(title)

        def done(res):
            if res.get("ok"):
                _mem(code, "lesson", f"peeak. learned {res.get('added', 0)} new lesson(s) from this job's notes", title)
            if res.get("ok") and res.get("added"):
                _ping(f"peeak. learned · {code}", f"{res['added']} new lesson(s) from this round's notes: every next build reads them "
                      "(Setup ▸ What peeak. learned).", "info")
        peeak_learn.learn_async(f"{key}|{r.get('since')}", code, title, who, out, done)
    except Exception:
        pass


FAST_TEXT = """
FAST-FOOD REVISION (the user, 2026-11-25: "revisions should be fast ... treated like fast food. Order, and then in a few
minutes it's done ... a check and replace job"). Target: done in under 5 minutes. So, for this round only:
- Do the change itself, the shortest way: quick_fix.py for every trim, move, text, look, on/off, and for a clip swap
  (--swap), a new B-roll or picture (--add) or a clip taken out (--remove) (see quick_fix.py --help); the editor agent
  ONLY for a note quick_fix can't do (a re-cut, a change across many clips at once).
- Read only what the notes need: the notes, their stills/prep, the project's timelines at those frames, the brain cards
  PR-STUDIO-04, PR-REVISION-05 and PR-QC-02. Not the whole brain, not other jobs, no study beyond the note.
- Checks: tools\\sync_check.py and the gate (tools\\qc_project.py) on the changed timelines, every time. The quality-checker agent
  ONLY when the editor agent changed the project; NO strategist review on a fix round.
- The Lead Editor's 10 (PR-QC-02, 2026-11-27): every gate FAIL from it is fixed in this round, anywhere in the project,
  even off the notes (jobs built before that day carry some): a B-roll over 2 s trimmed with quick_fix.py --trim, a
  missing hook text added from the brief, a non-iOS emoji swapped. One reply line each, like a note.
- Re-render only the timelines you changed: PEEAK\\review_render.py "<project>" --timeline H1,BODY (reuses every unchanged frame).
- Reply per note the moment it's done, as below; then the result line. No summary write-ups."""
AI_PICTURE_TEXT = """
A PICTURE THAT EXISTS NOWHERE (BETA 0.05 CO-AI-01 and PR-REVISION-05; the user, 2026-11-27, taking the team default "no AI
where real footage exists" and retiring standing answer S7): a clip job never gets an AI picture. When a note asks for a
picture (a pop-up photo or a still B-roll), search the main B-roll source, then the other one, the job's Drive and free
stock (Pexels, Pixabay, Mixkit); place the nearest real one that truly shows the point. When nothing real fits,
never generate one: that note ends open, flagged to the user in its reply with what you searched and the two nearest
real options, and the rest of the round goes on. Never a real person's face, the creator or a brand label from anywhere but
real footage either way."""
FAST_ENV = {"CLAUDE_CODE_SUBAGENT_MODEL": "sonnet"}     # helpers on the faster model in fast rounds


def _clean_checks(v):
    """Setup ▸ Checks: "express" or "thorough" (the default). The old levels: balanced and fastest both meant fewer checks."""
    v = str(v or "").strip().lower()
    return "express" if v in ("express", "balanced", "fastest") else "thorough"


ANOMALIES = ("black or frozen frames, flashes and stray frames, jump cuts, audio pops, clipping, dropouts and silence gaps, "
             "lip-sync drift, captions off-screen, overlapping or cut off, a clip at the wrong scale or aspect, missing or offline media")


def checks_text(kind, level=None, fast=None):
    """The QA part of a build ("build") or a fix round ("revision") for Setup ▸ Checks (2026-12-14, the user: "express
    generation where the checkers will only do 1 check for QA, then we have the thorough one, where it checks it thoroughly
    for any anomalies"). The machine gate (tools\\qc_project.py) runs either way. A fix round in the fast lane (Setup, on by
    default; the user 2026-11-25: "Drop them for speed") gets nothing added: Thorough's sweep joins fix rounds only with it off."""
    level = _clean_checks(level if level is not None else settings().get("checks"))
    if kind == "build":
        if level == "express":
            return ("ONE quality check (EXPRESS CHECKS, Setup ▸ Checks): no strategist review rounds; run the gate "
                    "(tools\\qc_project.py) and one quality-checker pass, fix what that pass FAILs, and stop: no second review "
                    "round. The gate still decides PASS.")
        return ("the strategist reviews (2 by default, a third only if review 2 still has a MUST, never more), then one final QA "
                "by the quality checker. THOROUGH CHECKS (Setup ▸ Checks): in that QA the quality checker also goes through every "
                f"timeline frame by frame for anomalies ({ANOMALIES}), and after each fix it checks again until it passes.")
    if fast is None:
        fast = settings().get("fast_revisions", True)
    if level == "express" or fast:
        return ""
    return ("\nTHOROUGH CHECKS (Setup ▸ Checks): after this round's fixes the quality checker runs on every changed timeline, also "
            f"for quick_fix changes, and goes through it frame by frame for anomalies ({ANOMALIES}); fix what it finds and check "
            "again until it passes.")


def _fast():
    """(prompt text, model, env) for a fix round: the fast-food lane unless Setup turns it off."""
    if settings().get("fast_revisions", True):
        return FAST_TEXT + AI_PICTURE_TEXT, "sonnet", FAST_ENV
    return AI_PICTURE_TEXT, None, None


def _ended_why(res):
    """Why a round ended without a usable result, in words (never "see the job folder": nothing is written there):
    Claude's own error, the time limit, or its last words (peeak. self-diagnosis 2026-11-25, fix #1)."""
    res = res or {}
    if res.get("error"):
        return str(res["error"])
    if res.get("timed_out"):
        return f"the round ran out of time after {round((res.get('secs') or 0) / 60)} min"
    why = "the round ended without its result line" + (", even after peeak. asked it to finish" if res.get("resumed") else "")
    last = " ".join(str(res.get("last_words") or "").split())
    return why + (f'; its last words: "{last[:160]}"' if last else "")


def _mem_result(what, ok, out, res):
    """One line for the job's memory: what a build or round did, decided and left open."""
    out = out or {}
    if not ok:
        return f"{what} stopped: {out.get('needs_you') or _ended_why(res)}"
    bits = [f"{what} done" + (f" in {round((res.get('secs') or 0) / 60)} min" if res.get("secs") else "")]
    if out.get("project"):
        bits.append(f"project {out['project']}")
    nd = out.get("notes_done")
    if isinstance(nd, list) and nd:
        bits.append(f"{len(nd)} note(s) fixed: " + "; ".join(str(n)[:90] for n in nd[:4]))
    dec = [d for d in (out.get("decided") or []) if isinstance(d, dict)]
    if dec:
        bits.append("decided: " + "; ".join(f"{d.get('what')} ({d.get('why')})"[:120] for d in dec[:5]))
    if out.get("rounds"):
        bits.append(f"{out['rounds']} strategist review(s)")
    if out.get("qa"):
        bits.append(f"final QA {out['qa']}")
    if out.get("open"):
        bits.append("left open: " + "; ".join(str(x)[:90] for x in out["open"][:3]))
    return " · ".join(bits)


def _qa_note(out):
    """What the user should know before reviewing a finished build: the final QA failed, or changes were left open (BETA-01's
    ENGINE_RESULT "qa" and "open", 2026-11-23). "" when QA passed with nothing open (or an older result without the keys)."""
    out = out or {}
    left = [str(x) for x in (out.get("open") or []) if str(x).strip()] if isinstance(out.get("open"), list) else []
    bits = []
    if str(out.get("qa") or "").upper() == "FAIL":
        bits.append("the final QA still FAILS")
    elif str(out.get("qa") or "").upper() == "NOT RUN":   # nothing was built in this run (friends' bug reports, 2026-12-01)
        bits.append("no final QA ran in this build")
    if left:
        bits.append(f"{len(left)} change{'s' if len(left) != 1 else ''} left open: " + "; ".join(x[:80] for x in left[:3])
                    + (" …" if len(left) > 3 else ""))
    return ", ".join(bits)


def _learn_build(key, job, code, out, t0):
    """peeak. learns from the strategist's reviews inside a build too: what the editor got wrong before the user saw it."""
    try:
        import glob, peeak_cooking
        folder = peeak_cooking.job_folder(code, job.get("title"))
        st = os.path.join(folder, "_analysis", "studio") if folder else ""
        files = sorted(glob.glob(os.path.join(st, "r*", "strategist", "strategist.md")) + glob.glob(os.path.join(st, "r*", "strategist.md")))
        if not files:
            return
        _learn_from(key, {"code": code, "title": (job or {}).get("title"), "since": int(t0)},
                    {"kind": "build", "strategist_reviews": files, "result": out})
    except Exception:
        pass


def usage_tick():
    """The usage flag clears by itself (peeak_worker.usage_check: the reset time, else a probe every 15 min), and when it
    does after a limit, one ping says the work carries on (self-diagnosis 2026-11-25, fix #3)."""
    import peeak_worker as W
    was = _RT.get("usage_limited")
    W.usage_check()
    now_lim = bool(W.USAGE.get("limited"))
    _RT["usage_limited"] = now_lim
    if was and not now_lim:
        _ping("Claude's usage is back", "The usage limit has reset, so peeak. carries on with the waiting fixes, notes and builds.", "info")
        return True
    return False


def revisions_run():
    """Start the worker on ready, engine-owned rounds, up to max_revisions at once (Setup ▸ Revisions; each job its own
    CapCut project, the tools guard CapCut's shared list with capcut.lock), only while CapCut is closed."""
    import peeak_worker as W
    for key, r in _left_working("revisions"):
        if int(r.get("resumed") or 0) < 1:     # cut off by peeak. closing: it runs again by itself, once (user, 2026-11-24)
            _set_rev(key, state="ready", resumed=int(r.get("resumed") or 0) + 1, result=None, pid=None,
                     step="peeak. closed during the fix: it runs again by itself")
            _mem(r.get("code"), "revision", "The fix was cut off by peeak. closing: it runs again by itself", r.get("title"))
        else:
            _set_rev(key, state="failed", ended=now(), step="Stopped: peeak. closed during the round again; press Run again in Control")
    if W.USAGE.get("limited"):
        return                             # it would start, hit the limit and ping "paused" every beat
    limit = settings()["max_revisions"]
    for key, r in (_state().get("revisions") or {}).items():
        if len(_WORK["keys"]) >= limit:
            return
        if key in _WORK["keys"] or r.get("state") != "ready" or not r.get("engine"):
            continue
        if not handles(r.get("code"), bool(r.get("ai"))):
            continue                       # auto revisions switched off (or the job left the test list) while it waited
        if r.get("code") in _codes_busy():
            continue                       # a notes round (or a build) is writing this job's project: right after it
        if key in _PREP["running"] and time.time() - float(r.get("prep_started") or 0) < 240:
            continue                       # its prep is almost done: start with it
        if _capcut_open():
            if not r.get("capcut_wait"):
                _set_rev(key, capcut_wait=True, step="Waiting for CapCut to close (it would overwrite the fix)")
            return
        _WORK["keys"].add(key)
        import threading
        threading.Thread(target=_run_revision, args=(key, dict(r)), name=f"revision-{r.get('code')}", daemon=True).start()


# ---------- the build queue (Phase 2: open peeak., the new jobs download and build in the background) ----------
BUILD_PROMPT = """You are the producer of a headless PR-ENGINE-02 build, started by peeak.'s engine (no chat, no user to ask).
Job: {code} · Notion name: {title}
Notion page: {url}
Run "next job {code}" exactly as BETA 0.05 card PR-ENGINE-02 says: claim already taken by peeak. (PEEAK\\engine\\claims\\{code}.json),
intake with no Chrome (files over 10 MB through peeak.'s download service, ALL of them in one call: POST
http://127.0.0.1:{port}/api/download/batch with {{"files": [{{"file_id", "name", "size", "dest"}}, ...]}}; it fetches 3 at a time,
resumes dropped connections, and answers with one result per file; wait for that answer), {stock}
{standing}{answer}{brief}
No questions (decide from the strategist profile and the brief, list each as "Decided for you").
Build per PR-ENGINE-02 and PR-STUDIO-01 steps 3-8: finish the whole video first, then {reviews}
No exports, no uploads, V1 only, never Notion or Frame.io.
One project only (the user, 2026-11-23: "only make v1 ... dont make another version, apply the changes to v1 only"): every fix
round (the machine strategist, the quality checker, gate warnings) goes into V1 in place (quick_fix --write --in-place, the editor
agent in FIX mode in place, warn_fix --in-place); never save a v2. A hidden backup per round is fine; a new project is not.
The job is claimed by peeak.'s engine: run tools\\prep_job.py with --engine (PR-ENGINE-02 step 1), or it refuses the claimed job.
Speed: right after the cut (cut_clean, words_final) run tools\\draft_job.py "<job folder>" --write and build from job.draft.json;
send the B-roll beats listed in <job>\\_analysis\\DRAFT.md to /api/shortlist in one call, and spend your judgement on the calls DRAFT.md leaves open.
At the very end print exactly one line (the same JSON you save as <job>\\_analysis\\studio\\engine_build.json):
ENGINE_RESULT {{"ok": true|false, "project": "<CapCut project name>", "needs_you": "<reason>" or null, "options": ["2-4 short answers the user can tap, when needs_you"],
"decided": [{{"what": "...", "why": "...", "from": "..."}}], "rounds": <strategist reviews made>, "hooks": ["H1", ...],
"qa": "PASS" | "FAIL" | "NOT RUN" (no QA ran in this run), "open": ["MUSTs or FAILs still open"]}}"""
BRIEF_DIR = os.path.join(HERE, "cache", "briefs")


def strategist_file(code, title):
    """This strategist's notes as a checklist (tools\\strategist_notes.py notes "<strategist>" --concept "<full name>": the
    job's own notes, the most similar jobs' notes, then the rest by theme), written to PEEAK\\cache\\briefs\\<code>_<strategist>.md
    before the build, so the editor builds to it from the start (user, 2026-11-23: "strategist comments ... as basis for video
    editing"). (path, strategist) or (None, strategist)."""
    import subprocess
    try:
        import peeak_standing as S
        who = S.strategist_of(title)
    except Exception:
        who = None
    if not who:
        return None, None
    os.makedirs(BRIEF_DIR, exist_ok=True)
    out = os.path.join(BRIEF_DIR, f"{code}_{re.sub(r'[^A-Za-z0-9]+', '_', who)}.md")
    py = _paths().python_exe()
    tool = os.path.join(os.path.dirname(HERE), "tools", "strategist_notes.py")
    if not (py and os.path.isfile(py) and os.path.isfile(tool)):
        return None, who
    try:
        subprocess.run([py, "-X", "utf8", tool, "notes", who, "--concept", str(title or ""), "--out", out], capture_output=True,
                       timeout=120, creationflags=0x08000000, cwd=os.path.dirname(HERE))
    except Exception:
        return None, who
    ok = os.path.isfile(out) and os.path.getsize(out) > 200
    if ok:
        _copy_to_job(code, out, f"strategist_notes_{_slug(who)}.md", title)
    return (out if ok else None), who


def _copy_to_job(code, src, name, title=None):
    """The strategist agent and the editor read the checklist from <job>\\_analysis\\ (BETA-01, 2026-11-23): put a copy there
    when the job folder exists already (a new job's folder is made by the intake: the prompt tells the producer to copy it)."""
    try:
        import peeak_cooking, shutil
        folder = peeak_cooking.job_folder(code, title)
        if folder:
            os.makedirs(os.path.join(folder, "_analysis"), exist_ok=True)
            shutil.copyfile(src, os.path.join(folder, "_analysis", name))
            return True
    except Exception:
        pass
    return False


def strategist_profile(code, title=None, who=None):
    """tools\\strategist_notes.py profile: what this job's strategist usually asks for, with examples; "" if none.
    Codes repeat across batches (Batch 39_CR-052 and Batch 42_CR-052 are different jobs, hard test 2026-11-23), so the job is
    named by its full Notion name (--concept, BETA-01 2026-11-23: it also covers a new job by its strategist); the strategist's
    own profile stays as the fallback for an older tool."""
    import subprocess
    py = _paths().python_exe()
    tool = os.path.join(os.path.dirname(HERE), "tools", "strategist_notes.py")
    if not (py and os.path.isfile(py) and os.path.isfile(tool)):
        return ""
    tries = [["--concept", str(title)]] if title else []
    if who:
        tries.append([who])
    for extra in tries:
        try:
            r = subprocess.run([py, "-X", "utf8", tool, "profile"] + extra, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=120, creationflags=0x08000000, cwd=os.path.dirname(HERE))
            if r.returncode == 0 and (r.stdout or "").strip():
                return r.stdout.strip()
        except Exception:
            pass
    return ""


def _clip(t, n):
    """t cut to about n characters at a line end, saying where the rest is."""
    t = (t or "").strip()
    return t if len(t) <= n else t[:n].rsplit("\n", 1)[0] + "\n[... the rest is in the file named above]"


def _slug(who):
    return re.sub(r"[^A-Za-z0-9]+", "_", who or "strategist")


def _brief_text(code, title):
    """The build's basis, pasted into the prompt (BETA-01, 2026-11-23): this strategist's profile and checklist, then peeak.'s
    lessons. The checklist is also saved as <job>\\_analysis\\strategist_notes_<strategist>.md for the agents. Kept under
    ~17k characters so the whole prompt stays well inside Windows' command-line limit (32k)."""
    parts = []
    path, who = strategist_file(code, title)
    prof = strategist_profile(code, title, who)
    target = f"<job>\\_analysis\\strategist_notes_{_slug(who)}.md"
    if path or prof:
        parts.append("The strategist profile and checklist below are the build's basis: build every choice they cover the way this "
                     "strategist usually wants it; the brief and the concept win where they differ.")
        if path:
            parts.append(f"The checklist is saved at {path}; once the job folder exists, copy it to {target} if it isn't there yet "
                         "(the strategist agent and the editor read it there).")
        if prof:
            parts.append("--- STRATEGIST PROFILE (strategist_notes.py profile) ---\n" + _clip(prof, 6000))
        if path:
            try:
                with open(path, encoding="utf-8") as f:
                    parts.append(f"--- CHECKLIST ({who}) ---\n" + _clip(f.read(), 8000))
            except OSError:
                pass
    elif who:
        parts.append(f"The strategist is {who}: first run tools\\strategist_notes.py profile \"{who}\" and "
                     f"tools\\strategist_notes.py notes \"{who}\" --concept \"<full Notion name>\" --out {target}; they are the build's basis.")
    try:
        import peeak_memory
        mem = peeak_memory.digest(code, title=title)      # this batch's memory, never another batch's of the code
        if mem:
            parts.append(mem)
    except Exception:
        pass
    try:
        import peeak_learn
        lf = peeak_learn.lessons_file(who)
        if lf:
            with open(lf, encoding="utf-8") as f:
                parts.append(f"--- WHAT PEEAK. LEARNED FROM PAST REVISIONS ({lf}) ---\nDon't repeat these.\n" + _clip(f.read(), 3000))
    except Exception:
        pass
    return ("\n" + "\n".join(parts) + "\n") if parts else ""


def _standing(code, title):
    """The standing answers for a worker prompt (peeak_standing.py), or nothing if they can't be read."""
    try:
        import peeak_standing as S
        return S.prompt_text(code, title) + "\n"
    except Exception:
        return ""


def _answer_text(r):
    """The user's answer to the question this round (or build) stopped on last time, for the re-run."""
    a = (r or {}).get("answer")
    if not a:
        return ""
    q = ((r.get("prev_result") or {}).get("needs_you") or "").strip()
    return (f"This is a re-run. Last time it stopped with a question for the user:\n  {q[:800]}\nThe user answered:\n  {a['text']}\n"
            "Apply that answer to what's still open (notes already done stay done), then finish as usual.\n")


def _count_standing(out):
    """Count each standing answer a worker's decisions cite ("standing answer S3")."""
    try:
        ids = set()
        for d in (out or {}).get("decided") or []:
            ids |= set(re.findall(r"\bS\d+\b", json.dumps(d)))
        if ids:
            import peeak_standing as S
            S.used(ids)
    except Exception:
        pass


# Where a job has to be for a stopped round's question to still matter (2026-12-14, the user: "I fixed the issue in Claude, and
# then the control in peeak still hasn't updated"; CR-105's build question stayed after the job was Uploaded)
STILL_ASKS = {"build": ("new", "doing"), "revision": ("revision",)}


def _job_kinds():
    """({page id (no dashes): the job's tab}, when that list was read) from the last job list (jobs.json; no Notion call)."""
    d = jload(os.path.join(HERE, "jobs.json"), {}) or {}
    js = d.get("jobs") or []
    return {str(j.get("id") or "").replace("-", ""): j.get("kind") for j in js if isinstance(j, dict) and j.get("id")}, _ts(d.get("updated"))


def _moved_on(kind, key, r, kinds):
    """The job left the place its round stopped in (Notion says so), or it's gone from a job list read after the round stopped
    (a board that didn't read keeps its rows, so gone is gone: off your boards): the question is history."""
    tabs, read_at = kinds
    now = tabs.get(str(key or "").replace("-", ""))
    if now:
        return now not in STILL_ASKS.get(kind, ())
    ended = _ts(r.get("ended"))
    return bool(read_at and ended and read_at > ended + 60)


def questions():
    """Every "needs you" the engine is waiting on: a revision round or a build that stopped with a question, while its job is
    still where it stopped."""
    out = []
    st = _state()
    kinds = _job_kinds()
    for kind, rows in (("revision", st.get("revisions") or {}), ("build", st.get("builds") or {})):
        for key, r in rows.items():
            res = r.get("result") or {}
            if r.get("state") == "failed" and res.get("needs_you") and not _moved_on(kind, key, r, kinds):
                out.append({"kind": kind, "key": key, "code": r.get("code"), "title": r.get("title"), "question": res.get("needs_you"),
                            "project": res.get("project") or r.get("project"), "at": r.get("ended"),
                            "options": _options(res, res.get("needs_you"))})   # one-tap answers (the Control panel, the phone)
    return out


CANCEL_RX = re.compile(r"(?i)\s*(cancel|don'?t build|do not build|skip (this|the) (job|build))\b")   # a build answer that means "no"


def answer(kind, key, text, always=False, scope="all", value=None, src="peeak"):
    """The user answers a "needs you": kept (and saved as a standing answer with always), then the round or build runs
    again with the answer in its prompt."""
    import peeak_standing as S
    text = re.sub(r"\s+", " ", str(text or "")).strip()[:600]
    if not text:
        return {"ok": False, "error": "the answer is empty"}
    st = _state()
    rows = st.get("revisions" if kind == "revision" else "builds") or {}
    r = rows.get(key)
    if not r or r.get("state") != "failed" or not (r.get("result") or {}).get("needs_you"):
        return {"ok": False, "error": "that question isn't waiting any more"}
    rec = S.answered(r["result"]["needs_you"], text, r.get("code"), always, scope, value)
    if not rec.get("ok"):
        return rec
    _mem(r.get("code"), "answer", f"Asked: {r['result']['needs_you']} -> the user answered: {text}" + (" (kept as a standing answer)" if always else ""),
         r.get("title"))
    fields = dict(answer={"text": text, "at": now(), "t": time.time()}, prev_result=r.get("result"), result=None,
                  step="Your answer is in: it runs again" + (" when CapCut is closed" if _capcut_open() else ""))
    if kind == "revision":
        if not claimed(r.get("code")):
            claim(r.get("code"), "In Revision: the engine fixes this round (your answer)", owner="revision", title=r.get("title"))
        _set_rev(key, state="ready", **fields)
    elif CANCEL_RX.match(text):            # "Cancel this build (keep V1 as it is)" queued it again (audit 2026-11-26, CR-051)
        _set_build(key, state="cancelled", manual=False, **dict(fields, step="Cancelled: your answer"))
    else:
        _set_build(key, state="queued", manual=True, queued_at=now(), **fields)
    if src != "telegram":                  # answered in peeak.: the phone's copy of the question says so
        try:
            import peeak_telegram
            peeak_telegram.answered_elsewhere(kind, key, text)
        except Exception:
            pass
    return {"ok": True, "saved": rec.get("saved"), "suggest": rec.get("suggest")}


def rerun(kind, key):
    """Run a stopped round or build again from the start (user, 2026-11-24: CR-007 and CR-019 stopped when peeak. was
    closed in the middle). Only one that stopped (failed) and isn't waiting on a question the user should answer instead."""
    with _STATE_LOCK:
        st = _state()
        rows = st.get("revisions" if kind == "revision" else "builds") or {}
        r = rows.get(key)
        if not r:
            return {"ok": False, "error": "no such round"}
        if r.get("state") != "failed":
            return {"ok": False, "error": "it isn't stopped"}
        if (r.get("result") or {}).get("needs_you") and not str(r.get("step") or "").startswith("Stopped"):
            return {"ok": False, "error": "it's waiting for your answer: answer it instead"}
    code = r.get("code")
    fields = dict(result=None, step="Runs again" + (" when CapCut is closed" if _capcut_open() else ""), rerun_at=now(), pid=None, resumed=0)
    if kind == "revision":
        if not claimed(code):
            claim(code, "In Revision: the engine fixes this round (run again)", owner="revision", title=r.get("title"))
        _set_rev(key, state="ready", **fields)
    else:
        _set_build(key, state="queued", manual=True, queued_at=now(), **fields)
    _mem(code, kind, "Run again (it had stopped)", r.get("title"))
    return {"ok": True, "code": code}


def close_round(key, why="Closed by hand"):
    """Close a Frame.io revision round that isn't running (waiting, ready or stopped) without running it: its comments were
    fixed another way (2026-11-24: CR-007's and CR-019's Frame.io comments were fixed by notes rounds, and the waiting
    rounds would have run on the same comments again). A new comment after this starts a new round only when the job
    goes back to In Revision."""
    with _STATE_LOCK:
        r = (_state().get("revisions") or {}).get(key)
        if not r:
            return {"ok": False, "error": "no such round"}
        if r.get("state") not in ("waiting", "ready", "failed") or key in _WORK["keys"]:
            return {"ok": False, "error": f"it is {r.get('state')}, not waiting or stopped"}
        _set_rev(key, state="done", ended=now(), pid=None, step=str(why)[:200], closed_by_hand=True)
    _mem(r.get("code"), "revision", "Frame.io round closed: " + str(why)[:160], r.get("title"))
    return {"ok": True, "code": r.get("code")}


# ---------- the user's own notes, sent from the player (user, 2026-11-24: "i sent a revision note on cr-019, why isnt it
# getting picked up and worked on?"): peeak.'s engine takes them itself, no Claude tab or watcher needed ----------
NOTES_PROMPT = """You are the producer of a headless round on the user's own peeak. notes (no chat, no user to ask). The user pinned these
notes in peeak.'s player on the preview project "{project}" and pressed Send: that is their go (BETA 0.05 PR-STUDIO-04 step 1:
the user's own notes take the same lanes as a review note).
Job: {code} · Notion name: {title}
The notes (PEEAK\\previews\\{project}\\notes.json, now status "working"):
{notes}
Fix exactly these notes in the job's CapCut project (the one this preview project shows) IN PLACE, the way PR-STUDIO-04 says:
tools\\quick_fix.py within its frame caps, the editor agent in FIX mode in place for the rest; sync_check, the gate and stills; then
the reviews the check level gives the user's own notes (PR-STUDIO-01 step 13). Only what the notes ask changes. Read hand edits
first. No questions (the user, 2026-11-25: "make sure peeak. no longer asks questions"): a craft choice (which clip, keep or
swap, which frame, framing, zoom, timing, a cut) is yours to make by studying the take, the brief and the standing answers
below: make it, and list it in "decided" with why (the user can overrule it in peeak.). Only what nobody but the user can
provide leaves a note open, with the reason and no question: a sign-in, a file or photo only they have, or an always-ask
topic (money or AI credits, compliance claims, Notion, posting to Frame.io, deleting).
Reply per note (BETA 0.05 PR-REVISION-05): the MOMENT a note is fixed, before the reviews and QA, POST
http://127.0.0.1:{port}/api/notes/update {{"project": "{project}", "id": "<note id>", "status": "working", "progress": {{"text": "fixed, in QA"}},
"reply": "<what you did, one plain sentence>"}}; once QA passes set it {{"status": "done"}} with that reply. A note you can't do
(only for the reasons above): {{"status": "open", "reply": "<why, plainly>"}}. No note is skipped silently.
After the fixes, re-render the previews: PEEAK\\review_render.py "{project}".
Never export, never upload, never Notion or Frame.io, never a new version. If CapCut is open with this project, stop and say so.
Check again (tasklist) before each write and before QA: if CapCut opened meanwhile, wait for it to close (up to 10 min), then stop
and say so; never write or check a project while CapCut is open.
{standing}{brief}
At the very end print exactly one line:
ENGINE_RESULT {{"ok": true|false, "notes_done": ["<id>", ...], "needs_you": "<reason>" or null, "decided": [{{"what": "...", "why": "...", "from": "..."}}], "project": "{project}"}}"""
_NOTES = globals().get("_NOTES", {"running": set()})
PREVIEWS_DIR = os.path.join(HERE, "previews")


def _note_post(project, nid, **kw):
    import urllib.request
    body = dict(kw, project=project, id=nid)
    req = urllib.request.Request(f"http://127.0.0.1:{_port()}/api/notes/update", data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{_port()}"})
    try:
        urllib.request.urlopen(req, timeout=10).read()
        return True
    except Exception:
        return False


def _notes_send(project, ids):
    """The player's "Send to Claude" for these note ids (POST /api/notes/send: status "sent", status_at now)."""
    import urllib.request
    req = urllib.request.Request(f"http://127.0.0.1:{_port()}/api/notes/send", data=json.dumps({"project": project, "ids": ids}).encode("utf-8"),
                                 headers={"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{_port()}"})
    try:
        return bool(json.loads(urllib.request.urlopen(req, timeout=10).read() or b"{}").get("sent"))
    except Exception:
        return False


def auto_send(previews=None, t=None):
    """The player's Auto-send (previews\\<project>\\autofix.json {"on": true}): the notes the user pinned that nobody has
    answered yet (open, no reply) go to Claude once no new one has come for review.autofix_debounce_s, as "Send to Claude"
    would; notes_tick then takes them. The chat watcher autofix_watch.py did this before and doesn't run on the new laptop
    (user 2026-11-27, "Yes, fix Auto-send"). A note answered with a question stays open for the user. {project: [ids sent]}."""
    previews, t = previews or PREVIEWS_DIR, t or time.time()
    wait = float(_brain("review.autofix_debounce_s", 30))
    out = {}
    try:
        names = os.listdir(previews)
    except OSError:
        return out
    for p in names:
        st = jload(os.path.join(previews, p, "autofix.json"), None)
        if not (isinstance(st, dict) and st.get("on")):
            continue
        fresh = [n for n in jload(os.path.join(previews, p, "notes.json"), []) or []
                 if isinstance(n, dict) and n.get("id") and n.get("status") == "open" and not str(n.get("reply") or "").strip()]
        if not fresh or t - max(_ts(n.get("created")) or 0 for n in fresh) < wait:
            continue                                       # nothing new, or still typing: the next beat looks again
        ids = [n["id"] for n in fresh]
        if _notes_send(p, ids):
            out[p] = ids
    return out


def sent_notes(previews=None):
    """{project: [notes]} the user sent and nobody has taken yet (status "sent")."""
    previews = previews or PREVIEWS_DIR
    out = {}
    try:
        names = os.listdir(previews)
    except OSError:
        return out
    for p in names:
        ns = jload(os.path.join(previews, p, "notes.json"), []) or []
        mine = [n for n in ns if isinstance(n, dict) and n.get("status") == "sent" and n.get("id")]
        if mine:
            out[p] = mine
    return out


def notes_view():
    return [dict(v, key=k) for k, v in (_state().get("notes_rounds") or {}).items()]


def _set_notes(key, **kw):
    if _live("notes_rounds", key, kw):
        return dict(kw)
    with _STATE_LOCK:
        st = _state()
        r = st.setdefault("notes_rounds", {}).setdefault(key, {})
        r.update(kw)
        jsave(STATE, st)
        return r


def _settling(notes, t=None):
    """True while the newest Send on a project is under notes_settle_s old (self-diagnosis 2026-11-25, fix #10: CR-007's
    notes sent a minute apart became two rounds of 20-40 min each). A note sent 10 min ago never waits."""
    t = t or time.time()
    wait = float(settings().get("notes_settle_s") or 0)
    if wait <= 0:
        return False
    times = [_ts(n.get("status_at")) for n in notes if n.get("status_at")]
    times = [x for x in times if x]
    if not times or t - min(times) > 600:
        return False
    return t - max(times) < wait


def notes_eta(st=None, last=12):
    """Minutes a notes round usually takes: the median of the last finished ones (needs 3), else None. A plain
    "usually about N min" from real rounds, never a progress %."""
    secs = [r["secs"] for r in notes_times(st, last)]      # the newest finished rounds (it took the slowest ones before 2026-11-26)
    if len(secs) < 3:
        return None
    return max(1, round(sorted(secs)[len(secs) // 2] / 60))


def notes_times(st=None, last=10):
    """Roadmap 1.1 (2026-11-26): the newest finished notes rounds, oldest first, each with how long it took from the
    round's start to its fixed preview: {code, project, notes, secs, ended}."""
    st = st or _state()
    rows = []
    for r in (st.get("notes_rounds") or {}).values():
        t0, t1 = float(r.get("started_t") or _ts(r.get("started")) or 0), _ts(r.get("ended"))
        if r.get("state") == "done" and t0 and t1 and 0 < t1 - t0 < 6 * 3600:
            rows.append({"code": r.get("code"), "project": r.get("project"), "notes": len(r.get("ids") or []),
                         "secs": round(t1 - t0), "ended": r.get("ended"), "t": t1})
    rows.sort(key=lambda x: x["t"])
    return [{k: v for k, v in x.items() if k != "t"} for x in rows[-last:]]


AI_NOTE = ("AI job: this note is for the job's own Claude tab (AI work never runs in peeak.'s clip rounds, user 2026-11-20). "
           "It waits there; nothing to answer.")


def is_ai_code(code, jobs=None, project=None):
    """An AI job by its code: its Notion title or ad format (peeak_jobs.is_ai), from the job list. With a project name
    ("Batch 45_CR-003 ..."), the job of that batch (codes repeat across batches)."""
    try:
        import peeak_jobs
        jobs = jobs if jobs is not None else (jload(os.path.join(HERE, "jobs.json"), {}) or {}).get("jobs") or []
        same = [x for x in jobs if str(x.get("code") or "").upper() == str(code or "").upper()]
        import peeak_key as K
        b = K.batch(project)
        if b:                          # that batch exactly ("Batch 4" was a prefix of "Batch 44"), never the other batch's job
            same = [x for x in same if K.batch(x.get("title")) == b]
        j = same[0] if same else None
        return bool(j and (j.get("ai") or peeak_jobs.is_ai(j.get("title"), j.get("ad_format"))))
    except Exception:
        return False


def notes_tick():
    """Start a round for each project with sent notes, once nothing else works on that job: not while its build, revision
    round or another notes round runs (they'd write the same project), not while CapCut is open, at most max_revisions
    rounds at once. The user's Send is the go, so this runs even while peeak. is paused."""
    import peeak_worker as W
    for key, r in _left_working("notes_rounds"):
        _set_notes(key, state="failed", ended=now(), step="Stopped: peeak. closed during the round")
        _hold_for_retry(r.get("project"), r.get("ids") or [], "peeak. closed during the round")
        if r.get("own_claim", True):
            release(r.get("code"), owner="notes")
    try:
        auto_send()                        # Auto-send projects: fresh notes become "sent" after the quiet time
    except Exception as e:
        _RT["auto_send_error"] = str(e)[:200]
    if W.USAGE.get("limited"):
        return
    found = sent_notes()
    if not found:
        return
    alive = lambda x: x.get("state") == "working" and _mine(x)   # a dead round never blocks (2026-11-24)
    busy_codes = {b.get("code") for b in builds_view() if alive(b)}
    busy_codes |= {r.get("code") for r in revision_view() if alive(r)}
    busy_codes |= {r.get("code") for r in notes_view() if alive(r)}
    limit = settings()["max_revisions"]
    running = len(_NOTES["running"]) + len(_WORK["keys"])
    for project, notes in sorted(found.items()):
        code = re.search(r"(?<![A-Za-z])((?:CR|C)-\d{2,5})(?!\d)", project)
        code = code.group(1) if code else None
        if not code or code in busy_codes or project in _NOTES["running"]:
            continue                       # its revision round or build is working on the project: right after it
        if _settling(notes):
            continue                       # sent moments ago: wait for the rest of the burst, so one round takes them all
        if is_ai_code(code, project=project):   # an AI job's notes: the OPTIMUM PRIDE tab's, never a clip round (2026-11-25)
            for n in notes:
                _note_post(project, n["id"], status="open", progress=None, reply=AI_NOTE)
            continue
        if running >= limit:
            return
        if _capcut_open():
            return
        held = _claim_by(code)
        if held and "peeak" not in held.lower():
            continue                       # another producer (a Claude tab) has the job: it takes the notes there
        if not held:
            claim(code, "the user's own notes (Send)", owner="notes", title=project)
        _NOTES["running"].add(project)
        running += 1
        key = f"notes|{project}|{now()}"
        ids = [n["id"] for n in notes]
        for nid in ids:
            _note_post(project, nid, status="working", progress={"step": 0, "of": len(ids), "text": "peeak. is on it"})
        _set_notes(key, code=code, project=project, ids=ids, state="working", started=now(), started_t=time.time(), pid=os.getpid(), boot=BOOT,
                   own_claim=not held, step=f"Fixing your {len(ids)} note{'s' if len(ids) != 1 else ''}"
                   + (f" · usually about {eta} min" if (eta := notes_eta()) else ""), eta_min=eta)
        _th.Thread(target=_run_notes, args=(key, code, project, notes), name=f"notes-{code}", daemon=True).start()


COULDNT = "peeak. couldn't finish this one: "


def _left_working(kind, st=None):
    """The rows of one kind ("revisions", "notes_rounds", "builds", "preps") an earlier peeak. run left "working": its
    process is gone, so nothing will finish them. Each caller decides what happens to them (run again once, hold the
    notes for the counted retry, ...); this is the one place that finds them (fix #11: it was written four times)."""
    rows = ((st if st is not None else _state()).get(kind) or {})
    return [(k, dict(r)) for k, r in list(rows.items()) if r.get("state") == "working" and not _mine(r)]


def _hold_for_retry(project, ids, why):
    """A notes round that crashed or was cut off: its notes that are still "working" go open with the reason, never
    straight back to "sent" (that re-ran a crashing round every 5 s with no limit and no ping: self-diagnosis
    2026-11-25, fix #2). auto_retry_tick sends them again after 2 min, then 10 min, then stops and says so. Notes the
    round already finished, or asked a question on, are left alone."""
    ids = set(ids or [])
    left = [n for n in jload(os.path.join(PREVIEWS_DIR, project or "-", "notes.json"), []) or []
            if n.get("id") in ids and n.get("status") in ("working", "sent")]
    for n in left:
        _note_post(project, n["id"], status="open", progress=None, reply=(COULDNT + why)[:300])
    return [n["id"] for n in left]


def _job_title(jobs, code, project):
    """The Notion title of the job a project belongs to. Two live jobs can share a code (friends' bug reports, 2026-12-01:
    CR-036 in Batch 44 and Batch 48), and the title picks the strategist's checklist: the job whose name starts the way the
    project's does ("Batch 48_CR-036 ..."), else the only one with that code, else the project's own name."""
    same = [j for j in jobs if j.get("code") == code and j.get("title")]
    head = lambda s: re.sub(r"[\s_]+", " ", str(s or "")[:str(s or "").find(code) + len(code)]).strip().lower() if code in str(s or "") else ""
    want = head(project)
    for j in same:
        if want and head(j["title"]) == want:
            return j["title"]
    if len(same) == 1 and want in ("", code.lower()):   # a project named without its batch: the one job with that code
        return same[0]["title"]
    return project                         # never another batch's job (its strategist's checklist would be wrong)


def _run_notes(key, code, project, notes, run=None):
    try:
        if run is None:
            import peeak_worker as W
            run = W.run
        jobs = (jload(os.path.join(HERE, "jobs.json"), {}) or {}).get("jobs") or []
        title = _job_title(jobs, code, project)
        lines = "\n".join(f"- id {n['id']} · {n.get('timeline')} {n.get('tc')}" + (f"-{n['end_tc']}" if n.get("end_tc") else "")
                          + f": {n.get('text')}" for n in notes)
        _mem(code, "note", f"Started on the user's {len(notes)} sent note(s) on {project}", title)

        def on(ev):
            if ev.get("type") == "assistant":
                for c in (ev.get("message") or {}).get("content") or []:
                    if c.get("type") == "tool_use":
                        inp = c.get("input") or {}
                        _set_notes(key, step=f"{c.get('name')}: {str(inp.get('description') or inp.get('command') or inp.get('file_path') or '')[:120]}")
        rec = (_state().get("notes_retries") or {}).get(project) or {}
        fresh = time.time() - float(rec.get("t") or 0) < 6 * 3600
        res = run(NOTES_PROMPT.format(project=project, code=code, title=title, notes=lines, port=_port(), brief=_brief_text(code, title),
                                      standing=_standing(code, title))
                  + (_retry_text(rec.get("n"), rec.get("why")) if fresh else "") + _where(code, title) + _fast()[0],
                  what="notes", job=code, timeout=3 * 3600, on_line=on, extra=["--permission-mode", "auto"], finish="ENGINE_RESULT",
                  model=_fast()[1], env=_fast()[2])
        txt, out = res.get("text") or "", None
        i = txt.rfind("ENGINE_RESULT")
        if i >= 0 and "{" in txt[i:]:
            try:
                out, _ = json.JSONDecoder().raw_decode(txt[txt.index("{", i):])
            except ValueError:
                out = None
        if res.get("limited"):
            for n in notes:
                _note_post(project, n["id"], status="sent", progress=None)
            _set_notes(key, state="failed", ended=now(), retried=True,
                       step="Paused: Claude's usage limit is reached; your notes wait and go again later")
            return
        ok = bool(out and out.get("ok") and not out.get("needs_you"))
        left = [n for n in jload(os.path.join(PREVIEWS_DIR, project, "notes.json"), []) or []
                if n.get("id") in {x["id"] for x in notes} and n.get("status") == "working"]
        for n in list(left):
            if ok and _fixed_in_qa(n):     # fixed and replied on, QA passed (the round ended ok), only the "done" was missed
                _note_post(project, n["id"], status="done", progress=None)
                left.remove(n)
        for n in left:                     # a note the round didn't answer: say so on it, so nothing sits silently
            _note_post(project, n["id"], status="open", progress=None,
                       reply=f"peeak. couldn't finish this one: {(out or {}).get('needs_you') or _ended_why(res)}"[:300])
        _set_notes(key, state="done" if ok else "failed", ended=now(), result=out,
                   step=f"Your notes are fixed: watch {project}" if ok else f"Needs you: {(out or {}).get('needs_you') or _ended_why(res)}"[:200])
        _mem(code, "note", _mem_result("Notes round", ok, out, res), title, project=project)
        _ping(f"{code}: your notes are fixed" if ok else f"{code}: your notes need you",
              f"{len(notes) - len(left)} of {len(notes)} note(s) done on {project}." + ("" if ok else " Open the job to see why."), "done" if ok else "ask",
              project=project)
    except Exception as e:
        _set_notes(key, state="failed", ended=now(), step=f"Didn't run: {e}"[:200])
        _hold_for_retry(project, [n["id"] for n in notes], f"the round crashed ({e.__class__.__name__}: {e})")
    finally:
        if ((_state().get("notes_rounds") or {}).get(key) or {}).get("own_claim", True):
            release(code, owner="notes")   # only a claim this round took; a revision round's claim stays its own
        _NOTES["running"].discard(project)


AUTO_RETRIES = 2                  # errors run again by themselves this many times (user, 2026-11-24: "if theres an error
RETRY_AFTER_S = (120, 600)        # automatically run it again"), 2 min after the first stop, 10 min after the second


def _is_question(r):
    """A stop that is a real question for the user (a choice only they can make): retrying can't answer it."""
    res = r.get("result") or {}
    step = str(r.get("step") or "")
    return bool(res.get("needs_you")) and not step.startswith(("Stopped", "Didn't run", "Paused"))


def _stop_sig(step):
    """What a stop was, without its numbers and ids: two stops with the same signature stopped the same way."""
    s = str(step or "").lower()
    s = re.sub(r"^(needs you|didn't run|stopped|prep stopped)\s*:\s*", "", s)
    s = re.sub(r"\b[0-9a-f]{6,}\b|\d+(\.\d+)?", "#", s)
    return " ".join(s.split())[:80]


def _retry_text(n, why):
    """For a retry's prompt (self-diagnosis 2026-11-25, fix #5: CR-007's second round repeated the first one's stop
    exactly): which try this is, why the last one stopped, and a hint that fits that kind of stop."""
    if not n or not why:
        return ""
    w = str(why).lower()
    if "result line" in w or "ended without" in w:
        hint = ("It ended before its result line: wait for every helper's result (they run in the foreground), and end with "
                "the result line.")
    elif "ran out of time" in w or "timed out" in w:
        hint = ("It ran out of time: take the shortest route (the fast lane where its caps allow) and render the previews "
                "once, at the end.")
    elif "crashed" in w or "closed during" in w or "cut off" in w:
        hint = "It was cut off, not wrong: pick up where it stopped."
    else:
        hint = ("Find what made it stop and go another way round it; if only the user can decide it, ask on the note "
                "(status open, the question as the reply) instead of trying the same thing again.")
    return (f"\n\nRETRY (try {n} of {AUTO_RETRIES}): the last round on this stopped: \"{str(why)[:300]}\". {hint} First read what "
            "it already did (the job folder's STUDIO_LOG, the project, the notes' replies) and carry on from there: never redo "
            "finished work.")


def auto_retry_tick(t=None):
    """Every stopped fix, build or notes round from the last 6 hours runs again by itself, up to AUTO_RETRIES times, spaced
    RETRY_AFTER_S apart; a question waits for the user as before. Returns what it restarted."""
    t = t or time.time()
    out = []
    st = _state()
    for kind, rows in (("revision", st.get("revisions") or {}), ("build", st.get("builds") or {})):
        for key, r in rows.items():
            if r.get("state") != "failed" or not r.get("code") or _is_question(r):
                continue
            n = int(r.get("auto_retries") or 0)
            ended = _ts(r.get("ended")) or t
            if n and r.get("last_stop") and _stop_sig(r.get("step")) == _stop_sig(r.get("last_stop")):
                if not r.get("gave_up") and t - ended <= 6 * 3600:     # the retry stopped the same way: a third try won't help
                    (_set_rev if kind == "revision" else _set_build)(key, gave_up=True)
                    _ping(f"{r.get('code')} needs you", f"The {'fix' if kind == 'revision' else 'build'} stopped the same way twice "
                          f"({str(r.get('step') or '')[:160]}), so peeak. doesn't try a third time. Look at it, then press Run again in Control.", "ask")
                    out.append((kind + "-same", r.get("code")))
                continue
            if n >= AUTO_RETRIES or t - ended > 6 * 3600 or t - ended < RETRY_AFTER_S[min(n, len(RETRY_AFTER_S) - 1)]:
                continue
            res = rerun(kind, key)
            if res.get("ok"):
                (_set_rev if kind == "revision" else _set_build)(key, auto_retries=n + 1, last_stop=str(r.get("step") or "")[:300])
                _ping(f"{r.get('code')}: running it again", f"The {'fix' if kind == 'revision' else 'build'} stopped ({str(r.get('step') or '')[:120]}), "
                      f"so peeak. runs it again by itself (try {n + 1} of {AUTO_RETRIES}).", "info")
                out.append((kind, r.get("code")))
    tries = st.get("notes_retries") or {}           # per project, so a new round after a retry keeps the count
    for key, r in (st.get("notes_rounds") or {}).items():
        if r.get("state") != "failed" or r.get("retried") or r.get("gave_up"):
            continue
        p = r.get("project") or "-"
        rec = tries.get(p) or {}
        n = int(rec.get("n") or 0) if t - float(rec.get("t") or 0) < 6 * 3600 else 0
        ended = _ts(r.get("ended")) or t
        same = bool(n and rec.get("why") and _stop_sig(r.get("step")) == _stop_sig(rec.get("why")))
        if (n >= AUTO_RETRIES or same) and not r.get("gave_up") and t - ended <= 6 * 3600:
            stuck = [x for x in jload(os.path.join(PREVIEWS_DIR, p, "notes.json"), []) or []
                     if x.get("id") in set(r.get("ids") or []) and x.get("status") == "open"
                     and str(x.get("reply") or "").startswith(COULDNT)]
            _set_notes(key, gave_up=True)
            if stuck:                      # tried AUTO_RETRIES times: say so once, the notes wait for the user's Send
                _ping(f"{r.get('code')}: your notes stopped", f"{len(stuck)} note(s) on {p} didn't get done after {n + 1} tries"
                      + (", the same way twice" if same else "") + f" ({str(r.get('step') or '')[:120]}). They're open in peeak. "
                      "with the reason: send them again when you want.", "ask")
                out.append(("notes-stopped", r.get("code")))
            continue
        if n >= AUTO_RETRIES or t - ended > 6 * 3600 or t - ended < RETRY_AFTER_S[min(n, len(RETRY_AFTER_S) - 1)]:
            continue
        notes = jload(os.path.join(PREVIEWS_DIR, p, "notes.json"), []) or []
        again = [x for x in notes if x.get("id") in set(r.get("ids") or []) and (x.get("status") == "working" or
                 (x.get("status") == "open" and str(x.get("reply") or "").startswith(COULDNT)))]
        for x in again:                    # a question peeak. asked on a note is the user's to answer: never re-sent
            _note_post(p, x["id"], status="sent", progress=None, reply="")
        _set_notes(key, retried=True)
        with _STATE_LOCK:
            s2 = _state()
            s2.setdefault("notes_retries", {})[p] = {"n": n + 1, "t": t, "why": str(r.get("step") or "")[:300]}
            jsave(STATE, s2)
        if again:
            _ping(f"{r.get('code')}: your notes go again", f"The notes round stopped, so peeak. runs it again by itself (try {n + 1} of {AUTO_RETRIES}).", "info")
            out.append(("notes", r.get("code")))
    return out


def _ts(s):
    try:
        return time.mktime(time.strptime(str(s)[:19], "%Y-%m-%d %H:%M:%S"))
    except (TypeError, ValueError):
        return 0.0


def _options(out, question):
    """The answer buttons for a question: the worker's "options", else the choices after "Choose:" in its text."""
    opts = [str(o).strip() for o in ((out or {}).get("options") or []) if str(o).strip()]
    if not opts:
        m = re.search(r"(?:Choose|Options?|Pick one)\s*:\s*(.+?)(?:\.\s*$|$)", str(question or ""), re.S | re.I)
        if m:
            parts = re.split(r",\s*(?:or\s+)?|\s+or\s+", m.group(1).strip().rstrip("."))
            opts = [p.strip(" .") for p in parts if 2 < len(p.strip()) <= 120]
    return [o[:1].upper() + o[1:] for o in opts][:4]


def _ask_phone(kind, key, code, out, question):
    """A "needs you": to the phone with answer buttons (Telegram, when set up), and to the PC feed without a second phone ping."""
    sent = None
    try:
        import peeak_telegram
        sent = peeak_telegram.ask(kind, key, code, question, _options(out, question))
    except Exception:
        sent = None
    _ping(f"{code} needs you", question[:300], "ask", tg=False if sent else None)
    title = ((_state().get("revisions" if kind == "revision" else "builds") or {}).get(key) or {}).get("title")
    _mem(code, kind if kind in ("build", "revision") else "other", f"Stopped for the user: {question}", title)   # its batch's memory


def stock_text(code):
    """The B-roll and free-stock lines for a worker prompt (BETA 0.05 R-BROLL-04, PR-ENGINE-01 step 5 / PR-ENGINE-02 step 2; peeak_stock.py)."""
    p = _port()
    pics = "Pics.io (newest uploads first)"
    folders = "the media folders (the B-roll library)"
    main, other = (folders, pics) if settings().get("broll_source") == "folder" else (pics, folders)   # Setup: B-roll mainly from
    return (f"B-roll, first: POST http://127.0.0.1:{p}/api/shortlist {{\"code\": \"{code}\", \"lines\": [\"<each line that needs a clip>\"]}} "
            f"-> per line ONE contact sheet: the main B-roll source's clips first ({main}, the user's Setup choice), then {other} as the "
            "fallback (recent jobs and AI left out; 3 frames per clip with its ID; Pics.io rows show their upload date). Read the sheet: "
            "pick a main-source row whenever one fits, a fallback row only when none does (R-BROLL-04, user 2026-11-26); search further "
            "yourself (main source first; Pics.io: the connector's picsio_search_assets, sort_by uploadTime) only when the line is "
            "\"weak\" or nothing on its sheet fits. A Pics.io row: run its \"get\" command (tools\\picsio_get.py <asset id> "
            "\"<job>\\B-roll\\pics\": into the job, recorded for R-BROLL-03); an HDR iPhone original (color_transfer arib-std-b67) "
            "is turned to SDR before it goes in. Clips from the last 5 jobs stay out (broll_recent.py). "
            "Free stock, only when no clip from either source fits a note (PR-ENGINE-01 step 5 / PR-ENGINE-02 step 2): use peeak.'s stock service and "
            f"nothing else. POST http://127.0.0.1:{p}/api/stock/search {{\"site\": \"pexels\"|\"pixabay\"|\"mixkit\", \"query\": \"...\"}} "
            f"-> clips (AI-labelled ones are left out); /api/stock/look {{\"page\": \"<clip page>\", \"code\": \"{code}\"}} -> 3 stills, Read them "
            f"before choosing (real, fits the story side, inside 4:5); /api/stock/download {{\"page\": \"<clip page>\", \"code\": \"{code}\"}} -> "
            "the clip saved in <job>\\_edit\\stock\\ (checked with ffprobe, licence logged) and a ready \"decided\" entry: add it to your "
            "decided list with the site, page link and licence. Never Envato, paid stock, a sign-in, an account, credits or an AI clip; "
            "no free clip fits: R-BROLL-04.")

_BUILDS = globals().get("_BUILDS", {})                      # key -> thread name, in this process


def _port():
    return int((jload(os.path.join(HERE, "port.json"), {}) or {}).get("port") or 8765)


def _set_build(key, **kw):
    if _live("builds", key, kw):
        return dict(kw)
    with _STATE_LOCK:
        st = _state()
        b = st.setdefault("builds", {}).setdefault(key, {})
        b.update(kw)
        jsave(STATE, st)
        return b


def _build_result_file(code, since, title=None):
    """The build's engine_build.json in this job's folder: its batch's, by the title (2026-12-04: any folder with the code was
    read, so Batch 48's result could finish Batch 44's build)."""
    files = [f for d in _job_dirs(code, title) for f in [os.path.join(d, "_analysis", "studio", "engine_build.json")]
             if os.path.isfile(f) and os.path.getmtime(f) >= since]
    return jload(max(files, key=os.path.getmtime), None) if files else None


def _run_build(key, job):
    import peeak_worker as W
    code, t0 = job.get("code"), time.time()
    try:
        _set_build(key, state="working", started=now(), started_t=t0, pid=os.getpid(), boot=BOOT, step="Reading the job and downloading the footage")
        _mem(code, "build", "Build started in peeak.'s own worker", job.get("title"), notion=job.get("url"))

        def on(ev):
            if ev.get("type") == "assistant":
                for c in (ev.get("message") or {}).get("content") or []:
                    if c.get("type") == "tool_use":
                        inp = c.get("input") or {}
                        _set_build(key, step=f"{c.get('name')}: {str(inp.get('description') or inp.get('command') or inp.get('file_path') or '')[:120]}")
        _set_build(key, step="Reading this strategist's notes and peeak.'s lessons")
        res = W.run(BUILD_PROMPT.format(code=code, title=job.get("title"), url=job.get("url"), port=_port(), stock=stock_text(code),
                                        reviews=checks_text("build"),
                                        standing=_standing(code, job.get("title")), answer=_answer_text((_state().get("builds") or {}).get(key) or {}),
                                        brief=_brief_text(code, job.get("title")))
                    + _where(code, job.get("title"))
                    + _retry_text(((_state().get("builds") or {}).get(key) or {}).get("auto_retries"),
                                  ((_state().get("builds") or {}).get(key) or {}).get("last_stop")),
                    what="build", job=code, timeout=6 * 3600, on_line=on, extra=["--permission-mode", "auto"], finish="ENGINE_RESULT")
        txt, out = res.get("text") or "", None
        i = txt.rfind("ENGINE_RESULT")
        if i >= 0 and "{" in txt[i:]:
            try:
                out, _ = json.JSONDecoder().raw_decode(txt[txt.index("{", i):])
            except ValueError:
                out = None
        out = out if isinstance(out, dict) else None
        out = out or _build_result_file(code, t0, job.get("title"))
        out = out if isinstance(out, dict) else None
        _count_standing(out)
        if res.get("limited"):
            _set_build(key, state="queued", manual=True, queued_at=now(),
                       step="Paused: Claude's usage limit is reached; it starts again when the limit resets")
            release(code, owner="build")
            _ping(f"{code}: build paused", "Claude's usage limit is reached on this account; peeak. starts it again later.", "warn")
            return
        ok = bool(out and out.get("ok") and not out.get("needs_you"))
        qa_note = _qa_note(out) if ok else ""     # BETA-01 2026-11-23: "qa" PASS|FAIL and "open" (MUSTs/FAILs still open)
        _set_build(key, state="done" if ok else "failed", ended=now(), secs=res.get("secs"), result=out or {"ok": False, "error": res.get("error") or txt[-400:]},
                   project=(out or {}).get("project"),
                   step=("Built: ready to view" + (f" · {qa_note}" if qa_note else "")) if ok
                   else f"Needs you: {(out or {}).get('needs_you') or _ended_why(res)}")
        final = True
        _mem(code, "build", _mem_result("Build", ok, out, res), job.get("title"), project=(out or {}).get("project"))
        if ok:
            _learn_build(key, job, code, out, t0)
            dec = len(out.get("decided") or [])
            _ping(f"{code} is built", f"Ready to view in peeak.{f' · {dec} decided for you' if dec else ''}{f' · {qa_note}' if qa_note else ''}.",
                  "warn" if qa_note else "done")
            # the hand-over file turns peeak.'s card from building to ready; the build round can skip it (CR-055, 2026-11-26)
            d = _job_dir(code, job.get("title"))
            ho = os.path.join(d, "_analysis", "studio", "HANDOVER.json") if d else None
            if ho and not os.path.isfile(ho):
                jsave(ho, {"at": now(), "project": out.get("project")})
        else:
            _ask_phone("build", key, code, out, str((out or {}).get("needs_you") or res.get("error") or "the build didn't finish"))
    except Exception as e:
        if locals().get("final"):          # a 6-hour build that finished is never rerun over a report slip
            _RT["after_build_error"] = f"{code}: {e.__class__.__name__}: {e}"[:200]
        else:
            _set_build(key, state="failed", ended=now(), step=f"Didn't run: {e}"[:200])
    finally:
        release(code, owner="build")
        _BUILDS.pop(key, None)


# ---------- Overnight builds (user, 2026-11-23: "Yes, overnight builds") ----------
# Inside the night window (Setup ▸ Overnight builds, default 23:00–07:00) the build queue runs even with auto_builds off and
# without the daytime test limits: new clip jobs, prepped ones first, then oldest first; up to night_max_jobs at once and
# night_cap started per night. Windows stays awake through the window so a job landing at 2 am is still picked up. When the
# window ends, a morning summary goes to peeak. and the phone. AI jobs never build at night (they ask first).
NIGHT_FILE = os.path.join(APPDATA, "night.json")   # the morning summaries, kept across restarts


def _hm(s):
    h, m = str(s).split(":")
    return int(h) * 60 + int(m)


def night_id(s=None, t=None):
    """The night this moment belongs to (the date the window started, e.g. "2026-11-23" for 23:00 on the 23rd until 07:00 on
    the 24th), or None outside the window or with overnight builds off."""
    s = s or settings()
    if not s.get("overnight"):
        return None
    lt = time.localtime(t or time.time())
    cur, a, b = lt.tm_hour * 60 + lt.tm_min, _hm(s["night_from"]), _hm(s["night_to"])
    if a == b:
        return None
    if a < b:                                   # a window inside one day (e.g. 01:00–06:00)
        return time.strftime("%Y-%m-%d", lt) if a <= cur < b else None
    if cur >= a:                                # it wraps midnight: before midnight it's tonight
        return time.strftime("%Y-%m-%d", lt)
    if cur < b:                                 # after midnight it's the night that started yesterday
        return time.strftime("%Y-%m-%d", time.localtime((t or time.time()) - 86400))
    return None


def _job_dirs(code, title=None):
    """This job's folders ("<batch>_<code>"), newest first, at the top of the jobs' root or one month folder down (friends' bug
    report, 2026-12-01). With a title, only its batch's (2026-12-04: the newest batch's folder with that code was taken, so
    Batch 44's CR-036 read Batch 48's PREP, HANDOVER and engine results). Without one, two batches of the code give none."""
    import peeak_key as K
    hits = [d for d in _paths().job_dirs(code) if os.path.isdir(d)]
    b = K.batch(title)
    if b:
        return [d for d in hits if K.batch(os.path.basename(d)) == b]
    return hits if len({K.batch(os.path.basename(d)) for d in hits} - {None}) <= 1 else []


def _job_dir(code, title=None):
    hits = _job_dirs(code, title)
    return hits[0] if hits else None


def _job_path(code, title):
    """Where this job's folder is (or goes) on this PC."""
    d = _batch_folder(code, title)
    if d:
        return d
    m = re.match(r"\s*(Batch\s*\d+)_", str(title or ""), re.I)
    return _paths().job_folder(m.group(1), code) if m else os.path.join(_paths().work_root(), f"<batch>_{code}")


def _where(code, title):
    """A line for every Claude run: this PC's job folder. BETA 0.05's folder.work is the author's Desktop path; a friend's jobs sit
    under Setup's work folder, often in month folders (friends' bug report, 2026-12-01)."""
    try:
        return (f"\nJob folder on this PC: {_job_path(code, title)} (use it wherever BETA 0.05 says folder.work; this PC's job "
                f"folders live under {_paths().work_root()}).")
    except Exception:
        return ""


def prepped(code, title=None):
    """The new-job check (PR-INTAKE-05) already downloaded and prepped it: those build first at night."""
    d = _job_dir(code, title)
    return bool(d and os.path.isfile(os.path.join(d, "_analysis", "PREP.md")))


PREPPING_STALE_S = 4 * 3600       # a marker older than this was left by a crashed check (a full prep takes ~7-9 min + downloads)


def prepping(code, title=None):
    """The new-job check is downloading/prepping it right now (<job>\\_analysis\\prep\\prepping.json, written before the first
    download, removed by prep_job.py at its end; BETA-01, 2026-11-23): don't build a job whose footage is still landing."""
    d = _job_dir(code, title)
    p = os.path.join(d, "_analysis", "prep", "prepping.json") if d else None
    return bool(p and os.path.isfile(p) and time.time() - os.path.getmtime(p) < PREPPING_STALE_S)


def night_view(s=None, pj=None):
    """For Setup and the menu: the window, whether it's on now, what started tonight, what waits, the last summary."""
    s = s or settings()
    nid = night_id(s)
    builds = builds_view()
    jobs = (jload(os.path.join(HERE, "jobs.json"), {}) or {}).get("jobs") or []
    import peeak_key as K
    st = {_label(b.get("title"), b.get("code")): True for b in builds if b.get("state") in ("working", "done", "failed")}
    try:
        st.update(started_codes(pj) if pj else {})         # started in a Claude tab: not waiting for the night
    except Exception:
        pass
    waiting = [j for j in jobs if _is_new(j) and not j.get("ai") and j.get("code") and K.find(st, j.get("title"), j["code"]) is None
               and not claimed(j["code"])]
    nf = jload(NIGHT_FILE, {}) or {}
    return {"on": s.get("overnight"), "now": nid, "from": s["night_from"], "to": s["night_to"], "max": s["night_max_jobs"], "cap": s["night_cap"],
            "started": [b.get("code") for b in builds if nid and b.get("night") == nid],
            "waiting": [{"code": j["code"], "title": j.get("title"), "prepped": prepped(j["code"], j.get("title")), "prepping": prepping(j["code"], j.get("title"))} for j in waiting][:20],
            "summary": nf.get("last"), "seen": nf.get("seen")}


def night_summary(nid):
    """What happened in night nid: builds started that night, plus revisions that finished in it. Sent once."""
    s = settings()
    builds = [b for b in builds_view() if b.get("night") == nid]
    a = time.mktime(time.strptime(f"{nid} {s['night_from']}", "%Y-%m-%d %H:%M"))
    revs = [r for r in revision_view() if r.get("ended") and str(r.get("ended")) >= time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(a))]
    rows = []
    for b in builds:
        res = b.get("result") or {}
        state = b.get("state")
        rows.append({"code": b.get("code"), "title": b.get("title"), "project": b.get("project"), "kind": "build",
                     "state": "built" if state == "done" else "running" if state == "working" else "paused" if state == "queued" else "needs you",
                     "why": res.get("needs_you") or (res.get("error") if state == "failed" else "") or "",
                     "decided": len(res.get("decided") or []), "secs": b.get("secs")})
    for r in revs:
        res = r.get("result") or {}
        rows.append({"code": r.get("code"), "title": r.get("title"), "project": r.get("project") or res.get("project"), "kind": "revision",
                     "state": "fixed" if r.get("state") == "done" else "needs you", "why": res.get("needs_you") or "",
                     "decided": len(res.get("decided") or []), "secs": None})
    return {"night": nid, "at": now(), "rows": rows,
            "built": sum(1 for x in rows if x["state"] in ("built", "fixed")), "needs_you": sum(1 for x in rows if x["state"] == "needs you"),
            "running": sum(1 for x in rows if x["state"] == "running")}


def night_tick(t=None):
    """Once the window ends: the morning summary (peeak. + Telegram), once per night."""
    s = settings()
    if not s.get("overnight"):
        return None
    t = t or time.time()
    if night_id(s, t):
        return None                             # still night
    day = time.strftime("%Y-%m-%d", time.localtime(t))
    end = time.mktime(time.strptime(f"{day} {s['night_to']}", "%Y-%m-%d %H:%M"))   # the window's most recent end
    if end > t:
        end -= 86400
    if t - end > 6 * 3600:                      # only the morning after, within 6 hours of the end (peeak. closed all morning: skipped)
        return None
    nid = night_id(s, end - 60)
    if not nid:
        return None
    import peeak_store
    with peeak_store.locked(NIGHT_FILE):
        return _night_morning(s, nid, peeak_store.load_strict(NIGHT_FILE, {}))


def _night_morning(s, nid, nf):
    start = time.mktime(time.strptime(f"{nid} {s['night_from']}", "%Y-%m-%d %H:%M"))
    if float(nf.get("enabled_at") or 0) > start:
        return None                             # switched on after that night began: no summary for it
    if nid in (nf.get("sent") or []):
        return None
    summ = night_summary(nid)
    nf.setdefault("sent", []).append(nid)
    nf["sent"] = nf["sent"][-30:]
    if summ["rows"]:
        nf["last"] = summ
        nf["seen"] = None
        lines = [f"{'✓' if x['state'] in ('built', 'fixed') else '…' if x['state'] == 'running' else '⏸' if x['state'] == 'paused' else '❗'} "
                 f"{x['code']} {x['kind']}: {x['state']}" + (f" ({x['why'][:80]})" if x['why'] else "") for x in summ["rows"]]
        _ping("☀️ Good morning: the night's work", f"{summ['built']} ready to view" + (f", {summ['needs_you']} need you" if summ['needs_you'] else "")
              + (f", {summ['running']} still running" if summ['running'] else "") + ".\n" + "\n".join(lines), "done" if not summ["needs_you"] else "warn")
    jsave(NIGHT_FILE, nf)
    return summ


def _job_tab(pj, job):
    """Every job its own Claude tab (user 2026-11-27: "make sure all ads get their own work tabs in claude", with "Keep the
    engine"): a build the engine starts also asks the clip jobs' mother tab (Setup ▸ Claude tabs) for the job's own tab, a
    card the user clicks once. That tab is for work on the job by hand and reads what the engine did; it never builds or
    fixes while the engine's claim is there (PR-BUILD-04 step 6, Job tabs)."""
    try:
        if pj and job.get("code"):
            pj.request("job_tab", {k: job.get(k) for k in ("code", "title", "url", "board")})
    except Exception:
        pass


def ai_queue_tick():
    """AI jobs waiting for their free quote (user 2026-11-28: "start all jobs in peeak. for now", then "One at a time"): the
    next one's quote starts as soon as Setup's AI jobs at once allows (peeak_ai's guard), oldest first, one per beat. A job
    that already has an AI run (anything but declined) leaves the queue untouched: a new quote would wipe its state."""
    s = settings()
    q = [j for j in (s.get("ai_queue") or []) if isinstance(j, dict) and j.get("code")]
    if not q or not s.get("ai_jobs") or s.get("paused"):
        return
    import peeak_ai as ai
    if ai._guard(s):
        return                             # another AI job holds the slot
    job, rest = q[0], q[1:]
    cur = (ai.state().get("jobs") or {}).get(job["code"]) or {}
    redo = cur.get("state") == "failed" and not (cur.get("approved") or "refs" in cur or "video" in cur)   # only its quote failed
    if cur.get("state") not in (None, "declined") and not redo:
        set_settings({"ai_queue": rest})
        return
    res = ai.quote({k: job.get(k) for k in ("code", "title", "url")}, s)
    if not res.get("ok") and ("at once" in str(res.get("error")) or "one at a time" in str(res.get("error"))):
        return                             # the slot went to another job in between: next beat
    set_settings({"ai_queue": rest})
    if res.get("ok"):
        try:                               # its own Claude tab too, as Get a quote does (job_tab)
            import peeak_jobs as pj
            pj.request("job_tab", dict(job, ai=True))
        except Exception:
            pass
    _ping(f"{'Quote started' if res.get('ok') else 'Quote not started'} · {job['code']}",
          "The next AI job in the queue: its free quote is being made." if res.get("ok") else str(res.get("error"))[:200],
          "start" if res.get("ok") else "warn")


def ai_auto_tick():
    """Setup ▸ AI jobs ▸ Approve AI quotes by themselves (user 2026-11-28: "automatically approve any and all ai jobs
    disregarding the cost ... just tell the amount so at least we have a basis"): a quote made since the switch went on is
    approved at its own suggested cap, the one Control offers (the quote, its redo allowance and 10%), so a run still stops
    there, and peeak. pings the amount. The references check still waits for the user. One per beat, as Setup's AI jobs at
    once allows (peeak_ai's guard)."""
    s = settings()
    if not (s.get("ai_jobs") and s.get("ai_auto_approve") and s.get("ai_auto_at")):
        return
    import peeak_ai as ai
    for key, j in sorted((ai.state().get("jobs") or {}).items(), key=lambda kv: str(kv[1].get("ended") or "")):
        q, c = j.get("quote") or {}, ai._num((j.get("quote") or {}).get("credits"))
        if j.get("state") != "quoted" or not c or str(j.get("ended") or j.get("updated") or "") < s["ai_auto_at"]:
            continue
        if q.get("open_points"):           # points for the user to decide (CR-050, 2026-11-28: a minors-rule question): never by itself
            if not j.get("auto_skipped"):
                ai._set(key, auto_skipped=now())
                _ping(f"Quote needs you · {j.get('code') or key}", "Not approved by itself: it has open points to decide first. "
                      + str(q["open_points"])[:300], "warn")
            continue
        cap = ai.suggested_cap(q)
        if ai.approve(key, cap, s).get("ok"):
            _ping(f"Approved by itself · {j.get('code') or key}",
                  f"{c:,.0f} Revana credits quoted (about ${c / 100:,.2f}), capped at {cap:,}. The references are being made; "
                  "their check still waits for you.", "start")
            return


def builds_run(pj):
    """Start the next new clip jobs, oldest first, while fewer than max_jobs builds run (revisions don't count). Only with
    auto_builds on, or inside the overnight window; never an AI job (they ask first); while testing (daytime) only test_codes.
    Claimed jobs are left alone."""
    s = settings()
    st = _state()
    builds = st.setdefault("builds", {})
    for key, b in _left_working("builds", st):
        release(b.get("code"), owner="build")
        if int(b.get("resumed") or 0) < 1:     # cut off by peeak. closing: it runs again by itself, once (user, 2026-11-24)
            _set_build(key, state="queued", manual=True, queued_at=b.get("queued_at") or now(), resumed=int(b.get("resumed") or 0) + 1,
                       result=None, pid=None, step="peeak. closed during the build: it runs again by itself")
            _mem(b.get("code"), "build", "The build was cut off by peeak. closing: it runs again by itself", b.get("title"))
        else:
            _set_build(key, state="failed", ended=now(), step="Stopped: peeak. closed during the build again; press Run again in Control")
    nid = night_id(s)
    import threading
    import peeak_worker as W
    if W.USAGE.get("limited"):
        return
    limit = s["night_max_jobs"] if nid else s["max_jobs"]
    running = sum(1 for b in _state().get("builds", {}).values() if b.get("state") == "working")
    if running >= limit:
        return
    # jobs the user started in peeak. go first, oldest first (user, 2026-11-23: "every single job that gets started in Peak
    # gets their own work tab so that they don't need to line up for a queue"): one worker each, up to max_jobs at once
    for key, b in sorted(((k, b) for k, b in (_state().get("builds") or {}).items() if b.get("manual") and b.get("state") == "queued"),
                         key=lambda kb: kb[1].get("queued_at") or ""):
        if running >= limit:
            return
        code = b.get("code")
        if claimed(code) or prepping(code, b.get("title")) or _intake_running(code, b.get("title")) or code in _codes_busy():
            continue                       # its footage is still landing, or another producer has it: next tick
        if time.time() - _RT.get("last_build_start", 0) < 20:
            return                         # a short gap between starts, so two downloads don't begin in the same second
        _RT["last_build_start"] = time.time()
        claim(code, "build: started in peeak.", owner="build", title=b.get("title"))
        _set_build(key, state="working", step="Starting: reading the job", started_queue=now(), pid=os.getpid(), boot=BOOT)   # ours from now
        _job_tab(pj, {"code": code, "title": b.get("title"), "url": b.get("url")})
        _BUILDS[key] = code
        threading.Thread(target=_run_build, args=(key, {"code": code, "title": b.get("title"), "url": b.get("url"), "id": key}),
                         name=f"build-{code}", daemon=True).start()
        running += 1
    if not s.get("auto_builds") and not nid:
        return
    if nid and sum(1 for b in _state().get("builds", {}).values() if b.get("night") == nid) >= s["night_cap"]:
        return                             # tonight's cap is reached: the rest wait for the day (or tomorrow night)
    jobs = (jload(os.path.join(HERE, "jobs.json"), {}) or {}).get("jobs") or []
    tc = [] if nid else (s.get("test_codes") or [])
    import peeak_key as K
    started = started_codes(pj)            # Start pressed for it already: the Claude tab (or its job tab) builds it, never twice
    nxt = 0 if nid else float(s.get("test_next_after") or 0)
    seen = {k: v.get("first_seen") for k, v in (history().get("jobs") or {}).items()} if nxt else {}
    order = (lambda j: (not prepped(j["code"], j.get("title")), j.get("created") or "")) if nid else (lambda j: j.get("created") or "")
    for j in sorted((j for j in jobs if _is_new(j) and not j.get("ai") and j.get("code")), key=order):
        key, code = jkey(j), j["code"]
        if tc and code.upper() not in tc and not nxt:
            continue
        if nxt:                            # test: only the next new clip job that arrives after the test was switched on
            try:
                fs = time.mktime(time.strptime(str(seen.get(key))[:19], "%Y-%m-%d %H:%M:%S"))
            except ValueError:
                continue
            if fs < nxt:
                continue
        b = builds.get(key) or {}
        if (b.get("state") in ("working", "done", "failed", "cancelled") or b.get("manual") or claimed(code)
                or K.find(started, j.get("title"), code) is not None):
            continue
        if _made_before(j):                # built by hand before peeak. knew it (friends' bug reports, 2026-12-01: CR-008)
            continue
        if _intake_running(code, j.get("title")) or code in _codes_busy():   # its prep or a notes round is on it: two writers
            continue
        if prepping(code, j.get("title")):   # its footage is still landing (the new-job check's prep): next tick
            continue
        if nxt:
            set_settings({"test_next_after": 0, "test_codes": [code]})   # that one job only
            _ping(f"🧪 Background build test: {code}", f"{code} just landed, so peeak. builds it in the background (no tab, no click). "
                  "The mother tab leaves it alone (the engine's claim).", "info")
        if time.time() - _RT.get("last_build_start", 0) < 120:   # starts 2 min apart (PR-ENGINE-02 step 3: B-roll picks)
            return
        _RT["last_build_start"] = time.time()
        claim(code, "build: the engine builds this job", owner="build", title=j.get("title"))
        _job_tab(pj, j)
        _set_build(key, code=code, title=j.get("title"), url=j.get("url"), state="working", queued_at=b.get("queued_at") or now(),
                   pid=os.getpid(), boot=BOOT, **({"night": nid} if nid else {}))
        _BUILDS[key] = code
        threading.Thread(target=_run_build, args=(key, dict(j)), name=f"build-{code}", daemon=True).start()
        running += 1
        if running >= limit:
            return
        if nid and sum(1 for b in _state().get("builds", {}).values() if b.get("night") == nid) >= s["night_cap"]:
            return


MADE_STAGES = ("final qa", "ready for upload", "uploaded", "delivered", "done")


def _is_new(j):
    """A job to prep or build: kind "new", and its Notion stage isn't one where the ad is already made (friends' bug reports,
    2026-12-01: CR-008 in Final QA with Status "Not started" was built again; a jobs.json from before 1.0.24 still says "new")."""
    return j.get("kind") == "new" and not any(x in str(j.get("stage") or "").lower() for x in MADE_STAGES)


def _made_before(job):
    """A CapCut project or a peeak. preview for this job (its batch and code) already exists: someone built it, so an automatic
    build would only make a second copy (CR-008 was built again although v3 had three revision rounds)."""
    import peeak_key as K
    title, code = str(job.get("title") or ""), str(job.get("code") or "")
    if not K.same_code(title, code):
        return False
    want = K.key(title)                # batch AND code exactly: "batch 44 cr-05" was a prefix of "batch 44 cr-050 ..."
    roots = [os.path.join(HERE, "previews"),
             os.path.join(os.environ.get("LOCALAPPDATA", ""), "CapCut", "User Data", "Projects", "com.lveditor.draft")]
    for root in roots:
        try:
            names = os.listdir(root)
        except OSError:
            continue
        if any(K.key(n) == want for n in names):
            return True
    return False


def queue_build(job):
    """Start pressed in peeak. (user, 2026-11-23: no BETA-01 tab, "Claude only take the task and then Peak builds it"): the
    job joins peeak.'s own build queue; builds_run starts it on a free worker (max_jobs at once, default 2). Clip jobs only:
    an AI job goes through peeak_ai (its own quote and approvals)."""
    code = (job or {}).get("code")
    if not code:
        return {"ok": False, "error": "this job has no code"}
    if (job.get("ai") or re.search(r"(?<![A-Za-z0-9])AI(?![A-Za-z0-9])", str(job.get("title") or ""))):
        return {"ok": False, "error": f"{code} is an AI job: use 🤖 Get a quote"}
    key = jkey(job)
    b = (_state().get("builds") or {}).get(key) or {}
    if b.get("state") in ("working", "queued"):
        return {"ok": True, "already": True, "state": b.get("state")}
    if b.get("state") == "done":
        return {"ok": False, "error": f"{code} is built already: open it with Review"}
    if claimed(code):
        return {"ok": False, "error": f"{code} is being worked on already"}
    queued = sum(1 for x in (_state().get("builds") or {}).values() if x.get("manual") and x.get("state") == "queued")
    working = sum(1 for x in (_state().get("builds") or {}).values() if x.get("state") == "working")
    _set_build(key, code=code, title=job.get("title"), url=job.get("url"), state="queued", manual=True, queued_at=now(),
               step="Waiting for a free worker" if working >= settings()["max_jobs"] else "Starting in a moment", result=None)
    return {"ok": True, "queued": True, "ahead": queued, "working": working, "max_jobs": settings()["max_jobs"],
            "paused": settings().get("paused")}


def cancel_build(code, title=None, key=None):
    """Take a started job off peeak.'s queue before a worker has it. key (the Notion page, jkey) or title (its Notion name)
    say which job; with the code alone, only while one batch of that code waits (two give an error, never a guess)."""
    import peeak_key as K
    q = [(k, b) for k, b in (_state().get("builds") or {}).items() if b.get("state") == "queued" and b.get("manual")]
    if key:
        hits = [(k, b) for k, b in q if k == jkey({"id": key}) or k == key]
    else:
        hits = [(k, b) for k, b in q if K.match(K.label_of(b.get("title"), b.get("code")), title, code)]
        if len({K.batch(b.get("title")) for _, b in hits}) > 1:
            return {"ok": False, "error": f"two batches of {code} wait in the queue: say which (its Notion name)"}
    if not hits:
        return {"ok": False, "error": "it isn't waiting in peeak.'s queue"}
    _set_build(hits[0][0], state="cancelled", step="Taken off the queue", manual=False)
    return {"ok": True}


def started_codes(pj, days=3):
    """{job key (peeak_key.label_of: "batch44|CR-036"): its newest Start request} for Starts pressed in the last few days that
    weren't refused (waiting, taken or done). Those jobs are under Working on, and the background build leaves them alone (the
    tab or its job tab has them). Look one up with peeak_key.find (2026-12-04: keyed by the code, Batch 48's Start counted
    for Batch 44's CR-036)."""
    import peeak_key as K
    out, t = {}, time.time()
    for r in pj.requests(80):              # newest first
        if r.get("kind") not in ("start_job", "start_ai_job") or r.get("status") not in ("waiting", "taken", "done"):
            continue
        code = (r.get("job") or {}).get("code")
        lb = K.label_of((r.get("job") or {}).get("title"), code)
        try:
            if t - time.mktime(time.strptime(str(r.get("at"))[:19], "%Y-%m-%d %H:%M:%S")) > days * 86400:
                continue
        except ValueError:
            continue
        if lb and lb not in out:
            out[lb] = r
    return out


def builds_view():
    out = []
    for key, b in (_state().get("builds") or {}).items():
        out.append(dict(b, key=key))
    return sorted(out, key=lambda b: b.get("queued_at") or "")


def revision_view(t=None):
    t = t or time.time()
    wait = settings()["revision_wait_min"] * 60
    out = []
    for key, r in (_state().get("revisions") or {}).items():
        left = max(0, wait - (t - float(r.get("last_change") or t))) if r.get("state") == "waiting" else 0
        out.append(dict(r, key=key, wait_left_s=int(left)))
    return sorted(out, key=lambda r: r.get("since") or 0)


# ---------- Notion Status ----------


# ---------- the loop's one step ----------
# The boards' views (BETA 0.05 PR-INTAKE-01): querying a VIEW has no quota, while rows/SQL queries share the workspace's
# small hourly Query Data Source allowance (it ran out in testing 2026-11-22). So the frequent sync reads only views.
VIEWS = [("Creator Program Pipeline", "Ready for Editing", "<Notion id>"),
         ("Creator Program Pipeline", "Editing", "<Notion id>"),
         ("Content Pipeline", "Ready for Editing", "<Notion id>"),
         ("Content Pipeline", "Editing", "<Notion id>"),
         ("Content Pipeline", "Final QA", "<Notion id>"),
         # the editor's own page (2026-11-26): Uploaded since 16 Nov, and Ready for Upload / Uploaded this week, both for this
         # editor only. Ready for Upload is an "in progress" stage, so a CR job leaving Final QA lands in the second one; once
         # seen, a Ready for Upload or Uploaded job is kept (the views below don't hold every older one)
         ("Content Pipeline", "Uploaded", "<Notion id>"),
         ("Content Pipeline", "Delivered this week", "<Notion id>")]
VIEW_RE = re.compile(r"^view://[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}$")
VIEWS_CFG = os.path.join(os.path.expanduser("~"), ".claude", "manly-config.json")   # "notion_views" (outside AppData: see job_views)
NO_VIEWS = ("peeak. couldn't find your Notion job boards yet: Setup ▸ Find my job boards tries again (it needs the Notion "
            "connector on your Claude account)")
# The views a job read asks for: each board's views for an editor's jobs (BETA 0.05 PR-INTAKE-01; the peeak-setup skill's list)
WANT_VIEWS = {"Content Pipeline": ("Ready for Editing", "Editing", "Final QA"),
              "Creator Program Pipeline": ("Ready for Editing", "Editing")}
VIEWS_PROMPT = """You are finding peeak.'s Notion job views. Read-only: use only notion-search and notion-fetch, never change anything.
1. notion-search for "Content Pipeline", then for "Creator Program Pipeline": each is a page or a database with that exact title.
2. notion-fetch each one. When it is a page, find the job database inside it (Content Pipeline holds it as "All Concepts") and
   notion-fetch that database too. A database's answer lists its views, each with its name and a view:// link.
3. Reply with ONLY this JSON list, one entry for each view below that you found, the link copied exactly (never guess one):
[{"board": "Content Pipeline", "view": "Ready for Editing", "url": "view://..."}, ...]
The views: Content Pipeline: "Ready for Editing", "Editing", "Final QA". Creator Program Pipeline: "Ready for Editing", "Editing"."""
_FV = globals().get("_FV") or {"at": 0.0, "res": None, "busy": False}


def job_views():
    """[(board, view, url)]: the views a read asks for. The installed kit ships without the boards' links (friends' bug reports,
    2026-12-01: every view was "<Notion id>", so no read ever worked), so "set up peeak" finds each PC's with the Notion
    connector and saves them as "notion_views" in ~\\.claude\\manly-config.json, which a Claude tab and peeak. both see
    (a tab of the Claude app writes AppData into the app's private copy). This PC's own VIEWS win when they are real links."""
    own = [v for v in VIEWS if VIEW_RE.match(str(v[2]))]
    if own:
        return own
    cfg = (jload(VIEWS_CFG, {}) or {}).get("notion_views") or []
    return [(str(v.get("board") or ""), str(v.get("view") or ""), v["url"]) for v in cfg
            if isinstance(v, dict) and VIEW_RE.match(str(v.get("url") or ""))]


class NotionRefused(RuntimeError):
    """Notion answered, and the answer is an error: asking again through Claude can't help, so the read stops here."""


NOTION_PROMPT = """You are peeak.'s job-list fetcher. Use ONLY the Notion query tool (notion-query-data-sources), read-only.
Make exactly these {n} calls, each with exactly the input given (you may make them all at once), and nothing else:
{queries}
Never change an input, never use rows or SQL mode, never retry a refused call, never read or filter the answers
(peeak. reads them). When the calls are made, reply with the single word DONE."""


FINDME_PROMPT = """Use the Notion tool notion-get-users once to search the workspace's users for the name "{q}" (pass it as the
search query; ask for up to 20 users). Then reply with just the word DONE. Do nothing else."""


def _users_from(texts):
    """[{id, name, email}] from notion-get-users answers (people only, never bots), each user once."""
    users, seen = [], set()

    def walk(v):
        if isinstance(v, dict):
            uid = str(v.get("id") or "").replace("user://", "")
            if re.match(r"^[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}$", uid) and v.get("name") and v.get("type", "person") != "bot":
                if uid not in seen:
                    seen.add(uid)
                    users.append({"id": uid, "name": str(v.get("name")), "email": str(v.get("email") or (v.get("person") or {}).get("email") or "")})
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    for txt in texts:
        m = re.search(r"saved to (.+?\.txt)", txt)
        try:
            walk(json.loads(open(m.group(1), encoding="utf-8").read() if m else txt))
        except Exception:
            for mm in re.finditer(r'"id"\s*:\s*"(?:user://)?([0-9a-f\-]{32,36})"[^{}]*?"name"\s*:\s*"([^"]+)"(?:[^{}]*?"email"\s*:\s*"([^"]*)")?', txt):
                if mm.group(1) not in seen:
                    seen.add(mm.group(1)); users.append({"id": mm.group(1), "name": mm.group(2), "email": mm.group(3) or ""})
    return users


def _mcp():
    """peeak_notion_mcp when Connect Notion is done on this PC, else None."""
    try:
        import peeak_notion_mcp as M
        return M if M.status().get("connected") else None
    except Exception:
        return None


def _find_me_mcp(q):
    """The editor's Notion user through Notion's own sign-in (2026-12-14: no Claude run, no admin). None = not connected."""
    M = _mcp()
    if not M:
        return None
    return _users_from([M.call("notion-get-users", {"query": q, "page_size": 20})])


def _fetch_text(M, ref):
    """A notion-fetch answer's text (the answer is JSON with "text"; older answers are the text itself)."""
    t = M.call("notion-fetch", {"id": ref})
    try:
        d = json.loads(t)
        return str(d.get("text") or t) if isinstance(d, dict) else t
    except ValueError:
        return t


DB_TAG = re.compile(r'<database url=\\?"([^"\\]+)\\?"')


def _find_views_mcp():
    """[{board, view, url}] for WANT_VIEWS, found through Notion's own sign-in: search each board by its exact title, fetch it
    (a database lists its views; a page holds the job database, Content Pipeline's under "All Concepts"), and keep only links
    Notion named with the wanted view's name. None = not connected."""
    M = _mcp()
    if not M:
        return None
    found = {}
    for board, wanted in WANT_VIEWS.items():
        try:
            res = json.loads(M.call("notion-search", {"query": board})).get("results") or []
        except (ValueError, AttributeError):
            res = []
        hits = [r for r in res if isinstance(r, dict) and str(r.get("title") or "").strip() == board]
        hits.sort(key=lambda r: r.get("type") != "database")      # a database first: its answer has the views
        for hit in hits[:3]:
            texts = [_fetch_text(M, hit.get("id"))]
            if not _view_names(texts):                            # a page: the job database inside it
                body = texts[0]
                cut = body.find("All Concepts")
                dbs = DB_TAG.findall(body[cut:] if cut >= 0 else body) or DB_TAG.findall(body)
                for db in dbs[:4]:
                    t = _fetch_text(M, db)
                    if set(_view_names([t]).values()) & set(wanted):
                        texts.append(t)
                        break
            names = _view_names(texts)
            for h, n in names.items():
                if n in wanted and (board, n) not in found and len(h) == 32:
                    found[(board, n)] = {"board": board, "view": n,
                                         "url": f"view://{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"}
            if all((board, n) in found for n in wanted):
                break
    return [found[(b, n)] for b, ns in WANT_VIEWS.items() for n in ns if (b, n) in found]


def find_me(name):
    """First run (2026-11-23: the user ID was the friends' hurdle at login): the editor types their Notion name and peeak.'s
    background Claude looks them up with the Notion connector (read-only, users only). Returns {"ok", "users": [{id, name,
    email}]} for the editor to pick from."""
    import peeak_worker as W
    q = re.sub(r"[^\w .'\-]", "", str(name or ""), flags=re.U).strip()[:60]
    if len(q) < 2:
        return {"ok": False, "error": "type at least 2 letters of your name"}
    try:
        mine = _find_me_mcp(q)             # Connect Notion done: Notion answers itself, in a second (2026-12-14)
    except Exception:
        mine = None                        # a failed sign-in read: Claude's connector below
    if mine is not None:
        ql = q.lower()
        mine.sort(key=lambda u: (ql not in u["name"].lower(), u["name"].lower()))
        return {"ok": True, "users": mine[:12], "via": "notion"}
    if not W.auth().get("signed_in"):
        return {"ok": False, "error": "connect Notion first (the button above), then peeak. can look you up", "need_signin": True}
    answers = []

    def on(ev):
        for c in (ev.get("message") or {}).get("content") or []:
            if isinstance(c, dict) and c.get("type") == "tool_result":
                cont = c.get("content")
                if isinstance(cont, list):
                    cont = "".join(x.get("text", "") for x in cont if isinstance(x, dict))
                answers.append(str(cont or ""))
    r = W.run(FINDME_PROMPT.format(q=q), what="find editor", model="haiku", timeout=240, on_line=on,
              tools=["mcp__claude_ai_Notion__notion-get-users"],
              extra=["--disallowedTools", "Bash,PowerShell,Agent,Task,Write,Edit,NotebookEdit,WebFetch,WebSearch,Read,Grep,Glob"])
    if r.get("limited"):
        return {"ok": False, "error": "Claude's usage limit is reached right now: try again later, or paste your ID below"}
    users = _users_from(answers)
    ql = q.lower()
    users.sort(key=lambda u: (ql not in u["name"].lower(), u["name"].lower()))
    if not answers:
        return {"ok": False, "error": "Notion didn't answer (is the Notion connector set up on this Claude account?) · paste your ID below instead",
                "secs": r.get("secs")}
    return {"ok": True, "users": users[:12], "secs": r.get("secs")}


def _answer_texts(ev, out):
    """The text of each tool answer in a stream event, also a big answer Claude saved to a file ("saved to <path>.txt")."""
    for c in (ev.get("message") or {}).get("content") or []:
        if isinstance(c, dict) and c.get("type") == "tool_result":
            cont = c.get("content")
            if isinstance(cont, list):
                cont = "".join(x.get("text", "") for x in cont if isinstance(x, dict))
            cont = str(cont or "")
            m = re.search(r"saved to (.+?\.txt)", cont)
            if m:
                try:
                    with open(m.group(1).strip(), encoding="utf-8", errors="replace") as f:
                        big = f.read()
                    try:                           # the saved answer is JSON ({"title", "text", ...}): its text, unescaped
                        d = json.loads(big)
                        big = str(d.get("text") or big) if isinstance(d, dict) else big
                    except ValueError:
                        pass
                    cont += "\n" + big
                except OSError:
                    pass
            out.append(cont)


VIEW_TAG = re.compile(r'<view url="(view://[0-9a-f\-]{32,36})">\s*(\{.*?\})\s*</view>', re.S)


def _view_names(answers):
    """{view id (hex only): its name} from Notion's own database answers (<view url="view://…"> {"name": …} </view>)."""
    out = {}
    for m in VIEW_TAG.finditer("\n".join(answers)):
        try:
            name = json.loads(m.group(2)).get("name")
        except (ValueError, AttributeError):
            continue
        if isinstance(name, str):
            out[re.sub(r"[^0-9a-f]", "", m.group(1)[len("view://"):].lower())] = name.strip()
    return out


def pick_views(reply, answers):
    """The wanted views in Claude's JSON reply whose link Notion's own answers really hold (a made-up link never gets in),
    one per board and view, in WANT_VIEWS order."""
    i, j = (reply or "").find("["), (reply or "").rfind("]")
    try:
        got = json.loads(reply[i:j + 1]) if i >= 0 and j > i else []
    except ValueError:
        got = []
    raw = re.sub(r"[^0-9a-f]", "", "\n".join(answers).lower())
    names = _view_names(answers)
    best = {}
    for v in got if isinstance(got, list) else []:
        if not isinstance(v, dict):
            continue
        b, n, u = str(v.get("board") or "").strip(), str(v.get("view") or "").strip(), str(v.get("url") or "").strip()
        if n not in WANT_VIEWS.get(b, ()) or not VIEW_RE.match(u) or (b, n) in best:
            continue
        h = re.sub(r"[^0-9a-f]", "", u[len("view://"):].lower())
        if h in names and names[h] != n:   # Notion named that link another view: never the wrong view's jobs
            continue
        if h in raw:
            best[(b, n)] = {"board": b, "view": n, "url": u}
    return [best[(b, n)] for b, ns in WANT_VIEWS.items() for n in ns if (b, n) in best]


def find_views(force=False):
    """The Notion job views for this PC, found by peeak.'s own background Claude with the Notion connector (user, 2026-12-11:
    friends had to type "set up peeak" in a Claude tab first, or peeak. never got their jobs). Read-only; saved as
    "notion_views" in ~\\.claude\\manly-config.json. Without force, at most once per 10 minutes. Returns {"ok", "views",
    "missing", "error"}."""
    import peeak_worker as W
    if job_views() and not force:
        return {"ok": True, "views": [{"board": b, "view": v, "url": u} for b, v, u in job_views()], "missing": []}
    if _FV["busy"]:
        return {"ok": False, "error": "already looking for your job boards: give it a minute"}
    if not force and time.time() - _FV["at"] < 600:
        return _FV["res"] or {"ok": False, "error": "tried a moment ago"}
    _FV.update(busy=True, at=time.time())
    try:
        try:
            mine = _find_views_mcp()       # Connect Notion done: no Claude run (2026-12-14)
        except Exception:
            mine = None
        if mine:
            missing = [f"{b} ▸ {n}" for b, ns in WANT_VIEWS.items() for n in ns if not any(v["board"] == b and v["view"] == n for v in mine)]
            _paths()._save_config(notion_views=mine)
            _FV["res"] = res = {"ok": True, "views": mine, "missing": missing, "error": None, "via": "notion"}
            return res
        if not W.auth().get("signed_in"):
            return {"ok": False, "error": "connect Notion first (Setup ▸ Notion ▸ Connect Notion)", "need_signin": True}
        answers = []
        r = W.run(VIEWS_PROMPT, what="find job boards", model="sonnet", timeout=420, on_line=lambda ev: _answer_texts(ev, answers),
                  tools=["mcp__claude_ai_Notion__notion-search", "mcp__claude_ai_Notion__notion-fetch", "ToolSearch"],
                  extra=["--disallowedTools", "Bash,PowerShell,Agent,Task,Write,Edit,NotebookEdit,WebFetch,WebSearch,Read,Grep,Glob"])
        if r.get("limited"):
            res = {"ok": False, "error": "Claude's usage limit is reached right now: peeak. tries again later"}
        elif not answers:
            res = {"ok": False, "error": r.get("error") or "Notion didn't answer: is the Notion connector on this Claude account?"}
        else:
            views = pick_views(r.get("text") or "", answers)
            missing = [f"{b} ▸ {n}" for b, ns in WANT_VIEWS.items() for n in ns if not any(v["board"] == b and v["view"] == n for v in views)]
            if views:
                _paths()._save_config(notion_views=views)
            res = {"ok": bool(views), "views": views, "missing": missing,
                   "error": None if views else "Claude couldn't find the job boards (Content Pipeline, Creator Program Pipeline) in your Notion"}
        _FV["res"] = res
        return res
    finally:
        _FV["busy"] = False


def _worker_read(pj):
    """The job boards through peeak.'s background Claude and the Notion connector (no Notion key; user 2026-11-22).
    About a minute and a small model; writes PEEAK\\jobs.json in the same shape the Jobs tab already reads."""
    ed = pj.editor()["editor"]
    if not ed:
        raise RuntimeError("no editor saved")
    # 2026-11-22: the model reading the rows itself skipped some (1 of 6 jobs once) and paged in 5s. Now Claude only
    # fetches exactly the queries peeak. lists (the query tool alone: it can never write to Notion, never use rows/SQL);
    # peeak. reads every raw answer (inline, or the file a big answer is saved to), keeps the editor's rows, and asks for
    # the next pages itself (a big answer's next_cursor is in its saved file, which the model doesn't open).
    views = job_views()
    if not views:                          # a new PC: peeak. finds the boards' views itself (2026-12-11), then reads them
        fv = find_views()
        views = job_views()
        if not views:
            raise NotionRefused(NO_VIEWS + (f" · {fv['error']}" if fv.get("error") else ""))
    board_of = {u: b for b, v, u in views}
    name_of = {u: f"{b} ▸ {v}" for b, v, u in views}
    todo = [(u, None) for u in board_of]
    done_views, rows, seen, secs, cost, rounds, refused = set(), [], set(), 0.0, 0.0, 0, {}
    direct, r = _notion_direct(), {}
    while todo and rounds < 12:
        rounds += 1
        calls, answers = {}, []
        if direct:                         # Notion's MCP server straight, signed in as the editor: no Claude run (2026-11-26)
            t0 = time.time()

            def ask(uc):                   # a view's error is that view's answer: one refused view can't stop the others
                try:
                    return direct.query_view(*uc)
                except Exception as e:
                    return e
            try:
                from concurrent.futures import ThreadPoolExecutor
                with ThreadPoolExecutor(max_workers=4) as ex:   # the views side by side: a read takes its slowest view, not their sum
                    texts = list(ex.map(ask, todo))
                for t in texts:            # a sign-in that ended stops the direct read: Claude reads instead (below)
                    if isinstance(t, getattr(direct, "NotConnected", ())):
                        raise t
                for i, ((u, c), txt) in enumerate(zip(todo, texts)):
                    if isinstance(txt, Exception):
                        _RT["notion_direct_error"] = f"{now()} {txt}"[:1000]
                        refused[u] = str(txt)[:600]
                        continue
                    calls[f"d{rounds}.{i}"] = (u, c)
                    answers.append((f"d{rounds}.{i}", txt))
                secs += time.time() - t0
                r = {"secs": round(time.time() - t0, 1)}
            except Exception as e:
                _RT["notion_direct_error"] = f"{now()} {e}"[:1000]
                # only a sign-in that ended can go better through Claude's own connector; a refused view or a dropped
                # network can't (friends' bug reports, 2026-12-01: 794 Claude runs a day after a 400 on every read)
                if not isinstance(e, getattr(direct, "NotConnected", ())):
                    raise NotionRefused(f"Notion: {e}")
                _health("notion", False, f"direct read failed, Claude read instead: {e}")
                direct, calls, answers = None, {}, []
        if not direct:
            _claude_round(todo, calls, answers, rounds)
            r = calls.pop("_r")
            secs += r.get("secs") or 0
            cost += r.get("cost") or 0
            if r.get("limited"):
                raise RuntimeError("Claude's usage limit is reached: Notion sync pauses until it resets")
        asked, todo = set(todo), []
        got = set()
        for tid, txt in answers:
            view, cur = calls.get(tid, (None, None))
            if view not in board_of:
                continue
            m = re.search(r"saved to (.+?\.txt)", txt)
            try:
                d = json.loads(open(m.group(1), encoding="utf-8").read() if m else txt)
            except Exception:
                continue
            got.add((view, cur))
            # a view's answer has its rows and says whether more follow; anything else is Notion's error, never a complete
            # empty view (friends' bug reports, 2026-12-01: {"name": "APIResponseError", ...} counted as complete)
            if not isinstance(d, dict) or not isinstance(d.get("results"), list) or "has_more" not in d:
                refused[view] = str(txt)[:600]
                continue
            if d.get("has_more") and d.get("next_cursor"):
                todo.append((view, d["next_cursor"]))
            elif not d.get("has_more"):
                done_views.add(view)
            for row in d.get("results") or []:
                if f"user://{ed['id']}" not in json.dumps(row.get("Editor") or ""):
                    continue
                u = row.get("url")
                if u in seen:
                    continue
                seen.add(u)
                rows.append((board_of[view], row))
        if not got:                        # a whole round with no answer at all: stop, the back-off decides when to try again
            break
        # asked but not answered: once more; never a refused view (asking again won't change Notion's answer)
        todo += [q for q in asked if q not in got and q[0] not in done_views and q[0] not in refused]
        todo = list(dict.fromkeys(todo))
    # a refused view no longer sinks the read (2026-12-04, 1.0.25: one view Notion refused left no jobs at all): the other
    # views count, and the refused one's jobs stay as last read. Nothing else came back: the read stops, as before.
    note = "; ".join(f"{name_of[v]} ({v}) refused, its jobs stay as last read: {why}" for v, why in refused.items())
    if refused and (len(refused) == len(board_of) or not rows):
        raise NotionRefused(note)
    _RT["notion_refused"] = note or None
    return _jobs_from(pj, ed, board_of, done_views, rows, secs, cost, rounds, r, "notion-mcp" if direct else "peeak-worker", refused)


HEALTH = os.path.join(APPDATA, "health.json")       # each check's last good read and last failure, kept on disk
HEALTH_LOG = os.path.join(APPDATA, "health.log")    # every failure, one line each (review 2026-11-26: errors lived in memory only)
_HLOCK = globals().get("_HLOCK") or _th.Lock()


def _health(check, ok, text=""):
    """A check (notion, frameio) read fine or failed: Control's health line reads HEALTH; failures also go to HEALTH_LOG."""
    text = str(text or "")[:600]           # the bad link must survive (friends' bug reports, 2026-12-01: cut at 300)
    try:
        with _HLOCK:
            h = jload(HEALTH, {}) or {}
            c = dict(h.get(check) or {}, ok=ok, at=now())
            c.update({"ok_at": now(), "text": text} if ok else {"fail_at": now(), "error": text, "fails": int(c.get("fails") or 0) + 1})
            if ok:
                c["fails"] = 0
            h[check] = c
            jsave(HEALTH, h)
            if not ok:
                if os.path.isfile(HEALTH_LOG) and os.path.getsize(HEALTH_LOG) > 1 << 20:   # keep the newest half of a 1 MB log
                    with open(HEALTH_LOG, encoding="utf-8", errors="replace") as f:
                        keep = f.read()[-(1 << 19):]
                    with open(HEALTH_LOG, "w", encoding="utf-8") as f:
                        f.write(keep)
                with open(HEALTH_LOG, "a", encoding="utf-8") as f:
                    f.write(f"{now()}  {check}  {text}\n")
    except OSError:
        pass                               # the health record never stops a read


def health():
    return jload(HEALTH, {}) or {}


def _notion_direct():
    """peeak_notion_mcp when the editor signed peeak. in to Notion (Setup ▸ Notion ▸ Connect Notion), else None."""
    try:
        import peeak_notion_mcp as N
        return N if N.status()["connected"] else None
    except Exception:
        return None


def _claude_round(todo, calls, answers, rounds):
    """One round of the job views through peeak.'s background Claude and its Notion connector (no sign-in for peeak.)."""
    import peeak_worker as W

    def on(ev):
        for c in (ev.get("message") or {}).get("content") or []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "tool_use" and "notion-query" in str(c.get("name")):
                inp = c.get("input") or {}
                dd = inp.get("data") or inp
                calls[c.get("id")] = (dd.get("view_url"), dd.get("start_cursor"))
            elif c.get("type") == "tool_result":
                cont = c.get("content")
                if isinstance(cont, list):
                    cont = "".join(x.get("text", "") for x in cont if isinstance(x, dict))
                answers.append((c.get("tool_use_id"), str(cont or "")))
    qs = "\n".join(f"{i + 1}. " + json.dumps({"data": dict({"mode": "view", "view_url": u, "page_size": 100}, **({"start_cursor": c} if c else {}))})
                   for i, (u, c) in enumerate(todo))
    # 180 s, not 600: a read takes about 20 s, and a stuck run held every later read back (review 2026-11-26)
    calls["_r"] = W.run(NOTION_PROMPT.format(n=len(todo), queries=qs), what="notion-read", model="haiku", timeout=180, on_line=on,
                        tools=["mcp__claude_ai_Notion__notion-query-data-sources"],
                        extra=["--disallowedTools", "Bash,PowerShell,Agent,Task,Write,Edit,NotebookEdit,WebFetch,WebSearch,Read,Grep,Glob"])


def _jobs_from(pj, ed, board_of, done_views, rows, secs, cost, rounds, r, via, refused=()):
    """The read's rows -> PEEAK\\jobs.json (the Jobs tab's shape), keeping the finished jobs the views don't hold. With a view
    Notion refused, every job of the last list the other views don't hold stays too: a job off the list loses its revision round."""
    missing = [v for v in board_of if v not in done_views and v not in refused]
    jsave(os.path.join(APPDATA, "notion_read_last.json"), {"at": now(), "secs": round(secs, 1), "cost": round(cost, 4), "rounds": rounds,
                                                           "views_complete": sorted(done_views), "missing": missing, "rows": len(rows),
                                                           "refused": sorted(refused), "via": via})
    if missing:            # an incomplete read never replaces a good list: try again next time
        raise RuntimeError(f"{len(missing)} of {len(board_of)} job views didn't come back complete; keeping the last list")
    if not rows:
        raise RuntimeError("the views came back with none of your jobs; keeping the last list")
    unesc = lambda s: re.sub(r"\\(.)", r"\1", str(s or "")).strip()
    arr = [{"id": re.sub(r"[^0-9a-f]", "", (row.get("url") or "").lower())[-32:], "url": row.get("url"), "title": unesc(row.get("Concept Name")),
            "stage": row.get("Stage"), "status": row.get("Status Type") or row.get("Status ") or row.get("Status"), "board": board,
            "created": None, "ad_format": row.get("Ad Format"), "frame_link": row.get("Frame Link") or None,
            "uploaded": row.get("date:Uploaded Date:start") or None} for board, row in rows]   # the day it went live (the points)
    jobs = []
    for p in arr:
        title = (p.get("title") or "").replace("\\", "")
        kind = pj._classify(p.get("stage"), p.get("status"))
        if not kind:
            continue
        code = pj.code_of(title)
        jobs.append({"id": p.get("id"), "code": code, "title": title, "url": p.get("url"),
                     "board": "Content Pipeline" if "content" in (p.get("board") or "").lower() or (code or "").startswith("CR-") else "Creator Program Pipeline",
                     "stage": p.get("stage"), "status": p.get("status"), "created": p.get("created"), "kind": kind,
                     "ai": pj.is_ai(title, p.get("ad_format")), "frame_link": p.get("frame_link") or None,
                     "ad_format": p.get("ad_format"), "uploaded": p.get("uploaded")})
    # Ready for Upload and Uploaded jobs the views don't hold (Creator Program jobs, and Content Pipeline ones from before the
    # views' date filters) stay as the last list had them; a job the views do hold comes from Notion fresh
    pid = lambda j: re.sub(r"[^0-9a-f]", "", (j.get("id") or j.get("url") or "").lower())[-32:]
    have = {pid(j) for j in jobs}
    import peeak_store
    jf = os.path.join(HERE, "jobs.json")
    with peeak_store.locked(jf):            # read strictly and saved under its lock (2026-12-04): peeak.'s Notion read and
        return _sync_save(pj, jf, jobs, have, pid, refused, arr, via, ed, r,   # tools\peeak_jobs_file.py write it too
                          (peeak_store.load_strict(jf, {}) or {}).get("jobs") or [])


def _sync_save(pj, jf, jobs, have, pid, refused, arr, via, ed, r, last):
    prev = last
    if not any(j.get("kind") in ("upload", "uploaded") for j in prev):
        prev = pj.jobs_claude()[0]          # the new-job watch's list still knows the finished ones
    for j in prev:
        if j.get("kind") in ("upload", "uploaded") and pid(j) not in have:
            j = dict(j)
            if j["kind"] == "uploaded" and not j.get("stage"):
                j["stage"] = "Uploaded"     # the Jobs tab re-reads the tab from Stage/Status: keep it under Uploaded
            jobs.append(j)
    if refused:                             # what the other views hold comes fresh; the rest stays as the last list had it
        held = {p["id"] for p in arr} | {pid(j) for j in jobs}
        jobs += [j for j in last if pid(j) not in held]
    jobs = pj.dedupe(jobs)                  # the kept rows came from two older lists: one row per job
    jobs.sort(key=lambda j: (j["kind"] != "new", j.get("created") or ""))
    _RT["via"] = via
    jsave(jf, {"ok": True, "source": "claude", "via": via, "updated": now(), "jobs": jobs, "editor": ed, "secs": r.get("secs")})
    return jobs


_READ = globals().get("_READ", {"running": False})


def _worker_sync(pj):
    import peeak_store
    try:
        js = _worker_read(pj)
        changes = record(js)
        try:
            backfill(pj)
        except Exception:
            pass
        revisions_update(js)
        prune_posted(js)
        _RT.update(sync_error=None, synced_at=now(), changes=changes[-20:], notion_fails=0, notion_retry_at=0)
        if _RT.get("notion_refused"):      # the other views are in: the refused one stays named until it reads again
            _health("notion", False, f"{len(js)} jobs read; {_RT['notion_refused']}")
        else:
            _health("notion", True, f"{len(js)} jobs via {_RT.get('via')}")
    except peeak_store.Busy as e:
        # a file of ours (jobs.json, history.json) stayed locked by another program: not a failed Notion read, so no
        # backoff; this beat is skipped and the next one reads again (review 2026-12-04)
        _RT["sync_busy"] = f"{now()} {e}"[:300]
    except Exception as e:
        # failures back off: 1, 5, 15, then 60 min between tries (friends' bug reports, 2026-12-01: 1,955 failed reads in
        # 3 days, every 20 s); Refresh in peeak. still reads at once
        fails = int(_RT.get("notion_fails") or 0) + 1
        wait = NOTION_BACKOFF_S[min(fails, len(NOTION_BACKOFF_S)) - 1]
        _RT.update(notion_fails=fails, notion_retry_at=time.time() + wait,
                   sync_error=f"{str(e)[:500]} · tries again at {time.strftime('%H:%M', time.localtime(time.time() + wait))}")
        _health("notion", False, e)
    finally:
        _READ["running"] = False


_NUDGE = globals().get("_NUDGE", {"at": [], "why": None})   # times a Notion read should happen soon: something probably changed
NUDGE_GAP_S = 45                  # never two nudged reads closer than this
WAITING_EVERY_S = 60              # while a job waits on the user's Notion change (fixed, built or just posted): every minute
DIRECT_EVERY_S = 20               # signed in to Notion's MCP server (peeak_notion_mcp): every 20 s, no Claude run
CLAUDE_WAITING_S = 180            # a read through Claude while a job waits on the user: every 3 min (each one is a Claude run)
NOTION_BACKOFF_S = (60, 300, 900, 3600)   # after 1, 2, 3, 4+ failed reads in a row


def nudge(why="", follow=(0,), min_age=0):
    """Ask for a Notion read soon (user 2026-11-23: "make sure that the jobs automatically syncs if ever there are any
    changes"). follow = seconds from now for each read (Uploaded: now, then a few follow-ups while the user changes the
    Status). min_age: skip when the last read is younger than this (coming back to peeak.)."""
    t = time.time()
    if min_age and t - _RT["last_sync"] < min_age:
        return {"ok": True, "skipped": "read recently", "synced_at": _RT.get("synced_at")}
    _NUDGE["at"] = sorted({round(x) for x in _NUDGE["at"] if x > t - 600} | {round(t + s) for s in follow})
    _NUDGE["why"] = why
    return {"ok": True, "why": why, "reads": len(_NUDGE["at"])}


def _waiting_on_user():
    """A job the user is about to change in Notion: a fixed or failed revision round still "In Revision", a finished
    build, or a post in the last 30 minutes."""
    st = _state()

    def recent(r):                # ended in the last 24 h (a job left alone for days goes back to the normal rhythm)
        try:
            return time.time() - time.mktime(time.strptime(str(r.get("ended")), "%Y-%m-%d %H:%M:%S")) < 86400
        except (TypeError, ValueError):
            return False
    if any(r.get("state") in ("done", "failed") and recent(r) for r in (st.get("revisions") or {}).values()):
        return True
    if any(b.get("state") == "done" and recent(b) for b in (st.get("builds") or {}).values()):
        return True
    return time.time() - float(_RT.get("posted_at") or 0) < 1800


def _sync_due():
    t = time.time()
    if t < float(_RT.get("notion_retry_at") or 0):
        return False                       # backing off after failed reads (a nudge doesn't override it; Refresh does)
    direct = _notion_direct()
    if not direct:
        try:
            import peeak_worker as W
            if W.USAGE.get("limited"):     # a Claude read can't run now: wait for the reset instead of failing each time
                return False
        except Exception:
            pass
    if any(x <= t for x in _NUDGE["at"]) and t - _RT["last_sync"] >= NUDGE_GAP_S:
        _NUDGE["at"] = [x for x in _NUDGE["at"] if x > t]
        return True
    every = settings()["notion_every_min"] * 60
    if _waiting_on_user():
        every = min(every, WAITING_EVERY_S if direct else CLAUDE_WAITING_S)
    if direct:                             # a direct read is a second or two and costs no Claude usage: every 20 s
        every = min(every, DIRECT_EVERY_S)
    return t - _RT["last_sync"] >= every


def sync(pj, force=False):
    """Notion -> jobs.json + history + revisions, when due (or forced). With a Notion key: straight from Notion, every
    minute. Without one: through peeak.'s background Claude every notion_every_min minutes (every 3 while a job waits on
    the user's Notion change, and soon after a nudge), on its own thread."""
    if not pj._key():
        if _READ["running"] or (not force and not _sync_due()):
            return status_view(pj)
        import peeak_worker as W
        if not _notion_direct() and not W.auth().get("signed_in"):
            _RT.update(sync_error="Claude isn't signed in: Setup ▸ Sign in to Claude (or Setup ▸ Notion ▸ Connect Notion)")
            return status_view(pj)
        _RT["last_sync"] = time.time()
        _READ["running"] = True
        import threading
        threading.Thread(target=_worker_sync, args=(pj,), name="notion-read", daemon=True).start()
        return status_view(pj)
    if not force and time.time() - _RT["last_sync"] < SYNC_S:
        return status_view(pj)
    _RT["last_sync"] = time.time()
    try:
        out = pj.jobs(refresh_live=True)
        if out.get("source") != "notion":
            raise RuntimeError(out.get("live_error") or out.get("error") or "Notion didn't answer")
        js = out.get("jobs") or []
        changes = record(js)
        revisions_update(js)
        prune_posted(js)
        _RT.update(sync_error=None, synced_at=now(), changes=changes[-20:])
    except Exception as e:
        _RT.update(sync_error=str(e)[:300])
    return status_view(pj)


def decided():
    """Every "Decided for you" choice from the engine's rounds and builds (PR-ENGINE-01/02 results), newest first."""
    out = []
    st = _state()
    for kind, rows in (("revision", st.get("revisions") or {}), ("build", st.get("builds") or {})):
        for key, r in rows.items():
            res = r.get("result") or {}
            for i, d in enumerate(res.get("decided") or []):
                d = d if isinstance(d, dict) else {"what": str(d)}
                out.append({"kind": kind, "code": r.get("code"), "project": res.get("project") or r.get("project"),
                            "at": r.get("ended") or r.get("started"), "what": d.get("what"), "why": d.get("why"), "from": d.get("from"), "i": i})
    return sorted(out, key=lambda d: str(d.get("at") or ""), reverse=True)


def _usage():
    try:
        import peeak_worker as W
        rt = W.USAGE.get("reset_t")
        return {"limited": bool(W.USAGE.get("limited")), "since": W.USAGE.get("since"), "text": W.USAGE.get("text"),
                "reset": time.strftime("%H:%M", time.localtime(rt)) if rt and W.USAGE.get("limited") else None}
    except Exception:
        return {"limited": False}


def status_view(pj=None):
    key = bool(pj and pj._key())
    return {"frameio_reader": _RT.get("reader"), "beat": beat_health(), "settings": settings(), "notion": {"key": key, "via": "key" if key else "claude", "synced_at": _RT.get("synced_at"),
                                               "reading": _READ["running"], "error": _RT.get("sync_error"),
                                               "fails": int(_RT.get("notion_fails") or 0), "views": len(job_views()),
                                               "retry_at": time.strftime("%H:%M", time.localtime(_RT["notion_retry_at"]))
                                               if float(_RT.get("notion_retry_at") or 0) > time.time() else None,
                                               "every_s": SYNC_S if key else settings()["notion_every_min"] * 60},
            "awake": _AWAKE["on"], "builds": builds_view(), "work": bool(_RT.get("work")), "capcut_open": bool(_RT.get("capcut")),
            "usage": _usage(), "decided": decided()[:60], "emoji": _RT.get("emoji"),
            "revisions": revision_view(), "questions": questions(), "night": _night_safe(pj), "cache": _cache_view(),
            "inside": {"pid": os.getpid(), "work_keys": sorted(_WORK["keys"]), "notes_running": sorted(_NOTES["running"]),
                       "intake_running": sorted(_codes_of(_INTAKE["running"])), "beat_at": _RT.get("beat_at"), "beat_step": _RT.get("beat_step"), "beat": beat_health(),
                       "errors": {k: v for k, v in _RT.items() if k.endswith("_error") and v},
                       "exported": _export_once(), "frameio_read": {"running": bool(_FIO["busy"]), "reading": len(_FIO["busy"]), "since": _FIO.get("since"), "last": {k: time.strftime("%H:%M:%S", time.localtime(v)) for k, v in _FIO["last"].items()}},
                       "files": {"state": STATE, "settings": SETTINGS, "claims": CLAIMS, "previews": PREVIEWS_DIR}}}


def _export_once():
    req = os.path.join(HERE, "cache", "export_appdata.req")
    if not os.path.isfile(req):
        return None
    try:
        os.remove(req)
        return export_appdata()
    except Exception as e:
        return f"failed: {e}"


def export_appdata():
    """Copy what this process sees as %APPDATA%/peeak to PEEAK/cache/appdata_export (2026-11-24: a peeak. started from inside
    the Claude app saves into the app's private copy of AppData, which no other program can see)."""
    import shutil
    dst = os.path.join(HERE, "cache", "appdata_export")
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(APPDATA, dst, ignore=shutil.ignore_patterns("webview", "*.tmp", "notion.json", "telegram.json", "notion_mcp.json"))   # secrets stay put
    return dst


def _cache_view():
    try:
        import peeak_cache
        return {"last": peeak_cache.last(), "running": _CACHE["running"]}
    except Exception:
        return None


def _night_safe(pj=None):
    try:
        return night_view(pj=pj)
    except Exception as e:
        return {"error": str(e)[:200]}


def night_seen():
    import peeak_store
    with peeak_store.edit(NIGHT_FILE, {}) as nf:
        nf["seen"] = (nf.get("last") or {}).get("night")
    return {"ok": True}


_AWAKE = globals().get("_AWAKE", {"on": False})


def keep_awake(busy):
    """While work runs (and the setting is on), Windows doesn't sleep; idle again, it may. Must run on the engine's own
    long-lived thread (Windows keeps this per thread)."""
    want = bool(busy and settings().get("keep_awake"))
    try:                                   # set every tick (cheap), so a reload of this module never leaves it stuck on
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if want else 0))
        _AWAKE["on"] = want
    except Exception:
        pass
    return want


def watch_capcut(work, exporting):
    """While work runs (not an export, which needs CapCut), CapCut must stay closed: the banner shows it, and opening
    CapCut mid-work pings once (user, 2026-11-22: "remind the user to not open capcut when a job or revision is being done")."""
    if not work or exporting:
        _RT.update(capcut=False, cap_warned=False)
        return
    cap = _capcut_open()
    _RT["capcut"] = cap
    if cap and not _RT.get("cap_warned"):
        names = [r.get("code") for r in (_state().get("revisions") or {}).values() if r.get("state") == "working"] + \
                [b.get("code") for b in (_state().get("builds") or {}).values() if b.get("state") == "working"]
        _ping("Please close CapCut", f"peeak. is working on {', '.join(n for n in names if n) or 'a job'}: CapCut open can overwrite it. Close it until the work is done.", "warn")
        _RT["cap_warned"] = True
    elif not cap:
        _RT["cap_warned"] = False


_EMO = globals().get("_EMO", {"checked": 0, "running": False})


def _emoji_run():
    """The whole iOS emoji set, fetched by tools\\emoji_library.py (user, 2026-11-22: "automatically download the whole IOS
    emoji library so that no need for that pesky 'do you want to download this emoji?'", a standing go). Once a day:
    --status, and when emoji are missing, --set all in the background (skips what's there, resumable)."""
    import subprocess
    try:
        py = _paths().python_exe()
        tool = os.path.join(os.path.dirname(HERE), "tools", "emoji_library.py")
        if not (py and os.path.isfile(py) and os.path.isfile(tool)):
            return
        r = subprocess.run([py, "-I", "-X", "utf8", tool, "--status"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=300, creationflags=0x08000000, cwd=os.path.dirname(HERE))
        m = re.search(r"(?m)^\s*all\s+(\d+) emoji, (\d+) in the library, (\d+) to fetch", r.stdout or "")
        _RT["emoji"] = {"checked": now(), "total": int(m.group(1)) if m else None, "have": int(m.group(2)) if m else None,
                        "missing": int(m.group(3)) if m else None, "error": None if m else (r.stdout or r.stderr or "")[-200:]}
        if not m or int(m.group(3)) == 0:
            return
        before = int(m.group(3))
        last = jload(EMO_FILE, {}) or {}
        if last.get("stuck") == before:      # the same ones that couldn't be fetched last time: no point trying daily
            _RT["emoji"]["note"] = f"{before} emoji can't be fetched (not on the source); the rest are all here"
            return
        r = subprocess.run([py, "-I", "-X", "utf8", tool, "--set", "all"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=4 * 3600, creationflags=0x08000000, cwd=os.path.dirname(HERE))
        r2 = subprocess.run([py, "-I", "-X", "utf8", tool, "--status"], capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=300, creationflags=0x08000000, cwd=os.path.dirname(HERE))
        m2 = re.search(r"(?m)^\s*all\s+(\d+) emoji, (\d+) in the library, (\d+) to fetch", r2.stdout or "")
        after = int(m2.group(3)) if m2 else before
        _RT["emoji"].update(fetched_at=now(), missing=after)
        jsave(EMO_FILE, dict(jload(EMO_FILE, {}) or {}, stuck=after if after == before else None, missing=after))
        if after < before:                    # a ping only when something was actually added (2026-11-23: it pinged every restart)
            _ping("Emoji library updated", f"{before - after} new emoji added" + (f"; {after} can't be fetched" if after else ""), "info")
    except Exception as e:
        _RT["emoji"] = {"checked": now(), "error": str(e)[:200]}
    finally:
        _EMO["running"] = False


EMO_FILE = os.path.join(APPDATA, "emoji_check.json")   # the daily check's last time, kept across restarts and reloads


# ---------- blocked Starts come back by themselves (user, 2026-11-23: "Yes, retry by itself"): a Start job the Claude tab
# answered "busy" (max_jobs already running) is sent again when a running job finishes (the pot shows one fewer), or at the
# latest every 10 minutes, oldest first, one at a time. A start the user cancelled, or one older than a day, is left alone. ----------
BUSY_RX = re.compile(r"busy|already (running|active)|at the limit|max_jobs|jobs? (are )?running", re.I)
_RETRY = globals().get("_RETRY", {"last": 0})


def retry_starts(pj):
    reqs = pj.requests(40)
    if any(r.get("kind") == "start_job" and r.get("status") in ("waiting", "taken") and not r.get("tab_state") for r in reqs):
        return None                         # one start in flight at a time (one handed to its own job tab doesn't count)
    t, lim = time.time(), settings()["max_jobs"]
    active, freed = HOOKS.get("active_jobs"), float(HOOKS.get("slot_freed_at") or 0)
    if active is not None and active >= lim:
        return None
    rdir = os.path.join(HERE, "requests")
    cands = []
    for r in reqs:
        if r.get("kind") != "start_job" or r.get("status") != "failed" or r.get("retried") or not BUSY_RX.search(str(r.get("reply") or "")):
            continue
        code = (r.get("job") or {}).get("code")
        if not code or any((x.get("job") or {}).get("code") == code and x["file"] > r["file"] for x in reqs if x.get("kind") == "start_job"):
            continue                        # started again since (by hand or by an earlier retry)
        try:
            if t - time.mktime(time.strptime(str(r.get("at"))[:19], "%Y-%m-%d %H:%M:%S")) > 86400:
                continue
        except ValueError:
            continue
        cands.append(r)
    if not cands:
        return None
    r = min(cands, key=lambda x: x["file"])
    p = os.path.join(rdir, r["file"])
    answered = os.path.getmtime(p) if os.path.exists(p) else 0
    if t - max(answered, _RETRY["last"]) < 600 and not freed > answered:
        return None                         # nothing freed since it was told "busy": wait for a slot (or 10 minutes)
    res = pj.request("start_job", r["job"])
    if not res.get("ok") or res.get("already"):
        return None
    import peeak_store
    try:      # a strict read-change-save: a lenient read that failed saved the request back with only these two fields
        with peeak_store.edit(p, {}, backup=False) as old:
            old.update(retried=now(), retried_as=(res.get("request") or {}).get("file"))
    except peeak_store.Busy:
        pass  # left unmarked: the new start request is newer than it, so it isn't retried again anyway
    _RETRY["last"] = t
    _ping(f"Starting {r['job'].get('code')} again", "A slot is free (or 10 minutes passed): peeak. sent its Start again.", "info")
    return r["job"].get("code")


def emoji_tick():
    if _EMO["running"]:
        return
    last = float((jload(EMO_FILE, {}) or {}).get("t") or 0)
    if time.time() - max(last, _EMO["checked"]) < 86400:
        return
    _EMO.update(checked=time.time(), running=True)
    jsave(EMO_FILE, dict(jload(EMO_FILE, {}) or {}, t=time.time()))
    import threading
    threading.Thread(target=_emoji_run, name="emoji-library", daemon=True).start()


def paused():
    """Setup ▸ Pause peeak. (user, 2026-11-23: "pause any peeak. activity for now, lets fix the issues first"): while on,
    nothing runs by itself: no Notion checks, builds, fixes, re-sent Starts, prep, emoji downloads, phone listening,
    Frame.io auto-fix or update checks. The app stays open to look at things; work already running finishes on its own."""
    try:
        return bool(settings().get("paused"))
    except Exception:
        return False


_CACHE = globals().get("_CACHE", {"running": False})


CACHE_RETRY_S = 15 * 60


def cache_tick():
    """Once a day (Setup ▸ Background ▸ Clean up the cache): peeak_cache.clean() in the background."""
    s = settings()
    if not s.get("cache_cleanup") or _CACHE["running"]:
        return
    if time.time() - float(_CACHE.get("skipped_t") or 0) < CACHE_RETRY_S:
        return                             # skipped (a render ran): not again every beat (fix #9)
    import peeak_cache
    if not peeak_cache.due():
        return
    _CACHE["running"] = True

    def go():
        try:
            r = peeak_cache.clean(s["cache_keep_days"])
            _RT["cache"] = r
            _CACHE["skipped_t"] = 0 if r.get("ok") else time.time()
            if r.get("ok") and r.get("freed_mb", 0) >= 500:
                _ping("Cache cleaned", f"{r['freed_mb'] / 1000:.1f} GB of old video proxies removed (unused for {r['keep_days']} days; they're rebuilt if needed).", "info")
        finally:
            _CACHE["running"] = False
    import threading
    threading.Thread(target=go, name="cache-cleanup", daemon=True).start()


ARCHIVE_KINDS = ("uploaded", "upload", "done")       # a job past the editor: its previews leave the player's list
ACTIVE_KINDS = ("review", "lead_review", "strat_review", "revision", "fixing", "fixed", "building", "ready_to_review", "in_review", "in_revision", "new")
_ARCH = globals().get("_ARCH", {"t": 0})


def _proj_parts(name):
    """"Batch 41_CR-019 Creator I v8" -> ("batch41", "CR-019", 8, "Batch 41_CR-019 Creator I"), or None."""
    m = re.match(r"(Batch\s*\d+)_((?:CR|C)-\d+)\b.*?(?:\bv(\d+))?$", str(name or ""), re.I)
    if not m:
        return None
    return m.group(1).replace(" ", "").lower(), m.group(2).upper(), int(m.group(3) or 1), re.sub(r"\s*v\d+$", "", name)


def archive_previews(apply=True, previews=None, jobs=None, busy=None):
    """Keep the player's project list to the jobs being worked on (the user, 2026-11-25: "clean that up for anything that's
    not being worked on or that's already done, uploaded ... so that they don't duplicate"). Moves into previews\\_archive:
    a job's older versions (a newer one is there), and the projects of jobs that are uploaded, ready for upload or done.
    Never a project with notes in progress, a render running, or a job the engine is working on. And the other way: a job
    that's active again (back In Revision) with no project left gets its newest one back from the archive.
    Returns {"moved": [...], "restored": [...]}; apply=False only says what it would do."""
    import shutil
    previews = previews or PREVIEWS_DIR
    arch = os.path.join(previews, "_archive")
    jobs = jobs if jobs is not None else (jload(os.path.join(HERE, "jobs.json"), {}) or {}).get("jobs") or []
    kind = {}
    for j in jobs:
        bm = re.match(r"\s*(Batch\s*\d+)_", str(j.get("title") or ""), re.I)
        kind[(bm.group(1).replace(" ", "").lower() if bm else "", str(j.get("code") or "").upper())] = str(j.get("kind") or "")
    busy = set(busy if busy is not None else (_codes_busy() | {r.get("code") for r in revision_view() if r.get("state") == "working"}))
    names = [n for n in (os.listdir(previews) if os.path.isdir(previews) else [])
             if not n.startswith("_") and os.path.isdir(os.path.join(previews, n))]
    newest = {}
    for n in names:
        pp = _proj_parts(n)
        if pp:
            newest[pp[3]] = max(newest.get(pp[3], 0), pp[2])
    moved, restored = [], []
    for n in names:
        pp = _proj_parts(n)
        if not pp:
            continue
        b, code, v, stem = pp
        k = kind.get((b, code))
        why = "an older version" if v < newest[stem] else ("its job is " + k) if k in ARCHIVE_KINDS else None
        if not why or code in busy:
            continue
        pdir = os.path.join(previews, n)
        notes = jload(os.path.join(pdir, "notes.json"), []) or []
        if any(isinstance(x, dict) and x.get("status") in ("sent", "working") for x in notes) or os.path.exists(os.path.join(pdir, ".rendering")):
            continue
        moved.append({"project": n, "why": why})
        if apply:
            os.makedirs(arch, exist_ok=True)
            dst = os.path.join(arch, n)
            if os.path.exists(dst):
                dst += time.strftime(" (%Y%m%d-%H%M%S)")
            shutil.move(pdir, dst)
    if os.path.isdir(arch):                # active again with nothing in the list: its newest project comes back
        have = {(_proj_parts(n) or (None, None))[:2] for n in names if not any(m["project"] == n for m in moved)}
        best = {}
        for n in os.listdir(arch):
            pp = _proj_parts(n)
            if pp and kind.get(pp[:2]) in ACTIVE_KINDS and pp[:2] not in have and os.path.isfile(os.path.join(arch, n, "index.json")):
                if pp[:2] not in best or pp[2] > best[pp[:2]][1]:
                    best[pp[:2]] = (n, pp[2])
        for (b, code), (n, v) in best.items():
            if os.path.exists(os.path.join(previews, n)):
                continue
            restored.append({"project": n, "why": "its job is " + kind.get((b, code))})
            if apply:
                shutil.move(os.path.join(arch, n), os.path.join(previews, n))
    return {"moved": moved, "restored": restored}


def archive_tick(t=None):
    """Once an hour: archive_previews. A ping only when something came back (a job active again)."""
    t = t or time.time()
    if t - _ARCH["t"] < 3600:
        return None
    _ARCH["t"] = t
    res = archive_previews(apply=True)
    _RT["archive"] = {"at": now(), "moved": len(res["moved"]), "restored": [r["project"] for r in res["restored"]]}
    return res


PRUNE_EVERY_S = 3600
KEEP_ROUNDS_DAYS, KEEP_ROUNDS_N = 14, 40
_PRUNE = globals().get("_PRUNE", {"t": 0})


def prune_tick(t=None):
    """Once an hour: finished notes rounds older than KEEP_ROUNDS_DAYS go (the newest KEEP_ROUNDS_N always stay), and
    retry counts past their 6 h window (self-diagnosis 2026-11-25, fix #8: the record only grew, and every save rewrote
    all of it). Revisions, builds and preps stay: they're keyed by job, and a missing one would start it again."""
    t = t or time.time()
    if t - _PRUNE["t"] < PRUNE_EVERY_S:
        return 0
    _PRUNE["t"] = t
    gone = 0
    with _STATE_LOCK:
        st = _state()
        rounds = st.get("notes_rounds") or {}
        done = sorted(((k, r) for k, r in rounds.items() if r.get("state") in ("done", "failed")),
                      key=lambda kr: str(kr[1].get("ended") or kr[1].get("started") or ""), reverse=True)
        for i, (k, r) in enumerate(done):
            if i >= KEEP_ROUNDS_N and t - (_ts(r.get("ended") or r.get("started")) or t) > KEEP_ROUNDS_DAYS * 86400:
                rounds.pop(k)
                gone += 1
        tries = st.get("notes_retries") or {}
        for p in [p for p, rec in tries.items() if t - float((rec or {}).get("t") or 0) > 6 * 3600]:
            tries.pop(p)
            gone += 1
        if gone:
            jsave(STATE, st)
    return gone


BEAT_FAIL_N = 12     # a step failing this many beats in a row (1 min) shows in Control as an engine problem


def _step(name, fn, *a, key=None):
    """One step of the beat, guarded (self-diagnosis 2026-11-25, fix #6: the record read, the Notion sync and the
    revision timers ran unguarded, so one error skipped every step after it on every beat, with nothing on screen).
    A failure is counted in _RT["beat_errors"][name] (n in a row, since, the error) and cleared when the step works
    again; key also keeps the step's old error field."""
    _RT["beat_step"] = name
    bad = _RT.setdefault("beat_errors", {})
    try:
        r = fn(*a)
    except Exception as e:
        cur = bad.get(name) or {"n": 0, "since": now()}
        bad[name] = {"n": cur["n"] + 1, "since": cur["since"], "at": now(), "error": f"{e.__class__.__name__}: {e}"[:300]}
        if key:
            _RT[key] = str(e)[:200]
        return None
    bad.pop(name, None)
    return r


def _telegram_listener():
    import peeak_telegram
    peeak_telegram.ensure_listener()


def beat_health(t=None):
    """For Control: the engine's beat stopped (no beat for 90 s), or a step keeps failing."""
    t = t or time.time()
    age = t - _ts(_RT.get("beat_at")) if _RT.get("beat_at") else None
    failing = {k: v for k, v in (_RT.get("beat_errors") or {}).items() if int(v.get("n") or 0) >= BEAT_FAIL_N}
    return {"age_s": round(age) if age is not None else None, "stalled": bool(age is not None and age > 90),
            "step": _RT.get("beat_step"), "failing": failing}


_TICK_LOCK = globals().get("_TICK_LOCK") or _th.Lock()


def tick(pj, busy=False, reader=None, exporting=False):
    if not _TICK_LOCK.acquire(blocking=False):
        return {"skipped": "another beat is running"}
    try:
        return _tick(pj, busy, reader, exporting)
    finally:
        _TICK_LOCK.release()


def _tick(pj, busy=False, reader=None, exporting=False):
    _RT["beat_at"], _RT["beat_step"] = now(), "start"
    _reader_check(reader)
    try:
        clean_dead()
    except Exception as e:
        _RT["clean_error"] = str(e)[:200]
    if paused():
        _RT["work"] = False
        keep_awake(False)                      # (the phone listener rests by itself: peeak_telegram._paused)
        try:                                   # paused stops the work, never the reading (user, 2026-11-24: "no lapses")
            read_only_tick(pj, reader)
        except Exception as e:
            _RT["sync_error"] = str(e)[:300]
        return {"paused": True}
    _step("usage", usage_tick, key="usage_error")
    _step("emoji", emoji_tick)
    _step("cache", cache_tick, key="cache_error")
    _step("telegram", _telegram_listener)  # answers from the phone (Telegram), once per run
    st = _step("record", _state)
    if st is None:                         # the engine record won't read: nothing that writes it may run this beat
        return {"record": "unreadable"}
    work = any(r.get("state") == "working" for r in (st.get("revisions") or {}).values()) or \
           any(b.get("state") == "working" for b in (st.get("builds") or {}).values())
    _RT["work"] = bool(work or busy)
    _step("capcut_watch", watch_capcut, work or busy, exporting)
    _step("awake", lambda: keep_awake(busy or work or bool(_FIO["busy"]) or bool(_INTAKE["running"]) or bool(night_id())))   # overnight: awake all window
    _step("night", night_tick, key="night_error")
    out = _step("sync", sync, pj)
    _step("poll", poll_comments, pj, reader, key="poll_error")
    _step("posted", poll_posted, pj, reader, key="posted_error")
    _step("review_reads", poll_review, pj, reader)
    _step("revisions", revisions_tick)
    _step("covered", covered_tick, key="covered_error")
    _step("prep", prep_tick, key="prep_error")
    _step("intake", intake_tick, key="intake_error")
    _step("notes", notes_tick, key="notes_error")
    _step("auto_retry", auto_retry_tick, key="auto_retry_error")
    _step("retry_starts", retry_starts, pj, key="retry_error")
    _step("revisions_run", revisions_run, key="run_error")
    _step("builds", builds_run, pj, key="build_error")
    _step("ai_auto", ai_auto_tick, key="ai_auto_error")
    _step("ai_queue", ai_queue_tick, key="ai_queue_error")
    _step("ai_claims", lambda: __import__("peeak_ai").release_stale())   # a closed peeak.'s AI run doesn't hold its job forever
    _step("prune", prune_tick)
    _step("archive", archive_tick)
    _RT["beat_ok_at"], _RT["beat_step"] = now(), "done"
    return out


def _reader_check(reader, t=None):
    """A1 (REVISION PROBLEMS 2026-11-24): a peeak. started without its window (the bare review_server) has no Frame.io
    reader, so no comment is read and revision rounds wait forever (10:48-13:12 that day). Say it loudly: Control's alarm
    (peeak_control, status_view's frameio_reader) and one ping per run once it has lasted a minute."""
    t = t or time.time()
    _RT["reader"] = bool(reader)
    if reader:
        _RT.pop("reader_missing_since", None)
        return True
    since = _RT.setdefault("reader_missing_since", t)
    if t - since >= 60 and not _RT.get("reader_pinged"):
        _RT["reader_pinged"] = True
        _ping("peeak. can't read Frame.io", "It was started without its window, so no Frame.io comment is read and no fix "
              "starts. Quit peeak. from the tray and open it from the desktop shortcut.", "warn")
    return False


def covered_tick():
    """A7 (REVISION PROBLEMS 2026-11-24): a Frame.io round whose comments were all fixed through peeak. notes already (the
    user sent them and a notes round fixed them) closes by itself instead of running the same comments again. Only once
    it's ready (read, then revision_wait_min with no new comment), only while nothing writes the job, and only when every
    Frame.io comment on the newest version has a done note or one answered with a question (HOOKS["fio_covered"])."""
    f = HOOKS.get("fio_covered")
    if not f:
        return []
    out, busy = [], _codes_busy()
    for key, r in list((_state().get("revisions") or {}).items()):
        if r.get("state") != "ready" or not r.get("engine") or r.get("ai") or key in _WORK["keys"] or r.get("code") in busy:
            continue                       # (a round a Claude tab owns, or an AI job's, is left to them)
        c = f(r.get("code"), r.get("title")) or {}
        if not c.get("covered"):
            continue
        why = (f"All {c.get('n')} Frame.io comment(s) were already fixed through your notes"
               + (f", {c['asked']} wait on your answer" if c.get("asked") else ""))
        if close_round(key, why).get("ok"):
            out.append(r.get("code"))
            _ping(f"{r.get('code')}: Frame.io round closed", why + ". Nothing ran twice.", "info")
    return out


def prep_tick():
    """Phase 3 speed (2026-11-23): while a round waits out its quiet minutes, get it ready (review_server.engine_prep: the
    round's notes, stills, a quick sort by a small model, B-roll sheets), again whenever new comments came in."""
    f = HOOKS.get("prep")
    if not f:
        return
    import threading
    for key, r in (_state().get("revisions") or {}).items():
        if not r.get("engine") or r.get("state") not in ("waiting", "ready") or not r.get("read_at") or key in _PREP["running"]:
            continue
        lc, pa = float(r.get("last_change") or 0), float(r.get("prep_t") or 0)
        if pa and pa >= lc:
            continue
        if r.get("state") == "waiting" and time.time() - lc < 45:     # a burst of comments lands first
            continue
        _PREP["running"].add(key)

        def go(key=key, code=r.get("code"), title=r.get("title")):
            try:
                _set_rev(key, prep_state="running", prep_started=time.time())
                p = f(code, title) or {}
                if p.get("busy"):          # another round's prep held the lock: try again next beat, not "prepped"
                    _set_rev(key, prep_state="waiting")
                    return
                _set_rev(key, prep_t=time.time(), prep_state="done" if p.get("ok") else "failed", prep_file=p.get("file"),
                         prep_all_quick=bool(p.get("all_quick")), prep_error=p.get("error"), prep_notes=len(p.get("notes") or []))
            except Exception as e:
                _set_rev(key, prep_t=time.time(), prep_state="failed", prep_error=str(e)[:200])
            finally:
                _PREP["running"].discard(key)
        threading.Thread(target=go, name=f"prep-{r.get('code')}", daemon=True).start()


# ---------- prep on arrival (user, 2026-11-24: "whenever Peak gets a job that is not AI ... automatically download all the
# files of that job, everything. Prep it ... like a chef prepping for the day's work. When I press start, that's when it
# starts building it") ----------
INTAKE_PROMPT = """You are peeak.'s prep worker (no chat, no user to ask). A new clip job just landed: prep it so its build starts at
the edit, exactly as BETA 0.05 card PR-INTAKE-05 steps 2-5 say, for this one job only.
Job: {code} · Notion name: {title}
Notion page: {url}
1. The job folder per PR-INTAKE-04 step 1 ({folder_hint}). Before the first download write <job folder>\\_analysis\\prep\\prepping.json
   = {{"at": "<YYYY-MM-DD HH:MM:SS>", "by": "peeak. engine"}}; remove it yourself if you stop before prep_job.py runs.
2. The brief and JOB_NOTES.md (PR-INTAKE-05 step 2), word for word from Notion, read-only.
3. Download and file EVERY file of the job (PR-INTAKE-03, PR-INTAKE-04 step 2) with no Chrome: files up to 10 MB with the Google
   Drive connector, bigger ones through peeak.'s download service, ALL of them in one call: POST
   http://127.0.0.1:{port}/api/download/batch with {{"files": [{{"file_id", "name", "size", "dest"}}, ...]}} (3 at a time, dropped
   connections resume) and wait for its answer, one result per file. Start the small connector files while it runs.
   A file not shared by link or a size that doesn't match: note it
   in _analysis\\prep\\extra_questions.txt and go on with the rest.
4. tools\\prep_job.py "<job folder>" (without --engine: the job is not claimed). It removes prepping.json at its end.
Never claim the job, never build (no job.json, _edit, studio, CapCut project), never render, never change Notion, never ask the
user: every question goes into PREP.md for the build.
At the very end print exactly one line:
PREP_RESULT {{"ok": true|false, "folder": "<job folder>", "files": <files downloaded>, "questions": <open questions in PREP.md>, "error": null or "<why it stopped>"}}"""
INTAKE_RETRY_S, INTAKE_TRIES = 2 * 3600, 3
_INTAKE = globals().get("_INTAKE", {"running": set()})
AI_TITLE = re.compile(r"(?<![A-Za-z])AI(?![A-Za-z])")


def _intake_running(code, title=None):
    """A prep runs on this job now. _INTAKE["running"] holds job keys (peeak_key.label_of); without a title, any batch's."""
    import peeak_key as K
    return any(K.match(k, title, code) for k in _INTAKE["running"])


def _set_prep(key, **kw):
    """key: the job's Notion page (jkey). Preps saved before 2026-12-04 are keyed by the bare code (see _prep_of)."""
    if _live("preps", key, kw):
        return dict(kw)
    with _STATE_LOCK:
        st = _state()
        p = st.setdefault("preps", {}).setdefault(key, {})
        p.update(kw)
        jsave(STATE, st)
        return p


def _prep_code(k, v):
    import peeak_key as K
    return (v or {}).get("code") or K.code(k)


def prep_of(preps, j):
    """This job's prep row: under its Notion page (jkey), else an older one keyed by its code whose title (when it kept one)
    is this job's batch."""
    import peeak_key as K
    p = preps.get(jkey(j))
    if p is not None:
        return p
    old = {K.label_of(v.get("title"), k): v for k, v in preps.items() if K.code(k) and K.code(k) == str(k).upper()}
    return K.find(old, j.get("title"), j.get("code"))


def preps_view():
    """[{code, title, key, state, ...}]: one row per job (a prep keyed by its Notion page; older ones by the code)."""
    return [dict(v, key=k, code=_prep_code(k, v)) for k, v in (_state().get("preps") or {}).items()]


def _batch_folder(code, title):
    """The job's own folder, "<Batch NN>_<code>", when it exists; codes repeat across batches, so never another batch's."""
    m = re.match(r"\s*(Batch\s*\d+)_", str(title or ""), re.I)
    if not m:
        return _job_dir(code, title)
    d = _paths().job_folder(m.group(1), code)
    return d if os.path.isdir(d) else None


def _free_gb(path=None):
    """Free GB where the footage lands: the jobs' root drive (friends' bug reports, 2026-12-01: C: was checked while D: held
    the footage with 19 GB left), or C: when that can't be found."""
    import shutil
    if path is None:
        try:
            import peeak_paths
            path = os.path.splitdrive(peeak_paths.work_root())[0] + "\\" or "C:\\"
        except Exception:
            path = "C:\\"
    try:
        return shutil.disk_usage(path).free / 1e9
    except OSError:
        return 999


def intake_candidates(jobs, builds, now_t=None):
    """New clip jobs to prep now: kind new, not AI (flag or the word AI in the title), not started or claimed, not prepped or
    prepping, and not tried in the last INTAKE_RETRY_S (at most INTAKE_TRIES times). Oldest first."""
    now_t = now_t or time.time()
    # builds by the job's Notion page (jkey), never by the code: Batch 48's CR-036 built doesn't skip Batch 44's prep
    import peeak_key as K
    on = [b for b in builds if b.get("state") in ("queued", "working", "done", "failed")]
    started = {b.get("key") or jkey(b) for b in on} - {None}
    loose = [_label(b.get("title"), b.get("code")) for b in on if not (b.get("key") or jkey(b))]   # a row with no page: by name
    preps = _state().get("preps") or {}
    out = []
    for j in sorted(jobs, key=lambda j: j.get("created") or ""):
        code = j.get("code")
        if not code or not _is_new(j) or j.get("ai") or AI_TITLE.search(str(j.get("title") or "")):
            continue
        if (jkey(j) in started or any(K.match(lb, j.get("title"), code) for lb in loose) or claimed(code)
                or _intake_running(code, j.get("title"))):
            continue
        d = _batch_folder(code, j.get("title"))
        if d and (os.path.isfile(os.path.join(d, "_analysis", "PREP.md")) or prepping(code, j.get("title"))):
            continue
        p = prep_of(preps, j) or {}
        if p.get("state") == "done":
            continue
        if p.get("state") == "failed" and (now_t - float(p.get("ended_t") or 0) < INTAKE_RETRY_S or int(p.get("tries") or 0) >= INTAKE_TRIES):
            continue
        out.append(j)
    return out


def intake_tick():
    """Start a prep worker for each new clip job, up to prep_max at once (1 while builds fill every worker slot, so a laptop
    keeps its builds fast). Never while paused, on a usage limit, or with under 20 GB free on C:."""
    s = settings()
    for key, p in _left_working("preps"):      # first: a dead prep's marker blocks that job's Start (review 2026-11-25)
        _set_prep(key, state="failed", ended=now(), ended_t=time.time(), step="Stopped: peeak. closed during the prep")
        _drop_marker(_prep_code(key, p), p.get("title"))
    if s.get("paused") or not s.get("auto_prep"):
        return
    import peeak_worker as W
    if W.USAGE.get("limited") or _free_gb() < 20:
        return
    builds = builds_view()
    busy = sum(1 for b in builds if b.get("state") == "working") >= s["max_jobs"]
    limit = 1 if busy else s["prep_max"]
    if len(_INTAKE["running"]) >= limit:
        return
    jobs = (jload(os.path.join(HERE, "jobs.json"), {}) or {}).get("jobs") or []
    for j in intake_candidates(jobs, builds):
        if len(_INTAKE["running"]) >= limit:
            return
        if time.time() - _RT.get("last_intake", 0) < 20:
            return                         # one start per 20 s: downloads don't all begin in the same second
        _RT["last_intake"] = time.time()
        code, key = j["code"], jkey(j)
        _INTAKE["running"].add(_label(j.get("title"), code))
        tries = int((prep_of(_state().get("preps") or {}, j) or {}).get("tries") or 0) + 1
        _set_prep(key, code=code, state="working", title=j.get("title"), started=now(), started_t=time.time(), pid=os.getpid(), boot=BOOT,
                  tries=tries, step="Downloading the footage")
        _th.Thread(target=_run_intake, args=(j,), name=f"prep-{code}", daemon=True).start()


def _run_intake(j, run=None):
    code, title, key = j.get("code"), j.get("title"), jkey(j)
    try:
        if run is None:
            import peeak_worker as W
            run = W.run
        _mem(code, "build", "Prep started: downloading every file and prepping it (PR-INTAKE-05), so Start begins at the edit", title)

        def on(ev):
            if ev.get("type") == "assistant":
                for c in (ev.get("message") or {}).get("content") or []:
                    if c.get("type") == "tool_use":
                        inp = c.get("input") or {}
                        _set_prep(key, step=f"{c.get('name')}: {str(inp.get('description') or inp.get('command') or inp.get('file_path') or '')[:120]}")
        hint = f"on this PC: {_job_path(code, title)}, whatever BETA 0.05's folder.work says"
        res = run(INTAKE_PROMPT.format(code=code, title=title, url=j.get("url"), port=_port(), folder_hint=hint),
                  what="prep", job=code, model="sonnet", timeout=3 * 3600, on_line=on, extra=["--permission-mode", "auto"], finish="PREP_RESULT")
        txt, out = res.get("text") or "", None
        i = txt.rfind("PREP_RESULT")
        if i >= 0 and "{" in txt[i:]:
            try:
                out, _ = json.JSONDecoder().raw_decode(txt[txt.index("{", i):])
            except ValueError:
                out = None
        d = _batch_folder(code, title)
        ok = bool(d and os.path.isfile(os.path.join(d, "_analysis", "PREP.md")))     # the file is the proof, not the line
        if res.get("limited"):
            _set_prep(key, state="failed", ended=now(), ended_t=time.time() - INTAKE_RETRY_S + 600, tries=0,
                      step="Paused: Claude's usage limit is reached; the prep tries again later")
            return
        q = (out or {}).get("questions")
        why = (out or {}).get("error") or res.get("error") or "no PREP.md"
        _set_prep(key, state="done" if ok else "failed", ended=now(), ended_t=time.time(), folder=d, result=out,
                  step=("Prepped: Start begins at the edit" + (f" · {q} question(s) in PREP.md" if q else "")) if ok
                  else f"Prep stopped: {why}"[:200])
        _mem(code, "build", ("Prepped (every file downloaded, takes checked, transcripts, B-roll options"
                             + (f", {q} question(s) for the build" if q else "") + ")") if ok else f"Prep stopped: {why}", title, folder=d)
        if ok:
            _ping(f"{code} is prepped", "Every file is downloaded and prepped: press Start and the build begins at the edit."
                  + (f" {q} question(s) wait in PREP.md." if q else ""), "info")
    except Exception as e:
        _set_prep(key, state="failed", ended=now(), ended_t=time.time(), step=f"Didn't run: {e}"[:200])
    finally:
        _drop_marker(code, title)
        _INTAKE["running"].discard(_label(title, code))


def _drop_marker(code, title):
    """A prep that ended with no PREP.md (a download failed, a crash, a timeout) must not leave its prepping.json: it would
    keep the job's Start waiting for PREPPING_STALE_S (BETA-01, 2026-11-24). Only peeak.'s own marker ("by" peeak.) goes;
    a marker another producer wrote is left alone, and nothing is touched once PREP.md is there (prep_job.py cleans up)."""
    d = _batch_folder(code, title)
    if not d or os.path.isfile(os.path.join(d, "_analysis", "PREP.md")):
        return False
    p = os.path.join(d, "_analysis", "prep", "prepping.json")
    try:
        with open(p, encoding="utf-8") as f:
            by = str((json.load(f) or {}).get("by") or "")
    except (OSError, ValueError, AttributeError):
        return False
    if "peeak" not in by.lower():
        return False
    try:
        os.remove(p)
        return True
    except OSError:
        return False


def _prep_text(r):
    p = (r or {}).get("prep_file")
    if not p or not os.path.isfile(p):
        return ""
    return (f"peeak. got this round ready while the comments settled: {p} lists each note (its id on the preview project, "
            "timeline, frame, the comment, what's on screen, a still of the frame, a type, a lane and a one-line plan from a "
            "quick sort, and a B-roll shortlist sheet for clip notes). Start from it: look at the still, check the plan against "
            "the note, then act. \"quick\" notes go straight to quick_fix with no agent; only \"judgement\" notes need the editor "
            "agent. The plan is a hint from a small model, never the decision: you decide. A file the reviewer attached to a comment "
            "in Frame.io is downloaded beside it (the row's \"attachments\", also named on the note): use that file as given, never "
            "a look-alike, and never guess one from the Downloads folder.\n")


def revisions_tick(t=None):
    with _STATE_LOCK:
        return _revisions_tick(t)


def _revisions_tick(t=None):
    """A waiting revision whose comments have been quiet for revision_wait_min turns "ready" (without waiting for the
    next Notion read)."""
    t = t or time.time()
    wait = settings()["revision_wait_min"] * 60
    st = _state()
    ch = False
    for r in (st.get("revisions") or {}).values():
        if r.get("state") in ("waiting", "ready") and not r.get("engine") and handles(r.get("code"), bool(r.get("ai"))):
            r["engine"], ch = True, True       # switched on while it waited: the engine takes this round now
            claim(r.get("code"), "In Revision: the engine fixes this round", owner="revision", title=r.get("title"))
        if r.get("state") == "waiting" and r.get("read_at") and t - float(r.get("last_change") or t) >= wait:
            r["state"], ch = "ready", True
    if ch:
        jsave(STATE, st)
