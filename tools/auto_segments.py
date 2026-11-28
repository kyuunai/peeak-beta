r"""Propose segments from real pauses, for long multi-clip takes. A person still reviews the result.

usage: auto_segments.py <job folder> <out.json> <ranges> [min pause s]
ranges: label=start-end,label=start-end  e.g. H1=0-5.2,B=27.6-217
Two voice-band levels are used. The high one finds speech and ignores laundry or hand rustle; each run then grows outward
on the low one, so quiet word starts and ends stay in, and over quiet consonants in the high band, up to 0.12 s.
Runs closer than the minimum pause are joined, and runs with no word on them are dropped as noise.
Starts go about 1 frame before the sound, and ends about 1 frame after it, with a short fade on the end.
"""
import json, math, os, sys, wave
import numpy as np

JOB, OUT, RANGES = sys.argv[1], sys.argv[2], sys.argv[3]
MIN = float(sys.argv[4]) if len(sys.argv) > 4 else .3
AN = os.path.join(JOB, "_analysis")
w = wave.open(os.path.join(AN, "main_44k.wav"))
sr = w.getframerate()
x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
S = np.fft.rfft(x); fq = np.fft.rfftfreq(len(x), 1 / sr)
hop = int(.01 * sr)


def band(a, b):
    y = np.fft.irfft(S * ((fq >= a) & (fq < b)), len(x))
    n = len(y) // hop
    return 10 * np.log10((y[:n * hop].reshape(n, hop) ** 2).mean(1) + 1e-3)


v, h = band(120, 1000), band(3000, 11000)
top = np.percentile(v, 92)
strong, soft = v > top - 24, v > top - 32
act_h = h > np.percentile(h, 12) + 12
words = json.load(open(os.path.join(AN, "word_map.json"), encoding="utf-8"))["words"]
FPS, gap, segs = 30, int(MIN * 100), []
for part in RANGES.split(","):
    lab, r = part.split("=")
    a, b = (float(q) for q in r.split("-"))
    i0, i1 = int(a * 100), int(b * 100)
    runs = []
    for i in range(i0, i1):
        if strong[i]:
            if runs and i - runs[-1][1] <= 6:
                runs[-1][1] = i
            else:
                runs.append([i, i])
    for rr in runs:
        for _ in range(30):
            if rr[0] > i0 and soft[rr[0] - 1]:
                rr[0] -= 1
        for _ in range(35):
            if rr[1] < i1 - 1 and soft[rr[1] + 1]:
                rr[1] += 1
        for _ in range(12):
            if rr[0] > i0 and act_h[rr[0] - 1]:
                rr[0] -= 1
        for _ in range(12):
            if rr[1] < i1 - 1 and act_h[rr[1] + 1]:
                rr[1] += 1
    merged = []
    for p, q in runs:
        if merged and p - merged[-1][1] < gap:
            merged[-1][1] = max(merged[-1][1], q)
        else:
            merged.append([p, q])
    k = 0
    for p, q in merged:
        tx = " ".join(u["w"] for u in words if p / 100 - .1 <= (u["s"] + u["e"]) / 2 <= q / 100 + .1)
        if q - p < 15 or not tx:
            print(f"   dropped {p / 100:.2f}-{q / 100:.2f} [{tx}]")
            continue
        k += 1
        fi, fo = math.floor((p / 100 - .02) * FPS), math.ceil((q / 100 + .03) * FPS)
        segs.append({"n": f"{lab}{k}", "f_in": fi, "f_out": fo, "fade_out": .04, "first": tx.split(" ")[0], "last": tx.split(" ")[-1]})
        print(f"{lab}{k:<3} {p / 100:7.2f}-{q / 100:7.2f} ({(q - p) / 100:5.2f}) {tx[:100]}")
json.dump(segs, open(OUT, "w", encoding="utf-8"), indent=0)
print(len(segs), "segments,", round(sum(s["f_out"] - s["f_in"] for s in segs) / FPS, 1), "s kept")
