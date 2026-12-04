r"""Check the brain file for the faults that made BETA 0.04 contradict itself (BETA 0.05, 2026-11-18).

usage: brain_lint.py [brain file]      (default: env MANLY_BRAIN, else Desktop\BETA-01\BETA 0.05.txt)
Exit 1 on any FAIL. WARN lines don't fail. Run before every save and by the 5 pm sync.

FAIL
- no [SETTINGS] block, a setting defined twice, or a line in the block that doesn't parse
- a card (R-/PB-/PR-/CO- id) defined twice, or missing its status line ("RULE|DEFAULT|CANDIDATE|RETIRED ... since <date>")
- an L2 rule card without Do / Settings / Why / Checked / Replaces
- a setting named in a card's Settings: line that the block doesn't define
- a reference to a card id that doesn't exist (above the NOT RULES line)
- a number with a unit (s, dB, dBTP, LUFS, px, %, f, frames, Hz) in an L2 "Do:" line: name the setting instead
- the divider line "==== NOT RULES ..." missing
- a Settings: line naming something that is not a setting ("-" and "every setting named above" are fine)
- a setting whose value differs from the copy a tool still carries (TOOL_COPIES below), so the brain and the tools can't drift
WARN
- a setting no card names
- a number with a unit in an L4/L5 "Do:" line
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from brain_settings import read_block, brain_path

path = sys.argv[1] if len(sys.argv) > 1 else brain_path()          # MANLY_BRAIN, else this kit's brain (friends' bug report)
text = open(path, encoding="utf-8").read()
lines = text.split("\n")
fails, warns = [], []

cut = next((i for i, l in enumerate(lines) if re.match(r"^=+\s*NOT RULES\b", l)), None)   # the divider line itself
if cut is None:
    fails.append("no 'NOT RULES' line: the reader can't tell rules from history")
    cut = len(lines)
rules = lines[:cut]

# settings block
block = read_block(text)
if not block:
    fails.append("no [SETTINGS] ... [/SETTINGS] block")
keys = {}
for ln, k, raw, val, _ in block:
    if k is None:
        fails.append(f"L{ln}: settings line doesn't parse: {raw.strip()[:80]}")
    elif k in keys:
        fails.append(f"L{ln}: setting {k} defined twice (first at L{keys[k]})")
    else:
        keys[k] = ln

# layers: find L2 / L4 / L5 spans by their headers
def span(tag):
    s = next((i for i, l in enumerate(rules) if re.match(rf"^{tag}\s", l)), None)
    if s is None:
        return (0, 0)
    e = next((i for i in range(s + 1, len(rules)) if re.match(r"^L\d\s", rules[i])), len(rules))
    return (s, e)

L2, L4, L5 = span("L2"), span("L4"), span("L5")

# cards
CARD = re.compile(r"^((?:R|PB|PR|CO)-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d{2})\s{2,}(.+?)\s{2,}(RULE|DEFAULT|CANDIDATE|RETIRED)\b.*since\s+(\d{4}-\d{2}-\d{2})")
ID_ANY = re.compile(r"^((?:R|PB|PR|CO)-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d{2})\b")
cards, used = {}, set()
i = 0
while i < len(rules):
    l = rules[i]
    m = CARD.match(l)
    if not m and ID_ANY.match(l) and "  " in l:
        fails.append(f"L{i+1}: card {ID_ANY.match(l).group(1)} has no status/since line")
    if m:
        cid = m.group(1)
        if cid in cards:
            fails.append(f"L{i+1}: card {cid} defined twice (first at L{cards[cid]})")
        cards[cid] = i + 1
        body, j = {}, i + 1
        field = None
        while j < len(rules) and not CARD.match(rules[j]) and not rules[j].startswith(("-----", "=====")) and not ID_ANY.match(rules[j]):
            fm = re.match(r"^(Do|Settings|Why|Checked|Replaces):\s*(.*)", rules[j])
            if fm:
                field = fm.group(1)
                body[field] = (j + 1, fm.group(2))
            elif field and rules[j].startswith(" ") and rules[j].strip():
                body[field] = (body[field][0], body[field][1] + " " + rules[j].strip())   # continuation line
            else:
                field = None
            j += 1
        in_l2 = L2[0] <= i < L2[1]
        if in_l2:
            for f in ("Do", "Settings", "Why", "Checked", "Replaces"):
                if f not in body:
                    fails.append(f"L{i+1}: rule {cid} has no {f}: line")
        if "Settings" in body:
            raw = re.sub(r"\([^)]*\)", "", body["Settings"][1])
            for tok in [t.strip() for t in raw.split(",") if t.strip()]:
                if tok not in ("-", "every setting named above") and not tok.startswith("-") and tok not in keys:
                    fails.append(f"L{body['Settings'][0]}: {cid} Settings: names '{tok}', not in SETTINGS")
            for name in re.findall(r"[a-z][a-z0-9_]*\.[a-z0-9_.]+[a-z0-9_]|\bfps\b|\bhandover\b", body["Settings"][1]):
                used.add(name)
                if name not in keys:
                    fails.append(f"L{body['Settings'][0]}: {cid} names setting '{name}', not in SETTINGS")
        if "Do" in body:
            ln, do = body["Do"]
            nums = re.findall(r"(?<![\w.<])[+-]?\d+(?:\.\d+)?\s?(?:s|dB|dBTP|LUFS|px|%|f|frames|Hz|kHz|characters)(?![A-Za-z0-9])", do)
            if nums and in_l2:
                fails.append(f"L{ln}: {cid} Do: states {', '.join(nums[:4])}: name the setting instead")
            elif nums and (L4[0] <= i < L4[1] or L5[0] <= i < L5[1]):
                warns.append(f"L{ln}: {cid} Do: states {', '.join(nums[:4])}")
        i = j
        continue
    i += 1

# setting names used anywhere in rule text (backticks or bare dotted names)
for l in rules:
    for name in re.findall(r"\b([a-z]+\.[a-z0-9_]+(?:\.[a-z0-9_]+)*)\b", l):
        if name in keys:
            used.add(name)
for k, ln in keys.items():
    if k not in used:
        warns.append(f"L{ln}: setting {k} is not named by any card")

# references to card ids
for n, l in enumerate(rules):
    if CARD.match(l):
        continue
    for ref in re.findall(r"\b((?:R|PB|PR|CO)-[A-Z]+(?:-[A-Z0-9]+)*-\d{2})\b", l):
        if ref not in cards:
            fails.append(f"L{n+1}: refers to {ref}, which doesn't exist")

# settings that a tool still carries as its own number: they must agree with L1
TOOLS = os.path.dirname(os.path.abspath(__file__))
TOOL_COPIES = [  # (setting, tool file, regex whose group 1 is the tool's value)
    ("hook.box_top_px_min", "render_job.py", r"HOOK_Y < (\d+)"),
    ("caption.min_s", "caption_rules.py", r"c\[\"b\"\] - c\[\"a\"\] < ([.\d]+)"),
    ("vo.handle_s", "build_capcut_seg.py", r"^HANDLE = ([.\d]+)"),
    ("vo.handle_s", "sync_check.py", r"^HANDLE = ([.\d]+)"),
    ("sync.tolerance_f", "sync_check.py", r"^TOL = ([.\d]+) / 30"),
    ("broll.recent_skip_jobs", "broll_recent.py", r"isdigit\(\) else (\d+)"),
]
vals = {k: v for _, k, _, v, _ in block if k}
for key, tool, pat in TOOL_COPIES:
    tp = os.path.join(TOOLS, tool)
    if key not in vals or not os.path.isfile(tp):
        continue
    m = re.search(pat, open(tp, encoding="utf-8", errors="ignore").read(), re.M)
    if not m:
        warns.append(f"{tool}: can't find its copy of {key} to compare")
    elif abs(float(m.group(1)) - float(vals[key])) > 1e-9:
        fails.append(f"{tool} uses {m.group(1)} for {key}, L1 says {vals[key]}: change one of them")

print(f"{os.path.basename(path)}: {len(keys)} settings, {len(cards)} cards, rules end at line {cut}")
for f in fails:
    print("FAIL", f)
for w in warns:
    print("WARN", w)
print("brain_lint: " + ("FAIL" if fails else "PASS") + f" ({len(fails)} fail, {len(warns)} warn)")
sys.exit(1 if fails else 0)
