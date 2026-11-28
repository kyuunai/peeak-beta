r"""Sound levels around given times, in numbers: the level reads the cut rules ask for, so no build writes its own
level script again (2026-11-27: CR-013, CR-053 and CR-055 each wrote 4 to 7 of them; 4.5 min of CR-055's cut phase).

usage: levels.py <job folder> <a-b | t>[,...] [--cut] [--ms 10]
       levels.py <job folder> --gaps [--db <dB>] [--min <s>]
       levels.py --self-check
Times are seconds on the source (_analysis\main_44k.wav), or with --cut on the cut timeline (_analysis\cut_audio.wav).
A lone t means t-0.25 to t+0.25. One row per --ms step: time, 30 fps frame, then dBFS of the full band and of the three
bands cut_clean.py tests an edge on (voice 80-1200 Hz, mid 1200-4000 Hz, high 4000-12000 Hz); "q" marks a full level
under pause.silence_db. Heads and tails (trim.head, trim.tail), the look-back before a head (trim.head_look_back_s),
the release scan after a clip end (trim.release_scan_s), a dip near a CHECK break: read them here.
--gaps: R-CUT-01's rescan of the cut: every stretch under pause.silence_db (--db) of pause.cut_min_s (--min) or more
still inside a clip of cut_audio.wav (cutlist.json), in exact 5 ms steps (sr / 200), with its source time; a quiet run
that reaches the clip's end is marked "to the clip end". Read-only.
"""
import argparse, json, os, sys, wave
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from brain_settings import S

BANDS = ((80, 1200), (1200, 4000), (4000, 12000))  # cut_clean.py's edge bands
FPS = 30


def read(path):
    w = wave.open(path)
    sr, ch = w.getframerate(), w.getnchannels()
    x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64).reshape(-1, ch).mean(1)
    return x / 32768, sr


def db(p):
    return 10 * np.log10(p + 1e-12)


def rows(x, sr, a, b, ms=10.0):
    """[(t, full, voice, mid, high)] in dBFS for each ms step from a to b s (window = one step)."""
    i0, i1 = max(0, int(a * sr) - sr // 4), min(len(x), int(b * sr) + sr // 4)
    seg = x[i0:i1]
    tap = np.ones(len(seg))  # taper the padding only, so the band filters don't ring off the slice's ends
    lp, rp = int(a * sr) - i0, max(0, i1 - int(b * sr))
    if lp > 0:
        tap[:lp] = 0.5 - 0.5 * np.cos(np.pi * np.arange(lp) / lp)
    if rp > 0:
        tap[-rp:] = (0.5 - 0.5 * np.cos(np.pi * np.arange(rp) / rp))[::-1]
    F, fq = np.fft.rfft(seg * tap), np.fft.rfftfreq(len(seg), 1 / sr)
    sig = [seg] + [np.fft.irfft(F * ((fq >= lo) & (fq < hi)), len(seg)) for lo, hi in BANDS]
    acc = [np.concatenate([[0], np.cumsum(s ** 2)]) for s in sig]
    out = []
    for k in range(int(round((b - a) * 1000 / ms))):
        t = a + k * ms / 1000
        s0, s1 = int(round(t * sr)) - i0, int(round((t + ms / 1000) * sr)) - i0
        if 0 <= s0 < s1 <= len(seg):
            out.append((t,) + tuple(float(db((c[s1] - c[s0]) / (s1 - s0))) for c in acc))
    return out


def gaps(x, sr, clips, silence_db, min_s):
    """[(clip, start, end, to_end)] on the cut timeline: runs under silence_db of min_s or more inside a clip, exact
    5 ms steps; the first and last 10 ms of each clip are left out (the cut's fades)."""
    n = int(len(x) / sr * 200)
    e = np.round(np.arange(n + 1) * sr / 200).astype(np.int64)
    acc = np.concatenate([[0], np.cumsum(x ** 2)])
    lv = db((acc[e[1:]] - acc[e[:-1]]) / np.diff(e))
    found = []
    for c in clips:
        a = int(round(c["tl_f"] / FPS * 200)) + 2
        b = min(n, int(round((c["tl_f"] + c["f_out"] - c["f_in"]) / FPS * 200)) - 2)
        j0 = None
        for i in range(a, b + 1):
            if i < b and lv[i] < silence_db:
                j0 = i if j0 is None else j0
                continue
            if j0 is not None and (i - j0) / 200 >= min_s - 1e-9:
                found.append((c["n"], j0 / 200, i / 200, i == b))
            j0 = None
    return found


def self_check():
    sr = 44100
    x = 0.5 * np.sin(2 * np.pi * 440 * np.arange(int(2.3 * sr)) / sr)
    x[sr:int(1.3 * sr)] = 0
    r = rows(x, sr, 0.5, 0.52)
    assert len(r) == 2 and abs(r[0][1] + 9.03) < 0.2 and abs(r[0][2] + 9.03) < 0.3 and r[0][4] < -70, r
    assert rows(x, sr, 1.1, 1.12)[0][1] < -100
    clip = [{"n": "A", "tl_f": 0, "f_in": 0, "f_out": 69}]
    assert gaps(x, sr, clip, -45, 0.15) == [("A", 1.0, 1.3, False)], gaps(x, sr, clip, -45, 0.15)
    assert gaps(x, sr, clip, -45, 0.31) == []
    y = x[:int(1.3 * sr)]  # a clip that ends in its quiet stretch
    assert gaps(y, sr, [{"n": "B", "tl_f": 0, "f_in": 0, "f_out": 39}], -45, 0.15) == [("B", 1.0, 1.29, True)]
    print("levels.py self-check: OK")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("job", nargs="?")
    p.add_argument("times", nargs="*")
    p.add_argument("--cut", action="store_true")
    p.add_argument("--ms", type=float, default=10.0)
    p.add_argument("--gaps", action="store_true")
    p.add_argument("--db", type=float, default=None)
    p.add_argument("--min", type=float, default=None)
    p.add_argument("--self-check", action="store_true")
    o = p.parse_args()
    if o.self_check:
        return self_check()
    if not o.job or not (o.gaps or o.times):
        sys.exit(__doc__)
    an = os.path.join(o.job, "_analysis")
    sil = o.db if o.db is not None else S("pause.silence_db", -45)
    if o.gaps:
        x, sr = read(os.path.join(an, "cut_audio.wav"))
        clips = json.load(open(os.path.join(an, "cutlist.json"), encoding="utf-8"))
        mn = o.min if o.min is not None else S("pause.cut_min_s", 0.15)
        by = {c["n"]: c for c in clips}
        found = gaps(x, sr, clips, sil, mn)
        for n, a, b, end in found:
            src = by[n]["src_in"] + a - by[n]["tl_f"] / FPS
            print(f"{n:6s} gap {a:7.3f}-{b:7.3f} ({b - a:.3f} s) source {src:8.3f}-{src + b - a:8.3f}"
                  f"{'  to the clip end' if end else ''}")
        print(f"{len(found)} stretch(es) under {sil:g} dB of {mn:g} s or more inside the cut's clips")
        return
    x, sr = read(os.path.join(an, "cut_audio.wav" if o.cut else "main_44k.wav"))
    for item in ",".join(o.times).split(","):
        if not item:
            continue
        a, _, b = item.partition("-")
        a, b = (float(a), float(b)) if b else (float(a) - 0.25, float(a) + 0.25)
        print(f"--- {'cut' if o.cut else 'source'} {a:.3f}-{b:.3f} s, {o.ms:g} ms steps, dBFS: full voice mid high"
              f" (q = full under {sil:g})")
        for t, full, v, m, h in rows(x, sr, max(0.0, a), b, o.ms):
            print(f"{t:9.3f} f{t * FPS:8.1f} {full:6.1f} {v:6.1f} {m:6.1f} {h:6.1f}{' q' if full < sil else ''}")


if __name__ == "__main__":
    main()
