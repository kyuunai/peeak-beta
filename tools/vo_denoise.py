r"""Take the background noise out of a job's VO clips, with a short fade at every used clip edge (2026-11-24).

REVISION PROBLEMS D4 (CR-007 R1, a strategist: "There's background noise. Please remove it."): the round wrote its own denoise
script, and the cleaner VO made two joins click (gate vo-click 1 -> 3, QC FAIL), so a second script had to put 4 ms
fades on the edges afterwards. This does both in one go, the way that round ended up: the same denoise, then the fades.

usage: vo_denoise.py "<job folder>" "<CapCut project name or folder>" [--nr 15] [--fade-ms 4] [--out <dir>] [--track VO]
  1. Finds every clip on the VO track (every timeline) and the part of its wav each one uses.
  2. Denoises each wav once into <job>\_edit\audio_segments_dn\ (or --out), same name, same samples, rate, channels and
     format, so every CapCut clip keeps its in and out points: STFT 2048 / hop 512; the noise floor per bin by minimum
     statistics (10th percentile x 1.6, so soft speech never counts as noise); a decision-directed Wiener gain (a 0.95)
     floored at -NR dB (the room is lowered, never gated: no pumping); steady hums (a bin 8 dB over its neighbours, under
     4 kHz) get a 30 dB floor; never louder than the original peak.
  3. Fades every used edge: a --fade-ms linear ramp from / to silence inside the clip, at each clip's in point and out
     point (an edge that lies inside another clip's used part of the same file is left alone and listed: a fade there
     would dip that clip's sound).
Read-only on the project; the originals are never written. Then, CapCut closed:
     tools\quick_fix.py "<project>" --relink "VO=<out folder>" --write        (in place, backed up, read back)
     tools\qc_project.py "<job>" "<project>" --since <the hand-over's qc_report.json>   (vo-click etc. then and now)
and listen to the joins the gate lists.
"""
import os, sys, wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import quick_fix as QF
import project_diff as PD

NFFT, HOP, BIAS, A = 2048, 512, 1.6, 0.95
TONE_DB, TONE_NR = 8.0, 30.0


def rd(p):
    with wave.open(p) as w:
        n, sr, ch, sw = w.getnframes(), w.getframerate(), w.getnchannels(), w.getsampwidth()
        if sw != 2:
            raise ValueError(f"{os.path.basename(p)}: {8 * sw}-bit, only 16-bit wavs are handled")
        x = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, ch).astype(np.float64) / 32768
    return x, sr


def wr(p, y, sr):
    q = np.clip(np.round(y * 32768), -32768, 32767).astype("<i2")
    tmp = p + ".tmp"
    with wave.open(tmp, "wb") as w:
        w.setnchannels(y.shape[1])
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(q.tobytes())
    os.replace(tmp, p)


def stft(x, win):
    n = 1 + (len(x) - NFFT) // HOP
    idx = np.arange(NFFT)[None, :] + HOP * np.arange(n)[:, None]
    return np.fft.rfft(x[idx] * win, axis=1)


def istft(X, win, length):
    fr = np.fft.irfft(X, n=NFFT, axis=1) * win
    y, wsum = np.zeros(length), np.zeros(length)
    for i in range(fr.shape[0]):
        y[i * HOP:i * HOP + NFFT] += fr[i]
        wsum[i * HOP:i * HOP + NFFT] += win ** 2
    return y / np.maximum(wsum, 1e-9)


def denoise(x, sr, nr):
    """One channel."""
    win = np.sqrt(np.hanning(NFFT + 1)[:-1])
    pad = NFFT
    xp = np.pad(x, (pad, pad + NFFT), mode="reflect")
    X = stft(xp, win)
    P = np.abs(X) ** 2
    N = np.percentile(P, 10, axis=0) * BIAS + 1e-12
    gmin = np.full(P.shape[1], 10 ** (-nr / 20))
    nd = 10 * np.log10(N)
    padn = np.pad(nd, 15, mode="edge")
    med = np.array([np.median(padn[i:i + 31]) for i in range(len(nd))])
    bins = np.arange(len(nd))
    tone = np.where((nd - med > TONE_DB) & (bins * sr / NFFT < 4000) & (bins > 2))[0]
    for b in tone:
        gmin[max(b - 1, 0):b + 2] = 10 ** (-TONE_NR / 20)
    G = np.ones_like(P)
    prev, gprev = np.zeros(P.shape[1]), np.ones(P.shape[1])
    for t in range(P.shape[0]):
        gamma = P[t] / N
        xi = A * (gprev ** 2) * prev + (1 - A) * np.maximum(gamma - 1, 0)
        g = np.convolve(xi / (1 + xi), np.ones(3) / 3, "same")
        g = np.maximum(g, gmin)
        G[t], gprev, prev = g, g, gamma
    y = istft(X * G, win, len(xp))
    return y[pad:pad + len(x)], [int(round(b * sr / NFFT)) for b in tone]


def frames_db(x, sr):
    h = int(sr * 0.02)
    n = len(x) // h
    return 20 * np.log10(np.sqrt((x[:n * h].reshape(n, h) ** 2).mean(1)) + 1e-12)


def uses(proj, track_name):
    """{wav path: [(src_start_s, src_end_s), ...]} for every clip on the track, every timeline."""
    P = QF.Project(proj)
    out = {}
    for n, t in P.tl.items():
        d = t["doc"]
        tr = QF.track(d, track_name)
        if tr is None:
            continue
        M = QF.mats(d)
        for s in tr.get("segments", []):
            p = (M.get(s.get("material_id"), ("", {}))[1].get("path") or "")
            sr_ = s.get("source_timerange") or {}
            if not p.lower().endswith(".wav") or not sr_:
                continue
            a = sr_.get("start", 0) / 1e6
            out.setdefault(os.path.normpath(p), set()).add((round(a, 6), round(a + sr_.get("duration", 0) / 1e6, 6)))
    return {p: sorted(r) for p, r in out.items()}


def main(argv):
    args = list(argv)

    def take(flag, default=None):
        if flag in args:
            i = args.index(flag)
            v = args[i + 1]
            del args[i:i + 2]
            return v
        return default
    nr, fade_ms = float(take("--nr", 15)), float(take("--fade-ms", 4))
    out, track_name = take("--out"), take("--track", "VO")
    if len(args) != 2:
        print(__doc__)
        return 2
    job, proj = os.path.abspath(args[0]), PD.find_project(args[1])
    out = os.path.abspath(out or os.path.join(job, "_edit", "audio_segments_dn"))
    U = uses(proj, track_name)
    if not U:
        print(f"STOP: no wav clips on the {track_name} track of {os.path.basename(proj)}")
        return 1
    missing = [p for p in U if not os.path.isfile(p)]
    if missing:
        print("STOP: these VO files are missing:\n  " + "\n  ".join(missing))
        return 1
    os.makedirs(out, exist_ok=True)
    print(f"vo_denoise: {len(U)} file(s) from {track_name} of {os.path.basename(proj)} -> {out} (NR {nr:g} dB, fades {fade_ms:g} ms)")
    skipped = []
    for p, ranges in sorted(U.items()):
        x, sr = rd(p)
        y = np.zeros_like(x)
        tones = []
        for c in range(x.shape[1]):
            y[:, c], tn = denoise(x[:, c], sr, nr)
            tones += tn
        pk0, pk1 = np.abs(x).max(), np.abs(y).max()
        if pk1 > pk0 > 0:
            y *= pk0 / pk1                              # never above the original peak (the build's true peak stays)
        nf = max(1, int(round(fade_ms / 1000 * sr)))
        faded = 0
        for a, b in ranges:
            for edge, t in (("head", a), ("tail", b)):
                i = int(round(t * sr))
                inside = [r for r in ranges if r != (a, b) and r[0] + fade_ms / 1000 < t < r[1] - fade_ms / 1000]
                if inside:
                    skipped.append(f"{os.path.basename(p)} {edge} at {t:.3f} s: inside another clip's part "
                                   f"({inside[0][0]:.3f}-{inside[0][1]:.3f} s), not faded: listen to that join")
                    continue
                if edge == "head" and 0 <= i < len(y):
                    k = min(nf, len(y) - i)
                    y[i:i + k] *= np.linspace(0, 1, k)[:, None]
                    faded += 1
                elif edge == "tail" and 0 < i <= len(y):
                    k = min(nf, i)
                    y[i - k:i] *= np.linspace(1, 0, k)[:, None]
                    faded += 1
        assert y.shape == x.shape
        wr(os.path.join(out, os.path.basename(p)), y, sr)
        m0, m1 = x.mean(1), y.mean(1)
        d0, d1 = frames_db(m0, sr), frames_db(m1, sr)
        if len(d0) >= 5:
            q, s = d0 < np.percentile(d0, 20), d0 > np.percentile(d0, 60)
            stat = (f"floor {d1[q].mean() - d0[q].mean():+5.1f} dB, speech {d1[s].mean() - d0[s].mean():+5.2f} dB")
        else:
            stat = "too short to measure"
        print(f"  {os.path.basename(p):14s} {len(ranges)} use(s), {faded} edge fade(s); {stat}"
              + (f"; hum at {sorted(set(tones))} Hz lowered" if tones else ""))
    for s in skipped:
        print("  not faded:", s)
    print("next (CapCut closed):\n"
          f"  tools\\quick_fix.py \"{os.path.basename(proj)}\" --relink \"{track_name}={out}\" --write\n"
          f"  tools\\qc_project.py \"{job}\" \"{os.path.basename(proj)}\" --since <the hand-over's qc_report.json>\n"
          "  then listen to every join the gate lists (vo-click), and look at the counts line by line")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
