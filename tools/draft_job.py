r"""Draft a job's job.json from the cut, so the editor only makes the judgement calls (BETA 0.05 PR-BUILD-02 step 9;
Phase 3 speed, user 2026-11-23: "Yes, build it").

Every job until now had a hand-written <job>\_analysis\<code>_make_job.py (CR-007's went through r0, r1, r1b, r2, r3) that
did the same mechanical work: phrase the captions from the words, anchor each one (in:SEG / brk:KEY:WORD:SEG:K / out:SEG /
hend:Hn, the anchors render_job.py resolves), group the hooks, read the text hooks and their emoji off the brief. This does
that work once, by the rules, from:
    <job>\_analysis\cutlist.json, cut_words.json     the cut (cut_clean.py, words_final.py)
    <job>\_analysis\BRIEF.md                         Texthook<n>: "..." lines and the brand spellings in the script
and writes a draft for the editor to finish, never over a job.json that exists:
    <job>\job.draft.json        (or <job>\job.json with --write when there is none yet)
    <job>\_analysis\DRAFT.md    what was decided by rule, and the judgement calls left (look, zoom plan, punch-ins,
                                B-roll on the listed beats, hook line breaks), each with where it comes from

Mechanical, by the cards:
  captions   R-CAP-01 (every clip starts a caption on its first frame; back to back; a one-word clip under
             caption.min_s rides with the next clip's first caption, split at the cut by render_job.py), R-CAP-02 (mid-clip
             switches on the measured onset: brk: anchors), R-CAP-03 (caption.min_s), R-CAP-04 (verbatim from the words;
             digits for counts two and up; every free is FREE; Manly alone; no line ends on caption.small_words unless the
             next caption is Manly or a new sentence; brand spellings from the brief), one line, as long as the reference job's captions run.
             Phrases are cut where the speaker pauses, at Whisper's own punctuation and before joining words (and, but,
             so, because, when ...), scored over the whole clip at once (dynamic programming), not greedily.
  hooks      hooks_range from the clip names (H1, H1a, H1b ... -> H1), body_start = the first clip that isn't a hook,
             hook text and emoji from the brief's Texthook lines, two lines split near the middle.
  shots      one static 1.0 framing per clip (R-MOVE-01's safe start); the zoom plan is the editor's.
  look       and caption length from --look-from <job folder>, else the newest job.json by the same strategist
             (their captions run long or short), else the newest; flagged to check.

usage: draft_job.py <job folder> [--write] [--max-chars N] [--look-from <job folder>] [--print]
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FPS = 30
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK"))
import peeak_paths  # noqa: E402  (friends' bug report, 2026-12-01: the job root was the author's Desktop path)
WORK = peeak_paths.work_root()

try:
    from brain_settings import S
    MIN_S = float(S("caption.min_s"))
    _sw = S("caption.small_words")
    SMALL = {str(w).strip().lower() for w in (_sw if isinstance(_sw, (list, tuple)) else str(_sw).split(",")) if str(w).strip()}
except Exception:                                 # the brain's values as of 2026-11-23
    MIN_S = 0.35
    SMALL = {"the", "a", "an", "his", "is", "that", "of", "at", "and"}

JOINERS = {"and", "but", "so", "because", "when", "where", "which", "who", "until", "while", "if", "then", "or", "like",
           "with", "without", "to", "for", "from", "that", "instead", "after", "before", "since", "as"}
NUM = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
       "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
       "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
       "ninety": 90, "hundred": 100}
TENS = {"twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"}
EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]+")


def norm(w):
    """The word as render_job.at_seg compares it."""
    return w.strip(",.?!").lower()


def hooks_of(name):
    m = re.match(r"^(H\d+)", name)
    return m.group(1) if m else None


# ---------------------------------------------------------------- words -> caption tokens
def brand_spellings(brief):
    """Words written with a capital mid-sentence in the brief's script (Manly, Kakadu, Aussie ...): lower -> as written."""
    out = {"manly": "Manly", "manly's": "Manly's"}
    m = re.search(r"## Script(.*?)(\n## |\Z)", brief, re.S)
    for sent in re.split(r"(?<=[.!?])\s+|\n", m.group(1) if m else ""):
        ws = re.findall(r"[A-Za-z][A-Za-z']+", sent)
        for w in ws[1:]:
            if w[0].isupper() and w not in ("I", "I'm", "I've", "I'll", "I'd") and not w.isupper():
                out.setdefault(w.lower(), w)
    return out


OWNER = {}                                        # word index -> the one clip it belongs to (set by owners())


def owners(words, rng):
    """Each word belongs to exactly one clip: the one its middle falls in (Whisper often starts a clip's first word a few
    ms before the cut, inside render_job's 0.1 s look-back, so the window alone would give it to both clips)."""
    OWNER.clear()
    order = sorted(rng.items(), key=lambda kv: kv[1][0])
    for i, v in enumerate(words):
        mid = (v["s"] + v.get("e", v["s"])) / 2
        own = None
        for n, (a, b) in order:
            if a - .1 <= v["s"] < b:
                if own is None or mid >= a:
                    own = n
        if own:
            OWNER[i] = own


def tokens_for(words, a, b, seg, brands):
    """The words of one clip (owners()), each with its display text."""
    out = []
    for i, v in enumerate(words):
        if (OWNER.get(i) == seg if OWNER else a - .1 <= v["s"] < b) and (not out or v["s"] >= out[-1]["s"]):
            raw = v["w"]
            core = raw.strip(",.!\"")
            low = core.lower().rstrip("?")
            disp = brands.get(low, core)
            if low == "free":
                disp = "FREE" + ("?" if core.endswith("?") else "")
            out.append({"raw": raw, "disp": disp, "n": norm(raw), "s": v["s"], "e": v.get("e", v["s"]), "seg": seg,
                        "punct": raw.rstrip()[-1:] in ",.?!"})
    return out


def numbers(toks):
    """two..ninety-nine as digits (R-CAP-04 counts; "one" stays as spoken); "61 percent" -> "61%"."""
    out = []
    i = 0
    while i < len(toks):
        t = dict(toks[i])
        lo = t["disp"].lower().rstrip("?")
        if lo in NUM:
            val = NUM[lo]
            if lo in TENS and "-" not in lo and i + 1 < len(toks) and toks[i + 1]["disp"].lower() in NUM and NUM[toks[i + 1]["disp"].lower()] < 10:
                val += NUM[toks[i + 1]["disp"].lower()]
                t["disp"] = str(val)
                t["e"] = toks[i + 1]["e"]
                t["punct"] = toks[i + 1]["punct"]
                t["merged"] = toks[i + 1]
                i += 1
            else:
                t["disp"] = str(val)
        elif re.fullmatch(r"(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)-(one|two|three|four|five|six|seven|eight|nine)", lo):
            a_, b_ = lo.split("-")
            t["disp"] = str(NUM[a_] + {"one": 1}.get(b_, NUM.get(b_, 0)))
        if out and t["disp"].lower() in ("percent", "%") and re.fullmatch(r"\d+", out[-1]["disp"]):
            out[-1]["disp"] += "%"
            out[-1]["e"] = t["e"]
            i += 1
            continue
        out.append(t)
        i += 1
    return out


def is_manly(t):
    return t["disp"] in ("Manly", "Manly's")


# ---------------------------------------------------------------- phrasing (dynamic programming over one clip group)
def phrase(toks, end_t, max_chars, target=18):
    """Best split of a clip group's tokens into captions. Returns [(i, j)] token ranges."""
    n = len(toks)
    if n == 0:
        return []
    INF = float("inf")
    best = [INF] * (n + 1)
    prev = [-1] * (n + 1)
    best[0] = 0.0
    for j in range(1, n + 1):
        for i in range(j - 1, -1, -1):
            text = " ".join(t["disp"] for t in toks[i:j])
            if len(text) > max_chars and j - i > 1:
                break
            c = 0.8 + ((len(text) - target) / target) ** 2
            seg_toks = toks[i:j]
            if any(is_manly(t) for t in seg_toks) and len(seg_toks) > 1:
                c += 100                                  # Manly alone in its caption (R-CAP-04)
            dur = (toks[j]["s"] if j < n else end_t) - toks[i]["s"]
            if dur < MIN_S and not (i == 0 and j == n):
                c += 60                                   # caption.min_s (R-CAP-03)
            last = norm(toks[j - 1]["raw"])
            if last in SMALL and not toks[j - 1]["raw"].rstrip()[-1:] in ".?!":
                nxt = toks[j] if j < n else None
                if nxt is None:
                    c += 5
                elif not (is_manly(nxt) or (nxt["disp"][:1].isupper() and not nxt["disp"].isupper()
                                            and nxt["disp"] not in ("I", "I'm", "I've", "I'll", "I'd"))):
                    c += 50                               # a line never ends on a small word (R-CAP-04)
            if j < n:                                     # how good a place to switch captions
                gap = max(0.0, toks[j]["s"] - toks[j - 1]["e"])
                c -= min(gap, 0.4) * 4
                if toks[j - 1]["punct"]:
                    c -= 1.0
                if norm(toks[j]["raw"]) in JOINERS:
                    c -= 0.6
                if toks[j]["seg"] != toks[j - 1]["seg"]:
                    c -= 1.5                              # a clip cut is the natural switch (R-CAP-01)
            if best[i] + c < best[j]:
                best[j] = best[i] + c
                prev[j] = i
    out, j = [], n
    while j > 0:
        out.append((prev[j], j))
        j = prev[j]
    return out[::-1]


# ---------------------------------------------------------------- the draft
def strategist_of(brief):
    m = re.search(r"Full Notion name[^:]*:\**\s*([^\n|]+)", brief) or re.search(r"Concept Name:\s*([^\n|]+)", brief)
    return m.group(1).strip().rstrip("*").strip().split("_")[-1].strip() if m else ""


def reference_job(job, brief, look_from=None):
    """The earlier job.json to take the look and caption length from: --look-from, else the newest one by the same
    strategist (their captions run long or short: a strategist's about 21 characters, a strategist's about 15), else the newest."""
    if look_from:
        return os.path.join(look_from, "job.json"), "--look-from"
    me = os.path.normcase(os.path.normpath(job))
    cands = [p for p in [os.path.join(d, "job.json") for d in peeak_paths.job_dirs()] if os.path.isfile(p)
             and os.path.normcase(os.path.dirname(p)) != me]
    who = strategist_of(brief)
    same = []
    for p in cands:
        bp = os.path.join(os.path.dirname(p), "_analysis", "BRIEF.md")
        if who and os.path.isfile(bp) and strategist_of(open(bp, encoding="utf-8").read()) == who:
            same.append(p)
    if same:
        return max(same, key=os.path.getmtime), f"the newest job by the same strategist, {who}"
    return (max(cands, key=os.path.getmtime), "the newest job (none by this strategist)") if cands else (None, "none")


def profile(src):
    """(target, max chars, hook line chars) from the reference job's own captions and hooks; house values without one."""
    try:
        s = json.load(open(src, encoding="utf-8"))
        L = sorted(len(" ".join(c[2])) for c in s.get("captions", []) if c[2])
        H = [len(x) for v in s.get("hooks", {}).values() for x in EMOJI_RE.sub("", v).split("\n") if x.strip()]
        if len(L) >= 20:
            return (L[len(L) // 2], max(22, min(34, L[int(.97 * (len(L) - 1))])),
                    max(18, min(34, max(H))) if H else 28)
    except (OSError, ValueError, TypeError):
        pass
    return 18, 30, 28


def hook_texts(brief):
    """{H<n>: (text, from_vo)}: each **Hook N** section's Texthook line ("Texthook1: ...", "Texthook, red background:
    ..."), else its VO line."""
    out = {}
    body = re.split(r"\n## For the video editor", brief)[0]
    parts = re.split(r"\*\*Hook\s*(\d+)\*\*", body)
    for k in range(1, len(parts) - 1, 2):
        sec = re.split(r"\*\*(?:Body|CTA)[^*]*\*\*", parts[k + 1])[0]
        m = re.search(r'[Tt]ext\s*[Hh]ook\s*\d*[^:\n]*:\s*["\u201c]?([^"\u201d\n]+)', sec)
        if m:
            out.setdefault(f"H{parts[k]}", (m.group(1).strip().rstrip('"').strip(), False))
            continue
        m = re.search(r'VO:\s*["\u201c]([^"\u201d\n]+)', sec)
        if m:
            out.setdefault(f"H{parts[k]}", (m.group(1).strip().rstrip("."), True))
    return out


def lines_needed(text, width):
    return max(1, -(-len(text) // width))


def wrap(text, n):
    """text in exactly n lines (fewer only when it has fewer words), as even as they can be: the split whose longest
    line is shortest. CapCut text hooks must all have the same line count (render_job.py look.capcut_text)."""
    ws = text.split()
    n = min(n, len(ws))
    if n <= 1:
        return text
    from functools import lru_cache

    @lru_cache(None)
    def best(i, k):                                   # (longest line, lines) for words i.. in k lines
        if k == 1:
            return len(" ".join(ws[i:])), (" ".join(ws[i:]),)
        out = None
        for j in range(i + 1, len(ws) - k + 2):
            head = " ".join(ws[i:j])
            m, rest = best(j, k - 1)
            cand = (max(len(head), m), (head,) + rest)
            if out is None or cand[0] < out[0]:
                out = cand
        return out
    return "\n".join(best(0, n)[1])


def draft(job, max_chars=None, look_from=None):
    an = os.path.join(job, "_analysis")
    cut = json.load(open(os.path.join(an, "cutlist.json"), encoding="utf-8"))
    words = json.load(open(os.path.join(an, "cut_words.json"), encoding="utf-8"))
    bp = os.path.join(an, "BRIEF.md")
    brief = open(bp, encoding="utf-8").read() if os.path.isfile(bp) else ""
    brands = brand_spellings(brief)
    src, ref_why = reference_job(job, brief, look_from)
    target, mc, hook_line = profile(src)
    if max_chars:
        mc = max_chars
    names = [c["n"] for c in cut]
    rng = {c["n"]: (c["tl_f"] / FPS, (c["tl_f"] + c["f_out"] - c["f_in"]) / FPS) for c in cut}
    owners(words, rng)
    notes, flags = [], []

    # hooks
    hooks_range, order = {}, []
    for n in names:
        h = hooks_of(n)
        if h:
            if h not in hooks_range:
                hooks_range[h] = [n, n]
                order.append(h)
            hooks_range[h][1] = n
    body = [n for n in names if not hooks_of(n)]
    body_start = body[0] if body else names[0]
    hook_last = {v[1]: k for k, v in hooks_range.items()}

    # clip groups: a clip rides with the next one (one caption across the cut, split there with the same text on both
    # sides by render_job.py, as CR-007's "So~" and "of cheap~") when it is a single word, shorter than caption.min_s, or
    # ends on a small word mid-sentence ("I'm pretty sure I'm the" | "most hated mom"); never across a hook end
    groups, k = [], 0
    while k < len(names):
        g = [names[k]]
        while True:
            last = g[-1]
            a, b = rng[last]
            toks = tokens_for(words, a, b, last, brands)
            nxt_i = names.index(last) + 1
            ends_small = bool(toks) and toks[-1]["n"] in SMALL and toks[-1]["raw"].rstrip()[-1:] not in ".?!"
            ride = (len(toks) <= 1 and b - a < MIN_S + .25) or b - a < MIN_S or ends_small
            if (ride and nxt_i < len(names) and last not in hook_last
                    and (hooks_of(names[nxt_i]) == hooks_of(last))):
                g.append(names[nxt_i])
                continue
            break
        groups.append(g)
        k = names.index(g[-1]) + 1

    captions, keys = [], set()
    for g in groups:
        toks = []
        for sg in g:
            a, b = rng[sg]
            toks += tokens_for(words, a, b, sg, brands)
        toks = numbers(toks)
        same = [t for q, t in enumerate(toks[1:], 1) if abs(t["s"] - toks[q - 1]["s"]) < 1e-6]
        if len(same) >= 2:                                # Whisper gave several words one start time: no split is sure
            flags.append(f"{'+'.join(g)}: Whisper's word times collapse at {same[0]['s']:.2f} s ({len(same) + 1} words "
                         "on one start): re-hear this stretch and set its caption switches by ear")
        last_seg = g[-1]
        end_ref = f"hend:{hook_last[last_seg]}" if last_seg in hook_last else f"out:{last_seg}"
        if not toks:
            flags.append(f"{'+'.join(g)}: no words heard in the clip; caption left as a placeholder")
            captions.append([f"in:{g[0]}", end_ref, ["?"]])
            continue
        parts = phrase(toks, rng[last_seg][1], mc, target)
        for pi, (i, j) in enumerate(parts):
            if pi == 0:
                start = f"in:{g[0]}"
            else:
                start = None                              # continues from the previous caption's end
            if pi + 1 < len(parts) and toks[j]["seg"] != toks[j - 1]["seg"]:
                end = f"in:{toks[j]['seg']}"             # the switch is the clip cut itself
            elif pi + 1 < len(parts):
                t = toks[j]
                sg = t["seg"]
                a, b = rng[sg]
                hits = [v for v in words if norm(v["w"]) == t["n"] and a - .1 <= v["s"] < b]
                kk = next((q for q, v in enumerate(hits) if abs(v["s"] - t["s"]) < 1e-6), None)
                if kk is None:
                    flags.append(f"{sg}: couldn't anchor the switch before '{t['raw']}' ({t['s']:.2f} s)")
                    kk = 0
                key = re.sub(r"[^A-Za-z0-9_]", "", f"{sg}_{t['n']}{kk}")
                while key in keys:
                    key += "x"
                keys.add(key)
                end = f"brk:{key}:{t['n']}:{sg}:{kk}"
            else:
                end = end_ref
            text = " ".join(x["disp"] for x in toks[i:j])
            if len(text) > mc:
                flags.append(f"{g[0]}: '{text}' is one word longer than {mc} characters")
            captions.append([start, end, [text]])

    # hook text from the brief: its Texthook line, else (no text hook briefed) the hook's VO line, flagged
    hooks, emoji = {}, {}
    briefed = hook_texts(brief)
    n_lines = max([lines_needed(EMOJI_RE.sub("", t).strip(), hook_line) for t, _ in briefed.values()] or [1])
    for h, (txt, from_vo) in briefed.items():
        em = "".join(EMOJI_RE.findall(txt))
        hooks[h] = (wrap(EMOJI_RE.sub("", txt).strip(), n_lines) + (" " + em if em else "")).strip()
        for e in EMOJI_RE.findall(txt):
            emoji[e] = ""
        if h not in hooks_range:
            flags.append(f"the brief has a hook {h} but the cut has no {h} clip")
        elif from_vo:
            flags.append(f"{h}: the brief gives no text hook; the VO line is the hook text (check it, R-HOOK)")
    for h in hooks_range:
        if h not in hooks:
            flags.append(f"{h}: no hook text or VO line found in BRIEF.md; hook text left empty")

    look = {}
    if src and os.path.isfile(src):
        try:
            look = {k: v for k, v in json.load(open(src, encoding="utf-8")).get("look", {}).items()
                    if k not in ("hook_y_at", "caption_y_ranges")}
        except ValueError:
            look = {}
    code = (re.search(r"\b(CR?-\d+)\b", os.path.basename(os.path.normpath(job))) or [None, ""])[1]
    spec = {
        "code": code,
        "about": "DRAFT by tools\\draft_job.py: captions, anchors, hooks and structure by rule; look, zoom plan, punch-ins "
                 "and B-roll are the editor's (see _analysis\\DRAFT.md).",
        "flip": False,
        "body_start": body_start,
        "hooks_range": hooks_range,
        "look": look,
        "hooks": hooks,
        "emoji": emoji,
        "captions": captions,
        "framing": {"mode": "take", "eye": [0.4, 0], "takes": {**{h: [0.5, 0.3] for h in hooks_range}, "B": [0.5, 0.3]}},
        "shots": [[n, n, 1.0, 1.0] for n in names],
        "punches": [],
        "broll": {},
    }

    # beats that usually earn an insert (R-BROLL-01), for the shortlist
    beats = []
    for c in captions:
        t = c[2][0]
        lo = t.lower()
        if t in ("Manly", "Manly's"):
            beats.append(("Manly named", t))
        elif re.search(r"\b(body wash|bottle|shower|smell|stink|sweat|bacteria|kakadu|plant|ingredient|gift|box)\b", lo):
            beats.append(("named thing", t))
        elif re.search(r"\d+%|\bFREE\b|\blink\b|\bdiscount\b|\bsale\b", t):
            beats.append(("offer", t))
    notes.append(f"look and caption length (about {target} characters, at most {mc}; hook lines up to {hook_line}) from "
                 f"{os.path.basename(os.path.dirname(src)) if src else '(no earlier job found)'} ({ref_why}): check the look "
                 "against the brief and the reference (R-CAP-05, R-HOOK-02)")
    return spec, notes, flags, beats, len(groups)


def write_md(job, spec, notes, flags, beats, out_name):
    L = ["# DRAFT: job.json by tools\\draft_job.py", "",
         f"Written to `{out_name}`. Captions, their anchors, hooks_range, body_start, the hook text and emoji are by rule "
         "(R-CAP-01 to R-CAP-04, the brief's Texthook lines). Re-hear the captions (caption.text verbatim: the words are "
         "Whisper's), then finish the parts below and run render_job.py <job> check, break_fix.py --write, caption_rules.py.",
         "", f"- {len(spec['captions'])} captions over {len(spec['shots'])} clips; hooks {', '.join(spec['hooks_range'])}; "
         f"body starts at {spec['body_start']}", "", "## Judgement calls left to the editor", "",
         "- Look: " + notes[0],
         "- Zoom plan: every clip is a static 1.0 framing (`shots`); set the plan the brief and reference ask for, and the "
         "`framing` takes from prep\\HEADTOPS.md (R-MOVE-01, R-MOVE-02).",
         "- Punch-ins: none (`punches`); keyframes.max per finished video.",
         "- Hook line breaks: split near the middle; move a break where the line reads better (R-HOOK).",
         "- B-roll: none placed. Beats that usually earn an insert (R-BROLL-01), for peeak.'s shortlist (POST api/shortlist "
         "with these lines):"]
    L += [f"  - {kind}: \"{t}\"" for kind, t in beats] or ["  - (none found by keyword)"]
    L += ["", "## Flags", ""] + ([f"- {f}" for f in flags] or ["- none"])
    L += ["", "## Captions", "", "| start | end | text |", "|---|---|---|"]
    L += [f"| {c[0] or '(prev end)'} | {c[1]} | {c[2][0]} |" for c in spec["captions"]]
    open(os.path.join(job, "_analysis", "DRAFT.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    job = os.path.normpath(a[0])
    mc = int(a[a.index("--max-chars") + 1]) if "--max-chars" in a else None
    lf = a[a.index("--look-from") + 1] if "--look-from" in a else None
    spec, notes, flags, beats, ng = draft(job, mc, lf)
    target = "job.json" if "--write" in a and not os.path.exists(os.path.join(job, "job.json")) else "job.draft.json"
    if "--write" in a and target != "job.json":
        print("job.json exists: writing job.draft.json instead (never over the editor's job.json)")
    json.dump(spec, open(os.path.join(job, target), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    write_md(job, spec, notes, flags, beats, target)
    print(f"{target}: {len(spec['captions'])} captions, {len(spec['shots'])} clips, hooks {list(spec['hooks_range'])}, "
          f"{len(flags)} flag(s); _analysis\\DRAFT.md")
    if "--print" in a:
        for c in spec["captions"]:
            print(f"  {str(c[0]):12} {c[1]:34} {c[2][0]}")
    for f in flags:
        print("  flag:", f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
