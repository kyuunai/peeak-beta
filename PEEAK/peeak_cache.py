r"""Automatic cache cleanup (2026-11-23, user: "the automatic cache cleanup"). PEEAK\cache grew to 8.5 GB: review_render.py's
video proxies (*.avi, rebuilt from the footage whenever a render needs one again) and sound copies (*.wav), plus the B-roll
shortlist's contact-sheet frames. Renders stamp a cache file each time they read it (review_render.mark_used), so "not
used for N days" is true use, and the proxies of jobs being worked on stay.

What it removes, and only inside PEEAK\cache: proxies and sound copies not used for keep_days, contact-sheet frames older
than keep_days, and leftover *.tmp.* files older than a day. Never anything else (previews, footage, job folders, CapCut),
never while a preview render runs, never while peeak. is paused. Once a day by itself (Setup ▸ Background), or Clean now.
"""
import glob, json, os, subprocess, time

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")
APPDATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak")
LAST = os.path.join(APPDATA, "cache_cleanup.json")
KINDS = (".avi", ".wav")


def _files(root):
    out = []
    for p in glob.glob(os.path.join(root, "*")):            # proxies and sound copies: right in cache\
        if os.path.isfile(p) and (p.lower().endswith(KINDS) or ".tmp." in os.path.basename(p).lower()):
            out.append(p)
    for p in glob.glob(os.path.join(root, "shortlist", "**", "*"), recursive=True):   # contact-sheet frames
        if os.path.isfile(p):
            out.append(p)
    return out


def pid_alive(pid):
    """Is this process running? Asked of Windows directly (no program started); False for a pid that's gone."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, pid)        # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        code = ctypes.c_ulong()
        return bool(k.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259   # STILL_ACTIVE
    finally:
        k.CloseHandle(h)


def rendering(root=CACHE, scan=None):
    """A preview render is running (it may be reading a proxy right now). review_render.py leaves
    cache\rendering_<pid>.lock while it runs: a lock whose process is alive means yes, and a lock left by one that
    died is removed. Without any lock the old process scan runs, at most every SCAN_EVERY_S (renders started before
    the lock existed); wmic is gone on newer Windows, so it's PowerShell only (self-diagnosis 2026-11-25, fix #9)."""
    locks = glob.glob(os.path.join(root, "rendering_*.lock"))
    for p in locks:
        pid = os.path.basename(p)[len("rendering_"):-len(".lock")]
        try:
            old = time.time() - os.path.getmtime(p) > 6 * 3600   # no render runs 6 h: a reused pid, not a render
        except OSError:
            old = True
        if pid_alive(pid) and not old:
            return True
        try:
            os.remove(p)
        except OSError:
            pass
    if time.time() - _SCAN["t"] < SCAN_EVERY_S:
        return _SCAN["res"]
    _SCAN["t"], _SCAN["res"] = time.time(), (scan or _scan)()
    return _SCAN["res"]


SCAN_EVERY_S = 600
_SCAN = {"t": 0, "res": False}


def _scan():
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | ForEach-Object { $_.CommandLine }"],
                           capture_output=True, text=True, timeout=30, creationflags=0x08000000)
    except Exception:
        return True                               # can't tell: assume one runs, and try again later
    return "review_render.py" in (r.stdout or "") if r.returncode == 0 else True


def plan(keep_days, root=CACHE, t=None):
    """What a cleanup would remove now: [(path, bytes)], and the cache's size."""
    t = t or time.time()
    cut, tmp_cut = t - keep_days * 86400, t - 86400
    drop, total = [], 0
    for p in _files(root):
        try:
            st = os.stat(p)
        except OSError:
            continue
        total += st.st_size
        old = st.st_mtime < (tmp_cut if ".tmp." in os.path.basename(p).lower() else cut)
        if old:
            drop.append((p, st.st_size))
    return drop, total


def clean(keep_days, root=CACHE, dry=False, check_render=True):
    if check_render and rendering():
        return {"ok": False, "skipped": "a preview render is running: tried again later"}
    drop, total = plan(keep_days, root)
    freed, gone, errors = 0, 0, []
    real_root = os.path.realpath(root) + os.sep
    for p, size in drop:
        if not os.path.realpath(p).startswith(real_root):    # only ever inside the cache folder
            continue
        if dry:
            freed += size
            gone += 1
            continue
        try:
            os.remove(p)
            freed += size
            gone += 1
        except OSError as e:
            errors.append(f"{os.path.basename(p)}: {e.__class__.__name__}")
    res = {"ok": True, "removed": gone, "freed_mb": round(freed / 1e6), "left_mb": round((total - freed) / 1e6),
           "keep_days": keep_days, "at": time.strftime("%Y-%m-%d %H:%M:%S"), "errors": errors[:10], "dry": dry}
    if not dry:
        try:
            os.makedirs(APPDATA, exist_ok=True)
            with open(LAST, "w", encoding="utf-8") as f:
                json.dump(dict(res, t=time.time()), f, indent=1)
        except OSError:
            pass
    return res


def last():
    try:
        with open(LAST, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def due(every_s=86400):
    l = last()
    return not l or time.time() - float(l.get("t") or 0) >= every_s

