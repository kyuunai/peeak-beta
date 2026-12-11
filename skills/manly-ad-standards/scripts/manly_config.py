"""Per-editor paths for the Manly scripts. The installer writes ~/.claude/manly-config.json:
  {"work_dir": "...MANLY WORK", "library_dir": "...MANLY CONTENTS", "capcut_drafts_dir": "..."}
Each value can also be overridden with an env var: MANLY_WORK_DIR, MANLY_LIBRARY_DIR, MANLY_CAPCUT_DRAFTS_DIR.
Optional "library_drive_label" (e.g. "PHAT BOI"): if library_dir's drive letter changes, the same folder is found on the drive with that name.
Import from any script with:
  sys.path.insert(0, os.path.expanduser("~/.claude/skills/manly-ad-standards/scripts")); import manly_config as MC
"""
import json, os, re, subprocess, sys

CONFIG_PATH = os.path.expanduser("~/.claude/manly-config.json")
IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"

try:
    with open(CONFIG_PATH, encoding="utf-8") as fh:
        _CFG = json.load(fh)
except (OSError, ValueError):
    _CFG = {}


def get(key, default=""):
    v = os.environ.get("MANLY_" + key.upper()) or _CFG.get(key) or default
    return os.path.expanduser(v) if isinstance(v, str) else v


def _drive_by_label(label):
    """Drive letter (e.g. "Z:") of the volume with this name on Windows, or "" if it isn't plugged in."""
    if not (IS_WIN and label):
        return ""
    import ctypes, string
    buf = ctypes.create_unicode_buffer(261)
    for d in string.ascii_uppercase:
        root = d + ":\\"
        if os.path.exists(root) and ctypes.windll.kernel32.GetVolumeInformationW(root, buf, 261, None, None, None, None, 0) and buf.value == label:
            return d + ":"
    return ""


def _library():
    """library_dir from the config. If its drive letter changed, find the same folder on the drive named library_drive_label."""
    lib = get("library_dir")
    if lib and not os.path.isdir(lib) and re.match(r"^[A-Za-z]:", lib):
        d = _drive_by_label(_CFG.get("library_drive_label", ""))
        if d and os.path.isdir(d + lib[2:]):
            return d + lib[2:]
    return lib


if IS_WIN:
    _CAPCUT_DEFAULT = os.path.join(os.environ.get("LOCALAPPDATA", ""), "CapCut", "User Data", "Projects", "com.lveditor.draft")
else:
    _CAPCUT_DEFAULT = "~/Movies/CapCut/User Data/Projects/com.lveditor.draft"

WORK = get("work_dir")
LIBRARY = _library()
CAPCUT_DRAFTS = get("capcut_drafts_dir", _CAPCUT_DEFAULT)
VENV = os.path.expanduser("~/.claude/skills/.venv-aaf")
PYTHON = os.path.join(VENV, "Scripts", "python.exe") if IS_WIN else os.path.join(VENV, "bin", "python")


def need_library():
    if not LIBRARY or not os.path.isdir(LIBRARY):
        sys.exit(f"MANLY CONTENTS library not found ({LIBRARY or 'not set'}). Set library_dir in {CONFIG_PATH}.")
    return LIBRARY


def capcut_running():
    """True if CapCut is open (it rewrites its project list on exit, so builders refuse to run). Asked twice, 30 s each;
    when the system still can't tell, it counts as open (2026-12-05: a failed check used to crash or hang the builder)."""
    cmd = ["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/NH"] if IS_WIN else ["pgrep", "-x", "CapCut"]
    err = None
    for _ in range(2):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            return "capcut.exe" in r.stdout.lower() if IS_WIN else r.returncode == 0
        except (OSError, subprocess.SubprocessError) as e:
            err = e
    print(f"(could not tell whether CapCut is running: {type(err).__name__}: {err}; counted as open, to be safe)", file=sys.stderr)
    return True


def ui_font():
    """A system sans font for rendered cards (Helvetica on Mac, Arial on Windows)."""
    for f in ("/System/Library/Fonts/Helvetica.ttc", r"C:\Windows\Fonts\arial.ttf", "/Library/Fonts/Arial.ttf"):
        if os.path.exists(f):
            return f
    return "DejaVuSans.ttf"
