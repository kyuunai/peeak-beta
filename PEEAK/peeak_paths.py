r"""Where peeak. finds things on this PC, in one place (self-diagnosis 2026-11-25, fix #11). The job folders and the Python
that runs the tools were written out in 20 places (Desktop\MANLY WORKS\GDRIVE CLIPS, ...\Python312\python.exe), so a
friend's PC with another layout needed edits all over.

- work_root(): the job folders (<batch>_<code>): manly-config.json's work_dir + "GDRIVE CLIPS" (BETA 0.05 folder.work),
  else work_dir itself when it's there (its jobs may sit in month folders: <work_dir>\NOV WORK\<batch>_<code>), else
  Desktop\MANLY WORKS\GDRIVE CLIPS, as before.
- job_dirs(code), job_folder(batch, code): the job folders under work_root(), also one month folder down.
- library_dir(), library_roots(), library_file(...): the B-roll library: manly-config.json library_dir (found by its drive
  label when the letter changes), then Setup's media folders, then Z:\MANLY CONTENTS, each only when it's there.
- python_exe(): the Python with the tools' packages (cv2, numpy): env PEEAK_PYTHON, else the global Python 3.12, else
  python on PATH, else this Python.
"""
import json, os, re, shutil, sys, time

HOME = os.path.expanduser("~")
CONFIG = os.path.join(HOME, ".claude", "manly-config.json")
DEFAULT_WORK = os.path.join(HOME, "Desktop", "MANLY WORKS", "GDRIVE CLIPS")
MEDIA_CFG = os.path.join(os.environ.get("APPDATA") or HOME, "peeak", "media.json")
OLD_LIBRARY = r"Z:\MANLY CONTENTS"          # the author's PHAT BOI drive: the last place looked, and only when it's there
PY312 = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Python", "Python312", "python.exe")
JOB_NAME = re.compile(r"_[A-Z]{1,3}-\d+", re.I)        # a job folder's name holds its code: Batch 47_CR-007, Oct26_C-54 _...
_CACHE = {"t": 0, "work": None}


def _config():
    try:
        with open(CONFIG, encoding="utf-8-sig") as f:
            c = json.load(f)
        return c if isinstance(c, dict) else {}
    except (OSError, ValueError):
        return {}


def work_root():
    """The folder that holds the job folders. Read from the config at most every 60 s."""
    if _CACHE["work"] and time.time() - _CACHE["t"] < 60:
        return _CACHE["work"]
    work, wd = DEFAULT_WORK, str(_config().get("work_dir") or "")
    if wd and os.path.isdir(os.path.join(wd, "GDRIVE CLIPS")):
        work = os.path.normpath(os.path.join(wd, "GDRIVE CLIPS"))
    elif wd and os.path.isdir(wd):     # friends' bug report, 2026-12-01: no GDRIVE CLIPS there, the jobs sit in month folders
        work = os.path.normpath(wd)
    _CACHE.update(t=time.time(), work=work)
    return work


def _mtime(p):
    try:
        return os.path.getmtime(p)
    except OSError:
        return 0


def job_dirs(code=None):
    """The job folders under work_root(), newest first: <root>\\<batch>_<code>, and one level down in any other folder there
    (<root>\\NOV WORK\\<batch>_<code>). With code, only the "*_<code>" ones, as the engine's lookups glob them."""
    out = []
    try:
        with os.scandir(work_root()) as it:
            top = [e for e in it if e.is_dir()]
    except OSError:
        return []
    for e in top:
        if JOB_NAME.search(e.name):
            out.append(e.path)
        elif not e.name.startswith((".", "$")):
            try:
                with os.scandir(e.path) as it:
                    out += [s.path for s in it if s.is_dir() and JOB_NAME.search(s.name)]
            except OSError:
                pass
    if code:
        out = [p for p in out if os.path.basename(p).lower().endswith("_" + str(code).lower())]
    return sorted(out, key=_mtime, reverse=True)


def job_folder(batch, code):
    """<work root>\\<batch>_<code>, or that folder in a month folder under it when it's there (it may not exist)."""
    name = f"{batch}_{code}"
    p = os.path.join(work_root(), name)
    if os.path.isdir(p):
        return p
    return next((d for d in job_dirs() if os.path.basename(d).lower() == name.lower()), p)


# ---------- the B-roll library (friends' bug report, 2026-12-01: the tools had Z:\ written in, the author's drive) ----------
def _label(drive):
    import ctypes
    buf = ctypes.create_unicode_buffer(261)
    try:
        if ctypes.windll.kernel32.GetVolumeInformationW(drive, buf, 261, None, None, None, None, 0):
            return buf.value
    except Exception:
        pass
    return None


def library_dir():
    """manly-config.json library_dir when it's there, also after its drive came back under another letter
    (library_drive_label); else None."""
    cfg = _config()
    d = str(cfg.get("library_dir") or "").replace("/", "\\")
    if d and os.path.isdir(d):
        return os.path.normpath(d)
    label = cfg.get("library_drive_label")
    if d and label:                                   # the drive came back under another letter
        for L in "DEFGHIJKLMNOPQRSTUVWXYZ":
            if os.path.exists(L + ":\\") and _label(L + ":\\") == label:
                c = L + ":" + d[2:]
                if os.path.isdir(c):
                    return os.path.normpath(c)
    return None


def media_folders():
    """The folders chosen in Setup ▸ Media folders (peeak_media.set_folders writes them)."""
    try:
        with open(MEDIA_CFG, encoding="utf-8-sig") as f:
            fs = (json.load(f) or {}).get("folders") or []
    except (OSError, ValueError, AttributeError):
        return []
    return [os.path.normpath(p) for p in fs if isinstance(p, str) and p.strip()]


def library_roots():
    """Every folder the B-roll library can be in, existing ones only, in order: library_dir, Setup's media folders, Z:."""
    out = []
    for p in [library_dir()] + media_folders() + [OLD_LIBRARY]:
        if p and os.path.isdir(p) and os.path.normcase(os.path.normpath(p)) not in {os.path.normcase(x) for x in out}:
            out.append(os.path.normpath(p))
    return out


def library_file(*rel):
    """(<folder>\\<rel> in the first library_roots() folder that has it, or None; every path looked at, for a message). With no
    library folder on this PC, the place manly-config.json names is the one looked at."""
    cfg = str(_config().get("library_dir") or "").strip().replace("/", "\\")
    looked = [os.path.join(r, *rel) for r in library_roots() or ([os.path.normpath(cfg)] if cfg else [])]
    return next((p for p in looked if os.path.exists(p)), None), looked


def library_missing():
    """Where the B-roll library was looked for, for a message that names it."""
    d = str(_config().get("library_dir") or "").strip()
    return f"{os.path.normpath(d)} isn't there (library_dir in {CONFIG})" if d else f"no library_dir in {CONFIG}"


def python_exe():
    for c in (os.environ.get("PEEAK_PYTHON"), PY312, shutil.which("python")):
        if c and os.path.isfile(c) and ".venv" not in c.lower() and "windowsapps" not in c.lower():
            return c
    return sys.executable
