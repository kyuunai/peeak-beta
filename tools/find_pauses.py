r"""List real pauses inside planned segments, measured in three bands, so soft consonants don't count as pauses.

usage: find_pauses.py <job folder> <segments.json> [min seconds]
"""
import json, os, sys, wave
import numpy as np

JOB, SEGS = sys.argv[1], sys.argv[2]
MIN = float(sys.argv[3]) if len(sys.argv) > 3 else .18
w = wave.open(os.path.join(JOB, "_analysis", "main_44k.wav"))
sr = w.getframerate()
x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
S = np.fft.rfft(x); fq = np.fft.rfftfreq(len(x), 1 / sr)
hop = int(.01 * sr)
env = []
for a, b in ((80, 1200), (1200, 4000), (4000, 12000)):
    y = np.fft.irfft(S * ((fq >= a) & (fq < b)), len(x))
    n = len(y) // hop
    env.append(10 * np.log10((y[:n * hop].reshape(n, hop) ** 2).mean(1) + 1e-3))
env = np.array(env)
quiet = np.percentile(env, 12, axis=1, keepdims=True)
over = (env - quiet).max(0)
for s in json.load(open(SEGS, encoding="utf-8")):
    a, b = int(s["f_in"] / 30 * 100), int(s["f_out"] / 30 * 100)
    i, found = a + 5, []
    while i < b - 5:
        if over[i] < 8:
            j = i
            while j < b and over[j] < 8:
                j += 1
            if (j - i) / 100 >= MIN:
                found.append((round(i / 100, 2), round(j / 100, 2)))
            i = j
        else:
            i += 1
    print(s["n"], round(s["f_in"] / 30, 2), round(s["f_out"] / 30, 2), found)
