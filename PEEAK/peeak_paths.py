r"""Where peeak. finds things on this PC, in one place (self-diagnosis 2026-11-25, fix #11). The job folders and the Python
that runs the tools were written out in 20 places (Desktop\MANLY WORKS\GDRIVE CLIPS, ...\Python312\python.exe), so a
friend's PC with another layout needed edits all over.

- work_root(): the job folders (<batch>_<code>): manly-config.json's work_dir + "GDRIVE CLIPS" (BETA 0.05 folder.work),
  else Desktop\MANLY WORKS\GDRIVE CLIPS, as before.
- python_exe(): the Python with the tools' packages (cv2, numpy): env PEEAK_PYTHON, else the global Python 3.12, else
  python on PATH, else this Python.
"""
import json, os, shutil, sys, time

HOME = os.path.expanduser("~")
CONFIG = os.path.join(HOME, ".claude", "manly-config.json")
DEFAULT_WORK = os.path.join(HOME, "Desktop", "MANLY WORKS", "GDRIVE CLIPS")
PY312 = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Python", "Python312", "python.exe")
_CACHE = {"t": 0, "work": None}


def work_root():
    """The folder that holds the job folders. Read from the config at most every 60 s."""
    if _CACHE["work"] and time.time() - _CACHE["t"] < 60:
        return _CACHE["work"]
    work = DEFAULT_WORK
    try:
        with open(CONFIG, encoding="utf-8-sig") as f:
            wd = (json.load(f) or {}).get("work_dir")
        if wd and os.path.isdir(os.path.join(wd, "GDRIVE CLIPS")):
            work = os.path.normpath(os.path.join(wd, "GDRIVE CLIPS"))
    except (OSError, ValueError, AttributeError):
        pass
    _CACHE.update(t=time.time(), work=work)
    return work


def job_folder(batch, code):
    """<work root>\\<batch>_<code> (it may not exist)."""
    return os.path.join(work_root(), f"{batch}_{code}")


def python_exe():
    for c in (os.environ.get("PEEAK_PYTHON"), PY312, shutil.which("python")):
        if c and os.path.isfile(c) and ".venv" not in c.lower() and "windowsapps" not in c.lower():
            return c
    return sys.executable
