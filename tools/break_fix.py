r"""Check and correct pinned caption breaks by ear (2026-11-16, CR-066: Whisper word times jitter about 0.1 s, too loose
for a caption that must start on its word).

usage: break_fix.py <job folder> [--write] [--span 0.25] [--model small]
For each pinned break in _analysis\breaks.json whose time starts a caption in _edit\plan.json, the deepest level dips
(10 ms steps, 20 ms window) within +-span of it are tried, deepest first. A dip passes when a re-hear of the 0.9 s after it
starts on the caption's first word, and the 0.9 s before it ends on the previous caption's last word. The first passing
dip (deepest) wins. Prints old -> new for every break; --write saves breaks.json (backup breaks.json.prev). A break with
no passing dip is listed as CHECK and left alone.
"""
import difflib, json, os, re, shutil, sys, wave
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # whisper_model.py; python -I leaves this folder off sys.path
import whisper_model

JOB = sys.argv[1]
WRITE = "--write" in sys.argv
SPAN = float(sys.argv[sys.argv.index("--span") + 1]) if "--span" in sys.argv else .25
AN, ED = os.path.join(JOB, "_analysis"), os.path.join(JOB, "_edit")
br = json.load(open(os.path.join(AN, "breaks.json")))
caps = json.load(open(os.path.join(ED, "plan.json"), encoding="utf-8"))["caps"]
with wave.open(os.path.join(AN, "cut_audio.wav")) as f:
    sr, ch = f.getframerate(), f.getnchannels()
    x = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).reshape(-1, ch).astype(np.float32).mean(1) / 32768
r = sr / 16000
y = np.interp(np.arange(int(len(x) / r)) * r, np.arange(len(x)), x).astype(np.float32)
hop, win = int(sr * .01), int(sr * .02)
lev = np.array([10 * np.log10((x[i:i + win] ** 2).mean() + 1e-12) for i in range(0, len(x) - win, hop)])
MODEL = sys.argv[sys.argv.index("--model") + 1] if "--model" in sys.argv else "small"   # medium took ~80 s per break
m = whisper_model.load(MODEL)
L = lambda s: re.sub(r"[^a-z0-9]", "", s.lower().replace("three", "3").replace("sixty", "60").replace("i've", "i").replace("mum", "mom"))
same = lambda a, b: a == b or (len(a) > 2 and difflib.SequenceMatcher(None, a, b).ratio() >= .7)
first_w = lambda t: L(t.split()[0]) if t.split() else ""
last_w = lambda t: L(t.split()[-1]) if t.split() else ""


def hear(a, b):
    a, b = max(0, a), min(len(y) / 16000, b)
    seg, _ = m.transcribe(y[int(a * 16000):int(b * 16000)], language="en", beam_size=1, condition_on_previous_text=False, vad_filter=False,
                          initial_prompt="Manly, grandson, grandma, Christmas.")
    return " ".join(s.text.strip() for s in seg)


out = dict(br)
done = {}
for key, t in sorted(br.items(), key=lambda kv: kv[1]):
    if t in done:   # two keys pinned to one time (a break and a punch-in) move together
        out[key] = out[done[t]]; continue
    done[t] = key
    # CR-111 (2026-11-21): plan.json caption starts are whole frames since render_job.py splits captions at clip cuts
    # (2026-11-18), so a pinned break (5 ms steps) matches its caption by frame, not within 2 ms (most breaks were skipped)
    i = next((k for k, c in enumerate(caps) if round(c["a"] * 30) == round(t * 30)), None)
    if i is None or i == 0:
        continue
    want_a, want_b = first_w(" ".join(caps[i]["lines"])), last_w(" ".join(caps[i - 1]["lines"]))
    lo, hi = int((t - SPAN) * 100), int((t + SPAN) * 100)
    mins = [k for k in range(max(1, lo), min(len(lev) - 1, hi)) if lev[k] <= lev[k - 1] and lev[k] <= lev[k + 1]]
    mins = sorted(mins, key=lambda k: lev[k])[:3]
    got = None
    for c in [(k * hop + win / 2) / sr for k in mins] + [t]:   # deepest dip first (a late break can still pass a re-hear); the pinned time last
        a, b = hear(c, c + .9), hear(c - .9, c)
        ok = same(first_w(a), want_a) and same(last_w(b), want_b)
        if ok:
            got = round(c, 3)
            break
    if got is None:
        print(f"{key:6} {t:7.3f}  CHECK  want '{want_b} | {want_a}'", flush=True)
    else:
        out[key] = got
        print(f"{key:6} {t:7.3f} -> {got:7.3f} ({got - t:+.3f})  '{want_b} | {want_a}'", flush=True)
if WRITE:
    shutil.copy(os.path.join(AN, "breaks.json"), os.path.join(AN, "breaks.json.prev"))
    json.dump(out, open(os.path.join(AN, "breaks.json"), "w"), indent=0)
    print("breaks.json written")
