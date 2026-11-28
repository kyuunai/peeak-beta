r"""Censor bleeps (A2.11 / C2 censoring playbook), added 2026-11-09 for C-94 ("the clinical strength crap").

A job lists its bleeps in _analysis\bleeps.json as [[start, end], ...] in SOURCE seconds (master.mov time), each measured on
the waveform and clamped to the neighbours: start = max(swear onset, previous word's offset), end = min(swear offset, next
word's onset), snapped to frames. apply() replaces that stretch of the raw take with a pure 1 kHz sine at the swear's own RMS
level (speech level), hard on and off, the voice fully muted under it. cut_clean.py applies it before cutting, so the cut
audio, final mix and MP4s carry it; build_capcut_seg.py applies it before slicing the per-segment VO clips, so CapCut matches.
Captions mask the word by hand in the render script (first letter, asterisks, last letter: "c**p").
"""
import json, os
import numpy as np


def load(job):
    p = os.path.join(job, "_analysis", "bleeps.json")
    return json.load(open(p)) if os.path.isfile(p) else []


def apply(x, sr, job):
    """x: mono float array of the whole source take (any scale). Returns a copy with every bleep in place."""
    out = x.copy()
    for a, b in load(job):
        i, j = int(round(a * sr)), int(round(b * sr))
        rms = float(np.sqrt((x[i:j].astype(np.float64) ** 2).mean()))
        t = np.arange(j - i) / sr
        out[i:j] = (np.sin(2 * np.pi * 1000 * t) * rms * np.sqrt(2)).astype(out.dtype)
    return out
