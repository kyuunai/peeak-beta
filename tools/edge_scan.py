r"""Print where sound really stops after each clip end and starts before each clip start, in numbers.

usage: edge_scan.py <job folder> <segments.json>
For each edge it walks outwards in 5 ms steps and reports the first time every band is within 6 dB and within 12 dB
of the pause quiet. Reading cut points off a spectrogram image ran about 0.05 s early on C-90, so use this to set them.
"""
import json, os, sys, wave
import numpy as np

JOB, SEGS = sys.argv[1], sys.argv[2]
w = wave.open(os.path.join(JOB, "_analysis", "main_44k.wav"))
sr = w.getframerate()
x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
S = np.fft.rfft(x); fq = np.fft.rfftfreq(len(x), 1 / sr)
win = int(.015 * sr)
env = []
for a, b in ((80, 1200), (1200, 4000), (4000, 12000)):
    y = np.fft.irfft(S * ((fq >= a) & (fq < b)), len(x))
    c = np.concatenate([[0], np.cumsum(y.astype(np.float64) ** 2)])
    i = (np.arange(int((len(x) - win) / sr / .005)) * .005 * sr).astype(np.int64)  # exact 5 ms steps: a rounded hop drifted 0.11 s by 48 s on C-90
    env.append(10 * np.log10((c[i + win] - c[i]) / win + 1e-3))
env = np.array(env)
T = lambda t: int(t / .005)
for s in json.load(open(SEGS, encoding="utf-8")):
    for key, d in (("f_in", -1), ("f_out", 1)):
        t = s[key] / 30
        # pause quiet: the quietest stretch up to 0.6 s outside the edge
        lo, hi = (T(t - .6), T(t)) if d < 0 else (T(t), T(t + .6))
        q = np.percentile(env[:, lo:hi], 20, axis=1, keepdims=True)
        over = (env - q).max(0)
        i = T(t) if d > 0 else T(t) - 3
        res = {}
        for lim in (12, 6):
            j = i
            while 0 < j < len(over) - 1 and over[j] > lim and abs(j - i) < 120:
                j += d
            res[lim] = round((j if d > 0 else j + 3) * .005, 3)
        print(f'{s["n"]:3} {"in " if d < 0 else "out"} {s.get("first" if d < 0 else "last", ""):10} set {t:7.3f}  +12dB {res[12]:7.3f} (frame {res[12] * 30:7.1f})  +6dB {res[6]:7.3f} (frame {res[6] * 30:7.1f})')
