r"""One render tool for every clip job (2026-11-16). Replaces copying render_<job>.py for each new job.

The engine (A-roll trim-only pieces, one framing per piece, zoom shots, punch-ins, B-roll inserts, captions, hook box,
loudness, plan.json for CapCut, the parallel fast pipeline) lives here once. Everything that changes per job lives in
<job>\job.json: hooks, captions, framing, zoom shots, punch-ins, B-roll, look. Fix a bug here and every job gets it.

usage: render_job.py <job folder> [all|plan|body|captions|check]
  plan      writes final_audio.wav, plan.json and any newly pinned caption breaks, prints the caption table, no video
  body      plan + renders only the body
  captions  plan + burns captions onto the existing clean_*.mp4 files (no picture pass)
  check     reads everything and prints the plan, writes nothing (also: --plan-out <file> writes plan.json there)
  all       plan + every video (default)

build_capcut_seg.py works with this file as the render script: it runs this file's text up to the reader function
and reads the same names the old render_<job>.py scripts defined (camera, cut, BR, CAPS, HOOKS, ...).

TIME REFERENCES in job.json (seconds on the cut timeline unless used as a frame, then rounded to the nearest frame):
  "start:SEG"  "end:SEG"            raw edges of a cut segment (frame exact)
  "in:SEG"                          a caption start: the segment start
  "out:SEG"                         a caption end: the segment end ("look.out": "edge"), or the last loud 5 ms step
                                    before it ("offset", the C-9x rule)
  "hend:H1"                         the end of hook H1 (the last hook caption is held to it, C-54)
  "brk:KEY:WORD:SEG:K"              a caption break on the measured onset of the K-th WORD inside SEG (A2.3, CR-066 rule),
                                    pinned in _analysis\breaks.json under KEY on the first run
  "brk:KEY:WORD:@T"                 the same, for the first WORD at or after T seconds (the C-9x dip rule), pinned under KEY
  "dip:WORD:@T"                     the quietest step at the first WORD after T, not pinned (C-9x punch-ins)
  "word:WORD:@T"  "word:WORD:SEG:K" Whisper's start of that word, not pinned
  any of them + "+3f" / "-6f"       shifted by whole frames
  null as a caption start           continues from the previous caption's end
B-roll and A-roll paths: relative to the job folder, or "LIB:..." (the PHAT BOI library, found by name) or "PICS:...".
"""
import json, os, re, subprocess, sys, time, wave
import cv2
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fastrender as FAST
from PIL import Image, ImageDraw, ImageFilter, ImageFont

JOB = os.path.normpath(sys.argv[1])
SPEC = json.load(open(os.path.join(JOB, "job.json"), encoding="utf-8"))
AN = os.path.join(JOB, SPEC.get("analysis_dir", "_analysis"))
ED = os.environ.get("MANLY_EDIT_DIR") or os.path.join(JOB, SPEC.get("edit_dir", "_edit"))
MODE = sys.argv[2] if len(sys.argv) > 2 else "all"
if MODE != "check":
    os.makedirs(ED, exist_ok=True)
MAIN = os.path.join(JOB, SPEC.get("master", "master.mov"))
LOOK = SPEC.get("look", {})
STYLE = LOOK.get("style", "inspo")   # "inspo": white caption boxes + black hook box (CR-066); "classic": white text + red hook box (C-9x)
FLIP = bool(SPEC.get("flip", False))
KF_EVERY = 10 ** 6    # one framing or one slow move per clip, never follows the face (C-89 / C-70 reviews)
FPS, OW, OH = 30, 1080, 1920
SW, SH = OW, OH


def _lib():
    try:
        sys.path.insert(0, os.path.expanduser(r"~\.claude\skills\manly-ad-standards\scripts"))
        import manly_config as MC
        if MC.LIBRARY and os.path.isdir(MC.LIBRARY):
            return MC.LIBRARY.replace("\\", "/").rstrip("/") + "/"
    except Exception:
        pass
    try:                        # this PC's library_dir (friends' bug report, 2026-12-01: Z:\ was the author's drive)
        sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK"))
        import peeak_paths
        d = (peeak_paths.library_roots() or [None])[0]     # library_dir, else Setup ▸ B-roll's folders (2026-12-14)
        if d:
            return d.replace("\\", "/").rstrip("/") + "/"
    except Exception:
        pass
    return next((f"{d}:/MANLY CONTENTS/" for d in "DEFGHIJKLMNOPQRSTUVWXYZ" if os.path.isdir(f"{d}:/MANLY CONTENTS/01 MANLY PRODUCT")), "Z:/MANLY CONTENTS/")


def path_of(p):
    if p.startswith("LIB:"):
        return _lib() + p[4:]
    if p.startswith("PICS:"):
        return os.path.expanduser(r"~\Desktop\pics.io stuff") + "\\" + p[5:]
    return p if os.path.isabs(p) else os.path.join(JOB, p)


cut = json.load(open(os.path.join(AN, "cutlist.json")))
seg = {c["n"]: c for c in cut}
for c in cut:
    c["len"] = c["f_out"] - c["f_in"]
N = cut[-1]["tl_f"] + cut[-1]["len"]
BODY_F = seg[SPEC.get("body_start", "B1")]["tl_f"]
end = lambda s: seg[s]["tl_f"] + seg[s]["len"]
rng = lambda s: (seg[s]["tl_f"], end(s))
HOOK_RANGE = {h: (seg[a]["tl_f"], end(b)) for h, (a, b) in SPEC["hooks_range"].items()}
words = json.load(open(os.path.join(AN, "cut_words.json"), encoding="utf-8"))

w = wave.open(os.path.join(AN, "cut_audio.wav")); sr = w.getframerate()
x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
n = int(len(x) / sr * 200)
edges = (np.arange(n + 1) * sr / 200).astype(np.int64)   # exact 5 ms steps (C-90: sr // 200 drifted 0.11 s by 48 s)
acc = np.concatenate([[0], np.cumsum(x.astype(np.float64) ** 2)])
db = 10 * np.log10((acc[edges[1:]] - acc[edges[:-1]]) / np.diff(edges) + 1e-12)


def offset(t):
    """The last loud 5 ms step at or before t (C-9x caption end rule)."""
    i = min(int(t * 200), n - 1)
    while i > 0 and db[i] < -45:
        i -= 1
    return (i + 1) / 200


IN = lambda s: seg[s]["tl_f"] / FPS
OUT = (lambda s: end(s) / FPS) if LOOK.get("out", "edge") == "edge" else (lambda s: offset(end(s) / FPS - .005))
HEND = lambda h: HOOK_RANGE[h][1] / FPS


def at_seg(word, sg, k=0):
    """Whisper start of the k-th word inside cut segment sg (anchors are per clip, so a cut change can't move them)."""
    a, b = IN(sg) - .1, end(sg) / FPS
    hits = [v["s"] for v in words if v["w"].strip(",.?!").lower() == word and a <= v["s"] < b]
    if len(hits) <= k:
        raise SystemExit(f"word '{word}' #{k} not found in {sg}")
    return hits[k]


def at_time(word, after):
    after -= .2   # Whisper's word times move about 0.1 s between runs
    v = next((v["s"] for v in words if v["w"].strip(",.?").lower() == word and v["s"] >= after), None)
    if v is None:
        raise SystemExit(f"word '{word}' not found after {after + .2}")
    return v


def onset(t, r=.10):
    """The word boundary: the quietest 5 ms step within r of Whisper's start; if that sits in a pause, walk on to the
    first step above -40 dB (A2.3: the word's real start), one step earlier at most."""
    a, b = max(0, int((t - r) * 200)), min(n - 1, int((t + r) * 200))
    i = a + int(np.argmin(db[a:b]))
    j = i
    while j < n - 1 and db[j] < -40:
        j += 1
    return max(i, j - 1) / 200


def dip(t, r=.06):
    a, b = int((t - r) * 200), int((t + r) * 200)
    return (a + int(np.argmin(db[a:b]))) / 200


FIX = json.load(open(os.path.join(AN, "breaks.json"))) if os.path.isfile(os.path.join(AN, "breaks.json")) else {}
PINNED = {}


def _split(ref):
    m = re.search(r"([+-]\d+)f$", ref)
    return (ref[:m.start()], int(m.group(1))) if m else (ref, 0)


def _secs(ref):
    kind, *a = ref.split(":")
    if kind in ("start", "in"):
        return IN(a[0])
    if kind == "end":
        return end(a[0]) / FPS
    if kind == "out":
        return OUT(a[0])
    if kind == "hend":
        return HEND(a[0])
    if kind == "brk":
        key, word = a[0], a[1]
        if key not in FIX:
            t = dip(at_time(word, float(a[2][1:]))) if a[2].startswith("@") else onset(at_seg(word, a[2], int(a[3]) if len(a) > 3 else 0))
            PINNED[key] = round(t, 3)
        return FIX.get(key, PINNED.get(key))
    if kind == "dip":
        return dip(at_time(a[0], float(a[1][1:])))
    if kind == "word":
        return at_time(a[0], float(a[1][1:])) if a[1].startswith("@") else at_seg(a[0], a[1], int(a[2]) if len(a) > 2 else 0)
    raise SystemExit("unknown time reference: " + ref)


def T(ref):
    """A time reference as seconds."""
    if isinstance(ref, (int, float)):
        return float(ref)
    r, off = _split(ref)
    return _secs(r) + off / FPS


def F(ref):
    """A time reference as a timeline frame (the frame shift applies after rounding, as the old scripts did)."""
    if isinstance(ref, int):
        return ref
    r, off = _split(ref)
    kind, *a = r.split(":")
    if kind in ("start", "in"):
        return seg[a[0]]["tl_f"] + off
    if kind == "end":
        return end(a[0]) + off
    return round(_secs(r) * FPS) + off


# ---- captions --------------------------------------------------------------------------------------------------
fixed = []
for row in SPEC["captions"]:
    a, b, lines = row[0], row[1], row[2]
    # CR-052 (2026-11-23): an optional 4th item is the caption's iOS emoji (brief: "add relevant emojis ... like INSPO to
    # caption"). It rides through the back-to-back and cut-split steps as a "{{e}}" pseudo-line; the inspo look strips it
    # into CAP_META below. Rows with 3 items: unchanged.
    fixed.append((fixed[-1][1] if a is None else T(a), T(b), list(lines) + (["{{%s}}" % row[3]] if len(row) > 3 and row[3] else [])))
ENDS = [r[1] / FPS for r in HOOK_RANGE.values()]
CAPS = []
for i, (a, b, l) in enumerate(fixed):   # Part 3 item 1 default: back to back across short gaps, never across a hook end
    nxt = fixed[i + 1][0] if i + 1 < len(fixed) else None
    if nxt is not None and 0 < nxt - b <= .3 and not any(b - .25 <= e <= nxt + .05 for e in ENDS):
        b = nxt
    CAPS.append((a, b, l))
# CR-059 Frame.io note (2026-11-18): "remove all the commas and periods". Captions carry no commas or full stops;
# ? ! ' - % stay, and a point or comma between digits ("2.5", "1,000") stays. look.caption_punct true keeps them (a brief that asks).
if not LOOK.get("caption_punct"):
    # CR-055 (2026-11-26): a web address's dot ("usemanly.com") is not a full stop and stays
    _np = lambda s: re.sub(r"\s{2,}", " ", re.sub(r"(?<!\d)[.,](?!com\b)|[.,](?!\d|com\b)", "", s)).strip()
    CAPS = [(a, b, [_np(x) for x in l]) for a, b, l in CAPS]
# User, 2026-11-18 (CR-059 v2): "make sure that its starts at the same time as the voice over clip ... same frame ... zero delay,
# no overlaps, no missing lengths". A caption never runs across a clip cut: it is split there (same text both sides, as the user
# did by hand on 4 joins per timeline), so every voice clip starts a caption on its own first frame and moves with it in CapCut.
_cut_f = sorted({c["tl_f"] for c in cut})
_split_caps = []
for a, b, l in CAPS:
    fa, fb = round(a * FPS), round(b * FPS)
    inner = [f for f in _cut_f if fa < f < fb]
    for x, y in zip([fa] + inner, inner + [fb]):
        _split_caps.append((x / FPS, y / FPS, l))
CAPS = _split_caps

HOOKS = dict(SPEC.get("hooks", {}))
HOOK_Y = int(LOOK.get("hook_y", 300))
# CR-059 review (2026-11-18): the reviewer moved every hook box down into the 4:5 safe area (a 9:16 / 2:3 / 4:5 guide);
# hook_y 250 sat above it. The 4:5 frame starts (1920 - 1350) / 2 = 285 px from the top.
if HOOKS and HOOK_Y < 285:
    sys.exit(f"look.hook_y {HOOK_Y} puts the hook above the 4:5 safe line (285 px). Use 285 or more.")
SMALL = {"the", "a", "an", "his", "is", "that", "of", "at", "and"}
CAP_META = []   # CR-052: per-caption key words and emoji (inspo look); empty = none

if STYLE == "inspo":
    _apps = os.path.expandvars(r"%LOCALAPPDATA%\CapCut\Apps")
    FONTP = next((p for p in [_apps + "\\" + v + r"\Resources\Font\SystemFont\CapCutSansText-Medium.otf"
                              for v in (sorted(os.listdir(_apps), reverse=True) if os.path.isdir(_apps) else [])] if os.path.isfile(p)), r"C:\Windows\Fonts\arial.ttf")
    FC = ImageFont.truetype(FONTP, 56)
    FH = ImageFont.truetype(FONTP, 54)

    def boxes(lines, font, fg, bg, lh, pad_x, pad_y, radius, band_w=OW):
        """TikTok-style text: each line on its own rounded box, centred (INSPO look)."""
        d = ImageDraw.Draw(Image.new("L", (10, 10)))
        ws = [d.textlength(l, font=font) for l in lines]
        assert max(ws) + 2 * pad_x <= 1000, lines
        hh = lh * len(lines) + 2 * pad_y
        im = Image.new("RGBA", (band_w, hh), (0, 0, 0, 0)); dr = ImageDraw.Draw(im)
        for k, (l, wd) in enumerate(zip(lines, ws)):
            x0 = (band_w - wd) / 2 - pad_x
            y0 = pad_y + k * lh - (pad_y if k == 0 else 0)
            y1 = pad_y + (k + 1) * lh + (pad_y if k == len(lines) - 1 else 0)
            dr.rounded_rectangle((x0, y0, x0 + wd + 2 * pad_x, y1), radius, fill=bg)
        for k, l in enumerate(lines):
            asc, desc = font.getmetrics()
            dr.text(((band_w - ws[k]) / 2, pad_y + k * lh + (lh - asc - desc) / 2), l, font=font, fill=fg)
        return im

    def wrap(text, font, maxw=900):
        d = ImageDraw.Draw(Image.new("L", (10, 10)))
        if d.textlength(text, font=font) <= maxw:
            return [text]
        ws = text.split(" ")
        best = None
        for k in range(1, len(ws)):
            a, b = " ".join(ws[:k]), " ".join(ws[k:])
            if ws[k - 1].lower().strip(",.?!") in SMALL:
                continue
            sc = max(d.textlength(a, font=font), d.textlength(b, font=font))
            if best is None or sc < best[0]:
                best = (sc, [a, b])
        return best[1]

    CAPS = [(a, b, sum((wrap(l, FC) for l in ls), [])) for a, b, ls in CAPS]   # wrapped once, so CapCut gets the same lines
    # CR-052 (2026-11-23): strip the key-word marks (*word*) and the emoji pseudo-line ("{{e}}") out of the caption text;
    # CAP_META[i] keeps them for CAPS[i]: "keys" = (start, end) character ranges in "\n".join(lines), "emoji" = the
    # character(s). Captions without marks: CAP_META stays empty and nothing below changes.
    _KEYRX = re.compile(r"\*([^*]+)\*")
    if any("*" in l or (l.startswith("{{") and l.endswith("}}")) for _a, _b, ls in CAPS for l in ls):
        _c2 = []
        for _a, _b, ls in CAPS:
            emo = next((l[2:-2] for l in ls if l.startswith("{{") and l.endswith("}}")), None)
            keys, out, pos = [], [], 0
            for l in (l for l in ls if not (l.startswith("{{") and l.endswith("}}"))):
                clean, k0 = "", 0
                for mm in _KEYRX.finditer(l):
                    clean += l[k0:mm.start()]
                    keys.append((pos + len(clean), pos + len(clean) + len(mm.group(1))))
                    clean += mm.group(1)
                    k0 = mm.end()
                clean += l[k0:]
                out.append(clean)
                pos += len(clean) + 1
            _c2.append((_a, _b, out))
            CAP_META.append({"keys": keys, "emoji": emo})
        CAPS = _c2
    # CR-055 (2026-11-26, brief: "Big caption on '1-6, not 61'", "Big caption on 'grab it before he kills me'"): optional
    # look.caption_size_at [[a_ref, e_ref, size], ...] gives every caption that starts inside [a, e) its own CapCut font
    # size, in the MP4 pictures (capcut_text) and the CapCut build (CAP_META "size"). Unset: nothing changes.
    _SZ_AT = [(F(_a), F(_e), _s) for _a, _e, _s in LOOK.get("caption_size_at", [])]
    if _SZ_AT:
        if not CAP_META:
            CAP_META.extend({"keys": [], "emoji": None} for _ in CAPS)
        for _i, (_a, _b, _l) in enumerate(CAPS):
            for _s0, _s1, _sz in _SZ_AT:
                if _s0 <= round(_a * FPS) < _s1:
                    CAP_META[_i]["size"] = _sz
    CAP_BAND = 440 if any(m_["emoji"] for m_ in CAP_META) else 240
    CAP_Y = int(OH * LOOK.get("caption_y", .78)) - CAP_BAND // 2
    CAP_STYLE, CAP_TY = "caption_whitebox", (.5 - LOOK.get("caption_y", .78)) * 2   # CapCut: INSPO white box
    HOOK_STYLE = "caption_blackbox"                                                  # CapCut: INSPO black box (white text)
    # CR-059 (2026-11-18), both optional, defaults unchanged: look.hook_bg [r, g, b] colours the per-line hook boxes (the
    # car-yapper reference uses white text on red boxes); look.caption_box false = white text with a soft drop shadow, no box
    HOOK_BG = tuple(LOOK.get("hook_bg", (0, 0, 0))) + (255,)
    CAP_BOX = LOOK.get("caption_box", True)
    if LOOK.get("hook_bg"):
        HOOK_STYLE = "hook_redbox"
    if not CAP_BOX:
        CAP_STYLE = "caption_system9"
    # CR-052 (2026-11-23), all optional, defaults unchanged: look.hook_style names any capcut_lib text preset for the hook
    # (the brief's "text cards": caption_whitebox, black text on a white card); look.cc_caption_bold true sets the captions
    # in CapCut Sans Text Bold (brief: "white bold words"), in the MP4 pictures and the CapCut build alike.
    if LOOK.get("hook_style"):
        HOOK_STYLE = LOOK["hook_style"]

    # CR-111 (2026-11-21): look.capcut_text true draws the caption, hook and offer-card pictures of the MP4 test renders
    # with peeak.'s CapCut text renderer (PEEAK\review_render.render_text) from the same capcut_lib presets the CapCut
    # build writes (CAP_STYLE, HOOK_STYLE), so the test renders show every box where CapCut and the previews put it, and
    # look.hook_y is the top of CapCut's own hook box. Off by default: other jobs keep the PIL drawing below.
    CC_TEXT = bool(LOOK.get("capcut_text"))
    if CC_TEXT or SPEC.get("offer_card"):
        import copy as _copy
        _cp = os.path.expanduser(r"~\.claude\skills\manly-ad-standards\scripts\capcut_preset")
        for _q in (os.path.dirname(_cp), _cp, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK")):
            if _q not in sys.path:
                sys.path.insert(0, _q)
        import capcut_lib as _CL
        import review_render as _RR

        def cc_mat(style, text, size=None):
            """A CapCut text material from a capcut_lib preset, as build_capcut_seg.py (C.tseg) makes it."""
            m = _copy.deepcopy(_CL.TP["texts"][style]["material"])
            c = json.loads(m["content"])
            st = c["styles"][0]
            st["range"] = [0, len(text)]
            if size:
                st["size"] = size
            c["styles"], c["text"] = [st], text
            m["content"] = json.dumps(c, ensure_ascii=False)
            if size:
                m["font_size"] = size
            return m

        def cc_img(m):
            """(BGR float, alpha 0-1, layout) of a CapCut text material as peeak. draws it on the canvas."""
            a = _RR.render_text(m, OW, OH).astype(np.float32)
            return a[..., :3].copy(), a[..., 3:] / 255, _RR.text_layout(m, OW, OH)

        def cc_band(rgb, al, h_band, y0):
            """A full-width band of h_band rows with the picture centred across and its top at row y0."""
            br, ba = np.zeros((h_band, OW, 3), np.float32), np.zeros((h_band, OW, 1), np.float32)
            h, w = rgb.shape[:2]
            x0 = (OW - w) // 2
            r0, r1 = max(0, y0), min(h_band, y0 + h)
            c0, c1 = max(0, x0), min(OW, x0 + w)
            br[r0:r1, c0:c1] = rgb[r0 - y0:r1 - y0, c0 - x0:c1 - x0]
            ba[r0:r1, c0:c1] = al[r0 - y0:r1 - y0, c0 - x0:c1 - x0]
            return br, ba

    # CR-111 r1 (2026-11-21, a strategist "hook and caption size should be 9"): look.cc_caption_size / look.cc_hook_size set the
    # CapCut font size of the captions / hook text under capcut_text, in the MP4 pictures, the emoji placement and the
    # CapCut build (CAPCUT_LOOK). Unset: the presets' own sizes, as before.
    CC_CAP_SIZE, CC_HOOK_SIZE = LOOK.get("cc_caption_size"), LOOK.get("cc_hook_size")
    CAPCUT_LOOK = {}
    if CC_CAP_SIZE:
        CAPCUT_LOOK["CAPTIONS"] = {"size": CC_CAP_SIZE}
    if CC_HOOK_SIZE:
        CAPCUT_LOOK["HOOK"] = {"size": CC_HOOK_SIZE}
    CAP_FONT = None
    if LOOK.get("cc_caption_bold"):
        import capcut_text_look as _CTL
        CAP_FONT = _CTL.bold_font()
        CAPCUT_LOOK.setdefault("CAPTIONS", {})["font"] = CAP_FONT

    # CR-052 (2026-11-23): "one key word per line in colour" (brief). look.key_color [r, g, b] paints the words a caption
    # line marks *like this* (CapCut gets them as their own colour range: build_capcut_seg.py, capcut_text_look.key_colors);
    # each caption's emoji (CAP_META) sits centred above its text, look.caption_emoji_scale (CapCut scale of the fitted
    # PNG) with look.caption_emoji_gap px under it, on its own CAPTION EMOJI track; look.pop {"f": [frames], "s": [scales]}
    # makes captions and their emoji pop in with CapCut scale keyframes (not drawn in the MP4 test renders).
    KEY_RGB = tuple(LOOK.get("key_color", (255, 214, 10)))
    CAP_EMO_SCALE = float(LOOK.get("caption_emoji_scale", 0.08))
    CAP_EMO_GAP = int(LOOK.get("caption_emoji_gap", 10))

    def key_paint(rgb, al, m, keys):
        """Repaint the key words of a CapCut caption picture in KEY_RGB, outline kept, where render_text drew them."""
        L = _RR.text_layout(m, OW, OH)
        text = "\n".join(L["lines"])
        if text != json.loads(m["content"])["text"]:
            print("WARNING: CapCut wraps this caption differently; key word not painted in the MP4:", repr(text), flush=True)
            return rgb, al
        im = Image.fromarray(np.dstack([rgb[..., 2], rgb[..., 1], rgb[..., 0], al[..., 0] * 255]).clip(0, 255).astype(np.uint8), "RGBA")
        d = ImageDraw.Draw(im)
        starts = [0]
        for l in L["lines"]:
            starts.append(starts[-1] + len(l) + 1)
        for a, b in keys:
            k = max(i for i in range(len(L["lines"])) if starts[i] <= a)
            line = L["lines"][k]
            x = L["line_x"][k] + d.textlength(line[:a - starts[k]], font=L["font"])
            word = line[a - starts[k]:b - starts[k]]
            y = L["line_y"][k]
            if L["sw"]:
                d.text((x, y), word, font=L["font"], fill=L["scol"] + (255,), stroke_width=L["sw"] + L["bold"], stroke_fill=L["scol"] + (255,))
            d.text((x, y), word, font=L["font"], fill=KEY_RGB + (255,), stroke_width=L["bold"], stroke_fill=KEY_RGB + (255,))
        a_ = np.asarray(im, np.float32)
        return a_[..., 2::-1].copy(), a_[..., 3:] / 255

    def cap_img(lines, meta=None):
        ls = sum((wrap(l, FC) for l in lines), [])
        if CC_TEXT:   # centred on the band, whose centre is caption_y: where CapCut centres CAP_TY
            _m = cc_mat(CAP_STYLE, "\n".join(ls), (meta or {}).get("size") or CC_CAP_SIZE)
            if CAP_FONT:
                _CTL.apply(_m, font=CAP_FONT)
            rgb, al, _L = cc_img(_m)
            if meta and meta.get("keys"):
                rgb, al = key_paint(rgb, al, _m, meta["keys"])
            assert rgb.shape[0] <= CAP_BAND, ls
            band = cc_band(rgb, al, CAP_BAND, (CAP_BAND - rgb.shape[0]) // 2)
            if meta and meta.get("emoji"):
                _p = lib_emoji(meta["emoji"])
                if not _p:
                    sys.exit(f"caption emoji {meta['emoji']} is not in the emoji library {EMOJI_DIR}")
                _im = Image.open(_p).convert("RGBA")
                _fw, _fh = _RR.contain(_im.width, _im.height, OW, OH)
                _ew, _eh = max(1, int(round(_fw * CAP_EMO_SCALE))), max(1, int(round(_fh * CAP_EMO_SCALE)))
                _top = (CAP_BAND - rgb.shape[0]) // 2 + _L["line_y"][0]          # the first line's top in the band
                _y0 = _top - CAP_EMO_GAP - _eh
                assert _y0 >= 0, "CAP_BAND too small for the caption emoji"
                _x0 = (OW - _ew) // 2
                _a = np.asarray(_im.resize((_ew, _eh), Image.LANCZOS), np.float32)
                _ea = _a[..., 3:] / 255
                band[0][_y0:_y0 + _eh, _x0:_x0 + _ew] = _a[..., 2::-1] * _ea + band[0][_y0:_y0 + _eh, _x0:_x0 + _ew] * (1 - _ea)
                band[1][_y0:_y0 + _eh, _x0:_x0 + _ew] = np.maximum(band[1][_y0:_y0 + _eh, _x0:_x0 + _ew], _ea)
                _cy = OH * LOOK.get("caption_y", .78) - CAP_BAND / 2 + _y0 + _eh / 2   # canvas centre of the emoji
                meta["png"], meta["ey"] = _p, (.5 - _cy / OH) * 2
            return band
        if not CAP_BOX:
            lh = 74
            txt = Image.new("RGBA", (OW, CAP_BAND), (0, 0, 0, 0)); d = ImageDraw.Draw(txt)
            sh = Image.new("L", (OW, CAP_BAND), 0); ds = ImageDraw.Draw(sh)
            y0 = (CAP_BAND - lh * len(ls)) // 2
            for k, l in enumerate(ls):
                wd = d.textlength(l, font=FC)
                assert wd <= 1000, l
                xy = ((OW - wd) / 2, y0 + k * lh)
                ds.text((xy[0] + 3, xy[1] + 4), l, font=FC, fill=235)
                d.text(xy, l, font=FC, fill=(255, 255, 255, 255))
            band = Image.new("RGBA", (OW, CAP_BAND), (0, 0, 0, 0)); band.putalpha(sh.filter(ImageFilter.GaussianBlur(4)))
            band.alpha_composite(txt)
            a = np.asarray(band, np.float32)
            return a[..., 2::-1].copy(), a[..., 3:] / 255
        im = boxes(ls, FC, (0, 0, 0, 255), (255, 255, 255, 255), 74, 22, 8, 14)
        band = Image.new("RGBA", (OW, CAP_BAND), (0, 0, 0, 0))
        y0 = (CAP_BAND - im.height) // 2
        sh = Image.new("RGBA", (OW, CAP_BAND), (0, 0, 0, 0))   # soft shadow, so the white box reads over white pages (CR-066)
        a_ = Image.new("L", (OW, CAP_BAND), 0); a_.paste(im.split()[3].point(lambda v: int(v * .45)), (0, y0 + 2))
        sh.putalpha(a_.filter(ImageFilter.GaussianBlur(7)))
        band.alpha_composite(sh)
        band.alpha_composite(im, (0, y0))
        a = np.asarray(band, np.float32)
        return a[..., 2::-1].copy(), a[..., 3:] / 255

    # iOS emoji as PNG images, never the Windows emoji font (A2.12); spaces hold the emoji's place (C-80 review).
    # 2026-11-20 (CR-019 v1's 64 px Downloads files looked soft): every hook emoji comes from the library's sharp 160 px
    # iOS PNGs, found by codepoint (EMOJI\<name>_<codepoints>.png, FE0F ignored). job.json "emoji" says which characters
    # are emoji; a path given there is not used. An emoji the library lacks stops the build: no Downloads file, ever.
    EMOJI_DIR = os.path.normpath(path_of("LIB:09 POP-UPS & GRAPHICS/EMOJI"))

    def _cps(s):
        return "-".join(p for p in s.lower().split("-") if p and p != "fe0f")

    def lib_emoji(e):
        want = _cps("-".join(f"{ord(c):x}" for c in e))
        files = sorted(os.listdir(EMOJI_DIR)) if os.path.isdir(EMOJI_DIR) else []
        hit = next((f for f in files if f.lower().endswith(".png") and "_" in f
                    and _cps(os.path.splitext(f)[0].rsplit("_", 1)[1]) == want), None)
        return os.path.join(EMOJI_DIR, hit) if hit else None

    def lib_emoji_multi(e):
        """CR-052 (2026-11-23, brief: "HELP US CLEAR THIS" + 2 emoji): an emoji string the library has as one file, else
        split into library emoji (longest codepoint run first) and set side by side in one PNG in _analysis, so the hook
        keeps one emoji picture over its spaces. Returns (path, count) or (None, 0)."""
        p = lib_emoji(e)
        if p:
            return p, 1
        files = sorted(os.listdir(EMOJI_DIR)) if os.path.isdir(EMOJI_DIR) else []
        byc = {_cps(os.path.splitext(f)[0].rsplit("_", 1)[1]): f for f in files if f.lower().endswith(".png") and "_" in f}
        cps = [f"{ord(c):x}" for c in e if f"{ord(c):x}" != "fe0f"]
        parts, i = [], 0
        while i < len(cps):
            j = next((j for j in range(len(cps), i, -1) if "-".join(cps[i:j]) in byc), None)
            if j is None:
                return None, 0
            parts.append(os.path.join(EMOJI_DIR, byc["-".join(cps[i:j])]))
            i = j
        ims = [Image.open(q).convert("RGBA") for q in parts]
        h = max(im.height for im in ims)
        gap = int(round(h * .1))
        out = Image.new("RGBA", (sum(im.width for im in ims) + gap * (len(ims) - 1), h), (0, 0, 0, 0))
        x = 0
        for im in ims:
            out.paste(im, (x, (h - im.height) // 2))
            x += im.width + gap
        q = os.path.join(AN, "emoji_" + "-".join(cps) + ".png")
        # CR-051 (2026-11-23): the 4 parallel render workers each rebuilt this file at once and one read it half-written
        # (PIL UnidentifiedImageError, a body chunk failed); a valid file already there is reused, else a private temp
        # file is swapped in (Windows refuses the swap while another worker reads it: then that worker's copy stands)
        def _ok(path):
            try:
                with Image.open(path) as _im:
                    return _im.size == out.size
            except Exception:
                return False
        if not _ok(q):
            _tmp = f"{q}.{os.getpid()}.tmp"
            out.save(_tmp, format="PNG")
            for _try in range(20):
                try:
                    os.replace(_tmp, q)
                    break
                except PermissionError:
                    if _ok(q):
                        os.remove(_tmp)
                        break
                    time.sleep(0.1)
        return q, len(ims)

    EMOJI, EMOJI_N = {}, {}
    for _e in SPEC.get("emoji", {}):
        if not any(_e in _t for _t in HOOKS.values()):
            continue
        _p, EMOJI_N[_e] = lib_emoji_multi(_e)
        if not _p:
            sys.exit(f"hook emoji {_e} ({' '.join(f'U+{ord(c):04X}' for c in _e)}) is not in the emoji library {EMOJI_DIR}"
                     + ("" if os.path.isdir(EMOJI_DIR) else " (the folder isn't there: is the library drive connected, and is library_dir in ~\\manly-config.json right?)")
                     + ": add its 160 px iOS PNG there as <name>_<codepoints>.png, then build again")
        EMOJI[_e] = _p

    def _emo(text):
        return next(((e, p) for e, p in EMOJI.items() if e in text and os.path.isfile(p)), (None, None))

    # CR-111 r1: an emoji typed before a line's first word ("🚫 Don't gift this...", the brief's hook captions) gets
    # look.emoji_lead_spaces spaces (default 5) in CapCut's text; one after the last word keeps the 5 trailing spaces.
    EMOJI_LEAD = " " * int(LOOK.get("emoji_lead_spaces", 5))

    def _room(text):
        e = _emo(text)[0]
        if not e:
            return text
        if (" " + e) in text:
            return text.replace(" " + e, "     " * EMOJI_N.get(e, 1))   # CR-052: 5 spaces per emoji (a pair: 10)
        return text.replace(e + " ", EMOJI_LEAD)

    def _capcut_emoji(h, text, png):
        """A hook emoji for the CapCut build: (png, scale, (x, y)) inside its line's red box, equal gaps after the last
        word and before the box edge, centred on the line. Measured on the hook text CapCut will get (capcut_lib's own
        HOOK_STYLE preset at HOOK_TY, as build_capcut_seg.py makes it) with peeak.'s text layout: the same maths as
        quick_fix.py --emoji-fit (quick_fix.emoji_place). Until 2026-11-20 this used the MP4's layout (72 px lines, its
        own font), which put CR-019 v1's emoji outside the box."""
        import copy as _copy
        _cp = os.path.expanduser(r"~\.claude\skills\manly-ad-standards\scripts\capcut_preset")
        for _q in (os.path.dirname(_cp), _cp):
            if _q not in sys.path:
                sys.path.insert(0, _q)
        import capcut_lib as _CL
        import quick_fix as _QF
        tp = _CL.TP["texts"][HOOK_STYLE]
        m = _copy.deepcopy(tp["material"])
        c = json.loads(m["content"])
        st = c["styles"][0]
        st["range"] = [0, len(text)]
        if CC_HOOK_SIZE:   # CR-111 r1: the hook text's CapCut size (look.cc_hook_size), as the build writes it
            st["size"] = CC_HOOK_SIZE
            m["font_size"] = CC_HOOK_SIZE
        c["styles"], c["text"] = [st], text
        m["content"] = json.dumps(c, ensure_ascii=False)
        s = _copy.deepcopy(tp["segment"])
        s["clip"]["transform"]["y"] = HOOK_TY_AT.get(h, HOOK_TY)
        s["common_keyframes"] = []
        scale = float(LOOK.get("emoji_scale", _QF.EMOJI_SCALE))   # default: the low end of hook.emoji_scale_pct
        _pw, _ph = Image.open(png).size
        if _pw > 1.2 * _ph:   # CR-052: a side-by-side emoji pair is fitted to the canvas width, so each emoji keeps its size
            scale *= _pw / _ph
        try:
            pl = _QF.emoji_place(s, m, png, scale, OW, OH)
        except _QF.Stop as e:
            sys.exit(f"{h}: the emoji can't go in the hook box: {e}")
        print(f"{h}: emoji {os.path.basename(png)} in CapCut at scale {scale:g}, x {pl['x']:.6f}, y {pl['y']:.6f} "
              f"(gaps {pl['gap_px']:.1f} px each side, line {pl['line'] + 1})", flush=True)
        return png, scale, (pl["x"], pl["y"])

    def hook_img(text):
        lines = text.split("\n")
        e, png = _emo(text)
        shown = [l.replace(" " + e, "     ") for l in lines] if e else lines
        im = boxes(shown, FH, (255, 255, 255, 255), HOOK_BG, 72, 22, 10, 14)
        if e:
            k = next(i for i, l in enumerate(lines) if e in l)
            d = ImageDraw.Draw(Image.new("L", (10, 10)))
            x0 = (OW - d.textlength(shown[k], font=FH)) / 2 + d.textlength(shown[k].rstrip() + " ", font=FH)
            em = Image.open(png).convert("RGBA").resize((58, 58), Image.LANCZOS)
            im.alpha_composite(em, (int(x0), 10 + k * 72 + 7))
        a = np.asarray(im, np.float32)
        return a[..., 2::-1].copy(), a[..., 3:] / 255, im.height

    HOOK_BURN_Y = HOOK_Y
    HOOK_TY_AT, HOOK_BURN_Y_AT = {}, {}
    if CC_TEXT and HOOKS:   # CapCut's own hook picture; look.hook_y = the top of its first box
        _hl = {k: cc_img(cc_mat(HOOK_STYLE, _room(v), CC_HOOK_SIZE)) for k, v in HOOKS.items()}
        # CR-111 r1: look.hook_y_at {"H2": px} puts one hook's box at its own height (a take whose face fills the top of
        # the frame); every hook then gets its own CapCut y (HOOK_TY_AT, read by build_capcut_seg.py). Without it, one
        # height for all, and the hooks must have the same number of lines, as before.
        _HY = {k: int(v) for k, v in LOOK.get("hook_y_at", {}).items()}
        if not _HY and len({v[2]["img_h"] for v in _hl.values()}) > 1:   # build_capcut_seg gives every hook one HOOK_TY
            sys.exit("look.capcut_text: the hooks have different line counts; give every hook the same number of lines")
        for _k, (_r, _a, _Lk) in _hl.items():
            _cyk = _HY.get(_k, HOOK_Y) + _Lk["img_h"] / 2 - (_Lk["boxes"][0][1] if _Lk["boxes"] else 0)
            HOOK_TY_AT[_k] = (.5 - _cyk / OH) * 2
            HOOK_BURN_Y_AT[_k] = int(round(_cyk - _Lk["img_h"] / 2))
            if min(_HY.get(_k, HOOK_Y), 10 ** 9) < 285:
                sys.exit(f"look.hook_y_at {_k} puts the hook above the 4:5 safe line (285 px). Use 285 or more.")
        _L0 = next(iter(_hl.values()))[2]
        _k0 = next(iter(_hl))
        HOOK_TY, HOOK_BURN_Y = HOOK_TY_AT[_k0], HOOK_BURN_Y_AT[_k0]
        if not _HY:
            HOOK_TY_AT = {}   # one height for every hook: build_capcut_seg uses HOOK_TY, as before
        hooks = {k: (*cc_band(rgb, al, L["img_h"], 0), L["img_h"]) for k, (rgb, al, L) in _hl.items()}
    else:
        hooks = {k: hook_img(v) for k, v in HOOKS.items()}
        HOOK_TY = (.5 - (HOOK_Y + next(iter(hooks.values()))[2] / 2) / OH) * 2 if hooks else .62
    _hby = lambda h: HOOK_BURN_Y_AT.get(h, HOOK_BURN_Y)   # where each hook's picture is burned in the MP4s
    HOOKS_CAPCUT, HOOK_EMOJI = {}, {}
    for _h, _t in HOOKS.items():
        _e, _p = _emo(_t)
        HOOKS_CAPCUT[_h] = _room(_t)
        if _e:   # placed over the spaces, inside the line's red box, with CapCut's own text layout (_capcut_emoji)
            HOOK_EMOJI[_h] = _capcut_emoji(_h, HOOKS_CAPCUT[_h], _p)
            if CC_TEXT and MODE != "check":   # the MP4 shows the emoji where CapCut puts it (centre, scale x the fitted size)
                _png, _sc, (_ex, _ey) = HOOK_EMOJI[_h]
                _im = Image.open(_png).convert("RGBA")
                _fw, _fh = _RR.contain(_im.width, _im.height, OW, OH)
                _ew, _eh = max(1, int(round(_fw * _sc))), max(1, int(round(_fh * _sc)))
                _a = np.asarray(_im.resize((_ew, _eh), Image.LANCZOS), np.float32)
                _rgb, _al, _hh = hooks[_h]
                _x0 = int(round(OW / 2 + _ex * OW / 2 - _ew / 2))
                _y0 = int(round(OH / 2 - _ey * OH / 2 - _eh / 2)) - _hby(_h)
                _ea = _a[..., 3:] / 255
                _rgb[_y0:_y0 + _eh, _x0:_x0 + _ew] = _a[..., 2::-1] * _ea + _rgb[_y0:_y0 + _eh, _x0:_x0 + _ew] * (1 - _ea)
                _al[_y0:_y0 + _eh, _x0:_x0 + _ew] = np.maximum(_al[_y0:_y0 + _eh, _x0:_x0 + _ew], _ea)

    # CR-111 (2026-11-21): an offer card the brief keeps on screen from the first frame to the end (editor note: "Keep the
    # offer card 'UP TO 61% OFF + FREE GIFTS' in the top third from the first frame to the end"). job.json "offer_card":
    # {"text", "top" (px, the top of its box; refused above framing.safe_y_px's top line), "style" (a capcut_lib text preset,
    # default hook_redbox), "size" (CapCut font size, default the preset's)}. CapCut gets one text item per video part (each
    # hook, the body) on its own OFFER CARD track (tools\qc_project.py leaves that track out of its "text on screen" test,
    # so the card can't hide a missing caption); the MP4s burn the same picture, drawn by peeak.'s CapCut text renderer.
    OVERLAYS_CAPCUT, BURN, BURN_Y = [], dict(hooks), HOOK_BURN_Y
    OFFER = SPEC.get("offer_card")
    if OFFER:
        _ost = OFFER.get("style", "hook_redbox")
        # CR-111 r1: "mat" = text-material fields over the preset's (a strategist CR-103: background width and height 30% ->
        # {"background_width": 0.3, "background_height": 0.3}), drawn here and written by build_capcut_seg.py
        _omat = cc_mat(_ost, OFFER["text"], OFFER.get("size"))
        _omat.update(OFFER.get("mat") or {})
        orgb, oal, OL = cc_img(_omat)
        OFFER_TOP = int(OFFER.get("top", 288))
        if OFFER_TOP < 285:
            sys.exit(f"offer_card.top {OFFER_TOP} puts the card above the 4:5 safe line (285 px). Use 285 or more.")
        _ocy = OFFER_TOP + OL["img_h"] / 2 - (OL["boxes"][0][1] if OL["boxes"] else 0)
        OFFER_TY = (.5 - _ocy / OH) * 2
        _oy0 = int(round(_ocy - OL["img_h"] / 2))
        # CR-105 (2026-11-22): optional, defaults unchanged. "from" = a time reference: the card shows from there to the end of
        # the body only (brief: "keep 'UP TO 61% OFF + FREE GIFTS' in one corner from 'And guess what' to the end"); "edge" =
        # "l" or "r" puts the card's box against that side, "margin" px from the frame edge (default 40); "lines" = [{"text",
        # "a", "e"}] timed lines under the card, one at a time (brief: "the other lines sit under it"), same edge, style
        # "line_style" (default caption_whitebox) at "line_size", "gap" px under the card, on their own OFFER LINES track.
        _OFROM = F(OFFER["from"]) if OFFER.get("from") else None
        _oedge, _omarg = OFFER.get("edge"), int(OFFER.get("margin", 40))

        def _edge_x(L_):
            """CapCut x of a text item whose widest box sits _omarg px from the chosen edge (0 = centred)."""
            if _oedge not in ("l", "r") or not L_["boxes"]:
                return 0.0
            bx0 = min(b[0] for b in L_["boxes"]); bx1 = max(b[2] for b in L_["boxes"])
            if _oedge == "r":
                cx = OW - _omarg - (bx1 - L_["img_w"] / 2)
            else:
                cx = _omarg + (L_["img_w"] / 2 - bx0)
            return (cx / OW - .5) * 2
        OFFER_TX = _edge_x(OL)
        _spans = [(_OFROM, N)] if _OFROM is not None else list(HOOK_RANGE.values()) + [(BODY_F, N)]
        for _f0, _f1 in _spans:
            OVERLAYS_CAPCUT.append({"a": _f0 / FPS, "b": _f1 / FPS, "text": OFFER["text"], "style": _ost, "x": OFFER_TX, "y": OFFER_TY,
                                    "track": "OFFER CARD", **({"size": OFFER["size"]} if OFFER.get("size") else {}),
                                    **({"mat": OFFER["mat"]} if OFFER.get("mat") else {})})
        OFFER_LINES = []
        if OFFER.get("lines"):
            _lst, _lsz = OFFER.get("line_style", "caption_whitebox"), OFFER.get("line_size")
            _ltop = _oy0 + OL["img_h"] + int(OFFER.get("gap", 16))
            for _ln in OFFER["lines"]:
                _lm = cc_mat(_lst, _ln["text"], _lsz)
                _lm.update(OFFER.get("line_mat") or {})
                _lr, _la, _LL = cc_img(_lm)
                _lcy = _ltop + _LL["img_h"] / 2
                _lx = _edge_x(_LL)
                _la0, _le0 = F(_ln["a"]), F(_ln["e"])
                OFFER_LINES.append((_la0, _le0, _lr, _la, _ltop, _lx))
                OVERLAYS_CAPCUT.append({"a": _la0 / FPS, "b": _le0 / FPS, "text": _ln["text"], "style": _lst, "x": _lx,
                                        "y": (.5 - _lcy / OH) * 2, "track": "OFFER LINES", **({"size": _lsz} if _lsz else {}),
                                        **({"mat": OFFER["line_mat"]} if OFFER.get("line_mat") else {})})
                print(f"offer line {_ln['text']!r}: f{_la0}-{_le0}, CapCut x {_lx:.4f}, top {_ltop} px, {_LL['img_w']}x{_LL['img_h']}", flush=True)
        print(f"offer card: CapCut y {OFFER_TY:.6f}, box {OL['boxes'][0] if OL['boxes'] else None} in a {OL['img_w']}x{OL['img_h']} picture, "
              f"top {OFFER_TOP} px", flush=True)
        for _h in hooks:
            if _oy0 + OL["img_h"] > _hby(_h) + (_L0["boxes"][0][1] if CC_TEXT and _L0["boxes"] else 0) and _hby(_h) > _oy0:
                print(f"WARNING: {_h}: the offer card's picture runs into the hook box: raise look.hook_y", flush=True)
        if _OFROM is not None:   # CR-105: the hooks keep their hook picture; the body gets a timed band (card, card + line)
            _lbot = max([_oy0 + OL["img_h"]] + [t_ + r_.shape[0] for _, _, r_, _, t_, _ in OFFER_LINES])
            _bh = _lbot - _oy0

            def _place(rgb, al, top, x_):
                br, ba = np.zeros((_bh, OW, 3), np.float32), np.zeros((_bh, OW, 1), np.float32)
                h, w = rgb.shape[:2]
                x0 = int(round(OW / 2 * (1 + x_) - w / 2)); y0 = top - _oy0
                c0, c1 = max(0, x0), min(OW, x0 + w)
                br[y0:y0 + h, c0:c1] = rgb[:, c0 - x0:c1 - x0]; ba[y0:y0 + h, c0:c1] = al[:, c0 - x0:c1 - x0]
                return br, ba
            _cb = _place(orgb, oal, _oy0, OFFER_TX)
            cuts = sorted({_OFROM, N} | {v for a_, e_, *_ in OFFER_LINES for v in (a_, e_)})
            TIMED_BODY = []
            for a_, e_ in zip(cuts, cuts[1:]):
                r_, al_ = _cb[0].copy(), _cb[1].copy()
                for la, le, lr, lal, lt, lx in OFFER_LINES:
                    if la <= a_ < le:
                        pr, pa = _place(lr, lal, lt, lx)
                        r_ = pr * pa + r_ * (1 - pa); al_ = np.maximum(al_, pa)
                TIMED_BODY.append((a_, e_, r_, al_))
            TIMED_Y = _oy0
            BURN, BURN_Y = dict(hooks), HOOK_BURN_Y
        if _OFROM is None:
            # every video's top layer: the card, and under it the hook picture in the hooks
            _bot = max([_oy0 + OL["img_h"]] + [_hby(_h) + v[2] for _h, v in hooks.items()])
            BURN_Y = _oy0
            _card = cc_band(orgb, oal, _bot - _oy0, 0)
            BURN = {"body": (*_card, _bot - _oy0)}
            for _h, (_rgb, _al, _hh) in hooks.items():
                r_, a_ = _card[0].copy(), _card[1].copy()
                _y = _hby(_h) - _oy0
                r_[_y:_y + _hh] = _rgb * _al + r_[_y:_y + _hh] * (1 - _al)
                a_[_y:_y + _hh] = np.maximum(a_[_y:_y + _hh], _al)
                BURN[_h] = (r_, a_, _bot - _oy0)
    # CR-055 (2026-11-26, brief: "build a numbered list on the left of the screen, one line per item as he names it";
    # "Captions: STOCK IS LIMITED / 60-DAY GUARANTEE / FREE SHIPPING"): optional job.json "texts", timed text items in
    # CapCut, each on its own track: {"text", "a", "e" (time references), "style" (capcut_lib preset, default
    # caption_whitebox), "size" (CapCut font size), "top" (px, the top of its first box; refused outside
    # framing.safe_y_px), "edge" ("l" / "r": the widest box "margin" px from that side, default 40; none = centred),
    # "track" (default OVERLAY TEXT)}. CapCut and peeak.'s previews only: not burned into the MP4 test renders.
    if SPEC.get("texts"):
        if not CC_TEXT:
            sys.exit("job.json texts need look.capcut_text true")
        for _it in SPEC["texts"]:
            _st = _it.get("style", "caption_whitebox")
            _tm = cc_mat(_st, _it["text"], _it.get("size"))
            _TL = _RR.text_layout(_tm, OW, OH)
            # CR-105 (2026-12-14): a preset with no background box (caption_system9) has no boxes; its picture is the text,
            # so "edge" places the picture's own edge (left-aligned post lines) instead of being ignored
            _bx = _TL["boxes"] or [(0, 0, _TL["img_w"], _TL["img_h"])]
            _by0 = _bx[0][1] if _bx else 0
            _by1 = max(b[3] for b in _bx) if _bx else _TL["img_h"]
            _top = int(_it["top"])
            if _top < 285 or _top + (_by1 - _by0) > 1635:
                sys.exit(f"texts {_it['text']!r}: top {_top} puts it outside the 4:5 lines (285-1635 px)")
            _tcy = _top + _TL["img_h"] / 2 - _by0
            _tx = 0.0
            if _it.get("edge") in ("l", "r") and _bx:
                _mg = int(_it.get("margin", 40))
                _b0, _b1 = min(b[0] for b in _bx), max(b[2] for b in _bx)
                _tcx = _mg + (_TL["img_w"] / 2 - _b0) if _it["edge"] == "l" else OW - _mg - (_b1 - _TL["img_w"] / 2)
                _tx = (_tcx / OW - .5) * 2
            OVERLAYS_CAPCUT.append({"a": F(_it["a"]) / FPS, "b": F(_it["e"]) / FPS, "text": _it["text"], "style": _st, "x": _tx,
                                    "y": (.5 - _tcy / OH) * 2, "track": _it.get("track", "OVERLAY TEXT"),
                                    **({"size": _it["size"]} if _it.get("size") else {})})
            print(f"text {_it['text']!r}: f{F(_it['a'])}-{F(_it['e'])}, CapCut x {_tx:.4f} y {(.5 - _tcy / OH) * 2:.4f}, "
                  f"box {_TL['img_w']}x{_TL['img_h']} top {_top}", flush=True)
elif STYLE == "pills":   # CR-061 (2026-11-18): kitchen side-by-side look from the INSPO. White bold subtitles with a black
    # drop shadow for spoken lines, black-on-white rounded pills placed beside the products (job.json "overlays"), all
    # composed into full-frame layers, one per stretch where nothing changes (the CR-071 method), burned in one overlay.
    _apps = os.path.expandvars(r"%LOCALAPPDATA%\CapCut\Apps")
    _vers = sorted(os.listdir(_apps), reverse=True) if os.path.isdir(_apps) else []
    FONTB = next((p for p in [_apps + "\\" + v + r"\Resources\Font\SystemFont\CapCutSansText-Bold.otf" for v in _vers] if os.path.isfile(p)), r"C:\Windows\Fonts\arialbd.ttf")
    FC = ImageFont.truetype(FONTB, LOOK.get("caption_size", 66))
    PILL_FONTS = {"s": ImageFont.truetype(FONTB, LOOK.get("pill_size", 50)), "b": ImageFont.truetype(FONTB, LOOK.get("pill_big", 96))}
    CAP_YC = int(OH * LOOK.get("caption_y", .58))

    def wrap(text, font, maxw=900):
        d = ImageDraw.Draw(Image.new("L", (10, 10)))
        if d.textlength(text, font=font) <= maxw:
            return [text]
        ws = text.split(" ")
        best = None
        for k in range(1, len(ws)):
            a, b = " ".join(ws[:k]), " ".join(ws[k:])
            if ws[k - 1].lower().strip(",.?!") in SMALL:
                continue
            sc = max(d.textlength(a, font=font), d.textlength(b, font=font))
            if best is None or sc < best[0]:
                best = (sc, [a, b])
        return best[1]

    CAPS = [(a, b, sum((wrap(l, FC) for l in ls), [])) for a, b, ls in CAPS]

    def text_layer(lines, yc):
        lh = int(FC.size * 1.2)
        im = Image.new("RGBA", (OW, OH), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        sh = Image.new("L", (OW, OH), 0); ds = ImageDraw.Draw(sh)
        y0 = yc - lh * len(lines) // 2
        for i, l in enumerate(lines):
            wd = d.textlength(l, font=FC)
            assert wd <= 1000, l
            xy = ((OW - wd) / 2, y0 + i * lh)
            ds.text((xy[0] + 3, xy[1] + 4), l, font=FC, fill=235)
            d.text(xy, l, font=FC, fill=(255, 255, 255, 255))
        out = Image.new("RGBA", (OW, OH), (0, 0, 0, 0)); out.putalpha(sh.filter(ImageFilter.GaussianBlur(4)))
        out.alpha_composite(im)
        return out

    def pill_box(text, size, x, y, align):
        font = PILL_FONTS[size]
        d = ImageDraw.Draw(Image.new("L", (10, 10)))
        wd = d.textlength(text, font=font); asc, desc = font.getmetrics()
        px, py = int(font.size * .42), int(font.size * .2)
        w_, h_ = wd + 2 * px, asc + desc + 2 * py
        x0 = x - w_ / 2 if align == "c" else (x if align == "l" else x - w_)
        return font, px, py, x0, y - h_ / 2, w_, h_

    def pill(text, size, x, y, align):
        font, px, py, x0, y0, w_, h_ = pill_box(text, size, x, y, align)
        assert x0 >= 0 and x0 + w_ <= OW, text
        r = h_ * .3
        sh = Image.new("L", (OW, OH), 0)   # soft shadow, so a white pill reads over the white counter
        ImageDraw.Draw(sh).rounded_rectangle((x0, y0 + 4, x0 + w_, y0 + h_ + 4), r, fill=120)
        out = Image.new("RGBA", (OW, OH), (0, 0, 0, 0)); out.putalpha(sh.filter(ImageFilter.GaussianBlur(7)))
        im = Image.new("RGBA", (OW, OH), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.rounded_rectangle((x0, y0, x0 + w_, y0 + h_), r, fill=(255, 255, 255, 255))
        d.text((x0 + px, y0 + py), text, font=font, fill=(0, 0, 0, 255))
        out.alpha_composite(im)
        return out

    # Pill times snap to whole frames like the captions (R-CAPCUT-02). CR-061 remake (2026-11-19): unsnapped ends made the
    # last layer before them (frame-bounded) fail the "inside the pill" test, so the whole price stack vanished 1.4 s early.
    _fr = lambda v: round(v * FPS) / FPS
    OVL = [{"text": o["text"], "a": _fr(T(o["a"])), "b": _fr(T(o["e"])), "x": o["x"], "y": o["y"], "align": o.get("align", "c"),
            "size": o.get("size", "s")} for o in SPEC.get("overlays", [])]

    # look.caption_y_ranges: [{"a": ref, "e": ref, "y": fraction}] moves the captions that start inside a range (a lean-in
    # that brings her face down to the usual caption height); CapCut gets the same height through CAP_TY_AT
    YR = [(T(r["a"]), T(r["e"]), r["y"]) for r in LOOK.get("caption_y_ranges", [])]
    cap_y_at = lambda t: next((y for a, b, y in YR if a - 1e-3 <= t < b), LOOK.get("caption_y", .58))
    CAP_TY_AT = lambda t: (.5 - cap_y_at(t)) * 2

    def layers_at(t0, t1):
        out = Image.new("RGBA", (OW, OH), (0, 0, 0, 0))
        for o in OVL:
            if o["a"] <= t0 and t1 <= o["b"] + 1e-6:
                out.alpha_composite(pill(o["text"], o["size"], o["x"], o["y"], o["align"]))
        for a, b, l in CAPS:
            if a <= t0 and t1 <= b + 1e-6:
                out.alpha_composite(text_layer(l, int(OH * cap_y_at(a))))
        return out

    def build_layers():
        cuts = sorted({round(v * FPS) for a, b, l in CAPS for v in (a, b)} | {round(v * FPS) for o in OVL for v in (o["a"], o["b"])} | {0, N})
        res = []
        for f0, f1 in zip(cuts, cuts[1:]):
            if f1 <= f0:
                continue
            a = np.asarray(layers_at(f0 / FPS + 1e-4, f1 / FPS - 1e-4), np.float32)
            if a[..., 3].max() == 0:
                continue
            res.append((f0, f1, a[..., 2::-1].copy(), a[..., 3:] / 255))
        return res

    hooks = {}
    HOOKS = {}
    CAP_STYLE, CAP_TY = "caption_system9", (.5 - LOOK.get("caption_y", .58)) * 2   # CapCut: white text, black outline
    CX = lambda px: (px / OW - .5) * 2
    CY = lambda py: (.5 - py / OH) * 2
    # CR-061 QC (2026-11-19): the CapCut presets gave regular, outlined captions and regular pills; the brief and INSPO want
    # large white bold subtitles with a black drop shadow and bold pills (tools\capcut_text_look.py, applied by build_capcut_seg)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import capcut_text_look as _CTL
    # User, CR-061 (2026-11-19): captions stay on the preset look (regular, outlined); they only wanted to see the bold +
    # drop-shadow version. A job can still opt in with look "capcut_caption_look": "bold_shadow". Pills stay bold.
    CAPCUT_LOOK = {"OVERLAY TEXT": {"font": _CTL.bold_font()}}
    if LOOK.get("capcut_caption_look") == "bold_shadow":
        CAPCUT_LOOK["CAPTIONS"] = {"font": _CTL.bold_font(), "size": LOOK.get("capcut_caption_size", 10), "stroke": False, "shadow": _CTL.DROP_SHADOW}
    OVERLAYS_CAPCUT = []
    for o in OVL:
        _f, _px, _py, _x0, _y0, _w, _h = pill_box(o["text"], o["size"], o["x"], o["y"], o["align"])
        # CR-061 remake (2026-11-19): big pills ("$58") reached CapCut at the small size; CapCut gets the same size ratio as a clip scale
        _sc = LOOK.get("pill_big", 96) / LOOK.get("pill_size", 50) if o["size"] == "b" else 1.0
        # CR-061 review (2026-11-19): "edge"/"align" let build_capcut_seg put a left/right pill's EDGE on o["x"] in CapCut's own
        # text metrics (tools\pill_edges.py); "x" stays the MP4-measured centre as a fallback
        OVERLAYS_CAPCUT.append({"a": o["a"], "b": o["b"], "text": o["text"], "style": "caption_whitebox", "x": CX(_x0 + _w / 2), "y": CY(o["y"]), "text_scale": _sc,
                                "align": o["align"], "edge": o["x"]})
else:   # classic (C-9x): white text with a soft shadow at 62%, red hook box
    FR = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 64)
    FS = ImageFont.truetype(r"C:\Windows\Fonts\seguisb.ttf", 50)

    def cap_img(lines):
        m = Image.new("L", (OW, 240), 0); d = ImageDraw.Draw(m)
        lh = 76; y = (240 - lh * len(lines)) // 2
        for l in lines:
            wd = d.textlength(l, font=FR)
            assert wd <= 980, l
            d.text(((OW - wd) / 2, y), l, font=FR, fill=255); y += lh
        t = np.asarray(m, np.float32) / 255
        s = np.maximum(np.asarray(m.filter(ImageFilter.GaussianBlur(9)), np.float32) / 255 * 3.2,
                       np.asarray(m.filter(ImageFilter.GaussianBlur(3)), np.float32) / 255 * 2.4).clip(0, .92)
        a = t + s * (1 - t)
        rgb = np.repeat((t / np.maximum(a, 1e-4) * 255)[..., None], 3, 2)
        return rgb.astype(np.float32), a[..., None].astype(np.float32)

    CAP_Y = int(OH * LOOK.get("caption_y", .62)) - 120

    def hook_img(text):
        """Lines break where the text has a newline, so no word is left alone on a line."""
        lines = text.split("\n")
        d = ImageDraw.Draw(Image.new("L", (10, 10)))
        assert all(d.textlength(l, font=FS) <= 960 for l in lines), text
        lh = 64; pad = 22
        hw = int(max(d.textlength(l, font=FS) for l in lines)) + pad * 2 + 16
        hh = lh * len(lines) + pad * 2
        im = Image.new("RGBA", (OW, hh), (0, 0, 0, 0)); dr = ImageDraw.Draw(im)
        x0 = (OW - hw) // 2
        dr.rounded_rectangle((x0, 0, x0 + hw, hh - 1), 26, fill=(222, 32, 38, 255))
        y = pad - 8
        for l in lines:
            dr.text(((OW - d.textlength(l, font=FS)) / 2, y), l, font=FS, fill=(255, 255, 255, 255)); y += lh
        a = np.asarray(im, np.float32)
        return a[..., 2::-1].copy(), a[..., 3:] / 255, hh

    hooks = {k: hook_img(v) for k, v in HOOKS.items()}

if STYLE == "pills":   # full-frame layers (captions + pills), burned at y 0
    caps, CAP_Y = (build_layers() if MODE in ("all", "body", "captions") else []), 0   # workers and the CapCut builder skip it
else:
    caps = [(round(a * FPS), round(b * FPS), *(cap_img(l, CAP_META[i]) if CAP_META else cap_img(l))) for i, (a, b, l) in enumerate(CAPS)]
    # CR-052 (2026-11-23): each caption emoji goes to CapCut once per run of the same caption split at clip cuts (so it
    # doesn't pop again at a cut), never across a hook's end or the body start; CAP_CONT[i] marks a caption that continues
    # the one before it (same words, touching), which build_capcut_seg.py doesn't pop.
    CAP_CONT = [False] * len(CAPS)
    if CAP_META:
        _bounds = {r[1] for r in HOOK_RANGE.values()} | {BODY_F}
        for i in range(1, len(CAPS)):
            fa = round(CAPS[i][0] * FPS)
            CAP_CONT[i] = (CAPS[i][2] == CAPS[i - 1][2] and CAP_META[i]["emoji"] == CAP_META[i - 1]["emoji"]
                           and round(CAPS[i - 1][1] * FPS) == fa and fa not in _bounds)
        if "OVERLAYS_CAPCUT" not in globals():
            OVERLAYS_CAPCUT = []
        for i in range(len(CAPS)):
            if CAP_CONT[i] or not CAP_META[i].get("emoji"):
                continue
            j = i
            while j + 1 < len(CAPS) and CAP_CONT[j + 1]:
                j += 1
            OVERLAYS_CAPCUT.append({"a": CAPS[i][0], "b": CAPS[j][1], "png": CAP_META[i]["png"], "scale": CAP_EMO_SCALE,
                                    "pos": (0.0, CAP_META[i]["ey"]), "track": "CAPTION EMOJI", "pop": True})
if "BURN" not in globals():   # the top layer each video's caption pass burns: the hook box (inspo may add an offer card)
    BURN, BURN_Y = hooks, HOOK_Y

# ---- picture ---------------------------------------------------------------------------------------------------
# TRIM ONLY (A2.8, user 2026-11-09): one picture piece per cut segment, from the same source moment as its audio.
# There is no way to put picture from another moment or another take here.
PIECES = [{"n": c["n"], "tl_f": c["tl_f"], "len": c["len"], "src": c["src_in"]} for c in cut]
FRAMING = SPEC["framing"]
if FRAMING["mode"] == "take":   # tripod: one framing per take, read off a gridded frame of each take, set once
    TAKES = FRAMING["takes"]
    for p in PIECES:
        m = re.match(r"H\d+", p["n"])
        key = FRAMING.get("take_of", {}).get(p["n"]) or (m.group(0) if m and m.group(0) in TAKES else ("B" if "B" in TAKES else p["n"]))
        p["fx"], p["fy"] = TAKES[key]
else:   # "track": the median of the eye-line track (tools\track_face.py) over the piece's own source frames
    tr = json.load(open(os.path.join(AN, "track.json")))
    tt = np.array([r["t"] for r in tr]); tfx = np.array([r["fx"] for r in tr]); tfy = np.array([r["fy"] for r in tr])
    for p in PIECES:
        m = (tt >= p["src"]) & (tt < p["src"] + p["len"] / FPS)
        if not m.any():
            m = np.abs(tt - p["src"]) == np.abs(tt - p["src"]).min()
        p["fx"], p["fy"] = float(np.median(tfx[m])), float(np.median(tfy[m]))
EYE_A, EYE_B = FRAMING.get("eye", [.40, 0])   # eye line at EYE_A + EYE_B * (zoom - 1) of the view height

# Zoom per clip group (A2.8): one framing or one slow push per group, varied, never following the face.
SHOTS = [tuple(s) for s in SPEC["shots"]]
zbase = np.ones(N)
for nme, last, z0, z1 in SHOTS:
    a = seg[nme]["tl_f"]; b = end(last)
    zbase[a:b] = np.linspace(z0, z1, b - a)
mult = np.ones(N)
KEYS = []
# Emphasis (A2.8, 4 or fewer per finished video): a hard cut into a still close-up, never an animated snap (C-70 H3).
for pu in SPEC.get("punches", []):
    a, b = F(pu["from"]), F(pu["to"])
    mult[a:b] = pu["amt"]
    KEYS.append({"name": pu["name"], "f": a, "video": pu["video"]})

# B-roll: story first, held still, on the line's first word; audio muted; each clip once per video.
BR = {}
for k, R in SPEC.get("broll", {}).items():
    z = R.get("z", 1.0)
    BR[k] = {"file": path_of(R["file"]), "src": R["src"], "a": F(R["a"]), "e": F(R["e"]),
             "z": tuple(z) if isinstance(z, list) else (z, z), "c": tuple(R.get("c", (.5, .5)))}

# CR-053 (2026-11-26): job.json "music": {"file": path, "gain": CapCut linear volume} lays one music bed on CapCut's MUSIC
# track from each timeline's first frame to its last (build_capcut_seg.py MUSIC_CAPCUT, as render_cr071.py did for CR-071),
# so it runs unbroken from the hook into the body. Not mixed into the MP4 test renders.
if SPEC.get("music"):
    MUSIC_CAPCUT = (path_of(SPEC["music"]["file"]), float(SPEC["music"]["gain"]))

piece_at = np.zeros(N, int)
for i, p in enumerate(PIECES):
    piece_at[p["tl_f"]:p["tl_f"] + p["len"]] = i


def camera(f, src_t=None):
    z = zbase[f] * mult[f]
    wv, hv = SW / z, SH / z
    p = PIECES[piece_at[f]]
    keep = EYE_A + EYE_B * (z - 1)
    cx, cy = p["fx"] * SW, p["fy"] * SH + (.5 - keep) * hv
    return z, min(max(cx, wv / 2), SW - wv / 2), min(max(cy, hv / 2), SH - hv / 2)


def warp(fr, z, cx, cy):
    s = OW / (SW / z)
    M = np.array([[s, 0, -s * (cx - SW / z / 2)], [0, s, -s * (cy - SH / z / 2)]], np.float32)
    return cv2.warpAffine(fr, M, (OW, OH), flags=cv2.INTER_LINEAR)


def reader(path, t, nf, flip=False):  # build_capcut_seg.py runs this file's text up to this function
    return FAST.reader(path, t, nf, SW, SH, FPS, flip)


def render(f0, f1, path):
    """Picture only (A-roll, B-roll). Captions and hook boxes are burned in afterwards by FAST.caption_pass_ff."""
    o = FAST.writer(path, OW, OH, FPS); t0 = time.time(); br = {}
    for pc in PIECES:
        a, b = pc["tl_f"], pc["tl_f"] + pc["len"]
        if b <= f0 or a >= f1:
            continue
        a, b = max(a, f0), min(b, f1)
        covered = all(any(R["a"] <= f < R["e"] for R in BR.values()) for f in range(a, b))
        p = None if covered else reader(MAIN, pc["src"] + (a - pc["tl_f"]) / FPS, b - a, FLIP)
        for f in range(a, b):
            fr = None if p is None else FAST.grab(p, SW, SH)
            if p is not None and fr is None:
                raise SystemExit(f"short read at {pc['n']} frame {f}")
            img = None
            for k, R in BR.items():
                if R["a"] <= f < R["e"]:
                    if k not in br:   # a chunk can start inside an insert: seek to the matching B-roll frame
                        br[k] = reader(R["file"], R["src"] + (f - R["a"]) / FPS, R["e"] - f)
                    g = FAST.grab(br[k], SW, SH)
                    if g is None:
                        raise SystemExit("short b-roll read " + k)
                    z = R["z"][0]
                    wv, hv = SW / z, SH / z
                    img = warp(g, z, min(max(R["c"][0] * SW, wv / 2), SW - wv / 2), min(max(R["c"][1] * SH, hv / 2), SH - hv / 2))
            if img is None:
                img = warp(fr, *camera(f))
            o.stdin.write(np.ascontiguousarray(img).tobytes())
        if p is not None:
            p.stdout.close(); p.wait()
    o.stdin.close(); o.wait()
    print(os.path.basename(path), "frames", f1 - f0, "sec", round(time.time() - t0), flush=True)


def plan_dict():
    return {"N": N, "body_f": BODY_F, "hook_range": HOOK_RANGE, "caps": [{"a": a, "b": b, "lines": l} for a, b, l in CAPS], "caption_punct": bool(LOOK.get("caption_punct")), "hooks": HOOKS,
            "keys": KEYS, "broll": BR, "shots": SHOTS, "pieces": PIECES, **({"overlays": OVL} if STYLE == "pills" else {})}


def report():
    for a, b, l in CAPS:
        flag = "  <- under 0.35 s" if b - a < .35 else ""
        print(f"{a:6.2f}-{b:6.2f} ({b - a:4.2f}) {' / '.join(l)}{flag}")
    for o in (OVL if STYLE == "pills" else []):
        print(f"  pill {o['a']:6.2f}-{o['b']:6.2f} {o['text']!r} at {o['x']},{o['y']} {o['align']}{o['size']}")
    print({k: (v["a"], v["e"], round((v["e"] - v["a"]) / FPS, 2)) for k, v in BR.items()}, [(k["name"], round(k["f"] / FPS, 2)) for k in KEYS], flush=True)
    missing = [v["file"] for v in BR.values() if not os.path.isfile(v["file"])] + ([] if os.path.isfile(MAIN) else [MAIN])
    if missing:
        print("MISSING FILES:", *missing, sep="\n  ")


if MODE == "worker":   # one chunk of the parallel picture pass: render_job.py <job> worker <f0> <f1> <out>
    render(int(sys.argv[3]), int(sys.argv[4]), sys.argv[5])
    sys.exit()
if MODE == "check":
    report()
    if "--plan-out" in sys.argv:
        json.dump(plan_dict(), open(sys.argv[sys.argv.index("--plan-out") + 1], "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    if PINNED:
        print("not pinned (check mode):", PINNED)
    sys.exit()

AW = os.path.join(AN, "cut_audio.wav")
r = subprocess.run(["ffmpeg", "-hide_banner", "-i", AW, "-af", "loudnorm=I=-14:TP=-2:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8")
j = json.loads(re.search(r"\{[^{}]*\}", r.stderr[r.stderr.rfind("Parsed_loudnorm"):], re.S).group(0))
af = (f"loudnorm=I=-14:TP=-2:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:"
      f"measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true:print_format=summary")
if SPEC.get("audio_volume_db"):   # C-92 whisper: a small lift after loudnorm when true peak blocks the target (flag it)
    af += f",volume={SPEC['audio_volume_db']}dB"
    # CR-061 remake (2026-11-19): on a peaky take loudnorm's -2 dBTP ceiling holds every loud syllable, so a plain lift pushed
    # the true peak past loudness.true_peak_dbtp. A lookahead limiter at -2.0 dBFS sample peak (latency compensated, so timing
    # doesn't move; the same alimiter build_capcut_seg.py puts on the CapCut VO clips) keeps it at -1.5 dBTP or lower.
    af += ",alimiter=limit=0.7943:attack=2:release=60:level=0:latency=1"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", AW, "-af", af, "-ar", "44100", "-c:a", "pcm_s16le", os.path.join(ED, "final_audio.wav")], check=True)
print("audio done, input", j["input_i"], flush=True)

json.dump(plan_dict(), open(os.path.join(ED, "plan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
report()
if PINNED:
    json.dump({**FIX, **PINNED}, open(os.path.join(AN, "breaks.json"), "w"), indent=0)
    print("pinned", len(PINNED), "new caption breaks in breaks.json", flush=True)
if MODE == "plan":
    sys.exit()

t0 = time.time()
jobs = {"body": (BODY_F, N), **{h: r for h, r in HOOK_RANGE.items()}}
if MODE == "body":
    jobs = {"body": jobs["body"]}
if MODE != "captions":
    cmds, parts = [], {}
    for k, (f0, f1) in jobs.items():
        chunks = FAST.split(PIECES, f0, f1, 4) if k == "body" else [(f0, f1)]
        parts[k] = [os.path.join(ED, f"clean_{k}_{i}.mp4") for i in range(len(chunks))]
        cmds += [[sys.executable, "-I" if sys.flags.isolated else "-E", "-X", "utf8", os.path.abspath(__file__), JOB, "worker", str(a), str(b), out] for (a, b), out in zip(chunks, parts[k])]
    FAST.run_parallel(cmds, limit=4)
    for k, ps in parts.items():
        FAST.concat(ps, os.path.join(ED, f"clean_{k}.mp4"))
        for q in ps:
            os.remove(q)
for k, (f0, f1) in jobs.items():
    _tb = globals().get("TIMED_BODY") if k == "body" else None   # CR-105: a timed offer card / lines band on the body
    if _tb:
        FAST.caption_pass_ff(os.path.join(ED, f"clean_{k}.mp4"), os.path.join(ED, f"v_{k}.mp4"), f0, f1 - f0, caps, CAP_Y, BURN.get(k), BURN_Y, OW, OH, FPS,
                             timed=_tb, timed_y=TIMED_Y)
    else:
        FAST.caption_pass_ff(os.path.join(ED, f"clean_{k}.mp4"), os.path.join(ED, f"v_{k}.mp4"), f0, f1 - f0, caps, CAP_Y, BURN.get(k), BURN_Y, OW, OH, FPS)
print("RENDER DONE", N / FPS, "in", round(time.time() - t0), "s", flush=True)
