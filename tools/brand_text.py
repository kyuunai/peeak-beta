r"""Readable printed words on new outside media: a real brand's label must not show (BETA 0.05 PR-QC-01, 2026-11-24).

REVISION PROBLEMS 2026-11-24 B3: CR-019's Frame.io round placed Old Spice Bearglove, an Aqua Reef twin pack ("SAVE $1")
and Axe Dark Temptation as pop-ups with their labels readable. a strategist's rule: "never use brolls that has the labels of the
real brands". The strategist caught it; this finds it first. Since 2026-11-24 the user's go: "Yes, fix them".

What it looks at: every picture clip (a video track other than the A-roll) that is a photo, sits on a pop-up track, or
comes from outside the B-roll library (library_dir in ~\.claude\manly-config.json: free stock in _edit\stock, downloads,
Frame.io attachments). The clip is drawn as CapCut places it (review_render.placement) and the part inside the 4:5 lines
(framing.safe_y_px) is searched for printed words with caption_over_text's model-free detector (chains of letter-sized
MSER shapes on one baseline, tilted up to 45 degrees). Photos are looked at once, videos at 10 %, 50 % and 90 % of the
clip. A file name that names a real brand (BRANDS below) is reported too, words or not.
It can't read WHICH words: Manly's own label reads as text too. WARN only: the editor looks at the frame and blurs or
swaps any real (non-Manly) brand label, or rules "Manly's own label"; the strategist checks that ruling. PASS/FAIL and
the gate's fingerprint never depend on it. Scores cached per frame in %LOCALAPPDATA%\manly_brandtext.

    findings(job, proj) -> [{"check": "brand-text", "timeline", "t", "msg", "fix"}]
    brand_text.py "<job folder>" "<project name or folder>"     prints the findings
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "PEEAK"))
import caption_over_text as CT

try:
    from brain_settings import S
except Exception:
    def S(key, default=None):
        return default

DRAFTS = CT.DRAFTS
PHOTO = CT.PHOTO
CACHE = os.path.expandvars(r"%LOCALAPPDATA%\manly_brandtext\scores.json")
VERSION = 1
# real brands seen in Manly's category (body wash, deodorant, soap, grooming); a file name with one of these is reported
BRANDS = ["old spice", "axe", "lynx", "dove", "native", "dr squatch", "dr. squatch", "every man jack", "harry's", "harrys",
          "nivea", "irish spring", "dial", "gillette", "degree", "suave", "aveeno", "cetaphil", "aqua reef", "duke cannon",
          "brickell", "jack black", "cremo", "bulldog", "zest", "safeguard", "lever", "olay", "head & shoulders",
          "head and shoulders", "secret", "speed stick", "right guard", "arm & hammer", "arm and hammer", "mitchum"]


def _library():
    try:
        cfg = json.load(open(os.path.expanduser(r"~\.claude\manly-config.json"), encoding="utf-8"))
        return os.path.normcase(os.path.abspath(cfg.get("library_dir") or ""))
    except (OSError, ValueError):
        return ""


def _brand_in_name(path):
    n = re.sub(r"[_\-.]+", " ", os.path.basename(path).lower())
    return next((b for b in BRANDS if re.search(r"(?<![a-z])" + re.escape(b) + r"(?![a-z])", n)), None)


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


def check(job, proj):
    from review_render import timelines, placement
    proj = proj if os.path.isdir(proj) else os.path.join(DRAFTS, proj)
    lib = _library()
    y0, y1 = S("framing.safe_y_px", (285, 1635))
    out, notchecked, seen = [], [], set()
    cache = _cache_load()
    for tname, f in timelines(proj):
        d = json.load(open(f, encoding="utf-8"))
        cc = d.get("canvas_config") or {}
        CW, CH = cc.get("width", 1080), cc.get("height", 1920)
        fps = float(d.get("fps") or 30)
        mats = {m["id"]: m for l in (d.get("materials") or {}).values() if isinstance(l, list)
                for m in l if isinstance(m, dict) and "id" in m}
        for t in d.get("tracks", []):
            tn = (t.get("name") or "").upper()
            if t.get("type") != "video" or tn == "A-ROLL":
                continue
            for s in t.get("segments", []):
                if s.get("visible") is False:
                    continue
                m = mats.get(s.get("material_id"), {})
                p = CT._real(proj, m.get("path", ""))
                if not p or not os.path.isfile(p) or os.path.basename(p).lower().startswith("master"):
                    continue
                if re.search(r"[\\/]emoji[\\/]", p, re.I):
                    continue
                photo = p.lower().endswith(PHOTO)
                outside = bool(lib) and not os.path.normcase(os.path.abspath(p)).startswith(lib)
                if not (photo or outside or "POP" in tn):
                    continue
                a = s["target_timerange"]["start"]
                dur = s["target_timerange"]["duration"]
                # the same picture in every hook timeline: once (a photo by file; a video by file and in-point, to 1 s)
                key0 = (os.path.abspath(p).lower(), None if photo else
                        round((s.get("source_timerange") or {}).get("start", 0) / 1e6))
                if key0 in seen:                         # the same body clip in every hook timeline: once
                    continue
                seen.add(key0)
                brand = _brand_in_name(p)
                hits, looked = [], 0
                for frac in ((0.5,) if photo else (0.1, 0.5, 0.9)):
                    tt = dur * frac
                    sx, sy, px, py, rot, alpha, fh_, fv_ = placement(s, tt)
                    if alpha < 0.3:
                        continue
                    if abs(rot) > 0.5:
                        notchecked.append(f"{tname} {(a + tt) / 1e6:.2f} s {os.path.basename(p)}: turned, not checked")
                        break
                    st = ((s.get("source_timerange") or {}).get("start", 0) + tt * float(s.get("speed") or 1.0)) / 1e6
                    try:
                        key = "|".join(str(v) for v in (os.path.abspath(p).lower(), os.path.getsize(p), int(os.path.getmtime(p)),
                                       round(st, 2), round(sx, 4), round(sy, 4), round(px, 4), round(py, 4), fh_, fv_,
                                       y0, y1, CW, CH, VERSION, CT.VERSION))
                    except OSError:
                        continue
                    if key in cache:
                        n, best = cache[key]
                    else:
                        img = CT.src_frame(p, st)
                        if img is None:
                            continue
                        crop = CT._canvas_crop(img, sx, sy, px, py, fh_, fv_, m.get("width"), m.get("height"), CW, CH,
                                               (0, y0, CW, y1))
                        n, best = CT.text_lines(crop) if crop is not None else (0, 0)
                        cache[key] = [n, best]
                    looked += 1
                    if CT.is_text(n, best):
                        hits.append((a + tt, n, best))
                words = hits and (photo or len(hits) >= 2 or (looked == 1))
                if not (words or brand):
                    continue
                t0 = (hits[0][0] if hits else a) / 1e6
                why = []
                if words:
                    why.append(f"printed words readable ({max(h[1] for h in hits)} text line(s) inside 4:5)")
                if brand:
                    why.append(f"the file name says {brand!r}")
                src = "photo" if photo else ("outside the library" if outside else "pop-up")
                out.append({"check": "brand-text", "timeline": tname, "t": t0,
                            "msg": f"{t.get('name') or 'video'} {os.path.basename(p)} ({src}): "
                                   + "; ".join(why) + ": no real brand's label may show (a strategist: never use B-roll with "
                                   "real brands' labels)",
                            "fix": "look at the frame: a real (non-Manly) brand label -> blur it or pick another image "
                                   "(free stock first: Pexels, Pixabay, Mixkit); Manly's own label -> rule it in the "
                                   "editor's report; never leave it unruled"})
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
        print(f"WARN {r['check']:12} {r['timeline']:5} {r['t']:7.2f} s  {r['msg']}\n      fix: {r['fix']}")
    for n in nc:
        print("not checked:", n)
    print(f"{len(res)} finding(s)")
