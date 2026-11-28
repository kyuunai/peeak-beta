r"""Frames of a job's master.mov on one contact sheet with the framing.safe_y_px lines, and each cut clip's head top, so
no build writes its own sheet or strip script again (2026-11-27: CR-013, CR-053 and CR-055 each wrote 1 to 4; 3.6 min of
CR-055's cut phase).

usage: frames.py <job folder> <out.jpg> <t[:label] | a-b@step>[,...] [--video <file>] [--cols 8]
       frames.py <job folder> --heads
       frames.py --self-check
Times are seconds on the source (master.mov; --video: another file, relative to the job folder or absolute).
a-b@step is every step s from a to b. Each tile is the frame at 1.0x on the 1080x1920 canvas (another shape is fitted
inside it, as CapCut places it) with both framing.safe_y_px lines and its time and label: the mirror check (label text,
ring hand), takes and lines by picture, the picture at a head, a B-roll in-point. Writes only <out.jpg>.
--heads: each cut clip's head top on the canvas at 1.0x (every 0.1 s, headroom_check.py's measure; HEADTOPS.md gives it
per take) with its take; "OVER" = the head crosses the top line, so the clip needs framing (R-MOVE-02).
"""
import argparse, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import headroom_check as HC

TW, TH = 270, 480  # tile = the 1080x1920 canvas at a quarter


def parse(items):
    """'1.5:hook,2-3@0.5' -> [(1.5, 'hook'), (2.0, ''), (2.5, ''), (3.0, '')]"""
    out = []
    for it in ",".join(items).split(","):
        if "@" in it:
            rng, step = it.split("@")
            a, b = map(float, rng.split("-"))
            out += [(round(a + k * float(step), 3), "") for k in range(int((b - a) / float(step) + 1e-6) + 1)]
        elif it:
            t, _, lab = it.partition(":")
            out.append((float(t), lab))
    return out


def tile(bgr, text, lines):
    """The frame fitted inside a quarter-size canvas, both lines drawn, the text along the bottom."""
    h, w = bgr.shape[:2]
    k = min(TW / w, TH / h)
    fw, fh = max(1, round(w * k)), max(1, round(h * k))
    t = np.zeros((TH, TW, 3), np.uint8)
    x0, y0 = (TW - fw) // 2, (TH - fh) // 2
    t[y0:y0 + fh, x0:x0 + fw] = cv2.resize(bgr, (fw, fh), interpolation=cv2.INTER_AREA)
    for y in lines:
        cv2.line(t, (0, round(y * TH / 1920)), (TW, round(y * TH / 1920)), (0, 0, 255), 1)
    cv2.rectangle(t, (0, TH - 20), (TW, TH), (0, 0, 0), -1)
    cv2.putText(t, text[:30], (4, TH - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
    return t


def grab(path, t):
    """The frame at t s (ffmpeg's accurate seek, as headroom_check.decode), DEC_W wide; None past the end."""
    r = subprocess.run([HC.FF, "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", path, "-frames:v", "1", "-vf",
                        f"scale={HC.DEC_W}:-2", "-c:v", "bmp", "-f", "image2pipe", "-"], capture_output=True)
    return cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_COLOR) if r.stdout else None


def sheet(path, want, out, cols=8):
    lines = HC.safe_lines()
    with ThreadPoolExecutor(4) as ex:
        frames = list(ex.map(lambda w: grab(path, w[0]), want))
    tiles = []
    for (t, lab), fr in zip(want, frames):
        fr = fr if fr is not None else np.zeros((1920, 1080, 3), np.uint8)
        tiles.append(tile(fr, f"{t:.2f} {lab}".strip(), lines))
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    cv2.imwrite(out, np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]),
                [cv2.IMWRITE_JPEG_QUALITY, 85])
    return len(want)


def heads(job):
    an = os.path.join(job, "_analysis")
    cut = json.load(open(os.path.join(an, "cutlist.json"), encoding="utf-8"))
    takes = json.load(open(os.path.join(an, "takes.json"), encoding="utf-8"))
    master, top = os.path.join(job, "master.mov"), HC.safe_lines()[0]
    for c in cut:
        ts = list(np.arange(c["src_in"], c["src_out"], 0.1))
        ys = [v[0] * 1920 for v in HC.heads_for(master, ts).values() if v]
        take = [k["take"] for k in takes if k["start_s"] <= c["src_in"] + 1e-6][-1].split("\\")[-1]
        if ys:
            print(f"{c['n']:5s} {take:20s} {c['src_in']:7.2f}-{c['src_out']:7.2f}  head top min {min(ys):5.0f}"
                  f"  median {np.median(ys):5.0f}  ({len(ys)}/{len(ts)} frames){'  OVER' if min(ys) < top else ''}")
        else:
            print(f"{c['n']:5s} {take:20s} {c['src_in']:7.2f}-{c['src_out']:7.2f}  no person found")


def self_check():
    assert parse(["1.5:hook,2-3@0.5"]) == [(1.5, "hook"), (2.0, ""), (2.5, ""), (3.0, "")], parse(["1.5:hook,2-3@0.5"])
    assert parse(["4", "5:a b"]) == [(4.0, ""), (5.0, "a b")]
    t = tile(np.full((1920, 1080, 3), 255, np.uint8), "x", (285, 1635))
    assert t.shape == (TH, TW, 3) and tuple(t[71, 100]) == (0, 0, 255) and tuple(t[409, 100]) == (0, 0, 255)
    assert tuple(t[200, 100]) == (255, 255, 255)
    w = tile(np.full((1080, 1920, 3), 255, np.uint8), "x", (285, 1635))  # a 16:9 shot is fitted to the width
    assert tuple(w[100, 100]) == (0, 0, 0) and tuple(w[240, 100]) == (255, 255, 255)
    print("frames.py self-check: OK")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("job", nargs="?")
    p.add_argument("out", nargs="?")
    p.add_argument("times", nargs="*")
    p.add_argument("--video")
    p.add_argument("--cols", type=int, default=8)
    p.add_argument("--heads", action="store_true")
    p.add_argument("--self-check", action="store_true")
    o = p.parse_args()
    if o.self_check:
        return self_check()
    if o.job and o.heads:
        return heads(o.job)
    want = parse(o.times) if o.job and o.out else []
    if not want:
        sys.exit(__doc__)
    path = os.path.join(o.job, o.video) if o.video else os.path.join(o.job, "master.mov")
    print(o.out, sheet(path, want, o.out, o.cols), "frames")


if __name__ == "__main__":
    main()
