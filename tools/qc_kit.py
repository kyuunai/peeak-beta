r"""The quality checker's kit: the checks it used to write as one-off scripts every round (BETA 0.05 PR-STUDIO-01 step 8;
user 2026-11-21, "Do all eight", speed-up 3). Built from the CR-007 and CR-111 scratch scripts (qc_scan, qc_stills,
qc_diff*, qc_edges*, qc_headscan*, qc_master_scan, bandstrip, click_check, tailscan, edges, pause_scan, fingerprint,
dump_tl). Read-only on the project, the job folder and PEEAK: files go only into --out.

usage: qc_kit.py <command> ...      (a project is a CapCut project name or folder; a timeline list is H1,BODY or ALL)
  dump        "<project>" [--tl H1] [--track A-ROLL,VO] [--json f]
              every track and clip per timeline: frames, source range, scale / position (and keyframes), visible,
              volume, text, and the clip's box on the canvas (videos: contain x scale; texts: peeak.'s text layout)
  stills      "<project>" --tl BODY --f 990,1013,1200-1210:5 --out DIR [--in BODY] [--zoom x0,y0,x1,y1] [--sheet]
              "<project>" --tl ALL --plan auto [--gate qc_report.json] --out DIR --sheet
              "<project>" --tl ALL --plan scoped --diff <round>\diff.json --out DIR --sheet
              frames from the peeak. previews (exact frame numbers, never a time seek) with the two framing.safe_y_px
              lines; --in BODY: the frames are BODY frames, mapped onto every timeline by its body offset; --zoom: a
              4x crop in canvas px with a 10 px ruler; --sheet: contact sheets (6 x 4 tiles); --no-lines
              plan auto = first / last, every B-roll / pop-up in, middle, out, each hook's first second, hook out and
              body in, every A-roll clip's middle, every gate finding's frame. plan scoped = each changed stretch of the
              diff (first and last frame, a second either side), the in and out of every changed clip, first / last frame
  scan        "<project>" [--tl ALL] [--range a-b] [--vs-body] [--vs "<other previews folder>"]
              blank, frozen (3+ identical frames) and doubled frames over every preview frame (135x240 grey), with
              what is on screen; --vs-body: each hook timeline's body stretch against BODY; --vs: frame by frame
              against another render of the same timelines (only meaningful when no timing changed)
  edges       "<project>" [--tl ALL] [--f a-b,...]          (default: every A-roll clip)
              does the picture cover the canvas: the clip's edges from the project (scale, position, keyframes) and the
              preview's outer 2 px columns / rows (lowest mean luma, darkest share under luma 16)
  safe        "<project>" [--tl ALL] [--all]
              4:5 boxes: every caption, hook box, emoji, pop-up and smaller clip against framing.safe_y_px, from the
              project (layout = peeak.'s stand-in text engine, a few px off CapCut's); heads: tools\headroom_check.py
  joins       "<project>" [--tl BODY] [--f a-b]
              every VO join as CapCut plays it (the clips mixed at their volume, as the gate rebuilds the voice):
              the gate's click test, tail and head levels, the handle past the out / before the in, quiet ms at the
              edges, peak, and the A-roll picture there (source frames skipped or repeated)
  bandstrip   <wav> --t a-b [--mark s,...]                  file seconds
              "<project>" --tl BODY --f a-b | --t a-b [--preview]   timeline time: the rebuilt voice (or the preview audio)
              "<project>" --tl BODY --clip N [--pad 0.3]   one VO clip's own wav with its handles, in / out marked
              10 ms rows: rms, low 100-1000 Hz, mid 1-4 kHz, hiss 4-10 kHz (dB), f0; --png f: waveform + spectrogram
              with the joins, caption starts and in / out marked (the picture the gate's WARN rulings use)
  pauses      "<project>" [--tl BODY]
              quiet runs of pause.cut_min_s or more in the rebuilt voice: at a join or INSIDE a clip
  project     "<job>" "<project>"                           checks 1, 5, 6, 7 in one go: CapCut running, timelines
              (and the brief's hook count), CapCut's list, name.capcut, root copy, export folder and the longest
              export path, previews rendered after the last change, open peeak. notes and decisions
  heads       "<job>" "<project>" [--sample 3] --out DIR    runs tools\headroom_check.py check (the 4:5 head scan)
  fingerprint "<project>" [--expect <sha1>]                 the gate's FINGERPRINT (qc_project.py's own function,
              read from its source, so it can't drift); --expect: exit 1 when it differs
--json f (most commands): the rows as JSON too. Exit 0 = ran (findings are in the output), 1 = --expect mismatch, 2 = usage.
"""
import argparse, ast, glob, hashlib, json, os, re, subprocess, sys, time, wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(ROOT, "PEEAK"))
import review_render as RR          # read only: timelines, placement, contain, text_layout, FFMPEG
try:
    from brain_settings import S
except Exception:
    def S(key, default=None):
        return default

FPS = S("fps", 30)
SAFE = S("framing.safe_y_px", (285, 1635))
CUT_MIN = S("pause.cut_min_s", 0.15)
SIL_DB = S("pause.silence_db", -45)
PATH_MAX = S("path.max_chars", 259)
FF = RR.FFMPEG
DEFAULT_NAMES = {"video": ["A-ROLL", "B-ROLL"], "text": ["CAPTIONS", "HOOK"], "audio": ["VO"]}   # as review_render
PHOTO = (".png", ".jpg", ".jpeg", ".webp", ".bmp")


# ================================================================ shared
def tc(f):
    f = int(round(f))
    s, ff = divmod(f, FPS)
    m, ss = divmod(s, 60)
    h, mm = divmod(m, 60)
    return f"{h:02d}:{mm:02d}:{ss:02d}:{ff:02d}"


def us2f(u):
    return int(round(u * FPS / 1e6))


def frames_spec(spec):
    """'990,1013,1200-1210,1300-1400:10' -> sorted frame list."""
    out = set()
    for part in (spec or "").split(","):
        part = part.strip()
        if not part:
            continue
        step = 1
        if ":" in part:
            part, st = part.split(":")
            step = max(1, int(st))
        if "-" in part:
            a, b = part.split("-", 1)
            out.update(range(int(a), int(b) + 1, step))
        else:
            out.add(int(part))
    return sorted(out)


def ranges_spec(spec):
    """'964-1041,1100-1200' -> [(964, 1041), ...] (end inclusive)."""
    out = []
    for part in (spec or "").split(","):
        part = part.strip()
        if part:
            a, b = (part.split("-", 1) + [None])[:2]
            out.append((int(a), int(b if b else a)))
    return out


def db(x):
    return float(20 * np.log10(np.sqrt(np.mean(np.square(x))) + 1e-9)) if len(x) else -180.0


def real(proj, p):
    m = re.match(r"^##_draftpath_placeholder_[^#]*_##[\\/]?(.*)$", p or "")
    return os.path.join(proj, m.group(1)) if m else (p or "")


class Project:
    """A CapCut project as the checker reads it: each timeline from the file CapCut loads (review_render.timelines)."""

    def __init__(self, arg, previews=None):
        self.dir = RR.find_project(arg)
        self.name = os.path.basename(self.dir.rstrip("\\/"))
        self.files = RR.timelines(self.dir)                         # [(name, file)]
        self.order = [n for n, _ in self.files]
        self.prev = previews or os.path.join(RR.PREVIEWS, self.name)
        self._docs, self._off, self._idx = {}, None, None

    def pick(self, tl):
        if not tl or tl.upper() == "ALL":
            return list(self.order)
        want = [t.strip().upper() for t in tl.split(",") if t.strip()]
        bad = [t for t in want if t not in [o.upper() for o in self.order]]
        if bad:
            sys.exit(f"no timeline {bad} in {self.name} (has {self.order})")
        return [o for o in self.order if o.upper() in want]

    def file(self, tl):
        return dict(self.files)[tl]

    def doc(self, tl):
        if tl not in self._docs:
            d = json.load(open(self.file(tl), encoding="utf-8"))
            mats = {}
            for kind, lst in (d.get("materials") or {}).items():
                if isinstance(lst, list):
                    for m in lst:
                        if isinstance(m, dict) and "id" in m:
                            mats[m["id"]] = (kind, m)
            tracks, seen = [], {}
            for ti, t in enumerate(d.get("tracks") or []):
                k = seen[t["type"]] = seen.get(t["type"], -1) + 1
                dn = DEFAULT_NAMES.get(t["type"], [])
                name = (t.get("name") or "").strip() or (dn[k] if k < len(dn) else f"{t['type'].upper()} {k + 1}")
                segs = sorted(t.get("segments") or [], key=lambda s: s["target_timerange"]["start"])
                tracks.append({"i": ti, "name": name, "type": t["type"], "hidden": bool(t.get("attribute", 0) & 1), "segs": segs})
            cc = d.get("canvas_config") or {}
            self._docs[tl] = {"d": d, "mats": mats, "tracks": tracks, "CW": cc.get("width", 1080), "CH": cc.get("height", 1920),
                              "frames": us2f(d.get("duration") or 0)}
        return self._docs[tl]

    def mat(self, tl, s):
        return self.doc(tl)["mats"].get(s["material_id"], ("?", {}))

    def track(self, tl, name):
        return [x for x in self.doc(tl)["tracks"] if x["name"] == name]

    def vo_tracks(self, tl):
        D = self.doc(tl)
        out = [x for x in D["tracks"] if x["type"] == "audio" and x["name"] == "VO"]
        if not out:
            out = [x for x in D["tracks"] if x["type"] == "audio" and any(
                "\\audio_segments\\" in real(self.dir, self.mat(tl, s)[1].get("path", "")).lower().replace("/", "\\") for s in x["segs"])]
        return out

    def offsets(self):
        """Each timeline's body offset: frame f of BODY is frame f + off there (hook timelines = hook + the same body)."""
        if self._off is None:
            self._off = {}
            body = next((n for n in self.order if n.upper() == "BODY"), None)
            if body:
                def arl(tl):
                    tr = self.track(tl, "A-ROLL") or [x for x in self.doc(tl)["tracks"] if x["type"] == "video"][:1]
                    return [(us2f(s["target_timerange"]["start"]), (s.get("source_timerange") or {}).get("start", 0),
                             s["target_timerange"]["duration"]) for s in (tr[0]["segs"] if tr else [])]
                B = arl(body)
                for n in self.order:
                    if n == body:
                        self._off[n] = 0
                        continue
                    T, k0 = arl(n), None
                    for k in range(len(T)):
                        if all(k + j < len(T) and abs(T[k + j][1] - B[j][1]) < 2000 and abs(T[k + j][2] - B[j][2]) < 2000
                               for j in range(min(3, len(B)))):
                            k0 = k
                            break
                    self._off[n] = None if k0 is None or not B else T[k0][0] - B[0][0]
        return self._off

    def index(self):
        if self._idx is None:
            p = os.path.join(self.prev, "index.json")
            self._idx = json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else {}
        return self._idx

    def preview(self, tl):
        t = (self.index().get("timelines") or {}).get(tl) or {}
        p = os.path.join(self.prev, t.get("file") or f"{tl}.mp4")
        if not os.path.isfile(p):
            sys.exit(f"no preview for {tl}: {p} (render it with PEEAK\\review_render.py)")
        return p

    def items(self, tl):
        """What the preview drew (index.json), else the project's own items."""
        t = (self.index().get("timelines") or {}).get(tl)
        if t and t.get("items") is not None:
            return t["items"]
        return RR.Timeline(tl, self.file(tl), 0.5).items

    def on_screen(self, tl, f, tracks=("A-ROLL", "B-ROLL", "POP-UP", "EMOJI", "HOOK", "CAPTIONS")):
        out = []
        for it in self.items(tl):
            if it["a"] <= f < it["b"] and it["track_name"] in tracks:
                lab = it["label"] if it["track_type"] != "text" else '"' + it["label"].replace("\n", " ")[:28] + '"'
                src = f" src {it['src'] + (f - it['a']) / FPS:.2f}" if it.get("src") is not None and it["track_type"] == "video" else ""
                out.append(f"{it['track_name']} {lab}{src}")
        return out


def vsize(path):
    import cv2
    c = cv2.VideoCapture(path)
    w, h, n = int(c.get(cv2.CAP_PROP_FRAME_WIDTH)), int(c.get(cv2.CAP_PROP_FRAME_HEIGHT)), int(c.get(cv2.CAP_PROP_FRAME_COUNT))
    c.release()
    return w, h, n


def select_expr(frames):
    rs = []
    for f in sorted(set(frames)):
        if rs and f == rs[-1][1] + 1:
            rs[-1][1] = f
        else:
            rs.append([f, f])
    return "+".join(f"eq(n\\,{a})" if a == b else f"between(n\\,{a}\\,{b})" for a, b in rs)


def grab(mp4, frames, gray=False, size=None):
    """{frame: array} decoded by frame number (select on n: exact, unlike a time seek; CR-007 r4 note)."""
    frames = sorted(set(frames))
    if not frames:
        return {}
    w, h, _ = vsize(mp4)
    if size:
        w, h = size
    vf = f"select='{select_expr(frames)}'" + (f",scale={w}:{h}" if size else "")
    pix, ch = ("gray", 1) if gray else ("rgb24", 3)
    p = subprocess.run([FF, "-v", "error", "-i", mp4, "-vf", vf, "-fps_mode", "passthrough", "-frames:v", str(len(frames)),
                        "-pix_fmt", pix, "-f", "rawvideo", "-"], capture_output=True)
    a = np.frombuffer(p.stdout, np.uint8)
    n = a.size // (w * h * ch)
    a = a[:n * w * h * ch].reshape((n, h, w) if gray else (n, h, w, 3))
    return dict(zip(frames[:n], a))


def stream(mp4, a=None, b=None, gray=True, size=None):
    """Yield (frame, array) for frames a..b (inclusive; all when None), one at a time."""
    w, h, _ = vsize(mp4)
    if size:
        w, h = size
    vf = []
    if a is not None:
        vf.append(f"select='between(n\\,{a}\\,{b})'")
    if size:
        vf.append(f"scale={w}:{h}")
    cmd = [FF, "-v", "error", "-i", mp4] + (["-vf", ",".join(vf)] if vf else []) + ["-fps_mode", "passthrough"]
    if a is not None:
        cmd += ["-frames:v", str(b - a + 1)]
    ch = 1 if gray else 3
    cmd += ["-pix_fmt", "gray" if gray else "rgb24", "-f", "rawvideo", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n, f = w * h * ch, (a or 0)
    try:
        while True:
            buf = p.stdout.read(n)
            if len(buf) < n:
                break
            yield f, np.frombuffer(buf, np.uint8).reshape((h, w) if gray else (h, w, 3))
            f += 1
    finally:
        p.stdout.close()
        p.wait()


def decode_all(mp4, w=135, h=240):
    _, _, n = vsize(mp4)
    p = subprocess.run([FF, "-v", "error", "-i", mp4, "-vf", f"scale={w}:{h}", "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True)
    a = np.frombuffer(p.stdout, np.uint8)
    return a[:a.size // (w * h) * w * h].reshape(-1, h, w)


def wav_slice(path, start_us, dur_us):
    import warn_fix                  # its WAV reader (16/24/32-bit, mono mix); imported late: it pulls in quick_fix
    return warn_fix.wav_slice(path, start_us, dur_us)


def runs_of(fr):
    out = []
    for f in sorted(fr):
        if out and f == out[-1][1] + 1:
            out[-1][1] = f
        else:
            out.append([f, f])
    return out


def write_json(path, obj):
    if path:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        json.dump(obj, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("json", path)


def outdir(a):
    if not a.out:
        sys.exit("--out <folder> is needed (your output folder; never the project or the job folder)")
    os.makedirs(a.out, exist_ok=True)
    return a.out


# ---------------------------------------------------------------- boxes on the canvas
def video_box(P, tl, s, t_off):
    D = P.doc(tl)
    CW, CH = D["CW"], D["CH"]
    m = P.mat(tl, s)[1]
    sx, sy, px, py, rot, alpha, fh, fv = RR.placement(s, t_off)
    fw, fhh = RR.contain(m.get("width") or CW, m.get("height") or CH, CW, CH)
    w, h = fw * abs(sx), fhh * abs(sy)
    cx, cy = CW / 2 + px * CW / 2, CH / 2 - py * CH / 2
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), alpha


_LAYOUT = {}


def text_box(P, tl, s, t_off):
    """The visible block of a text clip in canvas px: its background box(es), else its lines (stroke included)."""
    D = P.doc(tl)
    CW, CH = D["CW"], D["CH"]
    m = P.mat(tl, s)[1]
    key = (tl, s["material_id"])
    if key not in _LAYOUT:
        _LAYOUT[key] = RR.text_layout(m, CW, CH)
    L = _LAYOUT[key]
    sx, sy, px, py, rot, alpha, fh, fv = RR.placement(s, t_off)
    cx, cy = CW / 2 + px * CW / 2, CH / 2 - py * CH / 2
    ox, oy = L["img_w"] / 2, L["img_h"] / 2
    if L["bg"] and L["boxes"]:
        x0 = min(b[0] for b in L["boxes"]); y0 = min(b[1] for b in L["boxes"])
        x1 = max(b[2] for b in L["boxes"]); y1 = max(b[3] for b in L["boxes"])
    else:
        e = L["sw"] + L["bold"]
        x0 = min(L["line_x"] or [0]) - e; x1 = max((x + w for x, w in zip(L["line_x"], L["widths"])), default=0) + e
        y0 = (L["line_y"] or [0])[0] - e; y1 = (L["line_y"] or [0])[-1] + L["lh"] + e
    return (cx + (x0 - ox) * abs(sx), cy + (y0 - oy) * abs(sy), cx + (x1 - ox) * abs(sx), cy + (y1 - oy) * abs(sy)), L


def kf_times(s):
    """Offsets from the clip's first frame (us) worth sampling: start, every keyframe, the end. CapCut times keyframes in
    SOURCE time (source_timerange.start + offset x speed, R-CAPCUT-04), so each one is mapped back to the clip first;
    one outside the clip (an old build's clip-start offsets) is never reached and isn't sampled."""
    dur = s["target_timerange"]["duration"]
    s0 = (s.get("source_timerange") or {}).get("start") or 0
    sp = float(s.get("speed") or 1.0)
    ts = {0, max(0, dur - 1)}
    for k in s.get("common_keyframes") or []:
        for x in k.get("keyframe_list") or []:
            o = (x.get("time_offset", 0) - s0) / sp
            if 0 <= o <= dur:
                ts.add(int(round(o)))
    return sorted(ts)


def kf_summary(s):
    out = []
    for k in s.get("common_keyframes") or []:
        vals = [round((x.get("values") or [0])[0], 4) for x in sorted(k.get("keyframe_list") or [], key=lambda q: q["time_offset"])]
        offs = [us2f(x["time_offset"]) for x in sorted(k.get("keyframe_list") or [], key=lambda q: q["time_offset"])]
        if vals:
            nm = k.get("property_type", "?").replace("KFType", "")
            out.append(f"{nm} " + ("static " + str(vals[0]) if len(set(vals)) == 1 else " ".join(f"@{o}:{v}" for o, v in zip(offs, vals))))
    return out


# ================================================================ dump
def cmd_dump(a):
    P = Project(a.project, a.previews)
    want_tr = [t.strip().upper() for t in (a.track or "").split(",") if t.strip()]
    off = P.offsets()
    res = {}
    for tl in P.pick(a.tl):
        D = P.doc(tl)
        print(f"== {tl}  {os.path.basename(P.file(tl))}  {D['frames']} f ({D['frames'] / FPS:.2f} s)  canvas {D['CW']}x{D['CH']}"
              f"  body offset {'+' + str(off.get(tl)) if off.get(tl) is not None else '-'}")
        rows_tl = {}
        for x in D["tracks"]:
            if want_tr and x["name"].upper() not in want_tr:
                continue
            print(f"  {x['name']} ({x['type']}, {len(x['segs'])} clips{', HIDDEN track' if x['hidden'] else ''})")
            rows = []
            for i, s in enumerate(x["segs"], 1):
                kind, m = P.mat(tl, s)
                tr, sr = s["target_timerange"], s.get("source_timerange")
                fa, fb = us2f(tr["start"]), us2f(tr["start"] + tr["duration"])
                c = s.get("clip") or {}
                r = {"n": i, "a": fa, "b": fb, "a_us": tr["start"], "dur_us": tr["duration"], "kind": kind,
                     "visible": s.get("visible", True), "volume": s.get("volume"), "speed": s.get("speed"), "seg": s.get("id")}
                line = f"    #{i:<3d} f{fa}-{fb} ({fb - fa} f)"
                if tr["start"] % 1 or abs(tr["start"] * FPS / 1e6 - fa) > 0.02 or abs((tr["start"] + tr["duration"]) * FPS / 1e6 - fb) > 0.02:
                    line += " SUBFRAME"
                    r["subframe"] = True
                if sr:
                    r["src"], r["src_end"] = round(sr["start"] / 1e6, 4), round((sr["start"] + sr["duration"]) / 1e6, 4)
                    line += f"  src {r['src']:.3f}-{r['src_end']:.3f}"
                if kind in ("videos", "audios"):
                    p = real(P.dir, m.get("path", ""))
                    r["path"] = p
                    line += f"  {os.path.basename(p)}" + ("" if os.path.isfile(p) else " MISSING")
                if c:
                    sc, t_ = c.get("scale") or {}, c.get("transform") or {}
                    r.update(scale=(sc.get("x"), sc.get("y")), pos=(t_.get("x"), t_.get("y")), rot=c.get("rotation"),
                             flip=c.get("flip"), alpha=c.get("alpha"))
                    line += f"  scale {sc.get('x', 1):.4g}" + (f"/{sc.get('y'):.4g}" if sc.get("y") != sc.get("x") else "")
                    line += f" pos ({t_.get('x', 0):.4g},{t_.get('y', 0):.4g})"
                    if c.get("rotation"):
                        line += f" rot {c['rotation']}"
                    if (c.get("flip") or {}).get("horizontal") or (c.get("flip") or {}).get("vertical"):
                        line += " FLIP" + ("H" if c["flip"].get("horizontal") else "") + ("V" if c["flip"].get("vertical") else "")
                if x["type"] in ("video", "text") and kind in ("videos", "texts"):
                    try:
                        boxes = [(video_box(P, tl, s, t)[0] if kind == "videos" else text_box(P, tl, s, t)[0]) for t in kf_times(s)]
                        bx = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
                        r["box"] = [round(v, 1) for v in bx]
                        line += f"  box x {bx[0]:.0f}..{bx[2]:.0f} y {bx[1]:.0f}..{bx[3]:.0f}"
                    except Exception as e:
                        line += f"  box ? ({e})"
                if s.get("visible") is False:
                    line += "  INVISIBLE"
                if x["type"] in ("audio", "video") and s.get("volume") is not None and (x["type"] == "audio" or s.get("volume")):
                    line += f"  vol {s.get('volume'):.3g}"
                if s.get("speed") not in (None, 1, 1.0):
                    line += f"  SPEED {s['speed']}"
                if kind == "texts":
                    try:
                        txt = json.loads(m.get("content") or "{}").get("text", "")
                    except Exception:
                        txt = m.get("recognize_text", "")
                    r["text"] = txt
                    line += "  " + json.dumps(txt.replace("\n", " / "), ensure_ascii=False)
                kfs = kf_summary(s)
                if kfs:
                    r["kf"] = kfs
                    line += "  kf: " + "; ".join(kfs)
                print(line)
                rows.append(r)
            rows_tl[x["name"]] = rows
        res[tl] = rows_tl
    write_json(a.json, res)


# ================================================================ stills
def lines_on(im, k, color=(0, 255, 255)):
    import cv2
    for y in SAFE:
        cv2.line(im, (0, int(y * k)), (im.shape[1] - 1, int(y * k)), color, 1)


def label(im, text, at_top=False):
    import cv2
    h = 16
    y0 = 0 if at_top else im.shape[0] - h
    cv2.rectangle(im, (0, y0), (im.shape[1] - 1, y0 + h - 1), (0, 0, 0), -1)
    cv2.putText(im, text[:90], (3, y0 + 12), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (255, 255, 0), 1, cv2.LINE_AA)


def plan_auto(P, tl, gate=None):
    picks = {}
    n = P.doc(tl)["frames"]

    def add(f, why):
        f = max(0, min(n - 1, int(f)))
        if why not in picks.setdefault(f, []):
            picks[f].append(why)
    add(0, "first")
    add(n - 1, "last")
    for it in P.items(tl):
        nm, x, y = it["track_name"], it["a"], it["b"]
        if nm in ("B-ROLL", "POP-UP"):
            lab = (it["label"] or "")[:18]
            add(x, f"{nm} in {lab}"); add((x + y) // 2, f"{nm} mid"); add(y - 1, f"{nm} out")
        elif nm == "HOOK":
            for f in (0, 8, 15, 22, 29):
                add(x + f, "hook 1st s")
            add(y - 1, "hook out"); add(y, "body in")
        elif nm == "EMOJI":
            add(x, "emoji in")
        elif nm == "A-ROLL":
            add((x + y) // 2, "A mid")
    for g in gate or []:
        if g.get("timeline") == tl and g.get("frame") is not None:
            add(g["frame"] - 1, f"gate {g['check']} -1"); add(g["frame"], f"gate {g['check']}")
    return picks


def plan_scoped(P, tl, diff):
    picks = {}
    n = P.doc(tl)["frames"]

    def add(f, why):
        if 0 <= f < n:
            f = int(f)
        elif f >= n:
            f = n - 1
        else:
            return
        if why not in picks.setdefault(f, []):
            picks[f].append(why)
    add(0, "first")
    add(n - 1, "last")
    t = (diff.get("timelines") or {}).get(tl) or {}
    for x, y in t.get("spans") or []:
        add(x - FPS, "1 s before"); add(x, "change first"); add((x + y - 1) // 2, "change mid"); add(y - 1, "change last"); add(y - 1 + FPS, "1 s after")
    for c in t.get("changes") or []:
        if c.get("frames") and "shift" not in c and c.get("track") not in ("-", None):
            x, y = c["frames"]
            add(x - 1, f"{c['track']} #{c.get('clip')} in -1"); add(x, f"{c['track']} #{c.get('clip')} in")
            add(y - 1, f"{c['track']} #{c.get('clip')} out"); add(y, f"{c['track']} #{c.get('clip')} out +1")
    return picks


def cmd_stills(a):
    import cv2
    P = Project(a.project, a.previews)
    out = outdir(a)
    tls = P.pick(a.tl)
    gate = json.load(open(a.gate, encoding="utf-8")).get("findings") if a.gate else None
    diff = json.load(open(a.diff, encoding="utf-8")) if a.diff else None
    if a.plan == "scoped" and not diff:
        sys.exit("--plan scoped needs --diff <round>\\diff.json")
    off = P.offsets()
    zoom = [float(v) for v in a.zoom.split(",")] if a.zoom else None
    allrows = []
    for tl in tls:
        n = P.doc(tl)["frames"]
        if a.plan == "auto":
            picks = plan_auto(P, tl, gate)
        elif a.plan == "scoped":
            picks = plan_scoped(P, tl, diff)
        else:
            picks = {}
            src_tl = next((t for t in P.order if a.inn and t.upper() == a.inn.upper()), None)
            if a.inn and (src_tl is None or off.get(src_tl) is None or off.get(tl) is None):
                print(f"  {tl}: no body offset against {a.inn}, skipped")
                continue
            for f in frames_spec(a.f):
                g = f - off[src_tl] + off[tl] if a.inn else f
                if 0 <= g < n:
                    picks.setdefault(g, []).append(f"{src_tl} f{f}" if a.inn and src_tl != tl else "asked")
        if not picks:
            continue
        mp4 = P.preview(tl)
        imgs = grab(mp4, list(picks))
        k = None
        tiles = []
        for f in sorted(picks):
            if f not in imgs:
                print(f"  {tl} f{f}: not in the preview (it has fewer frames)")
                continue
            rgb = imgs[f]
            k = rgb.shape[0] / P.doc(tl)["CH"]
            g = rgb.mean(axis=2)
            bgr = np.ascontiguousarray(rgb[:, :, ::-1])
            if not a.no_lines:
                lines_on(bgr, k)
            what = P.on_screen(tl, f)
            plain = bgr.copy()
            label(bgr, f"{tl} f{f} {tc(f)} | {', '.join(picks[f])[:40]}")
            p = os.path.join(out, f"{tl}_f{f:05d}.png")
            cv2.imwrite(p, bgr)
            row = {"timeline": tl, "frame": f, "tc": tc(f), "why": picks[f], "file": p, "luma": round(float(g.mean()), 1),
                   "std": round(float(g.std()), 1), "on_screen": what}
            if zoom:
                x0, y0, x1, y1 = zoom
                cx0, cy0, cx1, cy1 = int(x0 * k), int(y0 * k), int(x1 * k), int(y1 * k)
                crop = np.ascontiguousarray(rgb[cy0:cy1, cx0:cx1, ::-1])
                z = cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
                zk = 4 * k
                for yy in range(int(np.ceil(y0 / 10) * 10), int(y1) + 1, 10):
                    yp = int((yy - y0) * zk)
                    big = yy % 50 == 0
                    cv2.line(z, (0, yp), (24 if big else 10, yp), (0, 0, 255), 1)
                    if big:
                        cv2.putText(z, str(yy), (26, yp + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 255), 1, cv2.LINE_AA)
                if not a.no_lines:
                    for yy in SAFE:
                        if y0 <= yy <= y1:
                            cv2.line(z, (0, int((yy - y0) * zk)), (z.shape[1] - 1, int((yy - y0) * zk)), (0, 255, 255), 1)
                label(z, f"{tl} f{f} zoom x{x0:.0f}-{x1:.0f} y{y0:.0f}-{y1:.0f} (canvas px)", at_top=True)
                zp = os.path.join(out, f"{tl}_f{f:05d}_zoom.png")
                cv2.imwrite(zp, z)
                row["zoom"] = zp
            allrows.append(row)
            print(f"{tl} f{f:5d} {tc(f)}  luma {row['luma']:5.1f} std {row['std']:4.1f}  [{', '.join(picks[f])}]  {' | '.join(what)}")
            if a.sheet:
                th = cv2.resize(plain, (270, 480), interpolation=cv2.INTER_AREA)
                label(th, f"{tl} f{f} {', '.join(picks[f])}"[:44])
                tiles.append(th)
        if a.sheet and tiles:
            for s0 in range(0, len(tiles), 24):
                ch = tiles[s0:s0 + 24]
                cols = 6
                rows_n = (len(ch) + cols - 1) // cols
                sheet = np.full((rows_n * 484, cols * 274, 3), 40, np.uint8)
                for i, th in enumerate(ch):
                    r_, c_ = divmod(i, cols)
                    sheet[r_ * 484:r_ * 484 + 480, c_ * 274:c_ * 274 + 270] = th
                sp = os.path.join(out, f"sheet_{tl}_{s0 // 24 + 1}.jpg")
                cv2.imwrite(sp, sheet, [cv2.IMWRITE_JPEG_QUALITY, 85])
                print(f"sheet {sp} ({len(ch)} stills)")
        if k:
            print(f"  {tl}: {len([r for r in allrows if r['timeline'] == tl])} stills, lines at preview y "
                  f"{int(SAFE[0] * k)} / {int(SAFE[1] * k)} (= {SAFE[0]} / {SAFE[1]} canvas)")
    write_json(a.json or os.path.join(out, "stills.json"), allrows)


# ================================================================ scan
def describe_run(P, tl, f0, f1):
    what = []
    for it in P.items(tl):
        if it["a"] <= f1 and it["b"] > f0 and it["track_name"] in ("B-ROLL", "POP-UP", "A-ROLL"):
            still = " (still image)" if (it["label"] or "").lower().endswith(PHOTO) else ""
            what.append(f"{it['track_name']} {it['label']}{still}")
    return what


def cmd_scan(a):
    P = Project(a.project, a.previews)
    rng = ranges_spec(a.range)[0] if a.range else None
    arr, res = {}, {}
    for tl in P.pick(a.tl):
        x = decode_all(P.preview(tl))
        arr[tl] = x
        n_tl = P.doc(tl)["frames"]
        lo, hi = (rng if rng else (0, len(x) - 1))
        hi = min(hi, len(x) - 1)
        y = x[lo:hi + 1].astype(np.int16)
        mean, std = y.mean(axis=(1, 2)), y.std(axis=(1, 2))
        diff = np.abs(y[1:] - y[:-1]).mean(axis=(1, 2)) if len(y) > 1 else np.zeros(0)
        blank = runs_of([lo + int(i) for i in np.where((mean < 12) | (std < 4))[0]])
        frozen, s0 = [], None
        for i, d in enumerate(list(diff) + [9.9]):
            if d < 0.05:
                s0 = i if s0 is None else s0
            else:
                if s0 is not None and i - s0 >= 2:
                    frozen.append((lo + s0, lo + i))
                s0 = None
        merged = []                 # runs up to 10 frames apart over the same clips are one freeze (a still clip re-encoded)
        for f0, f1 in frozen:
            if merged and f0 - merged[-1][1] <= FPS // 3 and describe_run(P, tl, f0, f1) == describe_run(P, tl, *merged[-1][:2]):
                merged[-1][1] = f1
                merged[-1][2] += 1
            else:
                merged.append([f0, f1, 1])
        frozen = merged
        singles = [lo + i + 1 for i in range(1, len(diff) - 1) if diff[i] < 0.05 and diff[i - 1] > 0.5 and diff[i + 1] > 0.5]
        r = {"frames_preview": int(len(x)), "frames_timeline": n_tl, "range": [lo, hi],
             "luma_min": round(float(mean.min()), 1), "luma_min_at": lo + int(mean.argmin()),
             "std_min": round(float(std.min()), 1), "std_min_at": lo + int(std.argmin()),
             "blank": blank, "frozen": [{"frames": [f0, f1], "n": f1 - f0 + 1, "runs": k, "on_screen": describe_run(P, tl, f0, f1)} for f0, f1, k in frozen],
             "doubled": singles}
        res[tl] = r
        ok = "" if len(x) == n_tl else f"  FRAME COUNT preview {len(x)} != timeline {n_tl}"
        print(f"{tl}: {len(x)} frames{ok}; darkest luma {r['luma_min']} @f{r['luma_min_at']}, flattest std {r['std_min']} @f{r['std_min_at']}; "
              f"blank {len(blank)} run(s), frozen {len(frozen)} run(s), doubled {len(singles)}")
        for f0, f1 in blank:
            print(f"   BLANK f{f0}-{f1}")
        for fr in r["frozen"]:
            print(f"   FROZEN f{fr['frames'][0]}-{fr['frames'][1]} ({fr['n']} f{', in ' + str(fr['runs']) + ' runs' if fr['runs'] > 1 else ''}): {' | '.join(fr['on_screen'])}")
        for f in singles:
            print(f"   DOUBLED f{f} (same as f{f - 1}, moving either side): {' | '.join(P.on_screen(tl, f, ('A-ROLL', 'B-ROLL', 'POP-UP')))}")
    if a.vs_body:
        off = P.offsets()
        body = next((t for t in P.order if t.upper() == "BODY"), None)
        if body and body not in arr:
            arr[body] = decode_all(P.preview(body))
        for tl in [t for t in arr if t != body]:
            o = off.get(tl)
            if body is None or o is None:
                print(f"vs BODY {tl}: no body offset")
                continue
            B, T = arr[body].astype(np.int16), arr[tl].astype(np.int16)
            nb = min(len(B), len(T) - o)
            md, bk = [], []
            for f in range(nb):
                d = np.abs(T[f + o] - B[f])
                md.append(float(d.mean()))
                bk.append(float(d[:240, :135].reshape(8, 30, 5, 27).mean(axis=(1, 3)).max()))
            md, bk = np.array(md), np.array(bk)
            bad = runs_of([int(f) for f in np.where(bk > 12)[0]])
            res.setdefault("vs_body", {})[tl] = {"offset": o, "frames": nb, "median": round(float(np.median(md)), 2),
                                                 "max": round(float(md.max()), 2), "block_max": round(float(bk.max()), 1),
                                                 "block_max_at_body": int(bk.argmax()), "differ": bad}
            print(f"vs BODY {tl} (+{o}): {nb} frames, mean diff median {np.median(md):.2f} max {md.max():.2f}, largest 5x8-block diff "
                  f"{bk.max():.1f} at BODY f{int(bk.argmax())}; frames over 12: {len(bad)} run(s)")
            for f0, f1 in bad[:20]:
                print(f"   DIFFER BODY f{f0}-{f1} = {tl} f{f0 + o}-{f1 + o}: {' | '.join(P.on_screen(tl, f0 + o))}")
    if a.vs:
        for tl in list(arr):
            if tl == "vs_body":
                continue
            other = os.path.join(a.vs, f"{tl}.mp4")
            if not os.path.isfile(other):
                print(f"vs {a.vs}: no {tl}.mp4")
                continue
            O = decode_all(other).astype(np.int16)
            T = arr[tl].astype(np.int16)
            nn = min(len(O), len(T))
            bk = np.array([float(np.abs(T[f] - O[f])[:240, :135].reshape(8, 30, 5, 27).mean(axis=(1, 3)).max()) for f in range(nn)])
            bad = runs_of([int(f) for f in np.where(bk > 12)[0]])
            note = "" if len(O) == len(T) else f" (frame counts differ: {len(T)} vs {len(O)}, so frames after a trim misalign)"
            res.setdefault("vs", {})[tl] = {"frames": nn, "differ": bad, "outside_max": round(float(np.delete(bk, [f for r in bad for f in range(r[0], r[1] + 1)]).max()) if nn - sum(r[1] - r[0] + 1 for r in bad) > 0 else 0, 1)}
            print(f"vs other render {tl}: {nn} frames{note}; changed (5x8-block diff over 12): {len(bad)} run(s); elsewhere at most {res['vs'][tl]['outside_max']}")
            for f0, f1 in bad[:20]:
                print(f"   CHANGED f{f0}-{f1}: {' | '.join(P.on_screen(tl, f0))}")
    write_json(a.json, res)


# ================================================================ edges
def cmd_edges(a):
    P = Project(a.project, a.previews)
    res = []
    for tl in P.pick(a.tl):
        D = P.doc(tl)
        CW, CH = D["CW"], D["CH"]
        vids = [(x, s) for x in D["tracks"] if x["type"] == "video" and not x["hidden"] for s in x["segs"] if s.get("visible", True)]
        if a.f:
            want = ranges_spec(a.f)
        else:
            want = [(us2f(s["target_timerange"]["start"]), us2f(s["target_timerange"]["start"] + s["target_timerange"]["duration"]) - 1)
                    for x in P.track(tl, "A-ROLL") for s in x["segs"]]
        mp4 = P.preview(tl)
        # the preview's outer 2 px, every wanted frame, in one decoding pass
        strips = {}
        if want:
            lo, hi = min(r_[0] for r_ in want), max(r_[1] for r_ in want)
            need = set(f for f0, f1 in want for f in range(f0, f1 + 1))
            for f, g in stream(mp4, lo, hi, gray=True):
                if f in need:
                    cols = (g[:, :2], g[:, -2:], g[:2, :], g[-2:, :])
                    strips[f] = [float(c.mean()) for c in cols] + [max(float((c < 16).mean()) for c in cols)]
        for f0, f1 in want:
            # the project: the picture (topmost clip covering 90 %+ of the canvas) and its edges, every frame
            gaps = {"left": 0.0, "top": 0.0, "right": 0.0, "bottom": 0.0}
            clips = set()
            for f in range(f0, f1 + 1):
                best = None
                for x, s in vids:
                    sa, sb = us2f(s["target_timerange"]["start"]), us2f(s["target_timerange"]["start"] + s["target_timerange"]["duration"])
                    if not (sa <= f < sb) or P.mat(tl, s)[0] != "videos":
                        continue
                    (x0, y0, x1, y1), al = video_box(P, tl, s, (f - sa) / FPS * 1e6)
                    if al < 0.05:
                        continue
                    if (min(x1, CW) - max(x0, 0)) * (min(y1, CH) - max(y0, 0)) >= 0.9 * CW * CH:
                        key = (s.get("track_render_index", x["i"]), s.get("render_index", 0))
                        if best is None or key >= best[0]:
                            best = (key, (x0, y0, x1, y1), x["name"], sa)
                if best:
                    x0, y0, x1, y1 = best[1]
                    clips.add(f"{best[2]} f{best[3]}")
                    gaps["left"] = max(gaps["left"], x0); gaps["top"] = max(gaps["top"], y0)
                    gaps["right"] = max(gaps["right"], CW - x1); gaps["bottom"] = max(gaps["bottom"], CH - y1)
            # the preview: outer 2 px
            got = [strips[f] for f in range(f0, f1 + 1) if f in strips]
            nfr = len(got)
            L, R, T, B = [min((g_[i] for g_ in got), default=float("nan")) for i in range(4)]
            dk = max((g_[4] for g_ in got), default=float("nan"))
            short = {k: round(v, 1) for k, v in gaps.items() if v > 0.5}
            r = {"timeline": tl, "frames": [f0, f1], "picture": sorted(clips), "canvas_gap_px": short,
                 "preview_min_luma": {"left": round(L, 1), "right": round(R, 1), "top": round(T, 1), "bottom": round(B, 1)},
                 "dark_share_max": round(dk, 3), "frames_read": nfr}
            res.append(r)
            flag = ("GAP " + " ".join(f"{k} {v:.1f} px" for k, v in short.items())) if short else "covers the canvas"
            print(f"{tl} f{f0}-{f1}: {flag}; preview edges min luma L {L:.1f} R {R:.1f} T {T:.1f} B {B:.1f}, darkest share {dk:.3f}"
                  f"{'  (look: dark edge)' if dk > 0.25 or min(L, R, T, B) < 16 else ''}")
    write_json(a.json, res)


# ================================================================ safe (4:5 boxes)
def cmd_safe(a):
    P = Project(a.project, a.previews)
    top, bot = SAFE
    res, n_checked = [], 0
    for tl in P.pick(a.tl):
        D = P.doc(tl)
        CW, CH = D["CW"], D["CH"]
        for x in D["tracks"]:
            if x["hidden"] or x["type"] not in ("video", "text"):
                continue
            for i, s in enumerate(x["segs"], 1):
                if s.get("visible") is False:
                    continue
                kind, m = P.mat(tl, s)
                fa = us2f(s["target_timerange"]["start"])
                try:
                    if kind == "texts":
                        boxes = [text_box(P, tl, s, t)[0] for t in kf_times(s)]
                    elif kind == "videos":
                        boxes = [video_box(P, tl, s, t)[0] for t in kf_times(s)]
                        b0 = boxes[0]
                        if (min(b0[2], CW) - max(b0[0], 0)) * (min(b0[3], CH) - max(b0[1], 0)) >= 0.9 * CW * CH:
                            continue                       # a full-canvas picture: its subject is for the stills / headroom_check
                    else:
                        continue
                except Exception as e:
                    print(f"{tl} {x['name']} #{i} f{fa}: box not worked out ({e})")
                    continue
                n_checked += 1
                y0, y1 = min(b[1] for b in boxes), max(b[3] for b in boxes)
                x0, x1 = min(b[0] for b in boxes), max(b[2] for b in boxes)
                over_t, over_b = top - y0, y1 - bot
                off_x = max(0 - x0, x1 - CW)
                lab = ""
                if kind == "texts":
                    try:
                        lab = json.loads(m.get("content") or "{}").get("text", "")
                    except Exception:
                        lab = m.get("recognize_text", "")
                    lab = '"' + lab.replace("\n", " / ")[:40] + '"'
                else:
                    lab = os.path.basename(m.get("path", ""))
                r = {"timeline": tl, "track": x["name"], "clip": i, "frame": fa, "tc": tc(fa), "what": lab,
                     "box": [round(v, 1) for v in (x0, y0, x1, y1)], "over_top_px": round(max(0, over_t), 1),
                     "over_bottom_px": round(max(0, over_b), 1), "off_canvas_x_px": round(max(0, off_x), 1)}
                bad = over_t > 0.5 or over_b > 0.5 or off_x > 0.5
                r["crosses"] = bad
                if bad or a.all:
                    res.append(r)
                    why = []
                    if over_t > 0.5:
                        why.append(f"{over_t:.0f} px over the top line {top}")
                    if over_b > 0.5:
                        why.append(f"{over_b:.0f} px under the bottom line {bot}")
                    if off_x > 0.5:
                        why.append(f"{off_x:.0f} px off the canvas side")
                    print(f"{'CROSS' if bad else 'ok   '} {tl} {x['name']} #{i} f{fa} {tc(fa)} {lab}: y {y0:.0f}..{y1:.0f} x {x0:.0f}..{x1:.0f}"
                          + (f"  {'; '.join(why)}" if why else ""))
    print(f"{n_checked} boxes checked (captions, hook, emoji, pop-ups, smaller clips) against y {top}-{bot}; "
          f"{sum(1 for r in res if r['crosses'])} cross. Text boxes come from peeak.'s stand-in layout: a crossing under ~4 px needs a still.")
    write_json(a.json, res)


# ================================================================ the voice as CapCut plays it
_VO = {}


def vo_mix(P, tl):
    if tl in _VO:
        return _VO[tl]
    D = P.doc(tl)
    clips = []
    for x in P.vo_tracks(tl):
        for s in x["segs"]:
            p = real(P.dir, P.mat(tl, s)[1].get("path", ""))
            sr_ = s.get("source_timerange") or {"start": 0, "duration": s["target_timerange"]["duration"]}
            clips.append({"seg": s, "path": p, "a": us2f(s["target_timerange"]["start"]),
                          "b": us2f(s["target_timerange"]["start"] + s["target_timerange"]["duration"]),
                          "t0_us": s["target_timerange"]["start"], "dur_us": s["target_timerange"]["duration"],
                          "src_us": sr_["start"], "vol": float(s.get("volume", 1.0) or 0)})
    clips.sort(key=lambda c: c["t0_us"])
    vo, sr = None, None
    for c in clips:
        if not c["path"].lower().endswith(".wav") or not os.path.isfile(c["path"]):
            c["missing"] = True
            continue
        x, r = wav_slice(c["path"], c["src_us"], c["dur_us"])
        if x is None:
            c["missing"] = True
            continue
        if sr is None:
            sr = r
            vo = np.zeros(int((D["d"].get("duration") or 0) / 1e6 * sr) + sr)
        if r != sr:
            c["rate"] = r
            continue
        t0 = int(round(c["t0_us"] / 1e6 * sr))
        seg = x * c["vol"]
        vo[t0:t0 + len(seg)] += seg[:max(0, len(vo) - t0)]
        c["peak"] = float(np.abs(seg).max()) if len(seg) else 0.0
        c["sr"] = r
    if vo is not None:
        vo = vo[:int((D["d"].get("duration") or 0) / 1e6 * sr)]
    _VO[tl] = (vo, sr, clips)
    return _VO[tl]


def env10(x, sr):
    w = int(sr * 0.01)
    n = len(x) // w
    return 20 * np.log10(np.sqrt(np.mean(np.square(x[:n * w].reshape(n, w)), axis=1)) + 1e-9) if n else np.zeros(0)


def quiet_thr(e):
    """The level under which a 10 ms step counts as quiet: pause.silence_db on a clean take, but never above the take's own
    floor + 4 dB (a noisy room: CR-007's kitchen sits at -35 dB) and always 22 dB under the speech (whispered takes, C-92)."""
    sp = e[e > -90]
    if not len(sp):
        return SIL_DB, None, None
    p2, p90 = float(np.percentile(sp, 2)), float(np.percentile(sp, 90))
    return min(p90 - 22, max(SIL_DB, p2 + 4)), p2, p90


def cmd_joins(a):
    P = Project(a.project, a.previews)
    rng = ranges_spec(a.f)[0] if a.f else None
    res = []
    for tl in P.pick(a.tl or "BODY"):
        vo, sr, clips = vo_mix(P, tl)
        if vo is None:
            print(f"{tl}: no VO clips with WAV files")
            continue
        d2 = np.abs(vo[2:] - 2 * vo[1:-1] + vo[:-2])
        w10, w33 = int(sr * .01), int(sr * .033)
        ar = [s for x in P.track(tl, "A-ROLL") for s in x["segs"]]
        ar_by_start = {us2f(s["target_timerange"]["start"]): s for s in ar}
        ar_by_end = {us2f(s["target_timerange"]["start"] + s["target_timerange"]["duration"]): s for s in ar}
        e = env10(vo, sr)
        thr = quiet_thr(e)[0]
        print(f"== {tl}: {len(clips)} VO clips, {sr} Hz  (jump = the gate's second-difference test: CLICK? when over 6x the "
              f"10 ms around it and over 0.03; levels dBFS rms over 33 ms)")
        for c0, c1 in zip(clips, clips[1:]):
            f = c1["a"]
            if rng and not (rng[0] <= f <= rng[1]):
                continue
            row = {"timeline": tl, "frame": f, "tc": tc(f), "left": os.path.basename(c0["path"]), "right": os.path.basename(c1["path"])}
            gap_us = c1["t0_us"] - (c0["t0_us"] + c0["dur_us"])
            row["gap_ms"] = round(gap_us / 1000, 1)
            j = int(round(c1["t0_us"] / 1e6 * sr)) - 2
            if w10 <= j < len(d2) - w10:
                at = float(d2[j - 1:j + 3].max())
                ref = float(np.percentile(np.r_[d2[j - w10:j - 3], d2[j + 4:j + w10]], 99.5))
                row.update(jump=round(at, 4), normal=round(ref, 4), click=bool(at > 6 * ref and at > 0.03))
                row["step"] = round(float(vo[j + 2] - vo[j + 1]), 4)
            js = j + 2
            row["tail_db"] = round(db(vo[max(0, js - w33):js]), 1)
            row["head_db"] = round(db(vo[js:js + w33]), 1)
            # inside each file: the handle past the left clip's out, before the right clip's in
            if not c0.get("missing"):
                xh, _ = wav_slice(c0["path"], c0["src_us"] + c0["dur_us"], 33000)
                row["past_out_db"] = round(db((xh if xh is not None else np.zeros(0)) * c0["vol"]), 1)
            if not c1.get("missing"):
                xb, _ = wav_slice(c1["path"], max(0, c1["src_us"] - 33000), min(33000, c1["src_us"]))
                row["before_in_db"] = round(db((xb if xb is not None else np.zeros(0)) * c1["vol"]), 1)
            # quiet at the edges (10 ms steps under quiet_thr)
            def quiet_ms(fa, fb, rev):
                i0, i1 = int(fa / FPS * 100), int(fb / FPS * 100)
                seg = e[i0:i1]
                if not len(seg):
                    return 0
                k = 0
                for v in (seg[::-1] if rev else seg):
                    if v < thr:
                        k += 1
                    else:
                        break
                return k * 10
            row["tail_quiet_ms"] = quiet_ms(c0["a"], c0["b"], True)
            row["head_quiet_ms"] = quiet_ms(c1["a"], c1["b"], False)
            row["peak_dbfs"] = round(20 * np.log10(c1.get("peak", 0) + 1e-9), 1)
            # the picture at the join
            s0, s1 = ar_by_end.get(f), ar_by_start.get(f)
            if s0 is not None and s1 is not None and s0.get("source_timerange") and s1.get("source_timerange"):
                same = P.mat(tl, s0)[1].get("path") == P.mat(tl, s1)[1].get("path")
                g = (s1["source_timerange"]["start"] - (s0["source_timerange"]["start"] + s0["source_timerange"]["duration"])) * FPS / 1e6
                row["picture_src_gap_f"] = round(g, 2) if same else None
                row["picture"] = ("continuous" if abs(g) < 0.5 else "STUTTER (repeats)" if g < 0 else "JITTER?" if g <= 3.5 else "cut") if same else "other file"
            elif s1 is None:
                row["picture"] = "no A-roll cut here"
            res.append(row)
            print(f"{tl} f{f:5d} {tc(f)} {row['left']:>10s}|{row['right']:<10s} "
                  + (f"jump {row['jump']:.3f}/{row['normal']:.3f} x{row['jump'] / max(row['normal'], 1e-6):4.1f}{' CLICK?' if row['click'] else '       '} " if 'jump' in row else "jump - ")
                  + f"step {row.get('step', 0):+.3f}  tail {row['tail_db']:6.1f} q{row['tail_quiet_ms']:3d}ms | head {row['head_db']:6.1f} q{row['head_quiet_ms']:3d}ms  "
                  + f"past-out {row.get('past_out_db', float('nan')):6.1f} before-in {row.get('before_in_db', float('nan')):6.1f}  peak {row['peak_dbfs']:5.1f}"
                  + (f"  gap {row['gap_ms']} ms" if abs(row["gap_ms"]) > 0.5 else "")
                  + f"  picture: {row.get('picture', '-')}" + (f" {row['picture_src_gap_f']:+.2f} f" if row.get("picture_src_gap_f") not in (None,) and row.get("picture") != "continuous" else ""))
        if clips and not rng:
            pk = max((c.get("peak", 0) for c in clips), default=0)
            print(f"   {tl}: quiet = under {thr:.1f} dBFS; highest VO clip peak {20 * np.log10(pk + 1e-9):.1f} dBFS; mixed track peak {20 * np.log10(float(np.abs(vo).max()) + 1e-9):.1f} dBFS")
    write_json(a.json, res)


# ================================================================ band strip
def bands(x, sr, step=0.01, win=0.02, f0=True):
    n, h = int(win * sr), int(step * sr)
    fr = np.fft.rfftfreq(n, 1 / sr)
    hw = np.hanning(n)
    rows = []
    for i in range(0, max(0, len(x) - n) + 1, h):
        seg = x[i:i + n]
        if len(seg) < n:
            break
        F = np.abs(np.fft.rfft(seg * hw)) ** 2 / (n * n) * 4
        b = lambda lo, hi: float(10 * np.log10(F[(fr >= lo) & (fr < hi)].sum() + 1e-12))
        rms = float(10 * np.log10(np.mean(seg ** 2) + 1e-12))
        p0 = 0.0
        if f0 and rms > -50:
            s = seg - seg.mean()
            ac = np.correlate(s, s, "full")[n - 1:]
            lo_l, hi_l = int(sr / 400), int(sr / 75)
            if ac[0] > 0:
                k = lo_l + int(np.argmax(ac[lo_l:hi_l]))
                if ac[k] / ac[0] > 0.45:
                    p0 = sr / k
        rows.append(((i + n / 2) / sr, rms, b(100, 1000), b(1000, 4000), b(4000, 10000), p0))
    return rows


def strip_png(path, x, sr, t0, marks, title):
    import cv2
    nfft, hop = 1024, max(1, int(sr * 0.005))
    hw = np.hanning(nfft)
    cols = [np.abs(np.fft.rfft(x[i:i + nfft] * hw)) for i in range(0, max(1, len(x) - nfft), hop)]
    if not cols:
        return
    Sg = 20 * np.log10(np.array(cols).T + 1e-9)
    fr = np.fft.rfftfreq(nfft, 1 / sr)
    Sg = Sg[fr <= 11000][::-1]
    Sg = np.clip((Sg - (Sg.max() - 80)) / 80 * 255, 0, 255).astype(np.uint8)
    W = max(600, Sg.shape[1] * 2)
    spec = cv2.applyColorMap(cv2.resize(Sg, (W, 300), interpolation=cv2.INTER_LINEAR), cv2.COLORMAP_MAGMA)
    wav_im = np.full((140, W, 3), 20, np.uint8)
    nb = W
    edges = np.linspace(0, len(x), nb + 1).astype(int)
    pk = max(1e-6, float(np.abs(x).max()))
    for i in range(nb):
        s = x[edges[i]:max(edges[i] + 1, edges[i + 1])]
        if len(s):
            y0, y1 = int(70 - s.max() / pk * 66), int(70 - s.min() / pk * 66)
            cv2.line(wav_im, (i, y0), (i, y1), (200, 220, 120), 1)
    im = np.vstack([wav_im, spec, np.full((40, W, 3), 0, np.uint8)])
    dur = len(x) / sr
    X = lambda t: int((t - t0) / dur * (W - 1))
    f_first = int(np.ceil(t0 * FPS))
    for f in range(f_first, int((t0 + dur) * FPS) + 1):
        xx = X(f / FPS)
        big = f % 10 == 0
        cv2.line(im, (xx, 440), (xx, 446 if not big else 452), (180, 180, 180), 1)
        if big:
            cv2.putText(im, f"f{f}", (xx + 2, 466), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (180, 180, 180), 1, cv2.LINE_AA)
    colors = {"J": (0, 0, 255), "C": (0, 255, 255), "IN": (0, 255, 0), "OUT": (0, 255, 0), "M": (255, 0, 255)}
    for t, kind, txt in marks:
        if t0 <= t <= t0 + dur:
            xx = X(t)
            cv2.line(im, (xx, 0), (xx, 440), colors.get(kind, (255, 255, 255)), 1)
            cv2.putText(im, f"{kind} {txt}"[:24], (xx + 2, 12 + 12 * {"J": 0, "C": 1, "M": 1}.get(kind, 2)), cv2.FONT_HERSHEY_SIMPLEX, 0.35, colors.get(kind, (255, 255, 255)), 1, cv2.LINE_AA)
    cv2.putText(im, title[:110], (4, 480), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1, cv2.LINE_AA)
    im = np.vstack([im, np.zeros((6, W, 3), np.uint8)])
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    cv2.imwrite(path, im)
    print("png", path)


def cmd_bandstrip(a):
    marks, clip_frame0 = [], None
    if os.path.isfile(a.src) and a.src.lower().endswith(".wav"):
        if not a.t:
            sys.exit("--t a-b (seconds in the file) is needed with a WAV")
        t0, t1 = [float(v) for v in a.t.split("-")]
        x, sr = wav_slice(a.src, t0 * 1e6, (t1 - t0) * 1e6)
        title = f"{os.path.basename(a.src)} {t0:.3f}-{t1:.3f} s (file time)"
        tl_time = False
    else:
        P = Project(a.src, a.previews)
        tl = P.pick(a.tl or "BODY")[0]
        vo, sr, clips = vo_mix(P, tl)
        if a.clip:
            c = clips[int(a.clip) - 1]
            pad = float(a.pad)
            s0 = max(0.0, c["src_us"] / 1e6 - pad)
            s1 = (c["src_us"] + c["dur_us"]) / 1e6 + pad
            x, sr = wav_slice(c["path"], s0 * 1e6, (s1 - s0) * 1e6)
            x = x * (c["vol"] or 1.0)
            t0, t1 = s0, s1
            marks += [(c["src_us"] / 1e6, "IN", f"f{c['a']}"), ((c["src_us"] + c["dur_us"]) / 1e6, "OUT", f"f{c['b']}")]
            clip_frame0 = (c["a"], c["src_us"] / 1e6)
            title = f"{tl} VO clip {a.clip} {os.path.basename(c['path'])} file {t0:.3f}-{t1:.3f} s (used {c['src_us'] / 1e6:.3f}-{(c['src_us'] + c['dur_us']) / 1e6:.3f}, f{c['a']}-{c['b']}), handles {pad} s"
            tl_time = False
        else:
            if a.f:
                fa, fb = ranges_spec(a.f)[0]
                t0, t1 = fa / FPS, (fb + 1) / FPS
            elif a.t:
                t0, t1 = [float(v) for v in a.t.split("-")]
            else:
                sys.exit("give --f a-b, --t a-b or --clip N")
            if a.preview:
                p = subprocess.run([FF, "-v", "error", "-i", P.preview(tl), "-ss", f"{t0:.4f}", "-t", f"{t1 - t0:.4f}", "-vn", "-ac", "1",
                                    "-ar", "48000", "-f", "f32le", "-"], capture_output=True)
                x, sr = np.frombuffer(p.stdout, np.float32).astype(np.float64), 48000
                src = "preview audio (AAC stand-in)"
            else:
                x = vo[int(t0 * sr):int(t1 * sr)]
                src = "the voice clips mixed as CapCut plays them"
            for c in clips:
                if t0 <= c["t0_us"] / 1e6 <= t1:
                    marks.append((c["t0_us"] / 1e6, "J", os.path.basename(c["path"])))
            for tr in P.track(tl, "CAPTIONS"):
                for s in tr["segs"]:
                    ts = s["target_timerange"]["start"] / 1e6
                    if t0 <= ts <= t1:
                        try:
                            txt = json.loads(P.mat(tl, s)[1].get("content") or "{}").get("text", "")
                        except Exception:
                            txt = ""
                        marks.append((ts, "C", txt.split()[0] if txt.split() else ""))
            title = f"{tl} {t0:.3f}-{t1:.3f} s (f{t0 * FPS:.0f}-f{t1 * FPS:.0f}), {src}"
            tl_time = True
    for m in (a.mark or "").split(","):
        if m.strip():
            marks.append((float(m), "M", m))
    marks.sort()
    print(title)
    print("     t   frame     rms    low    mid   hiss    f0   (dB: low 100-1000 Hz, mid 1-4 kHz, hiss 4-10 kHz; f0 0 = unvoiced)")
    mi = 0
    rows = []
    for t, rms, lo, mid, hi, p0 in bands(x, sr, float(a.step)):
        tt = t0 + t
        if tl_time:
            fr = tt * FPS
        elif clip_frame0:
            fr = clip_frame0[0] + (tt - clip_frame0[1]) * FPS
        else:
            fr = tt * FPS
        mk = ""
        while mi < len(marks) and marks[mi][0] <= tt + float(a.step) / 2:
            mk += f"  <== {marks[mi][1]} {marks[mi][2]} @{marks[mi][0]:.3f}"
            mi += 1
        bar = "#" * max(0, int((rms + 60) / 2))
        rows.append({"t": round(tt, 3), "frame": round(fr, 1), "rms": round(rms, 1), "low": round(lo, 1), "mid": round(mid, 1), "hiss": round(hi, 1), "f0": round(p0)})
        print(f"{tt:7.3f} f{fr:7.1f} {rms:6.1f} {lo:6.1f} {mid:6.1f} {hi:6.1f} {p0:5.0f}  {bar}{mk}")
    if a.png:
        strip_png(a.png, x, sr, t0, marks, title)
    write_json(a.json, {"title": title, "marks": marks, "rows": rows})


# ================================================================ pauses
def cmd_pauses(a):
    P = Project(a.project, a.previews)
    res = []
    for tl in P.pick(a.tl or "BODY"):
        vo, sr, clips = vo_mix(P, tl)
        if vo is None:
            continue
        e = env10(vo, sr)
        thr, p2, p90 = quiet_thr(e)
        joins = sorted({c["a"] for c in clips[1:]})
        ar = sorted([s_ for x in P.track(tl, "A-ROLL") for s_ in x["segs"]], key=lambda q: q["target_timerange"]["start"])
        seamless = set()           # A-roll joins where the same take runs on (no source frames skipped): a pause there is in the speech
        for s0, s1 in zip(ar, ar[1:]):
            r0, r1 = s0.get("source_timerange"), s1.get("source_timerange")
            if r0 and r1 and P.mat(tl, s0)[1].get("path") == P.mat(tl, s1)[1].get("path") and                     abs((r1["start"] - r0["start"] - r0["duration"]) * FPS / 1e6) < 0.5:
                seamless.add(us2f(s1["target_timerange"]["start"]))
        q = e < thr
        i, n_found = 0, 0
        print(f"== {tl}: quiet = 10 ms rms under {thr:.1f} dBFS (pause.silence_db {SIL_DB}; floor {p2:.1f}, speech {p90:.1f}), runs of {CUT_MIN} s or more")
        while i < len(q):
            if not q[i]:
                i += 1
                continue
            j = i
            while j < len(q) and q[j]:
                j += 1
            if (j - i) / 100 >= CUT_MIN - 1e-9:
                fa, fb = i / 100 * FPS, j / 100 * FPS
                near = [f for f in joins if fa - 3 <= f <= fb + 3]
                inside = [c for c in clips if c["a"] < fa and fb < c["b"]]
                where = (f"at the SEAMLESS join f{near[0]} (the take runs on there: a pause left in the speech)" if near[0] in seamless
                         else f"at the join f{near[0]}") if near else (f"INSIDE VO clip {os.path.basename(inside[0]['path'])} (f{inside[0]['a']}-{inside[0]['b']}, "
                                                                f"file {inside[0]['src_us'] / 1e6 + (fa - inside[0]['a']) / FPS:.2f} s)" if inside else
                                                                ("lead-in" if fa < 1 else "tail" if fb >= len(q) / 100 * FPS - 1 else "between clips"))
                r = {"timeline": tl, "from_s": round(i / 100, 2), "to_s": round(j / 100, 2), "frames": [round(fa), round(fb)],
                     "len_s": round((j - i) / 100, 2), "floor_db": round(float(e[i:j].min()), 1), "where": where}
                res.append(r)
                n_found += 1
                print(f"{tl} {r['from_s']:7.2f}-{r['to_s']:7.2f} s f{r['frames'][0]}-{r['frames'][1]} {r['len_s']:.2f} s (floor {r['floor_db']} dB): {where}")
            i = j
        print(f"   {tl}: {n_found} quiet run(s); one INSIDE a clip is a pause left in (R-CUT-01) unless it is a held word: check its band strip")
    write_json(a.json, res)


# ================================================================ project (checks 1, 5, 6, 7)
def cmd_project(a):
    job = os.path.abspath(a.job)
    P = Project(a.project, a.previews)
    out = {"project": P.name, "dir": P.dir}
    # 1. CapCut running
    try:
        t = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/NH"], capture_output=True, text=True, timeout=30).stdout
        out["capcut_running"] = "capcut.exe" in t.lower()
    except Exception:
        out["capcut_running"] = None
    print(f"1. CapCut running: {'YES (the check covers the saved files only)' if out['capcut_running'] else 'no'}")
    # 5. timelines, brief, CapCut's list, name, root copy
    pj = json.load(open(os.path.join(P.dir, "Timelines", "project.json"), encoding="utf-8"))
    tls = [(t.get("name"), t.get("is_marked_delete"), t["id"]) for t in pj.get("timelines", [])]
    live = [n for n, dl, _ in tls if not dl]
    out["timelines"] = live
    brief = os.path.join(job, "_analysis", "BRIEF.md")
    btxt = open(brief, encoding="utf-8").read() if os.path.isfile(brief) else ""
    hooks = sorted({int(h) for h in re.findall(r"^\*\*Hook (\d+)\*\*", btxt, re.M)})
    want = [f"H{h}" for h in hooks] + (["BODY"] if re.search(r"^\*\*Body", btxt, re.M) or hooks else [])
    miss = [w for w in want if w not in live]
    out.update(brief_wants=want, missing=miss)
    print(f"5. timelines {', '.join(live)} ({len([1 for _, dl, _ in tls if dl])} marked deleted); the brief asks for {', '.join(want) or '?'}"
          f"{': MISSING ' + ', '.join(miss) if miss else ': all there'}")
    for n, f in P.files:
        print(f"   {n}: {os.path.basename(f)} (the file CapCut loads), written {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.path.getmtime(f)))}")
    rm = os.path.join(os.path.dirname(P.dir), "root_meta_info.json")
    ent = None
    try:
        for d in json.load(open(rm, encoding="utf-8")).get("all_draft_store", []):
            if os.path.normcase(os.path.normpath(d.get("draft_fold_path", ""))) == os.path.normcase(os.path.normpath(P.dir)):
                ent = d
    except Exception as e:
        print(f"   root_meta_info.json unreadable: {e}")
    out["in_capcut_list"] = bool(ent)
    print(f"   CapCut's list (root_meta_info.json): {'listed as ' + repr(ent.get('draft_name')) if ent else 'NOT LISTED'}")
    nm_ok = bool(re.match(r"^\S.*_[A-Z]+-\d+ .+ v\d+$", P.name))
    out["name_ok"] = nm_ok
    print(f"   name {P.name!r}: {'follows' if nm_ok else 'does NOT follow'} name.capcut ({S('name.capcut', '<batch>_<code> <Creator Name> v<N>')})")
    main = pj.get("main_timeline_id")
    for fn in ("draft_info.json", "draft_content.json"):
        r_, t_ = os.path.join(P.dir, fn), os.path.join(P.dir, "Timelines", main or "-", fn)
        if os.path.isfile(t_):
            same = os.path.isfile(r_) and open(r_, "rb").read() == open(t_, "rb").read()
            out[f"root_{fn}"] = same
            print(f"   root {fn}: {'byte-equal to the main timeline' if same else 'DIFFERS from the main timeline (or missing)'}")
    # 6. export folder and paths
    m = re.match(r"^(.*?_[A-Z]+-\d+)", P.name)
    bc = m.group(1) if m else None
    notion = None
    mm = re.search(r"\*\*Full Notion name[^*]*\*\*\s*(.+)", btxt)
    if mm:
        notion = mm.group(1).strip()
    exp = None
    if bc:
        tmpl = S("folder.export", r"Desktop\MANLY WORKS\FINAL EDITS\<MON> WORKS <YEAR>\<batch>_<code>")
        pat = os.path.join(os.path.expanduser("~"), tmpl.replace("<MON> WORKS <YEAR>", "* WORKS *").replace("<batch>_<code>", glob.escape(bc)))
        hits = sorted(glob.glob(pat), key=os.path.getmtime)
        exp = hits[-1] if hits else None
    out["export_folder"] = exp
    if exp:
        inside = sorted(os.listdir(exp))
        full = os.path.join(exp, "FULL")
        full_files = os.listdir(full) if os.path.isdir(full) else None
        mp4s = [os.path.relpath(p, exp) for p in glob.glob(os.path.join(exp, "**", "*.mp4"), recursive=True)]
        out.update(export_contents=inside, full_files=full_files, mp4s=mp4s)
        print(f"6. export folder {exp}: holds {inside}; FULL {'empty' if full_files == [] else full_files if full_files else 'MISSING'}"
              f"; MP4s {len(mp4s)}{' (run the gate with --exports)' if mp4s else ''}")
        if notion:
            nh = max([int(w[1:]) for w in want if w.startswith("H")] + [int(n[1:]) for n in live if re.match(r"H\d+$", n)] + [1])
            cands = {k: os.path.join(exp, *k.split("/"), f"{notion}_H{nh}.mp4") for k in ("REVISION/v9", "FULL", "REVISION/FULL")}
            lens = {k: len(v) for k, v in cands.items()}
            out["longest_path"] = max(lens.values())
            print(f"   longest likely export paths (H{nh}): " + ", ".join(f"{k} {v}" for k, v in lens.items())
                  + f" chars; limit path.max_chars {PATH_MAX}: {'OK' if max(lens.values()) <= PATH_MAX else 'TOO LONG'}")
        else:
            print("   no 'Full Notion name' line in BRIEF.md: export path length not worked out")
    else:
        print(f"6. export folder for {bc}: NOT FOUND under FINAL EDITS (folder.export)")
    # 7. previews current
    idx = P.index()
    out["previews"] = {}
    if not idx:
        print(f"7. previews: no index.json in {P.prev}")
    else:
        print(f"7. previews {P.prev} rendered {idx.get('rendered')}")
        for n, f in P.files:
            t = (idx.get("timelines") or {}).get(n)
            if not t:
                print(f"   {n}: NOT RENDERED")
                out["previews"][n] = "missing"
                continue
            fm = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(f)))
            cur = (t.get("source_mtime") or "") >= fm[:19]
            nfr = P.doc(n)["frames"]
            st = "current" if cur and t.get("frames") == nfr else "STALE"
            out["previews"][n] = st
            print(f"   {n}: {st} (drawn from the project as of {t.get('source_mtime')}, the file CapCut loads written {fm}; "
                  f"frames {t.get('frames')} vs {nfr})")
        for fn in ("notes.json", "decisions.json"):
            p = os.path.join(P.prev, fn)
            if not os.path.isfile(p):
                print(f"   {fn}: none")
                continue
            d = json.load(open(p, encoding="utf-8"))
            if fn == "notes.json":
                st = {}
                for nt in d:
                    st[nt.get("status")] = st.get(nt.get("status"), 0) + 1
                op = [nt for nt in d if nt.get("status") not in ("done", "answered", "dismissed")]
                out["notes"] = st
                print(f"   notes.json: {len(d)} note(s) {st}" + "".join(f"\n     OPEN {nt.get('id')} {nt.get('timeline')} f{nt.get('frame')} [{nt.get('status')}] {nt.get('text', '')[:70]!r}" for nt in op))
            else:
                items = d.items() if isinstance(d, dict) else enumerate(d)
                out["decisions"] = len(d)
                print(f"   decisions.json: {len(d)} decision(s)" + "".join(f"\n     {k}: {str(v)[:90]}" for k, v in list(items)[:30]))
    write_json(a.json, out)


# ================================================================ heads, fingerprint
def cmd_heads(a):
    out = outdir(a)
    cmd = [sys.executable, "-I" if sys.flags.isolated else "-E", "-X", "utf8", os.path.join(HERE, "headroom_check.py"), "check", a.job, a.project,
           "--sample", str(a.sample), "--out", os.path.join(out, "headroom_check.md")]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(r.stdout.rstrip())
    if r.returncode:
        print(r.stderr.strip()[-800:])
    print("report", os.path.join(out, "headroom_check.md"))
    return r.returncode


def gate_fingerprint(proj):
    """qc_project.py's own fingerprint(): its source is read and only that function is run (importing the gate would run it)."""
    src = open(os.path.join(HERE, "qc_project.py"), encoding="utf-8").read()
    fn = next((n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "fingerprint"), None)
    if fn is None:
        raise RuntimeError("qc_project.py has no fingerprint() any more: update qc_kit.py")
    ns = {"glob": glob, "hashlib": hashlib, "os": os, "PROJ": proj}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "qc_project.py:fingerprint", "exec"), ns)
    return ns["fingerprint"]()


def cmd_fingerprint(a):
    proj = RR.find_project(a.project)
    fp = gate_fingerprint(proj)
    print(f"FINGERPRINT {fp}")
    if a.expect:
        same = fp == a.expect.strip().lower()
        print("same as expected" if same else f"DIFFERS from expected {a.expect}: the project changed")
        return 0 if same else 1
    return 0


# ================================================================ main
def main(argv):
    ap = argparse.ArgumentParser(prog="qc_kit.py", description="the quality checker's kit (read-only)", add_help=True)
    sub = ap.add_subparsers(dest="cmd")

    def common(p, proj=True):
        if proj:
            p.add_argument("project")
        p.add_argument("--tl")
        p.add_argument("--previews", help="previews folder (default PEEAK\\previews\\<project>)")
        p.add_argument("--json")
        p.add_argument("--out")
        return p
    p = common(sub.add_parser("dump")); p.add_argument("--track")
    p = common(sub.add_parser("stills")); p.add_argument("--f"); p.add_argument("--in", dest="inn"); p.add_argument("--plan", choices=["auto", "scoped"])
    p.add_argument("--gate"); p.add_argument("--diff"); p.add_argument("--zoom"); p.add_argument("--sheet", action="store_true"); p.add_argument("--no-lines", action="store_true")
    p = common(sub.add_parser("scan")); p.add_argument("--range"); p.add_argument("--vs-body", action="store_true"); p.add_argument("--vs")
    p = common(sub.add_parser("edges")); p.add_argument("--f")
    p = common(sub.add_parser("safe")); p.add_argument("--all", action="store_true")
    p = common(sub.add_parser("joins")); p.add_argument("--f")
    p = common(sub.add_parser("bandstrip"), proj=False); p.add_argument("src"); p.add_argument("--t"); p.add_argument("--f"); p.add_argument("--clip")
    p.add_argument("--pad", default="0.3"); p.add_argument("--preview", action="store_true"); p.add_argument("--mark"); p.add_argument("--step", default="0.01"); p.add_argument("--png")
    p = common(sub.add_parser("pauses"))
    p = sub.add_parser("project"); p.add_argument("job"); p.add_argument("project"); p.add_argument("--previews"); p.add_argument("--json")
    p = sub.add_parser("heads"); p.add_argument("job"); p.add_argument("project"); p.add_argument("--sample", default=3, type=int); p.add_argument("--out")
    p = sub.add_parser("fingerprint"); p.add_argument("project"); p.add_argument("--expect")
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 2
    a = ap.parse_args(argv)
    t0 = time.time()
    rc = {"dump": cmd_dump, "stills": cmd_stills, "scan": cmd_scan, "edges": cmd_edges, "safe": cmd_safe, "joins": cmd_joins,
          "bandstrip": cmd_bandstrip, "pauses": cmd_pauses, "project": cmd_project, "heads": cmd_heads,
          "fingerprint": cmd_fingerprint}[a.cmd](a)
    print(f"({a.cmd}: {time.time() - t0:.1f} s)")
    return rc or 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
