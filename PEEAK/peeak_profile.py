r"""Which peeak. this is: the real one, or a test / scratch copy (root-cause fix, 2026-12-04).

A test install, a scratch build or a test run used to be the same peeak. as the real one in every way Windows and peeak. look
at: the same single-instance name, the same taskbar id, the same window title, the same %APPDATA%\peeak (settings, engine,
history, AI jobs, the webview's sign-ins), the same ~\.claude\manly-config.json (editor, Notion views, work folder), the same
port 8765 (a second copy stopped the first one's server to take it), and the same installer AppId (so the test install took
over the real install's uninstall entry and Start Menu group). The fresh-install test on 2026-12-04 had to move the user's
data aside by hand to look like a new PC.

A profile is a name. The real peeak. has none (""). Anything else is a sandbox that never touches the real one:
- where the name comes from: env PEEAK_PROFILE (a test run, and every process it starts), else profile.json beside
  peeak.exe ({"profile": "<name>"}), written only by a scratch installer (packaging\build_beta.py --scratch <name>).
- apply() points APPDATA and the user folder (USERPROFILE, HOME) of this process, and so of every tool and Claude run it
  starts, at %LOCALAPPDATA%\peeak-profiles\<name>\. Every module reads those at import, so apply() runs before any other
  peeak. module is imported. LOCALAPPDATA stays (Python, CapCut and the update downloads live there).
- MUTEX, APP_ID, TITLE and DEFAULT_PORT carry the name, so the real peeak. and a test copy can run side by side and never
  bring each other forward, group on the taskbar, or take each other's port.
"""
import json, os, re

ENV = "PEEAK_PROFILE"
_NAME_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
REAL_PORT = 8765
_STATE = {"name": None, "applied": False, "real_user": None}


def clean(name):
    """A profile name as given, or "" for the real peeak.; an unusable name is refused rather than taken as the real one."""
    n = str(name or "").strip()
    if not n or n.lower() in ("real", "default"):
        return ""
    if not _NAME_OK.match(n):
        raise ValueError(f"peeak. profile names are letters, digits, - and _ (up to 32): {n!r}")
    return n


def resolve(shell_dir=None):
    """The profile of this process: env PEEAK_PROFILE, else <shell_dir>\\profile.json (a scratch install), else ""."""
    if os.environ.get(ENV, "").strip():
        return clean(os.environ[ENV])
    if shell_dir:
        try:
            with open(os.path.join(shell_dir, "profile.json"), encoding="utf-8-sig") as f:
                return clean((json.load(f) or {}).get("profile"))
        except FileNotFoundError:
            return ""
        except (OSError, ValueError, AttributeError) as e:     # a broken marker must never fall back to the real data
            raise RuntimeError(f"profile.json beside peeak.exe can't be read ({e}): refusing to start on the real data") from e
    return ""


def root(name):
    """The sandbox folder of a profile: %LOCALAPPDATA%\\peeak-profiles\\<name> (real LOCALAPPDATA, never redirected)."""
    base = os.environ.get("LOCALAPPDATA") or os.path.join(_STATE["real_user"] or os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(base, "peeak-profiles", name)


def apply(name, root_dir=None):
    """Make this process (and everything it starts) a profile's: its own AppData and user folder. "" changes nothing.
    root_dir: the sandbox folder instead of the one under %LOCALAPPDATA% (the tests use a throwaway one)."""
    name = clean(name)
    _STATE["name"] = name
    if not name or _STATE["applied"]:
        return name
    _STATE["real_user"] = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    r = root_dir or root(name)
    home, roaming = os.path.join(r, "home"), os.path.join(r, "home", "AppData", "Roaming")
    for d in (roaming, os.path.join(home, "Desktop"), os.path.join(home, ".claude")):
        os.makedirs(d, exist_ok=True)
    # the real user folder stays known for finding PROGRAMS there (Claude Code's .local\bin\claude.exe), never data
    os.environ.update({ENV: name, "APPDATA": roaming, "USERPROFILE": home, "HOME": home, "PEEAK_REAL_USERPROFILE": _STATE["real_user"]})
    drive, rest = os.path.splitdrive(home)
    if drive:
        os.environ["HOMEDRIVE"], os.environ["HOMEPATH"] = drive, rest
    _STATE["applied"] = True
    return name


def name():
    return _STATE["name"] if _STATE["name"] is not None else clean(os.environ.get(ENV))


def is_real():
    return not name()


def mutex():
    n = name()
    return "Local\\peeak.app.single-instance" + (f".{n}" if n else "")


def app_id():
    n = name()
    return "peeak.app" + (f".{n}" if n else "")


def title():
    n = name()
    return "peeak." + (f" · test {n}" if n else "")


def default_port():
    """The real peeak. asks for 8765 (Claude's tools and mother tabs look there). A test copy takes any free port (0)."""
    return REAL_PORT if is_real() else 0
