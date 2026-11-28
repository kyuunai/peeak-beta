r"""Blur competitor logos into a copy of the job's master (2026-11-18, CR-061: the brief says no logos visible on the
drugstore products, blur any that show).

usage: blur_logos.py <job folder> [preview <seconds,...>]
Reads job.json "blur": [{"a": src_s, "e": src_s, "box": [x0, y0, x1, y1]}, ...] in master (source) seconds and pixels of
the upright 1080x1920 master. A moving logo gives "keys": [[t, x0, y0, x1, y1], ...] instead of "box" (linear between
keys). Writes <job>\master_blur.mov (same frames, audio copied), so the MP4 render and the CapCut project both link to the
blurred picture: set "master": "master_blur.mov" in job.json. Frames outside every range pass through untouched.
"preview" writes _edit\blur_preview_<t>.jpg stills instead, with the boxes drawn, for checking placement.
"""
import json, os, subprocess, sys
import cv2
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fastrender as FAST

JOB = os.path.normpath(sys.argv[1])
SPEC = json.load(open(os.path.join(JOB, "job.json"), encoding="utf-8"))
SRC = os.path.join(JOB, "master.mov")
OUT = os.path.join(JOB, "master_blur.mov")
W, H, FPS = 1080, 1920, 30
ZONES = SPEC.get("blur", [])


def boxes_at(t):
    out = []
    for z in ZONES:
        if not (z["a"] <= t < z["e"]):
            continue
        if "box" in z:
            out.append(z["box"])
            continue
        ks = z["keys"]
        if t <= ks[0][0]:
            out.append(ks[0][1:]); continue
        if t >= ks[-1][0]:
            out.append(ks[-1][1:]); continue
        for k0, k1 in zip(ks, ks[1:]):
            if k0[0] <= t <= k1[0]:
                u = (t - k0[0]) / (k1[0] - k0[0])
                out.append([a + (b - a) * u for a, b in zip(k0[1:], k1[1:])])
                break
    return out


def blur(fr, bx):
    """Strong blur inside the box with a feathered edge, so no hard rectangle shows."""
    x0, y0, x1, y1 = [int(round(v)) for v in bx]
    pad = 24
    X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
    roi = fr[Y0:Y1, X0:X1].astype(np.float32)
    k = max(31, (min(x1 - x0, y1 - y0) // 3) | 1)
    bl = cv2.GaussianBlur(roi, (k, k), 0)
    bl = cv2.GaussianBlur(bl, (k, k), 0)
    m = np.zeros(roi.shape[:2], np.float32)
    m[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = 1
    m = cv2.GaussianBlur(m, (2 * (pad // 2) + 1, 2 * (pad // 2) + 1), 0)[..., None]
    fr[Y0:Y1, X0:X1] = (bl * m + roi * (1 - m)).astype(np.uint8)


if len(sys.argv) > 2 and sys.argv[2] == "preview":
    ed = os.path.join(JOB, "_edit"); os.makedirs(ed, exist_ok=True)
    for t in [float(v) for v in sys.argv[3].split(",")]:
        p = FAST.reader(SRC, t, 1, W, H, FPS, False, hw=False)
        fr = FAST.grab(p, W, H).copy(); p.stdout.close(); p.wait()
        for bx in boxes_at(t):
            blur(fr, bx)
            cv2.rectangle(fr, (int(bx[0]), int(bx[1])), (int(bx[2]), int(bx[3])), (255, 0, 255), 2)
        cv2.imwrite(os.path.join(ed, f"blur_preview_{t:.2f}.jpg"), cv2.resize(fr, (540, 960)))
    sys.exit()

total = int(round(float(subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
                                        "stream=nb_read_packets", "-of", "csv=p=0", SRC], capture_output=True, text=True).stdout.strip())))
tmp = OUT + ".video.mp4"
p = FAST.reader(SRC, 0, total, W, H, FPS, False, hw=False)
o = FAST.writer(tmp, W, H, FPS)
done = 0
for f in range(total):
    fr = FAST.grab(p, W, H)
    if fr is None:
        raise SystemExit(f"short read at frame {f}")
    bxs = boxes_at(f / FPS)
    if bxs:
        fr = fr.copy()
        for bx in bxs:
            blur(fr, bx)
        done += 1
    o.stdin.write(np.ascontiguousarray(fr).tobytes())
p.stdout.close(); p.wait(); o.stdin.close(); o.wait()
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-i", SRC, "-map", "0:v", "-map", "1:a", "-c", "copy", OUT], check=True)
os.remove(tmp)
got = int(subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries", "stream=nb_read_packets",
                          "-of", "csv=p=0", OUT], capture_output=True, text=True).stdout.strip())
print(f"master_blur.mov frames {got} (master {total}) | {done} frames blurred | {'OK' if got == total else 'FRAME COUNT MISMATCH'}")
