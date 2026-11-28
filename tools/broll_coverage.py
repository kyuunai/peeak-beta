r"""broll_coverage.py - B-roll coverage check for a CapCut project (BETA 0.05 R-BROLL-01, R-BROLL-02, R-BROLL-04; 2026-11-21).

usage: broll_coverage.py "<job folder>" "<CapCut project name or folder>" [--out <dir>]

WARN only, never FAIL: it lists what the strategist agent should look at, and qc_project.py adds these lines to its report
(same check names), so the gate's PASS/FAIL and its fingerprint never change because of it.
  broll-beat     a caption that names Manly, the product or the offer while nothing is on screen over the creator
                 (R-BROLL-01 earned inserts: "the reveal where Manly is named, the product in use, ... the offer";
                 R-BROLL-02: a Manly / offer shot starts on the name). Every strategist's most common Frame.io ask is
                 "add B-roll / show it on screen" (STRATEGISTS\, 2026-11-21).
  broll-density  far fewer inserts than broll.per_60s on a timeline (under half). A long stretch with no insert is fine
                 when no beat earns one, so this is a pointer, not a rule; B-roll-led formats ignore it.
  broll-ai       a B-roll clip the library marks as AI-made, or from an AI folder (R-BROLL-04, L5 CO-AI). Strategists send
                 these back ("too obvious that it's AI", "this looks AI, change it").
"Something on screen" = any item on a video track other than the A-roll and the emoji track (B-roll, photos, overlay
PNGs), overlapping the caption. Captions come from the CAPTIONS text track (else the text track with the most items),
classified the way qc_project.py does it. Read-only on the project and the library index.
"""
import csv, json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
DRAFTS = os.path.expandvars(r"%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft")
BEATS = [
    ("Manly", re.compile(r"\bmanly\b", re.I)),
    ("the product", re.compile(r"body ?wash|deodorant|\bdeo\b|\bkit\b|\bbottles?\b|\bspray\b|shampoo|scrubber|cooling wipes|body buffer", re.I)),
    ("the offer", re.compile(r"\d+ ?(%|percent) ?off|\bfree\b|\bgifts?\b|\bsale\b|discount|\bdeal\b|half price|bundle|sold out|sells out", re.I)),
]
PAD = 0.25       # seconds either side of a caption that still count as "on screen for it"


def settings():
    try:
        sys.path.insert(0, HERE)
        from brain_settings import S
        return float(S("broll.per_60s", 4))
    except Exception:
        return 4.0


def library_rows():
    root = None
    try:
        sys.path.insert(0, os.path.expanduser(r"~\.claude\skills\manly-ad-standards\scripts"))
        import manly_config as MC
        if MC.LIBRARY and os.path.isdir(MC.LIBRARY):
            root = MC.LIBRARY
    except Exception:
        pass
    root = root or next((f"{d}:\\MANLY CONTENTS" for d in "DEFGHIJKLMNOPQRSTUVWXYZ" if os.path.isdir(f"{d}:\\MANLY CONTENTS\\01 MANLY PRODUCT")), r"Z:\MANLY CONTENTS")
    p = os.path.join(root, "_LIBRARY_INDEX.csv")
    by = {}
    if os.path.isfile(p):
        for r in csv.DictReader(open(p, encoding="utf-8-sig")):
            b = os.path.basename((r.get("path") or "").replace("\\", "/")).lower()
            if b:
                by[b] = r
            m = re.search(r"_([A-Z]\d{4}(?:-\d)?)\.\w+$", r.get("path") or "")
            if m:
                by[m.group(1)] = r
    return by


def is_ai(path, by):
    b = os.path.basename(path)
    m = re.search(r"_([A-Z]\d{4}(?:-\d)?)\.\w+$", b)
    r = by.get(b.lower()) or (by.get(m.group(1)) if m else None)
    if r is not None:
        return "ai" in (r.get("source") or "").lower()
    p = path.replace("/", "\\").upper()
    return "\\AI CLIPS\\" in p or "\\STOCK & AI\\AI" in p or bool(re.search(r"_AIR?_[A-Z]\d{4}", b, re.I))


def text_of(m):
    c = m.get("content")
    if isinstance(c, str):
        try:
            return json.loads(c).get("text", "")
        except Exception:
            return c
    return m.get("text", "") or ""


def findings(job, proj, lib=None):
    """[{check, timeline, t, msg, fix}] for every timeline of the project (WARN level)."""
    job = os.path.abspath(job).rstrip("\\/")
    proj = proj if os.path.isdir(proj) else os.path.join(DRAFTS, proj)
    pj = json.load(open(os.path.join(proj, "Timelines", "project.json"), encoding="utf-8"))
    jobbase = os.path.basename(job).lower()
    per60 = settings()
    lib = library_rows() if lib is None else lib
    out = []

    def real(p):
        m = re.match(r"^##_draftpath_placeholder_[^#]*_##[\\/]?(.*)$", p or "")
        return os.path.join(proj, m.group(1)) if m else (p or "")

    def is_aroll(p):
        b, par = os.path.basename(p).lower(), os.path.basename(os.path.dirname(p)).lower()
        return b in ("master.mov", "master_blur.mov") or par == jobbase

    for t in pj.get("timelines", []):
        tid, tname = t["id"], t.get("name") or t["id"][:8]
        d = next((os.path.join(proj, "Timelines", tid, fn) for fn in ("draft_content.json", "draft_info.json")
                  if os.path.isfile(os.path.join(proj, "Timelines", tid, fn))), None)
        if not d:
            continue
        dj = json.load(open(d, encoding="utf-8"))
        mats = {m["id"]: m for l in (dj.get("materials") or {}).values() if isinstance(l, list) for m in l if isinstance(m, dict) and "id" in m}
        caps, inserts, text_tracks = [], [], []
        for tr in dj.get("tracks", []):
            nm = (tr.get("name") or "").strip()
            segs = sorted(tr.get("segments", []), key=lambda s: s["target_timerange"]["start"])
            span = lambda s: (s["target_timerange"]["start"] / 1e6, (s["target_timerange"]["start"] + s["target_timerange"]["duration"]) / 1e6)
            if tr.get("type") == "video":
                paths = [real(mats.get(s["material_id"], {}).get("path", "")) for s in segs]
                small_png = segs and all(p.lower().endswith(".png") and abs(((s.get("clip") or {}).get("scale") or {}).get("x", 1)) < 0.6
                                         for s, p in zip(segs, paths))
                if nm == "A-ROLL" or (not nm and any(paths) and sum(is_aroll(p) for p in paths if p) > len([p for p in paths if p]) / 2):
                    continue
                if nm == "EMOJI" or (not nm and small_png):
                    continue
                for s, p in zip(segs, paths):
                    a, b = span(s)
                    inserts.append((a, b, p))
            elif tr.get("type") == "text":
                text_tracks.append((nm, [(span(s)[0], span(s)[1], text_of(mats.get(s["material_id"], {}))) for s in segs]))
        named = [x for x in text_tracks if x[0] == "CAPTIONS"]
        if named:
            caps = named[0][1]
        else:
            un = [x for x in text_tracks if not x[0]]
            caps = max(un, key=lambda x: len(x[1]))[1] if un else []
        # other text on screen (an offer card, price overlays): it shows the offer, not Manly or the product
        overlays = [(a, b) for nm, items in text_tracks if items is not caps for a, b, _ in items]
        dur = (dj.get("duration") or 0) / 1e6

        # broll-beat: a caption naming Manly / the product / the offer with nothing shown over the creator
        last_beat, prod_flags = {}, {}
        for a, b, txt in caps:
            for label, rx in BEATS:
                if not rx.search(txt or ""):
                    continue
                if a - last_beat.get(label, -99) < 2.0:      # the same beat running over the next caption
                    last_beat[label] = b
                    continue
                last_beat[label] = b
                shown = any(ia < b + PAD and ib > a - PAD for ia, ib, _ in inserts)
                if label == "the product":  # generic product words: only when nothing is shown within 3 s, at most 3 a timeline
                    shown = shown or any(ia < b + 3 and ib > a - 3 for ia, ib, _ in inserts) or prod_flags.get(tname, 0) >= 3
                if label == "the offer":
                    shown = shown or any(oa < b + PAD and ob > a - PAD for oa, ob in overlays)
                if not shown:
                    if label == "the product":
                        prod_flags[tname] = prod_flags.get(tname, 0) + 1
                    words = re.sub(r"\s+", " ", txt).strip()
                    out.append({"check": "broll-beat", "timeline": tname, "t": a,
                                "msg": f"\"{words}\" names {label} with nothing shown over the creator (R-BROLL-01, R-BROLL-02)",
                                "fix": f"an insert that shows {label}, starting on the word (broll_suggest.py lists library clips for the line)"})
        # broll-density
        if dur > 20:
            exp = per60 * dur / 60.0
            n = len(inserts)
            if n < 0.5 * exp:
                out.append({"check": "broll-density", "timeline": tname, "t": None,
                            "msg": f"{n} insert{'' if n == 1 else 's'} in {dur:.0f} s, about {exp:.0f} expected at broll.per_60s (fine if no beat earns more; B-roll-led formats ignore this)",
                            "fix": "look for earned beats with nothing shown: the product in use, a named benefit, a named thing or action"})
        # broll-ai
        seen = set()
        for a, b, p in inserts:
            if p and p not in seen and is_ai(p, lib):
                seen.add(p)
                out.append({"check": "broll-ai", "timeline": tname, "t": a,
                            "msg": f"B-roll {os.path.basename(p)} is an AI clip (R-BROLL-04, L5 CO-AI)",
                            "fix": "a real clip that shows the same thing (broll_suggest.py leaves AI clips last)"})
    return out


def main():
    args = sys.argv[1:]
    outdir = None
    if "--out" in args:
        i = args.index("--out"); outdir = args[i + 1]; del args[i:i + 2]
    if len(args) != 2:
        print(__doc__); sys.exit(2)
    job, proj = args
    found = findings(job, proj)
    for f in found:
        t = "" if f["t"] is None else f"{f['t']:7.2f}s"
        print(f"WARN {f['check']:14} {f['timeline']:6} {t:9} {f['msg']}")
    print(f"// {len(found)} WARN lines (B-roll coverage; never a FAIL)")
    if outdir:
        os.makedirs(outdir, exist_ok=True)
        json.dump({"project": os.path.basename(proj.rstrip('\\/')), "made": time.strftime("%Y-%m-%d %H:%M"), "findings": found},
                  open(os.path.join(outdir, "broll_coverage.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
