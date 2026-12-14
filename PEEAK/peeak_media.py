r"""peeak. Media tab (user, 2026-11-20: "connect peeak. to pics.io, higssfield, and all of those, just in case the
revisions also need new b-rolls or ai generated content, peeak. can easily access it").

Sources, each giving a reference a note can carry (the brain's job.json already reads LIB: and PICS:):
- lib:<n>|<path in folder n>     a file in media folder n (Setup, else the B-roll library on PHAT BOI: manly-config
                                 library_dir, found by the drive's label when the letter changes), each indexed once
                                 (cache\library_index.json, media_index_*.json). The media bin (peeak_library.py) searches
                                 them, with the tags and the banned and recent rules.
- manly:<path under the library>  a library clip whether or not Setup's media folders include the library (the media bin,
                                 peeak_library.py).
- pics:<file in Desktop\pics.io stuff>   a Pics.io clip after "Get it" (tools\picsio_get.py <asset id>, the key on this PC).
                                 Searching Pics.io goes through Claude's connector: a picsio_search request.
- req:<request file>#<n>         a file Claude made for an ai_clip request (Revana, in the OPTIMUM PRIDE tab), as listed
                                 in that request's result.files. Only those exact files can be previewed.
Thumbnails (cache\media_thumbs) and 360p previews of the first 8 s (cache\media_prev) are made with ffmpeg on demand.
Nothing here edits a project or a library file.
"""
import glob, hashlib, json, os, re, shutil, subprocess, sys, threading, time
import peeak_paths as _paths

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")
THUMBS, PROXIES = os.path.join(CACHE, "media_thumbs"), os.path.join(CACHE, "media_prev")
INDEX = os.path.join(CACHE, "library_index.json")
REQ_DIR = os.path.join(HERE, "requests")
PICS_DIR = os.path.join(os.path.expanduser("~"), "Desktop", "pics.io stuff")
VIDEO = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}
IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
NOWIN = 0x08000000 if os.name == "nt" else 0
FFMPEG = shutil.which("ffmpeg") or next(iter(glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages",
                                                                    "Gyan.FFmpeg_*", "ffmpeg-*", "bin", "ffmpeg.exe"))), "ffmpeg")
LIB_ID = re.compile(r"_([A-Z]\d{4}(?:-\d)?)\.\w+$")
LOCK, FF = threading.Lock(), threading.Semaphore(2)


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
        json.dump(obj, f, ensure_ascii=False)
    for i in range(40):
        try:
            return os.replace(tmp, p)
        except PermissionError:
            if i == 39:
                raise
            time.sleep(0.05)


# ---------- the library ----------
def library_root():
    """manly-config.json library_dir, found by its drive label when the letter changes (peeak_paths, which the tools read too)."""
    return _paths.library_dir()


# ---------- the media folders (user, 2026-11-20: "an option when setting up the folders ... where the media tab will get
# its clips from ... i dont know with my friends on where they put theirs") ----------
# Chosen in the start screen's Setup and kept in %APPDATA%\peeak\media.json (this PC, this user). With none chosen, the
# B-roll library from manly-config (library_dir, found by the drive label) is used, as before.
MEDIA_CFG = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak", "media.json")
ROOTS = {}   # folder -> {"index", "building", "count", "error"}


def chosen_folders():
    return [os.path.normpath(p) for p in ((jload(MEDIA_CFG, {}) or {}).get("folders") or []) if isinstance(p, str) and p.strip()]


def roots():
    """The folders the Media tab searches, in order: the chosen ones, else the library from manly-config."""
    ch = chosen_folders()
    if ch:
        return ch
    r = library_root()
    return [r] if r else []


def set_folders(folders):
    out, bad = [], []
    for p in folders or []:
        p = os.path.normpath(str(p).strip().strip('"'))
        if not p or p in out:
            continue
        (out if os.path.isdir(p) else bad).append(p)
    if bad:
        return {"ok": False, "error": "Not a folder on this PC: " + "; ".join(bad)}
    jsave(MEDIA_CFG, {"folders": out, "set": time.strftime("%Y-%m-%d %H:%M:%S")})
    for p in out:
        index_of(p)                                     # start reading the new folders at once
    return {"ok": True, "folders": out}


def _index_file(root):
    if os.path.normcase(root) == os.path.normcase(library_root() or ""):
        return INDEX                                    # the library's index keeps its old name
    return os.path.join(CACHE, "media_index_" + hashlib.sha1(os.path.normcase(root).encode("utf-8", "replace")).hexdigest()[:12] + ".json")


def _build(root):
    st0 = ROOTS[root]
    files, n = [], 0
    try:
        for dp, dn, fn in os.walk(root):
            dn[:] = sorted(x for x in dn if not x.startswith((".", "_backup", "$")))
            for f in sorted(fn):
                ext = os.path.splitext(f)[1].lower()
                if ext in VIDEO or ext in IMAGE:
                    p = os.path.join(dp, f)
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    files.append([os.path.relpath(p, root), st.st_size, int(st.st_mtime)])
                    n += 1
                    if n % 500 == 0:
                        st0["count"] = n
        idx = {"root": root, "built": time.strftime("%Y-%m-%d %H:%M:%S"), "at": time.time(), "files": files}
        jsave(_index_file(root), idx)
        st0.update(index=idx, error=None)
    except Exception as e:
        st0["error"] = f"{e.__class__.__name__}: {e}"
    finally:
        st0["building"] = False
        st0["count"] = len(files)


def index_of(root, rebuild=False):
    """This folder's index (read in the background the first time, and again after a day or on ⟳)."""
    with LOCK:
        st = ROOTS.setdefault(root, {"index": None, "building": False, "count": 0, "error": None})
        idx = st["index"] or jload(_index_file(root), None)
        if idx and idx.get("root") != root:
            idx = None
        st["index"] = idx
        stale = not idx or rebuild or time.time() - float(idx.get("at", 0)) > 24 * 3600
        if stale and not st["building"] and os.path.isdir(root):
            st.update(building=True, count=0)
            threading.Thread(target=_build, args=(root,), daemon=True).start()
        if idx and not st["building"]:
            st["count"] = len(idx.get("files") or [])
    return st


# ---------- references -> files ----------
def resolve(ref):
    """The file a reference points to, only inside its source (never anywhere else on the PC)."""
    ref = ref or ""
    if ref.startswith("lib:"):
        rs, body = roots(), ref[4:]
        n, sep, rel = body.partition("|")
        if sep and n.isdigit():                         # lib:<folder n>|<path in it>
            base = rs[int(n)] if int(n) < len(rs) else None
        else:                                           # lib:<path> (the first folder)
            base, rel = (rs[0] if rs else None), body
    elif ref.startswith("manly:"):                      # manly:<path in the B-roll library>, chosen folders or not (media bin)
        base, rel = library_root(), ref[6:]
    elif ref.startswith("pics:"):
        base, rel = PICS_DIR, ref[5:]
    elif ref.startswith("req:"):
        fname, _, n = ref[4:].partition("#")
        r = jload(os.path.join(REQ_DIR, os.path.basename(fname)), {}) or {}
        files = ((r.get("result") or {}).get("files") or []) if r.get("status") == "done" else []
        try:
            p = files[int(n)]
        except (ValueError, IndexError):
            return None
        return p if isinstance(p, str) and os.path.isfile(p) else None
    else:
        return None
    if not base:
        return None
    p = os.path.normpath(os.path.join(base, rel))
    return p if p.startswith(os.path.join(os.path.normpath(base), "")) and os.path.isfile(p) else None


def _key(p):
    st = os.stat(p)
    return hashlib.sha1(f"{p}|{st.st_size}|{int(st.st_mtime)}".encode("utf-8", "replace")).hexdigest()[:20]


def _ff(args, out, timeout=120):
    tmp = out + ".part" + os.path.splitext(out)[1]
    try:
        with FF:
            r = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y"] + args + [tmp], capture_output=True, timeout=timeout, creationflags=NOWIN)
    except (OSError, subprocess.SubprocessError):       # ffmpeg hung past its timeout (or isn't there): no file, its .part goes
        r = None
    if r is not None and r.returncode == 0 and os.path.isfile(tmp) and os.path.getsize(tmp) > 0:
        os.replace(tmp, out)
        return True
    try:
        os.remove(tmp)
    except OSError:
        pass
    return False


def thumb(ref):
    p = resolve(ref)
    if not p:
        return None
    os.makedirs(THUMBS, exist_ok=True)
    out = os.path.join(THUMBS, _key(p) + ".jpg")
    if os.path.isfile(out):
        return out
    vf = "scale=240:-2"
    if os.path.splitext(p)[1].lower() in IMAGE:
        ok = _ff(["-i", p, "-frames:v", "1", "-vf", vf, "-q:v", "5"], out)
    else:
        ok = _ff(["-ss", "1", "-i", p, "-frames:v", "1", "-vf", vf, "-q:v", "5"], out) or _ff(["-i", p, "-frames:v", "1", "-vf", vf, "-q:v", "5"], out)
    return out if ok else None


def preview(ref):
    p = resolve(ref)
    if not p:
        return None
    if os.path.splitext(p)[1].lower() in IMAGE:
        return thumb(ref)
    os.makedirs(PROXIES, exist_ok=True)
    out = os.path.join(PROXIES, _key(p) + ".mp4")
    if os.path.isfile(out):
        return out
    ok = _ff(["-ss", "0", "-t", "8", "-i", p, "-vf", "scale=-2:360", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
              "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart"], out, timeout=180)
    return out if ok else None


def reveal(ref):
    p = resolve(ref)
    if not p:
        return {"ok": False, "error": "not found"}
    subprocess.Popen(["explorer", "/select,", p])
    return {"ok": True}


# ---------- Setup: is this PC ready? (for a friend's laptop as much as this one) ----------
_PY = {"at": 0, "res": None, "py": None, "busy": False}
PY_FIRST_WAIT_S = 15


def _py_check(py):
    """Python with the render tools' packages: (ok, detail) into _PY."""
    res = (False, "not checked")
    try:
        for attempt in range(2):
            try:
                r = subprocess.run([py, "-X", "utf8", "-c", "import cv2, numpy, PIL; print('OpenCV', cv2.__version__, '· numpy', numpy.__version__, '· Pillow', PIL.__version__)"],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90, creationflags=NOWIN)
                out = (r.stdout or b"").decode("utf-8", "replace").strip()
                err = (r.stderr or b"").decode("utf-8", "replace").strip()
                res = (r.returncode == 0 and bool(out), (out or (err.splitlines() or [f"exit {r.returncode}, no output"])[-1])[:200])
            except Exception as e:
                res = (False, f"{e.__class__.__name__}: {e}"[:200])
            if res[0]:
                break
    finally:
        _PY.update(res=res, at=time.time(), py=py, busy=False)


def _py_status(py):
    """The last Python check, run in the background (friends' bug report, 2026-12-01: GET /api/setup waited for it, up to
    2 x 90 s): again when it's 5 min old, or 30 s after a failure. Only a first check is waited for, at most PY_FIRST_WAIT_S.
    No Python found: nothing is run (2026-12-04: peeak.exe in its place started another copy of the app twice a minute)."""
    if not py:
        return False, _paths.python_missing()
    t = None
    with LOCK:
        res = _PY["res"] if _PY["py"] == py else None
        if (res is None or time.time() - _PY["at"] > (300 if res[0] else 30)) and not _PY["busy"]:
            _PY["busy"] = True
            t = threading.Thread(target=_py_check, args=(py,), name="setup-python", daemon=True)
            t.start()
    if res is None and t:
        t.join(PY_FIRST_WAIT_S)
        res = _PY["res"] if _PY["py"] == py else None
    return res or (None, "Checking it now: open Setup again in a moment")


def _brain_file(tools_dir):
    """The brain the tools read (tools\\brain_settings.brain_path()), so Setup says what they find, or None."""
    try:
        if tools_dir not in sys.path:
            sys.path.append(tools_dir)
        import brain_settings
        return brain_settings.brain_path()
    except Exception:
        return None


def mother_row(lis, kind, what):
    """A Setup row with its name box: does Claude have the tab named there, and is it listening as the mother tab for this
    type of job (user 2026-11-27: "peeak. will check if claude has that tab then start making jobs for them in that tab")?"""
    name, other = lis.get(f"{kind}_tab") or "", lis.get(f"{kind}_heard")
    both = bool(name) and name.lower() == str(lis.get("ai_tab" if kind == "clip" else "clip_tab") or "").lower()
    say = "be the peeak. mother tab" + ("" if both else " for clip jobs" if kind == "clip" else " for AI ads")
    found, folder = lis.get(f"{kind}_found"), lis.get(f"{kind}_folder")
    if lis.get(kind):
        detail = "Listening: every job of this type opens in its own tab, from there"
    elif other:
        detail = f"Your “{other}” tab is the one listening: put “{other}” here, or type “{say}” in your “{name}” tab"
    elif found:
        where = f" (in {os.path.basename(folder.rstrip(os.sep))})" if folder else ""
        detail = f"Claude has this tab{where}, but it isn't listening yet: in it, type “{say}”"
    elif found is False:
        detail = (f"Claude has no tab called “{name}”. Put the name of one of your tabs here, or start a tab in the kit "
                  f"folder and type “{say}” (it takes this name)")
    else:
        detail = f"Not listening yet: in Claude, open your “{name}” tab in the kit folder and type “{say}”"
    if not lis.get(kind):                  # 2026-12-11: friends read these as required; jobs build in peeak. without them
        detail = "Optional (jobs build in peeak. without it) · " + detail
    return {"name": f"{what}: your “{name}” tab" if name else what, "ok": bool(lis.get(kind)), "need": False,
            "detail": detail, "tab": kind, "tab_name": name}


def work_row():
    """Setup ▸ Job folders (2026-12-11): where this PC's job folders go, made on the first start (peeak_paths.ensure_work);
    the box changes it."""
    try:
        w = _paths.work_status()
    except Exception as e:
        w = {"path": "", "ok": False, "saved": False, "error": str(e)}
    detail = (w["path"] + ("" if w["saved"] else " (the default)")) if w["ok"] else \
        (f"{w['path']} isn't there: is its drive connected? Put another folder here" if w.get("path") else "Not set: put a folder here")
    return {"name": "Job folders", "ok": bool(w["ok"]), "need": True, "detail": detail, "action": "workdir", "path": w.get("path") or ""}


def setup_status(py, tools_dir, home, listeners):
    """What the start screen's Setup shows: the media folders, and a check of everything peeak. and Claude need here."""
    pyok, pydet = _py_status(py)
    beta = os.path.dirname(home)
    brain = _brain_file(tools_dir)
    need = ["capcut_export.py", "broll_recent.py", "set_editor.py", "brain_settings.py", "warn_fix.py"]
    miss = [t for t in need if not os.path.isfile(os.path.join(tools_dir, t))]
    capcut = os.path.join(os.environ.get("LOCALAPPDATA", ""), "CapCut", "Apps", "CapCut.exe")
    ffok = os.path.isfile(FFMPEG) or bool(shutil.which(FFMPEG))
    lis = listeners() if listeners else {}
    rs = roots()
    media = [dict(path=r, ok=os.path.isdir(r), count=index_of(r)["count"], building=index_of(r)["building"]) for r in rs]
    gone = [m["path"] for m in media if not m["ok"]]
    empty = [m["path"] for m in media if m["ok"] and not m["count"] and not m["building"]]   # friends' bug report, 2026-12-01: 0 clips was "ok"
    checks = [
        {"name": "Python 3.12 with OpenCV, numpy and Pillow", "ok": bool(pyok), "need": True,
         "detail": f"{pydet} ({py})" if pyok else pydet if pyok is None else
                   f"{pydet}. Install Python 3.12 from python.org, then run: pip install opencv-python numpy pillow"},
        {"name": "ffmpeg", "ok": ffok, "need": True, "detail": FFMPEG if ffok else "Not found. Install it with: winget install Gyan.FFmpeg"},
        {"name": "CapCut", "ok": os.path.isfile(capcut), "need": True, "detail": capcut if os.path.isfile(capcut) else "Not found where CapCut installs (AppData\\Local\\CapCut)"},
        {"name": "The brain and its tools (BETA-01)", "ok": bool(brain) and not miss, "need": True,
         "detail": (os.path.basename(brain) + " · tools ready") if brain and not miss else
                   ("No brain file the tools can read (tools\\brain_settings.py) in " + beta if not brain else "Missing in tools: " + ", ".join(miss))},
        work_row(),
        {"name": "B-roll folders", "ok": bool(rs) and not gone and not empty, "need": False,
         "detail": ("Not found: " + " · ".join(gone)) if gone else ("No clips found in: " + " · ".join(empty)) if empty else
                   " · ".join(rs) if rs else "None: B-roll comes from Pics.io (add a folder in B-roll above)"},
        {"name": "Pics.io key (for Get it)", "ok": pics_key_set(), "need": False,
         "detail": "Desktop\\PICS API.txt" if pics_key_set() else "Optional: without it, Claude fetches Pics.io clips for you"},
        # 2026-11-27: the two mother tabs, by the names in Setup ▸ Claude tabs; each opens every job of its type in the
        # job's own Claude tab (user: "peeak. will check if claude has that tab then start making jobs for them in that tab")
        mother_row(lis, "clip", "Claude for clip jobs"), mother_row(lis, "ai", "Claude for AI ads"),
    ]
    try:                                                # what Claude found connected (the peeak-setup skill records it)
        import peeak_setup
        con = peeak_setup.connections()
    except Exception:
        con = {"services": [], "checked": None}
    reader = os.path.join(HERE, "frameio_read.js")
    for s in con.get("services") or []:                 # connected in Chrome, but peeak. can't read the comments without it
        if s.get("key") == "frameio" and not os.path.isfile(reader):
            s.update(status="missing", why=f"{s.get('why') or 'Frame.io'} · missing: {reader} (peeak.'s Frame.io reader)")
    return {"ok": True, "checks": checks, "ready": all(c["ok"] for c in checks if c["need"]), "home": home, "connections": con,
            "media": {"chosen": chosen_folders(), "default": library_root(), "using_default": not chosen_folders() and bool(rs),
                      "roots": media}}


# ---------- the Pics.io key (2026-12-14, user: "in the setup tab ... the pix.io key"): Setup saves it, never shows it ----------
PICS_KEY = os.path.join(os.path.expanduser("~"), "Desktop", "PICS API.txt")   # where tools\picsio_get.py has always read it


def pics_key_set():
    return os.path.isfile(PICS_KEY)


def save_pics_key(key):
    """Write the key (atomic) or, empty, remove it. The answer only says whether one is saved: the key never goes back to
    the page, the log or anywhere else."""
    k = str(key or "").strip()
    if k and (len(k) > 400 or any(c.isspace() for c in k)):
        return {"ok": False, "error": "That doesn't look like a Pics.io key (one line, no spaces)"}
    if not k:
        try:
            os.remove(PICS_KEY)
        except FileNotFoundError:
            pass
        return {"ok": True, "set": False}
    os.makedirs(os.path.dirname(PICS_KEY), exist_ok=True)
    tmp = PICS_KEY + f".{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(k)
    os.replace(tmp, PICS_KEY)
    return {"ok": True, "set": True}


# ---------- Pics.io: "Get it" ----------
def picsio_get(run_tool, tools_dir, asset_id):
    if not re.fullmatch(r"[0-9a-f]{24}", asset_id or ""):
        return {"ok": False, "error": "not a Pics.io asset id"}
    tool = os.path.join(tools_dir, "picsio_get.py")
    if not os.path.isfile(tool):                        # the shared kit leaves it out: say so instead of a bare run error
        return {"ok": False, "error": "this kit has no tools\\picsio_get.py, so peeak. can't fetch Pics.io clips here yet: ask Claude to get it instead"}
    if not pics_key_set():
        return {"ok": False, "error": "No Pics.io key on this PC (Desktop\\PICS API.txt): ask Claude to get it instead"}
    code, out, _ = run_tool([tool, asset_id], timeout=900)
    line = next((l for l in reversed((out or "").splitlines()) if l.startswith("FILE ")), None)
    if code != 0 or not line:
        return {"ok": False, "error": ((out or "").strip().splitlines() or [f"picsio_get.py ended with {code}"])[-1][:300]}
    p = os.path.normpath(line[5:].strip())
    if not p.startswith(os.path.normpath(PICS_DIR) + os.sep):
        return {"ok": False, "error": "the file went somewhere unexpected: " + p}
    rel = os.path.relpath(p, PICS_DIR)
    return {"ok": True, "ref": "pics:" + rel, "name": os.path.basename(p), "path": p}
