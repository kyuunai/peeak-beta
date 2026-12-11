r"""Which peeak. mother tabs aren't listening, and the command that starts each one's watcher again (BETA 0.05 PR-SESSION-02;
user 2026-11-28: "make sure that when i open claude and peeak. they automatically start running the moment both of those are
open"). The keep-alive scheduled task runs this every 10 minutes, and right away when the Claude app opens; for each line it
messages the Claude tab of that name to start its watcher. Read-only: it only reads peeak.'s heartbeats and settings, and asks
the open peeak. where its folder is.

It checks the peeak. that is open, wherever it is (2026-12-04): each copy has its own requests and heartbeats in
<its folder>\previews, and until then this checked only the copy next to this script. On a PC with a source copy and an
installed one (BETA-01 and Desktop\peeak), it kept the unused copy's watchers alive, asked a tab every 10 minutes to start
a watcher nobody needed, and never noticed when the open copy's watchers stopped. With no peeak. open, nothing is needed.

usage: python -I -X utf8 tools\mother_check.py
prints one line per mother tab that isn't listening, nothing when all are (the path is the open copy's, so it runs from
any folder):
  RESTART <tab name> | python -X utf8 "<its PEEAK folder>\autofix_watch.py" --mother <clip|ai|all> --tab "<tab name>"
"""
import json, os, sys, urllib.request

PEEAK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK")
SETTINGS = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak", "settings.json")


def port():
    """peeak.'s port: the one in its settings, else the real peeak.'s 8765 (peeak_profile.REAL_PORT)."""
    try:
        with open(SETTINGS, encoding="utf-8-sig") as f:
            return int(json.load(f).get("port") or 8765)
    except (OSError, ValueError, TypeError, AttributeError):
        return 8765


def open_home(ask=None):
    """The folder of the peeak. that is open (its review_server.py, previews\\), or None when none answers."""
    try:
        if ask is None:
            with urllib.request.urlopen(f"http://127.0.0.1:{port()}/api/debug", timeout=5) as r:
                ask = json.loads(r.read().decode("utf-8"))
        here = str(((ask or {}).get("server") or {}).get("here") or "")
    except (OSError, ValueError):
        return None
    return os.path.normpath(here) if here and os.path.isfile(os.path.join(here, "review_server.py")) else None


def restarts(lis, home=PEEAK):
    """[(tab name, command)] for the mother tabs that aren't listening; one line when both types share a tab ("all")."""
    roles = [r for r in ("clip", "ai") if not lis.get(r) and lis.get(f"{r}_tab")]
    if len(roles) == 2 and lis["clip_tab"].strip().lower() == lis["ai_tab"].strip().lower():
        roles = ["all"]
    out = []
    for r in roles:
        name = lis["clip_tab"] if r in ("clip", "all") else lis["ai_tab"]
        out.append((name, f'python -X utf8 "{os.path.join(home, "autofix_watch.py")}" --mother {r} --tab "{name}"'))
    return out


if __name__ == "__main__" and "--selftest" in sys.argv:
    both = {"clip": False, "ai": False, "clip_tab": "Clip jobs", "ai_tab": "AI ads"}
    assert [n for n, _ in restarts(both)] == ["Clip jobs", "AI ads"]
    assert restarts(dict(both, clip=True, ai=True)) == []
    assert restarts(dict(both, ai=True), r"C:\kit\PEEAK") == [
        ("Clip jobs", r'python -X utf8 "C:\kit\PEEAK\autofix_watch.py" --mother clip --tab "Clip jobs"')]
    assert restarts(dict(both, ai_tab="clip JOBS"))[0][1].endswith('--mother all --tab "Clip jobs"')   # one tab for both
    assert open_home({"server": {"here": PEEAK}}) == os.path.normpath(PEEAK)      # this kit's own copy, when it's the open one
    assert open_home({"server": {"here": os.path.dirname(PEEAK)}}) is None         # not a peeak. folder
    assert open_home({}) is None
    print("mother_check selftest: ok")
elif __name__ == "__main__":
    home = open_home()
    if home:                                       # that copy's own code reads its own heartbeats (peeak_jobs.HERE)
        sys.path.insert(0, home)
        sys.dont_write_bytecode = True             # nothing written into that copy's folder
        import peeak_jobs
        for name, cmd in restarts(peeak_jobs.listeners(), home):
            print(f"RESTART {name} | {cmd}")
