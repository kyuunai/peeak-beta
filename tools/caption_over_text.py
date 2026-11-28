r"""Captions over printed words on a B-roll (BETA 0.05 PR-QC-01, Phase 3 speed, 2026-11-23).

On CR-111's engine round (2026-11-22) a whole QA round went on one thing: the caption "Kakadu plum in it" sat right on
the bottle's printed KAKADU PLUM. This finds that before the reviewers do. For every caption or hook text that overlaps
a B-roll (or photo) in time, it draws the B-roll as CapCut places it (scale, position, flip; review_render.placement),
takes the caption's own box (review_render.text_layout at the segment's scale and position) and looks inside that box
for printed text: chains of 4+ letter-sized MSER regions of the same height on one baseline, the way printed words look.
No model and no download; tilted labels are looked at turned by up to 45 degrees, and even repeats (bristles, fence
slats) are not words. Measured 2026-11-23: label and ingredient-list shots hit, plain B-roll about 1 caption box in 170. WARN only: the strategist or the editor rules on each; PASS/FAIL and the
gate's fingerprint never depend on it.

    findings(job, proj) -> [{"check": "caption-over-text", "timeline", "t", "msg", "fix"}]
    caption_over_text.py "<job folder>" "<project name or folder>"     prints the findings
"""
import json, os, re, shutil, subprocess, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "PEEAK"))
DRAFTS = os.path.expandvars(r"%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft")
PHOTO = (".png", ".jpg", ".jpeg", ".webp")
def is_text(n, best):
    """3+ lines with one of 5+ letters, 2+ lines with one of 6+, or one line of 8+ (52 library clips + 347 caption-sized
    boxes of plain B-roll, 2026-11-23: labels hit, foliage and grids about 1 box in 170)."""
    return (n >= 3 and best >= 5) or (n >= 2 and best >= 6) or best >= 8
WIDTH_CV_MIN = 0.18                              # a chain whose shapes AND gaps are this even is a pattern, not words
SAMPLES = 3                                     # frames looked at per caption / B-roll overlap
_FRAMES = {}
VERSION = 1                                      # bump when text_lines changes: cached scores of older versions are ignored
CACHE = os.path.expandvars(r"%LOCALAPPDATA%\manly_captext\scores.json")


def _cache_load():
    try:
        return json.load(open(CACHE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _cache_save(c):
    try:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        tmp = CACHE + ".tmp"
        json.dump(c, open(tmp, "w", encoding="utf-8"))
        os.replace(tmp, CACHE)
    except OSError:
        pass


def _ff():
    import glob
    return shutil.which("ffmpeg") or next(iter(glob.glob(os.path.expandvars(
        r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_*\*\bin\ffmpeg.exe"))), None)


def _real(proj, p):
    m = re.match(r"^##_draftpath_placeholder_[^#]*_##[\\/]?(.*)$", p or "")
    return os.path.join(proj, m.group(1)) if m else (p or "")


def src_frame(path, t):
    """The B-roll's own frame at source time t (s), BGR, full size; cached per (file, 0.1 s)."""
    import cv2
    key = (path, round(t, 1))
    if key in _FRAMES:
        return _FRAMES[key]
    if path.lower().endswith(PHOTO):
        img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
    else:
        ff = _ff()
        img = None
        if ff:
            r = subprocess.run([ff, "-v", "error", "-ss", f"{max(t, 0):.3f}", "-i", path, "-frames:v", "1",
                                "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, creationflags=0x08000000)
            if r.stdout:
                img = cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_COLOR)
    _FRAMES[key] = img
    return img


ANGLES = (0, -30, 30, -15, 15, -45, 45)         # labels on a held or lying bottle are tilted (CR-111's P1323: about 30 deg)


def text_lines(gray):
    """(lines, longest) at the angle that finds the most: _lines_level() on the crop turned by each of ANGLES."""
    import cv2
    if gray is None or gray.size == 0 or min(gray.shape) < 12:
        return 0, 0
    best = (0, 0)
    h, w = gray.shape
    for a in ANGLES:
        if a:
            M = cv2.getRotationMatrix2D((w / 2, h / 2), a, 1.0)
            c, s = abs(M[0, 0]), abs(M[0, 1])
            W, H = int(h * s + w * c), int(h * c + w * s)
            M[0, 2] += W / 2 - w / 2
            M[1, 2] += H / 2 - h / 2
            g = cv2.warpAffine(gray, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        else:
            g = gray
        r = _lines_level(g)
        if r > best:
            best = r
        if best[0] >= 3:
            break
    return best


def _lines_level(gray):
    """(lines, longest): printed-text lines found in a grey crop. A line = 4+ MSER regions of letter shape (10-120 px
    tall, narrower than 1.5x their height) of about the same height, on one baseline, with gaps under 1.2x the height."""
    import cv2
    _, bbs = cv2.MSER_create(delta=5, min_area=30, max_area=6000).detectRegions(gray)
    B = sorted({(int(x), int(y), int(w), int(h)) for x, y, w, h in bbs if 10 <= h <= 120 and 0.1 <= w / h <= 1.5})
    used, lines, best = [False] * len(B), 0, 0
    for i, (x, y, w, h) in enumerate(B):
        if used[i]:
            continue
        chain, right = [i], x + w
        for j in range(i + 1, len(B)):
            x2, y2, w2, h2 = B[j]
            if used[j] or x2 < right - 2:
                continue
            if x2 - right > 3 * h:
                break
            if x2 - right <= 1.2 * h and abs(h2 - h) <= 0.3 * h and abs((y2 + h2) - (y + h)) <= 0.25 * h:
                chain.append(j)
                right = x2 + w2
        if len(chain) >= 4:
            for k in chain:
                used[k] = True
            ws = np.array([B[k][2] for k in chain], float)
            gaps = np.array([B[chain[k + 1]][0] - (B[chain[k]][0] + B[chain[k]][2]) for k in range(len(chain) - 1)], float)
            # letters differ in width and spacing; a grid (scrubber bristles, fence slats, tiles) repeats one shape
            if ws.std() / max(ws.mean(), 1) < WIDTH_CV_MIN and gaps.std() < 0.15 * max(ws.mean(), 1):
                continue
            lines += 1
            best = max(best, len(chain))
    return lines, best


def _canvas_crop(img, sx, sy, px, py, fh_, fv_, mw, mh, CW, CH, box):
    """The part of the B-roll, placed as CapCut places it, that lies under box (x0, y0, x1, y1) on the canvas."""
    import cv2
    from review_render import contain
    fw, fhh = contain(mw or img.shape[1], mh or img.shape[0], CW, CH)
    w, h = max(1, int(round(fw * abs(sx)))), max(1, int(round(fhh * abs(sy))))
    pic = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA if w < img.shape[1] else cv2.INTER_LINEAR)
    if fh_:
        pic = pic[:, ::-1]
    if fv_:
        pic = pic[::-1]
    x0p, y0p = CW / 2 + px * CW / 2 - w / 2, CH / 2 - py * CH / 2 - h / 2
    X0, Y0 = int(max(box[0], x0p)), int(max(box[1], y0p))
    X1, Y1 = int(min(box[2], x0p + w)), int(min(box[3], y0p + h))
    if X1 - X0 < 12 or Y1 - Y0 < 12:
        return None
    return cv2.cvtColor(np.ascontiguousarray(pic[Y0 - int(y0p):Y1 - int(y0p), X0 - int(x0p):X1 - int(x0p)]), cv2.COLOR_BGR2GRAY)


def _text_box(seg, mat, CW, CH):
    from review_render import text_layout, placement
    L = text_layout(mat, CW, CH)
    sx, sy, px, py, rot, alpha, _, _ = placement(seg, (seg["target_timerange"]["duration"]) / 2)
    if alpha < 0.05 or not L.get("text", "").strip():
        return None, L.get("text", "")
    w, h = L["tw"] * abs(sx), L["th"] * abs(sy)
    cx, cy = CW / 2 + px * CW / 2, CH / 2 - py * CH / 2
    padv = 0.25 * h
    return (max(0, cx - w / 2 - 20), max(0, cy - h / 2 - padv), min(CW, cx + w / 2 + 20), min(CH, cy + h / 2 + padv)), L["text"]


def check(job, proj):
    from review_render import timelines, placement
    proj = proj if os.path.isdir(proj) else os.path.join(DRAFTS, proj)
    out, notchecked = [], []
    cache = _cache_load()
    for tname, f in timelines(proj):
        d = json.load(open(f, encoding="utf-8"))
        cc = d.get("canvas_config") or {}
        CW, CH = cc.get("width", 1080), cc.get("height", 1920)
        mats = {m["id"]: m for l in (d.get("materials") or {}).values() if isinstance(l, list)
                for m in l if isinstance(m, dict) and "id" in m}
        brolls, texts = [], []
        for t in d.get("tracks", []):
            tn = (t.get("name") or "").upper()
            for s in t.get("segments", []):
                if s.get("visible") is False:
                    continue
                m = mats.get(s.get("material_id"), {})
                a = s["target_timerange"]["start"]
                b = a + s["target_timerange"]["duration"]
                if t.get("type") == "text":
                    texts.append((a, b, s, m, tn))
                elif t.get("type") == "video" and not (t.get("attribute", 0) & 1):
                    p = _real(proj, m.get("path", ""))
                    if tn == "A-ROLL" or os.path.basename(p).lower().startswith("master") or not os.path.isfile(p):
                        continue
                    if re.search(r"[\\/](emoji|09 pop-ups[^\\/]*)[\\/]", p, re.I):
                        continue                         # hook emoji and pop-up graphics sit in the box on purpose
                    brolls.append((a, b, s, m, p, t.get("name") or ""))
        for a, b, ts, tm, tn in texts:
            box, words = _text_box(ts, tm, CW, CH)
            if box is None:
                continue
            for ba, bb, bs, bm, bp, btn in brolls:
                lo, hi = max(a, ba), min(b, bb)
                if hi - lo < 200000:                     # under 0.2 s together: not read
                    continue
                hits = []
                for k in range(SAMPLES):
                    t = lo + (hi - lo) * (k + 0.5) / SAMPLES
                    sx, sy, px, py, rot, alpha, fh_, fv_ = placement(bs, t - ba)
                    if alpha < 0.3:
                        continue
                    if abs(rot) > 0.5:
                        notchecked.append(f"{tname} {t / 1e6:.2f} s: the B-roll is turned, not checked")
                        break
                    st = ((bs.get("source_timerange") or {}).get("start", 0) + (t - ba) * float(bs.get("speed") or 1.0)) / 1e6
                    try:
                        key = "|".join(str(v) for v in (os.path.abspath(bp).lower(), os.path.getsize(bp),
                                       int(os.path.getmtime(bp)), round(st, 2), round(sx, 4), round(sy, 4), round(px, 4),
                                       round(py, 4), fh_, fv_, [int(v) for v in box], CW, CH, VERSION))
                    except OSError:
                        continue
                    if key in cache:
                        n, best = cache[key]
                    else:
                        img = src_frame(bp, st)
                        if img is None:
                            continue
                        crop = _canvas_crop(img, sx, sy, px, py, fh_, fv_, bm.get("width"), bm.get("height"), CW, CH, box)
                        n, best = text_lines(crop)
                        cache[key] = [n, best]
                    if is_text(n, best):
                        hits.append((t, n, best))
                if len(hits) >= 2 or (hits and hi - lo < 600000):
                    t0 = hits[0][0] / 1e6
                    fr = int(round(t0 * float(d.get("fps") or 30)))
                    out.append({"check": "caption-over-text", "timeline": tname, "t": t0,
                                "msg": f"\"{words.strip()[:40]}\" sits on printed words in {os.path.basename(bp)} "
                                       f"(f{fr}, {max(h[1] for h in hits)} text lines under the caption box)",
                                "fix": "move the B-roll (CapCut Y) or pick an in-point so the printed words clear the "
                                       "caption, or the caption up/down; look at the frame first"})
    _cache_save(cache)
    return out, notchecked


def findings(job, proj):
    return check(job, proj)[0]


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    res, nc = check(sys.argv[1], sys.argv[2])
    for r in res:
        print(f"WARN {r['check']} {r['timeline']} {r['t']:.2f} s: {r['msg']}")
    for n in nc:
        print("not checked:", n)
    print(f"{len(res)} finding(s)")
