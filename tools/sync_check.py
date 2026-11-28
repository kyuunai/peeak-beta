r"""Lip-sync check on a CapCut timeline: does every A-roll picture show the same source moment as the voice under it?

usage: sync_check.py <job folder> <CapCut project folder> [timeline file name: draft_info.json | draft_content.json]

Why (user, 2026-11-09): "DO NOT REPLACE THE CLIPS, JUST TRIM IT SO THAT THEY SYNC PROPERLY WITH THE AUDIO". The old gate in
qc_job.py only compared plan.json to the cut list, so it could not see the CapCut project itself. This reads each timeline
in the project, samples every 1/30 s, and maps both the picture (master.mov) and the VO clip (audio_segments\<n>.wav, cut from
the raw take at src_in - 0.5 s) back to the raw take. Any gap over half a frame is a sync error. Exit 1 if any are found.
"""
import glob, json, os, sys

JOB, PROJ = sys.argv[1], sys.argv[2]
NAMES = [sys.argv[3]] if len(sys.argv) > 3 else ["draft_info.json", "draft_content.json"]
AN = os.environ.get("MANLY_AN_DIR") or os.path.join(JOB, "_analysis")
cut = {c["n"]: c for c in json.load(open(os.path.join(AN, "cutlist.json")))}
HANDLE = 0.5
TOL = 0.5 / 30
S = 1e6


def wav_origin(path):
    """Raw-take time of sample 0 of a VO clip, or None for audio this check doesn't know (music, SFX, the full mix)."""
    n = os.path.splitext(os.path.basename(path))[0]
    c = cut.get(n)
    return None if c is None else max(0.0, c["src_in"] - HANDLE)


def is_aroll(path):
    return os.path.basename(path).lower() == "master.mov" or os.path.basename(os.path.dirname(path)).lower() == os.path.basename(JOB).lower()


def check(f):
    d = json.load(open(f, encoding="utf-8"))
    mats = {m["id"]: m for k in ("videos", "audios") for m in d["materials"].get(k, [])}
    vid, aud = [], []
    for t in d["tracks"]:
        for s in t["segments"]:
            m = mats.get(s["material_id"])
            if not m or not m.get("path"):
                continue
            tt, st = s["target_timerange"], s["source_timerange"]
            speed = s.get("speed", 1.0) or 1.0
            row = (tt["start"] / S, (tt["start"] + tt["duration"]) / S, st["start"] / S, speed, m["path"])
            if t["type"] == "video" and is_aroll(m["path"]) and s.get("visible", True):   # hidden clips never show
                vid.append(row)
            elif t["type"] == "audio" and wav_origin(m["path"]) is not None and s.get("volume", 1.0) > 0:
                aud.append(row)
    bad, checked, muted = [], 0, 0
    for a, b, src, sp, p in sorted(vid):
        t = a + 0.5 / 30
        while t < b:
            under = [r for r in aud if r[0] <= t < r[1]]
            if under:
                a2, _, src2, sp2, p2 = under[0]
                pic = src + (t - a) * sp
                voice = wav_origin(p2) + src2 + (t - a2) * sp2
                checked += 1
                if abs(pic - voice) > TOL:
                    bad.append((round(t, 2), round(pic, 3), round(voice, 3), round(pic - voice, 3), os.path.basename(p2)))
            else:
                muted += 1
            t += 1 / 30
    return bad, checked, muted, len(vid)


fails = 0
for f in sorted(glob.glob(os.path.join(PROJ, "Timelines", "*", "*.json"))):
    if os.path.basename(f) not in NAMES:
        continue
    names = {t["id"]: t["name"] for t in json.load(open(os.path.join(PROJ, "Timelines", "project.json")))["timelines"]}
    tl = names.get(os.path.basename(os.path.dirname(f)), "?")
    bad, checked, muted, nv = check(f)
    print(f"{tl:6s} {os.path.basename(f):20s} {nv} A-roll clips, {checked} frames checked, {muted} frames with no VO clip under them: "
          + ("IN SYNC" if not bad else f"{len(bad)} FRAMES OUT OF SYNC"))
    # group consecutive bad frames into runs: (timeline start, end, offset picture-minus-voice, VO clip)
    runs = []
    for t, pic, voice, off, wav in bad:
        if runs and abs(t - runs[-1][1] - 1 / 30) < 0.02 and abs(off - runs[-1][2]) < TOL:
            runs[-1][1] = t
        else:
            runs.append([t, t, off, wav])
    for r in runs:
        print(f"   {r[0]:6.2f}-{r[1]:6.2f} s  picture is {r[2]:+.3f} s from its voice ({r[3]})")
    fails += bool(bad)
sys.exit(1 if fails else 0)
