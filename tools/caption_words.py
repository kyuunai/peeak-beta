r"""Caption words against the spoken words: the gate's caption-words check (tools\qc_project.py; BETA 0.05 R-CAP-04,
PR-QC-01). Time saver 5, user 2026-11-21 ("Catch the usual problems before upload"): CR-019's N15-N17 were all this.
Whisper with the script as context had put "I", "it" and "If" into captions where nobody says them; the strategist
caught them only by hearing each spot with several models.

How: the voice clips of a timeline are heard again from the rebuilt VO track in stretches of touching clips (BATCH_S,
0.3 s either side) by the first of MODELS, with no script and no earlier text as context, so it can't fill words in.
The second model hears again only the clips around a caption the first already doubts (a finding needs both). Every
caption word of the timeline (a split part at a clip cut taken with its other part) is then aligned in one pass with
every heard word, so a neighbour's words can't stand in for a caption's:
  extra    a caption word with nothing heard in its place by either model: "said?" (N16's "it")
  missing  a content word both models hear inside a caption, with no caption word in its place
A different word heard in a word's place is a mishearing or a misspelling and counts as neither; spelling, digits,
hyphens, apostrophes and common homophones don't count (canon()). Models still miss words, so every finding is a
WARN: settle each by ear and caption what is said.
Not caught: a word the models write themselves where nobody says it. On CR-019, base wrote N15's "I" and N17's "If"
even on the clip heard alone, so those stay with the strategist's band strips (PB-REVIEW-01).
Heard words are cached clip by clip by the audio itself (<job>\_analysis\qc_cache\caption_words.json), so a body clip
heard once counts for every hook timeline and every later version; only changed clips are heard again.
"""
import difflib, hashlib, json, os, re, time

import numpy as np

import whisper_model

MODELS = ("base", "small.en")  # the first hears every clip; the others only clips where it already disagrees with a caption
                                # (a finding needs every model to agree, so the result is the same, in a fraction of the time)
PAD_S = 0.30            # audio either side of a voice clip
BATCH_S = 24.0          # touching clips heard as one stretch, up to this long (inside Whisper's 30 s window)
CACHE_V = "s2"          # how the cached words were heard (s2: in stretches); entries heard another way are dropped
LOOSE_S = 0.25          # a caption word counts as heard when a model hears it this close to the caption
TIGHT_S = 0.08          # a heard word counts as missing only this far inside the caption
FILLERS = {"um", "uh", "er", "ah", "erm", "hmm", "mm", "mhm", "uhm", "huh"}
SMALL = {"a", "an", "the", "and", "or", "but", "so", "to", "of", "in", "on", "at", "for", "with", "is", "it", "its", "i",
         "you", "he", "she", "we", "they", "me", "my", "your", "that", "this", "just", "like", "be", "was", "are", "do",
         "if", "as", "by", "oh", "yeah", "okay", "ok", "well", "really", "very", "then", "there", "um", "uh"}
HOMO = {"too": "to", "two": "to", "four": "for", "their": "there", "theyre": "there", "youre": "your", "know": "no",
        "write": "right", "bye": "by", "buy": "by", "hear": "here", "whole": "hole", "ok": "okay", "cause": "because",
        "cuz": "because", "gonna": "going", "wanna": "want", "gotta": "got", "yep": "yes", "yup": "yes", "yeah": "yes"}
NUMW = {"zero": "0", "one": "1", "three": "3", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
        "ten": "10", "eleven": "11", "twelve": "12", "fifteen": "15", "twenty": "20", "thirty": "30", "forty": "40",
        "fifty": "50", "hundred": "100", "thousand": "1000"}


def canon(w):
    w = w.lower().replace("’", "'").replace("'", "")
    w = re.sub(r"[^a-z0-9]", "", w)
    w = NUMW.get(w, w)
    return HOMO.get(w, w)


def toks(text):
    """Words of a caption or of what a model heard, as (canonical, as written)."""
    t = re.sub(r"(?<=\w)-(?=\w)", "", text.replace("’", "'"))
    out = []
    for raw in re.findall(r"[A-Za-z0-9$%']+", t):
        if raw in ("%", "$"):                               # Whisper often gives "29" and "%" as two words
            out.append(("percent" if raw == "%" else "dollars", raw))
            continue
        m = re.fullmatch(r"\$?(\d+)(%?)", raw)
        if m:
            out.append((m.group(1), raw))
            if m.group(2):
                out.append(("percent", "%"))
            if raw.startswith("$"):
                out.append(("dollars", "$"))
            continue
        c = canon(raw)
        if c:
            out.append((c, raw))
    return out


def same(a, b):
    if a == b:
        return True
    if min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a)) and abs(len(a) - len(b)) <= 2:
        return True                                         # plural, -ed, -ing
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.75 and min(len(a), len(b)) >= 2


def align(ref, hyp):
    """One alignment of every caption word (ref) with every heard word (hyp) of a timeline, in order. Returns (ref words
    with nothing heard in their place, heard words with no caption word in theirs). A different word heard in a word's
    place is a mishearing or a misspelling, not a missing word, so it counts as neither (N15-N17 were words with no
    sound at all where they stood)."""
    sm = difflib.SequenceMatcher(None, ref, hyp, autojunk=False)
    dels, ins = set(), set()
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "delete":
            dels.update(range(i1, i2))
        elif tag == "insert":
            ins.update(range(j1, j2))
        elif tag == "replace":
            pr, ph, j = set(), set(), j1
            for i in range(i1, i2):
                for jj in range(j, j2):
                    if same(ref[i], hyp[jj]):
                        pr.add(i)
                        ph.add(jj)
                        j = jj + 1
                        break
            lr = [i for i in range(i1, i2) if i not in pr]
            lh = [jj for jj in range(j1, j2) if jj not in ph]
            if lr and not lh:
                dels.update(lr)
            elif lh and not lr:
                ins.update(lh)
    return dels, ins


class Ears:
    """The models, loaded on first use, and the cache of what they heard."""

    def __init__(self, cache_path, models=MODELS):
        self.models, self.loaded = list(models), {}
        self.cache_path = cache_path
        self.cache, self.dirty, self.heard_now = {}, False, 0
        try:
            c = json.load(open(cache_path, encoding="utf-8"))
            self.cache = {k: v for k, v in c.items() if f"|{CACHE_V}|" in k}
            self.dirty = len(self.cache) != len(c)          # entries from an older way of hearing are dropped
        except Exception:
            pass

    def model(self, name):
        if name not in self.loaded:
            self.loaded[name] = whisper_model.load(name, cpu_threads=os.cpu_count() or 4)
        return self.loaded[name]

    @staticmethod
    def key(name, a16):
        gpu = "float16|cuda|" if whisper_model.gpu() else ""   # CPU keys as before
        return f"{name}|{CACHE_V}|{gpu}" + hashlib.sha1(np.round(a16 * 32767).astype(np.int16).tobytes()).hexdigest()

    def cached(self, name, a16):
        return self.cache.get(self.key(name, a16))

    def store(self, name, a16, words):
        self.cache[self.key(name, a16)] = [[w, round(a, 3), round(b, 3)] for w, a, b in words]
        self.dirty = True

    def hear(self, name, a16):
        """[(word, start, end)] the model hears in 16 kHz float audio (not cached: one stretch of up to BATCH_S)."""
        segs, _ = self.model(name).transcribe(a16, language="en", beam_size=5, word_timestamps=True, temperature=0.0,
                                              condition_on_previous_text=False, vad_filter=False)
        out = [(w.word.strip(), w.start, w.end) for s in segs for w in (s.words or [])]
        self.heard_now += 1
        if self.heard_now % 5 == 0:
            self.save()                      # a stopped run keeps what it heard
        return out

    def save(self):
        if not self.dirty or not self.cache_path:
            return
        os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
        tmp = self.cache_path + ".tmp"
        json.dump(self.cache, open(tmp, "w", encoding="utf-8"))
        for _ in range(5):
            try:
                os.replace(tmp, self.cache_path)
                break
            except PermissionError:
                time.sleep(0.2)
        self.dirty = False


def to16k(x, sr):
    if sr == 16000:
        return x.astype(np.float32)
    n = int(len(x) * 16000 / sr)
    return np.interp(np.arange(n) * (sr / 16000), np.arange(len(x)), x).astype(np.float32)


def check(vo, sr, caps, clips, ears):
    """caps: [(start s, end s, text)] in time order; clips: [(start s, end s)] of the voice clips. Returns findings
    [{"t", "kind", "caption", "words", "heard": {model: text}}]."""
    # a caption split at a clip cut reads as one: join the touching parts with the same words
    units = []
    for a, b, t in caps:
        if units and units[-1][2] == t and abs(a - units[-1][1]) < 0.02:
            units[-1][1] = b
        else:
            units.append([a, b, t])
    dur = len(vo) / sr
    snips = []                                                # (clip start, clip end, snippet start, 16 kHz audio)
    for ca, cb in clips:
        if not any(a < cb and b > ca for a, b, _ in units):
            continue
        i0, i1 = max(0, int(round((ca - PAD_S) * sr))), min(len(vo), int(round((cb + PAD_S) * sr)))
        s0 = i0 / sr                     # rounded, not cut: the same clip gives the same samples in every timeline (cache)
        a16 = to16k(vo[i0:i1], sr)
        if len(a16) >= 1600 and float(np.abs(a16).max()) >= 1e-4:
            snips.append((ca, cb, s0, a16))
    heard = {m: [] for m in ears.models}                      # absolute (canonical, written, mid time)

    def take(m, k, words):
        ca, cb, s0, _ = snips[k]
        for w, ws, we in words:
            mid = s0 + (ws + we) / 2
            if ca - 0.02 <= mid < cb + 0.02:                  # each clip speaks for its own words; the pads are context
                heard[m].extend((c, raw, mid) for c, raw in toks(w))

    def listen(m, which):
        """Each clip from the cache, else heard in stretches of touching clips up to BATCH_S (Whisper works in 30 s
        windows, so one clip alone costs as much as a stretch), then cached clip by clip."""
        todo = []
        for k in which:
            hit = ears.cached(m, snips[k][3])
            if hit is None:
                todo.append(k)
            else:
                take(m, k, hit)
        runs = []
        for k in todo:
            if (runs and k == runs[-1][-1] + 1 and abs(snips[k][0] - snips[k - 1][1]) < 0.05
                    and snips[k][1] - snips[runs[-1][0]][0] <= BATCH_S):
                runs[-1].append(k)
            else:
                runs.append([k])
        for run in runs:
            i0 = max(0, int(round((snips[run[0]][0] - PAD_S) * sr)))
            i1 = min(len(vo), int(round((snips[run[-1]][1] + PAD_S) * sr)))
            b0 = i0 / sr
            words = ears.hear(m, to16k(vo[i0:i1], sr))
            for k in run:
                ca, cb, s0, a16 = snips[k]
                mine = [(w, b0 + ws - s0, b0 + we - s0) for w, ws, we in words if ca - 0.02 <= b0 + (ws + we) / 2 < cb + 0.02]
                ears.store(m, a16, mine)
                take(m, k, mine)
        heard[m].sort(key=lambda q: q[2])

    ref = [(c, raw, u) for u, (a, b, t) in enumerate(units) for c, raw in toks(t)]   # every caption word, in order

    def unit_at(t, margin):
        return next((u for u, (a, b, _) in enumerate(units) if a + margin <= t < b - margin), None)

    def judge(m):
        """{unit: caption words nothing was heard for}, {unit: content words heard inside it that it lacks}."""
        hyp = heard[m]
        dels, ins = align([r[0] for r in ref], [h[0] for h in hyp])
        extra, missing = {}, {}
        for i in dels:
            extra.setdefault(ref[i][2], set()).add(i)
        for j in ins:
            c, raw, t = hyp[j]
            u = unit_at(t, TIGHT_S)
            if u is not None and c not in FILLERS and c not in SMALL and len(c) > 2:
                missing.setdefault(u, set()).add(c)
        return extra, missing

    def said(m, u):
        a, b, _ = units[u]
        return " ".join(raw for _, raw, t in heard[m] if a - LOOSE_S <= t < b + LOOSE_S)

    first, rest = ears.models[0], ears.models[1:]
    listen(first, range(len(snips)))
    e1, m1 = judge(first)
    doubt = sorted(set(e1) | set(m1))
    near = set()
    for u in doubt:                                           # the doubtful captions' clips, two either side for context
        a, b, _ = units[u]
        ks = [k for k, (ca, cb, _, _) in enumerate(snips) if ca < b + LOOSE_S and cb > a - LOOSE_S]
        if ks:
            near.update(range(max(0, min(ks) - 2), min(len(snips), max(ks) + 3)))
    for m in rest:
        listen(m, sorted(near))
    verdicts = [(e1, m1)] + [judge(m) for m in rest]
    # Not caught here: a word the models write themselves. On CR-019, base wrote "I just" over N15 and "If I was" over
    # N17 in context and even on the clip heard alone with silence before it, and a hiss-versus-vowel test at the clip
    # head didn't separate those heads from real ones (2026-11-21). Those stay with the strategist's band strips.
    dump = os.environ.get("CAPTION_WORDS_DUMP")              # a folder: what each model heard, for checking this tool
    if dump:
        os.makedirs(dump, exist_ok=True)
        json.dump({"units": units, "heard": heard, "doubt": doubt},
                  open(os.path.join(dump, f"heard_{len(units)}_{time.time_ns()}.json"), "w", encoding="utf-8"), indent=0)
    out = []
    for u in doubt:
        a, b, text = units[u]
        extra = set.intersection(*[v[0].get(u, set()) for v in verdicts])
        missing = set.intersection(*[v[1].get(u, set()) for v in verdicts])
        hv = {m: said(m, u) for m in ears.models}
        if extra:
            out.append({"t": a, "kind": "extra", "caption": text, "words": [ref[i][1] for i in sorted(extra)], "heard": hv})
        if missing:
            out.append({"t": a, "kind": "missing", "caption": text, "words": sorted(missing), "heard": hv})
    return out
