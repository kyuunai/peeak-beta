"""Track the subject (coral shirt) and the product (orange pack) through the main take."""
import json, subprocess, sys
import cv2
import numpy as np

main, an, pv = sys.argv[1], sys.argv[2], sys.argv[3]
W, H, FPS = 270, 480, 10
p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", main, "-vf", f"fps={FPS},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                     stdout=subprocess.PIPE)
rows, frames = [], []
k = np.ones((5, 5), np.uint8)
i = 0
while True:
    b = p.stdout.read(W * H * 3)
    if len(b) < W * H * 3:
        break
    f = np.frombuffer(b, np.uint8).reshape(H, W, 3)
    hsv = cv2.cvtColor(f, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    m = (((h < 7) | (h > 170)) & (s > 90) & (s < 215) & (v > 150)).astype(np.uint8) * 255
    m = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_OPEN, k), cv2.MORPH_CLOSE, k)
    n, lab, st, cen = cv2.connectedComponentsWithStats(m)
    r = {"t": i / FPS, "x": None, "top": None, "area": 0, "px": None, "py": None}
    if n > 1:
        j = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        if st[j, cv2.CC_STAT_AREA] > 300:
            r.update(x=float(cen[j][0] / W), top=float(st[j, cv2.CC_STAT_TOP] / H), area=int(st[j, cv2.CC_STAT_AREA]))
    o = ((h > 8) & (h < 19) & (s > 190) & (v > 170)).astype(np.uint8) * 255
    o = cv2.morphologyEx(o, cv2.MORPH_OPEN, k)
    n2, _, st2, cen2 = cv2.connectedComponentsWithStats(o)
    if n2 > 1:
        j = 1 + int(np.argmax(st2[1:, cv2.CC_STAT_AREA]))
        if st2[j, cv2.CC_STAT_AREA] > 250:
            r.update(px=float(cen2[j][0] / W), py=float(cen2[j][1] / H))
    rows.append(r)
    if i % 30 == 0:
        d = f.copy()
        if r["x"] is not None:
            cv2.circle(d, (int(r["x"] * W), int(r["top"] * H)), 7, (0, 255, 0), 2)
        if r["px"] is not None:
            cv2.circle(d, (int(r["px"] * W), int(r["py"] * H)), 7, (255, 0, 0), 2)
        frames.append(d)
    i += 1
p.wait()
json.dump(rows, open(an + r"\track.json", "w"))
print("samples", len(rows), "shirt found", sum(r["x"] is not None for r in rows), "product found", sum(r["px"] is not None for r in rows))
xs = [r["x"] for r in rows if r["x"] is not None]
print("x range", round(min(xs), 2), round(max(xs), 2))
sheet = [np.hstack(frames[i:i + 9]) for i in range(0, 18, 9)]
cv2.imwrite(pv + r"\track.jpg", np.vstack(sheet), [cv2.IMWRITE_JPEG_QUALITY, 80])
