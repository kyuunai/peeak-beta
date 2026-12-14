r"""What's cooking: the work running now, for peeak.'s pot in the corner (user, 2026-11-21: "a little pop-up inside of peeak.
... like a pot in a stove, with an animation per percentage of when a job is about to be done ... then it settles when a job
is done, paired with the notification ping"; then "what if we start multiple jobs" and "make it so we can switch between one
card or card per job"). The pot was tried on its own page first (lab\pot.html); the user picked the badge ring with the line
pot and one stove for several jobs.

One entry per piece of work, read-only (peeak. never starts or stops anything from here):
- a fix round: a preview project with notes "queued" or "working" (Claude on them). The step comes from the notes' progress
  (step n of 5: reading, fixing in CapCut, sync and join checks, rendering previews, replying). It's done when they've all
  turned "done", and the entry stays KEEP_DONE_S so the pot can settle;
- the export or the warning fixes (the server's background jobs), with their stage;
- a request Claude took from the start screen (Start job, an AI ad or clip, a setup check), from "taken" to "done".
progress is 0..1 where it's known (a fix round's step), else None: the page fills the ring by the time it has run. The ping
is peeak.'s notifications', never this. review_server.py loads this file fresh when it changes, so an update needs no restart.
"""
import glob, json, os, re, time

KEEP_DONE_S = 20                       # a finished entry stays this long, so the page sees it finish and the pot settles
STALE_S = 6 * 3600                     # notes untouched this long aren't running (a session that stopped long ago)
TAKEN_STALL_S, TAKEN_HIDE_S = 6 * 3600, 24 * 3600      # a taken request with no word from its tab (2026-12-14)
REQ_KINDS = {"start_job": "Start job", "start_ai_job": "AI ad", "job_tab": "Job tab", "ai_clip": "AI clip", "setup": "Setup check"}
STEPS = ["Reading the notes", "Fixing in CapCut", "Sync and join checks", "Rendering previews", "Replying"]


_JL = {}


def jload(p, default=None):
    """A JSON file, re-read only when its size or time changed (2026-11-23, "runs smoothly": the pot read ~27 request files
    and the notifications on every call). Callers here only read what they get."""
    try:
        st = os.stat(p)
        key = (st.st_mtime_ns, st.st_size)
        hit = _JL.get(p)
        if hit and hit[0] == key:
            return hit[1]
        with open(p, encoding="utf-8") as f:
            v = json.load(f)
        _JL[p] = (key, v)
        return v
    except Exception:
        return default


def ts(s):
    """'YYYY-MM-DD HH:MM:SS' (local) -> epoch seconds, or None."""
    try:
        return time.mktime(time.strptime(str(s)[:19], "%Y-%m-%d %H:%M:%S"))
    except (TypeError, ValueError):
        return None


def fix_rounds(previews, version_of, job_code, now):
    out = []
    for p in glob.glob(os.path.join(previews, "*", "notes.json")):
        name = os.path.basename(os.path.dirname(p))
        try:
            if now - os.path.getmtime(p) > STALE_S:
                continue
        except OSError:
            continue
        notes = [n for n in (jload(p, []) or []) if isinstance(n, dict)]
        act = [n for n in notes if n.get("status") in ("queued", "working")]
        fresh = [n for n in notes if n.get("status") == "done" and (ts(n.get("status_at")) or 0) > now - KEEP_DONE_S]
        if not act and not fresh:
            continue
        prog = [n.get("progress") for n in act if isinstance(n.get("progress"), dict) and int(n["progress"].get("of") or 0) > 0]
        step = max((int(x.get("step") or 0) for x in prog), default=0)   # only real counts: never a made-up "of 5" (scan S10)
        of = max((int(x.get("of") or 0) for x in prog), default=0)
        text = next((x.get("text") for x in prog if int(x.get("step") or 0) == step and x.get("text")), "")
        if not text and step:
            text = f"Step {step} of {of} · {STEPS[step - 1] if 0 < step <= len(STEPS) else ''}".rstrip(" ·")
        if not act:
            text = "Done · ready to check"
        elif not step:
            text = "Queued for Claude" if all(n.get("status") == "queued" for n in act) else "Claude is on it"
        n = len(act) or len(fresh)
        code = job_code(name) or name
        started = min((ts(n2.get("status_at")) or now for n2 in act), default=now)
        out.append({"id": "fix|" + name, "kind": "fix", "code": code, "title": f"{code} v{version_of(name)} · {n} note{'s' if n != 1 else ''}",
                    "project": name, "step": step, "of": of, "text": text, "progress": (step - 1) / of if step and of else None,   # steps finished, exactly
                    "done": not act, "failed": False, "started": started})
    return out


def background(run, job_code, version_of, now):
    out = []
    for kind, j in (run or {}).items():
        if not isinstance(j, dict) or kind not in ("export", "warnfix"):
            continue
        st, started, ended = j.get("state"), ts(j.get("started")), ts(j.get("ended"))
        if st != "running" and (not ended or ended < now - KEEP_DONE_S):
            continue
        project = j.get("project") or ""
        code = job_code(project) or project
        what = f"Export {j.get('timeline') or ''}".strip() if kind == "export" else "Warning fixes"
        res = j.get("result") or {}
        # the warning fixes have two stages (the fixes in a new version, then its previews): exact by stage. An export waits
        # for your export in CapCut, so it has no share to show
        step = (2 if "Rendering" in (j.get("stage") or "") else 1) if kind == "warnfix" and st == "running" else 0
        out.append({"id": f"run|{kind}|{j.get('started')}", "kind": kind, "code": code, "title": f"{what} · {code} v{version_of(project)}" if project else what,
                    "project": project, "step": step, "of": 2 if step else 0, "progress": (step - 1) / 2 if step else None, "started": started or now,
                    "text": (j.get("stage") or "") if st == "running" else ("Done" if st == "done" else str(res.get("error") or "Didn't finish")[:120]),
                    "done": st != "running", "failed": st == "failed"})
    return out


BUILD_MAX_S = 6 * 3600                 # a build with no "Job ready" ping this long after it was taken isn't cooking any more
STALL_S = 30 * 60                      # a build whose job folder hasn't changed this long (and no render running) may have stopped.
                                       # 15 min was too soon: the editor runs as a background agent, and Whisper, the render
                                       # passes and the agents' reading can be quiet for 10 min or more (CR-111, 10:56-11:04)
_BUSY = [0, ""]                        # the running ffmpegs' command lines, looked at again every 30 s


def rendering(now, code=""):
    """A running ffmpeg on this job's files means the build is alive however quiet its folder is. Only one that names the job
    counts: CR-007's renders once made CR-111 look alive (2026-11-21). Python can't count: peeak. and the watcher are python."""
    if now - _BUSY[0] > 30:
        try:
            import subprocess
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "Get-CimInstance Win32_Process -Filter \"Name='ffmpeg.exe'\" | ForEach-Object { $_.CommandLine }"],
                                 capture_output=True, text=True, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            _BUSY[:] = [now, out]
        except Exception:
            _BUSY[:] = [now, ""]
    return bool(code) and bool(re.search(r"(?<![A-Za-z0-9])" + re.escape(code) + r"(?!\d)", _BUSY[1], re.I))
WATCH = os.path.join(os.path.expanduser("~"), ".claude", "manly-job-watch.json")
CFG = os.path.join(os.path.expanduser("~"), ".claude", "manly-config.json")
_LAST = {}                             # job folder -> (looked at, newest file time), looked at again every 20 s


def drafts_root():
    """CapCut's project folder (as review_render.py finds it: manly-config's capcut_drafts_dir, else CapCut's default)."""
    root = os.path.join(os.environ.get("LOCALAPPDATA", ""), "CapCut", "User Data", "Projects", "com.lveditor.draft")
    try:
        with open(CFG, encoding="utf-8-sig") as f:
            return json.load(f).get("capcut_drafts_dir", root)
    except Exception:
        return root


def _this_job(paths, code, title=None):
    """The paths (job folders, CapCut projects) whose names are this job: the exact code (a glob "*CR-05*" also took CR-050),
    and the title's batch when there is one (2026-12-04, peeak_key.py). Newest-first order is kept."""
    import peeak_key as K
    c, b = K.code(code), K.batch(title)
    hits = [p for p in paths if K.code(os.path.basename(p)) == c]
    if b:
        return [p for p in hits if K.batch(os.path.basename(p)) == b] or [p for p in hits if K.batch(os.path.basename(p)) is None]
    return hits


def draft_touch(code, title=None):
    """When the job's CapCut projects last changed: the editor's fix rounds write there, not in the job folder (2026-11-21,
    CR-111 round 1: the job folder was quiet for 25 min while the editor worked on the project)."""
    mt = 0
    for d in _this_job(glob.glob(os.path.join(drafts_root(), f"*{code}*")), code, title):
        for n in ("draft_content.json", "draft_info.json", "draft_meta_info.json"):
            try:
                mt = max(mt, os.path.getmtime(os.path.join(d, n)))
            except OSError:
                pass
    return mt or None


import peeak_paths as _paths
MAX_ROUNDS = 3                         # BETA 0.05 studio.max_rounds


def job_folder(code, title=None):
    """The job's work folder: the new-job watch's prepped folder, else <folder.work>\\*_<code>. With the job's title, only its
    batch's folder (2026-12-04: codes repeat across batches); without one, the newest batch of that code (what's shown)."""
    preps = [v.get("folder") for v in ((jload(WATCH, {}) or {}).get("prepped") or {}).values() if v.get("code") == code and v.get("folder")]
    found = [p for p in _paths.job_dirs(code) if os.path.isdir(p)]     # month folders too (friends' bug report, 2026-12-01)
    import peeak_key as K
    if K.batch(title):
        folder = next((p for p in _this_job(preps, code, title) if os.path.isdir(p)), None)
        if folder:
            return folder
        found = _this_job(found, code, title)
        return found[0] if found else None
    # no batch known: the newest folder of the code, prepped or not (2026-12-14: the watch had prepped only Batch 46_CR-105,
    # from November, so the pot showed its old steps while Batch 44_CR-105 was being built)
    every = list(dict.fromkeys(p for p in _this_job(preps + found, code, None) if os.path.isdir(p)))
    return max(every, key=lambda p: (os.path.getmtime(p), -every.index(p))) if every else None


def _strat_done(st, i):
    """Round ri ended the strategist's part: its strategist.md says CLEAN, or it was the last round allowed."""
    sm = os.path.join(st, f"r{i}", "strategist", "strategist.md")
    if not os.path.isfile(sm):
        return False
    if i + 1 >= MAX_ROUNDS:
        return True
    try:
        with open(sm, encoding="utf-8", errors="replace") as f:
            head = f.read(4000)
    except OSError:
        return False
    return "CLEAN" in head and "MUST" not in head.split("CLEAN", 1)[0][-200:]


def studio_steps(code, title=None):
    """How far a build is by its studio steps (the BETA-01 tab, 2026-11-21: "count the studio steps, not elapsed time"):
    each round rN gets editor.md (the editor's part), qc_report.md (the machine check and previews) and strategist\\strategist.md
    (the strategist); a list of changes starts another round, up to studio.max_rounds; then the quality checker writes
    qc_final\\quality_checker.md, and Claude's "Job ready" ping ends it. (step, of, words) or None when there's no studio yet.
    A new round makes the bar step back a little, as the plan grows."""
    folder = job_folder(code, title)
    st = os.path.join(folder, "_analysis", "studio") if folder else ""
    if not st or not os.path.isdir(st):
        return None
    try:
        rounds = sorted(int(d[1:]) for d in os.listdir(st) if d[:1] == "r" and d[1:].isdigit() and os.path.isdir(os.path.join(st, d)))
    except OSError:
        return None
    if not rounds:
        return None
    n = rounds[-1]
    rd = os.path.join(st, f"r{n}")
    has = lambda *p: os.path.isfile(os.path.join(rd, *p))
    gate = any(has(*p) for p in (("qc_report.md",), ("qc_report.json",), ("producer", "qc_report.md"), ("producer", "qc_report.json")))
    ed, sm = has("editor.md"), os.path.join(rd, "strategist", "strategist.md")
    strat = os.path.isfile(sm)
    clean = False
    if strat:
        try:
            with open(sm, encoding="utf-8", errors="replace") as f:
                head = f.read(4000)
            clean = "CLEAN" in head and "MUST" not in head.split("CLEAN", 1)[0][-200:]
        except OSError:
            pass
    # the quality checker's report: any .md in qc_final\ (the round's or the studio's) but its *_debug.md; it has been
    # quality_checker.md and quality_check.md (the BETA-01 tab, 2026-11-21)
    qcs = [f for q in (os.path.join(rd, "qc_final"), os.path.join(st, "qc_final")) for f in glob.glob(os.path.join(q, "*.md")) if not f.endswith("_debug.md")]
    qc = bool(qcs)
    # a quality-checker fix round (CR-111 r3, 2026-11-21): the round before it already ended the strategist's part
    # (CLEAN, or the rounds used up), so this round is the editor's fix, the gate and the quality checker again; no strategist
    k = next((i for i in range(n) if _strat_done(st, i)), None)
    if k is not None:
        total = 3 * (k + 1) + 1 + 3 * (n - k)
        base = total - 3
        gp = next((os.path.join(rd, *p) for p in (("qc_report.md",), ("qc_report.json",), ("producer", "qc_report.md"), ("producer", "qc_report.json"))
                   if os.path.isfile(os.path.join(rd, *p))), None)
        rechecked = gp and any(os.path.getmtime(f) > os.path.getmtime(gp) for f in qcs)
        if rechecked:
            return total, total, "the quality checker's check is done; the done ping comes next"
        done = 2 if gate else 1 if ed else 0
        words = ["the editor is fixing the quality checker's notes", "the machine check and previews", "the quality checker's re-check"][done]
        return base + done + 1, total, f"{words} (fix round {n - k} after the quality check)"
    if strat and (clean or n + 1 >= MAX_ROUNDS):   # the strategist is happy (or the rounds are used up): the quality checker's turn
        total = 3 * (n + 1) + 1
        return total, total, "the quality checker's check is done; the done ping comes next" if qc else "the quality checker's check"
    names = ["the editor is building it", "the machine check and previews", "the strategist's review"] if n == 0 else \
            ["the editor is fixing the strategist's notes", "the machine check and previews", "the strategist's re-check"]
    if strat:                                    # a list of changes: the next fix round is about to start
        return 3 * (n + 1) + 1, 3 * (n + 2) + 1, f"the editor is fixing the strategist's notes (round {n + 2} of up to {MAX_ROUNDS})"
    done = 2 if gate else 1 if ed else 0
    return 3 * n + done + 1, 3 * (n + 1) + 1, f"{names[done]} (round {n + 1} of up to {MAX_ROUNDS})"


_BP = {"mod": None, "mt": 0}


def _bp():
    """tools\\build_progress.py, loaded fresh when it changes (it belongs to the BETA-01 tab), or None when it isn't there."""
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "build_progress.py")
    try:
        mt = os.path.getmtime(p)
    except OSError:
        return None
    if _BP["mod"] is None or mt != _BP["mt"]:
        import importlib.util
        spec = importlib.util.spec_from_file_location("build_progress", p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _BP.update(mod=mod, mt=mt)
    return _BP["mod"]


def build_steps(code, title=None):
    """A build's exact steps from the files each step leaves (tools\\build_progress.py scan(), BETA-01 2026-11-23: the user
    wants "no delays, no waiting time or guessing" and "the sub steps ... any progress in the progress bar"). A dict
    {step: finished, of, progress: step/of exactly, current, done, steps:[{id,label,done}]}; studio_steps is the fallback
    when the tool isn't installed (a friend's older kit)."""
    # 2026-11-23 ("runs smoothly"): a scan lists CapCut's whole projects folder (~70 ms), so its answer is kept until Windows
    # reports a change for this job (TOUCH, the file watcher), or 5 s without the watcher; the pot still moves the moment a
    # step's file lands, because that change clears it
    watched = isinstance(TOUCH, dict) and TOUCH.get("__on")
    key = (TOUCH.get(code), TOUCH.get("*")) if watched else int(time.time() // 5)
    hit = _STEPS.get((code, title))
    if hit and hit[0] == key:
        return hit[1]
    res = _build_steps(code, title)
    _STEPS[(code, title)] = (key, res)
    return res


_STEPS = {}


def _build_steps(code, title=None):
    folder = job_folder(code, title)
    if folder:
        try:
            m = _bp()
            if m:
                r = m.scan(folder)
                if r and r.get("of"):
                    return {"step": int(r.get("step") or 0), "of": int(r["of"]), "progress": float(r.get("progress") or 0),
                            "current": r.get("current") or "", "all_done": bool(r.get("done")),
                            "steps": [{"id": s.get("id"), "label": s.get("label"), "done": bool(s.get("done")), "at": s.get("at")} for s in r.get("steps") or []]}
        except Exception:
            pass
    ss = studio_steps(code, title)
    if not ss:
        return None
    return {"step": ss[0] - 1, "of": ss[1], "progress": (ss[0] - 1) / ss[1], "current": ss[2], "all_done": False, "steps": None}


TOUCH = None   # set by review_server: {code: when Windows last reported a change for it, "__on": True} (peeak_watch.py)


def last_touch(code, now, title=None):
    """When anything in the job's folder (or its CapCut projects) last changed, or None if unknown. With the file watcher
    on, its own timestamp is the answer; the folder is walked only once, for a job that hasn't changed since peeak. started
    (2026-11-23, "runs smoothly": walking every running job's folder every 20 s cost CPU all day)."""
    folder = job_folder(code, title)
    if not folder:
        return None
    watched = isinstance(TOUCH, dict) and TOUCH.get("__on")
    if watched and TOUCH.get(code):
        return max(TOUCH[code], (_LAST.get(folder) or (0, 0))[1] or 0)
    at, mt = _LAST.get(folder, (0, None))
    if (not watched and now - at > 20) or folder not in _LAST:
        mt = 0
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for n in files:
                try:
                    mt = max(mt, os.path.getmtime(os.path.join(root, n)))
                except OSError:
                    pass
        mt = max(mt, draft_touch(code, title) or 0)                 # and the job's CapCut projects
        _LAST[folder] = (now, mt or None)
    return _LAST[folder][1]


def build_end(feed, code, since):
    """A build's end, from Claude's own pings (BETA 0.05 PR-STUDIO-01 step 11): the first "done" (Job ready · CR-111 v1) or
    "warn" line for this job after it was taken. "Start job" requests turn "done" once the brief is written, while the build
    goes on, so the request alone would settle the pot too early (2026-11-21, the first job through everything)."""
    for i in (feed or {}).get("items") or []:
        if i.get("job") == code and (ts(i.get("at")) or 0) >= since - 1 and i.get("src") != "peeak":
            if i.get("level") == "done" or (i.get("level") == "warn" and re.search(
                    r"(?i)stopp|didn.t finish|failed|couldn.t|can.t (go|finish|build)", str(i.get("title") or "") + " " + str(i.get("text") or ""))):
                return i                         # a warn mid-build ("a round needs another pass") isn't the end
    return None


def waiting_on_user(feed, code, since):
    """Claude's newest "ask" for this job since it was taken (Claude needs you · CR-111), or None."""
    for i in reversed((feed or {}).get("items") or []):
        if i.get("job") == code and i.get("level") == "ask" and (ts(i.get("at")) or 0) >= since - 1 and i.get("src") != "peeak":
            return i
    return None


def build_state(feed, code, since, quiet_from, now, label, title=None):
    """A build in progress: (done, failed, text, stalled), or None when it ended long ago or ran past BUILD_MAX_S. It ends on
    Claude's "Job ready" (or a warning); it waits on you after Claude's "ask" if nothing has moved since; and it's stalled
    when its folders have been quiet for STALL_S with no render of its own running."""
    end = build_end(feed, code, since)
    if end is not None:
        if (ts(end.get("at")) or now) > now - KEEP_DONE_S:
            return True, end.get("level") == "warn", (end.get("title") or "Job ready")[:140], 0, None
        return None
    if now - since > BUILD_MAX_S:
        return None
    steps = build_steps(code, title)    # the exact steps from the files each step leaves, or None (no folder yet)
    text, stalled = (steps["current"] if steps else "Building it: " + label[:120]), 0
    touched = last_touch(code, now, title)
    ask = waiting_on_user(feed, code, since)
    asked = ts(ask.get("at")) if ask else None
    if asked and (not touched or touched < asked + 30):   # Claude asked and nothing has moved since: it waits on you
        stalled = max(1, round((now - asked) / 60))
        text = f"Waiting for you in the job's Claude tab: {ask.get('text') or ask.get('title') or 'a question'}"[:150]
    elif touched and now - max(touched, quiet_from) > STALL_S and not rendering(now, code):
        stalled = round((now - touched) / 60)
        text = f"No progress for {stalled} min: is Claude still on it? (the job's Claude tab)"
    return False, False, text, stalled, steps


def steps_fields(steps):
    """The item's finished steps, of and progress from build_steps. Progress is the share of steps finished, exactly (7 of
    14 done is 50%): the user, 2026-11-21, "make sure to be accurate with the percentages ... that is a must". "done_steps"
    tells the page that step counts finished steps (the text is the step being worked on), and "checklist" is the list."""
    if not steps:
        return {"step": 0, "of": 0, "progress": None}
    try:                                 # who is on it: editor, strategist round n of 2-3, final QA (peeak_team, 2026-11-23)
        import peeak_team
        team = peeak_team.lanes(steps.get("steps"))
    except Exception:
        team = []
    return {"step": steps["step"], "of": steps["of"], "progress": steps["progress"], "done_steps": True, "checklist": steps.get("steps"),
            "team": team}


def chat_builds(feed, now, covered):
    """Builds Claude announced itself with "Job started · CR-007" (started in the chat, not with peeak.'s Start), until its
    "Job ready" (2026-11-21: CR-007 was built beside CR-111 and the pot never showed it)."""
    out, seen = [], set()
    for i in reversed((feed or {}).get("items") or []):   # newest first
        code = i.get("job")
        if (not code or code in covered or code in seen or i.get("src") == "peeak" or i.get("level") != "start"
                or not str(i.get("title") or "").lower().startswith("job started")):
            continue
        seen.add(code)
        at = ts(i.get("at")) or now
        # 2026-12-14 (CR-105 in Batch 44 and Batch 46): the ping's batch picks the job's folder; without one the newest
        # batch of the code was counted, so the pot showed the other batch's old steps
        import peeak_key as K
        title = next((t for t in (i.get("project"), i.get("title"), i.get("text")) if K.batch(t)), None)
        st = build_state(feed, code, at, at, now, i.get("text") or "the editor is on it", title)
        if st is None:
            continue
        done, failed, text, stalled, steps = st
        out.append(dict({"id": f"build|{code}|{i.get('at')}", "kind": "build", "code": code, "title": f"Build · {code}", "project": "",
                         "started": at, "text": text, "done": done, "failed": failed, "stalled": stalled}, **steps_fields(steps)))
    return out


def requests(requests_dir, now, feed=None):
    out = []
    for p in glob.glob(os.path.join(requests_dir, "*.json")):
        r = jload(p, None)
        if not isinstance(r, dict) or r.get("kind") not in REQ_KINDS:
            continue
        st = r.get("status")
        job = r.get("job") if isinstance(r.get("job"), dict) else {}
        code = job.get("code") or ""
        taken = ts(r.get("taken_at")) or ts(r.get("at")) or now
        text, stalled, steps = "Claude is on it", 0, None
        hold = False
        if st == "taken":
            done = failed = False
            ts_ = r.get("tab_state")           # one tab per job (2026-11-23): a card waits for the user's click, then its own tab runs it
            if ts_ == "waiting_click":
                hold = True
                text = (r.get("reply") or f"Waiting for your click in your “{r.get('mother') or 'mother'}” tab (card “{code}”)")[:150]
            elif ts_ == "running" and (r.get("tab") or {}).get("name"):
                text = f"Claude is on it in tab “{r['tab']['name']}”" + (f", under your “{r['mother']}” tab" if r.get("mother") else "")
                taken = ts(r.get("running_at")) or taken     # its clock starts when the tab starts, not when the card went up
            if not hold:                       # a tab that took it and went quiet (2026-12-14): "stalled" after 6 h, gone after 24 h
                quiet = now - max(taken, ts(r.get("updated_at")) or 0)
                if quiet > TAKEN_HIDE_S:
                    continue
                if quiet > TAKEN_STALL_S:
                    stalled = round(quiet / 60)
                    text = f"No word from Claude for {round(quiet / 3600)} h: is its tab still on it? (it leaves Control after a day)"
        elif r["kind"] == "start_job" and st == "done" and code:   # the brief is written; the build cooks on until Claude says it's ready
            s = build_state(feed, code, taken, ts(r.get("done_at")) or 0, now, r.get("reply") or "the brief is written", job.get("title"))
            if s is None:
                continue
            done, failed, text, stalled, steps = s
        elif st in ("done", "failed") and (ts(r.get("done_at")) or 0) > now - KEEP_DONE_S:
            done, failed, text = True, st == "failed", (r.get("reply") or "")[:140]
        else:
            continue
        what = REQ_KINDS[r["kind"]]
        out.append(dict({"id": "req|" + os.path.basename(p), "kind": r["kind"], "code": code or what, "title": f"{what} · {code}" if code else what,
                         "project": "", "started": taken, "text": text, "done": done, "failed": failed, "stalled": stalled, "hold": hold}, **steps_fields(steps)))
    return out


def cooking(previews, run, requests_dir, version_of, job_code):
    now = time.time()
    feed = jload(os.path.join(os.path.dirname(os.path.abspath(previews)), "notifications.json"), {})   # Claude's pings say when a build is ready
    req = requests(requests_dir, now, feed)
    items = fix_rounds(previews, version_of, job_code, now) + background(run, job_code, version_of, now) + req
    items += chat_builds(feed, now, {i["code"] for i in req if i["kind"] == "start_job"})   # builds started in the chat
    items.sort(key=lambda x: x.get("started") or now)
    return {"ok": True, "items": items, "at": round(now, 3)}
