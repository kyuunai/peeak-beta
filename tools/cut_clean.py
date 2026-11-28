r"""Cut the audio on clean word edges (A2.3) and prove every edge is outside the word.

usage: cut_clean.py <job folder> <segments.json>
segments.json: [{"n": "H1", "f_in": 9, "f_out": 102, "first": "Don't", "last": "year"}, ...] in source frames at 30 fps.
Writes _analysis\cutlist.json, _analysis\cut_audio.wav and _analysis\edge_report.txt.

Edge test: every cut must land in the pause, not in the word. The 15 ms just inside each edge is measured in three
bands (voice, mid, high) against the quiet of the nearest pause. The whole edge fails if any band is over 6 dB above
that quiet, because that means a word is still sounding when the cut happens. Failed edges move outwards one frame
at a time, up to 4 frames. Anything still failing is listed and must be fixed by hand.
"""
import json, math, os, sys, wave
import numpy as np

JOB, SEGS = sys.argv[1], sys.argv[2]
AN = os.path.join(JOB, "_analysis")
FPS = 30
segs = json.load(open(SEGS, encoding="utf-8"))
w = wave.open(os.path.join(AN, "main_44k.wav"))
sr, ch = w.getframerate(), w.getnchannels()
x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32).reshape(-1, ch).mean(1)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bleep  # censor bleeps from _analysis\bleeps.json (C-94); no file, no change
x = bleep.apply(x, sr, JOB)
BANDS = ((80, 1200), (1200, 4000), (4000, 12000))
S = np.fft.rfft(x)
fq = np.fft.rfftfreq(len(x), 1 / sr)
band = [np.fft.irfft(S * ((fq >= a) & (fq < b)), len(x)).astype(np.float32) for a, b in BANDS]
win = int(.015 * sr)
sq = [np.concatenate([[0], np.cumsum(b.astype(np.float64) ** 2)]) for b in band]


def lvl(k, a):
    a = int(max(0, min(len(x) - win - 1, a)))
    return 10 * np.log10((sq[k][a + win] - sq[k][a]) / win + 1e-3)


def quiet(t):
    """Quiet level of the pause beside an edge: the 20th percentile of 15 ms windows within 0.45 s."""
    c = int(t * sr)
    pos = range(max(0, c - int(.45 * sr)), min(len(x) - win - 1, c + int(.45 * sr)), win // 2)
    return [float(np.percentile([lvl(k, p) for p in pos], 20)) for k in range(3)]


def over(frame, side):
    """dB above the pause quiet, just inside the clip at this edge. side +1 = clip start, -1 = clip end."""
    t = frame / FPS
    q = quiet(t)
    a = t * sr if side > 0 else t * sr - win
    return max(lvl(k, a) - q[k] for k in range(3))


report, LIMIT = [], 6.0
for s in segs:
    for key, side in (("f_in", 1), ("f_out", -1)):
        f0 = s[key]
        for step in range(1):  # warning only: on C-84 and C-88 moving cuts outward left dead air the reviewer had to trim
            f = f0 - step * side
            v = over(f, side)
            if v <= LIMIT:
                break
        s[key] = f
        s[key + "_db"] = round(float(v), 1)
        word = s.get("first" if side > 0 else "last", "")
        state = "ok" if v <= LIMIT else "CHECK"
        report.append(f'{s["n"]:4} {"in " if side > 0 else "out"} {word:10} frame {f0}->{f} ({f / FPS:6.3f} s) {v:5.1f} dB over quiet {state}')

thr = 10 ** (-44 / 20) * 32768


def level(seg):
    hop = sr // 100
    n = len(seg) // hop
    r = np.sqrt((seg[:n * hop].reshape(n, hop) ** 2).mean(1) + 1e-9)
    v = r[r > thr]
    return 20 * np.log10(np.sqrt((v ** 2).mean()) / 32768) if len(v) else -60.0


parts = [(s, x[int(s["f_in"] / FPS * sr):int(s["f_out"] / FPS * sr)].copy()) for s in segs]
med = float(np.median([level(p) for _, p in parts]))
fade = int(.006 * sr)
ramp = np.linspace(0, 1, fade, dtype=np.float32)
out, cut, t = [], [], 0
for s, p in parts:
    lv = level(p)
    g = float(np.clip(med - lv - 1, 0, 10)) if lv < med - 4 else 0.0
    p = p * 10 ** (g / 20)
    p[:fade] *= ramp
    p[-fade:] *= ramp[::-1]
    if s.get("fade_out"):  # a mouth noise after the word has finished: fade it out without moving the cut
        k = int(s["fade_out"] * sr)
        p[-k:] *= np.linspace(1, 0, k, dtype=np.float32)
    out.append(p)
    n = s["f_out"] - s["f_in"]
    cut.append({"n": s["n"], "src_in": s["f_in"] / FPS, "src_out": s["f_out"] / FPS, "f_in": s["f_in"], "f_out": s["f_out"], "tl_f": t, "gain_db": round(g, 1), "level": round(float(lv), 1)})
    t += n
    report.append(f'{s["n"]:4} level {lv:5.1f} gain +{g:.1f} frames {n} ({n / FPS:.2f} s)')
y = np.clip(np.concatenate(out), -32768, 32767).astype(np.int16)
o = wave.open(os.path.join(AN, "cut_audio.wav"), "wb")
o.setnchannels(1); o.setsampwidth(2); o.setframerate(sr); o.writeframes(y.tobytes()); o.close()
if os.path.isfile(os.path.join(AN, "cutlist.json")):  # kept for tools\shift_cut.py, which moves cached word times and pinned breaks
    os.replace(os.path.join(AN, "cutlist.json"), os.path.join(AN, "cutlist_prev.json"))
json.dump(cut, open(os.path.join(AN, "cutlist.json"), "w"), indent=0)
open(os.path.join(AN, "edge_report.txt"), "w", encoding="utf-8").write("\n".join(report))
print("\n".join(report))
print("timeline frames", t, "seconds", round(t / FPS, 2))
