r"""Which peeak. mother tabs aren't listening, and the command that starts each one's watcher again (BETA 0.05 PR-SESSION-02;
user 2026-11-28: "make sure that when i open claude and peeak. they automatically start running the moment both of those are
open"). The keep-alive scheduled task runs this every 10 minutes, and right away when the Claude app opens; for each line it
messages the Claude tab of that name to start its watcher. Read-only: it only reads peeak.'s heartbeats and settings.

usage: python -I -X utf8 tools\mother_check.py
prints one line per mother tab that isn't listening, nothing when all are:
  RESTART <tab name> | python -X utf8 PEEAK\autofix_watch.py --mother <clip|ai|all> --tab "<tab name>"
"""
import os, sys

PEEAK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK")
sys.path.insert(0, PEEAK)


def restarts(lis):
    """[(tab name, command)] for the mother tabs that aren't listening; one line when both types share a tab ("all")."""
    roles = [r for r in ("clip", "ai") if not lis.get(r) and lis.get(f"{r}_tab")]
    if len(roles) == 2 and lis["clip_tab"].strip().lower() == lis["ai_tab"].strip().lower():
        roles = ["all"]
    out = []
    for r in roles:
        name = lis["clip_tab"] if r in ("clip", "all") else lis["ai_tab"]
        out.append((name, f'python -X utf8 PEEAK\\autofix_watch.py --mother {r} --tab "{name}"'))
    return out


if __name__ == "__main__" and "--selftest" in sys.argv:
    both = {"clip": False, "ai": False, "clip_tab": "Clip jobs", "ai_tab": "AI ads"}
    assert [n for n, _ in restarts(both)] == ["Clip jobs", "AI ads"]
    assert restarts(dict(both, clip=True, ai=True)) == []
    assert restarts(dict(both, ai=True)) == [("Clip jobs", 'python -X utf8 PEEAK\\autofix_watch.py --mother clip --tab "Clip jobs"')]
    assert restarts(dict(both, ai_tab="clip JOBS"))[0][1].endswith('--mother all --tab "Clip jobs"')   # one tab for both
    print("mother_check selftest: ok")
elif __name__ == "__main__":
    import peeak_jobs
    for name, cmd in restarts(peeak_jobs.listeners()):
        print(f"RESTART {name} | {cmd}")
