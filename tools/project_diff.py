r"""Before / after check of two CapCut projects: what changed, where, and whether anything moved outside the fix
(BETA 0.05 PR-STUDIO-04, the fast lane; user 2026-11-20, "Top 3 first" from the speed-up list).

usage: project_diff.py "<old project>" "<new project>" [--allow <scope>[,<scope>...]] [--json <file>] [--stills <dir>]
       project_diff.py "<old>" "<new>" --timeline H1,BODY        only these timelines

A project is a CapCut project name (in the drafts folder) or a folder, or a round's snapshot: the backup folder
quick_fix.py / warn_fix.py write before fixing V1 in place (<job>\_edit\capcut_backup_<date_time>_<version>, with
Timelines_project.json; R-CAPCUT-03, 2026-11-23), so "the snapshot" -> "the project" shows one round's changes on V1.
Each timeline is read from the file CapCut loads
(draft_content.json once CapCut has opened the project, else draft_info.json), matched by timeline name, tracks by
name, clips by CapCut segment id. Every change is listed in words: timeline, track, clip number, frames, old -> new.

--allow  what the fix may touch. Anything changed outside it is OUT OF SCOPE: the check fails (exit 1).
           emoji          position, scale and picture of the EMOJI clips
           hook           the HOOK text, its look and position, and the emoji
           hook-text      the HOOK words only
           captions       caption words, look and position (no timing)
           caption-text   caption words only
           timing         in and out points and places of clips on any track, and the timeline length (trims)
           text:<TRACK>   the words on that track       look:<TRACK>   text look (font, size, colour, outline, box)
           place:<TRACK>  position, scale, rotation, flip, opacity, keyframes
           media:<TRACK>  which file a clip shows       sound:<TRACK>  volume
           track:<TRACK>  anything on that track
--stills <dir>  before | after stills at the middle of each changed stretch, drawn by peeak.'s renderer at
         half size, with the 4:5 lines (framing.safe_y_px); a contact sheet diff_sheet.png. Look at them.
         Plus one strip per new or re-placed picture clip (newclip_<TL>_<track>_<n>.png): its first 2 frames, every 8th,
         its last 2, with the 4:5 lines (2026-11-24). Look at EVERY frame: 4:5, pans, scale, readable labels.
--json <file>  the result, written whole and swapped in (a reader never sees half a file).
--strict also list what CapCut changes on its own when it saves (new empty fields, times re-rounded by 1-2 us); these are
         counted but not listed by default, and never fail the scope.
Read-only on both projects. Exit 0 = no change outside the scope (or no --allow given), 1 = out of scope, 2 = usage.
"""
import glob, json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    from brain_settings import S
except Exception:
    def S(key, default=None):
        return default

DRAFTS = os.path.expandvars(r"%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft")
CFG = os.path.expanduser(r"~\.claude\manly-config.json")
if os.path.exists(CFG):
    try:
        DRAFTS = json.load(open(CFG, encoding="utf-8-sig")).get("capcut_drafts_dir", DRAFTS)
    except Exception:
        pass
FPS = S("fps", 30)
VOLATILE_TOP = {"update_time", "create_time", "last_modified_platform", "platform", "new_version", "version"}
EMPTY = ("", None, 0, 0.0, False)
STRICT = False          # --strict: also list CapCut's own re-save noise


def cosmetic(p, a, b):
    """CapCut's own save, not an edit: a new field with an empty default, or a time re-rounded by a microsecond or two
    (CapCut 2026-11-20 re-saved CR-019 v2 that way: string_value '', rotation3d [], durations 1333334 -> 1333333)."""
    if STRICT:
        return False
    def empty(v):        # CapCut writes '' as 'none' and fills new fields with defaults
        return v in EMPTY or v == [] or v == {} or (isinstance(v, str) and v.lower() in ("none", "default"))
    if (a == "<none>" or empty(a)) and (b == "<none>" or empty(b)):
        return True
    names = [str(x) for x in p]
    num = isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool)
    if num and any("timerange" in n or n in ("duration", "time_offset", "start") for n in names) and abs(a - b) <= 2:
        return True
    if num and p and p[-1] == "duration" and len(p) == 1 and abs(a - b) < 1e6 / FPS:
        return True      # a material's media length, re-measured by CapCut to its frame grid (material fields only)
    return False
DEFAULT_NAMES = {"video": ["A-ROLL", "B-ROLL"], "text": ["CAPTIONS", "HOOK"], "audio": ["VO"]}   # as review_render
TEXT_WORDS = {"text", "recognize_text", "words", "current_words", "base_content", "name"}
MEDIA = {"path", "material_name", "width", "height", "duration", "type", "local_material_id", "md5", "media_path",
         "crop", "source_platform", "material_id", "has_audio", "is_ai_generate_content", "extra_type_option"}


def find_project(arg):
    if os.path.isdir(arg):
        return os.path.abspath(arg).rstrip("\\/")
    p = os.path.join(DRAFTS, arg)
    if os.path.isdir(p):
        return p
    sys.exit(f"project not found: {arg}")


def loaded_file(folder):
    for fn in ("draft_content.json", "draft_info.json"):
        f = os.path.join(folder, fn)
        if os.path.isfile(f):
            return f
    return None


def timelines(proj):
    """{name: file} for every live timeline, in project order."""
    pj = os.path.join(proj, "Timelines", "project.json")
    out = {}
    if os.path.isfile(pj):
        for t in json.load(open(pj, encoding="utf-8"))["timelines"]:
            f = loaded_file(os.path.join(proj, "Timelines", t["id"]))
            if f and not t.get("is_marked_delete"):
                out[t.get("name") or t["id"][:8]] = f
    snap = os.path.join(proj, "Timelines_project.json")
    if not out and os.path.isfile(snap):               # a quick_fix.py snapshot: <version>_<name>_<id>_<file>
        for t in json.load(open(snap, encoding="utf-8"))["timelines"]:
            if t.get("is_marked_delete"):
                continue
            for fn in ("draft_content.json", "draft_info.json"):
                hit = sorted(glob.glob(os.path.join(glob.escape(proj), f"*_{t['id']}_{fn}")))
                if hit:
                    out[t.get("name") or t["id"][:8]] = hit[0]
                    break
    if not out:
        f = loaded_file(proj)
        if f:
            out["MAIN"] = f
    return out


def tc(f):
    s, ff = divmod(int(f), FPS)
    m, ss = divmod(s, 60)
    h, mm = divmod(m, 60)
    return f"{h:02d}:{mm:02d}:{ss:02d}:{ff:02d}"


def frames(tr):
    if not tr:
        return None
    a = int(round(tr["start"] * FPS / 1e6))
    return a, int(round((tr["start"] + tr["duration"]) * FPS / 1e6))


class Doc:
    """One timeline file: tracks by name, clips by segment id, materials by id."""

    def __init__(self, path):
        self.path = path if isinstance(path, str) else "<in memory>"
        self.d = json.load(open(path, encoding="utf-8")) if isinstance(path, str) else path
        self.mats = {}
        for kind, lst in (self.d.get("materials") or {}).items():
            if isinstance(lst, list):
                for m in lst:
                    if isinstance(m, dict) and "id" in m:
                        self.mats[m["id"]] = (kind, m)
        self.tracks, seen = [], {}
        for t in self.d.get("tracks") or []:
            k = seen[t["type"]] = seen.get(t["type"], -1) + 1
            dn = DEFAULT_NAMES.get(t["type"], [])
            name = t.get("name") or (dn[k] if k < len(dn) else f"{t['type'].upper()} {k + 1}")
            self.tracks.append((name, t))


def unpack_text(m):
    """A text material with its rich-text content parsed, so words and look can be told apart."""
    m = dict(m)
    c = m.get("content")
    if isinstance(c, str):
        try:
            m["content"] = json.loads(c)
        except Exception:
            pass
    return m


def leaves(a, b, path=()):
    """Every leaf where two JSON values differ: (path tuple, old, new). Lists of dicts with ids are matched by id."""
    if type(a) != type(b) and not (isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool)):
        yield path, a, b
    elif isinstance(a, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a:
                yield path + (k,), "<none>", b[k]
            elif k not in b:
                yield path + (k,), a[k], "<none>"
            else:
                yield from leaves(a[k], b[k], path + (k,))
    elif isinstance(a, list):
        if len(a) != len(b):
            yield path + ("[len]",), len(a), len(b)
        for i, (x, y) in enumerate(zip(a, b)):
            yield from leaves(x, y, path + (i,))
    elif a != b:
        if isinstance(a, float) or isinstance(b, float):
            if abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a))):
                return
        yield path, a, b


def seg_class(p):
    k = p[0] if p else ""
    if k in ("target_timerange", "source_timerange", "speed", "render_timerange"):
        return "timing"
    if k in ("clip", "uniform_scale", "common_keyframes", "keyframe_refs"):
        return "place"
    if k in ("volume", "last_nonzero_volume", "is_tone_modify", "intensifies_audio"):
        return "sound"
    if k in ("visible",):
        return "visible"
    if k in ("render_index", "track_render_index"):
        return "order"
    if k == "material_id":
        return "material-id"
    return "other"


def mat_class(kind, p):
    k = p[0] if p else ""
    if kind == "texts":
        if k == "content" and len(p) > 1:
            if p[1] == "text":
                return "text"
            if p[1] == "styles" and len(p) > 3 and p[3] == "range":
                return "text"           # the style range follows the length of the words
            return "look"
        if k in TEXT_WORDS:
            return "text"
        return "look"
    if k in MEDIA:
        return "media"
    return "media-other"


def describe(p, a, b):
    path = ".".join(str(x) for x in p)
    def short(v):
        if isinstance(v, float):
            return f"{v:.6g}"
        if isinstance(v, str) and len(v) > 90:
            return repr(v[:87] + "...")
        return repr(v) if isinstance(v, str) else json.dumps(v, ensure_ascii=False)[:90]
    return f"{path}: {short(a)} -> {short(b)}"


def real(gen, counter):
    for p, a, b in gen:
        if cosmetic(p, a, b):
            counter[0] += 1
        else:
            yield p, a, b


def compare_timeline(name, fa, fb, counter=None):
    """Changes between two loaded timeline files: list of dicts {track, clip, cls, what, frames}."""
    A, B = Doc(fa), Doc(fb)
    out = []
    counter = counter if counter is not None else [0]
    for p, a, b in real(leaves({k: v for k, v in A.d.items() if k not in VOLATILE_TOP | {"tracks", "materials"}},
                          {k: v for k, v in B.d.items() if k not in VOLATILE_TOP | {"tracks", "materials"}}), counter):
        cls = "timing" if p[:1] == ("duration",) else "canvas" if p[:1] in (("canvas_config",), ("fps",)) else "project"
        out.append({"track": "-", "clip": None, "cls": cls, "what": describe(p, a, b), "frames": None})
    ta, tb = {n: t for n, t in A.tracks}, {n: t for n, t in B.tracks}
    for tn in [n for n, _ in A.tracks] + [n for n, _ in B.tracks if n not in ta]:
        if tn not in tb:
            out.append({"track": tn, "clip": None, "cls": "track", "what": "track removed", "frames": None})
            continue
        if tn not in ta:
            out.append({"track": tn, "clip": None, "cls": "track", "what": f"track added ({len(tb[tn]['segments'])} clips)", "frames": None})
            continue
        t1, t2 = ta[tn], tb[tn]
        for k in sorted((set(t1) | set(t2)) - {"segments", "id"}):
            if t1.get(k) != t2.get(k):
                out.append({"track": tn, "clip": None, "cls": "track", "what": f"track {k}: {t1.get(k)!r} -> {t2.get(k)!r}", "frames": None})
        s1 = {s["id"]: (i, s) for i, s in enumerate(t1["segments"])}
        s2 = {s["id"]: (i, s) for i, s in enumerate(t2["segments"])}
        for sid in list(s1) + [x for x in s2 if x not in s1]:
            if sid not in s2:
                i, s = s1[sid]
                out.append({"track": tn, "clip": i + 1, "cls": "removed", "what": f"clip {i + 1} removed", "frames": frames(s["target_timerange"])})
                continue
            if sid not in s1:
                i, s = s2[sid]
                out.append({"track": tn, "clip": i + 1, "cls": "added", "what": f"clip {i + 1} added", "frames": frames(s["target_timerange"])})
                continue
            (i1, x), (i2, y) = s1[sid], s2[sid]
            fr = frames(y["target_timerange"])
            fo = frames(x["target_timerange"])
            span = (min(fr[0], fo[0]), max(fr[1], fo[1])) if fr and fo else fr or fo
            n_before = len(out)
            for p, a, b in real(leaves({k: v for k, v in x.items() if k not in ("extra_material_refs", "id")},
                                       {k: v for k, v in y.items() if k not in ("extra_material_refs", "id")}), counter):
                out.append({"track": tn, "clip": i2 + 1, "cls": seg_class(p), "what": describe(p, a, b), "frames": span})
            mine = out[n_before:]
            # the clip's material, by content (ids may differ when a material was replaced)
            ka, ma = A.mats.get(x["material_id"], ("?", {}))
            kb, mb = B.mats.get(y["material_id"], ("?", {}))
            if ka == kb == "texts":
                ma, mb = unpack_text(ma), unpack_text(mb)
            for p, a, b in real(leaves({k: v for k, v in ma.items() if k != "id"}, {k: v for k, v in mb.items() if k != "id"}), counter):
                out.append({"track": tn, "clip": i2 + 1, "cls": mat_class(kb, p), "what": "material." + describe(p, a, b), "frames": span})
            # the side materials (speed, canvas, sound channels ...) by content
            def side(doc, seg):
                lst = []
                for r in seg.get("extra_material_refs") or []:
                    k, m = doc.mats.get(r, ("?", {}))
                    lst.append(json.dumps([k, {kk: vv for kk, vv in m.items() if kk != "id"}], sort_keys=True, ensure_ascii=False))
                return sorted(lst)
            ea, eb = side(A, x), side(B, y)
            if ea != eb and len(ea) == len(eb) and not any(True for e1, e2 in zip(ea, eb)
                                                           for _ in real(leaves(json.loads(e1), json.loads(e2)), counter)):
                ea = eb
            if ea != eb:
                kinds = sorted({json.loads(e)[0] for e in set(ea) ^ set(eb)})
                cls = "timing" if kinds and all(k == "speeds" for k in kinds) else "other"
                out.append({"track": tn, "clip": i2 + 1, "cls": cls, "what": "side materials changed: " + ", ".join(kinds), "frames": span})
            # a clip that only slid along the timeline (a trim before it moved everything after: a ripple) is marked, so
            # reports group these and the stills go to the real change (2026-11-21, quick_fix.py --trim)
            if len(out) - n_before == 1 and mine and mine[0]["what"].startswith("target_timerange.start:"):
                mine[0]["shift"] = int(round((y["target_timerange"]["start"] - x["target_timerange"]["start"]) * FPS / 1e6))
    return out


def summarize(changes, limit=40, indent="        "):
    """Report lines for one timeline's changes: each real change (up to limit), then the clips that only slid along the
    timeline, grouped by track and by how far."""
    lines, real_ch, moved = [], [c for c in changes if "shift" not in c], {}
    for c in real_ch[:limit]:
        where = c["track"] + (f" #{c['clip']}" if c.get("clip") else "")
        fr = f" f{c['frames'][0]}-{c['frames'][1] - 1}" if c.get("frames") else ""
        lines.append(f"{indent}{where:14s} [{c['cls']}]{fr} {c['what']}")
    if len(real_ch) > limit:
        lines.append(f"{indent}... and {len(real_ch) - limit} more change(s)")
    for c in changes:
        if "shift" in c:
            moved.setdefault((c["track"], c["shift"]), []).append(c)
    for (tn, k), cs in sorted(moved.items(), key=lambda q: (q[0][0], q[0][1])):
        first = min(c["frames"][0] for c in cs if c.get("frames"))
        lines.append(f"{indent}{tn:14s} [timing] {len(cs)} clip(s) only moved {k:+d} f (everything after the cut), from f{first}")
    return lines


PRESETS = {
    "emoji": ["place:EMOJI", "media:EMOJI"],
    "hook": ["text:HOOK", "look:HOOK", "place:HOOK", "place:EMOJI", "media:EMOJI"],
    "hook-text": ["text:HOOK"],
    "captions": ["text:CAPTIONS", "look:CAPTIONS", "place:CAPTIONS"],
    "caption-text": ["text:CAPTIONS"],
}


def expand_scope(tokens):
    out = []
    for t in tokens:
        t = t.strip()
        if not t:
            continue
        out += PRESETS.get(t.lower(), [t])
    return out


def in_scope(ch, scope):
    cls = {"media-other": "media", "material-id": "media"}.get(ch["cls"], ch["cls"])
    for s in scope:
        if s.lower() == "timing" and cls in ("timing", "added", "removed"):
            return True
        if ":" in s:
            what, track = s.split(":", 1)
            if track.upper() != str(ch["track"]).upper():
                continue
            if what.lower() == "track" or what.lower() == cls:
                return True
    return False


def spans(changes, gap=FPS):
    fr = sorted(c["frames"] for c in changes if c.get("frames") and "shift" not in c)
    out = []
    for a, b in fr:
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def run(old, new, scope_tokens=None, want=None):
    pa, pb = find_project(old), find_project(new)
    ta, tb = timelines(pa), timelines(pb)
    scope = expand_scope(scope_tokens or [])
    res = {"old": os.path.basename(pa), "new": os.path.basename(pb), "old_dir": pa, "new_dir": pb,
           "scope": scope_tokens or [], "timelines": {}, "out_of_scope": []}
    names = [n for n in tb if n in ta] + [n for n in tb if n not in ta] + [n for n in ta if n not in tb]
    for n in names:
        if want and n.upper() not in want:
            continue
        if n not in ta or n not in tb:
            st = "added" if n in tb else "removed"
            res["timelines"][n] = {"status": st, "changes": [], "spans": []}
            res["out_of_scope"].append({"timeline": n, "track": "-", "cls": "timeline", "what": f"timeline {st}"})
            continue
        if open(ta[n], "rb").read() == open(tb[n], "rb").read():
            res["timelines"][n] = {"status": "same", "changes": [], "spans": [], "old_file": ta[n], "new_file": tb[n]}
            continue
        cnt = [0]
        ch = compare_timeline(n, ta[n], tb[n], cnt)
        res["timelines"][n] = {"status": "changed" if ch else "same", "changes": ch, "spans": spans(ch),
                               "old_file": ta[n], "new_file": tb[n], "cosmetic": cnt[0]}
        if scope:
            for c in ch:
                if not in_scope(c, scope):
                    res["out_of_scope"].append(dict(c, timeline=n))
    res["pass"] = not res["out_of_scope"] if scope else None
    return res


def report(res):
    lines = [f"project_diff: {res['old']!r} -> {res['new']!r}"]
    for n, t in res["timelines"].items():
        cz = f" (+{t['cosmetic']} from CapCut's own save: default fields, 1-2 us rounding)" if t.get("cosmetic") else ""
        if t["status"] == "same":
            lines.append(f"  {n:5s} identical" + cz)
            continue
        if t["status"] in ("added", "removed"):
            lines.append(f"  {n:5s} timeline {t['status']}")
            continue
        sp = ", ".join(f"{a}-{b - 1} ({tc(a)}-{tc(b - 1)})" for a, b in t["spans"]) or "no frames"
        lines.append(f"  {n:5s} {len(t['changes'])} change(s); frames {sp}{cz}")
        lines += summarize(t["changes"], limit=10 ** 6)
    if res["scope"]:
        if res["out_of_scope"]:
            lines.append(f"SCOPE {','.join(res['scope'])}: FAIL, {len(res['out_of_scope'])} change(s) outside it:")
            for c in res["out_of_scope"][:40]:
                lines.append(f"    {c['timeline']} {c['track']}{' #' + str(c['clip']) if c.get('clip') else ''} [{c['cls']}] {c['what']}")
        else:
            lines.append(f"SCOPE {','.join(res['scope'])}: PASS (nothing changed outside it)")
    return "\n".join(lines)


def stills(res, outdir, scale=0.5):
    """Before | after at the middle of each changed stretch, with the 4:5 lines. Returns the PNG paths."""
    import cv2
    import numpy as np
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "PEEAK"))
    import review_render as RR
    os.makedirs(outdir, exist_ok=True)
    y0, y1 = S("framing.safe_y_px", (285, 1635))
    pngs = []
    for n, t in res["timelines"].items():
        if t["status"] != "changed" or not t["spans"]:
            continue
        A = RR.Timeline(n, t["old_file"], scale)
        B = RR.Timeline(n, t["new_file"], scale)
        for a, b in t["spans"]:
            f = (a + b - 1) // 2
            ims = []
            for tl, label in ((A, "before " + res["old"].split()[-1]), (B, "after " + res["new"].split()[-1])):
                im = tl.draw(min(f, tl.frames - 1)) if tl.frames else np.zeros((tl.H, tl.W, 3), np.uint8)
                k = tl.H / 1920
                for yy in (y0, y1):
                    cv2.line(im, (0, int(round(yy * k))), (tl.W, int(round(yy * k))), (0, 255, 255), 1)
                cv2.putText(im, f"{label}  {n} f{f} {tc(f)}", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1, cv2.LINE_AA)
                ims.append(im)
            h = max(i.shape[0] for i in ims)
            ims = [np.pad(i, ((0, h - i.shape[0]), (0, 0), (0, 0))) for i in ims]
            sheet = np.hstack([ims[0], np.full((h, 6, 3), 255, np.uint8), ims[1]])
            p = os.path.join(outdir, f"diff_{n}_{f:05d}.png")
            cv2.imwrite(p, sheet)
            pngs.append(p)
    if pngs:
        ims = [cv2.imread(p) for p in pngs[:8]]
        w = max(i.shape[1] for i in ims)
        sheet = np.vstack([np.pad(i, ((0, 6), (0, w - i.shape[1]), (0, 0)), constant_values=40) for i in ims])
        if sheet.shape[0] > 4000:
            sheet = cv2.resize(sheet, None, fx=4000 / sheet.shape[0], fy=4000 / sheet.shape[0], interpolation=cv2.INTER_AREA)
        cv2.imwrite(os.path.join(outdir, "diff_sheet.png"), sheet)
    return pngs


PICTURE_CLS = ("added", "media", "place", "material-id")
STRIP_STEP = 8                                  # frames between strip stills inside a new clip (about 0.27 s at 30 fps)
STRIP_MAX = 12


def strip_frames(a, b):
    """The frames a new picture is checked on: its first two, every STRIP_STEP-th, its last two (D1, 2026-11-24)."""
    fr = sorted({f for f in [a, a + 1] + list(range(a, b, STRIP_STEP)) + [b - 2, b - 1] if a <= f < b})
    if len(fr) > STRIP_MAX:                        # keep both ends, thin the middle evenly
        mid = fr[2:-2]
        k = STRIP_MAX - 4
        mid = [mid[round(i * (len(mid) - 1) / (k - 1))] for i in range(k)] if k > 1 else mid[:k]
        fr = fr[:2] + mid + fr[-2:]
    return fr


def clip_strips(res, outdir, scale=0.25):
    """Every new or re-placed picture clip (B-roll, pop-up, overlay, emoji: added, new media, new scale / position /
    keyframes) drawn on its first and last frames and every ~0.27 s between, with the 4:5 lines, one strip per clip.
    REVISION PROBLEMS 2026-11-24 D1/D2/E6: the round checked 4:5 on the middle frame of a new clip only, while the bottle
    cap crossed y 285 on the first 2 frames and a handheld pan carried a pouch 80-180 px out. Returns the PNG paths."""
    import cv2
    import numpy as np
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "PEEAK"))
    import review_render as RR
    os.makedirs(outdir, exist_ok=True)
    y0, y1 = S("framing.safe_y_px", (285, 1635))
    pngs, seen = [], set()
    for n, t in res["timelines"].items():
        if t["status"] != "changed":
            continue
        try:
            d = json.load(open(t["new_file"], encoding="utf-8"))
            types = {(tr.get("name") or "").strip(): tr.get("type") for tr in d.get("tracks", [])}
        except (OSError, ValueError):
            types = {}
        clips = {}
        for c in t["changes"]:
            if c.get("cls") not in PICTURE_CLS or not c.get("clip") or not c.get("frames") or "shift" in c:
                continue
            if types.get(c["track"], "video") != "video":
                continue
            clips.setdefault((c["track"], c["clip"]), c["frames"])
        if not clips:
            continue
        B = RR.Timeline(n, t["new_file"], scale)
        for (track, clip), (a, b) in sorted(clips.items(), key=lambda kv: kv[1][0]):
            key = (track, a, b)
            if key in seen:                        # the same body clip in every hook timeline: one strip
                continue
            seen.add(key)
            ims = []
            for f in strip_frames(a, min(b, B.frames)):
                im = B.draw(f)
                k = B.H / 1920
                for yy in (y0, y1):
                    cv2.line(im, (0, int(round(yy * k))), (B.W, int(round(yy * k))), (0, 255, 255), 1)
                cv2.putText(im, f"f{f}", (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1, cv2.LINE_AA)
                ims.append(im)
            if not ims:
                continue
            row = np.hstack([np.pad(i, ((0, 0), (0, 3), (0, 0)), constant_values=255) for i in ims])
            head = np.full((22, row.shape[1], 3), 30, np.uint8)
            cv2.putText(head, f"{n} {track} #{clip}  f{a}-{b - 1} ({tc(a)}-{tc(b - 1)})  first, last, every {STRIP_STEP} f: "
                        f"nothing that matters outside the yellow 4:5 lines on ANY frame", (6, 15),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 255, 255), 1, cv2.LINE_AA)
            p = os.path.join(outdir, f"newclip_{n}_{re.sub(r'[^A-Za-z0-9]+', '_', track)}_{clip}.png")
            cv2.imwrite(p, np.vstack([head, row]))
            pngs.append(p)
    return pngs


def write_json(res, path):
    """Written whole to a temp file, then swapped in (2026-11-24, REVISION PROBLEMS E8: a reader working side by side got a
    half-written diff.json, "Expecting ',' delimiter", and the quality checker had to rebuild it)."""
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    json.load(open(tmp, encoding="utf-8"))          # it reads back whole, or it raises before the swap
    for i in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:                     # a reader has it open this instant
            time.sleep(0.1)
    os.replace(tmp, path)


def main(argv):
    args = list(argv)
    def take(flag):
        if flag in args:
            i = args.index(flag)
            v = args[i + 1]
            del args[i:i + 2]
            return v
        return None
    global STRICT
    if "--strict" in args:
        args.remove("--strict")
        STRICT = True
    allow, js, st, tlw = take("--allow"), take("--json"), take("--stills"), take("--timeline")
    if len(args) != 2:
        print(__doc__)
        return 2
    want = [w.strip().upper() for w in (tlw or "").split(",") if w.strip()] or None
    res = run(args[0], args[1], (allow or "").split(",") if allow else None, want)
    print(report(res))
    if st:
        for p in stills(res, st):
            print("still", p)
        strips = clip_strips(res, st)
        for p in strips:
            print("new-clip strip", p)
        if strips:
            print(f"  {len(strips)} new or re-placed picture clip(s): look at EVERY frame of each strip (4:5, pans, scale, labels)")
    if js:
        write_json(res, js)
    return 1 if res.get("pass") is False else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
