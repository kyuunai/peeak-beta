r"""Word timing on the CUT audio, for captions and the emphasis scan.

usage: words_final.py <job folder> [prompt]
Writes _analysis\cut_words.json with start, end, loudness and pitch-of-attack per word in cut-timeline seconds.
Transcribes the cut audio itself, so false starts and removed takes cannot leak in. Also prints an emphasis ranking
(A2.8: keyframes come from the audio, not the script).
"""
import json, os, sys, wave
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # whisper_model.py; python -I leaves this folder off sys.path
import whisper_model

JOB = sys.argv[1]
PROMPT = sys.argv[2] if len(sys.argv) > 2 else "Manly, body wash, deodorant, Kakadu plum."
AN = os.path.join(JOB, "_analysis")
wav = os.path.join(AN, "cut_audio.wav")
m = whisper_model.load("medium")
segs, _ = m.transcribe(wav, language="en", word_timestamps=True, initial_prompt=PROMPT, vad_filter=False, beam_size=5, condition_on_previous_text=False)
words = [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 3)} for s in segs for w in s.words]
with wave.open(wav) as f:
    sr = f.getframerate()
    x = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype(np.float32) / 32768
for w in words:
    a, b = int(w["s"] * sr), max(int(w["s"] * sr) + 1, int(w["e"] * sr))
    w["db"] = round(float(20 * np.log10(np.sqrt((x[a:b] ** 2).mean()) + 1e-6)), 1)
json.dump(words, open(os.path.join(AN, "cut_words.json"), "w", encoding="utf-8"), indent=0)
print(" ".join(w["w"] for w in words))
print()
for w in words:
    print(f'{w["s"]:7.2f} {w["e"]:7.2f} {w["db"]:6.1f} p{w["p"]:.2f} {w["w"]}')
print("loudest:", [(w["w"], w["s"], w["db"]) for w in sorted(words, key=lambda v: -v["db"])[:14]])
