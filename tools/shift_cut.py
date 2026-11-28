r"""After a cut-list change, move cached word times and pinned caption breaks with the audio (2026-11-09, after C-54).

usage: shift_cut.py <job folder>
cut_clean.py saves the previous cut list as _analysis\cutlist_prev.json. This maps every old timeline time to the new
timeline through the segment it sits in (same segment names), then rewrites cut_words.json and breaks.json (backups:
*.prev). Saves a fresh Whisper pass and keeps pinned breaks on the same word, so captions can't drift by a frame (C-54
lost a re-render to that). Times inside a segment whose own start moved are moved with that segment; a word that sat in
a trimmed-away edge lands on the segment edge and is listed.
"""
import json, os, shutil, sys

JOB = sys.argv[1]
AN = os.path.join(JOB, "_analysis")
FPS = 30
old = {c["n"]: c for c in json.load(open(os.path.join(AN, "cutlist_prev.json")))}
new = {c["n"]: c for c in json.load(open(os.path.join(AN, "cutlist.json")))}
spans = []
for n, o in old.items():
    if n in new:
        c = new[n]
        spans.append((o["tl_f"] / FPS, (o["tl_f"] + o["f_out"] - o["f_in"]) / FPS, o["src_in"], c["tl_f"] / FPS, c["src_in"], c["src_out"], n))
spans.sort()
moved = []


def mv(t):
    for a, b, osrc, na, nsrc_in, nsrc_out, n in spans:
        if a - 1e-6 <= t < b + 1e-6:
            src = osrc + (t - a)
            cl = min(max(src, nsrc_in), nsrc_out)
            if abs(cl - src) > 1e-6:
                moved.append((n, round(t, 3)))
            return round(na + (cl - nsrc_in), 3)
    return t


wp = os.path.join(AN, "cut_words.json")
if os.path.isfile(wp):
    shutil.copy(wp, wp + ".prev")
    w = json.load(open(wp, encoding="utf-8"))
    for v in w:
        v["s"], v["e"] = mv(v["s"]), mv(v["e"])
    json.dump(w, open(wp, "w", encoding="utf-8"), indent=0)
bp = os.path.join(AN, "breaks.json")
if os.path.isfile(bp):
    shutil.copy(bp, bp + ".prev")
    b = json.load(open(bp))
    out = {k: mv(v) for k, v in b.items()}
    for k in b:
        if abs(out[k] - b[k]) > 1e-4:
            print(f"break {k}: {b[k]:.3f} -> {out[k]:.3f}")
    json.dump(out, open(bp, "w"), indent=0)
deltas = sorted({round(s[3] - s[0], 3) for s in spans})
print("segment shifts (s):", deltas)
if moved:
    print("times that sat in a trimmed edge, now on the segment edge:", moved[:20])
