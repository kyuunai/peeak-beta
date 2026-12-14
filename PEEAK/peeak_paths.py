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
  python on PATH, else this Python, but None inside peeak.exe (python_missing() says where it looked).
"""
import json, os, re, shutil, sys, time

HOME = os.path.expanduser("~")
CONFIG = os.path.join(HOME, ".claude", "manly-config.json")
DEFAULT_WORK = os.path.join(HOME, "Desktop", "MANLY WORKS", "GDRIVE CLIPS")
MEDIA_CFG = os.path.join(os.environ.get("APPDATA") or HOME, "peeak", "media.json")
OLD_LIBRARY = r"Z:\MANLY CONTENTS"          # the author's PHAT BOI drive: named in messages only, never looked in by itself (2026-12-14)
# %LOCALAPPDATA%, or the user folder's AppData\Local when a parent process left it out (without it this was a relative path)
PY312 = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.join(HOME, "AppData", "Local"), "Programs", "Python", "Python312",
                     "python.exe")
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


def _save_config(_drop=(), **changes):
    """Write keys into manly-config.json, keeping every other key (the keys in _drop are taken out); atomic, and patient with a
    reader holding the file."""
    d = _config()
    d.update(changes)
    for k in _drop:
        d.pop(k, None)
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    tmp = f"{CONFIG}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    for i in range(40):
        try:
            os.replace(tmp, CONFIG)
            break
        except PermissionError:
            if i == 39:
                os.remove(tmp)
                raise
            time.sleep(0.05)
    _CACHE.update(t=0, work=None)


def work_status():
    """For Setup: {"path", "ok", "saved"}: where job folders go on this PC, whether that folder is there, and whether it was
    chosen (saved in manly-config.json) or is the default."""
    p = work_root()
    return {"path": p, "ok": os.path.isdir(p), "saved": bool(str(_config().get("work_dir") or "").strip())}


def ensure_work():
    """A new PC (user, 2026-12-11: "everytime my friends install peeak, it looks for those folder even though my friends dont
    have those"): with no work folder saved and no Desktop\\MANLY WORKS, peeak. makes Desktop\\MANLY WORKS with its
    GDRIVE CLIPS (the job folders) and FINAL EDITS (the exports) and saves it, so every tool finds the same place. A saved
    folder, or the author's existing one, is left as it is. Returns the work root."""
    if str(_config().get("work_dir") or "").strip() or os.path.isdir(DEFAULT_WORK):
        return work_root()
    works = os.path.dirname(DEFAULT_WORK)
    for sub in ("GDRIVE CLIPS", "FINAL EDITS"):
        os.makedirs(os.path.join(works, sub), exist_ok=True)
    _save_config(work_dir=works)
    return work_root()


def exports_root():
    """FINAL EDITS, the exports folder: beside GDRIVE CLIPS (<work_dir>\\FINAL EDITS), or in the work folder itself."""
    w = work_root()
    return os.path.join(os.path.dirname(w) if os.path.basename(w).upper() == "GDRIVE CLIPS" else w, "FINAL EDITS")


def set_work(path):
    """Setup ▸ Job folders: the folder this PC's job folders go in (made when its drive is there). Its GDRIVE CLIPS is used when
    it has one, else the folder itself (jobs may sit one month folder down). Returns work_status()."""
    p = os.path.normpath(os.path.expandvars(os.path.expanduser(str(path or "").strip().strip('"'))))
    if not path or not str(path).strip() or not os.path.isabs(p) or not re.match(r"^[A-Za-z]:\\", p):
        raise ValueError("give a full folder path, e.g. D:\\MANLY WORKS")
    if not os.path.isdir(os.path.splitdrive(p)[0] + "\\"):
        raise ValueError(f"the drive {os.path.splitdrive(p)[0]} isn't on this PC")
    try:
        os.makedirs(p, exist_ok=True)
    except OSError as e:
        raise ValueError(f"peeak. can't make that folder: {e.strerror or e}")
    _save_config(work_dir=p)
    return work_status()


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
    """The folders chosen in Setup ▸ B-roll ▸ Folders (peeak_media.set_folders writes them)."""
    try:
        with open(MEDIA_CFG, encoding="utf-8-sig") as f:
            fs = (json.load(f) or {}).get("folders") or []
    except (OSError, ValueError, AttributeError):
        return []
    return [os.path.normpath(p) for p in fs if isinstance(p, str) and p.strip()]


def clear_library():
    """Setup ▸ B-roll ▸ Remove on the library from settings (2026-12-14): library_dir and its drive label are taken out of
    manly-config.json; every other key stays."""
    _save_config(_drop=("library_dir", "library_drive_label"))


def library_roots():
    """Every folder the B-roll library can be in, existing ones only, in order: library_dir, Setup's media folders. Never Z:
    by itself any more (2026-12-14, user: "they automatically link to ... one of the folders here in this laptop")."""
    out = []
    for p in [library_dir()] + media_folders():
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


def in_app():
    """True when this runs inside peeak.exe (or any program that isn't a Python), where sys.executable is not a Python."""
    return bool(getattr(sys, "frozen", False)) or not re.match(r"(?i)^pythonw?[\d.]*(\.exe)?$", os.path.basename(sys.executable or ""))


def python_find():
    """(the Python the tools run with, or None; [(where, what was found there)] for a message). Env PEEAK_PYTHON, the global
    Python 3.12, python on PATH; never a .venv one (no cv2) or the Microsoft Store stub in WindowsApps (it opens the Store).
    Last, this Python, but never inside peeak.exe: there sys.executable is peeak.exe, and "peeak.exe -c ..." started another
    copy of the app, which brought the window forward every minute (Setup's Python check) and broke Restart (2026-12-04)."""
    looked = []
    for where, c in (("PEEAK_PYTHON", os.environ.get("PEEAK_PYTHON")), ("Python 3.12", PY312), ("PATH", shutil.which("python"))):
        looked.append((where, c))
        if c and os.path.isfile(c) and ".venv" not in c.lower() and "windowsapps" not in c.lower():
            return c, looked
    return (None if in_app() else sys.executable), looked


def python_exe():
    """The Python the tools run with, or None (python_missing() says where it was looked for)."""
    return python_find()[0]


def python_missing():
    """'Python not found (looked in: ...)', naming every place python_find looked."""
    def one(where, c):
        if not c:
            return f"{where} (not set)" if where == "PEEAK_PYTHON" else f"{where} (no python)"
        why = ("the Microsoft Store stub" if "windowsapps" in c.lower() else "a .venv one, without OpenCV" if ".venv" in c.lower()
               else "isn't there")
        return f"{where}: {c} ({why})"
    return "Python not found (looked in: " + ", ".join(one(*x) for x in python_find()[1]) + ")"
