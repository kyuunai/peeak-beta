r"""Persistent memory for peeak. and for Claude (user, 2026-11-23: "a persistent memory for both Claude and Peak ... you remember
automatically what was literally being talked about. No need to back read").

peeak. remembers every job by itself: what each build and revision did and decided, the final QA, what was left open, the
answers you gave, the notes you pinned, the lessons it learned. Each worker prompt gets the job's memory (digest()), so a fix
round knows what the build decided, and a build knows what happened on the job before, without anyone reading old chats.

Claude remembers too: peeak. keeps a live journal (journal()) in Claude's own memory folder
(~\.claude\projects\<BETA-01>\memory\peeak-journal.md), listed in MEMORY.md, so every Claude session in BETA-01 knows what is
going on in peeak. right now: what's running, what's waiting for the user, what just happened, per job.

Store: %APPDATA%\peeak\memory\jobs\<batch>_<code>.json (e.g. batch44_CR-036.json) = {"code", "title", "strategist", "facts": {...},
"events": [{at, kind, text}]} (the newest MAX_EVENTS kept). Per batch AND code (2026-12-04): codes repeat across batches, and one
<code>.json mixed Batch 44's and Batch 48's CR-036. A job whose batch isn't known keeps <code>.json, as every job did before; the
first record with the batch takes that file over when it is this batch's (its title names this batch or none), so nothing is lost.
%APPDATA%\peeak\memory\feed.json = the newest FEED_MAX events of all jobs. This PC's only,
like the lessons; nothing goes to GitHub or PHAT BOI. Only plain text about the work is kept: never keys or passwords.
"""
import json, os, re, threading, time

HOME = os.path.expanduser("~")
HERE = os.path.dirname(os.path.abspath(__file__))
BETA = os.path.dirname(HERE)
ROOT = os.path.join(os.environ.get("APPDATA") or HOME, "peeak", "memory")
MAX_EVENTS, FEED_MAX = 200, 300
MAX_JOURNAL = 10000                     # characters
KINDS = ("build", "revision", "answer", "note", "lesson", "qa", "ask", "edit", "status", "other")
_LOCK = globals().get("_LOCK", threading.Lock())
_J = globals().get("_J", {"t": 0, "timer": None})


def _replace(tmp, dst, tries=40):
    """os.replace that waits out Windows' "Access is denied" while another thread or program has dst open for a moment
    (stress test 2026-11-24: 60 writers at once lost 14 lesson saves), about 2 s at most, then raises."""
    for k in range(tries):
        try:
            os.replace(tmp, dst)
            return
        except PermissionError:
            if k == tries - 1:
                raise
            time.sleep(0.05)



def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def claude_memory_dir():
    """Claude Code's memory folder for the BETA-01 project (the folder name is the path with colons and slashes as dashes)."""
    slug = re.sub(r"[:\\/]", "-", BETA)
    return os.path.join(HOME, ".claude", "projects", slug, "memory")


def _code(code):
    c = str(code or "").strip().upper()
    return c if re.fullmatch(r"(?:CR|C)-\d{1,5}", c) else None


def _path(code, batch=None):
    return os.path.join(ROOT, "jobs", f"{batch}_{code}.json" if batch else f"{code}.json")


def _batch(code, title):
    """The job's batch from its title or project name ("Batch 44_CR-036 ..." -> "batch44"), when it names this code."""
    import peeak_key as K
    return K.batch(title) if title and K.code(title) == code else None


def _batches(c):
    """{batch: path} of this code's batch files."""
    import peeak_key as K
    out = {}
    try:
        names = os.listdir(os.path.join(ROOT, "jobs"))
    except OSError:
        return out
    for n in names:
        if n.endswith(".json") and "_" in n and K.code(n) == c and n[:-5].split("_", 1)[1].upper() == c:
            out[n[:-5].split("_", 1)[0].lower()] = os.path.join(ROOT, "jobs", n)
    return out


def _old_is(c, b):
    """The code-only file (from before batches were kept) belongs to batch b: its title names b, or no batch at all."""
    p = _path(c)
    if not os.path.isfile(p):
        return False
    t = (_load(p, {}) or {}).get("title")
    return _batch(c, t) in (b, None)


def _where(c, title=None):
    """The file this job's memory is in: its batch's, else (for a batch) the code-only file when that one is this batch's.
    Without a batch: the only batch's file while one batch has the code, else the code-only file (never another batch's)."""
    b = _batch(c, title)
    if b:
        p = _path(c, b)
        return p if os.path.isfile(p) or not _old_is(c, b) else _path(c)
    bs = _batches(c)
    if len(bs) == 1 and not os.path.isfile(_path(c)):
        return next(iter(bs.values()))
    return _path(c)


def _migrate(c, b):
    """Before the first record with batch b: the code-only file becomes this batch's when it is this batch's (kept whole)."""
    old, new = _path(c), _path(c, b)
    if b and not os.path.isfile(new) and _old_is(c, b):
        try:
            _replace(old, new)
        except OSError:
            pass


def _read_or_keep(p):
    """The JSON in p, or None when there's no file. A read that fails (a backup or antivirus holding it for a moment) is
    tried again for a second; a file that still won't read is copied aside as <file>.broken-<time> before anything is
    saved over it (stress-test review 2026-11-25: one failed read wiped the whole store)."""
    import shutil as _sh
    for _ in range(20):
        try:
            with open(p, encoding="utf-8-sig") as f:
                return json.load(f)
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            time.sleep(0.05)
    try:
        _sh.copyfile(p, p + time.strftime(".broken-%Y%m%d-%H%M%S"))
    except OSError:
        pass
    return None


def _load(p, default):
    d = _read_or_keep(p)
    return d if isinstance(d, type(default)) else default


def _save(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    _replace(tmp, p)


def _clean(t, n=600):
    t = " ".join(str(t or "").split())
    t = re.sub(r"(?i)(secret_|sk-|ntn_|api[_-]?key\s*[:=]\s*)\S+", "[hidden]", t)   # never a key, even pasted by mistake
    return t if len(t) <= n else t[: n - 1] + "…"


def job(code, title=None):
    """A job's memory (empty when peeak. has none yet). title: its Notion name or project, for its batch; without one, two
    batches of the code give only what was kept without a batch."""
    c = _code(code)
    if not c:
        return {"code": None, "events": [], "facts": {}}
    return _load(_where(c, title), {"code": c, "title": None, "strategist": None, "facts": {}, "events": []})


class _Same(Exception):
    """The same event as the job's last one: record() saves nothing."""


def record(code, kind, text, title=None, strategist=None, **facts):
    """Remember one thing about a job. Identical back-to-back events are kept once. Returns the event, or None."""
    c = _code(code)
    text = _clean(text)
    if not c or not text:
        return None
    kind = kind if kind in KINDS else "other"
    ev = {"at": now(), "kind": kind, "text": text}
    b = _batch(c, title)
    import peeak_store
    # read-change-save strictly (review 2026-12-04): a busy file raises peeak_store.Busy and nothing is saved (every caller
    # already catches it), a broken one comes back from its .bak; never a failed read's empty memory saved over the job's
    with _LOCK:
        _migrate(c, b)
        try:
            with peeak_store.edit(_where(c, title), {"code": c, "title": None, "strategist": None, "facts": {}, "events": []}) as d:
                if title:
                    d["title"] = str(title)[:200]
                if strategist:
                    d["strategist"] = str(strategist)[:60]
                for k, v in facts.items():
                    if v not in (None, "", [], {}):
                        d.setdefault("facts", {})[k] = v if isinstance(v, (int, float, bool)) else _clean(v, 300)
                last = (d.get("events") or [])[-1:] or [None]
                if last[0] and last[0].get("kind") == kind and last[0].get("text") == text:
                    raise _Same()          # kept once: nothing is saved
                d.setdefault("events", []).append(ev)
                d["events"] = d["events"][-MAX_EVENTS:]
        except _Same:
            return None
        try:
            with peeak_store.edit(os.path.join(ROOT, "feed.json"), [], kind=list) as feed:
                feed.append(dict(ev, code=c, **({"batch": b} if b else {})))
                del feed[:-FEED_MAX]
        except peeak_store.Busy:           # the job's own memory has it; the all-jobs feed skips this one
            pass
    journal_soon()
    return ev


def digest(code, n=25, limit=2500, title=None):
    """What peeak. remembers about a job, for a worker prompt: the facts, then the newest n events (oldest first). "" if none.
    title: the job's Notion name or project, so it's this batch's memory."""
    d = job(code, title)
    evs = d.get("events") or []
    if not evs and not d.get("facts"):
        return ""
    lines = [f"--- WHAT PEEAK. REMEMBERS ABOUT {d.get('code')} (its memory; no need to read old chats) ---"]
    f = d.get("facts") or {}
    if f:
        lines.append("Facts: " + "; ".join(f"{k}: {v}" for k, v in f.items()))
    for e in evs[-n:]:
        lines.append(f"- {e['at'][:16]} [{e['kind']}] {e['text']}")
    out = "\n".join(lines)
    first = 2 if f else 1                          # the header, then Facts (when there are any), then the events
    while len(out) > limit and len(lines) > first + 1:     # drop the oldest events first
        del lines[first]
        out = "\n".join(lines)
    return out


def feed(n=40):
    return _load(os.path.join(ROOT, "feed.json"), [])[-n:]


def jobs():
    """Every job peeak. remembers: [{code, title, strategist, last, events}] newest first."""
    out = []
    try:
        names = os.listdir(os.path.join(ROOT, "jobs"))
    except OSError:
        return out
    for n in names:
        if n.endswith(".json"):
            d = _load(os.path.join(ROOT, "jobs", n), {})
            evs = d.get("events") or []
            out.append({"code": d.get("code"), "title": d.get("title"), "strategist": d.get("strategist"),
                        "batch": (n[:-5].split("_", 1)[0].lower() if "_" in n else None),
                        "last": evs[-1] if evs else None, "events": len(evs)})
    return sorted(out, key=lambda j: (j["last"] or {}).get("at") or "", reverse=True)


def backfill(work=None, scan=None, force=False):
    """Fill the memory once from jobs done before it existed, from each job folder's own files (tools\\build_progress.py
    scan(): the steps, the strategist reviews, the final QA, the hand-over). Runs once per PC (a flag file); returns how many
    jobs it filled. scan = build_progress.scan (a stub in tests)."""
    flag = os.path.join(ROOT, "backfilled.json")
    if os.path.isfile(flag) and not force:
        return 0
    work = work or __import__("peeak_paths").work_root()
    if scan is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("build_progress", os.path.join(BETA, "tools", "build_progress.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        scan = mod.scan
    n = 0
    try:
        folders = [os.path.join(work, x) for x in sorted(os.listdir(work))]
    except OSError:
        folders = []
    try:                                       # and the jobs one month folder down (friends' bug report, 2026-12-01)
        P = __import__("peeak_paths")
        if os.path.normcase(os.path.normpath(work)) == os.path.normcase(P.work_root()):
            folders += [d for d in P.job_dirs() if os.path.dirname(d) != os.path.normpath(work)]
    except Exception:
        pass
    for folder in folders:
        name = os.path.basename(folder)
        m = re.search(r"((?:CR|C)-\d{2,5})", name)
        if not (m and os.path.isdir(os.path.join(folder, "_analysis"))):
            continue
        try:
            r = scan(folder)
        except Exception:
            continue
        steps = r.get("steps") or []
        if not steps:
            continue
        if not os.path.isdir(os.path.join(folder, "_analysis", "studio")):
            if record(m.group(1), "build", "An older job, made before the studio step files existed: its folder and Notion say where "
                      "it stands (peeak.'s step count doesn't apply to it)", title=name, folder=folder):
                n += 1
            continue
        reviews = [s for s in steps if str(s.get("id", "")).startswith("strategist") and s.get("done")]
        fixes = {s["id"] for s in steps if str(s.get("id", "")).startswith("editor_r") and s["id"] != "editor_r0" and s.get("done")}
        qa = next((s for s in steps if s.get("id") == "quality"), {})
        ho = next((s for s in steps if s.get("id") == "handover"), {})
        text = (f"From the job's files (before peeak. had a memory): {r.get('step')} of {r.get('of')} build steps done"
                + (f", {len(reviews)} strategist review(s)" if reviews else "") + (f", {len(fixes)} fix round(s)" if fixes else "")
                + (", final QA done" if qa.get("done") else "")
                + (f", handed over {str(ho.get('at') or '')[:16]}" if ho.get("done") else ", not handed over")
                + (f" as {r['project']}" if r.get("project") else ""))
        if record(m.group(1), "build", text, title=name, folder=folder, project=r.get("project") or None):
            n += 1
    n += from_claude_memory()
    _save(flag, {"at": now(), "jobs": n})
    return n


def from_claude_memory(md=None):
    """Each job's review learnings already in Claude's memory (memory\\c70-review-learnings.md, cr059-…): their one-line
    description goes into that job's peeak. memory, so both memories hold the same lessons. Returns how many were added."""
    md = md or claude_memory_dir()
    n = 0
    try:
        names = os.listdir(md)
    except OSError:
        return 0
    for f in sorted(names):
        m = re.match(r"(cr|c)-?(\d{2,5})-review-learnings\.md$", f, re.I)
        if not m:
            continue
        code = f"{m.group(1).upper()}-{m.group(2)}"
        try:
            with open(os.path.join(md, f), encoding="utf-8") as fh:
                head = fh.read(3000)
        except OSError:
            continue
        d = re.search(r"(?m)^description:\s*(.+)$", head)
        if d and record(code, "lesson", f"Review learnings (Claude's memory, {f}): {d.group(1).strip()}"):
            n += 1
    return n


# ---------- Claude's side: the live journal in Claude's memory folder ----------
def journal(status=None):
    """Write peeak-journal.md into Claude's memory folder (only when that folder exists: Claude Code is set up on this PC).
    status = an optional {"paused", "working": [...], "waiting": [...]} snapshot from the engine. Returns the path or ""."""
    md = claude_memory_dir()
    if not os.path.isdir(md):
        return ""
    js = jobs()[:25]
    lines = ["---", "name: peeak-journal",
             "description: LIVE journal written by peeak. itself (peeak_memory.py): what peeak. is doing now, what waits for the user, and the newest events per job; read it instead of back-reading old chats",
             "metadata:", "  type: project", "---", "",
             f"Written by peeak. at {now()} (it rewrites this file itself after every event; don't edit it by hand).",
             "Per-job memory: `%APPDATA%\\peeak\\memory\\jobs\\<code>.json`; GET http://127.0.0.1:8765/api/memory?code=<code>.", ""]
    if status:
        lines.append(f"**Now:** {'PAUSED (nothing runs by itself until the user resumes)' if status.get('paused') else 'running'}"
                     + (f" · working: {', '.join(status['working'])}" if status.get("working") else "")
                     + (f" · waiting for the user: {', '.join(status['waiting'])}" if status.get("waiting") else ""))
        lines.append("")
    lines.append("## Newest events (all jobs, newest last)")
    for e in feed(30):
        lines.append(f"- {e['at'][5:16]} **{e.get('code')}** [{e['kind']}] {e['text'][:220]}")
    lines += ["", "## Jobs peeak. remembers"]
    for j in js:
        l = j.get("last") or {}
        lines.append(f"- **{j['code']}** {j.get('title') or ''}" + (f" · strategist {j['strategist']}" if j.get("strategist") else "")
                     + (f" · last: {l.get('at', '')[5:16]} {l.get('text', '')[:140]}" if l else ""))
    feed_at = lines.index("## Newest events (all jobs, newest last)") + 1
    while sum(len(x) + 1 for x in lines) > MAX_JOURNAL and len(lines) > feed_at + 1 and lines[feed_at].startswith("- "):
        del lines[feed_at]                       # keep the journal small (BETA-01: about 9 KB; MEMORY.md points at it)
    p = os.path.join(md, "peeak-journal.md")
    try:
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        _replace(tmp, p)
        return p
    except OSError:
        return ""


STATUS = globals().get("STATUS", {"fn": None})   # set by review_server: a function returning the journal's "Now" snapshot


def journal_soon(delay=20):
    """Rewrite the journal at most every `delay` seconds (a burst of events writes once)."""
    with _LOCK:
        if _J.get("timer"):
            return

        def go():
            _J["timer"] = None
            try:
                st = STATUS["fn"]() if STATUS.get("fn") else None
            except Exception:
                st = None
            journal(st)
        t = threading.Timer(delay, go)
        t.daemon = True
        _J["timer"] = t
        t.start()
