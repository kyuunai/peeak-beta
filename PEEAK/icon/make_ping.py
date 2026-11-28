r"""peeak.'s ping: a soft two-note chime played when something is done (user, 2026-11-20: "a system ping sound so when
something is done like a fix or a revision, we would get alerted"). Made here, nothing downloaded: web\ping.wav.
usage: python icon\make_ping.py
"""
import math, os, struct, wave

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "ping.wav")
RATE, LEN = 44100, 0.9
NOTES = [(0.00, 1046.5, 0.55), (0.11, 1568.0, 0.45)]      # C6, then G6: start time (s), pitch (Hz), loudness


def sample(t):
    v = 0.0
    for t0, f, a in NOTES:
        d = t - t0
        if d < 0:
            continue
        env = min(1.0, d / 0.004) * math.exp(-d / 0.20)                  # a quick attack, a bell-like fade
        v += a * env * (math.sin(2 * math.pi * f * d) + 0.18 * math.sin(2 * math.pi * 2 * f * d) + 0.06 * math.sin(2 * math.pi * 3 * f * d))
    return v


frames = [sample(i / RATE) for i in range(int(RATE * LEN))]
peak = max(abs(x) for x in frames) or 1.0
gain = 10 ** (-9 / 20) / peak                                         # -9 dBFS: noticeable, not loud
with wave.open(OUT, "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(RATE)
    w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, x * gain)) * 32767)) for x in frames))
print("wrote", OUT)
