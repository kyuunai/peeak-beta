r"""Caption wording gate by script (A2.6 / A3.1, 2026-11-16; the C-70 log asked for a tool check, not just reading).

usage: caption_rules.py <job folder> [plan.json]
Fails (exit 1) on: a line ending on a small word (the, a, an, his, is, that, of, at, and); "free" not in capitals;
a count written as a word (one..ten only when followed by a noun is allowed: "one extra" stays as spoken); a "Manly"
caption with other words; a comma or full stop in a caption (CR-059, 2026-11-18; between digits is fine); a caption shorter than 0.35 s (a split part at a clip cut is fine); a clip start with no caption starting on that frame; a gap or overlap between back-to-back captions inside a video;
"lemon myrtle" or "tea tree" anywhere.
"""
import json, os, re, sys

JOB = sys.argv[1]
plan = json.load(open(sys.argv[2] if len(sys.argv) > 2 else os.path.join(JOB, "_edit", "plan.json"), encoding="utf-8"))
SMALL = {"the", "a", "an", "his", "is", "that", "of", "at", "and"}
COUNTS = {"two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"}
bad = []
caps = plan["caps"]
for i, c in enumerate(caps):
    text = " ".join(c["lines"])
    for l in c["lines"]:
        last = re.sub(r"[^a-z']", "", l.split()[-1].lower())
        nxt_text = " ".join(caps[i + 1]["lines"]) if i + 1 < len(caps) else ""
        brand_next = l is c["lines"][-1] and re.fullmatch(r"Manly('s)?[,.!?]?", nxt_text.strip() or "x") is not None
        new_sentence = l is c["lines"][-1] and nxt_text[:1].isupper() and nxt_text.split()[0].strip("?!") not in ("I", "I'm", "I'd", "I'll", "I've")   # captions have no full stops since CR-059: a capital starts the next sentence
        if last in SMALL and not l.rstrip()[-1] in ".?!" and not brand_next and not new_sentence:   # "who wants that?" ends a sentence; "of his" | "Manly" (brand alone wins, CR-071)
            bad.append(f"{c['a']:.2f} line ends on '{last}': {l}")
    if re.search(r"(?<!\d)[.,](?!com\b)|[.,](?!\d|com\b)", text) and not plan.get("caption_punct"):   # CR-059 Frame.io note, 2026-11-18
        bad.append(f"{c['a']:.2f} comma or full stop in a caption: {text}")
    if re.search(r"\b[Ff]ree\b", text):
        bad.append(f"{c['a']:.2f} 'free' not in capitals: {text}")
    if any(w.lower().strip(",.?!") in COUNTS for w in text.split()):
        bad.append(f"{c['a']:.2f} count as a word: {text}")
    if re.search(r"\bManly('s)?\b", text) and len(text.split()) > 1:   # the brand (capital M); "fresh and manly" (the adjective) stays inline (CR-071)
        bad.append(f"{c['a']:.2f} Manly not alone: {text}")
    split_part = any(0 <= j < len(caps) and caps[j]["lines"] == c["lines"] for j in (i - 1, i + 1))   # split at a clip cut (CR-059 v2)
    if c["b"] - c["a"] < .35 - 1e-6 and not split_part:
        bad.append(f"{c['a']:.2f} shorter than 0.35 s ({c['b'] - c['a']:.2f}): {text}")
    if re.search(r"lemon myrtle|tea tree", text, re.I):
        bad.append(f"{c['a']:.2f} banned words: {text}")
    if i + 1 < len(caps):
        gap = caps[i + 1]["a"] - c["b"]
        ends = [r[1] / 30 for r in plan["hook_range"].values()] + [plan["body_f"] / 30]
        if abs(gap) > 1e-3 and not any(abs(c["b"] - e) < .05 for e in ends):
            bad.append(f"{c['a']:.2f} {'gap' if gap > 0 else 'overlap'} of {abs(gap):.2f} s before the next caption")
# Every voice clip starts a caption on its own first frame (user, 2026-11-18, CR-059 v2: "start on point then end ON POINT")
starts = [round(c["a"] * 30) for c in caps]
for pc in plan.get("pieces", []):
    if not any(abs(pc["tl_f"] - f) < .5 for f in starts):
        bad.append(f"{pc['tl_f'] / 30:.2f} clip {pc['n']} starts with no caption starting on its first frame (a caption runs across the cut)")
for h, t in plan.get("hooks", {}).items():
    if re.search(r"\b[Ff]ree\b", t) or re.search(r"lemon myrtle|tea tree", t, re.I):
        bad.append(f"hook {h}: {t!r}")
print(f"{len(caps)} captions checked")
print("\n".join(bad) if bad else "caption wording gate: PASS")
sys.exit(1 if bad else 0)
