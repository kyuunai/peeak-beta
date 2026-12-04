r"""B-roll used in recent jobs, so the next job picks different clips (user, 2026-11-09, after C-93: "be more diverse with the
b-roll choice ... pretty much the same from the last project").

usage: broll_recent.py [jobs back, default 5] [--ids]
Reads every job's B-roll from three places: my build plans (GDRIVE CLIPS\<job>\_edit\plan.json), the Pics.io clips fetched
into the job (<job>\_edit\picsio.json, written by picsio_get.py; listed as PICS:<asset id>, 2026-11-26) and the reviewer's saved CapCut
timelines (every Timelines\*\draft_content.json, else draft_info.json, of projects whose name starts with the job code).
Prints, newest job first, the clips each job used, then one avoid list of library IDs for the last N jobs.
Pick B-roll for the new job from outside that list (A2.9); widen the search before ever repeating one.
"""
import glob, json, os, re, sys

N = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 5
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK"))
import peeak_paths  # noqa: E402  (friends' bug report, 2026-12-01: the job root was the author's Desktop path)
WORK = peeak_paths.work_root()
CAP = os.path.expandvars(r"%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft")
def cid(p):
    """Library ID (P1776, M0425, P1652-2) when the name has one, else the file name (Pics.io copies)."""
    b = os.path.basename(p)
    m = re.search(r"_([A-Z]\d{4}(?:-\d)?)\.\w+$", b)
    return m.group(1) if m else b
jobs = {}
for d in [d for d in peeak_paths.job_dirs() if re.search(r"_(CR|C)-\d+", os.path.basename(d))]:   # month folders too
    code = re.search(r"CR-\d+|C-\d+", d).group(0)
    used, t = set(), 0.0
    pj = os.path.join(d, "_edit", "plan.json")
    if os.path.isfile(pj):
        t = os.path.getmtime(pj)
        for b in json.load(open(pj, encoding="utf-8")).get("broll", {}).values():
            used.add(("mine", cid(b["file"])))
    led = os.path.join(d, "_edit", "picsio.json")   # Pics.io clips fetched into the job (picsio_get.py), by asset id: renamed copies too
    if os.path.isfile(led):
        t = max(t, os.path.getmtime(led))
        try:
            used |= {("mine", "PICS:" + x["id"]) for x in json.load(open(led, encoding="utf-8"))}
        except (OSError, ValueError, KeyError, TypeError):
            pass
    for proj in (glob.glob(os.path.join(CAP, f"Oct26_{code} *")) if code.startswith("C-") else glob.glob(os.path.join(CAP, f"*_{code} *"))):
        for f in glob.glob(os.path.join(proj, "Timelines", "*", "draft_content.json")) or glob.glob(os.path.join(proj, "Timelines", "*", "draft_info.json")):
            try:
                v = json.load(open(f, encoding="utf-8"))
            except Exception:
                continue
            t = max(t, os.path.getmtime(f))
            for m in v.get("materials", {}).get("videos", []):
                p = m.get("path", "")
                if "MANLY CONTENTS" in p or "pics.io stuff" in p:
                    used.add(("reviewer" if f.endswith("draft_content.json") else "mine", cid(p)))
    if used:
        jobs[code] = (t, used)
order = sorted(jobs, key=lambda k: -jobs[k][0])
avoid = set()
for k in order[:N]:
    ids = sorted({i for _, i in jobs[k][1]})
    avoid |= set(ids)
    print(f"{k}: {' '.join(ids)}")
print(f"\nAVOID (last {min(N, len(order))} jobs, {len(avoid)} clips): {' '.join(sorted(avoid))}")
