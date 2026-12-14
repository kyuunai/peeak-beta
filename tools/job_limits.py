r"""How many jobs Claude may run at once, and how many new jobs a check may prep (user, 2026-11-23).

The user: "prep 3 at a time or what the user wants so they can change the value in the setup, then include the choice to
change how many jobs are going to be started, like 3 as the default ... 1-10 as the range". Both numbers live in peeak.'s
engine settings, %APPDATA%\peeak\engine.json, which peeak.'s Setup edits:
  max_jobs  jobs started and building at once (chat "next job" / peeak.'s Start job, and peeak.'s headless engine), 1-10, default 2 (user 2026-11-23: "default 2 on this laptop")
  prep_max  new clip jobs the new-job check preps per run (PR-INTAKE-05), 1-10, default 3
  broll_source  where B-roll mainly comes from (Setup > The engine > Jobs, "B-roll mainly from"; user 2026-11-26):
            picsio (the default: Pics.io, newest uploads first) | folder (Setup > Media folders, else the B-roll library);
            the other one is the fallback (BETA 0.05 R-BROLL-04, L1 broll.source; tools\broll_suggest.py reads it)
A missing or unreadable value falls back to its default (max_jobs 2, prep_max 3); every value is clamped to 1-10. BETA 0.05 L1 jobs.max_active and
jobs.prep_max point here; PR-INTAKE-02 step 1, PR-INTAKE-05 step 1 and PR-BUILD-04 step 6 read it.

usage: job_limits.py            print {"max_jobs": n, "prep_max": n, "checks": level, "source": path}
       job_limits.py max_jobs   print just that number (or prep_max, or checks: express | thorough,
                                or auto_prep: true | false, whether peeak. preps new clip jobs itself,
                                or broll_source: picsio | folder)
Read-only.
Where it reads them (2026-11-24, found by the peeak. session): a tool run from a Claude session sees a private, stale
copy of %APPDATA%\peeak (Windows' packaged-app redirect), while peeak. itself writes the real file. So the settings come
from peeak.'s own API first, GET http://127.0.0.1:<port from PEEAK\port.json>/api/engine ("settings"); the file is only
the fallback when peeak. isn't running, and "source" says which one answered.
"""
import json, os, sys, urllib.request

PATH = os.path.join(os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming"), "peeak", "engine.json")
PORT_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK", "port.json")
DEFAULT, LO, HI = 3, 1, 10
DEFAULTS = {"max_jobs": 2, "prep_max": 3}


def _from_api():
    try:
        with open(PORT_FILE, encoding="utf-8-sig") as f:
            port = int(json.load(f).get("port") or 8765)
    except (OSError, ValueError, TypeError):
        port = 8765
    url = f"http://127.0.0.1:{port}/api/engine"
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            s = json.load(r).get("settings")
        return (s, url) if isinstance(s, dict) else (None, None)
    except Exception:
        return None, None


def _checks(raw):
    """Setup ▸ Checks (2026-12-14): express | thorough (default); balanced and fastest from before read as express."""
    lvl = str((raw or {}).get("checks", "thorough") or "").strip().lower()
    return "express" if lvl in ("express", "balanced", "fastest") else "thorough"


def limits():
    raw, src = _from_api()
    if raw is not None:
        out_src = src
    else:
        out_src = PATH + " (peeak. not answering: this may be a stale copy)"
        try:
            with open(PATH, encoding="utf-8-sig") as f:
                raw = json.load(f) or {}
        except (OSError, ValueError):
            raw = {}
    out = {}
    for key in ("max_jobs", "prep_max"):
        try:
            out[key] = max(LO, min(HI, int(raw.get(key, DEFAULTS[key]))))
        except (TypeError, ValueError):
            out[key] = DEFAULTS[key]
    # the check level for studio rounds (user 2026-11-23: "an optional toggle in the setup to turn on/off the gate checks";
    # they chose Thorough): thorough = strategist + quality checker every round (today's way); balanced = builds full,
    # the user's own notes fast lane / editor + gate + quality checker, no strategist; fastest = the gate only. The
    # machine gate (qc_project.py) runs at every level.
    out["checks"] = _checks(raw)
    # peeak. preps new clip jobs itself when this is on (Setup > Jobs, default on; user 2026-11-23: "whenever Peak gets a
    # job that is not AI, automatically download all the files of that job ... Prep it"): the new-job check then only
    # reports new jobs and leaves the prep to peeak. (PR-INTAKE-05 step 1)
    ap = raw.get("auto_prep", True)
    out["auto_prep"] = ap if isinstance(ap, bool) else str(ap).strip().lower() not in ("false", "0", "no", "off", "")
    bs = str(raw.get("broll_source", "picsio")).strip().lower()
    out["broll_source"] = bs if bs in ("picsio", "folder") else "picsio"
    out["source"] = out_src
    return out


if __name__ == "__main__":
    lim = limits()
    if len(sys.argv) > 1:
        key = sys.argv[1]
        if key not in ("max_jobs", "prep_max", "checks", "auto_prep", "broll_source"):
            sys.exit("job_limits.py: give max_jobs, prep_max, checks, auto_prep or broll_source")
        print(str(lim[key]).lower() if isinstance(lim[key], bool) else lim[key])
    else:
        print(json.dumps(lim))
