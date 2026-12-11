r"""Where peeak. is: the one place every tool and Claude tab asks before it reads or writes peeak.'s folder (2026-12-05, the
root fix for "the job list doesn't update").

Before this, each tool used the PEEAK folder it sits in (notify.py, tools\job_tab.py, tools\build_progress.py ...). With two
copies on one PC, the source (Desktop\BETA-01\PEEAK) and the installed one (Desktop\peeak\PEEAK), a tab working in BETA-01
or OPTIMUM PRIDE sent its "Job started" ping, its tab claim and its requests to the source copy while the installed copy was
the one running: CR-102's "Job started" sat unread in BETA-01\PEEAK\notify, and CR-056 stayed in New with no pot.

home() answers, in order:
  1. PEEAK_HOME (a test or a profile copy sets it),
  2. the peeak. that is open, asked on its port (GET /api/build -> "home"),
  3. the folder the last peeak. to start wrote in %APPDATA%\peeak\settings.json ("home"; peeak_app does it at every start),
  4. the caller's own folder.
Each must hold review_server.py. Standard library only: notify.py and the tools run it with python -I.
"""
import json, os, urllib.request

SETTINGS = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak", "settings.json")


def _settings():
    try:
        with open(SETTINGS, encoding="utf-8-sig") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _ok(p):
    return bool(p) and os.path.isfile(os.path.join(str(p), "review_server.py"))


def open_home(port=None, timeout=1.5):
    """The PEEAK folder of the peeak. that answers on its port, else None."""
    try:
        port = int(port or os.environ.get("PEEAK_PORT") or _settings().get("port") or 8765)
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/build", timeout=timeout) as r:
            h = (json.loads(r.read().decode("utf-8")) or {}).get("home")
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    return os.path.normpath(h) if _ok(h) else None


def home(own=None):
    """The PEEAK folder to read and write: see the module's text. own: the caller's own PEEAK folder, the last resort."""
    env = os.environ.get("PEEAK_HOME")
    if _ok(env):
        return os.path.normpath(env)
    h = open_home()
    if h:
        return h
    s = _settings().get("home")
    if _ok(s):
        return os.path.normpath(s)
    return os.path.normpath(own) if own else os.path.dirname(os.path.abspath(__file__))


if __name__ == "__main__":
    print(home())
