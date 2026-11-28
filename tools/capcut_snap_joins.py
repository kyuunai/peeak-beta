r"""Close sub-frame gaps and overlaps between clips in an existing CapCut project (CR-059 review, 2026-11-18).

usage: capcut_snap_joins.py "<project name>" [--write]

Projects built before the build_capcut_seg.py fix rounded start and length separately, so joins landed 1 us apart:
a gap on a video track shows a black frame, an overlap on the caption track shows two captions at once. This moves
only the END of the earlier clip onto the START of the next one when they miss by less than one frame, and snaps a
last clip that misses the timeline end by less than a frame. Nothing else changes, so hand edits stay as they are.
Each timeline's loaded file (draft_content.json, or draft_info.json if never opened) is fixed; originals go to
<project>\_snap_backup_<time>. Dry run without --write. Run with CapCut closed."""
import json, os, shutil, sys, time

_CP = os.path.expanduser("~/.claude/skills/manly-ad-standards/scripts/capcut_preset")
sys.path[:0] = [_CP, os.path.dirname(_CP)]
import manly_config as MC

NAME = sys.argv[1]
WRITE = "--write" in sys.argv
ROOT = os.path.expandvars(r"%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft")
P = os.path.join(ROOT, NAME)
if not os.path.isdir(P):
    sys.exit("no project " + P)
if WRITE and MC.capcut_running():
    sys.exit("Quit CapCut first.")


def fix(d):
    frame = 1e6 / float(d.get("fps") or 30)
    n = 0
    total = d.get("duration", 0)
    for tr in d.get("tracks", []):
        ss = sorted(tr["segments"], key=lambda s: s["target_timerange"]["start"])
        for a, b in zip(ss, ss[1:]):
            ta = a["target_timerange"]; end = ta["start"] + ta["duration"]
            miss = b["target_timerange"]["start"] - end
            if miss and abs(miss) < frame:
                ta["duration"] += miss
                if a.get("source_timerange"):
                    a["source_timerange"]["duration"] += miss
                n += 1
        if ss:
            ta = ss[-1]["target_timerange"]; miss = total - (ta["start"] + ta["duration"])
            if miss and abs(miss) < frame:
                ta["duration"] += miss
                if ss[-1].get("source_timerange"):
                    ss[-1]["source_timerange"]["duration"] += miss
                n += 1
    return n


files = []
for dp, _, fs in os.walk(P):
    if "_snap_backup_" in dp or os.sep + "patch" in dp:
        continue
    # CapCut loads draft_content.json once a timeline has been opened; until then draft_info.json. Only the loaded file is
    # fixed, so an opened timeline keeps draft_info.json as the original build to compare hand edits against (P4).
    for f in ("draft_content.json", "draft_info.json"):
        if f in fs:
            files.append(os.path.join(dp, f))
            break
bk = os.path.join(P, "_snap_backup_" + time.strftime("%Y%m%d_%H%M%S"))
total = 0
for f in sorted(files):
    d = json.load(open(f, encoding="utf-8"))
    if "tracks" not in d:
        continue
    n = fix(d)
    total += n
    print(f"{os.path.relpath(f, P):70s} {n:3d} joins")
    if WRITE and n:
        dst = os.path.join(bk, os.path.relpath(f, P))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(f, dst)
        with open(f, "w", encoding="utf-8") as h:
            json.dump(d, h, ensure_ascii=False, separators=(",", ":"))
print(("fixed" if WRITE else "would fix"), total, "joins" + ("; backup in " + bk if WRITE and total else ""))
