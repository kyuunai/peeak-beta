r"""peeak. start screen: the editor (login), their jobs (oldest first), and Start job (user, 2026-11-20: "make a login
screen for the notion name and id, then make a main menu where you can click start job, then it gets into the notion id
then looks at the new jobs the account logged in has then sorts the oldest ones"; Notion both ways: "so that it can work
with and without").

Two ways to Notion, whichever is there:
- through Claude (no key): the job list is the one the new-job watch keeps (%USERPROFILE%\.claude\manly-job-watch.json,
  PR-INTAKE-01, refreshed at 8/11/14/17). "Refresh" and "Start job" leave a request in PEEAK\requests\ that the
  auto-fix watcher hands to the Claude session (PEEAKREQ line), which runs the new-job watch or "next job" for it.
- with a Notion key: an internal integration key the editor pasted into peeak. (%APPDATA%\peeak\notion.json, never in
  the BETA-01 folder, never sent to the page). The jobs then come live from both boards, oldest first, and the editor's
  user id can be found from their name. Start job still goes to Claude (only Claude builds a job).

Requests (PEEAK\requests\<YYYYmmdd_HHMMSS>_<kind>.json), written here, updated by Claude:
  {"kind": "start_job" | "refresh_jobs" | "picsio_search" | "ai_clip", "status": "waiting" | "taken" | "done" | "failed",
   "at": "...", "editor": {"name", "id"}, "job": {"code", "title", "url", "board"} (start_job), "ask": {...} (see KINDS),
   "reply": "..." (Claude), "result": {...} (Claude: picsio_search -> {"assets": [the connector's assets], "total"};
   ai_clip -> {"files": [full paths], "credits": n}), "by": "peeak."}
  Since 2026-11-27 one mother tab takes them all (autofix_watch.py --mother) and opens every job, clip or AI, in its own
  Claude tab (user: "make sure all jobs get their own claude work tabs instead of being run inside beta-01 and OPTIMUM
  PRIDE tabs because my friends dont even have those tabs"). A job with the word "AI" in its title (or an AI ad format) is
  an AI ad: its Start is always start_ai_job, even when asked as start_job, so its tab gets the AI brain.
"""
import glob, json, os, re, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REQ_DIR = os.path.join(HERE, "requests")
CLAUDE_DIR = os.path.join(os.path.expanduser("~"), ".claude")
MANLY_CFG = os.path.join(CLAUDE_DIR, "manly-config.json")
WATCH = os.path.join(CLAUDE_DIR, "manly-job-watch.json")
APPDATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak")
KEY_FILE = os.path.join(APPDATA, "notion.json")
DEFAULTS = os.path.join(HERE, "defaults.json")
UUID = re.compile(r"^[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}$", re.I)
NOTION_VERSION = "2025-09-03"
BOARDS = [   # the two job boards of "Manly - Creative Team" (BETA 0.05 PR-INTAKE-01)
    {"board": "Creator Program Pipeline", "ds": "", "status": "Status Type"},
    {"board": "Content Pipeline", "ds": "", "status": "Status "},
]
SKIP_STAGES = {"strategy", "creator filming", "backlog", "cancelled", "canceled"}   # not an editor's job (yet)
DONE_WORDS = ("uploaded", "done", "complete", "archived", "posted", "live")
FINISHED_STAGES = ("final qa", "ready for upload", "uploaded", "delivered", "done")   # past editing: never a new job


def jload(p, default=None):
    try:
        with open(p, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return default


def jsave(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.{os.getpid()}.{os.urandom(4).hex()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    for i in range(40):
        try:
            return os.replace(tmp, p)
        except PermissionError:
            if i == 39:
                raise
            time.sleep(0.05)


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


# ---------- the editor ----------
def editor():
    """The saved editor (manly-config.json "editor", written by tools\\set_editor.py) and the default one."""
    e = (jload(MANLY_CFG, {}) or {}).get("editor") or {}
    cur = {"name": e.get("name"), "id": e.get("notion_user_id"), "email": e.get("email")} if e.get("notion_user_id") else None
    d = (jload(DEFAULTS, {}) or {}).get("default_editor")
    return {"editor": cur, "default": d, "key": key_status()}


def set_editor(run_tool, tools_dir, name, uid, email=None):
    name, uid = (name or "").strip(), (uid or "").strip().lower()
    if not name or not UUID.match(uid):
        return {"ok": False, "error": "a Notion name and a Notion user id (32 hex characters, with or without dashes) are needed"}
    if UUID.match(name):               # (friends' bug report, 2026-12-01: the name was once saved as the Notion user id)
        return {"ok": False, "error": "that's a Notion user id, not a name: type your name as it shows in the Editor column of your job board"}
    if "-" not in uid:
        uid = f"{uid[:8]}-{uid[8:12]}-{uid[12:16]}-{uid[16:20]}-{uid[20:]}"
    argv = [os.path.join(tools_dir, "set_editor.py"), "--name", name, "--id", uid] + (["--email", email.strip()] if email and email.strip() else [])
    code, out, _ = run_tool(argv, timeout=60)
    if code != 0:
        return {"ok": False, "error": (out or "")[-400:] or f"set_editor.py ended with {code}"}
    return dict(editor(), ok=True)


def clear_editor(run_tool, tools_dir):
    """No editor saved any more (the setup's "not you?" when nobody was saved before the wrong pick, 2026-12-04)."""
    code, out, _ = run_tool([os.path.join(tools_dir, "set_editor.py"), "--clear"], timeout=60)
    if code != 0:
        return {"ok": False, "error": (out or "")[-400:] or f"set_editor.py --clear ended with {code}"}
    return dict(editor(), ok=True)


# ---------- the Notion key (optional) ----------
def _key():
    k = (jload(KEY_FILE, {}) or {}).get("key")
    return k if k and isinstance(k, str) else None


def key_status():
    d = jload(KEY_FILE, {}) or {}
    return {"set": bool(d.get("key")), "bot": d.get("bot"), "workspace": d.get("workspace"), "checked": d.get("checked")}


def notion(path, body=None, key=None, method=None):
    key = key or _key()
    if not key:
        raise RuntimeError("no Notion key")
    req = urllib.request.Request("https://api.notion.com/v1/" + path.lstrip("/"), method=method or ("POST" if body is not None else "GET"),
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + key, "Notion-Version": NOTION_VERSION, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("message")
        except Exception:
            msg = None
        raise RuntimeError(f"Notion said {e.code}: {msg or e.reason}")


def set_key(key):
    key = (key or "").strip()
    if not key:
        try:
            os.remove(KEY_FILE)
        except OSError:
            pass
        return {"ok": True, "key": key_status()}
    me = notion("users/me", key=key)                    # raises with Notion's own words when the key is wrong
    bot = me.get("name") or "integration"
    ws = ((me.get("bot") or {}).get("workspace_name"))
    jsave(KEY_FILE, {"key": key, "bot": bot, "workspace": ws, "checked": now()})
    return {"ok": True, "key": key_status()}


def find_users(q):
    """People in the workspace whose name has q (needs the key, with the integration's "read user information")."""
    q, out, cur = (q or "").strip().lower(), [], None
    for _ in range(20):
        d = notion("users?page_size=100" + (f"&start_cursor={cur}" if cur else ""))
        for u in d.get("results", []):
            if u.get("type") == "person" and q in (u.get("name") or "").lower():
                out.append({"name": u.get("name"), "id": u.get("id"), "email": (u.get("person") or {}).get("email")})
        if not d.get("has_more"):
            break
        cur = d.get("next_cursor")
    return out


# ---------- jobs ----------
def code_of(title):
    m = re.search(r"(?<![A-Za-z0-9])(CR-\d+|C-\d+)(?!\d)", title or "")    # titles read "Batch 44_CR-108_USA_..."
    return m.group(1) if m else None


AI_FORMATS = ("ai animation", "ai song animation", "ai-ugc", "ai ugc", "ai-scene", "ai scene")   # AI work goes to the OPTIMUM PRIDE tab (PR-INTAKE-02 step 4)


AI_WORD = re.compile(r"(?<![A-Za-z0-9])AI(?![A-Za-z0-9])")   # the word "AI" on its own: "_AI Animation_", "AI-UGC", "AI Song"


def is_ai(title, fmt=None):
    """An AI ad: the word "AI" in the job title (user, 2026-11-20: "always check if the job title has the word 'AI',
    automatically let optimum pride handle the work"), or an AI ad format. These are made in the OPTIMUM PRIDE tab."""
    if AI_WORD.search(title or "") or AI_WORD.search(fmt or ""):
        return True
    t = ((title or "") + " " + (fmt or "")).lower().replace("_", " ")
    return any(a in t for a in AI_FORMATS)


def _text(p):
    t = (p or {}).get("type")
    v = (p or {}).get(t)
    if t in ("title", "rich_text"):
        return "".join(x.get("plain_text", "") for x in v or [])
    if t in ("select", "status"):
        return (v or {}).get("name")
    if t == "multi_select":
        return ", ".join(x.get("name", "") for x in v or [])
    if t == "url":
        return v
    if t == "formula":
        return (v or {}).get("string")
    return None


REVIEW_KINDS = ("lead_review", "strat_review")   # the two review tabs (2026-12-14)


def _classify(stage, status):
    """The start screen's tabs: new (Not started), doing (being worked on, Pending too), lead_review (Lead Editor Review),
    strat_review (Strategist Review; the old "In Review" too), revision, upload (Ready for Upload), uploaded. 2026-12-14: Notion
    replaced "In Review" with the two review statuses."""
    s, st = (stage or "").lower(), (status or "").lower()
    if s in SKIP_STAGES:
        return None
    if "revision" in s or "revision" in st:
        return "revision"
    if "ready for upload" in s or "ready for upload" in st or "ready to upload" in st:
        return "upload"            # before the done words: a Ready for Upload job's status often says "Done"
    if any(w in s for w in DONE_WORDS) or any(w in st for w in DONE_WORDS):
        return "uploaded"          # user, 2026-11-20: uploaded jobs show in the menu too (their own tab)
    if "lead editor review" in st or "lead editor review" in s:
        return "lead_review"
    if "strategist review" in st or "strategist review" in s or "in review" in st or "in review" in s:
        return "strat_review"      # user, 2026-11-20: "add an 'In Review' tab"; 2026-12-14: Strategist Review
    # (friends' bug report, 2026-12-01: a Final QA job whose Status went back to "Not started" was built again as new)
    return "new" if "not started" in st and not any(f in s for f in FINISHED_STAGES) else "doing"


FRAMEIO_WATCH = os.path.join(CLAUDE_DIR, "manly-frameio-watch.json")


def frameio(per_share=False):
    """{job key (peeak_key.label: "batch44|CR-036", "|CR-036" when the share's name has no batch): {link, upload, comments}}
    (2026-12-04: keyed by the code, the last share read of Batch 44's or Batch 48's CR-036 won; look one up with
    peeak_key.find(d, title, code)) from the Frame.io check (manly-frameio-watch.json: the last comments panel
    of each upload). Only the newest version's uploads count: comments on them are revisions still to look at.
    per_share: a list instead, one per share, each with its "code" and "job" (the name it was read for)."""
    out = []
    try:                                  # with the engine's own share reads laid over the hourly check's file
        import peeak_engine
        w = peeak_engine.fio_watch(FRAMEIO_WATCH)
    except Exception:
        w = jload(FRAMEIO_WATCH, {}) or {}
    for link, j in (w.get("jobs") or {}).items():
        code = code_of((j or {}).get("job"))
        ups = (j or {}).get("uploads") or {}
        if not code or not ups:
            continue
        top, newest = newest_uploads(ups)
        count = sum(len(re.findall(r"(?m)^#\d+\s*$", t or "")) for t in newest.values())
        out.append({"code": code, "job": (j or {}).get("job"), "link": link, "version": top, "uploads": sorted(newest), "comments": count})
    if per_share:
        return out
    import peeak_key as K
    return {K.label_of(f["job"], f["code"]): {k: f[k] for k in ("link", "version", "uploads", "comments")} for f in out}


def share_of(j, shares, same_code=1):
    """A job row's Frame.io share (frameio(per_share=True)): the one at its own Frame Link, else the one read for its Notion
    name, else the share of its code while only one job has that code (two jobs can share a code: CR-036 in Batch 44 and 48)."""
    mine = [s for s in shares if j.get("code") and s["code"] == j["code"]]
    f = next((s for s in mine if j.get("frame_link") and s["link"] == j["frame_link"]), None) \
        or next((s for s in mine if j.get("title") and _tkey(s["job"]) == _tkey(j["title"])), None) \
        or (mine[-1] if mine and same_code == 1 else None)
    return {k: f[k] for k in ("link", "version", "uploads", "comments")} if f else None


def newest_uploads(ups):
    """(version, {name: comments text}) of a share's newest uploads."""
    # the version in the file name: "v4_h1", "_V5_H1" (any case, after a space or an underscore); none = v1
    ver = lambda n: int((re.search(r"(?i)(?<![a-z0-9])v(\d+)(?![0-9])", n) or [0, 1])[1])
    top = max(ver(n) for n in ups)
    newest = {n: t for n, t in ups.items() if ver(n) == top}
    # Since 2026-11-19 revision uploads carry no version ("<Notion name>_H1", stacked onto the old one in Frame.io),
    # and the file keeps every name it ever saw. A no-version upload that sits on a stack ("N comments on other
    # versions") can't be an original v1, so those no-version uploads are the newest (user 2026-11-23, CR-019).
    plain = {n: t for n, t in ups.items() if not re.search(r"(?i)(?<![a-z0-9])v\d+(?![0-9])", n)}
    marked = [n for n, t in plain.items() if re.search(r"(?i)comments? on other versions", t or "")]
    if top > 1 and marked:
        # the original v1 uploads also carry no version ("…_h1", small h); the new ones use a capital H (user
        # 2026-11-22): keep the plain uploads written the way the stacked ones are
        hcase = lambda n: (re.search(r"_([hH])\d+\.\w+$", n) or [None, None])[1]
        style = {hcase(n) for n in marked}
        top, newest = top + 1, {n: t for n, t in plain.items() if hcase(n) in style}
    return top, newest


TC_RX = re.compile(r"^\d\d:\d\d:\d\d:\d\d(\s*-\s*\d\d:\d\d:\d\d:\d\d)?$")


def parse_comments(text):
    """The comments panel text of one upload -> [{"n", "tc", "author", "age", "text"}]. Each comment reads
    author / age / [Edited] / #n / timecode / text lines / Reply."""
    out, lines = [], [l.strip() for l in str(text or "").split("\n")]
    for i, l in enumerate(lines):
        if not re.match(r"^#\d+$", l):
            continue
        head = [x for x in lines[max(0, i - 3):i] if x and x != "Edited"]
        tc = lines[i + 1] if i + 1 < len(lines) and TC_RX.match(lines[i + 1]) else ""
        body, j = [], i + (2 if tc else 1)
        while j < len(lines) and lines[j] != "Reply" and not re.match(r"^#\d+$", lines[j]):
            body.append(lines[j]); j += 1
        out.append({"n": int(l[1:]), "tc": tc, "author": head[0] if len(head) >= 2 else (head[0] if head else ""),
                    "age": head[1] if len(head) >= 2 else "", "text": "\n".join(b for b in body if b).strip()})
    return sorted(out, key=lambda c: c["n"])


def comments(code, title=None):
    """Every strategist comment on a job's newest Frame.io uploads, each with what peeak. did about it (the note made
    from it: done with its reply, open, or waiting), plus the engine's round (user 2026-11-23: "a drop down button on every
    single job going through revision, showing all the comments done by the strategist in frame.io")."""
    import peeak_key as K
    code = str(code or "").upper()
    b = K.batch(title)            # the job's batch (2026-12-04): codes repeat across batches, and each has its own share
    try:
        import peeak_engine
        w = peeak_engine.fio_watch(FRAMEIO_WATCH)
    except Exception:
        w = jload(FRAMEIO_WATCH, {}) or {}
    link, ups = None, {}
    for lk, j in (w.get("jobs") or {}).items():
        if K.code((j or {}).get("job")) == code and (j or {}).get("uploads") and (not b or K.batch(j.get("job")) in (b, None)):
            link, ups = lk, j["uploads"]
    if not ups:
        return {"ok": True, "code": code, "comments": [], "note": "peeak. hasn't read this job's Frame.io share yet"}
    top, newest = newest_uploads(ups)
    notes = {}                                   # (upload name, #n) -> the peeak. note made from that comment
    found = glob.glob(os.path.join(HERE, "previews", f"*{code} *", "notes.json")) + glob.glob(os.path.join(HERE, "previews", f"*{code}_*", "notes.json"))
    for nf in found:
        proj = os.path.basename(os.path.dirname(nf))
        if K.code(proj) != code or (b and K.batch(proj) not in (b, None)):
            continue
        for n in jload(nf, []) or []:
            m = re.match(r"^fio\|(.+)\|#(\d+)$", str(n.get("source") or ""))
            if m:
                k = (m.group(1), int(m.group(2)))
                if k not in notes or str(n.get("created") or "") > str(notes[k].get("created") or ""):
                    notes[k] = dict(n, project=proj)
    out = []
    for name in sorted(newest, key=lambda n: (re.search(r"(?i)_h(\d+)\.\w+$", n) or [0, "99"])[1].zfill(3)):
        hook = (re.search(r"(?i)_(h\d+)\.\w+$", name) or [None, ""])[1].upper()
        for c in parse_comments(newest[name]):
            nt = notes.get((name, c["n"]))
            out.append(dict(c, upload=name, hook=hook,
                            fix={"status": nt.get("status"), "reply": nt.get("reply"), "project": nt.get("project"), "id": nt.get("id")} if nt else None))
    last = None
    if not out and notes:     # the newest upload has no comments yet (just posted): the last round's, from peeak.'s notes
        latest = max((n.get("project") or "") for n in notes.values())
        for (name, num), n in sorted(notes.items(), key=lambda kv: kv[0][1]):
            if n.get("project") != latest:
                continue
            txt = str(n.get("text") or "")
            m = re.match(r"^\[Frame\.io auto-fix[^\]]*?(?:·|Â·)\s*(.*?)\s+on\s+(v\d+)\]\s*(.*)$", txt.split("\n")[0])
            out.append({"n": num, "tc": n.get("tc") or "", "author": m.group(1) if m else "", "age": "", "text": (m.group(3) if m else txt.split("\n")[0]).strip(),
                        "upload": name, "hook": (re.search(r"(?i)_(h\d+)\.\w+$", name) or [None, ""])[1].upper(),
                        "fix": {"status": n.get("status"), "reply": n.get("reply"), "project": n.get("project"), "id": n.get("id")}})
            last = (m.group(2) if m else None) or last
    rnd = None
    try:
        import peeak_engine
        mine = [r for r in (peeak_engine._state().get("revisions") or {}).values()
                if K.match(K.label_of(r.get("title"), r.get("code")), title, code)]     # this batch's round only
        if not b and len({K.batch(r.get("title")) for r in mine} - {None}) > 1:
            mine = []                    # two batches' rounds and no title to tell them apart: neither, never a guess
        for r in mine:
            res = r.get("result") or {}
            rnd = {"state": r.get("state"), "step": r.get("step"), "round": res.get("round"), "secs": r.get("secs"),
                   "needs_you": res.get("needs_you"), "decided": res.get("decided") or [], "project": res.get("project"),
                   "waiting_since": r.get("last_change")}
    except Exception:
        pass
    return {"ok": True, "code": code, "link": link, "version": top, "comments": out, "round": rnd, "last_round": last}


def jobs_live(editor_id, failed=None):
    """failed: a list the names of the boards that didn't read are added to (_jobs keeps their rows from the last list)."""
    jobs, errors = [], []
    failed = [] if failed is None else failed
    for b in BOARDS:
        cur = None
        if not b.get("ds"):              # the shared beta ships without the boards' ids (2026-11-21): fill them in BOARDS
            errors.append(f"{b['board']}: no data source id set in peeak_jobs.py BOARDS")
            failed.append(b["board"])
            continue
        try:
            for _ in range(20):
                body = {"filter": {"property": "Editor", "people": {"contains": editor_id}},
                        "sorts": [{"timestamp": "created_time", "direction": "ascending"}], "page_size": 100}
                if cur:
                    body["start_cursor"] = cur
                d = notion(f"data_sources/{b['ds']}/query", body)
                for pg in d.get("results", []):
                    props = pg.get("properties", {})
                    title = next((_text(v) for v in props.values() if v.get("type") == "title"), "") or ""
                    stage, status = _text(props.get("Stage")), _text(props.get(b["status"])) or _text(props.get("Status"))
                    kind = _classify(stage, status)
                    if not kind:
                        continue
                    fmt = _text(props.get("Ad Format"))
                    jobs.append({"id": pg.get("id"), "edited": pg.get("last_edited_time"),
                                 "code": code_of(title), "title": title.replace("\\", ""), "url": pg.get("url"), "board": b["board"],
                                 "stage": stage, "status": status, "priority": _text(props.get("Priority")), "created": pg.get("created_time"), "kind": kind,
                                 "ai": is_ai(title, fmt), "ad_format": fmt,
                                 # the same fields the Notion read through Claude/MCP gives (peeak_engine._jobs_from)
                                 "frame_link": _text(props.get("Frame Link")) or None,
                                 "uploaded": ((props.get("Uploaded Date") or {}).get("date") or {}).get("start") or None})
                if not d.get("has_more"):
                    break
                cur = d.get("next_cursor")
        except Exception as e:
            errors.append(f"{b['board']}: {e}")
            failed.append(b["board"])
    jobs.sort(key=lambda j: (j["kind"] != "new", j.get("created") or ""))
    up = [j for j in jobs if j["kind"] == "uploaded"]
    jobs = [j for j in jobs if j["kind"] != "uploaded"] + sorted(up, key=lambda j: j.get("created") or "", reverse=True)[:40]   # the newest 40
    return jobs, errors


def jobs_claude():
    """The list the new-job watch keeps (seen, in the order it found them, so oldest first; status "<Stage> / <Status>")."""
    w = jload(WATCH, None)
    if not w:
        return [], None, "Claude's new-job watch hasn't run on this PC yet"
    jobs, gone = [], []
    for url, title in (w.get("seen") or {}).items():
        st = (w.get("status") or {}).get(url) or ""
        base = {"code": code_of(title), "title": (title or "").replace("\\", ""), "url": url, "board": "Content Pipeline" if "CR-" in (title or "") else "Creator Program Pipeline",
                "ai": is_ai(title)}
        if "not on the editing views" in st:          # the watch's GONE: moved to Uploaded (or to another editor)
            gone.append(dict(base, stage=None, status="off the editing views", kind="uploaded"))
            continue
        stage, _, status = st.partition(" / ")
        kind = _classify(stage, status or stage)
        if not kind:
            continue
        jobs.append(dict(base, stage=stage or None, status=status or None, kind=kind))
    jobs.sort(key=lambda j: j["kind"] != "new")           # stable: keeps the watch's order (oldest first) inside each group
    jobs += gone[::-1]                                    # uploaded: the newest first
    return jobs, (w.get("last_check") or "")[:16], None


def listening():
    """Is the clip jobs' mother tab (Setup ▸ Claude tabs) listening? Starts and refreshes wait for it otherwise."""
    return listeners()["clip"]


_TABS = {}                     # Claude's tab list, read at most every 15 s


def claude_tabs():
    """The tabs the Claude app has on this PC ([{"title", "cwd"}], archived ones left out), read-only, so Setup can say
    whether Claude has the tab named there; None when the list isn't found. shortcut: the app's own undocumented session
    files (claude-code-sessions\\...\\local_*.json); if a newer app moves them, Setup falls back to "is it listening"."""
    if time.time() - _TABS.get("t", 0) < 15:
        return _TABS.get("v")
    la, ra = os.environ.get("LOCALAPPDATA", ""), os.environ.get("APPDATA", "")
    roots = [r for pat in (os.path.join(la, "Claude-Data", "*", "claude-code-sessions"),
                           os.path.join(la, "Packages", "Claude_*", "LocalCache", "Roaming", "Claude", "claude-code-sessions"),
                           os.path.join(ra, "Claude", "claude-code-sessions")) for r in glob.glob(pat)] if la or ra else []
    out = [] if roots else None
    for root in roots:
        for p in glob.glob(os.path.join(root, "*", "*", "local_*.json")):
            d = jload(p, None)
            if isinstance(d, dict) and d.get("title") and not d.get("isArchived"):
                out.append({"title": str(d["title"]).strip(), "cwd": str(d.get("cwd") or "")})
    _TABS.update(t=time.time(), v=out)
    return out


def listeners():
    """Is the mother tab named in Setup ▸ Claude tabs listening, for clip jobs and for AI ads (user 2026-11-27: "peeak. will
    check if claude has that tab then start making jobs for them in that tab")? A mother tab runs autofix_watch.py --mother
    <role> --tab "<its name>" and only takes the requests addressed to its name. {"clip", "ai": listening; "clip_tab",
    "ai_tab": the Setup names; "clip_heard", "ai_heard": another tab's name when a tab of another name is the one listening;
    "clip_found", "ai_found": Claude has a tab of that name (None: its tab list isn't readable); "clip_folder", "ai_folder"}"""
    def alive(hb):
        try:
            return time.time() - float((hb or {}).get("at", 0)) < 20
        except (TypeError, ValueError):
            return False
    names = tab_names()
    same = lambda a, b: str(a or "").strip().lower() == str(b or "").strip().lower()
    heard = []                                     # (role, tab name) of each mother tab listening now ("" = gave no name)
    for p in glob.glob(os.path.join(HERE, "previews", "_req_heartbeat_mother_*.json")):
        hb = jload(p, {}) or {}
        if alive(hb):
            heard.append((hb.get("role") or "all", str(hb.get("tab") or "")))
    out, tabs = {}, claude_tabs()
    for kind in ("clip", "ai"):
        mine = [t for r, t in heard if r in (kind, "all")]
        out[kind] = any(not t or not names[kind] or same(t, names[kind]) for t in mine)
        out[f"{kind}_tab"] = names[kind]
        out[f"{kind}_heard"] = None if out[kind] else next((t for t in mine if t), None)
        found = None if tabs is None else [t for t in tabs if same(t["title"], names[kind])]
        out[f"{kind}_found"] = None if found is None else bool(found)
        out[f"{kind}_folder"] = found[0]["cwd"] if found else None
    return out


def page_id(j):
    """A job's Notion page id: the last 32 hex digits of its id or url (a ?query is dropped first)."""
    s = str(j.get("id") or j.get("url") or "").split("?")[0].lower()
    return re.sub(r"[^0-9a-f]", "", s)[-32:] or None


def _tkey(title):
    """A job's Notion name for comparing: no backslashes (Notion's escapes), single spaces, any case."""
    return re.sub(r"\s+", " ", str(title or "").replace("\\", "")).strip().lower()


def same_job(a, b):
    """Two rows (or a row and a request's job) are one job: the same Notion page; when either has no page id, the same code
    and, if both have one, the same name. A code alone isn't a job: codes repeat across batches (CR-036 in Batch 44 and 48)."""
    a, b = a or {}, b or {}
    pa, pb = page_id(a), page_id(b)
    if pa and pb:
        return pa == pb
    return bool(a.get("code")) and a.get("code") == b.get("code") and (
        not a.get("title") or not b.get("title") or _tkey(a["title"]) == _tkey(b["title"]))


def dedupe(jobs):
    """One row per job (user 2026-11-23: finished C-jobs were listed twice, once as Ready for Upload from an older full
    list and once as "off the editing views" from the new-job watch). The best row wins, in the first one's place:
    a row from the live views, then a row with Notion's own Stage/Status, then the watch's "off the editing views" guess.
    Rows are one job when they have the same Notion page, or the same code and name (a copied page); two jobs that only
    share a code stay two rows (friends' bug report, 2026-12-01: CR-036 of Batch 48 was hidden under Batch 44's)."""
    rank = lambda j: 0 if j.get("kind") not in ("upload", "uploaded") else (2 if j.get("status") == "off the editing views" else 1)
    pos, best = {}, {}
    for i, j in enumerate(jobs):
        k = page_id(j) or (j.get("code") and f"code:{j['code']}|{_tkey(j.get('title'))}") or f"row:{i}"
        if k not in best:
            pos[k], best[k] = i, j
        elif rank(j) < rank(best[k]):
            best[k] = j
    seen, out = {}, []
    for k in sorted(best, key=lambda k: pos[k]):
        j = best[k]
        same = (j["code"], _tkey(j.get("title"))) if j.get("code") else None
        if same in seen:                    # the same code and name under two page ids (a copied page): keep the better row
            o = seen[same]
            if rank(j) < rank(out[o]):
                out[o] = j
            continue
        if same:
            seen[same] = len(out)
        out.append(j)
    return out


def jobs(refresh_live=True):
    out = _jobs(refresh_live)
    out["listening"] = listening()
    out["jobs"] = dedupe(out.get("jobs") or [])
    shares = frameio(per_share=True)
    codes = [j.get("code") for j in out["jobs"]]
    for j in out.get("jobs", []):
        f = share_of(j, shares, codes.count(j.get("code")))
        if f:
            j["frameio"] = f
            # The tab follows Notion's Status (user 2026-11-22: revisions start only when Status is "In Revision").
            # Frame.io comments move a row under Revisions only when Notion gave no Status (the old watch list), because
            # uploads no longer carry a version and the "newest version" can't be told from the names.
            if f["comments"] and j.get("kind") in ("doing",) + REVIEW_KINDS and not j.get("status"):
                j["kind"] = "revision"
    return out


def _jobs(refresh_live=True):
    ed = editor()["editor"]
    if not ed:
        return {"ok": False, "error": "no editor saved", "jobs": []}
    if _key() and refresh_live:
        failed = []
        js, errs = jobs_live(ed["id"], failed)
        if js or not errs:
            import peeak_store
            jf = os.path.join(HERE, "jobs.json")
            try:
                with peeak_store.locked(jf):    # one writer at a time (2026-12-04)
                    if failed:    # a board that didn't read keeps its rows from the last list (as peeak_engine._sync_save
                        # does for a view Notion refused): a job off the list loses its revision round and posted marks
                        held = {page_id(j) for j in js}
                        last = (peeak_store.load_strict(jf, {}) or {}).get("jobs") or []
                        js = js + [j for j in last if j.get("board") in failed and page_id(j) not in held]
                    out = {"ok": True, "source": "notion", "updated": now(), "jobs": js, "errors": errs, "editor": ed}
                    jsave(jf, out)
                return out
            except peeak_store.Busy as e:     # the last list can't be read now: nothing saved, the read counts as failed
                errs = errs + [str(e)]
        fallback_err = "; ".join(errs)
    else:
        fallback_err = None
    js, when, err = jobs_claude()
    # a fuller list from Claude (PEEAK\jobs.json, source "claude": every status, Ready for Upload and revisions too) wins
    # when it is as new as the watch file and for this editor; a newer watch file is laid over it (lay_watch)
    jj = jload(os.path.join(HERE, "jobs.json"), None)
    if isinstance(jj, dict) and jj.get("source") == "claude" and jj.get("jobs") and (jj.get("editor") or {}).get("id") in (None, ed["id"]):
        full = []
        for j in jj["jobs"]:
            # the tab comes from Stage / Status here (so new tabs like In Review work), else the file's own "kind"
            kind = (_classify(j.get("stage"), j.get("status")) if (j.get("stage") or j.get("status")) else None) or j.get("kind")
            if kind:
                full.append(dict(j, kind=kind, code=j.get("code") or code_of(j.get("title")), ai=bool(j.get("ai")) or is_ai(j.get("title"))))
        if as_new(jj.get("updated"), when):
            js, when, err = full, str(jj.get("updated"))[:16], None
        else:
            js, err = lay_watch(full, js), None
    return {"ok": True, "source": "claude", "updated": when, "jobs": js, "error": err, "live_error": fallback_err, "editor": ed,
            "pending": [r for r in requests() if r.get("kind") == "refresh_jobs" and r.get("status") in ("waiting", "taken")]}


def as_new(a, b):
    """Is time a as new as time b, to the minute? Each written "2026-12-01 16:31" or ISO "2026-12-01T16:05[:33]" (friends'
    bug report, 2026-12-01: compared as text, the space sorts before "T", so a newer list lost to an older ISO time)."""
    ta, tb = (_when(str(s or "").replace("T", " ", 1)[:16]) for s in (a, b))
    if ta is None or tb is None:
        return str(a or "")[:16] >= str(b or "")
    return ta >= tb


def lay_watch(full, watch):
    """The fuller list with the newer new-job watch laid over it (the watch reads the editing views only): the watch's
    Stage/Status for the jobs it has, the jobs it found that the list lacks added, every other job kept as the list had it
    (friends' bug report, 2026-12-01: the watch's list replaced the whole one, so Final QA and Ready for Upload jobs were
    gone until the next Refresh)."""
    key = lambda j: page_id(j) or (j.get("code"), _tkey(j.get("title")))
    out, at = [dict(j) for j in full], {}
    for i, j in enumerate(out):
        at.setdefault(key(j), i)
    for w in watch:
        i = at.get(key(w))
        if i is None:
            out.append(w)
        elif w.get("stage") or str(out[i].get("stage") or "").strip().lower() in ("", "ready for editing", "editing"):
            # a job the watch saw leave the editing views (no Stage) only moves a row the list had on them
            out[i] = dict(out[i], stage=w.get("stage"), status=w.get("status"), kind=w.get("kind"))
    return out


# ---------- requests for Claude ----------
KINDS = {   # what each request asks for ("ask"); the mother tab for its type takes it (Setup ▸ Claude tabs)
    "start_job": (),                                           # clip: "next job" for job.code in the job's own tab
    "start_ai_job": (),                                        # AI: an AI ad (the word "AI" in its title) in the job's own tab
    "job_tab": (),                                             # clip or AI: the own tab of a job peeak.'s engine works on (by hand there)
    "refresh_jobs": (),                                        # clip: the new-job watch now
    "setup": (),                                               # clip: the peeak-setup skill (connectors, editor, folders)
    "picsio_search": ("query", "type"),                        # clip: Pics.io connector search -> result.assets
    "ai_clip": ("prompt", "seconds", "aspect", "project", "timeline", "frame", "tc"),   # AI: Revana -> result.files
}
AI_TAB_KINDS = ("start_ai_job", "ai_clip")                     # what the AI ads' mother tab takes (and an AI job's job_tab)


def tab_names():
    """The two mother tabs' names, from Setup ▸ Claude tabs (user 2026-11-27: "whatever tab name we want as long as its
    existing in claude ... those tabs will work as the mother tabs for each type of job"): {"clip": ..., "ai": ...}."""
    try:
        import peeak_engine
        s = peeak_engine.settings()
        return {"clip": s.get("clip_tab") or "", "ai": s.get("ai_tab") or ""}
    except Exception:
        return {"clip": "", "ai": ""}


def role_of(kind, job=None):
    """Which mother tab a request goes to: "ai" for AI work, else "clip"."""
    return "ai" if kind in AI_TAB_KINDS or (kind == "job_tab" and job and (job.get("ai") or is_ai(job.get("title")))) else "clip"


def request(kind, job=None, ask=None):
    if kind not in KINDS:
        return {"ok": False, "error": "unknown request"}
    if kind == "start_job" and job and is_ai(job.get("title")):   # an AI ad never goes to the BETA-01 tab
        kind = "start_ai_job"
    ed = editor()["editor"]
    if not ed and kind in ("start_job", "start_ai_job", "refresh_jobs"):
        return {"ok": False, "error": "log in first"}
    ask = {k: (ask or {}).get(k) for k in KINDS[kind] if (ask or {}).get(k) not in (None, "")}
    if kind == "picsio_search" and not ask.get("query"):
        return {"ok": False, "error": "what should Claude search Pics.io for?"}
    if kind == "ai_clip" and len(str(ask.get("prompt") or "").strip()) < 8:
        return {"ok": False, "error": "say what the AI clip should show"}
    for r in requests():                                  # one live request of a kind at a time (a new search replaces a waiting one)
        # a Start already handed to its own job tab (a card waiting for a click, or a tab running it) doesn't hold up the next
        # Start (2026-11-23, one tab per job; AI Starts too since 2026-11-27); only one the mother tab hasn't answered yet
        # does. job_tab: one per job, any number of jobs.
        if kind in ("start_job", "start_ai_job", "job_tab") and r.get("kind") == kind and (r.get("tab_state") or kind == "job_tab"):
            if same_job(r.get("job"), job) and (
                    r.get("status") in ("waiting", "taken") or kind == "job_tab" and r.get("status") == "done"):
                return {"ok": True, "request": r, "already": True}   # that same job is already on its way (or has its tab)
            continue
        if r.get("kind") == kind and r.get("status") in ("waiting", "taken"):
            if kind == "picsio_search" and r.get("status") == "waiting":
                cancel(r.get("file"))
                continue
            return {"ok": True, "request": r, "already": True}
    os.makedirs(REQ_DIR, exist_ok=True)
    name = f"{time.strftime('%Y%m%d_%H%M%S')}_{os.urandom(2).hex()}_{kind}.json"
    r = {"kind": kind, "status": "waiting", "at": now(), "editor": {"name": ed["name"], "id": ed["id"]} if ed else None, "by": "peeak."}
    role = role_of(kind, job)
    if tab_names()[role]:                  # only the mother tab of that name takes it (autofix_watch.py --mother --tab)
        r.update(mother=tab_names()[role], role=role)
    if job:
        r["job"] = {k: job.get(k) for k in ("code", "title", "url", "board")}
    if ask:
        r["ask"] = ask
    jsave(os.path.join(REQ_DIR, name), r)
    return {"ok": True, "request": dict(r, file=name)}


def requests(n=20):
    out = []
    for p in sorted(glob.glob(os.path.join(REQ_DIR, "*.json")), reverse=True)[:n]:
        r = jload(p, None)
        if isinstance(r, dict):
            out.append(dict(r, file=os.path.basename(p)))
    return out


def cancel(file):
    p = os.path.join(REQ_DIR, os.path.basename(file or ""))
    r = jload(p, None)
    if not r or r.get("status") != "waiting":
        return {"ok": False, "error": "only a request Claude hasn't taken yet can be cancelled"}
    r["status"], r["reply"] = "failed", "Cancelled in peeak."
    jsave(p, r)
    return {"ok": True}


# ---------- the weekly tally (user, 2026-11-20: "a weekly tally ... a point system, where clip videos or videos with UGC in
# the name or anything without ai, amounts to 3 points per uploaded video in frame.io, whereas if we make an ai video, thats
# 5 points per video, and we need to reach a quota of 15 points per week"; then: one job counts once; weeks start Monday since
# 2026-11-26, like Notion's own KPI points "this week (Mon-Sun)" (they started Sunday before) ----
TALLY_RULES = {"clip": 3, "ai": 5, "quota": 15, "week_starts": "monday"}   # PEEAK\tally_rules.json may change these


def tally_rules():
    r = dict(TALLY_RULES)
    r.update({k: v for k, v in (jload(os.path.join(HERE, "tally_rules.json"), {}) or {}).items() if k in TALLY_RULES})
    return r


def week_start(t=None, starts="sunday"):
    """The local midnight the week of t began (Sunday or Monday)."""
    lt = time.localtime(t if t is not None else time.time())
    back = (lt.tm_wday + 1) % 7 if starts == "sunday" else lt.tm_wday       # tm_wday: Monday 0 ... Sunday 6
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday - back, 0, 0, 0, 0, 0, -1))


def _when(s):
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return time.mktime(time.strptime(str(s)[:len(time.strftime(fmt))], fmt))
        except (ValueError, TypeError):
            continue
    return None


def tally(weeks=6, js=None):
    """Points per week from the videos that went LIVE (user, 2026-11-26: "only add points when a video went live and is
    inside the upload tab during that week and not when posted in frame.io and the notion status changed to in revision"):
    a job scores once Notion has it as Uploaded (the Uploaded tab), in the week of its Uploaded Date. 3 for a clip/UGC ad,
    5 for an AI ad or a VSL (Notion's own KPI rule, "Normal ad = 3 pts, AI ad / VSL = 5 pts"). Posting on Frame.io, In
    Review and In Revision add nothing. An uploaded job Notion gives no Uploaded Date is listed as undated, not counted.
    js: the job list to count (tests); else peeak.'s own list."""
    rules = tally_rules()
    src = jobs(refresh_live=False) if js is None else {"jobs": js}
    scored = {}
    undated = []
    for j in src.get("jobs") or []:
        code = j.get("code") or code_of(j.get("title"))
        if j.get("kind") != "uploaded" or not code:
            continue
        t = _when(j.get("uploaded"))
        key = j.get("id") or j.get("url") or code             # codes repeat across batches: the Notion page is the job
        if t is None:
            undated.append(code)
            continue
        if key not in scored or t < scored[key]["t"]:
            ai = bool(j.get("ai")) or is_ai(j.get("title"), j.get("ad_format")) or "vsl" in str(j.get("ad_format") or "").lower()
            scored[key] = {"code": code, "title": str(j.get("title") or "").replace("\\", ""), "t": t,
                           "date": time.strftime("%Y-%m-%d", time.localtime(t)), "ai": ai,
                           "points": rules["ai"] if ai else rules["clip"], "link": j.get("url")}
    undated = sorted(set(undated) - {j["code"] for j in scored.values()})
    now = time.time()
    this = week_start(now, rules["week_starts"])
    out = []
    for k in range(weeks):                              # this week first, then the ones before
        a = time.mktime(time.struct_time(time.localtime(this)[:2] + (time.localtime(this).tm_mday - 7 * k,) + (0, 0, 0, 0, 0, -1)))
        b = time.mktime(time.struct_time(time.localtime(a)[:2] + (time.localtime(a).tm_mday + 7,) + (0, 0, 0, 0, 0, -1)))
        wk = sorted([j for j in scored.values() if a <= j["t"] < b], key=lambda j: j["t"])
        pts = sum(j["points"] for j in wk)
        out.append({"start": time.strftime("%Y-%m-%d", time.localtime(a)), "end": time.strftime("%Y-%m-%d", time.localtime(b - 1)),
                    "points": pts, "quota": rules["quota"], "met": pts >= rules["quota"], "videos": len(wk),
                    "clips": sum(1 for j in wk if not j["ai"]), "ai": sum(1 for j in wk if j["ai"]),
                    "jobs": [{k2: v for k2, v in j.items() if k2 != "t"} for j in wk]})
    left_days = max(0, int((time.mktime(time.localtime(this + 7 * 86400 + 3600)[:3] + (0, 0, 0, 0, 0, -1)) - now) // 86400))
    return {"ok": True, "rules": rules, "week": out[0], "history": out[1:], "undated": undated, "days_left": left_days,
            "checked": src.get("updated")}
