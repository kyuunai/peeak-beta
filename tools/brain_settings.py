r"""Read the L1 SETTINGS block of the brain, so tools and rules use the same numbers (BETA 0.05, 2026-11-18).

usage (in a tool):   from brain_settings import S;  S("caption.min_s", 0.35)
usage (shell):       brain_settings.py [key ...]     prints the parsed settings (or the keys asked)

The brain file: env MANLY_BRAIN, else Desktop\BETA-01\BETA 0.05.txt, else the kit's own (the folder above tools\):
BETA 0.05.txt, or the installed kit's MANLY EDITING BRAIN - shared copy.txt. If none exists (before the switch from
BETA 0.04) S() returns the default the tool passes, so tools behave exactly as before.
Values: true/false -> bool; 0.35 -> float; 30 -> int; "a-b" or "a..b" with numbers -> (a, b); a,b,c -> list; "quoted" -> str.
"""
import os, re, sys

DEFAULT_BRAIN = os.path.join(os.path.expanduser("~"), "Desktop", "BETA-01", "BETA 0.05.txt")
KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED_BRAIN = "MANLY EDITING BRAIN - shared copy.txt"


def brain_path():
    if os.environ.get("MANLY_BRAIN"):
        p = os.environ["MANLY_BRAIN"]
        return p if os.path.exists(p) else None
    # friends' bug report, 2026-12-01: an installed kit has only the shared copy, so every setting fell back to its default
    return next((p for p in (DEFAULT_BRAIN, os.path.join(KIT, "BETA 0.05.txt"), os.path.join(KIT, SHARED_BRAIN)) if os.path.exists(p)), None)


def _num(x):
    try:
        return int(x) if re.fullmatch(r"[+-]?\d+", x) else float(x)
    except ValueError:
        return None


def parse_value(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] == '"':
        return v[1:-1]
    if v.lower() in ("true", "false"):
        return v.lower() == "true"
    n = _num(v)
    if n is not None:
        return n
    m = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)\s*(?:\.\.|-)\s*([+-]?\d+(?:\.\d+)?)", v)
    if m:
        return (_num(m.group(1)), _num(m.group(2)))
    if "," in v and " " not in v:
        return v.split(",")
    return v


def read_block(text):
    """[(line_no, key, raw_value, parsed, comment)] from the [SETTINGS] ... [/SETTINGS] block."""
    lines = text.split("\n")
    try:
        a = lines.index("[SETTINGS]"); b = lines.index("[/SETTINGS]")
    except ValueError:
        return []
    out = []
    for i in range(a + 1, b):
        l = lines[i]
        if not l.strip() or l.lstrip().startswith("#"):
            continue
        m = re.match(r'\s*([a-z0-9_.]+)\s*=\s*("[^"]*"|[^#]*?)\s*(#.*)?$', l)
        if not m:
            out.append((i + 1, None, l, None, None))
            continue
        out.append((i + 1, m.group(1), m.group(2), parse_value(m.group(2)), (m.group(3) or "")[1:].strip()))
    return out


_cache = None


def settings():
    global _cache
    if _cache is None:
        p = brain_path()
        _cache = {} if p is None else {k: v for _, k, _, v, _ in read_block(open(p, encoding="utf-8").read()) if k}
    return _cache


def S(key, default=None):
    return settings().get(key, default)


if __name__ == "__main__":
    st = settings()
    print("brain:", brain_path() or "(none found: tools use their own defaults)")
    for k in (sys.argv[1:] or sorted(st)):
        print(f"{k} = {st.get(k)!r}")
