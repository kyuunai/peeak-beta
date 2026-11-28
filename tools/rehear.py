r"""Re-hear a take in short pieces, because full-pass transcripts hide retakes and drop words.

usage: rehear.py <job folder> <start-end,start-end,...> [prompt] [--cut]
Reads _analysis\main_16k.wav and prints each piece's words with start times.
--cut: the pieces are on the cut timeline instead (_analysis\cut_audio.wav), e.g. a join at 52.45 s: 51.25-53.65.
A prompt of "" hears with no prompt.
"""
import os, sys, wave
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # whisper_model.py; python -I leaves this folder off sys.path
import whisper_model

CUT = "--cut" in sys.argv
argv = [a for a in sys.argv if a != "--cut"]
JOB, R = argv[1], argv[2]
PROMPT = argv[3] if len(argv) > 3 else "Manly, body wash, deodorant, Kakadu plum, phthalates."
with wave.open(os.path.join(JOB, "_analysis", "cut_audio.wav" if CUT else "main_16k.wav")) as f:
    sr, ch = f.getframerate(), f.getnchannels()
    x = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).reshape(-1, ch).astype(np.float32).mean(1) / 32768
if sr != 16000:  # cut_audio.wav is 44.1 kHz
    x = np.interp(np.arange(int(len(x) * 16000 / sr)) * sr / 16000, np.arange(len(x)), x).astype(np.float32)
m = whisper_model.load("medium")
for r in R.split(","):
    a, b = (float(v) for v in r.split("-"))
    s, _ = m.transcribe(x[int(a * 16000):int(b * 16000)], language="en", word_timestamps=True, beam_size=5, condition_on_previous_text=False, vad_filter=False, initial_prompt=PROMPT or None)
    w = [(v.word.strip(), round(float(v.start) + a, 2)) for g in s for v in g.words]
    print(f"{a}-{b}: " + " ".join(f"{t}@{u}" for t, u in w))
