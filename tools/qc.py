import json, sys, wave
import numpy as np
from faster_whisper import WhisperModel
ed, wav = sys.argv[1], sys.argv[2]
plan = json.load(open(ed + r"\plan.json", encoding="utf-8"))
w = wave.open(wav); sr = w.getframerate()
x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
hop = sr // 100; n = len(x) // hop
db = 20 * np.log10(np.sqrt((x[:n*hop].reshape(n, hop) ** 2).mean(1) + 1e-12))
thr = -36.0
on = db > thr
worst_a = worst_b = 0; bad = []
for c in plan["caps"]:
    a, b = c["a"], c["b"]
    i = int(a * 100); j = i
    while j < n - 1 and not on[j]: j += 1
    k = i
    while k > 0 and on[k - 1] and i - k < 40: k -= 1
    # how far the first sound sits from the caption start
    da = (j - i) / 100
    # any sound before the caption start that belongs to it
    e = min(int(b * 100), n - 1)
    m = e
    while m > 0 and not on[m]: m -= 1
    db_end = (e - m) / 100
    worst_a = max(worst_a, da); worst_b = max(worst_b, db_end)
    if da > .05 or db_end > .05: bad.append((c["lines"], round(a, 2), da, db_end))
print("caption start worst gap to sound:", worst_a, "caption end worst gap:", worst_b, "captions:", len(plan["caps"]))
print("flagged:", bad)
gaps = []; i = 0
while i < n:
    if not on[i]:
        j = i
        while j < n and not on[j]: j += 1
        if j - i >= 25: gaps.append((i / 100, (j - i) / 100))
        i = j
    else: i += 1
print("silent gaps of 0.25 s or more left:", gaps)
m = WhisperModel("medium", device="cpu", compute_type="int8")
ss, _ = m.transcribe(wav, language="en", beam_size=5, condition_on_previous_text=False)
print(" ".join(s.text.strip() for s in ss))

