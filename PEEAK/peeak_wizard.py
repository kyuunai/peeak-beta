r"""The first-run setup's own state, kept by the server (root-cause fix, 2026-12-04).

The welcome / "Let Claude handle it" checklist kept where you were only in the page's memory and its typed boxes, and the login
in the page's localStorage, which belongs to one port. So anything that drew the page again lost it: bringing peeak. forward,
tray ▸ Restart, the page refreshing itself after an update, a restart on another port. The name you'd picked was saved at once
while the checklist wasn't, so a reload showed "Continue as <name>" with the rest of setup gone, and "not you?" only forgot
the pick on the page while the wrong person stayed saved.

Now the page draws the setup from this state and writes every change to it as it happens:
- active, auto, step: which screen of the setup, and whether it's the checklist ("Let Claude handle it")
- name, fio, broll: what's typed in the name, Frame.io and B-roll boxes (drafts, kept while you type)
- picked: the Notion person confirmed as you (saved as the editor only on your yes); prev: the editor before that, which
  "not you?" puts back (or clears)
- signed, fio_ok, broll_ok, tg_ok, notion_ok: what's done, for the summary; bsrc: the B-roll choice (picsio | folder)
- steps5: the step number counts the 5-step setup of 1.0.29 (without it, a 1.0.28 step number is moved over)
- finished: when "Open peeak." was pressed; login: the editor id this PC logged in as (any port)
It lives in %APPDATA%\peeak\setup_wizard.json, so each peeak. profile has its own (peeak_profile.py). No tokens or keys.
"""
import json, os, threading, time

APPDATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak")
FILE = os.path.join(APPDATA, "setup_wizard.json")
_LOCK = globals().get("_LOCK", threading.Lock())      # kept across a reload (_fresh)
TEXT = {"name": 120, "fio": 400, "broll": 400, "bsrc": 16, "login": 64, "finished": 32}
FLAGS = ("active", "auto", "signed", "fio_ok", "broll_ok", "tg_ok", "notion_ok", "steps5")   # steps5: the 5-step setup (2026-12-14)
PEOPLE = ("picked", "prev")


def _person(p):
    if not isinstance(p, dict) or not str(p.get("id") or "").strip():
        return None
    return {k: str(p.get(k) or "")[:200] for k in ("id", "name", "email")}


def _read():
    """The saved state; {} when there's none. A file that can't be read raises (a save must never replace it with less)."""
    try:
        with open(FILE, encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        return {}
    return d if isinstance(d, dict) else {}


def get():
    with _LOCK:
        try:
            return _read()
        except (OSError, ValueError):
            return {}


def update(patch):
    """Merge the allowed keys of patch in and save; returns the whole state. Unknown keys are ignored; None removes a key."""
    if not isinstance(patch, dict):
        raise ValueError("a JSON object is needed")
    with _LOCK:
        d = _read()
        for k, v in patch.items():
            if k in TEXT:
                ok = v if v is None else str(v)[:TEXT[k]]
            elif k in FLAGS:
                ok = v if v is None else bool(v)
            elif k == "step":
                ok = v if v is None else max(0, min(10, int(v)))
            elif k in PEOPLE:
                ok = _person(v)
            else:
                continue
            if ok is None:
                d.pop(k, None)
            else:
                d[k] = ok
        d["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
        os.makedirs(APPDATA, exist_ok=True)
        tmp = f"{FILE}.{os.getpid()}.{threading.get_ident()}.tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=1)
            for i in range(40):
                try:
                    os.replace(tmp, FILE)
                    break
                except PermissionError:
                    if i == 39:
                        raise
                    time.sleep(0.05)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        return d
