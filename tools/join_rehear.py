r"""Audio-only check of every join BEFORE any video render (2026-11-09, after C-54).

usage: join_rehear.py <job folder> [prompt] [--edges-only] [--cutlist <file>]
Two checks, instead of finding a clipped word after a 10-minute render:
1. Edges on the source audio (seconds):
   CLIPPED  the stop-consonant pattern right after a clip end: a short closure, a short burst (up to 70 ms) in the 3 kHz+
            band, then quiet. The cut lands in the closure and loses the release. (C-54: "the smell was back" heard "bad".)
   AIR      sound (full band or 3 kHz+) stops more than 0.06 s before the clip end: click, breath or air left in
            (C-54 review: end on the last consonant).
   LATE     sound is already running at a clip start: the onset may be cut (deliberate when cutting a joined filler).
   EARLY    the first sound comes more than 0.06 s after a clip start.
   Edges next to a contiguous segment (the next one starts within 0.15 s in the source) are skipped.
2. Re-hear: each join on the cut audio is transcribed from 1.2 s before to 1.2 s after, and the two words on
   each side of the join are compared with cut_words.json (letters only, so "mother-in-law" matches "motherinlaw").
   What each join's 2.4 s was heard as is cached by the audio itself, with the model, settings and prompt
   (<job>\_analysis\qc_cache\join_rehear.json), so a later pass hears again only the joins whose audio changed; every
   join is still compared with the current cut_words.json. Same prompt every pass: a new prompt hears every join again.
   CR-055 (38 joins, 2026-11-27): a first pass 2.5 min (was 4.1), after a one-clip edit about 26 s, nothing changed 4 s.
   On the GPU (tools\whisper_model.py, one join at a time): a first pass 25 s.
"""
import difflib, hashlib, json, os, re, sys, time, wave
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # whisper_model.py; python -I leaves this folder off sys.path
import whisper_model

args = [a for a in sys.argv[1:]]
EDGES_ONLY = "--edges-only" in args
CL = args[args.index("--cutlist") + 1] if "--cutlist" in args else None
args = [a for i, a in enumerate(args) if a not in ("--edges-only", "--cutlist") and not (i and args[i - 1] == "--cutlist")]
JOB = args[0]
PROMPT = args[1] if len(args) > 1 else "Manly, body wash, deodorant, Kakadu plum."
AN = os.path.join(JOB, "_analysis")
FPS = 30
cut = json.load(open(CL or os.path.join(AN, "cutlist.json")))
words = json.load(open(os.path.join(AN, "cut_words.json"), encoding="utf-8")) if os.path.isfile(os.path.join(AN, "cut_words.json")) else []


def load(p):
    with wave.open(p) as f:
        sr, ch = f.getframerate(), f.getnchannels()
        return sr, np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).reshape(-1, ch).astype(np.float32).mean(1) / 32768


sr, x = load(os.path.join(AN, "main_44k.wav"))
S = np.fft.rfft(x); fq = np.fft.rfftfreq(len(x), 1 / sr)
hi = np.fft.irfft(S * (fq >= 3000), len(x)); del S
win = int(.010 * sr)
idx = (np.arange(int((len(x) - win) / sr / .005)) * .005 * sr).astype(np.int64)  # exact 5 ms steps


def env(sig):
    acc = np.concatenate([[0], np.cumsum(sig.astype(np.float64) ** 2)])
    return 10 * np.log10((acc[idx + win] - acc[idx]) / win + 1e-12)


eh, ef = env(hi), env(x)
T = lambda t: int(round(t / .005))
flags = []
for k, c in enumerate(cut):
    nxt = cut[k + 1] if k + 1 < len(cut) else None
    prv = cut[k - 1] if k else None
    a0, a1 = max(0, T(c["src_in"] - .5)), T(c["src_out"] + .5)
    on_h = eh > np.percentile(eh[a0:a1], 15) + 12
    on_f = ef > np.percentile(ef[a0:a1], 15) + 12
    on = on_h | on_f
    e, s = c["src_out"], c["src_in"]
    if not (nxt and abs(nxt["src_in"] - e) < .15):
        w_ = on_h[T(e):T(e + .20)]
        b0 = int(np.argmax(w_)) if w_.any() else None
        if b0 is not None and 1 <= b0 <= T(.10) and not on_f[T(e):T(e) + b0].any():
            b1 = b0
            while b1 < len(w_) and w_[b1]:
                b1 += 1
            if (b1 - b0) * .005 <= .07 and not w_[b1:b1 + T(.05)].any():
                flags.append(f'{c["n"]:5} end   {e:7.3f}  CLIPPED  burst {b0 * .005:.3f}-{b1 * .005:.3f} s after the cut, after a closure')
        before = np.where(on[T(e - .4):T(e)])[0]
        if len(before):
            gap = (T(e) - T(e - .4) - 1 - before[-1]) * .005
            if gap > .06:
                flags.append(f'{c["n"]:5} end   {e:7.3f}  AIR      sound stops {gap:.3f} s before the cut')
    if not (prv and abs(prv["src_out"] - s) < .15):
        if on[T(s) - 2:T(s)].all():
            flags.append(f'{c["n"]:5} start {s:7.3f}  LATE     sound is already running at the cut (check the onset by ear)')
        post = np.where(on[T(s):T(s + .3)])[0]
        if len(post) and post[0] * .005 > .06:
            flags.append(f'{c["n"]:5} start {s:7.3f}  EARLY    first sound {post[0] * .005:.3f} s after the cut')
print("EDGE FLAGS (source):", len(flags))
print("\n".join(flags) if flags else "  none")
if EDGES_ONLY:
    sys.exit()
if not words:  # 2026-12-05: with no words every join compared nothing with nothing and passed ("0 joins to check")
    sys.exit("REFUSED: " + os.path.join(AN, "cut_words.json") + " is missing or empty, so no join can be checked."
             " Run words_final.py on this cut first, then run join_rehear.py again.")

sr2, y = load(os.path.join(AN, "cut_audio.wav"))
r, h = sr2 / 16000, int(round(1.2 * sr2))
# Each window is cut around the join's own sample, where cut_clean.py lays the clips end to end (tl_f drifts a few
# samples from it), and resampled on its own, so an unchanged join gives the same 16 kHz samples in every later cut.
pos = np.cumsum([0] + [int(c["f_out"] / FPS * sr2) - int(c["f_in"] / FPS * sr2) for c in cut[:-1]])
if any(abs(p - c["tl_f"] * sr2 / FPS) > sr2 / FPS / 2 for p, c in zip(pos, cut)):  # not laid out by cut_clean.py
    pos = [round(c["tl_f"] * sr2 / FPS) for c in cut]
HEAR = dict(language="en", beam_size=5, condition_on_previous_text=False, vad_filter=False, initial_prompt=PROMPT)
CACHE = os.path.join(AN, "qc_cache", "join_rehear.json")
KEY = f"medium|{whisper_model.how()}|{sorted(HEAR.items())}|"  # the window's audio and how it was heard
cache = json.load(open(CACHE, encoding="utf-8")) if os.path.isfile(CACHE) else {}
keys, todo = [], {}
for k in range(1, len(cut)):
    a = y[max(0, pos[k] - h):pos[k] + h]
    a16 = np.interp(np.arange(int(len(a) / r)) * r, np.arange(len(a)), a).astype(np.float32)
    keys.append(KEY + hashlib.sha1(a16.tobytes()).hexdigest())
    if keys[-1] not in cache:
        todo[keys[-1]] = a16
if todo:
    from concurrent.futures import ThreadPoolExecutor
    # several joins heard at once, 4 threads each like faster-whisper's default (the same words as one at a time);
    # CR-055 on the i7-14650HX (24 threads): 4 at once 2.1x faster than 1, more threads in all were slower
    n = 1 if whisper_model.gpu() else max(1, (os.cpu_count() or 4) // 6)  # the GPU hears a join in ~0.2 s
    m = whisper_model.load("medium", cpu_threads=4, num_workers=n)
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with ThreadPoolExecutor(n) as ex:
        for key, text in ex.map(lambda kv: (kv[0], " ".join(s.text for s in m.transcribe(kv[1], **HEAR)[0])), todo.items()):
            cache[key] = text  # saved after each join: a pass stopped by a tool timeout goes on from here next time
            json.dump(cache, open(CACHE + ".tmp", "w", encoding="utf-8"))
            for _ in range(5):
                try:
                    os.replace(CACHE + ".tmp", CACHE)
                    break
                except PermissionError:  # a reader has it open (Windows)
                    time.sleep(0.2)
letters = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
print("\nJOIN RE-HEAR (cut audio, 1.2 s either side; the 2 words each side of the join are checked):")
bad = 0
for c, key in zip(cut[1:], keys):
    j = c["tl_f"] / FPS
    heard = cache[key]
    pre = [w["w"] for w in words if (w["s"] + w["e"]) / 2 < j][-2:]
    post = [w["w"] for w in words if (w["s"] + w["e"]) / 2 >= j][:2]
    want, got = letters(" ".join(pre + post)), letters(heard)
    sm = difflib.SequenceMatcher(None, got, want)
    match = sum(bl.size for bl in sm.get_matching_blocks())
    ok = bool(want) and match >= len(want) - 1  # no expected words next to a join = nothing checked = CHECK, never a pass
    bad += not ok
    print(f'{c["n"]:5} at {j:7.2f}: {heard.strip()}' + ("" if ok else f'   <== CHECK, expected "{" ".join(pre)} | {" ".join(post)}"'))
print(f"\n{bad} joins to check by ear; edge flags {len(flags)}. Fix these before rendering video.")
print(f"({len(todo)} joins heard now; {len(keys) - len(todo)} unchanged since an earlier pass, their hearing checked again)")
