"""Count hard cuts INCLUDING jump cuts inside one talking-head shot (the colour-histogram counter in study_ads.py misses those).
usage: jumpcuts.py <video dir> <report.json>   adds edit.jump_cuts, edit.jump_cpm, edit.jump_times, edit.jump_max_shot to each ad in report.json
       jumpcuts.py <export.mp4> [...]          QC pace check of finished exports against the UGC winner profile (pending rules: "PENDING - UGC winner rules (not in BETA 0.04).txt"): prints PASS/CHECK
Method: mean absolute difference of a 64x114 grey frame against the previous one; a cut is a spike over 3.5x the local median and over 6 grey levels, at least 0.25 s after the last."""
import os, sys, json, numpy as np, cv2
if all(a.lower().endswith((".mp4", ".mov")) for a in sys.argv[1:]) and sys.argv[1:]:
    VD, REP, rep = None, None, {}
    files = [(os.path.basename(a)[:-4], a) for a in sys.argv[1:]]
else:
    VD, REP = sys.argv[1], sys.argv[2]
    rep = json.load(open(REP, encoding="utf-8"))
    files = [(f[:-4], os.path.join(VD, f)) for f in sorted(os.listdir(VD)) if f.endswith(".mp4") and f[:-4] in rep]
for k, path in files:
    cap = cv2.VideoCapture(path); fps = cap.get(cv2.CAP_PROP_FPS) or 30
    prev, d = None, []
    while True:
        ok, fr = cap.read()
        if not ok: break
        g = cv2.cvtColor(cv2.resize(fr, (64, 114)), cv2.COLOR_BGR2GRAY).astype(np.float32)
        d.append(0.0 if prev is None else float(np.abs(g - prev).mean())); prev = g
    cap.release(); d = np.array(d); n = len(d); dur = n / fps
    w = int(fps)  # 1 s window
    cuts = []
    for i in range(1, n):
        lo, hi = max(0, i - w), min(n, i + w)
        med = np.median(np.delete(d[lo:hi], i - lo)) if hi - lo > 2 else 0
        if d[i] > 6 and d[i] > 3.5 * max(med, 0.5) and (not cuts or i / fps - cuts[-1] > 0.25):
            cuts.append(round(i / fps, 2))
    sh = np.diff([0] + cuts + [dur])
    if REP is None:  # QC mode
        cpm, mx, avg = len(cuts) / dur * 60, float(sh.max()), float(sh.mean())
        ok = (37 <= cpm <= 53 and mx <= 4.5) if dur < 120 else (avg <= 3.5 and mx <= 12)
        long_shots = [round(float(c), 2) for c, s in zip([0] + cuts, sh) if s > (4.5 if dur < 120 else 12)]
        print(f"{k}: {dur:.1f} s, {len(cuts)} cuts, {cpm:.1f}/min, avg shot {avg:.2f} s, longest {mx:.2f} s -> {'PASS' if ok else 'CHECK'}"
              + (f" | long shots start at {long_shots}" if long_shots else ""), flush=True)
        continue
    e = rep[k].setdefault("edit", {})
    e.update(jump_cuts=len(cuts), jump_cpm=round(len(cuts) / dur * 60, 1), jump_avg_shot=round(float(sh.mean()), 2),
             jump_max_shot=round(float(sh.max()), 2), jump_shots_over_4s=int((sh > 4).sum()), jump_cuts_first_3s=sum(1 for c in cuts if c < 3), jump_times=cuts)
    print(k, len(cuts), "cuts", e["jump_cpm"], "/min, avg", e["jump_avg_shot"], "max", e["jump_max_shot"], flush=True)
if REP:
    json.dump(rep, open(REP, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("done")
