r"""peeak. server (the review player until 2026-11-20): a Frame.io-style page for the CapCut previews made by
review_render.py.

usage: review_server.py [--port 8765]
Then open http://127.0.0.1:8765 (the Claude app's browser pane opens it from .claude\launch.json: "peeak").

- Serves web\index.html, the preview MP4s (with byte ranges, so the player can seek) and each project's index.json.
- Notes are saved in previews\<project>\notes.json, one entry per note:
  {id, timeline, frame, tc, end_frame, end_tc, text, scope ("all" = every timeline that has this moment, "this" = only
   this timeline), status ("open" / "done"), reply, created, context: what was on every track at that frame}
- Listens on 127.0.0.1 only. What goes out: Frame.io attachments it fetches, update checks, and peeak.'s Claude runs.

Upgrade 2026-11-19 (user picked the top 5 ideas), all read-only on CapCut and the job folders:
- /api/markers   review markers for a project: the machine gate (newest qc_report.json naming the project under
                 <job>\_analysis\studio), the strategist's list (strategist.json beside it) and the Frame.io comments
                 (~\.claude\manly-frameio-watch.json, uploads mapped to H<n>), plus the user's decisions on them.
- /api/decide    Send to editor (becomes an open note) or Dismiss (with a reason), kept in previews\<project>\decisions.json.
- /api/compare   frame map between two versions of a timeline, matched on the A-roll source moment, and the spans
                 that changed (caption, B-roll, hook, emoji, new or cut footage).
- /api/wave      the preview's audio as one level per frame (cached beside the preview), for the VO lane.
- /api/words     the spoken words on this timeline (cut_words.json through cutlist.json and the A-roll), for the words lane.
- /api/settings  the L1 numbers the safe-zone guides use (framing.safe_y_px, hook.box_top_px_min, caption.line_max_px).
- /api/references, /ref/<project>/<id>   the job's reference (INSPO) videos for the side-by-side compare, and the
                 reference links in BRIEF.md when the reference is online only.
- Notes may carry a drawing: [{type: pen|arrow|box, color, points: [[x, y], ...]}], x and y as fractions of the frame.

Interface upgrade 2026-11-19 (user: "All 8"):
- /api/sprite, /sprite/<project>/<file>   a contact sheet of each preview (one 90 px frame every 0.25 s, cached as
                 sprite_<timeline>.jpg/.json beside it) for the clip thumbnails, the hover preview and the note cards.
- "<project>/prev" is the previous render that review_render.py keeps in previews\<project>\prev, so a note fixed in
                 place can be seen before and after; /api/project says when there is one ("prev").
- Notes may carry progress {step, of, text} (the auto-fix round as it goes) and fixed_in (the version that has the fix).
- /favicon.ico   the app icon, also used by the desktop shortcut (launch_player.pyw).

Debug mode 2026-11-19 (user: "add a debug mode, then after viewing I'll send you my upgrades"):
- /api/build     when the page and this file last changed on disk: an open page offers a reload after an update, and
                 the debug panel says when the server needs a restart.
- /api/debug     what the server knows: pid, uptime, request and error counts, the last requests with their times,
                 handled errors with their tracebacks, the auto-fix watcher's heartbeat, the brain mode, and for a
                 project its timelines, notes by status, auto-fix state and files. The page's 🐞 panel shows it.
- /api/debug/report (POST)  a report from the page's debug panel (the user's words, what was on screen, the page's
                 log), saved as debug\reports\<date>_<time>_<job code>.json for Claude to read.
- --debug        also print every request to the console (server.log when the desktop shortcut started the server).

peeak. 2026-11-20 (renamed from Review Player; the user's next asks):
- /api/notes/send (POST)  "Send to Claude": the open notes of a project become "sent", and the auto-fix watcher hands
                 them to Claude at once, in one round (improvement 5). Notes no longer go by themselves unless the
                 project's ⚡ Auto-send is on (previews\<project>\autofix.json; off by default now).
- /api/warnfix/list, /api/warnfix (POST)   one-click fixes for machine-gate warnings: tools\warn_fix.py lists which
                 warnings it can fix and how, and makes the next version with the fixes; then the previews render.
- /api/export/plan, /api/export (POST)   export the current timeline from CapCut into the job's export folder
                 (tools\capcut_export.py: FULL for a V1 project, then REVISION\R<n> per revision round, old v<N> projects REVISION\v<N>; <Notion name>_H<n>.mp4).
- /api/jobs      what the export and the warning fixes running in the background are doing; /api/capcut: is CapCut open.
- The strategist's list is found beside the newest gate report or in a folder above it (it was missed when the
  producer's gate report sat in a subfolder, CR-019 v2).

peeak. as a desktop app (1.0.1, 2026-11-20): peeak_app.py (peeak.exe) imports this file from disk and runs serve() on a
thread inside the app, so it stops when the app quits. Tools still run with a real Python (py_exe), never with
peeak.exe. /api/build also gives the version (PEEAK\VERSION) and whether the app hosts the server; /api/app/focus
(POST) brings the app's window forward (a second launch uses it). Run on its own (python review_server.py) as before.

peeak. 1.0.2 (2026-11-21):
- /api/notifications, /api/notify (POST)   the notifications feed (peeak_notify.py; Claude's sessions post with notify.py).
- /api/strategists?since=<mtime>   PEEAK\strategists.json (tools\strategist_notes.py report, BETA 0.05 PR-REVISION-04):
                 every strategist's usual Frame.io asks, for the player's Strategist tab and the start screen's
                 Strategists tab. Read-only, read again when the file changes; {"same": true} when it hasn't.

peeak. 1.0.3 (2026-11-21):
- /api/cooking   the work running now (fix rounds, the export and warning fixes, requests Claude took), for the pot in
                 the corner (peeak_cooking.py, loaded fresh when it changes).

The media bin (roadmap 2c, 2026-11-27; peeak_library.py):
- /api/library?project=&q=&src=&who=&shot=&beat=&ai=&len=&offset=&limit=   one search over Pics.io's B-ROLL, the PHAT BOI
                 library and the Setup media folders; banned clips never, recent ones greyed, AI ones only in an AI job.
- /api/library/thumb?ref=, /api/library/preview?ref=   a card's picture and its 8 s hover-play.
- /api/library/add (POST) {project, timeline, ref, aroll, every}   Add here: the clip onto B-ROLL over that A-roll clip, V1 in
                 place (quick_fix.py --add --write), then the gate and the changed timelines' previews (libadd_job).
"""
import argparse, collections, glob, hashlib, json, math, os, re, shutil, subprocess, sys, threading, time, traceback, uuid
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, quote, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["PEEAK_HOME"] = HERE       # this server's folder, for every tool it imports or starts (peeak_where.py, 2026-12-05)
PREVIEWS = os.path.join(HERE, "previews")
WEB = os.path.join(HERE, "web")
LOCK = globals().get("LOCK", threading.Lock())
HOME = os.path.expanduser("~")
def _fresh_paths():
    """peeak_paths (fix #11): where the job folders are, and the tools' Python."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import peeak_paths
    return peeak_paths


WATCH = os.path.join(HOME, ".claude", "manly-frameio-watch.json")
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
try:
    from brain_settings import S, brain_path
except Exception:  # brain not readable: the guides fall back to these defaults
    def S(key, default=None):
        return default

    def brain_path():
        return None
FFMPEG = shutil.which("ffmpeg") or next(iter(glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages",
                                                                    "Gyan.FFmpeg_*", "ffmpeg-*", "bin", "ffmpeg.exe"))), "ffmpeg")
_JOB = {}      # project name -> job folder
_JOB_MISS = {}  # project name -> when it was last not found
_WORDS = {}    # (project, timeline, index mtime) -> words


def tc(frame, fps):
    fps_i = int(round(fps))
    s, f = divmod(int(frame), fps_i)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"


def safe_project(name):
    """A preview project's folder, only for a name that IS a folder in PEEAK\\previews (2026-11-23 hard test: Windows
    device names like "con" reached the file system and crashed the call; paths, ".." and drive names never get that far)."""
    name = str(name or "")
    base, sub = (name[:-5], "prev") if name.endswith("/prev") else (name, "")   # "<project>/prev": the render before this round
    try:
        ok = bool(base) and base in os.listdir(PREVIEWS)
    except OSError:
        ok = False
    p = os.path.join(PREVIEWS, base, sub) if ok and sub else os.path.join(PREVIEWS, base) if ok else ""
    if not ok or not os.path.isdir(p):
        raise FileNotFoundError(name[:120])
    real = os.path.realpath(p)
    # a project folder that is a link (a junction to PHAT BOI, user 2026-12-05: "let peeak be able to acces the phat boi
    # drive instead of copying everything into the laptop") may live outside previews\; nothing else may
    if not real.startswith(os.path.realpath(PREVIEWS) + os.sep) and not _is_link(os.path.join(PREVIEWS, base)):
        raise FileNotFoundError(name[:120])
    return real


def _is_link(path):
    """A symlink or a Windows junction (any reparse point), not followed."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return os.path.islink(path) or bool(getattr(st, "st_file_attributes", 0) & 0x400)   # FILE_ATTRIBUTE_REPARSE_POINT


def load_index(pdir):
    return json.load(open(os.path.join(pdir, "index.json"), encoding="utf-8"))


def notes_path(pdir):
    return os.path.join(pdir, "notes.json")


def load_notes(pdir):
    p = notes_path(pdir)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []


def write_json(p, obj, **kw):
    """Write through a .tmp file, then swap it in. On Windows the swap fails while another process has the file open
    for a moment (the auto-fix watcher reads notes.json every few seconds), so it is tried again for up to 2 s."""
    # one temp file per writer (self-diagnosis 2026-11-25, fix #8: every thread shared "<file>.tmp", so two saves at once
    # could cut each other's file short), and on disk before the swap
    tmp = f"{p}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, **kw)
        f.flush()
        os.fsync(f.fileno())
    for i in range(40):
        try:
            return os.replace(tmp, p)
        except PermissionError:
            if i == 39:
                raise
            time.sleep(0.05)


def save_notes(pdir, notes):
    write_json(notes_path(pdir), notes, indent=1)


def jload(p, default=None):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default


def jstrict(p, default):
    """The strict read for a read-change-write (peeak_store.load_strict): missing = default, broken = its backup, and a file
    another program holds past the retries raises peeak_store.Busy (an OSError, answered 503) instead of reading as empty and
    being saved over (2026-12-04 audit: decisions.json and frameio_autofix.json)."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import peeak_store
    return peeak_store.load_strict(p, default)


def jkey():
    """peeak_key: the one exact batch+code job key (2026-12-04)."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import peeak_key
    return peeak_key


def job_code(name):
    m = re.search(r"(?<![A-Za-z])([A-Z]{1,3}-\d{2,4})(?!\d)", name or "")   # "Batch 46_CR-059 ..." -> CR-059 (\b fails after "_")
    return m.group(1) if m else None


def job_folder(idx):
    """The job's work folder: where the project's A-roll master lives (master.mov / master_blur.mov)."""
    name = idx.get("project")
    if name in _JOB and (_JOB[name] or time.time() - _JOB_MISS.get(name, 0) < 120):
        return _JOB[name]
    found = None
    pdir = idx.get("project_dir") or ""
    for f in glob.glob(os.path.join(pdir, "Timelines", "*", "draft_*.json")) + glob.glob(os.path.join(pdir, "draft_info.json")):
        d = jload(f, {})
        for m in (d.get("materials") or {}).get("videos", []):
            p = m.get("path") or ""
            if os.path.basename(p).lower() in ("master.mov", "master_blur.mov") and os.path.isdir(os.path.dirname(p)):
                found = os.path.dirname(p)
                break
        if found:
            break
    if not found:   # fall back on a studio report that names the project
        # the root as it is now: a folder fixed in Setup counts without a restart (friends' bug reports, 2026-12-01)
        for f in [f for j in _fresh_paths().job_dirs() for f in glob.glob(os.path.join(glob.escape(j), "_analysis", "studio", "**", "qc_report.json"), recursive=True)]:
            if (jload(f, {}) or {}).get("project") == name:
                found = (jload(f, {}) or {}).get("job")
                break
    _JOB[name] = found
    if not found:
        _JOB_MISS[name] = time.time()       # not found yet (rendered before its draft names the job): ask again in 2 min
    return found


def tc_to_frame(s, fps):
    m = re.match(r"(\d+):(\d+):(\d+)[:;](\d+)", s or "")
    if not m:
        return None
    h, mi, se, fr = (int(x) for x in m.groups())
    return int(round((h * 3600 + mi * 60 + se) * fps)) + fr


def expand_timelines(v, known):
    """'H1-H4, BODY' or ['H1', 'BODY'] -> ['H1', 'H2', 'H3', 'H4', 'BODY'] (only names the project has)."""
    parts = v if isinstance(v, list) else re.split(r"[,/ ]+", str(v or ""))
    out = []
    for p in parts:
        p = str(p).strip()
        m = re.match(r"H(\d+)\s*-\s*H?(\d+)$", p, re.I)
        names = [f"H{i}" for i in range(int(m.group(1)), int(m.group(2)) + 1)] if m else [p.upper() if p.upper() in known else p]
        out += [n for n in names if n in known and n not in out]
    return out


OLD_COMMENT_H = 3     # a comment older than this when first read is an old one read late, not news (2026-11-25)


def comment_age_h(lines):
    """Hours since a comment was posted, from Frame.io's age line above its "#n" ("5m", "21h", "2d", "3 days ago"),
    or None when there's no such line (a date, or nothing)."""
    for l in lines:
        m = re.fullmatch(r"(\d+)\s*(s|m|min|mins|h|hours?|d|days?|w|weeks?)( ago)?", (l or "").strip(), re.I)
        if m:
            u = m.group(2).lower()[0]
            return int(m.group(1)) * {"s": 1 / 3600, "m": 1 / 60, "h": 1, "d": 24, "w": 168}[u]
    return None


def is_old_comment(c):
    """A comment first seen long after it was posted: comments past the first ten weren't read before 2026-11-25
    (Frame.io loads them on scroll), so the first full read finds weeks-old ones. Never news, never auto-fixed."""
    a = c.get("age_h")
    return a is not None and a > OLD_COMMENT_H


def parse_panel(text):
    """Frame.io comments panel text -> [{n, by, tc, text, age_h}]."""
    lines = [l.strip() for l in (text or "").split("\n")]
    out = []
    for i, l in enumerate(lines):
        # a moment "00:01:28:13", or a range "00:02:27:24 - 00:02:29:22" (2026-11-20: CR-019's range comment was missed)
        m = re.fullmatch(r"(\d\d:\d\d:\d\d:\d\d)(?:\s*[-–]\s*(\d\d:\d\d:\d\d:\d\d))?", lines[i + 1]) if re.fullmatch(r"#\d+", l) and i + 1 < len(lines) else None
        if m:
            by = next((lines[j] for j in range(i - 1, max(-1, i - 4), -1)
                       if lines[j] and not re.fullmatch(r"\d+\s*[smhdw]|Edited|\d+\s*(min|mins|hours?|days?)( ago)?", lines[j])), "")
            body = []
            for l2 in lines[i + 2:]:
                if l2 in ("Reply", "Read more") or re.fullmatch(r"#\d+", l2):
                    break
                body.append(l2)
            out.append({"n": l, "by": by, "tc": m.group(1), "tc_end": m.group(2), "text": "\n".join(x for x in body if x).strip(),
                        "age_h": comment_age_h(lines[max(0, i - 3):i][::-1])})
    return out


def markers(pdir, idx):
    known = list(idx["timelines"])
    fps0 = next(iter(idx["timelines"].values()))["fps"]
    name, out, job = idx.get("project"), [], job_folder(idx)
    folder = None
    if job:
        best = None
        for f in glob.glob(os.path.join(job, "_analysis", "studio", "**", "qc_report.json"), recursive=True):
            r = jload(f, {}) or {}
            if r.get("project") == name and (best is None or os.path.getmtime(f) > best[0]):
                best = (os.path.getmtime(f), f, r)
        if best:
            folder = os.path.dirname(best[1])
            for x in best[2].get("findings", []):
                if x.get("frame") is None or x.get("timeline") not in known:
                    continue
                out.append({"key": f"gate|{x['check']}|{x['timeline']}|{x['frame']}", "src": "gate", "level": x["sev"],
                            "timeline": x["timeline"], "frame": x["frame"], "tc": x.get("tc"), "title": x["check"],
                            "text": x.get("msg", ""), "fix": x.get("fix", ""), "from": os.path.relpath(best[1], job)})
            sjf, up = os.path.join(folder, "strategist.json"), folder    # beside the gate report, else in a folder above it
            studio = os.path.join(job, "_analysis", "studio")
            while not os.path.isfile(sjf) and os.path.normcase(up) != os.path.normcase(studio) and os.path.dirname(up) != up:
                up = os.path.dirname(up)
                sjf = os.path.join(up, "strategist.json")
            sj = jload(sjf) if os.path.isfile(sjf) else None
            items = sj.get("items", sj.get("notes", [])) if isinstance(sj, dict) else (sj or [])
            for it in items if isinstance(items, list) else []:
                if not isinstance(it, dict):
                    continue
                try:                    # an agent-written file: one odd item is skipped, the rest still show (review 2026-11-25)
                    where = it.get("where") if isinstance(it.get("where"), list) else None
                    tls = expand_timelines(it.get("timelines") or it.get("timeline") or "", known)
                    spots = []
                    if where:
                        for w in where:
                            t2 = expand_timelines([w.get("timeline")], known)
                            fr = w.get("frame", tc_to_frame(w.get("tc"), fps0) if w.get("tc") else (round(w["t"] * fps0) if w.get("t") is not None else None))
                            if t2 and fr is not None:
                                spots.append((t2[0], int(fr)))
                    else:
                        fr = it.get("frame")
                        if fr is None and it.get("t") is not None:
                            fr = round(float(it["t"]) * fps0)
                        if fr is None and it.get("tc"):
                            fr = tc_to_frame(it["tc"], fps0)
                        if tls and fr is not None:
                            spots.append((tls[0], int(fr)))
                    lvl = str(it.get("level") or it.get("severity") or "SHOULD").upper()
                    also = [t for t in tls if t not in [s[0] for s in spots]]
                    for t, fr in spots:
                        out.append({"key": f"strat|{it.get('id')}|{t}|{fr}", "src": "strategist", "level": lvl, "timeline": t, "frame": fr,
                                    "tc": None, "title": str(it.get("id") or "note"), "text": it.get("what") or it.get("text") or "",
                                    "fix": it.get("fix") or "", "evidence": it.get("evidence") or "",
                                    "also": also, "from": os.path.relpath(sjf, job)})
                except (AttributeError, TypeError, ValueError, KeyError):
                    continue
    w, K = fio_watch(), jkey()
    for link, j in (w.get("jobs") or {}).items():
        # this job's share only: the same code exactly AND the same batch (2026-12-04: "code in job" took CR-050's comments
        # for CR-05, and Batch 48's CR-036 for Batch 44's, and the auto-fix sent them as notes into the wrong project)
        if not K.same(name, j.get("job") or ""):
            continue
        for upload, text in (j.get("uploads") or {}).items():
            m = re.search(r"[_ ](?:v\d+_)?h(\d+)(?:\.\w+)?(?: \[V\d+\])?$", upload, re.I)   # "<name> [V2]": an older version (frameio_read.js)
            t = f"H{m.group(1)}" if m and f"H{m.group(1)}" in known else None
            atts = (j.get("attachments") or {}).get(upload) or []
            for c in parse_panel(text):
                fr = tc_to_frame(c["tc"], fps0)
                fe = tc_to_frame(c["tc_end"], fps0) if c.get("tc_end") else None
                files = [{"name": f.get("name"), "url": f.get("url")} for f in atts if f"#{f.get('n')}" == c["n"]]
                out.append({"key": f"fio|{upload}|{c['n']}", "src": "frameio", "level": "NOTE", "timeline": t or known[0],
                            "frame": fr or 0, "tc": c["tc"], "end_frame": fe, "tc_end": c.get("tc_end"), "title": c["by"] or "Frame.io", "text": c["text"],
                            "fix": "", "upload": upload, "link": link, "files": files, "age_h": c.get("age_h"),
                            "approx": "time is on the upload " + upload + "; this version may be trimmed differently"})
    for mk in out:
        if mk.get("tc") is None and mk.get("frame") is not None:
            mk["tc"] = tc(mk["frame"], idx["timelines"][mk["timeline"]]["fps"])
    dec = jload(os.path.join(pdir, "decisions.json"), {}) or {}
    notes = load_notes(pdir)
    by_id = {n.get("id"): n for n in notes}
    for mk in out:
        d = dec.get(mk["key"])
        # a new Frame.io version numbers its comments from #1 again (CR-051, 2026-11-28): a decision made through a note with
        # other words belongs to an older comment that had this key, so this one is still to decide
        if isinstance(d, dict) and d.get("note_id") in by_id and not same_comment(by_id[d["note_id"]], mk):
            d = None
        if not d and mk["src"] == "frameio":   # an older comment now named "<file> [Vn]": its note under the earlier name counts
            n = next((n for n in notes if same_comment(n, mk)), None)
            if n:
                d = {"decision": "send", "note_id": n.get("id"), "reason": "sent under its earlier name"}
        mk["decision"] = d
    return {"markers": out, "folder": folder and os.path.relpath(folder, job), "job": job}


def visible_src(t):
    """Per frame: the A-roll source frame on screen (None where B-roll covers it or there is no A-roll)."""
    fps, N = t["fps"], t["frames"]
    src = [None] * N
    for it in t["items"]:
        if it.get("track_name") == "A-ROLL" and it.get("src") is not None:
            for f in range(max(0, it["a"]), min(N, it["b"])):
                src[f] = int(round((it["src"] + (f - it["a"]) / fps) * fps))
    return src


def state_at(t, rows):
    """Per frame: what a viewer reads besides the A-roll (caption, B-roll, hook, emoji labels)."""
    N = t["frames"]
    st = [dict() for _ in range(N)]
    for it in t["items"]:
        k = (it.get("track_name") or it["track_type"]).upper()
        key = "caption" if "CAPTION" in k else "broll" if "B-ROLL" in k else "hook" if "HOOK" in k else "emoji" if "EMOJI" in k else None
        if key in rows:
            for f in range(max(0, it["a"]), min(N, it["b"])):
                st[f][key] = it.get("label") or ""
    return st


def compare(ia, ib, tl):
    ta, tb = ia["timelines"][tl], ib["timelines"][tl]
    sa, sb = visible_src(ta), visible_src(tb)
    where = {}
    for f, s in enumerate(sb):
        if s is not None:
            where.setdefault(s, []).append(f)
    m, prev = [], -1
    for f, s in enumerate(sa):
        c = where.get(s) or where.get(s + 1 if s is not None else None) or where.get(s - 1 if s is not None else None) if s is not None else None
        if not c:
            m.append(-1 if s is not None else (prev + 1 if 0 <= prev + 1 < tb["frames"] else -1))
        else:
            m.append(min(c, key=lambda x: abs(x - (prev + 1))) if prev >= 0 else c[0])
        prev = m[-1] if m[-1] >= 0 else prev
    rows = ("caption", "broll", "hook", "emoji")
    A, B = state_at(ta, rows), state_at(tb, rows)
    spans = []

    def add(a, b, kind, detail):
        if spans and spans[-1]["kind"] == kind and spans[-1]["detail"] == detail and spans[-1]["b"] == a:
            spans[-1]["b"] = b
        else:
            spans.append({"a": a, "b": b, "kind": kind, "detail": detail})
    for f in range(ta["frames"]):
        g = m[f]
        if sa[f] is not None and g < 0:
            add(f, f + 1, "new", "footage not in the other version")
            continue
        if g < 0:
            continue
        for k in rows:
            x, y = A[f].get(k), B[g].get(k)
            if x != y:
                add(f, f + 1, k, f"{y or '-'} -> {x or '-'}")
    used = set(x for x in m if x >= 0)
    cut, run = [], None
    for g in range(tb["frames"]):
        if sb[g] is not None and g not in used:
            run = [g, g] if run is None else [run[0], g]
        elif run:
            cut.append(run)
            run = None
    if run:
        cut.append(run)
    for g0, g1 in cut:
        if g1 - g0 + 1 < 2:
            continue
        before = max([f for f, x in enumerate(m) if 0 <= x < g0] or [0])
        spans.append({"a": before, "b": before + 1, "kind": "cut", "detail": f"{(g1 - g0 + 1)} f of the other version's footage cut here"})
    return {"map": m, "spans": spans, "frames_b": tb["frames"]}


def wave(pdir, idx, tl):
    t = idx["timelines"][tl]
    mp4 = os.path.join(pdir, t["file"])
    cache = os.path.join(pdir, f"wave_{tl}.json")
    c = jload(cache)
    if c and c.get("mtime") == os.path.getmtime(mp4):
        return c
    with _WAVE_LOCKS.setdefault(cache, threading.Lock()):
        c = jload(cache)                     # another request may have just made it
        if c and c.get("mtime") == os.path.getmtime(mp4):
            return c
        return _make_wave(mp4, cache, t)


_WAVE_LOCKS = globals().get("_WAVE_LOCKS", {})


def _make_wave(mp4, cache, t):
    import numpy as np
    sr = 8000
    try:
        raw = subprocess.run([FFMPEG, "-v", "error", "-i", mp4, "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"], capture_output=True,
                             creationflags=NOWIN, timeout=180).stdout
    except subprocess.TimeoutExpired:
        return {"mtime": 0, "db": [], "error": "the waveform took too long"}       # not cached: tried again next time
    x = np.frombuffer(raw, np.int16).astype(np.float32) / 32768 if raw else np.zeros(0, np.float32)
    fps, N = t["fps"], t["frames"]
    db = []
    for f in range(N):
        a, b = int(f / fps * sr), int((f + 1) / fps * sr)
        seg = x[a:b]
        db.append(int(round(20 * np.log10(np.sqrt((seg ** 2).mean()) + 1e-6))) if len(seg) else -120)
    c = {"mtime": os.path.getmtime(mp4), "db": db}
    tmp = cache + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(c, f)
    os.replace(tmp, cache)
    return c


_SPRITE_LOCKS = globals().get("_SPRITE_LOCKS", {})


def jpeg_size(p):
    """(width, height) from a JPEG's SOF header."""
    with open(p, "rb") as f:
        d = f.read(1 << 16)
    i = 2
    while i + 9 < len(d):
        if d[i] != 0xFF:
            i += 1
            continue
        m = d[i + 1]
        if m in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(d[i + 7:i + 9], "big"), int.from_bytes(d[i + 5:i + 7], "big")
        i += 2 + int.from_bytes(d[i + 2:i + 4], "big")
    return None


def sprite(pdir, idx, tl):
    """A contact sheet of the preview: one 90 px wide frame every `step` seconds, 20 per row. Thumbnail k shows the
    moment k * step. Made once per render (keyed on the MP4's mtime) with ffmpeg."""
    t = idx["timelines"][tl]
    mp4 = os.path.join(pdir, t["file"])
    jpg, mp = os.path.join(pdir, f"sprite_{tl}.jpg"), os.path.join(pdir, f"sprite_{tl}.json")
    mt = os.path.getmtime(mp4)
    meta = jload(mp)
    if meta and meta.get("mtime") == mt and os.path.exists(jpg):
        return meta
    with _SPRITE_LOCKS.setdefault((pdir, tl), threading.Lock()):
        meta = jload(mp)
        if meta and meta.get("mtime") == mt and os.path.exists(jpg):
            return meta
        dur = float(t.get("duration") or t["frames"] / t["fps"])
        step = 0.25 if dur <= 150 else round(dur / 600, 3)
        n, cols = max(1, math.ceil(dur / step)), 20
        rows = math.ceil(n / cols)
        tmp = jpg[:-4] + ".tmp.jpg"
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", mp4, "-vf", f"fps={1 / step:.6f},scale=90:-2,tile={cols}x{rows}",
                        "-frames:v", "1", "-q:v", "5", tmp], check=True, capture_output=True, timeout=180, creationflags=NOWIN)
        w, h = jpeg_size(tmp) or (90 * cols, 160 * rows)
        for i in range(40):
            try:
                os.replace(tmp, jpg)
                break
            except PermissionError:
                time.sleep(0.05)
        meta = {"mtime": mt, "file": os.path.basename(jpg), "cols": cols, "rows": rows, "w": w // cols, "h": h // rows,
                "step": step, "n": n}
        write_json(mp, meta)
        return meta


def prev_info(pdir, name):
    """The previous render that review_render.py kept (previews\\<project>\\prev), for before / after."""
    if name.endswith("/prev"):
        return None
    p = jload(os.path.join(pdir, "prev", "index.json"))
    if not p or not p.get("timelines"):
        return None
    return {"name": name + "/prev", "rendered": p.get("rendered"), "timelines": {k: v.get("rendered") for k, v in p["timelines"].items()}}


def words(idx, tl):
    key = (idx.get("project"), tl, idx.get("rendered"))
    if key in _WORDS:
        return _WORDS[key]
    job = job_folder(idx)
    out = []
    if job:
        cut = jload(os.path.join(job, "_analysis", "cutlist.json"), []) or []
        cw = jload(os.path.join(job, "_analysis", "cut_words.json"), []) or []
        t = idx["timelines"][tl]
        fps = t["fps"]
        ar = [(it["a"], it["b"], it["src"]) for it in t["items"] if it.get("track_name") == "A-ROLL" and it.get("src") is not None]

        def cut2src(x):
            for c in cut:
                a = c["tl_f"] / fps
                if a - 1e-6 <= x < a + (c["f_out"] - c["f_in"]) / fps + 1e-6:
                    return c["src_in"] + (x - a)
            return None
        for w in cw:
            s, e = cut2src(w.get("s", -1)), cut2src(max(w.get("s", -1), w.get("e", -1) - 1e-3))
            if s is None:
                continue
            for a, b, src in ar:
                f0 = a + (s - src) * fps
                if a - 0.5 <= f0 < b:
                    f1 = a + ((e if e is not None else s + 0.2) - src) * fps
                    out.append({"w": w.get("w", ""), "f0": round(f0, 1), "f1": round(max(f0 + 1, min(f1, b)), 1)})
    _capped(_WORDS)
    _WORDS[key] = {"words": out, "job": job}
    return _WORDS[key]


def _capped(d, keep=48):
    """A cache dict trimmed to its newest entries (insertion order) before one more goes in."""
    for k in list(d)[:max(0, len(d) - keep + 1)]:
        d.pop(k, None)


HEARTBEAT = os.path.join(PREVIEWS, "_autofix_heartbeat.json")


def version_of(name):
    m = re.search(r"\bv(\d+)$", name or "")
    return int(m.group(1)) if m else 1


def newest_version(name):
    """True when no other preview project of the same job has a higher v<N>."""
    K = jkey()
    if not K.code(name) or not os.path.isdir(PREVIEWS):
        return True
    return all(version_of(n) <= version_of(name) for n in os.listdir(PREVIEWS) if K.same(n, name) and os.path.isdir(os.path.join(PREVIEWS, n)))


HISTORY_FIELDS = ("id", "timeline", "frame", "tc", "end_tc", "text", "status", "reply", "created", "status_at", "fixed_in", "source", "scope")


def notes_history(name):
    """Every note on this project's job, every version, live and archived (previews\\ and previews\\_archive\\), oldest first:
    the player's History tab (user, 2026-11-27: "show the history of the revisions sent by the user ... so that we can trace
    back what we wanted to change"). Only the job's own batch: codes repeat across batches."""
    code, batch = job_code(name), re.match(r"\s*(Batch\s*\d+)_", name or "", re.I)
    rows = []
    if not code:
        return {"ok": False, "error": "no job code in that project name", "notes": rows}
    for base in (PREVIEWS, os.path.join(PREVIEWS, "_archive")):
        try:
            names = os.listdir(base)
        except OSError:
            continue
        for n in names:
            if n.startswith("_") or job_code(n) != code or (batch and not re.match(r"\s*" + re.escape(batch.group(1)) + r"_", n, re.I)):
                continue
            for x in jload(os.path.join(base, n, "notes.json"), []) or []:
                if isinstance(x, dict):
                    rows.append(dict({k: x.get(k) for k in HISTORY_FIELDS if x.get(k) is not None}, project=n, archived=base != PREVIEWS))
    rows.sort(key=lambda x: str(x.get("created") or ""))
    return {"ok": True, "code": code, "notes": rows}


def autofix_state(name):
    """Auto-send (user, 2026-11-20, improvement 5): notes wait until "Send to Claude" is pressed, so they go in one round;
    with "on" (previews\\<project>\\autofix.json) they still go by themselves review.autofix_debounce_s after the last one,
    as on 2026-11-19 (since 2026-11-27 peeak.'s engine sends them: peeak_engine.auto_send). 'listening' = peeak.'s engine
    beats (it takes every sent note), or the old chat watcher (autofix_watch.py) checked in during the last 20 s."""
    pdir = os.path.join(PREVIEWS, name)
    st = jload(os.path.join(pdir, "autofix.json"), None)
    on = bool(st.get("on")) if isinstance(st, dict) and "on" in st else False
    hb = jload(HEARTBEAT, {}) or {}
    try:
        beat = engine().beat_health()
        engine_on = beat.get("age_s") is not None and not beat.get("stalled")
    except Exception:
        engine_on = False
    return {"on": on, "listening": engine_on or time.time() - float(hb.get("at", 0)) < 20, "busy": hb.get("busy"), "newest": newest_version(name),
            "unattended": os.path.isdir(os.path.join(HOME, ".claude", "scheduled-tasks", "peeak-autofix"))}


# ---------- background jobs: the export from CapCut and the one-click warning fixes ----------
TOOLS = os.path.join(os.path.dirname(HERE), "tools")
# runtime state survives an in-place reload of this file (2026-11-23: updates without restarting peeak.)
RUN, RUN_LOCK, _WFLIST = globals().get("RUN", {}), globals().get("RUN_LOCK", threading.Lock()), globals().get("_WFLIST", {})
NOWIN = 0x08000000 if os.name == "nt" else 0          # no console window when the server runs under pythonw


def py_exe():
    """The Python that runs the tools (review_render.py, warn_fix.py, capcut_export.py). Inside peeak.exe sys.executable
    is the app itself and the app's .venv lacks cv2, so then peeak_paths.python_exe(): env PEEAK_PYTHON, else the global
    Python 3.12, else python on PATH, else None (never peeak.exe: python_missing() says where it looked)."""
    exe = sys.executable
    P = _fresh_paths()
    if P.in_app() or os.sep + ".venv" + os.sep in exe.lower():
        return P.python_exe()
    if exe.lower().endswith("pythonw.exe") and os.path.exists(exe[:-11] + "python.exe"):
        return exe[:-11] + "python.exe"
    return exe


_OPENED = globals().get("_OPENED") or {}


def open_project_page(url, within_s=600):
    """The Frame.io project in the browser after an export, once per 10 minutes (2026-12-04: each finished export opened
    another tab, so a few exports in a row left a row of the same page)."""
    if not url or time.time() - _OPENED.get(url, 0) < within_s:
        return False
    _OPENED[url] = time.time()
    import webbrowser
    webbrowser.open(url)
    return True


def run_tool(argv, timeout=None, job=None):
    """Run a script with this Python; returns (exit code, output text, the RESULT {...} line it printed or None).
    With a job, the output lines are kept in job['log'] as they come (the page shows the last ones)."""
    import peeak_proc                       # in a job of its own: everything it starts stops with it (2026-12-04)
    py = py_exe()
    if not py:                              # never peeak.exe in its place: that started another copy of the app
        msg = _fresh_paths().python_missing()
        if job is not None:
            job["log"] = (job.get("log") or [])[-60:] + [msg[:300]]
        return 127, msg, None
    p = peeak_proc.popen([py, "-I", "-X", "utf8"] + argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", creationflags=NOWIN, cwd=os.path.dirname(HERE))
    peeak_proc.reap(p, grace=20)            # what the tool left running can't hold its output open after it ends
    out, t0 = [], time.time()
    timer = threading.Timer(timeout, lambda: (out.append(f"stopped after {timeout} s"), worker().kill_tree(p))) if timeout else None
    if timer:                               # a silent hang (an encoder stuck) prints nothing, so the loop alone can't see it
        timer.daemon = True
        timer.start()
    try:
        for line in p.stdout:
            line = line.rstrip("\n")
            out.append(line)
            if job is not None:
                job["log"] = (job.get("log") or [])[-60:] + [line[:300]]
            if timeout and time.time() - t0 > timeout:
                worker().kill_tree(p)       # the tool and what it started (ffmpeg, a render): fix #7
                out.append(f"stopped after {timeout} s")
                break
    finally:
        if timer:
            timer.cancel()
    code = p.wait()
    peeak_proc.close(p)
    res = None
    for line in reversed(out):
        if line.startswith("RESULT "):
            try:
                res = json.loads(line[7:])
            except ValueError:
                pass
            break
    return code, "\n".join(out), res


def restart_app(force=False):
    """POST /api/app/restart: (answer, HTTP status). Quits this copy and opens it again."""
    # (2026-11-25, after the self-diagnosis fixes: some parts load only at a start.) Never while something runs, unless
    # forced. The new copy is started by this app, so it sees the real %APPDATA% (a Claude tool starting it would see
    # Claude's private copy).
    with RUN_LOCK:
        busy = [k for k, v in RUN.items() if isinstance(v, dict) and v.get("state") == "running"]
    busy += [w.get("what") for w in (worker().view().get("workers") or [])]
    if busy and not force:
        return {"ok": False, "error": f"wait for the {busy[0]} to finish first"}, 409
    q_ = APP.get("quit")
    if not q_:
        return {"ok": False, "error": "only the peeak. app can restart itself"}, 409
    # this very copy opens again (APP["relaunch"], from peeak_app): never the desktop shortcut, which may point at
    # another copy (2026-12-04: Restart in the source copy opened the installed one), and never a .py through
    # its file association (a console python for peeak.'s whole life). A copy started inside the Claude app's
    # package leaves it again by itself at start (peeak_app.leave_package).
    argv = APP.get("relaunch") or [sys.executable, os.path.join(HERE, "peeak_app.py")]
    # The new copy starts now and waits for this one to end (--after-restart: peeak_app never brings this closing
    # copy forward and quits). Until 2026-12-04 a small Python opened it 5 s later: inside peeak.exe that "Python"
    # was peeak.exe itself, which brought the closing window forward and quit, so Restart never came back.
    try:
        subprocess.Popen(list(argv) + ["--after-restart"], creationflags=0x00000008 | 0x00000200, close_fds=True,
                         cwd=os.path.dirname(argv[0]) if len(argv) == 1 else HERE)
    except OSError as e:                 # nothing stopped yet: peeak. stays open
        return {"ok": False, "error": f"couldn't start peeak. again ({argv[0]}): {e}"}, 500
    if busy:                             # forced: Claude's runs stop with what they started, never left orphaned
        worker().stop_all()
    APP["restarting"] = True             # the app stops reloading the server from here on
    threading.Timer(1.0, q_).start()
    return {"ok": True, "back_in_s": 8}, 200


_CAPCUT = globals().get("_CAPCUT") or {"seen": None}


def capcut_running():
    """Is CapCut open? When Windows can't tell (tasklist failed or timed out), the last answer stands, and with none it counts
    as open, as peeak_engine._capcut_open does: a write while CapCut has the project open can be overwritten or corrupt it
    (friends' bug reports, 2026-12-01: an error meant "closed")."""
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/NH"], capture_output=True, text=True, timeout=20,
                             creationflags=NOWIN).stdout
        _CAPCUT["seen"] = "capcut.exe" in out.lower()
        return _CAPCUT["seen"]
    except Exception:
        return True if _CAPCUT["seen"] is None else _CAPCUT["seen"]


def job_view(j):
    return {k: v for k, v in dict(j).items() if k != "proc"} if j else None   # a copy first: the job thread adds keys


def quote_job(jobs, code, title=None, url=None):
    """The job a quote is for: its Notion page (url), else its name's batch + code (title), else the code while only one batch
    has it (2026-12-04: the first job with the code was quoted, Batch 44's CR-036 for Batch 48's). (job, None) or (None, why)."""
    K = jkey()
    if url:
        j = next((j for j in jobs if j.get("url") == url), None)
        if j:
            return j, None
    hits = [j for j in jobs if K.same_code(j.get("code"), code)]
    if title:
        hits = [j for j in hits if K.same(j.get("title"), title)] or [j for j in hits if not K.batch(j.get("title"))]
    if len({K.batch(j.get("title")) for j in hits}) > 1:
        return None, f"two batches have {code}: say which (its Notion name)"
    return (hits[0], None) if hits else (None, f"no job {code} in the list")


def engine_on(project):
    """The job code when peeak.'s engine is writing this project right now (a build, a revision or a notes round), else None:
    the in-place writers (Edit, ⚡ Fix warnings) wait for it."""
    code = job_code(project)
    e_, K = engine(), jkey()
    # this job: its code AND batch (2026-12-04: a build of Batch 48's CR-036 held off edits to Batch 44's CR-036). A record that
    # doesn't say its batch counts for every batch of the code (peeak_key.match)
    if code and (any(x.get("state") == "working" and K.match(K.label_of(x.get("title"), x.get("code")), project, code)
                     for x in list(e_.builds_view()) + list(e_.revision_view()))
                 or e_.busy_job(code, project)):
        return code
    return None


NOTION_CALLBACK = "/api/notion/mcp/callback"
PROJECT_POSTS = ("/api/engine/overrule", "/api/post", "/api/post/done", "/api/export", "/api/warnfix", "/api/notes/send",
                 "/api/notes", "/api/notes/update", "/api/autofix", "/api/decide")   # the POST routes that act on one project
CAPCUT_WAITS = ("export", "post", "batch")   # each waits for the video you export in CapCut and takes it by its length


def start_job(kind, project, target, **info):
    with RUN_LOCK:
        for k in (CAPCUT_WAITS if kind in CAPCUT_WAITS else (kind,)):   # two waiting at once could take each other's file
            j = RUN.get(k)
            if j and j.get("state") == "running":
                raise RuntimeError(f"the {k} for {j.get('project')} is still running: finish or stop it first")
        j = dict(info, kind=kind, project=project, state="running", stage="starting", log=[], result=None,
                 started=time.strftime("%Y-%m-%d %H:%M:%S"))
        RUN[kind] = j
    def go():
        try:
            target(j)
        except Exception as e:                       # never leave a job "running" forever
            j["result"] = {"ok": False, "error": f"{e.__class__.__name__}: {e}"}
            j["state"] = "failed"
        j["ended"] = time.strftime("%Y-%m-%d %H:%M:%S")
    threading.Thread(target=go, daemon=True).start()
    return j


def export_plans(name, timeline):
    """Where an export of this timeline would go, two ways (from the tool's own dry runs):
    "upload" = the brain's name.files rule ('<Notion name>_H1.mp4'; FULL for a V1 project, then REVISION\\R<n> per round; old v<N> projects REVISION\\v<N>), the naming the
    Frame.io reviewer asked for on CR-059 v4 and the user agreed to on 2026-11-19: the default;
    "yours" = how the user still exported CR-019 v2 on 2026-11-20 at 09:21 ('<CapCut project name>_h1.mp4' in FULL, the
    pattern retired on 2026-11-19). The user picks in the confirm box."""
    tool = os.path.join(TOOLS, "capcut_export.py")
    if not os.path.isfile(tool):
        return {"ok": False, "error": "tools\\capcut_export.py isn't installed yet"}
    code, out, up = run_tool([tool, name, "--timeline", timeline, "--dry-run"], timeout=90)
    if not up or not up.get("ok") or not up.get("path"):
        return up or {"ok": False, "error": f"no plan (exit {code}): {out[-300:]}"}
    # 2026-11-20: the default is the Notion name + _H1 (name.files; the user chose it at 20:52 after first asking for the
    # CapCut name); the CapCut name + _h1 (_body) is the second choice. Both go in the same folder: FULL for a V1 project,
    # then REVISION\R<n> per revision round (one project per job, 2026-11-23); old v<N> projects REVISION\v<N>.
    yours_args = ["--name-style", "project"]
    code, out, yo = run_tool([tool, name, "--timeline", timeline, "--dry-run"] + yours_args, timeout=90)
    opts = {"upload": {"path": up["path"], "args": [], "exists": os.path.exists(up["path"]),
                       "label": "Notion name + _H1 (the upload naming, BETA 0.05 name.files)"}}
    if yo and yo.get("ok") and yo.get("path"):
        opts["yours"] = {"path": yo["path"], "args": yours_args, "exists": os.path.exists(yo["path"]),
                         "label": "CapCut name + _h1"}
    return {"ok": True, "options": opts, "default": "upload"}


def export_job(j):
    tool = os.path.join(TOOLS, "capcut_export.py")
    if not os.path.isfile(tool):
        raise RuntimeError("tools\\capcut_export.py isn't installed yet")
    j["stage"] = "Working out where it goes"
    plans = export_plans(j["project"], j["timeline"])
    opt = (plans.get("options") or {}).get(j.get("style") or plans.get("default") or "yours")
    if not opt:
        raise RuntimeError(plans.get("error") or "no export plan")
    j["dest"] = opt["path"]
    # 2026-11-21: an assisted export (the user's choice: CapCut 9.8 shows no buttons to drive): the user exports in CapCut,
    # and the tool finds the video by its length, checks it, and files it under the confirm box's name
    j["stage"] = f"Export {j['timeline']} in CapCut (any name or folder): peeak. files it when it appears"
    # 1.0.5 (2026-11-21, "fix the export errors"): Stop waiting (a stop file the tool watches), the check against this
    # project's previews (an older copy in CapCut has the same length, so only the picture shows it), and waiting that ends
    # without an export is "stopped", not "failed"
    os.makedirs(os.path.join(HERE, "cache"), exist_ok=True)
    j["stop_file"] = os.path.join(HERE, "cache", f"export_stop_{os.getpid()}_{int(time.time() * 1000)}")
    extra = ["--stop-file", j["stop_file"]]
    pv = os.path.join(PREVIEWS, j["project"])
    if os.path.isdir(pv):
        extra += ["--previews", pv]
    code, out, res = run_tool([tool, j["project"], "--timeline", j["timeline"]] + opt["args"] + (["--replace"] if j.get("replace") else []) + extra,
                              timeout=3600, job=j)
    try:
        os.remove(j["stop_file"])
    except OSError:
        pass
    j["result"] = res or {"ok": False, "error": f"the export ended without a result (exit {code}): {out[-300:]}"}
    r = j["result"]
    j["state"] = "done" if r.get("ok") else "stopped" if (r.get("stopped") or r.get("timed_out")) else "failed"
    if r.get("ok") and r.get("match") and r["match"].get("ok") is False:
        j["stage"] = "Filed, but it looks different from peeak.'s preview in places: have a look"


def post_job(j):
    """Approve & post, Manual upload (ENGINE_PLAN.md section 4): export each hook that goes up (the assisted export: the
    user presses Export in CapCut, hook after hook; each one is filed as <Notion name>_H<n>.mp4 as it appears), then open
    the export folder and the editor's Frame.io project, so the files can be dragged in. peeak. posts nothing itself and
    never touches Notion: after "Uploaded", the page shows the Status reminder."""
    tool = os.path.join(TOOLS, "capcut_export.py")
    if not os.path.isfile(tool):
        raise RuntimeError("tools\\capcut_export.py isn't installed yet")
    tls, t0, j["filed"] = j["timelines"], time.time() - 5, {}
    os.makedirs(os.path.join(HERE, "cache"), exist_ok=True)
    pv = os.path.join(PREVIEWS, j["project"])
    for i, tl in enumerate(tls):
        plans = export_plans(j["project"], tl)
        opt = (plans.get("options") or {}).get("upload")
        if not opt:
            raise RuntimeError(plans.get("error") or f"no export plan for {tl}")
        dest = opt["path"]
        j["folder"] = os.path.dirname(dest)
        if os.path.exists(dest) and os.path.getmtime(dest) >= t0:      # filed while waiting for an earlier hook
            j["filed"][tl] = dest
            continue
        j["stage"] = (f"In CapCut, export {', '.join(t for t in tls if t not in j['filed'])} one after another (Ctrl+M, any name or "
                      f"folder): peeak. names and files each one · {len(j['filed'])} of {len(tls)} filed")
        j["stop_file"] = os.path.join(HERE, "cache", f"post_stop_{os.getpid()}_{int(time.time() * 1000)}")
        extra = ["--stop-file", j["stop_file"], "--replace"] + (["--previews", pv] if os.path.isdir(pv) else [])
        code, out, res = run_tool([tool, j["project"], "--timeline", tl] + extra, timeout=3600, job=j)
        try:
            os.remove(j["stop_file"])
        except OSError:
            pass
        res = res or {"ok": False, "error": f"the export ended without a result (exit {code}): {out[-300:]}"}
        if not res.get("ok"):
            j["result"] = res
            j["state"] = "stopped" if (res.get("stopped") or res.get("timed_out")) else "failed"
            return
        j["filed"][tl] = res.get("path") or dest
    j["result"] = {"ok": True, "filed": j["filed"], "folder": j.get("folder")}
    try:
        if j.get("folder"):
            os.startfile(j["folder"])
        open_project_page(engine().settings().get("frameio_project_url"))
    except Exception:
        pass
    j["stage"] = "All filed: drag them into Frame.io (the folder and your project are open), then press Uploaded"
    j["state"] = "done"


# "Ready to review" moved to peeak_record.py (one record per job, 2026-11-23).

# ---------- Batch export (user, 2026-11-23: "Batch export first"; bulk uploads before December) ----------
# Several approved jobs in one go: peeak. walks through them one at a time (CapCut opens one project at a time, and the
# assisted export tells hooks apart by length only inside one project), files every hook as <Notion name>_H<n>.mp4, then
# the Frame.io project opens once. A video exported early for the next job is still taken (the tool's 15-minute grace).
# Nothing is uploaded and Notion isn't touched: "Uploaded" per job (or all) marks the posted date, as Approve & post does.

def batch_candidates():
    """Projects ready to post: the newest peeak. project of each job that's being worked on or in revision (not yet In Review),
    plus engine builds and fixed revisions not posted yet. Every one posts every hook: the full hook set goes with every
    upload, revisions included (BETA 0.05 PR-ENGINE-01 step 7; user 2026-11-27, the team default)."""
    projs = {}
    if os.path.isdir(PREVIEWS):
        for n in os.listdir(PREVIEWS):
            pdir = os.path.join(PREVIEWS, n)
            if not os.path.exists(os.path.join(pdir, "index.json")):
                continue
            code = job_code(n)
            if not code:
                continue
            try:
                idx = load_index(pdir)
            except Exception:
                continue
            hooks = [t for t in (idx.get("order") or list(idx["timelines"])) if re.match(r"(?i)^H\d+$", t)]
            lk = jkey().label(n)              # one entry per job (batch + code), never per code
            if hooks and (lk not in projs or (idx.get("rendered") or "") > (projs[lk]["rendered"] or "")):
                projs[lk] = {"project": n, "code": code, "rendered": idx.get("rendered"), "hooks": hooks}
    # one entry per JOB (batch + code, peeak_key), never per code: two batches of one code are two jobs (2026-12-04)
    K, want, why = jkey(), {}, {}

    def jk(code, title):
        return K.label(title) if K.same_code(title, code) else (f"|{K.code(code)}" if K.code(code) else "")
    try:
        for j in (start_screen().jobs().get("jobs") or []):
            if j.get("code") and j.get("kind") in ("doing", "revision"):
                t = j.get("title") or j.get("name") or j["code"]
                want[jk(j["code"], t)] = (j["code"], t)
                why[jk(j["code"], t)] = "in revision" if j.get("kind") == "revision" else "being worked on"
    except Exception:
        pass
    try:
        eng = engine()
        for r in eng.revision_view():
            if r.get("state") == "done" and not r.get("posted") and r.get("code"):
                k = jk(r["code"], r.get("title") or r["code"])
                want.setdefault(k, (r["code"], r.get("title") or r["code"]))
                why[k] = "revision fixed by peeak."
        for b in eng.builds_view():
            if b.get("state") == "done" and b.get("code"):
                k = jk(b["code"], b.get("title") or b["code"])
                want.setdefault(k, (b["code"], b.get("title") or b["code"]))
                why.setdefault(k, "built by peeak.")
        posted = {jk(e.get("code"), e.get("title")) for e in (eng.history().get("jobs") or {}).values() if e.get("posted")}
    except Exception:
        posted = set()
    want.pop("", None)
    out = []
    for k, (code, title) in want.items():
        hit = K.pick([x["project"] for x in projs.values()], code, title)      # this job's own batch, never the other's
        p = max((projs[K.label(n)] for n in hit), key=lambda x: x["rendered"] or "", default=None)
        if not p:
            continue
        out.append(dict(p, title=title, why=why.get(k, ""), go=list(p["hooks"]), subset=False, posted_before=k in posted))
    out.sort(key=lambda c: c["rendered"] or "")
    return out


def _file_hooks(j, item):
    """One job of a batch: wait for each of its hooks in CapCut and file it. Fills item["filed"]; returns the tool's
    last result (ok / stopped / failed)."""
    tool = os.path.join(TOOLS, "capcut_export.py")
    tls, t0 = item["timelines"], time.time() - 5
    item.setdefault("filed", {})
    pv = os.path.join(PREVIEWS, item["project"])
    for tl in tls:
        plans = export_plans(item["project"], tl)
        opt = (plans.get("options") or {}).get("upload")
        if not opt:
            return {"ok": False, "error": plans.get("error") or f"no export plan for {tl}"}
        dest = opt["path"]
        item["folder"] = os.path.dirname(dest)
        if os.path.exists(dest) and os.path.getmtime(dest) >= t0:      # filed while waiting for an earlier hook
            item["filed"][tl] = dest
            continue
        left = [t for t in tls if t not in item["filed"]]
        j["stage"] = (f"Job {j['at'] + 1} of {len(j['items'])} · {item['code']}: in CapCut open {item['project']} and export "
                      f"{', '.join(left)} one after another (Ctrl+M, any name or folder) · {len(item['filed'])} of {len(tls)} filed")
        j["stop_file"] = os.path.join(HERE, "cache", f"batch_stop_{os.getpid()}_{int(time.time() * 1000)}")
        extra = ["--stop-file", j["stop_file"], "--replace"] +(["--previews", pv] if os.path.isdir(pv) else [])
        code, out, res = run_tool([tool, item["project"], "--timeline", tl] + extra, timeout=3600, job=j)
        try:
            os.remove(j["stop_file"])
        except OSError:
            pass
        res = res or {"ok": False, "error": f"the export ended without a result (exit {code}): {out[-300:]}"}
        for a in res.get("also_filed") or []:
            if a.get("timeline") in tls:
                item["filed"][a["timeline"]] = a.get("path")
        if not res.get("ok"):
            return res
        item["filed"][tl] = res.get("path") or dest
    return {"ok": True}


def batch_job(j):
    tool = os.path.join(TOOLS, "capcut_export.py")
    if not os.path.isfile(tool):
        raise RuntimeError("tools\\capcut_export.py isn't installed yet")
    os.makedirs(os.path.join(HERE, "cache"), exist_ok=True)
    for i, item in enumerate(j["items"]):
        if j.get("stop_all"):
            item["state"] = "skipped"
            continue
        j["at"], item["state"], item["started"] = i, "running", time.strftime("%H:%M:%S")
        res = _file_hooks(j, item)
        item["ended"] = time.strftime("%H:%M:%S")
        if res.get("ok"):
            item["state"] = "done"
        elif j.get("stop_all"):
            item["state"] = "skipped" if not item.get("filed") else "part"
        elif res.get("stopped") or res.get("timed_out"):
            item["state"] = "skipped" if not item.get("filed") else "part"      # Skip this job: on to the next one
            item["error"] = res.get("error")
        else:
            item["state"], item["error"] = "failed", res.get("error")
    done = [it for it in j["items"] if it.get("filed")]
    j["result"] = {"ok": bool(done), "jobs": len(done), "hooks": sum(len(it["filed"]) for it in done)}
    # 2026-12-14 (user: "remove the frame.io project ... the automatic posting into frame.io"): no Frame.io page is opened
    j["stage"] = (f"{j['result']['hooks']} video{'s' if j['result']['hooks'] != 1 else ''} from {len(done)} job{'s' if len(done) != 1 else ''} filed: "
                  "open each folder, drag it into that job's Frame.io folder, then press Uploaded") if done else "Nothing was filed"
    j["state"] = "done" if done else "stopped"


def warnfix_job(j):
    tool = os.path.join(TOOLS, "warn_fix.py")
    if not os.path.isfile(tool):
        raise RuntimeError("tools\\warn_fix.py isn't installed yet")
    if capcut_running():
        raise RuntimeError("CapCut is open: save and close it, then press Fix again")
    keys = j["keys"]
    # one project per job (user, 2026-11-23: "only make v1 ... apply the changes to v1 only"): in place when the tool can
    in_place = "--in-place" in open(tool, encoding="utf-8", errors="replace").read()
    j["stage"] = f"Fixing {'every fixable warning' if keys == 'all' else str(len(keys)) + ' warning' + ('s' if len(keys) > 1 else '')}" + (" in this version" if in_place else " in a new version")
    code, out, res = run_tool([tool, j["project"], "--fix", "all" if keys == "all" else ",".join(keys), "--write"] + (["--in-place"] if in_place else []), timeout=3600, job=j)
    j["result"] = res or {"ok": False, "error": f"the fix ended without a result (exit {code}): {out[-300:]}"}
    if not j["result"].get("ok") or not (j["result"].get("project") or in_place):
        j["state"] = "failed"
        return
    new = j["result"].get("project") or j["project"]
    j["stage"] = f"Rendering the previews of {new} (unchanged frames are reused)"
    code, out, _ = run_tool([os.path.join(HERE, "review_render.py"), new], timeout=7200, job=j)
    j["result"]["previews"] = "ok" if code == 0 else f"the previews failed (exit {code})"
    j["state"] = "done" if code == 0 else "failed"
    _WFLIST.clear()


def edit_plan(body):
    """peeak.'s own editing (peeak_editops.py): the project, the merged edits and quick_fix.py's arguments for a request."""
    pdir = safe_project(body.get("project"))
    idx = load_index(pdir)
    tl = body.get("timeline")
    if tl not in idx["timelines"]:
        raise ValueError("no such timeline")
    eo = _fresh("peeak_editops")
    ops = eo.merge(body.get("ops"))
    if not ops:
        raise ValueError("no edits to make")
    every = body.get("every", True) is not False
    return os.path.basename(pdir), ops, eo.fix_args(ops, tl, list(idx["timelines"]), every), [eo.describe(o) for o in ops]


def edit_preview(body):
    """quick_fix.py's dry run: every field the edits would change, nothing written."""
    name, ops, args, lines = edit_plan(body)
    tool = os.path.join(TOOLS, "quick_fix.py")
    if not os.path.isfile(tool):
        return {"ok": False, "error": "tools\\quick_fix.py isn't installed"}
    code, out, _ = run_tool([tool, name] + args, timeout=180)
    return {"ok": code == 0, "lines": lines, "out": out[-6000:], "error": None if code == 0 else (out.strip().splitlines() or ["the dry run failed"])[-1][:300]}


def edit_job(j):
    """Apply: quick_fix.py --write on V1 in place (its snapshot, lock and read-back check), then fresh previews."""
    tool = os.path.join(TOOLS, "quick_fix.py")
    if capcut_running():
        raise RuntimeError("CapCut is open: save and close it, then press Apply again")
    j["stage"] = "Writing the edits into V1 (quick_fix, in place)"
    code, out, _ = run_tool([tool, j["project"]] + j["args"] + ["--write"], timeout=900, job=j)
    if code != 0:
        j["result"] = {"ok": False, "error": (out.strip().splitlines() or ["quick_fix stopped"])[-1][:300]}
        j["state"] = "failed"
        return
    j["written"] = True                   # V1 has the edit now: the page must never offer the same trims again
    j["stage"] = f"Rendering the previews of {j['project']} (unchanged frames are reused)"
    code, out, _ = run_tool([os.path.join(HERE, "review_render.py"), j["project"]], timeout=7200, job=j)
    j["result"] = {"ok": code == 0, "edits": j.get("lines"), "previews": "ok" if code == 0 else f"the previews failed (exit {code})"}
    j["state"] = "done" if code == 0 else "failed"
    try:
        _fresh("peeak_memory").record(job_code(j["project"]), "edit", "Edited in peeak.'s timeline (V1, in place): " + "; ".join(j.get("lines") or []))
    except Exception:
        pass


def libadd_plan(body):
    """The media bin's Add here: (project, the job's start_job fields). The clip covers the A-roll clip at the playhead on the
    B-roll track, in this timeline and (every) each other one with the same moment and a free B-roll track there."""
    pdir = safe_project(body.get("project"))
    name, idx = os.path.basename(pdir), load_index(pdir)
    tl = body.get("timeline")
    if tl not in idx["timelines"]:
        raise ValueError("no such timeline")
    lib = library()
    row = lib.find(str(body.get("ref") or ""))
    if not row:
        raise ValueError("that clip isn't in the media bin any more: search again")
    why = lib.refused(row, engine().is_ai_code(job_code(name), project=name))
    if why:
        raise ValueError(why)
    try:
        n = int(body.get("aroll"))
    except (TypeError, ValueError):
        raise ValueError("put the playhead on an A-roll clip first") from None
    targets, skipped, track = lib.add_targets(idx, tl, n, body.get("every", True) is not False)
    if not targets:
        raise ValueError(f"{tl} has no A-roll clip {n}")
    path = None if row["src"] == "pics" else media().resolve(row["ref"])
    if row["src"] != "pics" and not path:
        raise ValueError(f"{row['name']} isn't reachable (is the drive plugged in?)")
    return name, {"row": {k: row.get(k) for k in ("ref", "src", "name", "pid", "noteline")}, "path": path, "job": job_folder(idx),
                  "timelines": targets, "skipped": skipped, "track": track, "aroll": n,
                  "pdir": idx.get("project_dir") or name}     # the very project these previews were made from


def libadd_job(j):
    """Add here (roadmap 2c), by BETA 0.05's fast lane (PR-STUDIO-04 steps 4-5): a Pics.io clip is fetched into the job
    first (tools\\picsio_get.py into <job>\\B-roll\\pics on PHAT BOI, which records it for broll_recent.py), then
    quick_fix.py --add --write puts it into V1 in place (its snapshot, lock and read-back check), then the gate
    (qc_project.py) and the changed timelines' previews run at the same time. Never while CapCut is open."""
    if capcut_running():
        raise RuntimeError("CapCut is open: save and close it, then press Add here again")
    row, path = j["row"], j["path"]
    if not path:
        if not j["job"]:
            raise RuntimeError("the job folder wasn't found, so the Pics.io clip has nowhere to go")
        j["stage"] = f"Getting {row['name']} from Pics.io into the job"
        if not os.path.isfile(os.path.join(TOOLS, "picsio_get.py")):
            raise RuntimeError("this kit has no tools\\picsio_get.py, so Pics.io clips can't be fetched here yet: use a clip "
                               "from your media folders instead")
        code, out, _ = run_tool([os.path.join(TOOLS, "picsio_get.py"), row["pid"], os.path.join(j["job"], "B-roll", "pics")], timeout=900, job=j)
        line = next((x for x in reversed(out.splitlines()) if x.startswith("FILE ")), "")
        path = os.path.normpath(line[5:].strip()) if line else ""
        if code != 0 or not os.path.isfile(path):
            raise RuntimeError("Pics.io: " + (out.strip().splitlines() or ["picsio_get.py stopped"])[-1][:300])
    if capcut_running():
        raise RuntimeError("CapCut is open: save and close it, then press Add here again")
    tls = ",".join(j["timelines"])
    j["stage"] = f"Adding {os.path.basename(path)} on {j['track']} in {tls} (quick_fix, V1 in place)"
    spec = f"{tls}:{j['track']}:start=@A-ROLL:{j['aroll']}:end=@A-ROLL:{j['aroll']}={path}"
    code, out, _ = run_tool([os.path.join(TOOLS, "quick_fix.py"), j["pdir"], "--add", spec, "--write"], timeout=900, job=j)
    if code != 0:
        j["result"] = {"ok": False, "project": j["project"], "error": (out.strip().splitlines() or ["quick_fix stopped"])[-1][:300]}
        j["state"] = "failed"
        return
    j["written"] = True                   # V1 has the clip now: the page must never add it again on a retry
    j["stage"] = f"The gate and the previews of {tls}"
    gate = {}

    def run_gate():
        if not j["job"]:
            gate["line"] = "not run: no job folder"
            return
        gc, gout, _ = run_tool([os.path.join(TOOLS, "qc_project.py"), j["job"], j["pdir"]], timeout=1800)
        gate.update(ok=gc == 0, line=next((x.strip() for x in gout.splitlines() if re.search(r": (PASS|FAIL)\b.*\d+ FAIL", x)), f"exit {gc}"))

    th = threading.Thread(target=run_gate, daemon=True)
    th.start()
    code, out, _ = run_tool([os.path.join(HERE, "review_render.py"), j["pdir"], "--timeline", tls], timeout=7200, job=j)
    th.join(1800)
    j["result"] = {"ok": code == 0, "project": j["project"], "added": f"{os.path.basename(path)} on {j['track']}, over A-ROLL {j['aroll']}",
                   "timelines": j["timelines"], "skipped": j["skipped"], "gate": gate.get("line", "still running"), "gate_ok": gate.get("ok"),
                   "previews": "ok" if code == 0 else f"the previews failed (exit {code})"}
    j["state"] = "done" if code == 0 else "failed"
    try:
        _fresh("peeak_memory").record(job_code(j["project"]), "edit", f"Media bin, Add here (V1, in place): {j['result']['added']} in {tls}; gate {j['result']['gate']}")
    except Exception:
        pass


def warnfix_list(name):
    """warn_fix.py --list for a project, cached until its gate report or its timeline files change."""
    tool = os.path.join(TOOLS, "warn_fix.py")
    if not os.path.isfile(tool):
        return {"ok": False, "items": [], "error": "tools\\warn_fix.py isn't installed yet"}
    pdir = safe_project(name)
    idx = load_index(pdir)
    job, stamp = job_folder(idx), []
    if job:
        stamp += [os.path.getmtime(f) for f in glob.glob(os.path.join(job, "_analysis", "studio", "**", "qc_report.json"), recursive=True)]
    stamp += [os.path.getmtime(f) for f in glob.glob(os.path.join(idx.get("project_dir") or "-", "Timelines", "*", "draft_*.json"))]
    key = (name, max(stamp) if stamp else 0)
    if key not in _WFLIST:
        code, out, res = run_tool([tool, name, "--list"], timeout=300)
        _capped(_WFLIST)
        _WFLIST[key] = res or {"ok": False, "items": [], "error": f"warn_fix.py --list gave no result (exit {code}): {out[-300:]}"}
    return _WFLIST[key]


REF_EXT = (".mp4", ".m4v", ".mov", ".webm")
REF_TYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm"}


def references(idx):
    """The job's reference / INSPO videos: INSPO* or reference* files in the job folder, any video in its REFERENCE,
    _reference or INSPO subfolder, or in PEEAK\\references\\<job code>. Only these files are ever served."""
    job, code, cands = job_folder(idx), job_code(idx.get("project")), []
    if job and os.path.isdir(job):
        for f in sorted(os.listdir(job)):
            p = os.path.join(job, f)
            if os.path.isfile(p) and f.lower().endswith(REF_EXT) and re.search(r"inspo|reference|(?<![a-z])ref(?![a-z])", f, re.I):
                cands.append(p)
        for sub in ("REFERENCE", "_reference", "INSPO"):
            d = os.path.join(job, sub)
            if os.path.isdir(d):
                cands += [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.lower().endswith(REF_EXT)]
    if code and os.path.isdir(os.path.join(HERE, "references", code)):
        d = os.path.join(HERE, "references", code)
        cands += [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.lower().endswith(REF_EXT)]
    return [{"id": i, "name": os.path.basename(p), "path": p, "size": os.path.getsize(p)} for i, p in enumerate(dict.fromkeys(cands))]


def context(idx, timeline, frame):
    """Everything on every track of this timeline at this frame, plus the master-source time of the main picture."""
    t = idx["timelines"][timeline]
    fps = t["fps"]
    out = []
    for it in t["items"]:
        if it["a"] <= frame < it["b"]:
            c = {k: it[k] for k in ("track", "track_type", "track_name", "kind", "label", "a", "b")}
            if it.get("src") is not None and it["kind"] in ("videos", "audios"):
                c["source_time"] = round(it["src"] + (frame - it["a"]) / fps, 3)
            out.append(c)
    return out


# ---------- debug mode (2026-11-19): what the server did, for the page's 🐞 panel ----------
DEBUG_DIR = os.path.join(HERE, "debug")
REPORTS = os.path.join(DEBUG_DIR, "reports")
STARTED = globals().get("STARTED", time.time())
SERVER_FILE = os.path.abspath(__file__)
SERVER_MTIME = os.path.getmtime(SERVER_FILE)
REQS = globals().get("REQS") or collections.deque(maxlen=400)      # the last requests: time, method, path, answer code, ms, bytes
ERRS = globals().get("ERRS") or collections.deque(maxlen=60)       # handled errors, with their tracebacks
STATS = globals().get("STATS", {"requests": 0, "errors": 0, "bytes": 0})
STATS_LOCK = globals().get("STATS_LOCK", threading.Lock())
OPT = {"port": 8765, "verbose": False}
GONE = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)   # the browser dropped the request (a seek, a reload)
_BM = {}


def stamp_ms():
    t = time.time()
    return time.strftime("%H:%M:%S", time.localtime(t)) + f".{int((t % 1) * 1000):03d}"


def brain_mode():
    """brain.mode from the brain's L1 (normal / debug), read again whenever the brain file changes."""
    p = brain_path()
    if not p:
        return None
    try:
        mt = os.path.getmtime(p)
        if _BM.get("mt") != mt:
            m = re.search(r"^brain\.mode\s*=\s*(\w+)", open(p, encoding="utf-8").read(), re.M)
            _BM.update(mt=mt, mode=m.group(1) if m else None)
    except OSError:
        return _BM.get("mode")
    return _BM.get("mode")


def note_request(h, method):
    if method == "GET" and h.path.startswith(("/api/debug", "/api/build")):   # the debug panel's own polling stays out
        return
    code, ms = h._code or 0, round((time.perf_counter() - h._t0) * 1000, 1)
    with STATS_LOCK:
        STATS["requests"] += 1
        STATS["bytes"] += h._bytes
    e = {"at": stamp_ms(), "m": method, "path": unquote(h.path)[:220], "code": code, "ms": ms, "bytes": h._bytes}
    REQS.append(e)
    if OPT["verbose"]:
        print(f"{e['at']} {method} {e['path']} -> {code} {ms} ms", flush=True)


def record_error(h, e):
    """Keep a handled error with its traceback for the debug panel (and say it on the console)."""
    if isinstance(e, GONE):
        return
    with STATS_LOCK:
        STATS["errors"] += 1
    ERRS.append({"at": stamp_ms(), "path": unquote(getattr(h, "path", ""))[:220], "error": f"{e.__class__.__name__}: {str(e)[:300]}",
                 "trace": traceback.format_exc()[-2000:]})
    print(f"[review_server] {getattr(h, 'command', '')} {getattr(h, 'path', '')}: {e.__class__.__name__}: {e}", file=sys.stderr, flush=True)


_PAGE_CODE = {"key": None, "bytes": b""}


def page_files():
    """The page's code modules (web\\js\\NN-<area>.js, 2026-11-23), in the order they run; web\\app.js if there are none."""
    d = os.path.join(WEB, "js")
    mods = sorted(f for f in os.listdir(d) if f.endswith(".js")) if os.path.isdir(d) else []
    return [os.path.join(d, f) for f in mods] or [os.path.join(WEB, "app.js")]


def page_code():
    """The modules joined into ONE script, exactly as they were written as one file: a page that runs as one script can't
    call a function from a later file before that file has loaded (the reason the code isn't loaded as separate scripts).
    Joined again only when a module changes."""
    files = page_files()
    key = tuple((f, os.path.getmtime(f), os.path.getsize(f)) for f in files)
    if _PAGE_CODE["key"] != key:
        parts = [open(f, encoding="utf-8", newline="").read() for f in files]
        nl = "\r\n" if parts and "\r\n" in parts[0][:5000] else "\n"
        _PAGE_CODE.update(key=key, bytes=nl.join(parts).encode("utf-8"))
    return _PAGE_CODE["bytes"]


def notes_progress(project, ids=None):
    """(fixed, total) for a fix round: its notes (by id, or a Frame.io round's engine_round notes) that are fixed, counted
    from notes.json, where each note is marked the moment it's fixed. The exact share of finished work, never a clock
    guess (the user's rule: no false percentages). (0, 0) when there's nothing to count."""
    if not project:
        return 0, 0
    try:
        ns = [n for n in load_notes(os.path.join(PREVIEWS, project)) if isinstance(n, dict) and not n.get("praise")]
    except Exception:
        return 0, 0
    mine = [n for n in ns if (n.get("id") in ids) if ids is not None] if ids is not None else [n for n in ns if n.get("engine_round")]
    fixed = sum(1 for n in mine if n.get("status") == "done" or str((n.get("progress") or {}).get("text") or "").lower().startswith("fixed"))
    return fixed, len(mine)


def _counted(item, fixed, total):
    if total:
        item.update(step=fixed, of=total, progress=fixed / total, done_steps=True,     # step = notes finished (like a build's)
                    unit="notes fixed" if total != 1 else "note fixed")
    return item


def cooking_payload():
    """The work running now, for the pot in the corner and the Control panel (peeak_cooking.py + the engine + the job
    record + time left). Moved out of the /api/cooking route unchanged (2026-11-23)."""
    with RUN_LOCK:
        run = {k: dict(v) for k, v in RUN.items() if isinstance(v, dict)}
    pcm = _fresh("peeak_cooking")
    pcm.TOUCH = _CK_TOUCH
    ck = pcm.cooking(PREVIEWS, run, os.path.join(HERE, "requests"), version_of, job_code)
    try:                               # the engine's revision rounds: waiting (7 quiet minutes), fixing, fixed
        for r in engine().revision_view():
            if not r.get("engine") or r.get("state") not in ("waiting", "ready", "working", "done", "failed"):
                continue
            st = r["state"]
            left = r.get("wait_left_s") or 0
            text = (f"Waiting for the comments to settle · {left // 60}:{left % 60:02d} left" if st == "waiting"
                    else "Ready: starts when CapCut is closed" if st == "ready" else r.get("step") or "")
            item = {"id": f"engine|{r['key']}|{r.get('since')}", "kind": "fix", "code": r.get("code"),
                    "title": r.get("title") or r.get("code"), "project": None, "step": None, "of": None,
                    "text": text, "progress": None, "done": st in ("done", "failed"),
                    "failed": st == "failed", "started": r.get("since"), "wait_left_s": left if st == "waiting" else None}
            if st == "working":
                _counted(item, *notes_progress(engine()._round_project(r, None)))
            ck.setdefault("items", []).append(item)
    except Exception:
        pass
    try:                               # the engine's background builds: the full Notion name, the studio's exact step
        pc, eng, K = _fresh("peeak_cooking"), engine(), jkey()
        # what's on the stove already, by job (batch + code): Batch 48's CR-036 cooking doesn't hide Batch 44's (2026-12-04)
        have = [K.label_of(i.get("project") if K.code(i.get("project")) else i.get("title"), i.get("code"))
                for i in ck.get("items") or [] if i.get("code")]
        cooking_now = lambda title, code: any(K.match(h, title, code) for h in have)
        for r in eng.notes_view():     # the user's own sent notes, fixed by the engine
            if r.get("state") == "working" and not cooking_now(r.get("project"), r.get("code")):
                ck.setdefault("items", []).append(_counted({"id": f"notes|{r['key']}", "kind": "fix", "code": r["code"], "title": f"Your notes · {r.get('project')}",
                                                   "project": r.get("project"), "step": None, "of": None, "progress": None,
                                                   "text": r.get("step") or "Fixing your notes", "done": False, "failed": False,
                                                   "started": r.get("started_t"), "live": r.get("step")},
                                                   *notes_progress(r.get("project"), set(r.get("ids") or []))))
        for p in eng.preps_view():     # prep on arrival: downloading and prepping a new job before its Start
            if p.get("state") == "working" and not cooking_now(p.get("title"), p.get("code")):
                ck.setdefault("items", []).append({"id": f"prep|{p.get('key') or p['code']}|{p.get('started')}", "kind": "prep", "code": p["code"],
                                                   "title": f"Prep · {p.get('title') or p['code']}", "project": None, "step": None,
                                                   "of": None, "progress": None, "text": p.get("step") or "Downloading the footage",
                                                   "done": False, "failed": False, "started": p.get("started_t"), "live": p.get("step")})
        for b in eng.builds_view():
            queued = b.get("state") == "queued" and b.get("manual")    # started in peeak., waiting for a free worker
            if (b.get("state") not in ("working", "done", "failed") and not queued) or cooking_now(b.get("title"), b.get("code")):
                continue
            ss = pc.build_steps(b["code"], b.get("title")) if b.get("state") == "working" else None   # exact, from the step files
            ck.setdefault("items", []).append(dict({"id": f"build|{b['key']}|{b.get('queued_at')}", "kind": "build", "code": b.get("code"),
                                               "title": b.get("title") or b.get("code"), "project": b.get("project"),
                                               "text": (ss["current"] if ss else b.get("step")) or "",
                                               "done": b.get("state") in ("done", "failed"), "failed": b.get("state") == "failed",
                                               "started": b.get("started_t"), "hold": bool(queued),
                                               "live": b.get("step") if b.get("state") == "working" else None}, **pc.steps_fields(ss)))
    except Exception:
        pass
    try:                               # the same job record as the tabs decides when a build or fix is done
        rec = _fresh("peeak_record")
        rec.cooking_view(ck.get("items") or [], rec.context(start_screen(), engine(), pcm, PREVIEWS, os.path.join(HERE, "notifications.json")))
    except Exception as e:
        ck["record_error"] = f"{e.__class__.__name__}: {e}"
    try:
        add_eta(ck.get("items") or [])     # about how long each running thing has left (an estimate)
    except Exception:
        pass
    return ck


def build_info():
    def mt(p):
        try:
            return os.path.getmtime(p)
        except OSError:
            return None
    now = mt(SERVER_FILE)
    return {"page": max(mt(f) or 0 for f in [os.path.join(WEB, "index.html"), os.path.join(WEB, "app.css")] + page_files()), "server_file": now, "server_loaded": SERVER_MTIME,
            "started": STARTED, "restart_needed": bool(now and now > SERVER_MTIME + 1), "version": app_version(),
            "app": APP.get("info"), "pid": os.getpid(), "port": OPT["port"], "home": HERE,
            "profile": os.environ.get("PEEAK_PROFILE") or ""}   # which copy answers: peeak_app.same_home, check.py


def marker_note(pdir, key, mk, reason="", at=None, auto=False):
    """The note a review marker becomes when it is sent (Send to editor, the Frame.io tab's "Add to my notes", or the
    Frame.io auto-fix). A Frame.io comment on a range keeps its range."""
    idx = load_index(pdir)
    tl = mk.get("timeline") if mk.get("timeline") in idx["timelines"] else next(iter(idx["timelines"]))
    fps = idx["timelines"][tl]["fps"]
    fr = int(mk.get("frame") or 0)
    at = at or time.strftime("%Y-%m-%d %H:%M:%S")
    label = {"gate": "Machine check", "strategist": "Strategist", "frameio": "Frame.io"}.get(mk.get("src"), "Review")
    if auto:   # the Frame.io auto-fix (user, 2026-11-20: "analyze, study, and understand the comment to the bit, then work on it then do a QA")
        v = re.search(r"(?i)(?<![a-z0-9])v(\d+)(?!\d)", mk.get("upload") or "")
        text = (f"[Frame.io auto-fix · {mk.get('title') or 'reviewer'} on v{v.group(1) if v else 1}] {mk.get('text', '')}\n"
                "Study this comment and the frame until it's fully clear what the reviewer wants, then fix it in this same "
                "project in place (one project per job, no new version), run QA, and reply here with what changed.")
    else:
        text = f"[{label} {mk.get('level', '')} {mk.get('title', '')}] {mk.get('text', '')}".strip()
        if mk.get("fix"):
            text += f"\nFix: {mk['fix']}"
    if mk.get("files"):
        text += "\nAttached in Frame.io: " + ", ".join(str(f.get("name") or "a file") for f in mk["files"])
    if reason:
        text += f"\nUser: {reason}"
    n = {"id": uuid.uuid4().hex[:8], "timeline": tl, "frame": fr, "tc": tc(fr, fps), "text": text,
         "scope": "all", "status": "open", "reply": "", "created": at, "source": key,
         "render": idx["timelines"][tl].get("rendered"), "context": context(idx, tl, fr)}
    ef = mk.get("end_frame")
    if isinstance(ef, int) and ef > fr:
        n["end_frame"], n["end_tc"] = ef, tc(ef, fps)
    if mk.get("src") == "frameio" or str(key).startswith("fio|"):
        n["fio_text"], n["fio_tc"] = fio_words(mk.get("text")), mk.get("tc")   # what same_comment compares
    if auto:
        n["status"], n["status_at"] = "sent", at        # straight to Claude, like Send to Claude
    return n


# ---------- Frame.io auto-fix (user, 2026-11-20: "an auto fix feature when a frame.io comment comes in ... analyze, study,
# and understand the comment to the bit, then work on it then do a QA, then do a system ping when its done") ----------
# Off until switched on (the Frame.io tab). Once on, every NEW Frame.io comment (one that wasn't there when it was switched
# on) on a job's newest preview version becomes a "sent" note right away, so the auto-fix watcher hands it to Claude, who
# studies it, fixes it in the next version, runs QA and replies. The app pings when the notes are done.
FIO_AUTO = os.path.join(HERE, "frameio_autofix.json")      # {"on", "since", "seen": [marker keys], "log": [...]}
FIO_LOCK = globals().get("FIO_LOCK") or threading.RLock()   # its readers-then-writers: the switch and the auto-fix pass
                                                            # (fix #8: a switch during a pass lost one or the other)
_GEN = time.time()                                          # a reload of this file stops the old loop


def fio_watch():
    """The hourly check's Frame.io file with the engine's own share reads laid over it (peeak_engine.fio_watch)."""
    try:
        return engine().fio_watch(WATCH)
    except Exception:
        return jload(WATCH, {}) or {}


def newest_projects():
    """{job key "batch|CODE" (peeak_key.label): newest preview project name} for every job with previews. Keyed by batch AND
    code (2026-12-04): keyed by the code, Batch 44's CR-036 and Batch 48's were one job and the newer one hid the other."""
    best, K = {}, jkey()
    if os.path.isdir(PREVIEWS):
        for n in os.listdir(PREVIEWS):
            c = K.label(n)
            if c and os.path.isfile(os.path.join(PREVIEWS, n, "index.json")) and (c not in best or version_of(n) > version_of(best[c])):
                best[c] = n
    return best


def newest_project(code, title=None):
    """The newest preview project of one job: by its code and the batch in its title (peeak_key.pick). Two batches with
    that code and no title to tell them apart: None, never a guess."""
    names = list(newest_projects().values())
    hits = jkey().pick(names, code, title)
    return max(hits, key=version_of) if hits else None


def fio_markers_now():
    """[(project, marker)] of every Frame.io comment, on each job's newest preview version."""
    w, K = fio_watch(), jkey()
    jobs = [j.get("job") or "" for j in (w.get("jobs") or {}).values() if j.get("uploads")]
    out = []
    for name in newest_projects().values():
        if not any(K.same(name, j) for j in jobs):
            continue
        pdir = os.path.join(PREVIEWS, name)
        try:
            for m in markers(pdir, load_index(pdir))["markers"]:
                if m.get("src") == "frameio":
                    out.append((name, m))
        except Exception:
            ERRS.append({"at": stamp_ms(), "path": "frameio auto-fix: " + name, "error": traceback.format_exc()[-400:], "trace": ""})
    return out


def fio_auto_set(on):
    with FIO_LOCK:
        return _fio_auto_set(on)


def _fio_auto_set(on):
    st = jstrict(FIO_AUTO, {})
    if on and not st.get("on"):     # switched on: what's there now isn't new; only later comments are fixed
        st.update(on=True, since=time.strftime("%Y-%m-%d %H:%M:%S"), seen=sorted({m["key"] for _, m in fio_markers_now()}))
    elif not on:
        st["on"] = False
    write_json(FIO_AUTO, st, indent=1)
    return fio_auto_view()


def fio_auto_view():
    st = jload(FIO_AUTO, {}) or {}
    return {"on": bool(st.get("on")), "since": st.get("since"), "log": (st.get("log") or [])[-12:]}


def fio_auto_once():
    with FIO_LOCK:
        return _fio_auto_once()


def _fio_auto_once():
    try:
        st = jstrict(FIO_AUTO, {})
    except OSError:                       # busy for now: the next beat tries again (never saved over as empty)
        return 0
    if not st.get("on"):
        return 0
    seen, made, made_old = set(st.get("seen") or []), 0, False
    eng = engine()
    for name, m in fio_markers_now():
        pdir = os.path.join(PREVIEWS, name)
        if (m["key"] in seen or m.get("decision")) and not reused_key(load_notes(pdir), m):
            continue                      # known (a new version's #1 with new words isn't: reused_key)
        if eng.claimed(job_code(name), name):   # the engine owns this job's round (PR-ENGINE-01 step 0): no second producer
            continue                      # (this batch's job: a claim that names another batch of the code isn't this one's)
        if is_old_comment(m):             # an old comment read late (past #10 before the full read): never a new fix
            seen.add(m["key"])
            made_old = True
            continue
        try:                              # an AI job: the note is made, but for the OPTIMUM PRIDE tab (never "sent")
            ai_job = eng.is_ai_code(job_code(name), project=name)
        except (AttributeError, TypeError):
            ai_job = False
        with LOCK:
            dp = os.path.join(pdir, "decisions.json")
            try:
                dec = jstrict(dp, {})
            except OSError:               # busy: this comment waits for the next beat
                continue
            notes = load_notes(pdir)
            if any(same_comment(x, m) for x in notes):   # a note exists already (an engine round's): never a second one
                seen.add(m["key"])
                made_old = True
                continue
            if m["key"] in dec and not reused_key(notes, m):
                seen.add(m["key"])
                continue
            n = marker_note(pdir, m["key"], m, auto=True)
            if ai_job:
                n.update(status="open", reply=eng.AI_NOTE, ai_tab=True)
            elif is_praise(m.get("text")):        # nothing to change: kept as a done note, no round, no ping
                n.update(status="done", status_at=n["created"], praise=True,
                         reply=f"Praise (\u201c{(m.get('text') or '').strip()[:60]}\u201d): nothing to change.")
            notes.append(n)
            save_notes(pdir, notes)
            dec[m["key"]] = {"decision": "send", "reason": "Frame.io auto-fix", "at": n["created"], "note_id": n["id"]}
            write_json(dp, dec, indent=1)
        seen.add(m["key"])
        made += 1
        st.setdefault("log", []).append({"at": n["created"], "project": name, "tc": m.get("tc"), "timeline": m.get("timeline"),
                                         "by": m.get("title"), "text": (m.get("text") or "")[:200], "note": n["id"]})
    if made or made_old:
        st["seen"] = sorted(seen)
        st["log"] = (st.get("log") or [])[-50:]
        write_json(FIO_AUTO, st, indent=1)
    return made


def fio_auto_loop(gen):
    last = None
    while _GEN == gen:
        try:
            if engine().paused():                   # Setup ▸ Pause peeak.: no auto-fix sends while paused
                time.sleep(20)
                continue
            st = jload(FIO_AUTO, {}) or {}
            reads = os.path.join(HERE, "cache", "frameio_reads.json")   # the engine's own share reads count as news too
            mt = max(os.path.getmtime(p) for p in (WATCH, reads) if os.path.exists(p)) if (os.path.exists(WATCH) or os.path.exists(reads)) else 0
            if st.get("on") and (mt, st.get("since")) != last:      # the Frame.io check wrote new comments, or it was just switched on
                last = (mt, st.get("since"))
                fio_auto_once()
        except Exception:
            ERRS.append({"at": stamp_ms(), "path": "frameio auto-fix", "error": traceback.format_exc()[-600:], "trace": ""})
        time.sleep(20)


def _fresh(name):
    """A PEEAK module (peeak_jobs, peeak_media), loaded from disk and loaded again when its file changed, so an update to
    it needs no restart of the app."""
    import importlib
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    mod = importlib.import_module(name)
    try:
        m = os.path.getmtime(mod.__file__)
        if getattr(mod, "_mt", m) != m:
            mod = importlib.reload(mod)
        mod._mt = m
    except OSError:
        pass
    return mod


def start_screen():
    """peeak_jobs.py: the login, the job list, Start job and the other requests for Claude."""
    return _fresh("peeak_jobs")


def media():
    """peeak_media.py: the Media tab (B-roll library, Pics.io, AI clips)."""
    return _fresh("peeak_media")


def library():
    """peeak_library.py: the media bin. peeak_media first: the bin uses it, and an update must reach both."""
    media()
    return _fresh("peeak_library")


def notifier():
    """peeak_notify.py: the notifications feed (user, 2026-11-21: "anything related to the process of making the video")."""
    return _fresh("peeak_notify")


STRATS = os.path.join(HERE, "strategists.json")
_STRAT = {"mt": None, "data": None}


def strategists_view(since=None):
    """What each strategist usually asks on Frame.io (user, 2026-11-21, relayed: "show each strategist's usual Frame.io asks
    inside peeak."). PEEAK\\strategists.json is written by tools\\strategist_notes.py report (BETA 0.05 PR-REVISION-04) after
    every sweep; peeak. only reads it, again whenever it changes, and never changes its format. A copy that can't be read
    (the tool is rewriting it) keeps the last good one. since = the mtime the page has: {"same": true} when unchanged."""
    try:
        mt = f"{os.path.getmtime(STRATS):.6f}"
    except OSError:
        return {"ok": False, "missing": True, "error": "No strategist notes yet: tools\\strategist_notes.py report writes PEEAK\\strategists.json."}
    stale = False
    if _STRAT["mt"] != mt:
        d = jload(STRATS, None)
        if isinstance(d, dict) and isinstance(d.get("profiles"), list):
            _STRAT.update(mt=mt, data=d)
        else:
            stale = True
    if not _STRAT["data"]:
        return {"ok": False, "error": "strategists.json can't be read right now (it may be mid-rewrite); try again in a moment."}
    if since and since == _STRAT["mt"]:
        return {"ok": True, "same": True, "stale": stale, "mtime": _STRAT["mt"]}
    return {"ok": True, "mtime": _STRAT["mt"], "stale": stale, "data": _STRAT["data"]}


def notify_loop(gen):
    """A look for news every 5 s (peeak_notify.tick). The first look after a start is quiet: what happened while peeak.
    was closed is listed without a ping storm."""
    first = True
    while _GEN == gen:
        try:
            with RUN_LOCK:
                run = {k: dict(v) for k, v in RUN.items() if isinstance(v, dict)}
            pj = start_screen()
            notifier().tick({"previews": PREVIEWS, "watch": WATCH, "fio_watch": fio_watch, "is_praise": is_praise,
                             "fio_auto": FIO_AUTO, "requests_dir": os.path.join(HERE, "requests"),
                             "run": run, "parse_panel": parse_panel, "job_code": job_code, "version_of": version_of,
                             "jobs": lambda: pj.jobs(refresh_live=False), "tally": pj.tally, "listeners": pj.listeners, "catchup": first,
                             "engine_busy": engine_on})     # the engine's own end line is the one "done" for its work
            first = False
        except Exception:
            ERRS.append({"at": stamp_ms(), "path": "notifications", "error": traceback.format_exc()[-600:], "trace": ""})
        time.sleep(5)


def updater():
    """peeak_update.py: updates from the kit's GitHub releases (1.0.6, user 2026-11-21: "peeak. will notify the user ... and
    let peeak. auto update itself")."""
    return _fresh("peeak_update")


def engine():
    """peeak_engine.py: the engine (PEEAK\\ENGINE_PLAN.md Phase 1): Notion sync, job history, revisions."""
    return _fresh("peeak_engine")


def worker():
    """peeak_worker.py: peeak.'s own background Claude runs (sign-in, runs, usage)."""
    return _fresh("peeak_worker")


# ---------- "Let Claude handle it" (user, 2026-11-23: "no more manual setup is needed just a button saying let claude handle
# it then it just works"): after the friend signs in to Claude, peeak. finds their B-roll library on any drive, checks which
# connectors their Claude has (without calling any of them), and switches on the safe defaults. Who they are on Notion is the
# one thing it asks (accounts are shared). It never signs in, types keys, installs or posts anything. ----------
AUTOSET = globals().get("AUTOSET", {"state": "idle", "steps": {}})
_AUTOSET_LOCK = globals().get("_AUTOSET_LOCK", threading.Lock())
AUTO_CONN = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak", "auto_connections.json")
CONN_PROMPT = """Use the ToolSearch tool to look for tools for each of these services: Notion, Google Drive, Pics.io, Revana,
Higgsfield (search each name). Do not call any of the tools you find. Then reply with ONLY this JSON, true where at least one tool
for that service exists: {"Notion": true|false, "Google Drive": true|false, "Pics.io": true|false, "Revana": true|false,
"Higgsfield": true|false}"""


def autosetup_job():
    st = AUTOSET["steps"] = {}
    AUTOSET.update(state="running", started=time.strftime("%Y-%m-%d %H:%M:%S"))
    try:
        a = worker().auth(force=True)
        st["claude"] = {"ok": bool(a.get("signed_in")), "detail": a.get("detail") or ""}
        # B-roll (2026-12-14, user: "once the setup is being started on a different computer, it has to be empty"): never a
        # drive scan, never a folder picked for you. Pics.io is the main source unless you choose a folder in Setup ▸ B-roll.
        roots = (media().setup_status(py_exe(), TOOLS, HERE, start_screen().listeners).get("media") or {}).get("roots") or []
        src = engine().settings().get("broll_source") or "picsio"
        mine = [r for r in roots if r.get("ok")]
        st["broll"] = {"ok": True, "detail": (f"Your folder: {mine[0]['path']}" if src == "folder" and mine else
                       "Pics.io (your team's library) · a folder on this PC instead: Setup ▸ B-roll")}
        if st["claude"]["ok"]:
            st["connect"] = {"state": "running", "detail": "Checking which connections your Claude has…"}
            res = worker().run(CONN_PROMPT, what="check connections", model="haiku", tools=["ToolSearch"], timeout=150,
                               extra=["--disallowedTools", "Bash,PowerShell,Agent,Task,Write,Edit,NotebookEdit,WebFetch,WebSearch,Read,Grep,Glob"])
            txt = res.get("text") or ""
            i, j = txt.find("{"), txt.rfind("}")
            got = json.loads(txt[i:j + 1]) if i >= 0 and j > i else {}
            got = {k: bool(v) for k, v in got.items() if k in ("Notion", "Google Drive", "Pics.io", "Revana", "Higgsfield")}
            write_json(AUTO_CONN, {"checked": time.strftime("%Y-%m-%d %H:%M"), "services": got}, indent=1)
            have = [k for k, v in got.items() if v]
            miss = [k for k, v in got.items() if not v]
            st["connect"] = {"ok": "Notion" in have, "have": have, "missing": miss,
                             "detail": (f"Connected: {', '.join(have)}" if have else "None found") + (f" · not on this Claude account: {', '.join(miss)}" if miss else "")}
        else:
            st["connect"] = {"ok": None, "detail": "Waits for the Claude sign-in"}
        # the Notion job boards' views (2026-12-11): found here, so no Claude tab has to "set up peeak" first; through Connect
        # Notion when it's done (2026-12-14: no Claude run), else the Notion connector on the Claude account
        if (st.get("connect") or {}).get("ok") or _fresh("peeak_notion_mcp").status().get("connected"):
            st["boards"] = {"state": "running", "detail": "Finding your job boards in Notion (about a minute)…"}
            fv = engine().find_views(force=True)
            st["boards"] = {"ok": bool(fv.get("ok")), "detail": (f"Found {len(fv.get('views') or [])} job views"
                            + (f" · not found: {', '.join(fv['missing'])}" if fv.get("missing") else "")) if fv.get("ok")
                            else (fv.get("error") or "Not found") + " · Setup ▸ Find my job boards tries again"}
        else:
            st["boards"] = {"ok": None, "detail": "Waits for Connect Notion (above)"}
        s = engine().set_settings({"keep_awake": True})
        auto = [n for k, n in (("auto_revisions", "fixing revisions"), ("auto_builds", "building new jobs")) if s.get(k)]
        st["defaults"] = {"ok": True, "detail": "Keeps Windows awake while work runs · " + (f"already on: {' and '.join(auto)} by itself" if auto else
                          "fixing revisions and building jobs by themselves stay off until you switch them on (Setup ▸ The engine)")}
        AUTOSET["state"] = "done"
    except Exception as e:
        AUTOSET.update(state="failed", error=f"{e.__class__.__name__}: {e}"[:300])
        ERRS.append({"at": stamp_ms(), "path": "autosetup", "error": traceback.format_exc()[-600:], "trace": ""})


def is_dev():
    """The developer's own PC (2026-11-23: "add a preview button on my copy ... dont patch the preview thing on my friends
    peeak. apps"): %APPDATA%\\peeak\\dev.json with {"dev": true}. That folder is per PC and never in the installer."""
    d = jload(os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak", "dev.json"), {}) or {}
    return d.get("dev") is True


PREP_LOCK = globals().get("PREP_LOCK", threading.Lock())
SORT_PROMPT = """Sort these video-edit revision notes from a strategist. For each note say if a mechanical tool fix does it
("quick": trim or extend a cut by a few frames, hide/remove a clip, swap one B-roll clip for another, fix a caption's words or
timing, move a clip a few frames, a zoom on/off) or it needs a human-style judgement ("judgement": new creative choice, re-cut,
story change, unclear ask). Use the on-screen items to understand the note. Reply with ONLY a JSON list, one object per note:
[{{"id": "<id>", "type": "trim|remove_broll|swap_broll|add_broll|caption_text|caption_timing|move|zoom|audio|other", "lane": "quick|judgement", "plan": "<one short line: what to change>"}}]
Notes:
{notes}"""


def fetch_attachment(url, dest, limit=50 << 20):
    """A file a reviewer attached to a Frame.io comment (REVISION PROBLEMS B8/E5, 2026-11-24: the round couldn't fetch the
    image and guessed one from Downloads). Only Frame.io's own file host over https, at most 50 MB; kept once fetched."""
    import urllib.request
    u = urlparse(str(url or ""))
    if u.scheme != "https" or not (u.hostname or "").lower().endswith(".frame.io"):
        return None
    if os.path.isfile(dest) and os.path.getsize(dest) > 0:
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "peeak"}), timeout=60) as r, open(dest + ".part", "wb") as f:
        got = 0
        while True:
            b = r.read(1 << 16)
            if not b:
                break
            got += len(b)
            if got > limit:
                raise ValueError("the attachment is over 50 MB")
            f.write(b)
    os.replace(dest + ".part", dest)
    return dest


def prep_attachments(pdir, out_dir, mine, mks):
    """Download each round note's Frame.io attachments into prep/attachments and name them on the note (text and
    "attachments"), so the fixer uses the reviewer's own file. Returns {note id: [paths]}; a file that won't download is
    named on the note as not downloaded."""
    got = {}
    for n in mine:
        m = next((m for m in mks if same_comment(n, m)), None)
        for f in (m or {}).get("files") or []:
            safe = re.sub(r"[^\w.\- ]+", "_", str(f.get("name") or "file"))[:80] or "file"
            try:
                p = fetch_attachment(f.get("url"), os.path.join(out_dir, "attachments", f"{n['id']}_{safe}"))
            except Exception as e:
                p, err = None, str(e)[:120]
            else:
                err = None if p else "not a Frame.io file link"
            got.setdefault(n["id"], []).append(p or f"{f.get('name')} (not downloaded: {err}; open the comment in Frame.io)")
    if got:
        with LOCK:
            notes = load_notes(pdir)
            for n in notes:
                if n["id"] in got and n.get("attachments") != got[n["id"]]:
                    n["attachments"] = got[n["id"]]
                    base = "\n".join(x for x in (n.get("text") or "").split("\n") if not x.startswith("Attached file: "))
                    n["text"] = base + "".join(f"\nAttached file: {p}" for p in got[n["id"]])   # the newest files only (scan R19)
            save_notes(pdir, notes)
    return got


def fio_words(x):
    return re.sub(r"\s+", " ", str(x or "")).strip()


def fio_same_place(a, b):
    """Two Frame.io comment keys on the same file and number, whatever its version label or name case ("fio|x_H1.mp4|#2" and
    "fio|x_h1.mp4 [V3]|#2")."""
    p = lambda k: (re.sub(r" \[V\d+\]$", "", str(k).rsplit("|", 1)[0]).lower(), str(k).rsplit("|", 1)[-1])
    return str(a or "").startswith("fio|") and str(b or "").startswith("fio|") and p(a) == p(b)


def note_comment(n):
    """The Frame.io comment's words a note was made from: its fio_text (notes since 2026-11-25), else the words after its
    "[Frame.io ...]" tag, up to the lines peeak. adds (Study this comment / Attached ... / User: / Fix:)."""
    if n.get("fio_text") is not None:
        return n["fio_text"]
    t = re.sub(r"^\[Frame\.io[^\]]*\]\s*", "", str(n.get("text") or ""))
    t = re.split(r"\n(?:Study this comment|Attached in Frame\.io:|Attached file:|User:|Fix:)", t)[0]
    return fio_words(t)


def same_comment(n, m):
    """Is note n the one made from Frame.io comment m? Its source is the comment's key AND it carries the same words: a new
    Frame.io version numbers its comments from #1 again (upload names carry no version since 2026-11-19), so the key alone
    points at the old note. Exact words (stress-test review 2026-11-25: the old "first 80 characters appear somewhere"
    let an empty or short comment like "cut" match any older note). The key may have moved on since: a new upload makes the
    old file "<file> [Vn]" (CR-051, 2026-11-28: every older comment got a second note and a second fix round)."""
    if n.get("source") != m.get("key") and not fio_same_place(n.get("source"), m.get("key")):
        return False
    a, b = note_comment(n), fio_words(m.get("text"))
    if n.get("fio_text") is not None or len(b) < 12:
        return a == b
    return a == b or a.startswith(b[:80])


PRAISE = re.compile(r"^(?:(?:very |so |really |super )?(?:nice|great|good|love (?:it|this|that)|loving it|perfect|awesome|amazing|"
                    r"cool|beautiful|fantastic|excellent|brilliant|well done|good job|great job|nice job|nice work|great work|"
                    r"looks (?:good|great|amazing|perfect)|approved|lgtm|this is (?:good|great|perfect)|thanks?(?: you)?|ty|"
                    r"yes|yess+|wow|fire|chef'?s kiss)[\s!.,]*)+$", re.I)


def is_praise(text):
    """A comment that only praises or approves ("nice!", "love it", "approved", an emoji): nothing to change, so never a fix
    round and never a "Fix ready" (the user, 2026-11-25: "no false job updates"; a strategist's "nice!" on CR-051 ran a round)."""
    t = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d]+", " ", str(text or "")).strip()
    if not t:
        return bool(str(text or "").strip())       # emoji only: praise
    return len(t) <= 40 and bool(PRAISE.match(t))


def reused_key(notes, m):
    """A fresh comment whose key an older note already has, with other words: a new version's #n, not the old one."""
    age = m.get("age_h")
    if age is None or age > OLD_COMMENT_H:
        return False
    mine = [n for n in notes if n.get("source") == m.get("key")]
    return bool(mine) and not any(same_comment(n, m) for n in mine)


def fio_covered(code, title=None):
    """For peeak_engine.covered_tick (A7, 2026-11-24): is every Frame.io comment on the job's newest version handled through
    peeak. notes already? Each needs a note made from it that is done, or open with a question for the user; a sent or
    working one is still being fixed. A comment the user dismissed counts as handled."""
    name = newest_project(code, title)
    if not name:
        return {"covered": False, "why": "no previews (or two batches with this code and no title to tell them apart)"}
    pdir = os.path.join(PREVIEWS, name)
    mks = [m for m in markers(pdir, load_index(pdir))["markers"] if m.get("src") == "frameio"]
    if not mks:
        return {"covered": False, "why": "no Frame.io comments seen"}
    with LOCK:
        notes = load_notes(pdir)
    dec = jload(os.path.join(pdir, "decisions.json"), {}) or {}
    asked = 0
    for m in mks:
        ns = [n for n in notes if same_comment(n, m)]
        if any(n.get("status") == "done" for n in ns):
            continue
        if not ns and (dec.get(m["key"]) or {}).get("decision") == "dismiss":
            continue
        # a question for the user, not a "not changed" reply (2026-11-25: CR-003's 44 "Not changed yet: an AI job" replies
        # were taken as questions and its round was closed)
        q = [n for n in ns if n.get("status") == "open" and "?" in str(n.get("reply") or "")
             and not str(n.get("reply")).startswith("peeak. couldn't finish")]
        if q and not any(n.get("status") in ("sent", "working") for n in ns):
            asked += 1
            continue
        return {"covered": False, "why": f"the comment at {m.get('tc')} by {m.get('title')} isn't fixed yet", "project": name}
    return {"covered": True, "n": len(mks), "asked": asked, "project": name}


def engine_prep(code, title=None):
    """Get a revision round ready while its comments settle (Phase 3 speed, 2026-11-23): this round's Frame.io comments
    become notes on the job's newest version (the auto-fix leaves engine-claimed jobs alone, so nothing else makes them),
    each gets a still of its frame, a quick sort by a small model (quick lane or judgement, with a one-line plan), and clip
    notes get a B-roll shortlist sheet. Written to previews/<project>/prep/prep.json for the revision worker."""
    if not PREP_LOCK.acquire(timeout=900):
        return {"ok": False, "busy": True, "error": "another prep is running"}
    try:
        name = newest_project(code, title)
        if not name:
            return {"ok": False, "error": f"no previews for {code}" + (f" ({title})" if title else "")}
        pdir = os.path.join(PREVIEWS, name)
        idx = load_index(pdir)
        mks = [m for m in markers(pdir, idx)["markers"] if m.get("src") == "frameio"]
        dec = jload(os.path.join(pdir, "decisions.json"), {}) or {}
        with LOCK:
            notes = load_notes(pdir)
            mks = [m for m in mks if (dec.get(m["key"]) or {}).get("decision") != "dismiss" or reused_key(notes, m)]
            made = []
            for m in mks:
                if any(same_comment(n, m) for n in notes):
                    continue
                n = marker_note(pdir, m["key"], m, auto=True)
                n["status"], n["status_at"] = "open", n["created"]     # the engine's round, not the old auto-fix watcher's
                n["engine_round"] = True
                if is_praise(m.get("text")):        # praise: done at once, never part of the fix round
                    n.update(status="done", praise=True, reply=f"Praise (\u201c{(m.get('text') or '').strip()[:60]}\u201d): nothing to change.")
                notes.append(n); made.append(n)
            if made:
                save_notes(pdir, notes)
        mine = [n for n in notes if any(same_comment(n, m) for m in mks)]
        out_dir = os.path.join(pdir, "prep")
        os.makedirs(out_dir, exist_ok=True)
        try:
            files = prep_attachments(pdir, out_dir, mine, mks)
        except Exception as e:
            files = {"_error": str(e)[:200]}
        rows = []
        for n in mine:                      # a still of each note's frame, from that timeline's preview
            tl = n.get("timeline"); fps = idx["timelines"].get(tl, {}).get("fps") or 30
            still = os.path.join(out_dir, f"{n['id']}.jpg")
            vid = os.path.join(pdir, f"{tl}.mp4")
            if not os.path.isfile(still) and os.path.isfile(vid):
                subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{(n.get('frame') or 0) / fps:.3f}", "-i", vid,
                                "-frames:v", "1", "-vf", "scale=-2:720", "-q:v", "4", still], capture_output=True, timeout=60, creationflags=NOWIN)
            ctx = n.get("context") or []
            words = re.sub(r"^\[Frame\.io auto-fix[^\]]*\]\s*", "", (n.get("text") or "").split("\n")[0])
            rows.append({"id": n["id"], "timeline": tl, "frame": n.get("frame"), "tc": n.get("tc"), "comment": words,
                         "on_screen": [f"{c.get('track_name')}: {c.get('label')}" for c in ctx][:8],
                         "still": still if os.path.isfile(still) else None, "status": n.get("status"),
                         "attachments": files.get(n["id"]) or []})
        sort = {}
        todo = [r for r in rows if r["status"] != "done"]
        if todo:                            # the small model sorts them (seconds, a cent)
            try:
                listing = "\n".join(f'- id {r["id"]} at {r["tc"]} on {r["timeline"]}: "{r["comment"]}" · on screen: {"; ".join(r["on_screen"])}' for r in todo)
                res = worker().run(SORT_PROMPT.format(notes=listing), what="sort notes", job=code, model="haiku", tools=[],
                                   timeout=180, extra=["--disallowedTools", "Bash,PowerShell,Agent,Task,Write,Edit,NotebookEdit,WebFetch,WebSearch,Read,Grep,Glob"])
                txt = res.get("text") or ""
                i, j = txt.find("["), txt.rfind("]")
                for s in (json.loads(txt[i:j + 1]) if i >= 0 and j > i else []):
                    if isinstance(s, dict) and s.get("id"):
                        sort[s["id"]] = s
            except Exception as e:
                sort["_error"] = str(e)[:200]
        clip_lines = []
        for r in rows:
            s = sort.get(r["id"]) or {}
            r.update(type=s.get("type"), lane=s.get("lane") if s.get("lane") in ("quick", "judgement") else None, plan=s.get("plan"))
            if r["status"] == "done":        # fixed in an earlier round: no B-roll sheet for it
                continue
            if r["type"] in ("swap_broll", "add_broll") or re.search(r"(?i)\b(clip|b-?roll|show|footage|looks ai)\b", r["comment"]):
                cap = next((x.split(": ", 1)[1] for x in r["on_screen"] if x.upper().startswith("CAPTIONS")), "")
                r["clip_line"] = (cap or r["comment"])[:160]
                clip_lines.append(r["clip_line"])
        if clip_lines:                       # B-roll sheets for the clip notes, ready before the fix starts
            try:
                sl = _fresh("peeak_shortlist").shortlist(code, list(dict.fromkeys(clip_lines)), 6)
                by = {x["line"]: x for x in (sl.get("lines") or [])}
                for r in rows:
                    x = by.get(r.get("clip_line"))
                    if x:
                        r["sheet"], r["sheet_weak"] = x.get("sheet"), x.get("weak")
            except Exception:
                pass
        all_quick = bool(todo) and all((sort.get(r["id"]) or {}).get("lane") == "quick" for r in todo)
        prep = {"ok": True, "code": code, "project": name, "at": time.strftime("%Y-%m-%d %H:%M:%S"), "notes": rows,
                "made": len(made), "all_quick": all_quick, "sort_error": sort.get("_error")}
        write_json(os.path.join(out_dir, "prep.json"), prep, indent=1)
        prep["file"] = os.path.join(out_dir, "prep.json")
        return prep
    except Exception as e:
        ERRS.append({"at": stamp_ms(), "path": "engine prep", "error": traceback.format_exc()[-600:], "trace": ""})
        return {"ok": False, "error": f"{e.__class__.__name__}: {e}"[:300]}
    finally:
        PREP_LOCK.release()


# ---------- time left in the pot (user, 2026-11-23: "i still dont see an estimated time in the pot section for when the job
# is likely to finish"): an estimate, labelled as one, from how long the same kind of work took before. peeak. learns the real
# durations as work finishes (%APPDATA%\peeak\durations.json, the newest 12 per kind); until it has some, past jobs' first
# build burst in GDRIVE CLIPS gives the starting point. With an exact step share, the estimate leans on it. ----------
DUR_FILE = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak", "durations.json")
_ETA = globals().get("_ETA", {"scan": None, "scan_at": 0, "live": {}})
ETA_KIND = {"start_job": "build", "build": "build", "fix": "fix", "export": "export", "warnfix": "fix", "request": "request"}


def _scan_build_secs():
    """The median of past builds' first burst of work (files in _analysis/_edit, until a 3 h pause), cached 6 h."""
    if _ETA["scan"] and time.time() - _ETA["scan_at"] < 6 * 3600:
        return _ETA["scan"]
    import statistics
    rows = []
    for jd in _fresh_paths().job_dirs():              # month folders too (friends' bug report, 2026-12-01)
        fs = []
        for sub in ("_analysis", "_edit"):
            for root, ds, files in os.walk(os.path.join(jd, sub)):
                if "_engine" in root or "capcut_backup" in root:
                    continue
                for f in files[:400]:
                    try:
                        fs.append(os.path.getmtime(os.path.join(root, f)))
                    except OSError:
                        pass
        fs.sort()
        if len(fs) < 20:
            continue
        s = e = fs[0]
        for t in fs[1:]:
            if t - e > 3 * 3600:
                break
            e = t
        rows.append((s, e - s))
    rows.sort(reverse=True)
    ok = [d for s, d in rows if 20 * 60 < d < 10 * 3600][:10]
    _ETA.update(scan=statistics.median(ok) if ok else 2 * 3600, scan_at=time.time())
    return _ETA["scan"]


def eta_base(kind):
    import statistics
    k = ETA_KIND.get(kind, kind)
    learned = ((jload(DUR_FILE, {}) or {}).get(k) or [])[-12:]
    if len(learned) >= 2:
        return statistics.median(learned)
    if k == "build":
        return max(60 * 60, _scan_build_secs())
    if k == "fix":
        secs = [r.get("secs") for r in (engine().revision_view() or []) if r.get("secs")]
        return statistics.median(secs) if secs else 30 * 60
    return {"export": 8 * 60, "request": 10 * 60}.get(k, 20 * 60)


def add_eta(items):
    """eta_s (seconds left, an estimate) on each running item that has a start time."""
    t = time.time()
    for it in items:
        if it.get("done") or it.get("failed") or not it.get("started") or it.get("hold"):
            continue                                     # (hold: a job card waiting for the user's click: no countdown yet)
        try:
            el = t - float(it["started"])
            base = eta_base(it.get("kind"))
            p = it.get("progress")
            est = base if not (isinstance(p, (int, float)) and 0.1 <= p < 1) else 0.5 * base + 0.5 * (el / p)
            left = est - el
            it["eta_s"] = int(max(left, 180))
            it["eta_long"] = left < 180 and el > base      # taking longer than usual
            if str(it.get("text") or "").startswith("Waiting for the comments") and it.get("wait_left_s"):
                it["eta_s"] = int(it["wait_left_s"] + eta_base("fix"))
        except (TypeError, ValueError, ZeroDivisionError):
            pass
    return items


def learn_durations(items):
    """Remember how long finished work really took, for the next estimates."""
    live, t = _ETA["live"], time.time()
    seen = set()
    for it in items:
        iid = it.get("id")
        if not iid or not it.get("started") or it.get("hold"):
            continue                                     # a card waiting for a click isn't work yet
        seen.add(iid)
        if not it.get("done"):
            live[iid] = (it.get("kind"), float(it["started"]))
        elif iid in live and not it.get("failed"):
            k, st = live.pop(iid)
            d = jload(DUR_FILE, {}) or {}
            kk = ETA_KIND.get(k, k)
            if 60 < t - st < 12 * 3600:
                d[kk] = ((d.get(kk) or []) + [round(t - st)])[-12:]
                write_json(DUR_FILE, d, indent=1)
    for iid in [i for i in live if i not in seen]:
        live.pop(iid, None)                          # gone without a "done": not a clean measure


def engine_loop(gen):
    """The engine's heartbeat: every 5 s it does what is due (Notion once a minute, the revision timers)."""
    time.sleep(3)
    while _GEN == gen:
        try:
            with RUN_LOCK:
                run = {k: dict(v) for k, v in RUN.items() if isinstance(v, dict)}
            try:
                items = _fresh("peeak_cooking").cooking(PREVIEWS, run, os.path.join(HERE, "requests"), version_of, job_code).get("items") or []
            except Exception:
                items = []
            exporting = any((RUN.get(k) or {}).get("state") == "running" for k in CAPCUT_WAITS)
            busy = any(not i.get("done") and not i.get("failed") and i.get("kind") != "export" for i in items)
            try:
                learn_durations(items)              # the pot's estimates learn from finished work
            except Exception:
                pass
            eng = engine()
            eng.HOOKS["prep"] = engine_prep         # the round's prep runs here (it needs the notes and markers code)
            eng.HOOKS["fio_covered"] = fio_covered  # A7: a round whose comments notes rounds already fixed closes by itself
            eng.HOOKS["poke"] = _pot_poke           # a round's new step reaches the pot at once (it lives in memory now)
            act = sum(1 for i in items if i.get("kind") in ("start_job", "build") and not i.get("done") and not i.get("failed") and not i.get("hold"))
            if APP.get("_active") is not None and act < APP["_active"]:
                APP["_freed_at"] = time.time()      # a job finished: a blocked Start can go again (peeak_engine.retry_starts)
            APP["_active"] = act
            eng.HOOKS["active_jobs"], eng.HOOKS["slot_freed_at"] = act, APP.get("_freed_at", 0)
            eng.tick(start_screen(), busy, APP.get("frameio_read"), exporting)
            nightly_check(eng)
        except Exception:
            ERRS.append({"at": stamp_ms(), "path": "engine", "error": traceback.format_exc()[-600:], "trace": ""})
        time.sleep(5)


DIAG_DIR = os.path.join(HERE, "diagnosis")
DIAG_HOUR = 3


def nightly_check(eng, t=None):
    """Roadmap 1.4 (2026-11-26): the self-diagnosis runs by itself once a day, at the first beat from 03:00 (the morning
    start when the laptop slept), so lasting bugs are caught by peeak., not the user. Control shows it (morning_check)."""
    lt = time.localtime(t or time.time())
    day = time.strftime("%Y-%m-%d", lt)
    if lt.tm_hour < DIAG_HOUR or APP.get("_diag_day") == day:
        return False
    APP["_diag_day"] = day
    if any(int(os.path.basename(d)[11:13] or 0) >= DIAG_HOUR for d in glob.glob(os.path.join(DIAG_DIR, day + "_[0-9][0-9][0-9][0-9]"))):
        return False                                       # already ran today (by hand or before a restart)
    threading.Thread(target=lambda: _fresh("peeak_diagnose").collect(list(ERRS), dict(eng._RT), eng.settings(), app_version()),
                     name="nightly-diagnose", daemon=True).start()
    return True


def morning_check():
    """The newest self-diagnosis of the last 24 h, for Control: {"run", "findings"} or None."""
    runs = sorted(glob.glob(os.path.join(DIAG_DIR, "????-??-??_????")))
    if not runs:
        return None
    d = runs[-1]
    try:
        if time.time() - time.mktime(time.strptime(os.path.basename(d), "%Y-%m-%d_%H%M")) > 86400:
            return None
        with open(os.path.join(d, "findings.json"), encoding="utf-8") as f:
            return {"run": os.path.basename(d), "findings": json.load(f) or []}
    except (OSError, ValueError):
        return None


def update_loop(gen):
    """After a start: say whether the last update took; then look for a new version every 30 min (GitHub at most every 6 h),
    ping once per new version, and with auto-update on download it (it installs at the next start, or Restart and update)."""
    try:
        r = updater().after_start(HERE)
        if r and r[0] == "updated":
            notifier().post(f"peeak. updated to {r[1]}", "The update installed. What's new: the start screen ▸ 🎨 Customization ▸ Updates.", "done", None, None, "peeak", None)
        elif r:
            notifier().post(f"peeak. {r[1]} didn't install", f"peeak. is still on {updater().current(HERE)}. The installer's log: {r[2]}", "warn", None, None, "peeak", None)
    except Exception:
        ERRS.append({"at": stamp_ms(), "path": "updates", "error": traceback.format_exc()[-600:], "trace": ""})
    time.sleep(float(os.environ.get("PEEAK_UPDATE_FIRST_S") or 45))
    while _GEN == gen:
        try:
            if engine().paused():                   # Setup ▸ Pause peeak.: no update checks or downloads while paused
                time.sleep(60)
                continue
            pu = updater()
            st = pu.check(HERE)
            lt = st.get("latest") or {}
            told = pu.load()
            if st.get("available") and told.get("told") != lt.get("version"):
                told["told"] = lt.get("version")
                pu.save(told)
                notifier().post(f"peeak. {lt.get('version')} is available", (lt.get("title") or "") + (
                    ": it downloads by itself and installs the next time peeak. starts" if st.get("auto") and st.get("installed") else
                    "" if st.get("installed") else " (this copy runs from source, so it doesn't install updates)"), "new", None, None, "peeak", None)
            if st.get("available") and st.get("auto") and st.get("installed") and st.get("state") == "available":
                st = pu.download(HERE)
                if st.get("state") == "ready":
                    notifier().post(f"peeak. {lt.get('version')} is ready", "It installs the next time peeak. starts. To update now: Customization ▸ Updates ▸ Restart and update.", "info", None, None, "peeak", None)
        except Exception:
            ERRS.append({"at": stamp_ms(), "path": "updates", "error": traceback.format_exc()[-600:], "trace": ""})
        for _ in range(int(float(os.environ.get("PEEAK_UPDATE_EVERY_S") or 1800) // 5)):
            if _GEN != gen:
                return
            time.sleep(5)


APP = globals().get("APP", {})   # set by peeak_app.py when the desktop app hosts this server: "info" {version, exe}, "focus" (a function)


def app_version():
    try:
        with open(os.path.join(HERE, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return None


def list_reports(n=10):
    out = []
    if os.path.isdir(REPORTS):
        for f in sorted((x for x in os.listdir(REPORTS) if x.endswith(".json")), reverse=True)[:n]:
            r = jload(os.path.join(REPORTS, f), {}) or {}
            out.append({"file": f, "saved": r.get("saved"), "project": r.get("project"), "text": (r.get("text") or "")[:160]})
    return out


def debug_info(name=None):
    hb = jload(HEARTBEAT, {}) or {}
    out = {"server": dict(STATS, pid=os.getpid(), port=OPT["port"], python=sys.version.split()[0], exe=sys.executable,
                          started=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(STARTED)), uptime_s=round(time.time() - STARTED),
                          threads=threading.active_count(), verbose=OPT["verbose"], ffmpeg=FFMPEG, here=HERE, brain_mode=brain_mode()),
           "build": build_info(),
           "watcher": {"heartbeat": hb, "age_s": round(time.time() - float(hb["at"]), 1) if hb.get("at") else None},
           "requests": list(REQS)[::-1][:150], "errors": list(ERRS)[::-1], "reports": list_reports()}
    if not name:
        return out
    try:
        pdir = safe_project(name)
    except FileNotFoundError:
        return out
    idx, notes, files, by = load_index(pdir), load_notes(pdir), [], {}
    for root, _dirs, fs in os.walk(pdir):
        for fn in fs:
            p = os.path.join(root, fn)
            try:
                st = os.stat(p)
            except OSError:
                continue
            files.append({"name": os.path.relpath(p, pdir).replace("\\", "/"), "kb": round(st.st_size / 1024),
                          "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))})
    for n in notes:
        by[n.get("status", "open")] = by.get(n.get("status", "open"), 0) + 1
    out["project"] = {"name": name, "dir": pdir, "source": idx.get("project_dir"), "rendered": idx.get("rendered"),
                      "timelines": {k: {"frames": t["frames"], "fps": t["fps"], "duration": t.get("duration"), "file": t["file"],
                                        "rendered": t.get("rendered"), "source_mtime": t.get("source_mtime"), "items": len(t["items"])}
                                    for k, t in idx["timelines"].items()},
                      "notes": by, "autofix": autofix_state(name), "prev": prev_info(pdir, name), "job": job_folder(idx),
                      "files": sorted(files, key=lambda f: f["name"])}
    return out


def save_report(body):
    """A report from the page's debug panel, for Claude: debug\\reports\\<date>_<time>_<job code>.json."""
    os.makedirs(REPORTS, exist_ok=True)
    proj = str(body.get("project") or "")
    base = f"{time.strftime('%Y-%m-%d_%H%M%S')}_{job_code(proj) or 'player'}"
    fn, k = base + ".json", 2
    while os.path.exists(os.path.join(REPORTS, fn)):
        fn, k = f"{base}_{k}.json", k + 1

    def keep(v, n):
        return v[:n] if isinstance(v, list) else []
    rep = {"saved": time.strftime("%Y-%m-%d %H:%M:%S"), "text": str(body.get("text") or "")[:8000], "project": proj,
           "timeline": body.get("timeline"), "frame": body.get("frame"), "tc": body.get("tc"), "parts": keep(body.get("parts"), 40),
           "client": body.get("client") if isinstance(body.get("client"), dict) else {}, "at_frame": keep(body.get("at_frame"), 80),
           "log": keep(body.get("log"), 400),
           "server": {"build": build_info(), "stats": dict(STATS), "requests": list(REQS)[-80:], "errors": list(ERRS)[-20:]}}
    write_json(os.path.join(REPORTS, fn), rep, indent=1)
    return {"ok": True, "file": os.path.relpath(os.path.join(REPORTS, fn), HERE), "saved": rep["saved"]}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_response(self, code, message=None):     # remembered for the request log (debug mode)
        self._code = code
        super().send_response(code, message)

    def send_header(self, keyword, value):
        if keyword.lower() == "content-length":
            try:
                self._bytes = int(value)
            except ValueError:
                pass
        super().send_header(keyword, value)

    def _foreign(self):
        """A call peeak. must refuse (2026-11-23 hard test): from a website open in a browser, or through another host name.
        Browsers can send simple POSTs and GETs to 127.0.0.1 from any page ("start this job", "unpause", "send Telegram"),
        and DNS rebinding lets a page reach it under its own name. Allowed: peeak.'s own window and pages (same origin), a
        page opened directly, and the tools (no browser headers). The Host must be this PC (127.0.0.1 / localhost)."""
        port = str(OPT.get("port") or 8765)
        host = (self.headers.get("Host") or "").strip().lower()
        if host and host not in (f"127.0.0.1:{port}", f"localhost:{port}", "127.0.0.1", "localhost", f"[::1]:{port}"):
            return "another host name"
        origin = (self.headers.get("Origin") or "").strip().lower()
        if origin and origin not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
            return "another site"
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if site and site not in ("same-origin", "none"):
            return "another site"
        return None

    def _run(self, method, fn):
        self._t0, self._code, self._bytes = time.perf_counter(), None, 0
        try:
            why = self._foreign()
            if why == "another site" and method == "GET" and self.path.startswith(NOTION_CALLBACK + "?"):
                why = None     # Notion's sign-in sends the browser back here; it only finishes a sign-in this peeak. started
            if why:
                if method == "POST":                   # take the body off the line, so the refusal arrives cleanly
                    try:
                        self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 64 << 20))
                    except (ValueError, OSError):
                        pass
                return self.send_json({"error": f"refused: {why} can't control peeak."}, 403)
            fn()
        except GONE:
            self._code = self._code or 499
        except Exception as e:                     # anything unexpected: kept for the debug panel, answered with a 500
            record_error(self, e)
            if self._code is None:
                try:
                    self.send_json({"error": f"{e.__class__.__name__}: {str(e)[:200]}"}, 500)
                except OSError:
                    pass
        finally:
            note_request(self, method)

    def do_GET(self):
        self._run("GET", self._get)

    def do_POST(self):
        self._run("POST", self._post)

    def send_json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def send_file(self, path, ctype):
        size = os.path.getsize(path)
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                if m.group(1):
                    start = int(m.group(1))
                    if m.group(2):
                        end = min(int(m.group(2)), size - 1)
                elif m.group(2):
                    start = max(0, size - int(m.group(2)))
            end = min(end, start + (2 << 20) - 1)     # 2 MB per answer; the browser asks for the rest as it plays
            if start >= size or end < start:          # a re-render swapped in a shorter file
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        # Read first, then send: the file is closed before the browser takes the bytes, so a paused video never holds
        # it open and review_render.py can swap in a new render (Windows refuses to replace an open file).
        if rng or size <= (16 << 20):
            with open(path, "rb") as f:
                f.seek(start)
                data = f.read(end - start + 1)
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            return
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    return
                left -= len(chunk)

    def _get(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                if is_dev():                       # the developer's PC: the page gets the ▶ Preview tools (never on friends' PCs)
                    html = open(os.path.join(WEB, "index.html"), encoding="utf-8").read().replace("<head>", "<head><script>window.__peeakDev = true;</script>", 1)
                    b = html.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(b)))
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    self.wfile.write(b)
                    return
                return self.send_file(os.path.join(WEB, "index.html"), "text/html; charset=utf-8")
            if u.path == "/app.css":               # the page's styles (split out of index.html, 2026-11-23)
                return self.send_file(os.path.join(WEB, "app.css"), "text/css; charset=utf-8")
            if u.path == "/app.js":                # the page's code: web\js\*.js joined in name order into one script
                b = page_code()
                self.send_response(200)
                self.send_header("Content-Type", "text/javascript; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(b)
                return
            if u.path in ("/favicon.ico", "/icon.png"):
                f = os.path.join(WEB, "peeak.ico" if u.path.endswith(".ico") else "peeak.png")
                return self.send_file(f, "image/x-icon" if f.endswith(".ico") else "image/png")
            if u.path == "/api/build":
                return self.send_json(build_info())
            if u.path == "/api/frameio/autofix":   # the Frame.io auto-fix switch and what it sent lately
                return self.send_json(fio_auto_view())
            if u.path == "/api/notifications":     # the notifications feed, newest first (peeak_notify.py)
                return self.send_json(notifier().feed(max(1, min(300, int(q.get("n") or 50)))))
            if u.path == "/api/strategists":       # each strategist's usual Frame.io asks (strategists.json, read-only)
                return self.send_json(strategists_view(q.get("since")))
            if u.path == "/api/changelog":         # the 🍃 changelog (changelog.json: new, adjusted, fixed per version)
                return self.send_json(jload(os.path.join(HERE, "changelog.json"), {"versions": []}) or {"versions": []})
            if u.path == "/api/engine":            # the engine: settings, Notion sync state, revisions waiting (peeak_engine.py)
                return self.send_json(engine().status_view(start_screen()))
            if u.path == "/api/history":           # Job history: every job with its posted and uploaded dates
                return self.send_json(engine().history())
            if u.path == "/api/jobs/comments":     # a job's strategist comments on Frame.io, each with what peeak. did about it
                return self.send_json(_fresh("peeak_jobs").comments(q.get("code"), q.get("title")))
            if u.path == "/api/standing":          # Standing answers: the user's standing decisions + the always-ask list
                return self.send_json(dict(_fresh("peeak_standing").view(), questions=engine().questions()))
            if u.path == "/api/cooking/wait":      # answers the moment a job's file changes (or after 25 s with no change)
                try:
                    v = int(q.get("v", "-1"))
                except ValueError:
                    v = -1
                with CK_COND:
                    if v == CK["v"]:
                        CK_COND.wait(25)
                    out = {"v": CK["v"], "codes": sorted(CK["codes"]), "at": CK["at"]}
                return self.send_json(out)
            if u.path == "/api/cooking":           # the work running now, for the pot in the corner (peeak_cooking.py)
                return self.send_json(cooking_payload())
            if u.path == "/api/setup":             # the start screen's Setup: media folders and readiness checks
                res = media().setup_status(py_exe(), TOOLS, HERE, start_screen().listeners)
                try:                               # peeak.'s own background Claude (the engine's workers)
                    a = worker().auth()
                    # needed now (2026-11-23 Setup test run): the Notion sync, fixes and builds all run through it
                    res["checks"].insert(4, {"name": "Claude sign-in (peeak.'s background work)", "ok": bool(a.get("signed_in")), "need": True,
                                             "detail": (a.get("detail") or "") + ("" if a.get("signed_in") else " · peeak.'s job list, fixes and builds need it"),
                                             "action": ("claude_switch" if a.get("signed_in") else "claude_signin") if a.get("found") else None})
                    res["ready"] = all(c.get("ok") or not c.get("need") for c in res["checks"])
                except Exception:
                    pass
                try:                               # the Claude tabs by the names in Setup ▸ Claude tabs
                    s = engine().settings()
                    for c in res["checks"]:
                        c["name"] = c["name"].replace("the BETA-01 tab", f"the {s['clip_tab']} tab").replace("the OPTIMUM PRIDE tab", f"the {s['ai_tab']} tab")
                        c["detail"] = str(c.get("detail") or "").replace("BETA-01 tab", f"{s['clip_tab']} tab").replace("OPTIMUM PRIDE tab", f"{s['ai_tab']} tab")
                    # what peeak. does itself now (2026-11-23 Setup test run): Frame.io in its own window, big Drive files
                    # through the default browser; connections.json (the setup skill's file) is left as it is
                    nst = engine().status_view(start_screen())["notion"]   # peeak. checks what it reaches itself
                    auto = jload(AUTO_CONN, {}) or {}            # and what "Let Claude handle it" found
                    if auto.get("services") and str(auto.get("checked") or "") >= str((res.get("connections") or {}).get("checked") or ""):
                        for c in (res.get("connections") or {}).get("services") or []:
                            nm = next((k for k in auto["services"] if k.lower() in str(c.get("name") or "").lower()), None)
                            if nm:
                                c["status"] = "connected" if auto["services"][nm] else "missing"
                        res.setdefault("connections", {})["checked"] = auto.get("checked")
                    for c in (res.get("connections") or {}).get("services") or []:
                        n = str(c.get("name") or "").lower()
                        if n.startswith("notion") and nst.get("synced_at") and not nst.get("error"):
                            c.update(status="connected", why=f"your job boards, read by peeak.'s background Claude (last read {nst['synced_at'][11:16]})")
                        elif n.startswith("frame.io"):
                            c.update(how="peeak.'s own window", why="reviewer comments, read by peeak. itself from share links (no sign-in)", status="connected")
                        elif "chrome" in n:
                            c["why"] = "for Claude's tabs (peeak. itself doesn't need it: big Drive files open in your default browser)"
                        c["why"] = str(c.get("why") or "").replace("OPTIMUM PRIDE tab", f"{s['ai_tab']} tab").replace("BETA-01 tab", f"{s['clip_tab']} tab")
                except Exception:
                    pass
                return self.send_json(res)
            if u.path == "/api/telegram":          # phone pings: set up or not (never the token)
                return self.send_json(_fresh("peeak_telegram").status())
            if u.path == "/api/worker":            # peeak.'s background Claude: sign-in, what runs now, the usage state
                return self.send_json(worker().view())
            if u.path == "/api/autosetup":         # how "Let Claude handle it" is getting on
                return self.send_json(dict(AUTOSET))
            if u.path == "/api/setup/wizard":      # where the first-run setup is (peeak_wizard.py): the page draws it from this
                return self.send_json(_fresh("peeak_wizard").get())
            if u.path == "/api/worker/auth":       # the welcome's sign-in step asks again (fresh=1 skips the 60 s cache)
                return self.send_json(worker().auth(force=q.get("fresh") == "1"))
            if u.path in ("/api/media/thumb", "/api/media/preview", "/api/library/thumb", "/api/library/preview"):
                pm = library() if u.path.startswith("/api/library") else media()   # the bin adds Pics.io's own
                f = pm.thumb(q.get("ref") or "") if u.path.endswith("thumb") else pm.preview(q.get("ref") or "")
                if not f:
                    return self.send_json({"error": "no picture for that"}, 404)
                return self.send_file(f, "video/mp4" if f.endswith(".mp4") else "image/jpeg")
            if u.path == "/api/library":           # the media bin (peeak_library.py): one search over every B-roll source
                name = q.get("project") or ""
                code = job_code(name)
                try:
                    lim = max(1, min(200, int(q.get("limit") or 60)))
                    off = max(0, int(q.get("offset") or 0))
                except ValueError:
                    return self.send_json({"error": "offset and limit are numbers"}, 400)
                return self.send_json(library().search(
                    q.get("q", ""), {k: q.get(k, "") for k in ("src", "who", "shot", "beat", "ai", "len")}, off, lim,
                    ai_job=bool(code) and engine().is_ai_code(code, project=name), main=engine().settings().get("broll_source") or "picsio"))
            if u.path in ("/api/editor", "/api/jobs/list", "/api/requests", "/api/notion/users", "/api/tally"):   # the start screen (peeak_jobs.py)
                pj = start_screen()
                if u.path == "/api/tally":                 # the weekly points: 3 a clip job, 5 an AI ad, quota 15
                    return self.send_json(pj.tally())
                if u.path == "/api/editor":
                    return self.send_json(pj.editor())
                if u.path == "/api/jobs/list":
                    out = pj.jobs()
                    try:                           # one record per job (peeak_record.py): tab, phase, ready, started, build, revision
                        eng = engine()
                        rec = _fresh("peeak_record")
                        rec.attach(out.get("jobs") or [], rec.context(pj, eng, _fresh("peeak_cooking"), PREVIEWS, os.path.join(HERE, "notifications.json")))
                        out["engine"] = {k: eng.settings().get(k) for k in ("auto_builds", "auto_revisions", "max_jobs", "ai_jobs", "paused", "auto_prep")}
                        try:                       # prep on arrival (peeak_engine.intake_tick): prepping / prepped on the row
                            pv_ = {p.get("key"): p for p in eng.preps_view()}   # per job (its Notion page), not per code
                            for j in out.get("jobs") or []:
                                p = eng.prep_of(pv_, j)
                                if p:
                                    j["prep"] = {k: p.get(k) for k in ("state", "step", "ended")}
                                elif j.get("kind") == "new" and eng.prepped(j.get("code"), j.get("title")):
                                    j["prep"] = {"state": "done", "step": "Prepped: Start begins at the edit"}
                        except Exception:
                            pass
                        try:                       # AI jobs' own state (peeak_ai.py) on their rows
                            aiv = {a.get("code"): a for a in _fresh("peeak_ai").view()}
                            for j in out.get("jobs") or []:
                                if j.get("code") in aiv:
                                    j["ai_state"] = {k: aiv[j["code"]].get(k) for k in ("state", "step", "spent", "cap")}
                        except Exception:
                            pass
                    except Exception as e:
                        out["record_error"] = f"{e.__class__.__name__}: {e}"
                    return self.send_json(out)
                if u.path == "/api/requests":
                    return self.send_json({"requests": pj.requests(40), "listening": pj.listeners()})
                try:
                    return self.send_json({"ok": True, "users": pj.find_users(q.get("q", ""))})
                except Exception as e:
                    return self.send_json({"ok": False, "error": str(e)})
            if u.path == "/api/debug":
                return self.send_json(debug_info(q.get("name")))
            if u.path == "/api/sprite":
                pdir = safe_project(q["name"])
                meta = sprite(pdir, load_index(pdir), q["timeline"])
                return self.send_json(dict(meta, url=f"/sprite/{quote(q['name'], safe='')}/{meta['file']}?m={meta['mtime']}"))
            if u.path.startswith("/sprite/"):
                parts = [unquote(x) for x in u.path.split("/")[2:]]
                pdir = safe_project(parts[0])
                if len(parts) != 2 or not re.fullmatch(r"sprite_[\w-]+\.jpg", parts[1]) or not os.path.isfile(os.path.join(pdir, parts[1])):
                    raise FileNotFoundError(parts[-1])
                return self.send_file(os.path.join(pdir, parts[1]), "image/jpeg")
            if u.path == "/api/projects":
                # 2026-11-23 ("runs smoothly"): each project is read again only when its index.json or notes.json changed
                # (it re-read ~9 MB of index files on every call: 0.5-0.8 s)
                out = []
                if os.path.isdir(PREVIEWS):
                    for n in sorted(os.listdir(PREVIEWS)):
                        pdir = os.path.join(PREVIEWS, n)
                        ip, np_ = os.path.join(pdir, "index.json"), os.path.join(pdir, "notes.json")
                        try:
                            key = (os.path.getmtime(ip), os.path.getmtime(np_) if os.path.exists(np_) else 0)
                        except OSError:
                            continue
                        hit = _PROJ_CACHE.get(n)
                        if not hit or hit[0] != key:
                            try:
                                idx = load_index(pdir)
                                notes = load_notes(pdir)
                                hit = (key, {"name": n, "rendered": idx.get("rendered"), "timelines": idx.get("order") or list(idx["timelines"]),
                                             "open": sum(1 for x in notes if isinstance(x, dict) and x.get("status") != "done")})
                            except Exception:   # one unreadable index.json: that project is left out, never the whole list
                                continue
                            _PROJ_CACHE[n] = hit
                        out.append(dict(hit[1]))
                out.sort(key=lambda p: p["rendered"] or "", reverse=True)
                return self.send_json(out)
            if u.path == "/api/notes/history":     # the player's History tab: every note on this job, every version (archived too)
                return self.send_json(notes_history(q.get("project") or ""))
            if u.path == "/api/project":
                pdir = safe_project(q["name"])
                idx = load_index(pdir)
                idx["notes"] = load_notes(pdir)
                idx["autofix"] = autofix_state(q["name"])
                idx["prev"] = prev_info(pdir, q["name"])
                idx.pop("project_dir", None)
                return self.send_json(idx)
            if u.path == "/api/markers":
                pdir = safe_project(q["name"])
                return self.send_json(markers(pdir, load_index(pdir)))
            if u.path == "/api/jobs":
                return self.send_json({k: job_view(RUN.get(k)) for k in ("export", "warnfix", "post", "batch", "edit")})
            if u.path == "/api/ask":               # Ask peeak. (peeak_editor_ai.py): this video's conversation with the AI editor
                try:
                    pdir = safe_project(q.get("name"))
                except FileNotFoundError:
                    return self.send_json({"error": "no such project"}, 404)
                return self.send_json(_fresh("peeak_editor_ai").view(pdir, os.path.basename(pdir)))
            if u.path == "/api/notion/mcp":       # peeak.'s own Notion sign-in (peeak_notion_mcp.py): connected or not
                return self.send_json(_fresh("peeak_notion_mcp").status())
            if u.path == NOTION_CALLBACK:         # Notion's consent page sends the browser back here
                import html
                qs = parse_qs(u.query)
                try:
                    if qs.get("error"):
                        raise RuntimeError(f"Notion said: {qs['error'][0]}")
                    _fresh("peeak_notion_mcp").finish(qs.get("code", [""])[0], qs.get("state", [""])[0])
                    msg, ok = "peeak. is connected to Notion. You can close this tab.", True
                except Exception as e:
                    msg, ok = f"Not connected: {e}", False
                b = (f"<!doctype html><meta charset=utf-8><title>peeak. · Notion</title><body style='font:16px system-ui;background:#16181d;"
                     f"color:#e8e8e8;display:grid;place-items:center;height:90vh'><p>{'✓' if ok else '✗'} {html.escape(msg)}</p>").encode("utf-8")
                self.send_response(200 if ok else 400)
                self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(b)))
                self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(b)
                return
            if u.path == "/api/appdata/export" and self.client_address[0] == "127.0.0.1":
                # 2026-11-24: a peeak. started from inside the Claude app saves %APPDATA%\peeak into the app's private copy
                # (Windows packaged-app redirect); this copies what this process sees to PEEAK\cache\appdata_export
                import shutil
                src = os.path.join(os.environ.get("APPDATA") or "", "peeak")
                dst = os.path.join(HERE, "cache", "appdata_export")
                shutil.rmtree(dst, ignore_errors=True)
                shutil.copytree(src, dst, ignore=shutil.ignore_patterns("webview", "*.tmp", "notion.json", "telegram.json",
                                                                       "notion_mcp.json", "connections.json", "auto_connections.json"))
                return self.send_json({"ok": True, "from": src, "to": dst, "files": sorted(os.listdir(dst))})
            if u.path == "/api/diagnose" and self.client_address[0] == "127.0.0.1":   # peeak.'s self-diagnosis (peeak_diagnose.py)
                eng = engine()
                res = _fresh("peeak_diagnose").collect(list(ERRS), dict(eng._RT), eng.settings(), app_version())
                return self.send_json({k: v for k, v in res.items() if k != "facts"} if q.get("short") else res)
            if u.path == "/api/memory":            # persistent memory (peeak_memory.py): one job's, or the jobs and the newest events
                pm = _fresh("peeak_memory")
                c = q.get("code") or ""
                if c:
                    if not pm._code(c):
                        return self.send_json({"error": "a job code like CR-052 is needed"}, 400)
                    t_ = q.get("title") or None        # the job's Notion name or project: its batch's memory (2026-12-04)
                    return self.send_json(dict(pm.job(c, t_), digest=pm.digest(c, title=t_)))
                return self.send_json({"jobs": pm.jobs(), "feed": pm.feed(40), "journal": pm.claude_memory_dir()})
            if u.path == "/api/lessons":           # Setup ▸ What peeak. learned (peeak_learn.py)
                return self.send_json(_fresh("peeak_learn").view())
            if u.path == "/api/control":           # the Control panel: what needs you, what's ready, what's working (peeak_control.py)
                pj, eng, rec = start_screen(), engine(), _fresh("peeak_record")
                jl = pj.jobs()
                try:
                    rec.attach(jl.get("jobs") or [], rec.context(pj, eng, _fresh("peeak_cooking"), PREVIEWS, os.path.join(HERE, "notifications.json")))
                except Exception:
                    pass
                st = eng.status_view(pj)
                runs = {k: job_view(RUN.get(k)) for k in ("export", "post", "batch")}
                try:
                    ck = cooking_payload().get("items") or []
                except Exception:
                    ck = []
                try:
                    aiv = _fresh("peeak_ai").view()
                except Exception:
                    aiv = []
                stopped = []                       # rounds and builds that stopped without a question: "Run again"
                try:
                    est = eng._state()
                    for kind, rows in (("revision", est.get("revisions") or {}), ("build", est.get("builds") or {})):
                        for key, r in rows.items():
                            if r.get("state") == "failed" and r.get("code") and str(r.get("ended") or "") >= time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 3 * 86400))                                     and (str(r.get("step") or "").startswith(("Stopped", "Didn't run", "Paused"))
                                                                               or not (r.get("result") or {}).get("needs_you")):
                                stopped.append({"kind": kind, "key": key, "code": r.get("code"), "step": r.get("step"), "ended": r.get("ended")})
                except Exception:
                    pass
                try:
                    speed = eng.notes_times()
                except Exception:
                    speed = []
                out = _fresh("peeak_control").build(st, st.get("questions") or [], jl.get("jobs") or [], runs, ck,
                                                    (notifier().feed(6) or {}).get("items") or [], st.get("night"), aiv, stopped,
                                                    speed, morning_check())
                out["health"] = eng.health() if hasattr(eng, "health") else {}   # the Notion and Frame.io checks (2026-11-26)
                return self.send_json(out)
            if u.path == "/api/ai":                # the AI jobs peeak. knows about (peeak_ai.py)
                return self.send_json({"ok": True, "jobs": _fresh("peeak_ai").view(), "on": engine().settings().get("ai_jobs")})
            if u.path == "/api/job":               # one job's record (peeak_record.py), e.g. /api/job?code=CR-052
                pj, eng, rec = start_screen(), engine(), _fresh("peeak_record")
                code = (q.get("code") or "").strip().upper()
                jobs = [j for j in (pj.jobs().get("jobs") or []) if j.get("code") == code]
                if not jobs:
                    return self.send_json({"error": f"no job {code} in the list"}, 404)
                recs = rec.attach(jobs, rec.context(pj, eng, _fresh("peeak_cooking"), PREVIEWS, os.path.join(HERE, "notifications.json")))
                if q.get("title"):                 # two batches of one code: the title (its batch) says which
                    jobs = [j for j in jobs if jkey().same(j.get("title"), q["title"])] or jobs
                return self.send_json(dict(jobs[0], record=jkey().find(recs, jobs[0].get("title"), code)))
            if u.path == "/api/batch/candidates":
                return self.send_json({"ok": True, "jobs": batch_candidates(), "running": job_view(RUN.get("batch"))})
            if u.path == "/api/capcut":
                return self.send_json({"open": capcut_running()})
            if u.path == "/api/warnfix/list":
                return self.send_json(warnfix_list(q["name"]))
            if u.path == "/api/export/plan":      # where the export would go, both ways, from the tool's own dry runs
                safe_project(q["name"])
                plans = export_plans(q["name"], q["timeline"])
                for o in (plans.get("options") or {}).values():
                    o.pop("args", None)
                return self.send_json(plans)
            if u.path == "/api/update":           # the update state (no network): Customization ▸ Updates
                return self.send_json(updater().status(HERE))
            if u.path == "/api/export/compare":   # the side-by-side stills of the last export's differences (only those files)
                r = (RUN.get("export") or {}).get("result") or {}
                imgs = [m.get("image") for m in ((r.get("match") or {}).get("moments") or [])]
                for a in r.get("also_filed") or []:
                    imgs += [m.get("image") for m in ((a.get("match") or {}).get("moments") or [])]
                try:
                    f = imgs[int(q.get("i", "-1"))]
                except (ValueError, IndexError):
                    f = None
                if not f or not os.path.isfile(f):
                    return self.send_json({"error": "no such still"}, 404)
                return self.send_file(f, "image/png")
            if u.path == "/api/compare":
                ia, ib = load_index(safe_project(q["a"])), load_index(safe_project(q["b"]))
                if q["timeline"] not in ia["timelines"] or q["timeline"] not in ib["timelines"]:
                    return self.send_json({"error": "timeline missing in one version"}, 404)
                return self.send_json(compare(ia, ib, q["timeline"]))
            if u.path == "/api/wave":
                pdir = safe_project(q["name"])
                return self.send_json(wave(pdir, load_index(pdir), q["timeline"]))
            if u.path == "/api/words":
                pdir = safe_project(q["name"])
                return self.send_json(words(load_index(pdir), q["timeline"]))
            if u.path == "/api/references":
                pdir = safe_project(q["name"])
                idx = load_index(pdir)
                job, links = job_folder(idx), []
                brief = os.path.join(job, "_analysis", "BRIEF.md") if job else None
                if brief and os.path.isfile(brief):
                    links = list(dict.fromkeys(re.findall(r"https?://(?:www\.|m\.)?(?:facebook\.com|fb\.watch|instagram\.com|tiktok\.com|youtube\.com|youtu\.be)/[^\s)>\]\"']+",
                                                          open(brief, encoding="utf-8").read())))
                return self.send_json({"files": [{"id": r["id"], "name": r["name"], "mb": round(r["size"] / 1e6, 1)} for r in references(idx)],
                                       "links": links, "drop_folder": os.path.join(job, "REFERENCE") if job else None})
            if u.path.startswith("/ref/"):
                parts = [unquote(x) for x in u.path.split("/")[2:]]
                idx = load_index(safe_project(parts[0]))
                r = next((x for x in references(idx) if str(x["id"]) == parts[1]), None)
                if not r:
                    raise FileNotFoundError(parts[1])
                return self.send_file(r["path"], REF_TYPES.get(os.path.splitext(r["path"])[1].lower(), "application/octet-stream"))
            if u.path == "/api/settings":
                y = S("framing.safe_y_px", (285, 1635))
                return self.send_json({"safe_y": list(y) if isinstance(y, (list, tuple)) else [285, 1635],
                                       "hook_top_min": S("hook.box_top_px_min", 285), "caption_max": S("caption.line_max_px", 980),
                                       "canvas": [1080, 1920]})
            if u.path.startswith("/media/"):
                parts = [unquote(x) for x in u.path.split("/")[2:]]
                pdir = safe_project(parts[0])
                if len(parts) != 2 or not parts[1].lower().endswith(".mp4") or parts[1] not in os.listdir(pdir):
                    raise FileNotFoundError(parts[-1][:120])   # only an .mp4 that is right in this project's folder
                f = os.path.realpath(os.path.join(pdir, parts[1]))
                if not f.startswith(pdir + os.sep) or not os.path.isfile(f):
                    raise FileNotFoundError(parts[1][:120])
                return self.send_file(f, "video/mp4")
            self.send_json({"error": "not found"}, 404)
        except (KeyError, FileNotFoundError, IndexError) as e:
            record_error(self, e)
            self.send_json({"error": f"not found: {e}"}, 404)
        except ValueError as e:                # a bad query value (?n=abc) or an unreadable path: the asker's to fix
            record_error(self, e)
            self.send_json({"error": f"{e.__class__.__name__}: {str(e)[:200]}"}, 400)
        except (subprocess.SubprocessError, OSError) as e:     # e.g. ffmpeg failed on a sprite
            record_error(self, e)
            self.send_json({"error": f"{e.__class__.__name__}: {str(e)[:200]}"}, 500)

    def _post(self):
        u = urlparse(self.path)
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if size > (4 << 20):                   # read it off the line first (up to 64 MB), so the 413 arrives cleanly
                left = min(size, 64 << 20)
                while left > 0:
                    chunk = self.rfile.read(min(left, 1 << 20))
                    if not chunk:
                        break
                    left -= len(chunk)
                return self.send_json({"error": "too big"}, 413)
            try:
                body = json.loads(self.rfile.read(size) or b"{}")
            except (ValueError, RecursionError):
                return self.send_json({"error": "the body isn't valid JSON"}, 400)
            if not isinstance(body, dict):
                return self.send_json({"error": "the body must be a JSON object"}, 400)
            if u.path == "/api/debug/report":     # the debug panel's "Save for Claude"; not tied to a project
                return self.send_json(save_report(body))
            if u.path in ("/api/notion/mcp/connect", "/api/notion/mcp/disconnect"):   # Setup's Connect Notion (no key, no admin)
                nm = _fresh("peeak_notion_mcp")
                if u.path.endswith("disconnect"):
                    nm.disconnect()
                    return self.send_json({"ok": True})
                try:
                    url = nm.start(f"http://127.0.0.1:{OPT.get('port') or 8765}{NOTION_CALLBACK}")
                except Exception as e:
                    return self.send_json({"ok": False, "error": str(e)[:300]}, 502)
                import webbrowser
                webbrowser.open(url)              # Notion's own consent page, in the default browser (never in peeak.)
                return self.send_json({"ok": True})
            if u.path in ("/api/editor", "/api/jobs/request", "/api/jobs/cancel", "/api/notion/key"):   # the start screen
                pj = start_screen()
                try:
                    if u.path == "/api/editor":
                        if body.get("clear") is True:      # the setup's "not you?" with nobody saved before the pick
                            return self.send_json(pj.clear_editor(run_tool, TOOLS))
                        return self.send_json(pj.set_editor(run_tool, TOOLS, body.get("name"), body.get("id"), body.get("email")))
                    if u.path == "/api/jobs/request":
                        # Start job builds in peeak. itself now (user, 2026-11-23: no BETA-01 tab, one worker per job)
                        if body.get("kind") == "start_job" and engine().settings().get("engine_start", True):
                            return self.send_json(engine().queue_build(body.get("job") or {}))
                        return self.send_json(pj.request(body.get("kind"), body.get("job"), body.get("ask")))
                    if u.path == "/api/jobs/cancel" and body.get("code"):
                        # which job: its Notion page (key) or name (title); the code alone only while one batch waits
                        return self.send_json(engine().cancel_build(str(body.get("code")), body.get("title"), body.get("key")))
                    if u.path == "/api/jobs/cancel":
                        return self.send_json(pj.cancel(body.get("file")))
                    return self.send_json(pj.set_key(body.get("key")))      # the key itself is never sent back
                except Exception as e:
                    return self.send_json({"ok": False, "error": str(e)})
            if u.path == "/api/media/library":    # Setup ▸ B-roll ▸ Remove on the library from settings (2026-12-14)
                if body.get("clear") is not True:
                    return self.send_json({"ok": False, "error": "send {\"clear\": true}"}, 400)
                _fresh_paths().clear_library()
                return self.send_json({"ok": True})
            if u.path == "/api/media/picskey":    # Setup ▸ B-roll ▸ Pics.io key: saved, never sent back (2026-12-14)
                return self.send_json(_fresh("peeak_media").save_pics_key(body.get("key")))
            if u.path in ("/api/media/reveal", "/api/media/picsio/get", "/api/media/folders"):   # the Media tab, Setup
                pm = media()
                if u.path == "/api/media/folders":
                    return self.send_json(pm.set_folders(body.get("folders")))
                if u.path == "/api/media/reveal":
                    return self.send_json(pm.reveal(body.get("ref")))
                return self.send_json(pm.picsio_get(run_tool, TOOLS, body.get("id")))
            if u.path == "/api/update":           # Check now, Download, Restart and update, auto on/off, GitHub CLI and sign-in
                pu, act = updater(), body.get("action")
                if act == "check":
                    return self.send_json(pu.check(HERE, force=True))
                if act == "download":
                    return self.send_json(pu.download(HERE))
                if act == "auto":
                    pu.set_auto(bool(body.get("on")))
                    return self.send_json(pu.status(HERE))
                if act == "get_gh":
                    return self.send_json(pu.get_gh())
                if act == "sign_in":
                    return self.send_json(pu.sign_in())
                if act == "install":
                    with RUN_LOCK:
                        busy = [k for k, v in RUN.items() if isinstance(v, dict) and v.get("state") == "running"]
                    busy += [f"Claude {w.get('what')}" + (f" for {w.get('job')}" if w.get("job") else "")
                             for w in worker().running()]          # a Claude run too (friends' bug report, 2026-12-01)
                    if busy:
                        return self.send_json({"ok": False, "error": f"wait for the {busy[0]} to finish first"}, 409)
                    q_ = APP.get("quit")
                    r = pu.install(HERE, (lambda: threading.Timer(1.0, q_).start()) if q_ else None)
                    return self.send_json(r, 200 if r.get("ok") else 409)
                return self.send_json({"error": "unknown action"}, 400)
            if u.path == "/api/batch":            # Batch export: the jobs (and hooks) picked in the menu, one after another
                cands = {c["project"]: c for c in batch_candidates()}
                items = []
                for it in (body.get("items") or [])[:30]:
                    p = it.get("project")
                    try:
                        idx = load_index(safe_project(p))
                    except Exception:
                        continue
                    hooks = [t for t in (it.get("timelines") or (cands.get(p) or {}).get("go") or []) if t in idx["timelines"]]
                    if hooks:
                        items.append({"project": p, "code": job_code(p) or p, "title": (cands.get(p) or {}).get("title") or p,
                                      "timelines": hooks, "state": "waiting", "filed": {}})
                if not items:
                    return self.send_json({"error": "pick at least one job with hooks"}, 400)
                try:
                    j = start_job("batch", items[0]["project"], batch_job, items=items, at=0)
                except RuntimeError as e:
                    return self.send_json({"error": str(e)}, 409)
                return self.send_json(job_view(j))
            if u.path in ("/api/batch/skip", "/api/batch/stop"):   # skip the job it waits on, or stop the whole batch
                j = RUN.get("batch") or {}
                if j.get("state") != "running":
                    return self.send_json({"ok": False, "error": "no batch is running"}, 409)
                if u.path == "/api/batch/stop":
                    j["stop_all"] = True
                if j.get("stop_file"):
                    open(j["stop_file"], "w").close()
                j["stage"] = "Stopping…" if u.path == "/api/batch/stop" else "Skipping to the next job…"
                return self.send_json({"ok": True})
            if u.path == "/api/batch/folder":     # open one job's export folder from the last batch (only those)
                j = RUN.get("batch") or {}
                items = j.get("items") or []
                i = body.get("i")
                f = items[i].get("folder") if isinstance(i, int) and 0 <= i < len(items) else None
                if not f or not os.path.isdir(f):
                    return self.send_json({"error": "no folder for that job yet"}, 404)
                os.startfile(f)
                return self.send_json({"ok": True})
            if u.path == "/api/batch/uploaded":   # "Uploaded" for one job of the batch, or all of them: the posted dates
                j = RUN.get("batch") or {}
                items = j.get("items") or []
                pick = body.get("i")
                idxs = [pick] if isinstance(pick, int) else [k for k, it in enumerate(items) if it.get("filed")]
                out = []
                for k in idxs:
                    if 0 <= k < len(items) and items[k].get("filed") and not items[k].get("uploaded"):
                        r = engine().mark_posted_code(items[k]["code"], title=items[k].get("project") or items[k].get("title"))
                        items[k]["uploaded"] = time.strftime("%H:%M:%S")
                        out.append({"i": k, "code": items[k]["code"], "title": items[k]["title"], "notion": r.get("notion")})
                return self.send_json({"ok": True, "marked": out})
            if u.path == "/api/export/stop":      # Stop waiting: the tool sees the stop file within 3 s and ends without filing
                j = RUN.get("post") if body.get("kind") == "post" else RUN.get("export")
                j = j or {}
                if j.get("state") != "running" or not j.get("stop_file"):
                    return self.send_json({"ok": False, "error": "no export is waiting"}, 409)
                open(j["stop_file"], "w").close()
                j["stage"] = "Stopping…"
                return self.send_json({"ok": True})
            if u.path == "/api/export/file":      # the Export done page: the file the last export made (only that one)
                j = RUN.get("export") or {}
                p = ((j.get("result") or {}).get("path") or "") if j.get("state") == "done" else ""
                if not p or not os.path.isfile(p):
                    return self.send_json({"ok": False, "error": "no exported file to show"}, 404)
                act = body.get("action")
                if act == "reveal":
                    subprocess.Popen(["explorer", "/select,", os.path.normpath(p)])
                elif act == "play":
                    os.startfile(p)
                st = os.stat(p)
                return self.send_json({"ok": True, "path": p, "folder": os.path.dirname(p), "name": os.path.basename(p), "bytes": st.st_size,
                                       "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))})
            if u.path == "/api/frameio/autofix":  # switch the Frame.io auto-fix on or off
                return self.send_json(fio_auto_set(bool(body.get("on"))))
            if u.path == "/api/engine/settings":  # max jobs 1-10, upload mode, keep awake, the revision wait, auto revisions
                return self.send_json({"ok": True, "settings": engine().set_settings(body.get("settings") or {})})
            if u.path in ("/api/telegram", "/api/telegram/test", "/api/telegram/on", "/api/telegram/ask_test"):   # Setup ▸ Phone pings (Telegram)
                tg = _fresh("peeak_telegram")
                try:
                    if u.path == "/api/telegram/ask_test":   # a sample question with buttons, to try answering from the phone
                        tg.ensure_listener()
                        return self.send_json(tg.ask_test())
                    if u.path == "/api/telegram/test":
                        return self.send_json(tg.test())
                    if u.path == "/api/telegram/on":
                        return self.send_json({"ok": True, "telegram": tg.set_on(bool(body.get("on")))})
                    return self.send_json(tg.set_token(body.get("token") or ""))
                except Exception as e:
                    return self.send_json({"ok": False, "error": str(e)[:200]})
            if u.path == "/api/frameio/read":     # the engine: read one Frame.io share link's comments in peeak.'s own window
                f = APP.get("frameio_read")
                if not f:
                    return self.send_json({"error": "only the peeak. app can read Frame.io (not the plain server)"}, 400)
                link = (body.get("link") or "").strip()
                if not re.match(r"^https://(f\.io|next\.frame\.io|app\.frame\.io)/", link):
                    return self.send_json({"error": "a Frame.io share link (https://f.io/...) is needed"}, 400)
                return self.send_json(f(link))
            if u.path == "/api/worker/signin":    # Setup ▸ Sign in to Claude: a console with "claude auth login" (the user signs in)
                return self.send_json(worker().sign_in())
            if u.path == "/api/worker/switch":    # Setup ▸ Switch Claude account: sign out, then the same sign-in window
                return self.send_json(worker().switch_account())
            if u.path == "/api/engine/sync":      # sync Notion now (no waiting for the minute)
                return self.send_json(engine().sync(start_screen(), force=True))
            if u.path in ("/api/ai/quote", "/api/ai/approve", "/api/ai/go", "/api/ai/finished", "/api/ai/decline", "/api/ai/folder"):   # AI jobs (peeak_ai.py)
                ai, s = _fresh("peeak_ai"), engine().settings()
                if u.path == "/api/ai/quote":
                    code = str(body.get("code") or "").strip().upper()
                    job, err = quote_job(start_screen().jobs().get("jobs") or [], code, body.get("title"), body.get("url"))
                    if not job:
                        return self.send_json({"error": err}, 409 if "two batches" in err else 404)
                    if not (job.get("ai") or ai.is_ai(job.get("title"))):
                        return self.send_json({"error": f"{code} isn't an AI job: it's a clip job for BETA 0.05"}, 400)
                    res = ai.quote(job, s)
                    if res.get("ok"):              # its own Claude tab too, from the AI ads' mother tab (2026-11-27, job_tab)
                        try:
                            start_screen().request("job_tab", dict(job, ai=True))
                        except Exception:
                            pass
                    return self.send_json(res)
                key = str(body.get("key") or "")
                if u.path == "/api/ai/approve":
                    return self.send_json(ai.approve(key, body.get("cap"), s))
                if u.path == "/api/ai/go":
                    return self.send_json(ai.go_on(key, s))
                if u.path == "/api/ai/finished":   # the job's own Claude tab finished it: its FULL videos are the result
                    return self.send_json(ai.finished(key, str(body.get("title") or "") or None))
                if u.path == "/api/ai/decline":
                    return self.send_json(ai.decline(key))
                f = ai.folder_of(key)
                if not f:
                    return self.send_json({"error": "no folder for that AI job yet"}, 404)
                os.startfile(f)
                return self.send_json({"ok": True})
            if u.path in ("/api/edit/preview", "/api/edit"):   # peeak.'s own editing: nudge clips, see the change, apply to V1
                try:
                    if u.path == "/api/edit/preview":
                        return self.send_json(edit_preview(body))
                    name, ops, args, lines = edit_plan(body)
                except FileNotFoundError:
                    return self.send_json({"error": "no such project"}, 404)
                except ValueError as e:
                    return self.send_json({"error": str(e)}, 400)
                if capcut_running():
                    return self.send_json({"error": "Close CapCut first: the edits go into the project V1 and CapCut open can overwrite them"}, 409)
                code = engine_on(name)
                if code:
                    return self.send_json({"error": f"peeak.'s engine is working on {code}: edit it when that's done"}, 409)
                try:
                    j = start_job("edit", name, edit_job, args=args, lines=lines)
                except RuntimeError as e:
                    return self.send_json({"error": str(e)}, 409)
                return self.send_json(job_view(j))
            if u.path == "/api/library/add":      # the media bin's Add here: one writer of V1 at a time, so an "edit" job
                try:
                    name, info = libadd_plan(body)
                except FileNotFoundError:
                    return self.send_json({"error": "no such project"}, 404)
                except ValueError as e:
                    return self.send_json({"error": str(e)}, 400)
                if capcut_running():
                    return self.send_json({"error": "Close CapCut first: the clip goes into the project V1 and CapCut open can overwrite it"}, 409)
                code = engine_on(name)
                if code:
                    return self.send_json({"error": f"peeak.'s engine is working on {code}: add it when that's done"}, 409)
                try:
                    j = start_job("edit", name, libadd_job, what="add", **info)
                except RuntimeError as e:
                    return self.send_json({"error": str(e)}, 409)
                return self.send_json(job_view(j))
            if u.path in ("/api/ask", "/api/ask/clear"):   # Ask peeak.: a question (read-only) or a change in V1 ("do")
                try:
                    pdir = safe_project(body.get("project"))
                except FileNotFoundError:
                    return self.send_json({"error": "no such project"}, 404)
                ea, name = _fresh("peeak_editor_ai"), os.path.basename(pdir)
                if u.path == "/api/ask/clear":
                    return self.send_json(ea.clear(pdir, name))
                idx = load_index(pdir)
                tl = body.get("timeline")
                if tl not in idx["timelines"]:
                    return self.send_json({"error": "no such timeline"}, 400)
                t = idx["timelines"][tl]
                try:
                    fr = max(0, min(int(t.get("frames") or 1) - 1, int(body.get("frame") or 0)))
                except (TypeError, ValueError):
                    return self.send_json({"error": "frame must be a number"}, 400)
                code = job_code(name)
                info = {"code": code, "folder": job_folder(idx), "timeline": tl, "frame": fr, "tc": tc(fr, t["fps"]), "fps": t["fps"],
                        "context": context(idx, tl, fr), "port": OPT["port"]}

                def blocked():
                    if capcut_running():
                        return "Close CapCut first: peeak. changes the project in V1 and CapCut open can overwrite it"
                    e = engine()
                    busy = [b for b in e.builds_view() if b.get("state") == "working" and b.get("code") == code]
                    busy += [r for r in e.revision_view() if r.get("state") == "working" and r.get("code") == code]
                    return f"peeak.'s engine is working on {code} right now: try again when it's done" if busy else None
                r = ea.ask(pdir, name, info, body.get("text"), body.get("mode") or "ask", blocked=blocked)
                return self.send_json(r, 200 if r.get("ok") else 409)
            if u.path == "/api/lessons/delete":    # a wrong lesson: gone, and no build reads it again
                lid = str(body.get("id") or "")
                if not re.fullmatch(r"[0-9a-f]{8}", lid):
                    return self.send_json({"error": "a lesson id is needed"}, 400)
                return self.send_json({"ok": _fresh("peeak_learn").delete(lid)})
            if u.path == "/api/cache/clean":       # Setup ▸ Background ▸ Clean now (peeak_cache.py), or a dry run
                pc_ = _fresh("peeak_cache")
                return self.send_json(pc_.clean(engine().settings()["cache_keep_days"], dry=bool(body.get("dry"))))
            if u.path == "/api/engine/night/seen":   # the morning summary card: Got it
                return self.send_json(engine().night_seen())
            if u.path == "/api/engine/nudge":     # the user came back to peeak.: read Notion soon if the last read is over 2 min old
                return self.send_json(engine().nudge(str(body.get("why") or "focus")[:40], (0,), 120))
            if u.path == "/api/notify":           # a notification from a tool (Claude's sessions use notify.py): it shows within 5 s
                if not body.get("title"):
                    return self.send_json({"error": "a title is needed"}, 400)
                p = notifier().post(body["title"], body.get("text") or "", body.get("level") or "info", body.get("job"), body.get("project"),
                                    body.get("src") or "tool", body.get("chime"))
                return self.send_json({"ok": True, "queued": os.path.basename(p)})
            if u.path == "/api/app/restart" and self.client_address[0] == "127.0.0.1":
                return self.send_json(*restart_app(body.get("force")))
            if u.path == "/api/app/focus":        # a second launch of peeak.exe: bring the open window forward
                f = APP.get("focus")
                if f:
                    threading.Thread(target=f, daemon=True).start()
                return self.send_json({"ok": bool(f)})
            if u.path == "/api/download":         # Phase 2: a Drive file through the user's signed-in browser (headless builds ask here)
                dl = _fresh("peeak_download")
                st = engine().settings()
                extra = [st.get("downloads_dir") or ""]
                return self.send_json(dl.download(body.get("file_id"), body.get("name"), body.get("size"), body.get("dest"),
                                                  int(body.get("timeout") or 1800), extra, st.get("chrome_profile") or "Default"))
            if u.path == "/api/download/batch":   # roadmap 1.3: a job's files, 3 at a time: {"files": [{file_id, name, size, dest}]}
                dl = _fresh("peeak_download")
                st = engine().settings()
                return self.send_json(dl.download_many(body.get("files"), int(body.get("timeout") or 1800), [st.get("downloads_dir") or ""],
                                                       st.get("chrome_profile") or "Default", st.get("downloads_at_once") or dl.AT_ONCE))
            if u.path.startswith("/api/standing/"):  # add / update / delete a standing answer, the always-ask list
                S, call = _fresh("peeak_standing"), u.path.rsplit("/", 1)[-1]
                if call == "add":
                    return self.send_json(S.add(body.get("when"), body.get("answer"), body.get("scope") or "all", body.get("value")))
                if call == "update":
                    return self.send_json(S.update(body.get("id"), **{k: body[k] for k in ("when", "answer", "scope", "value") if k in body}))
                if call == "delete":
                    return self.send_json(S.delete(body.get("id")))
                if call == "always":
                    return self.send_json(S.set_always(body.get("items")))
                return self.send_json({"error": "standing calls: add, update, delete, always"}, 404)
            if u.path == "/api/setup/wizard":      # the first-run setup writes each change as it happens (peeak_wizard.py)
                try:
                    return self.send_json(dict(_fresh("peeak_wizard").update(body), ok=True))
                except (ValueError, TypeError) as e:
                    return self.send_json({"ok": False, "error": str(e)}, 400)
            if u.path == "/api/autosetup":         # "Let Claude handle it": library, connections, defaults, in the background
                with _AUTOSET_LOCK:
                    # once done, it isn't run again because the checklist was drawn again (2026-12-04: every redraw wiped the
                    # rows and asked Claude about the connections again); {"again": true} runs it again on purpose
                    start = AUTOSET.get("state") not in ("running", "done") or body.get("again") is True
                    if start:
                        AUTOSET.update(state="running", steps={}, started=time.strftime("%Y-%m-%d %H:%M:%S"))
                if start:
                    threading.Thread(target=autosetup_job, name="autosetup", daemon=True).start()
                    time.sleep(0.2)
                return self.send_json(dict(AUTOSET))
            if u.path == "/api/notion/findme":     # the welcome: find the editor in Notion by name (peeak.'s background Claude)
                return self.send_json(engine().find_me(body.get("name")))
            if u.path == "/api/notion/views":      # Setup ▸ Find my job boards: the Notion views, found by peeak.'s own Claude
                return self.send_json(engine().find_views(force=True))
            if u.path == "/api/setup/workdir":     # Setup ▸ Job folders: where this PC's job folders go
                try:
                    return self.send_json(dict(_fresh_paths().set_work(body.get("path")), ok=True))
                except ValueError as e:
                    return self.send_json({"ok": False, "error": str(e)})
            if u.path == "/api/engine/close":      # a waiting or stopped Frame.io round whose comments were fixed another way
                if not body.get("key"):
                    return self.send_json({"error": "key is needed"}, 400)
                return self.send_json(engine().close_round(str(body["key"])[:200], str(body.get("why") or "Closed by hand")[:200]))
            if u.path == "/api/engine/rerun":      # a stopped round or build: run it again from the start
                if body.get("kind") not in ("revision", "build") or not body.get("key"):
                    return self.send_json({"error": "kind (revision or build) and key are needed"}, 400)
                return self.send_json(engine().rerun(body["kind"], str(body["key"])[:200]))
            if u.path == "/api/engine/answer":     # the user's answer to a "needs you": kept, maybe saved, then the work runs again
                return self.send_json(engine().answer(body.get("kind"), body.get("key"), body.get("answer"), bool(body.get("always")),
                                                      body.get("scope") or "all", body.get("value")))
            if u.path == "/api/shortlist":         # B-roll shortlist: the library's best clips per line, one contact sheet each
                lines = body.get("lines") if isinstance(body.get("lines"), list) else [body.get("line")]
                return self.send_json(_fresh("peeak_shortlist").shortlist(body.get("code"), lines, body.get("k") or 6))
            if u.path.startswith("/api/stock/"):   # free stock for headless runs (PR-ENGINE-01 step 5): Pexels, Pixabay, Mixkit only
                st = _fresh("peeak_stock")
                call, rd = u.path.rsplit("/", 1)[-1], APP.get("page_read")
                if call == "search":
                    return self.send_json(st.search(body.get("site"), body.get("query"), rd))
                if call == "clip":
                    return self.send_json(st.clip(body.get("page"), rd))
                if call == "look":
                    return self.send_json(st.look(body.get("page"), body.get("code"), rd))
                if call == "download":
                    return self.send_json(st.download(body.get("page"), body.get("code"), body.get("file"), rd))
                return self.send_json({"error": "stock calls: search, clip, look, download"}, 404)
            if u.path == "/api/open_url":         # open a Notion or Frame.io page in the default browser (only those sites)
                url = (body.get("url") or "").strip()
                if not re.match(r"^https://(app\.notion\.com|www\.notion\.so|notion\.so|next\.frame\.io|f\.io)/[\w\-/?=&.%#]*$", url):
                    return self.send_json({"error": "only Notion and Frame.io links open from here"}, 400)
                import webbrowser
                webbrowser.open(url)
                return self.send_json({"ok": True})
            if u.path == "/api/post/folder":      # Approve & post's "Open folder": the folder the last post filed into (only that one)
                f = ((RUN.get("post") or {}).get("result") or {}).get("folder") or (RUN.get("post") or {}).get("folder")
                if not f or not os.path.isdir(f):
                    return self.send_json({"error": "no posted folder yet"}, 404)
                os.startfile(f)
                return self.send_json({"ok": True})
            if u.path not in PROJECT_POSTS:      # an unknown route: 404, not a 400 about a missing "project"
                return self.send_json({"error": "not found"}, 404)
            pdir = safe_project(body["project"])
            if u.path == "/api/engine/overrule":  # Decided for you ▸ Overrule: the other way becomes an open note on that project
                idx = load_index(pdir)
                tls = idx.get("order") or list(idx["timelines"])
                tl = body.get("timeline") if body.get("timeline") in idx["timelines"] else tls[0]
                what = str(body.get("what") or "").strip()[:400]
                if not what:
                    return self.send_json({"error": "which choice?"}, 400)
                fps = idx["timelines"][tl]["fps"]
                n = {"id": uuid.uuid4().hex[:8], "timeline": tl, "frame": 0, "tc": tc(0, fps), "scope": "all", "status": "open", "reply": "",
                     "text": f"Overrule a choice peeak. made for you: \"{what}\"" + (f" (its reason: {str(body.get('why'))[:300]})" if body.get("why") else "")
                             + ". Do it the other way.", "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                     "render": idx["timelines"][tl].get("rendered"), "source": "peeak. Decided for you"}
                with LOCK:
                    notes = load_notes(pdir)
                    notes.append(n)
                    save_notes(pdir, notes)
                return self.send_json({"ok": True, "note": n})
            if u.path == "/api/post":             # Approve & post: removed 2026-12-14 (the user: "really buggy"); Batch export stays
                return self.send_json({"error": "Approve & post was taken out of peeak. (1.0.29): use ⤓ Batch export on Home to export and name the videos"}, 410)
            if u.path == "/api/post/done":        # "Uploaded": the posted date in Job history, and the Notion page for the Status
                code = job_code(body["project"])
                return self.send_json(engine().mark_posted_code(code, title=body["project"]))   # this batch's job, not the code's
            if u.path in ("/api/export", "/api/warnfix"):   # long jobs run in the background; /api/jobs follows them
                try:
                    if u.path == "/api/export":
                        idx = load_index(pdir)
                        if body.get("timeline") not in idx["timelines"]:
                            return self.send_json({"error": "no such timeline"}, 400)
                        style = body.get("style") if body.get("style") in ("yours", "upload") else None
                        j = start_job("export", body["project"], export_job, timeline=body["timeline"], style=style,
                                      replace=bool(body.get("replace")))
                    else:
                        code = engine_on(body["project"])
                        if code:                   # warn_fix.py writes V1 in place: never under a round or build of the engine
                            return self.send_json({"error": f"peeak.'s engine is working on {code}: fix the warnings when that's done"}, 409)
                        keys = body.get("keys")
                        keys = "all" if keys in (None, "all") else [str(k) for k in keys][:500]
                        j = start_job("warnfix", body["project"], warnfix_job, keys=keys)
                except RuntimeError as e:
                    return self.send_json({"error": str(e)}, 409)
                return self.send_json(job_view(j))
            with LOCK:
                notes = load_notes(pdir)
                if u.path == "/api/notes/send":    # "Send to Claude": the open notes go to the watcher now, in one round
                    ids = body.get("ids")
                    sent = []
                    for n in notes:
                        if n.get("status") == "open" and (not ids or n["id"] in ids):
                            n["status"], n["status_at"] = "sent", time.strftime("%Y-%m-%d %H:%M:%S")
                            sent.append(n["id"])
                    if sent:
                        save_notes(pdir, notes)
                    return self.send_json({"ok": True, "sent": sent})
                if u.path == "/api/notes":
                    idx = load_index(pdir)
                    tl = body["timeline"]
                    fps = idx["timelines"][tl]["fps"]
                    fr = int(body["frame"])
                    n = {"id": uuid.uuid4().hex[:8], "timeline": tl, "frame": fr, "tc": tc(fr, fps),
                         "text": (body.get("text") or "").strip(), "scope": body.get("scope", "all"), "status": "open",
                         "reply": "", "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                         "render": idx["timelines"][tl].get("rendered"), "context": context(idx, tl, fr)}
                    if body.get("end_frame") not in (None, ""):
                        n["end_frame"] = int(body["end_frame"])
                        n["end_tc"] = tc(n["end_frame"], fps)
                    shapes = []
                    for s in (body.get("drawing") or [])[:40]:      # pen / arrow / box, points as fractions of the frame
                        pts = [[round(min(1, max(0, float(p[0]))), 4), round(min(1, max(0, float(p[1]))), 4)] for p in (s.get("points") or [])[:400]]
                        if s.get("type") in ("pen", "arrow", "box") and len(pts) >= 2:
                            shapes.append({"type": s["type"], "color": str(s.get("color") or "#ff3b30")[:16], "points": pts})
                    if shapes:
                        n["drawing"] = shapes
                        n["drawing_px"] = "points are fractions of the 1080x1920 frame: x * 1080, y * 1920"
                    if body.get("source"):
                        n["source"] = str(body["source"])[:300]
                    c = body.get("clip")
                    if isinstance(c, dict):         # the clip the user picked in the lanes, CapCut-style
                        keep = ("track", "track_name", "index", "of", "a", "b", "label", "src", "src_end", "seg", "volume", "speed")
                        n["clip"] = {k: c[k] for k in keep if k in c and isinstance(c[k], (int, float, str)) and len(str(c[k])) < 300}
                        if "a" in n["clip"] and "b" in n["clip"]:
                            n["clip"]["tc_in"], n["clip"]["tc_out"] = tc(int(n["clip"]["a"]), fps), tc(int(n["clip"]["b"]) - 1, fps)
                    if not n["text"]:
                        return self.send_json({"error": "empty note"}, 400)
                    notes.append(n)
                    save_notes(pdir, notes)
                    try:                    # the job's persistent memory: what the user asked for, where (peeak_memory.py)
                        _fresh("peeak_memory").record(job_code(body["project"]), "note", title=body["project"], text="The user's note on " + str(body.get("project")) + f" {tl} at {n['tc']}: {n['text']}")
                    except Exception:
                        pass
                    return self.send_json(n)
                if u.path == "/api/notes/update":
                    for n in notes:
                        if n["id"] == body["id"]:
                            if body.get("delete"):
                                notes.remove(n)
                            else:
                                for k in ("status", "text", "scope", "reply", "fixed_in"):
                                    if k in body:
                                        n[k] = body[k]
                                if "progress" in body:      # the auto-fix round as it goes: {step, of, text}, or null when done
                                    p = body["progress"]
                                    if isinstance(p, dict):
                                        n["progress"] = {"step": int(p.get("step") or 0), "of": int(p.get("of") or 0),
                                                         "text": str(p.get("text") or "")[:200], "at": time.strftime("%Y-%m-%d %H:%M:%S")}
                                    else:
                                        n.pop("progress", None)
                                if "status" in body:
                                    n["status_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                            save_notes(pdir, notes)
                            return self.send_json({"ok": True})
                    return self.send_json({"error": "no such note"}, 404)
                if u.path == "/api/autofix":    # the page's ⚡ Auto-fix switch for this project
                    write_json(os.path.join(pdir, "autofix.json"), {"on": bool(body.get("on")), "at": time.strftime("%Y-%m-%d %H:%M:%S")})
                    return self.send_json(autofix_state(body["project"]))
                if u.path == "/api/decide":     # a review marker: send it to the editor as a note, dismiss it, or undo
                    dp = os.path.join(pdir, "decisions.json")
                    dec = jstrict(dp, {})
                    key, what = body["key"], body.get("decision")
                    if what == "undo":
                        old = dec.pop(key, None)
                        if old and old.get("note_id"):
                            notes = [n for n in notes if n["id"] != old["note_id"]]
                            save_notes(pdir, notes)
                    elif what == "send" and (dec.get(key) or {}).get("decision") == "send" and any(
                            n.get("id") == dec[key].get("note_id") for n in notes):
                        return self.send_json({"ok": True, "decision": dec.get(key), "already": True})   # a double click
                    elif what in ("send", "dismiss"):
                        d = {"decision": what, "reason": (body.get("reason") or "").strip(), "at": time.strftime("%Y-%m-%d %H:%M:%S")}
                        if what == "send":
                            n = marker_note(pdir, key, body.get("marker") or {}, d["reason"], d["at"])
                            notes.append(n)
                            save_notes(pdir, notes)
                            d["note_id"] = n["id"]
                        dec[key] = d
                    else:
                        return self.send_json({"error": "decision must be send, dismiss or undo"}, 400)
                    write_json(dp, dec, indent=1)
                    return self.send_json({"ok": True, "decision": dec.get(key)})
            self.send_json({"error": "not found"}, 404)
        except (KeyError, ValueError, FileNotFoundError, TypeError, AttributeError, IndexError) as e:
            record_error(self, e)
            self.send_json({"error": str(e)}, 400)
        except OSError as e:                   # a file stayed busy past the retries: say so instead of dropping the request
            record_error(self, e)
            self.send_json({"error": f"a file was busy, try again ({e.__class__.__name__})"}, 503)


# ---------- instant pot updates (user, 2026-11-23, via BETA-01: "no delays, no waiting time or guessing") ----------
# Windows reports every file change in the job folders, CapCut's projects and peeak.'s previews (peeak_watch.py). A burst
# is gathered for 200 ms, then CK["v"] goes up and /api/cooking/wait answers at once, so the page re-reads /api/cooking
# the moment a step's file lands. No polling interval decides when the pot moves.
_PROJ_CACHE = {}                                 # /api/projects: name -> ((index mtime, notes mtime), entry)
_CK_TOUCH = globals().get("_CK_TOUCH", {})                                   # code -> last change Windows reported (set "__on" once watching)
CK = globals().get("CK", {"v": 0, "codes": set(), "at": None})
APPDATA_PEEAK = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak")
CK_COND = globals().get("CK_COND", threading.Condition())
_CK_EV = globals().get("_CK_EV", threading.Event())
_CK_PENDING = globals().get("_CK_PENDING", set())
_CK_DISPATCH = globals().get("_CK_DISPATCH", {"on": False})
_CODE_RX = re.compile(r"(?<![A-Za-z])((?:CR|C)-\d{2,4})(?!\d)", re.I)


_JOBS_SIG = globals().get("_JOBS_SIG", {})


def _jobs_changed(path):
    """True when jobs.json holds other jobs (or errors) than the last time it was looked at here; its time alone doesn't count
    (final review 2026-12-14: with a Notion key every /api/control and /api/jobs/list read saves it again)."""
    d = jload(path, {}) or {}
    sig = hashlib.sha1(json.dumps([d.get("jobs"), d.get("errors")], sort_keys=True, default=str).encode("utf-8")).hexdigest()
    if _JOBS_SIG.get(path) == sig:
        return False
    _JOBS_SIG[path] = sig
    return True


def _ck_change(root, names):
    if root == APPDATA_PEEAK:                   # the engine's own state (its builds' and revisions' steps)
        if names and not any(os.path.basename(n).lower() in ("engine_state.json", "night.json") for n in names):
            return
        _CK_PENDING.add("*")
        _CK_EV.set()
        return
    if root == HERE:                            # the job list (a Notion read) and the pings (a tab's "Job ready"), 2026-12-14:
        base = {os.path.basename(n).lower() for n in names or []}
        if names and not base & {"jobs.json", "notifications.json"}:
            return                              # Control used to wait up to 15 s, or a status change went unseen until then
        if base == {"jobs.json"} and not _jobs_changed(os.path.join(HERE, "jobs.json")):
            return                              # the same jobs saved again (a page's own read): no push, or pages reload in a loop
        _CK_PENDING.add("*")
        _CK_EV.set()
        return
    if root == os.path.join(HERE, "requests"):  # Start job and the other requests: taken, answered, done
        _CK_PENDING.add("*")
        _CK_EV.set()
        return
    if root == PREVIEWS:                        # a render just finished (index.json is written last): get its warnings ready
        for n in names or []:
            parts = n.split("\\")
            if len(parts) == 2 and parts[1].lower() == "index.json":
                wf_prefetch(parts[0])
    codes = {m.group(1).upper() for n in (names or [""]) for m in [_CODE_RX.search(n.split("\\")[0] if root != PREVIEWS else n)] if m}
    if names and not codes:
        return                                  # nothing that belongs to a job (CapCut's own settings, a cache file)
    t = time.time()
    for c in codes:
        _CK_TOUCH[c] = t                        # peeak_cooking.last_touch: when this job last changed
    if not names:
        _CK_TOUCH["*"] = t                      # the change list overflowed: every job's cached steps are read again
    _CK_PENDING.update(codes or {"*"})
    _CK_EV.set()


_WF_PRE = globals().get("_WF_PRE", {"queue": [], "busy": False})
_WF_PRE_LOCK = globals().get("_WF_PRE_LOCK", threading.Lock())


def wf_prefetch(name):
    """Get a project's ⚡ warnings list ready in the background after its previews render (2026-11-23: the list took ~12 s
    the first time after a change, because warn_fix.py --list runs the machine check again when the project changed; now
    that happens before anyone opens it). One project at a time, a few seconds after the render, never while paused."""
    with _WF_PRE_LOCK:
        if name not in _WF_PRE["queue"]:
            _WF_PRE["queue"].append(name)
        if _WF_PRE["busy"]:
            return
        _WF_PRE["busy"] = True

    def go():
        try:
            while True:
                time.sleep(3)                           # the render's last files settle
                with _WF_PRE_LOCK:
                    if not _WF_PRE["queue"]:
                        _WF_PRE["busy"] = False
                        return
                    n = _WF_PRE["queue"].pop(0)
                try:
                    if not engine().paused() and os.path.isfile(os.path.join(PREVIEWS, n, "index.json")):
                        warnfix_list(n)
                except Exception:
                    pass
        finally:
            with _WF_PRE_LOCK:
                _WF_PRE["busy"] = False
    threading.Thread(target=go, name="warnfix-prefetch", daemon=True).start()


def _pot_poke():
    _CK_PENDING.add("*")
    _CK_EV.set()


def _ck_dispatch():
    while True:
        try:
            _CK_EV.wait()
            time.sleep(0.2)                     # gather the rest of a burst (a render writes many files at once)
            if CK["at"] and time.time() - CK["at"] < 0.5:
                time.sleep(max(0, 0.5 - (time.time() - CK["at"])))   # CapCut saving every few seconds: at most two pushes a second
            _CK_EV.clear()
            codes = set()
            while _CK_PENDING:                  # take them one by one: a code added meanwhile stays for the next push
                codes.add(_CK_PENDING.pop())
            with CK_COND:
                CK["v"] += 1
                CK["codes"], CK["at"] = codes, time.time()
                CK_COND.notify_all()
        except Exception:                       # never let the pusher die (the pot would fall back to slow polls for good)
            time.sleep(1)


def _capcut_root():
    root = os.path.join(os.environ.get("LOCALAPPDATA", ""), "CapCut", "User Data", "Projects", "com.lveditor.draft")
    try:
        with open(os.path.join(os.path.expanduser("~"), ".claude", "manly-config.json"), encoding="utf-8-sig") as f:
            return json.load(f).get("capcut_drafts_dir") or root
    except Exception:
        return root


def start_watch():
    try:
        import peeak_watch
        os.makedirs(os.path.join(HERE, "requests"), exist_ok=True)
        roots = [_fresh_paths().work_root(), _capcut_root(), PREVIEWS,
                 os.path.join(HERE, "requests"), APPDATA_PEEAK, HERE]
        peeak_watch.watch(roots, _ck_change, flat=(APPDATA_PEEAK, os.path.join(HERE, "requests"), HERE))
        _CK_TOUCH["__on"] = True
        if not _CK_DISPATCH.get("on"):         # one pusher per process, also after an in-place reload
            _CK_DISPATCH["on"] = True
            threading.Thread(target=_ck_dispatch, name="pot-push", daemon=True).start()
        return roots
    except Exception as e:
        OPT["watch_error"] = str(e)[:200]
        return []


def _journal_status():
    """The "Now" line of Claude's peeak. journal (peeak_memory.journal): paused, what's working, what waits for the user."""
    e = engine()
    working = [b.get("code") for b in e.builds_view() if b.get("state") == "working"]
    working += [r.get("code") for r in e.revision_view() if r.get("state") == "working"]
    waiting = sorted({q.get("code") for q in e.questions() if q.get("code")})
    return {"paused": bool(e.settings().get("paused")), "working": [w for w in working if w], "waiting": waiting}


def serve(port, verbose=False):
    """Bind the server and return it; the caller runs serve_forever() (on a thread in the app) and shutdown() to stop it."""
    OPT["port"], OPT["verbose"] = port, verbose
    os.makedirs(PREVIEWS, exist_ok=True)
    try:                                     # a new PC gets its job and export folders (peeak_paths.ensure_work, 2026-12-11)
        _fresh_paths().ensure_work()
    except Exception:
        ERRS.append({"at": stamp_ms(), "path": "ensure_work", "error": traceback.format_exc()[-600:], "trace": ""})
    s = ThreadingHTTPServer(("127.0.0.1", port), H)
    s.daemon_threads = True
    start_watch()
    try:                                     # Claude's live peeak. journal: written now, then after every remembered event
        pm = _fresh("peeak_memory")
        pm.STATUS["fn"] = _journal_status
        threading.Thread(target=pm.backfill, name="memory-backfill", daemon=True).start()   # once per PC: the jobs done before
        pm.journal_soon(5)
    except Exception:
        pass
    threading.Thread(target=fio_auto_loop, args=(_GEN,), name="frameio-autofix", daemon=True).start()
    threading.Thread(target=notify_loop, args=(_GEN,), name="notifications", daemon=True).start()
    threading.Thread(target=update_loop, args=(_GEN,), name="updates", daemon=True).start()
    threading.Thread(target=engine_loop, args=(_GEN,), name="engine", daemon=True).start()
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--debug", action="store_true", help="also print every request to the console")
    a = ap.parse_args()
    s = serve(a.port, a.debug)
    print(f"Review player on http://127.0.0.1:{a.port}" + ("  (debug: every request is printed)" if a.debug else ""), flush=True)
    s.serve_forever()


if __name__ == "__main__":
    main()
