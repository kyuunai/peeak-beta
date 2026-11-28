r"""Spectrogram strips of a wav, for checking cut points by eye.

usage: spectro.py <wav> <out.jpg> <words.json or -> start-end[,start-end...] [mark,mark,...]
Each range becomes one strip with a 0.1 s grid. Marks are drawn as green lines. 0-11 kHz, log magnitude.
"""
import json, sys, wave
import cv2
import numpy as np

wav, out, wj, ranges = sys.argv[1:5]
marks = [float(v) for v in sys.argv[5].split(",")] if len(sys.argv) > 5 and sys.argv[5] else []
with wave.open(wav) as f:
    sr, ch = f.getframerate(), f.getnchannels()
    x = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).reshape(-1, ch).astype(np.float32).mean(1) / 32768
words = []
if wj != "-":
    d = json.load(open(wj, encoding="utf-8"))
    words = d["words"] if isinstance(d, dict) else d
PX, HH, NF, HOP = 900, 190, 1024, 64
win = np.hanning(NF).astype(np.float32)
strips = []
for r in ranges.split(","):
    a, b = (float(v) for v in r.split("-"))
    s = x[max(0, int(a * sr) - NF // 2):int(b * sr) + NF // 2]
    n = max(1, (len(s) - NF) // HOP)
    fr = np.lib.stride_tricks.as_strided(s, (n, NF), (s.strides[0] * HOP, s.strides[0]))
    m = 20 * np.log10(np.abs(np.fft.rfft(fr * win, axis=1)) + 1e-6)
    top = int(11000 / sr * NF)
    m = m[:, :top].T[::-1]
    im = np.clip((m + 70) / 75 * 255, 0, 255).astype(np.uint8)
    im = cv2.applyColorMap(cv2.resize(im, (PX, HH), interpolation=cv2.INTER_AREA), cv2.COLORMAP_INFERNO)
    # level line
    hop = int(sr * .005)
    lv = 20 * np.log10(np.sqrt(np.convolve(x[int(a * sr):int(b * sr)] ** 2, np.ones(hop * 2) / (hop * 2), "same")[::hop]) + 1e-7)
    lane = np.zeros((70, PX, 3), np.uint8)
    pts = np.stack([np.linspace(0, PX - 1, len(lv)), np.clip((-(lv + 10)) / 60 * 70, 0, 69)], 1).astype(np.int32)
    cv2.polylines(lane, [pts], False, (120, 255, 120), 1)
    t = np.vstack([im, lane])
    px = lambda v: int((v - a) / (b - a) * PX)
    v = np.ceil(a * 10) / 10
    while v < b:
        cv2.line(t, (px(v), 0), (px(v), 7), (255, 255, 255), 1)
        if round(v * 10) % 5 == 0:
            cv2.putText(t, f"{v:.1f}", (px(v) + 2, 18), cv2.FONT_HERSHEY_SIMPLEX, .42, (255, 255, 255), 1)
        v = round(v + .1, 1)
    for k in marks:
        if a <= k <= b:
            cv2.line(t, (px(k), 0), (px(k), t.shape[0]), (0, 255, 0), 1)
    for w in words:
        c = (w["s"] + w["e"]) / 2
        if a <= c <= b:
            cv2.putText(t, w["w"], (px(c) - 14, HH + 66), cv2.FONT_HERSHEY_SIMPLEX, .42, (0, 255, 255), 1)
    strips.append(t)
    strips.append(np.full((6, PX, 3), 60, np.uint8))
cv2.imwrite(out, np.vstack(strips), [cv2.IMWRITE_JPEG_QUALITY, 88])
