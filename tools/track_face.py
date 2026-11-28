r"""Track the face through a take with hand-placed seeds, for handheld hooks and jump cuts inside a take.

usage: track_face.py <job folder> <clip file> <seeds.json> <sheet out.jpg> [noflip]
seeds.json: [[time, x, y], ...] with x, y as fractions of the frame, read off a frame sheet (flipped picture unless noflip).
The template is re-cut at every seed, so a jump or a change of look (sunglasses on or off) can't lose the face.
Between seeds it follows by template match, and a weak match is replaced by the line between the seeds.
This PC's OpenCV has no CascadeClassifier and no face model, so a detector is not an option.
Writes _analysis\track.json in the shape the render scripts read. Always check the overlay sheet.
"""
import glob, json, os, subprocess, sys
import cv2
import numpy as np

JOB, CLIP, SEEDS, SHEET = sys.argv[1:5]
FLIP = not (len(sys.argv) > 5 and sys.argv[5] == "noflip")
FF = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_*\ffmpeg-*-full_build\bin\ffmpeg.exe"))[0]
W, H, FPS = 360, 640, 10
TW, TH, SR = 110, 130, 40
seeds = sorted(json.load(open(SEEDS)))
vf = ("hflip," if FLIP else "") + f"fps={FPS},scale={W}:{H}"
p = subprocess.Popen([FF, "-v", "error", "-i", os.path.join(JOB, CLIP), "-vf", vf, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
rows, frames, tmpl, c, nxt = [], [], None, None, 0
while True:
    b = p.stdout.read(W * H * 3)
    if len(b) < W * H * 3:
        break
    f = np.frombuffer(b, np.uint8).reshape(H, W, 3)
    g = cv2.GaussianBlur(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    i = len(rows); t = i / FPS
    score = 0.0
    if nxt < len(seeds) and t >= seeds[nxt][0] - 1e-6:
        c = np.array([seeds[nxt][1] * W, seeds[nxt][2] * H]); nxt += 1
        a, bb = int(min(max(c[0] - TW / 2, 0), W - TW)), int(min(max(c[1] - TH / 2, 0), H - TH))
        tmpl = g[bb:bb + TH, a:a + TW].astype(np.float32)
        score = 1.0
    elif tmpl is not None:
        x0 = int(max(0, min(W - TW - 2 * SR, c[0] - TW / 2 - SR))); y0 = int(max(0, min(H - TH - 2 * SR, c[1] - TH / 2 - SR)))
        m = cv2.matchTemplate(g[y0:y0 + TH + 2 * SR, x0:x0 + TW + 2 * SR].astype(np.float32), tmpl, cv2.TM_CCOEFF_NORMED)
        _, score, _, loc = cv2.minMaxLoc(m)
        if score > .45:
            c = np.array([x0 + loc[0] + TW / 2, y0 + loc[1] + TH / 2])
            a, bb = int(c[0] - TW / 2), int(c[1] - TH / 2)
            if score > .7 and a >= 0 and bb >= 0 and a + TW <= W and bb + TH <= H:
                tmpl = tmpl * .9 + g[bb:bb + TH, a:a + TW].astype(np.float32) * .1
    rows.append({"t": t, "fx": None if c is None else float(c[0] / W), "fy": None if c is None else float(c[1] / H), "score": float(score), "px0": None, "px1": None, "py0": None, "py1": None})
    if i % 5 == 0:
        frames.append((i, cv2.resize(f, (108, 192))))
p.wait()
good = np.array([r["score"] > .45 for r in rows])
ts = np.array([r["t"] for r in rows])
sx = np.array([s[0] for s in seeds])
for k, col in (("fx", 1), ("fy", 2)):
    v = np.array([r[k] if r[k] is not None else np.nan for r in rows])
    ln = np.interp(ts, sx, [s[col] for s in seeds])
    v = np.where(good & ~np.isnan(v), v, ln)
    for r, u in zip(rows, v):
        r[k] = float(u)
json.dump(rows, open(os.path.join(JOB, "_analysis", "track.json"), "w"))
print("samples", len(rows), "weak", int((~good).sum()), "weak seconds", sorted(set(int(v) for v in ts[~good])))
tiles = []
for i, d in frames:
    r = rows[i]; d = d.copy()
    cv2.circle(d, (int(r["fx"] * 108), int(r["fy"] * 192)), 5, (0, 255, 0) if r["score"] > .45 else (0, 0, 255), 2)
    cv2.putText(d, f"{i / 10:.1f}", (2, 12), cv2.FONT_HERSHEY_SIMPLEX, .36, (255, 255, 255), 1)
    tiles.append(d)
cols = 18
tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % cols)
cv2.imwrite(SHEET, np.vstack([np.hstack(tiles[a:a + cols]) for a in range(0, len(tiles), cols)]), [cv2.IMWRITE_JPEG_QUALITY, 80])
