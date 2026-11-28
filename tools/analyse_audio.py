r"""Step 1 of every job (A0 step 2, A2.3): analyse the audio ONCE, before any cut.

usage: analyse_audio.py <job folder> <clip file name> [prompt words] [--full] [--model NAME] [--beam N] [--threads N]
Writes to <job>\_analysis: main_16k.wav, main_44k.wav, words.json, transcript_medium.txt, word_map.json

The Whisper pass is faster-whisper "medium", int8, beam 5, the prompt, word times, no VAD, each 30 s window on its own
(no previous text), decoded ONCE at temperature 0 (since 2026-11-23). The old pass let Whisper retry a window at
temperatures 0.2 to 1.0 whenever its text looked repetitive (compression ratio over 2.4), and a master of retakes says
the same line again and again: on CR-105 the first window alone was decoded 5 times for the same words. Measured on a
copy of CR-105 (175 s master): 161-183 s instead of 315 s (PC idle) or 670-725 s (other builds running), the same
561 words with the same start times as the build's words.json and one word end 0.6 s tighter ("me." 6.62 -> 6.00);
byte-identical to 2 of 3 reruns of the old pass (the old pass samples at random once it falls back, so it varies).
Threads stay ctranslate2's default: forcing 8 on this 4-core laptop was slower (hyper-threads, other jobs running).
On an NVIDIA GPU with cuBLAS (tools\whisper_model.py, 2026-11-27) the pass runs float16 on the GPU: CR-055's 9.1 min
master in 21 s instead of 121 s (38 s when the GPU wakes from idle). Against a float32 hearing (the model unrounded) the
GPU's word starts sit within 1 frame on 99-100% of the words of CR-013, CR-053 and CR-055, the CPU's int8 ones on 76-99%,
and int8 adds words float32 doesn't hear ("I'm sorry" x6 in 0.8 s on CR-053). CUDA_VISIBLE_DEVICES=-1 forces the CPU.
  --full         the old pass exactly (temperature fallback 0.0-1.0), as before 2026-11-23
  --model NAME   another faster-whisper model (default medium). small.en was tested and rejected for this pass: its word
                 times run about 80 ms early against medium's, which moves every word_map edge 2-3 frames
  --beam N       beam size (default 5)
  --threads N    CPU threads for ctranslate2 on the CPU (default 0 = its own default)
The cut audio is heard again by words_final.py (medium, beam 5); captions come from there, not from this file.

word_map.json holds, for each word, where its sound really starts and ends in the waveform.
Whisper times are only a starting point. Each edge is walked outwards on two envelopes:
the full band finds vowels and voiced sounds, and the band above 3 kHz finds quiet s, f, sh, th, t, k and p
sounds that a full-band loudness threshold misses. Neighbouring words stop the walk.
"""
import json, os, subprocess, sys, time, wave, glob
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # whisper_model.py; python -I leaves this folder off sys.path
import whisper_model

FLAGS_WITH_VALUE = ("--model", "--beam", "--threads")
args, opt, i = [], {}, 1
while i < len(sys.argv):
    a = sys.argv[i]
    if a in FLAGS_WITH_VALUE and i + 1 < len(sys.argv):
        opt[a], i = sys.argv[i + 1], i + 2
    elif a == "--full":
        opt[a], i = True, i + 1
    else:
        args.append(a)
        i += 1
if len(args) < 2:
    sys.exit(__doc__)
JOB, CLIP = args[0], args[1]
PROMPT = args[2] if len(args) > 2 else "Manly, body wash, deodorant, body odor."
FULL = bool(opt.get("--full"))
MODEL = opt.get("--model", "medium")
BEAM = int(opt.get("--beam", 5))
THREADS = int(opt.get("--threads", 0))
AN = os.path.join(JOB, "_analysis")
os.makedirs(AN, exist_ok=True)
BIN = os.path.dirname(glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_*\ffmpeg-*-full_build\bin\ffmpeg.exe"))[0])
FFMPEG = os.path.join(BIN, "ffmpeg.exe")
SRC = os.path.join(JOB, CLIP)
W16, W44 = os.path.join(AN, "main_16k.wav"), os.path.join(AN, "main_44k.wav")

for out, rate in ((W16, 16000), (W44, 44100)):
    if not os.path.isfile(out):
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", SRC, "-vn", "-ac", "1", "-ar", str(rate), "-c:a", "pcm_s16le", out], check=True)

words_path = os.path.join(AN, "words.json")
if os.path.isfile(words_path):
    words = json.load(open(words_path, encoding="utf-8"))
else:
    t0 = time.time()
    model = whisper_model.load(MODEL, cpu_threads=THREADS)  # float16 on the GPU when there is one, else int8 as before
    kw = {} if FULL else {"temperature": 0.0}
    segs, _ = model.transcribe(W16, language="en", word_timestamps=True, initial_prompt=PROMPT, vad_filter=False, beam_size=BEAM, condition_on_previous_text=False, **kw)
    words, lines = [], []
    for s in segs:
        lines.append(f"[{s.start:6.2f}-{s.end:6.2f}] {s.text.strip()}")
        for w in s.words:
            words.append({"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 3)})
    json.dump(words, open(words_path, "w", encoding="utf-8"), indent=0)
    open(os.path.join(AN, "transcript_medium.txt"), "w", encoding="utf-8").write("\n".join(lines))
    on = "GPU float16" if whisper_model.gpu() else f"threads {THREADS or 'default'}"
    print(f"whisper {MODEL}, beam {BEAM}, {'full pass (temperature fallback)' if FULL else 'temperature 0 only'}, "
          f"{on}: {len(words)} words in {time.time() - t0:.0f} s")

with wave.open(W44) as f:
    sr = f.getframerate()
    x = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype(np.float32) / 32768

HOP, WIN = int(sr * .002), int(sr * .008)


def env_db(sig):
    p = np.convolve(sig ** 2, np.ones(WIN) / WIN, "same")[::HOP]
    return 10 * np.log10(p + 1e-12)


spec = np.fft.rfft(x)
freq = np.fft.rfftfreq(len(x), 1 / sr)
hi = np.fft.irfft(spec * (freq >= 3000), len(x)).astype(np.float32)
full_db, hi_db = env_db(x), env_db(hi)
floor_full, floor_hi = np.percentile(full_db, 8), np.percentile(hi_db, 8)
T_FULL, T_HI = floor_full + 9, floor_hi + 9
active = (full_db > T_FULL) | (hi_db > T_HI)
fr = lambda t: int(max(0, min(len(active) - 1, t * sr / HOP)))
tm = lambda i: i * HOP / sr


def walk(i, step, stop):
    """Move while there is sound, allowing a 30 ms closure such as the hold before a final t or k."""
    last, quiet = i, 0
    while (step < 0 and i > stop) or (step > 0 and i < stop):
        i += step
        if active[i]:
            last, quiet = i, 0
        else:
            quiet += 1
            if quiet * HOP / sr > .03:
                break
    return last


out = []
for n, w in enumerate(words):
    prev_e = words[n - 1]["e"] if n else 0
    next_s = words[n + 1]["s"] if n + 1 < len(words) else len(x) / sr
    mid = (w["s"] + w["e"]) / 2
    core = fr(mid)
    lo, hi_i = fr(w["s"]), fr(w["e"])
    seed = next((i for i in sorted(range(lo, hi_i + 1), key=lambda k: abs(k - core)) if active[i]), core)
    a = tm(walk(seed, -1, fr(max(prev_e - .05, w["s"] - .25))))
    b = tm(walk(seed, 1, fr(min(next_s + .05, w["e"] + .3))))
    gap_after = None
    out.append({**w, "on": round(a, 3), "off": round(b, 3)})
for n in range(len(out) - 1):
    out[n]["gap"] = round(out[n + 1]["on"] - out[n]["off"], 3)

json.dump({"floor_full": float(floor_full), "floor_hi": float(floor_hi), "words": out}, open(os.path.join(AN, "word_map.json"), "w", encoding="utf-8"), indent=0)
np.save(os.path.join(AN, "full_db.npy"), full_db.astype(np.float32))
np.save(os.path.join(AN, "hi_db.npy"), hi_db.astype(np.float32))
print("words", len(out), "floors", round(float(floor_full), 1), round(float(floor_hi), 1))
for w in out:
    print(f'{w["on"]:7.3f} {w["off"]:7.3f} gap {w.get("gap", 0):6.3f} p{w["p"]:.2f} {w["w"]}')
