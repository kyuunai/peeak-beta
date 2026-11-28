"""Rebuild the C-68 cut audio with trimmed tails and per-segment gain for quiet lines."""
import json, math, sys, wave
import numpy as np

an = sys.argv[1]
FPS = 30
SEGS = [
 ("A",0.20,3.28),("B",3.63,4.98),("C",5.32,7.43),("D",7.71,8.69),("E",8.90,10.50),("F",10.67,14.36),
 ("G",14.77,15.41),("H",15.68,18.39),("I",19.61,20.47),("J",20.69,22.85),("L",24.23,27.06),("M",27.59,29.07),
 ("N",29.33,29.93),("O",30.33,30.86),("P",31.08,31.48),("Q",31.96,32.68),("R",32.90,33.83),("S",34.16,34.63),
 ("T",34.99,35.87),("V",37.35,38.76),("W",38.86,41.30),("X",41.63,42.93),("Y1",43.64,44.42),("Y2",45.04,45.86),
 ("Z",46.88,48.30),("AA",48.40,49.72),("BB",51.34,52.86)]
w = wave.open(an + r"\main_44k.wav"); sr = w.getframerate(); ch = w.getnchannels()
x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, ch).astype(np.float32)
thr_lin = 10 ** (-44 / 20) * 32768

def level(s):
    m = s.mean(1); hop = sr // 100; n = len(m) // hop
    r = np.sqrt((m[:n * hop].reshape(n, hop) ** 2).mean(1) + 1e-9)
    v = r[r > thr_lin]
    return 20 * np.log10(np.sqrt((v ** 2).mean()) / 32768) if len(v) else -60.0

parts = []
for n, a, b in SEGS:
    fa, fb = math.floor(a * FPS), math.ceil(b * FPS)
    parts.append((n, fa, fb, x[int(fa / FPS * sr):int(fb / FPS * sr)].copy()))
lv = {n: level(s) for n, _, _, s in parts}
med = float(np.median(list(lv.values())))
print("median speech level", round(med, 1))
out, cut, t, fade = [], [], 0, int(0.004 * sr)
for n, fa, fb, s in parts:
    g = float(np.clip(med - lv[n] - 1, 0, 10)) if lv[n] < med - 4 else 0.0
    if g: print(f"gain {n}: level {lv[n]:.1f}, +{g:.1f} dB")
    s = s * 10 ** (g / 20)
    r = np.linspace(0, 1, fade)[:, None]; s[:fade] *= r; s[-fade:] *= r[::-1]
    out.append(s)
    cut.append({"n": n, "src_in": fa / FPS, "src_out": fb / FPS, "tl_in": t / FPS, "tl_out": (t + fb - fa) / FPS, "f_in": fa, "f_out": fb, "tl_f": t, "gain_db": round(g, 1)})
    t += fb - fa
y = np.clip(np.concatenate(out), -32768, 32767)
o = wave.open(an + r"\cut_audio.wav", "wb"); o.setnchannels(ch); o.setsampwidth(2); o.setframerate(sr); o.writeframes(y.astype(np.int16).tobytes()); o.close()
json.dump(cut, open(an + r"\cutlist.json", "w"), indent=0)
print("timeline seconds:", round(t / FPS, 2), "frames:", t)

