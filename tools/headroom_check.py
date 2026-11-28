r"""4:5 head check: the top of the person's head (hair included) against the top line of framing.safe_y_px, on every frame
the person is on screen, worked out from the CapCut project itself (BETA 0.05 R-MOVE-02; user 2026-11-21, "Do all eight",
speed-up 5: CR-111 and CR-007 both passed the strategist, then failed the quality checker on hair 5-14 px over y 285).

usage: headroom_check.py check "<job folder>" "<CapCut project name or folder>" [--sample 3] [--out report.md]
       headroom_check.py measure "<job folder>"      prep: each take's head top at 1.0x, into _analysis\prep\HEADTOPS.md/.json
                         [--workers 2] [--sw] [--legacy]   takes at once (default MEASURE_WORKERS); --sw = software decode;
                         --legacy = the pre-2026-11-23 way (model on all 10 frames a second, one take at a time)
In a tool: import headroom_check as HC; HC.findings(job, proj) -> [{check, timeline, t, msg, fix}] (qc_project.py, WARN).

How: for each timeline, each frame (every --sample frames, default 3 = 10 per second), the picture is the topmost visible
video clip that fills the canvas (>= 90 %). Its source frame goes through a person-outline model (OpenCV zoo PP-HumanSeg,
tools\models\human_segmentation_pphumanseg_2023mar.onnx, 6.2 MB, downloaded on the user's word 2026-11-21): a coarse pass
on the whole frame, then a fine pass on a square around the top of the head (about 2 canvas px a step). The head top is
mapped to the canvas with the clip's own placement (scale, position, keyframes, flip; review_render.placement), so it is
exactly where CapCut shows it. Smaller clips above it (pop-ups, emoji, overlays) are checked as boxes: inside the lines.
Results per source frame are cached in %LOCALAPPDATA%\manly_headtops, so a re-run only reads new footage.
Read-only on the job and the project. Findings:
  4:5-head     the head top is above the top line on a run of frames: how many px, where, and the fix
  4:5-overlay  a smaller clip's box crosses a line
A raised hand or a held object above the head reads as "head" too: the stills decide (a WARN, ruled by the editor first).
"""
import glob, hashlib, json, os, re, subprocess, sys, time
import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(os.path.dirname(HERE), "PEEAK"))      # review_render.placement / contain / timelines (read only)
MODEL = os.path.join(HERE, "models", "human_segmentation_pphumanseg_2023mar.onnx")
DRAFTS = os.path.expandvars(r"%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft")
CACHE = os.environ.get("MANLY_HEADTOPS_CACHE") or os.path.expandvars(r"%LOCALAPPDATA%\manly_headtops")   # env: tests only
DEC_W = 540                       # decode width (half of 1080)
MEASURE_WORKERS = 2               # takes measured at once by `measure` (2026-11-23: picked by timing on this 4-core PC)
VIDEO = (".mov", ".mp4", ".m4v", ".mxf", ".avi", ".mkv")
PHOTO = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
_FF = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_*\ffmpeg-*\bin\ffmpeg.exe"))
FF = _FF[0] if _FF else "ffmpeg"


def safe_lines():
    try:
        from brain_settings import S
        v = S("framing.safe_y_px", (285, 1635))
        if isinstance(v, (tuple, list)) and len(v) == 2:
            return float(v[0]), float(v[1])
    except Exception:
        pass
    return 285.0, 1635.0


# ---------- the model ----------
_SESS = None


def sess():
    global _SESS
    if _SESS is None:
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.log_severity_level = 3
        _SESS = ort.InferenceSession(MODEL, o, providers=["CPUExecutionProvider"])
    return _SESS


def person_prob(bgr):
    """P(person) on a 192x192 grid for a BGR picture (any size; squashed to 192x192 as the model wants)."""
    x = cv2.cvtColor(cv2.resize(bgr, (192, 192), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB).astype(np.float32)
    x = (x / 255.0 - 0.5) / 0.5
    out = sess().run(None, {"x": x.transpose(2, 0, 1)[None]})[0][0]
    e = np.exp(out - out.max(axis=0, keepdims=True))
    return e[1] / e.sum(axis=0)


def _main_blob(m, min_frac):
    n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    if n <= 1:
        return None
    k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    if st[k, cv2.CC_STAT_AREA] < min_frac * m.size:
        return None
    return lab == k


def _top_row(p, blob, x0, x1):
    """First row (sub-cell) where the person's probability crosses 0.5 inside columns x0..x1 of the blob."""
    cols = slice(max(0, x0), min(p.shape[1], x1))
    rows = np.where(blob[:, cols].any(axis=1))[0]
    if not len(rows):
        return None
    r = int(rows[0])
    q = (p * blob)[:, cols].max(axis=1)
    if r > 0 and q[r] > 0.5 >= q[r - 1]:
        return r - 1 + (0.5 - q[r - 1]) / max(1e-6, q[r] - q[r - 1])
    return float(r)


def head_top(bgr):
    """(v, x) = the head top as a fraction of the picture's height from its top, and its x as a fraction of the width;
    None when no person fills enough of the picture (a product shot)."""
    H, W = bgr.shape[:2]
    p = person_prob(bgr)
    blob = _main_blob(p > 0.5, 0.03)
    if blob is None:
        return None
    rows = np.where(blob.any(axis=1))[0]
    r0 = rows[0]
    band = blob[r0:r0 + 6]
    xs = np.where(band.any(axis=0))[0]
    xc = (xs.min() + xs.max()) / 2 / 192 * W
    # fine pass: a square of 0.4 x the width around the coarse top
    S = int(round(0.4 * W))
    y_top = r0 / 192 * H
    cx0 = int(round(min(max(0, xc - S / 2), W - S)))
    cy0 = int(round(min(max(0, y_top - 0.3 * S), max(0, H - S))))
    crop = bgr[cy0:cy0 + S, cx0:cx0 + S]
    if crop.shape[0] < 16 or crop.shape[1] < 16:
        return y_top / H, xc / W
    p2 = person_prob(crop)
    b2 = _main_blob(p2 > 0.5, 0.02)
    if b2 is None:
        return y_top / H, xc / W
    r = _top_row(p2, b2, 0, 192)
    if r is None:
        return y_top / H, xc / W
    return (cy0 + r * crop.shape[0] / 192) / H, xc / W


# ---------- cache ----------
def _ckey(path):
    st = os.stat(path)
    return hashlib.sha1(f"{os.path.abspath(path).lower()}|{st.st_size}|{int(st.st_mtime)}|v1".encode()).hexdigest()


def cache_load(path):
    try:
        return json.load(open(os.path.join(CACHE, _ckey(path) + ".json"), encoding="utf-8"))
    except Exception:
        return {}


def cache_save(path, d):
    try:
        os.makedirs(CACHE, exist_ok=True)
        tmp = os.path.join(CACHE, _ckey(path) + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(d, fh)
        os.replace(tmp, os.path.join(CACHE, _ckey(path) + ".json"))
    except Exception as e:
        print(f"headroom_check: cache not saved for {os.path.basename(path)}: {e}", file=sys.stderr)


def decode(path, t0, t1, fps=10):
    """Frames of a video from t0 to t1 s at `fps`, DEC_W wide: (times, [bgr])."""
    cmd = [FF, "-v", "error", "-ss", f"{max(0, t0):.3f}", "-t", f"{max(0.05, t1 - t0):.3f}", "-i", path,
           "-vf", f"fps={fps},scale={DEC_W}:-2", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"]
    probe = subprocess.run([FF, "-v", "error", "-ss", f"{max(0, t0):.3f}", "-i", path, "-frames:v", "1",
                            "-vf", f"scale={DEC_W}:-2", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
    first = cv2.imdecode(np.frombuffer(probe.stdout, np.uint8), cv2.IMREAD_COLOR) if probe.stdout else None
    if first is None:
        return [], []
    h, w = first.shape[:2]
    raw = subprocess.run(cmd, capture_output=True).stdout
    n = len(raw) // (w * h * 3)
    a = np.frombuffer(raw[:n * w * h * 3], np.uint8).reshape(n, h, w, 3)
    return [t0 + i / fps for i in range(n)], list(a)


def heads_for(path, times, fps=10):
    """{rounded source time: [v, x] or None} for a video file at the given source times (cached)."""
    c = cache_load(path)
    need = sorted({round(t * fps) for t in times if str(round(t * fps)) not in c})
    if need:
        # decode in runs of consecutive samples
        runs, s = [], need[0]
        prev = s
        for k in need[1:] + [None]:
            if k is None or k - prev > fps * 2:
                runs.append((s, prev))
                if k is not None:
                    s = k
            if k is not None:
                prev = k
        for a, b in runs:
            ts, frames = decode(path, a / fps, (b + 1) / fps, fps)
            for t, fr in zip(ts, frames):
                k = round(t * fps)
                if a <= k <= b:
                    r = head_top(fr)
                    c[str(k)] = None if r is None else [round(float(r[0]), 5), round(float(r[1]), 4)]
            for k in range(a, b + 1):
                c.setdefault(str(k), None)
        cache_save(path, c)
    return {round(t * fps): c.get(str(round(t * fps))) for t in times}


def heads_sparse(path, times, fps=10, hw=False):
    """The same as heads_for, the same numbers, for sparse samples (measure: every 0.5 s), fast (2026-11-23 speed-up):
    heads_for decodes each run at `fps` and runs the model on EVERY decoded frame (10 a second) although only the asked ones
    are needed; here the model runs only on the asked frames, ffmpeg passes only those (a select after the same fps filter,
    so each is the very same frame), and frames are read from the pipe one at a time, so decoding and the model overlap
    (and a long take no longer holds gigabytes of frames in memory). hw=True decodes with -hwaccel auto (DXVA2 here)."""
    c = cache_load(path)
    need = sorted({round(t * fps) for t in times if str(round(t * fps)) not in c})
    if need:
        runs, s, prev = [], need[0], need[0]
        for k in need[1:] + [None]:
            if k is None or k - prev > fps * 2:
                runs.append([x for x in need if s <= x <= prev])
                if k is not None:
                    s = k
            if k is not None:
                prev = k
        for ks in runs:
            a, b = ks[0], ks[-1]
            gaps = {y - x for x, y in zip(ks, ks[1:])}
            step = gaps.pop() if len(gaps) == 1 else 1      # evenly spaced: let ffmpeg drop the frames in between
            want = set(ks)
            t0, t1 = a / fps, (b + 1) / fps
            probe = subprocess.run([FF, "-v", "error", "-ss", f"{max(0, t0):.3f}", "-i", path, "-frames:v", "1",
                                    "-vf", f"scale={DEC_W}:-2", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
            first = cv2.imdecode(np.frombuffer(probe.stdout, np.uint8), cv2.IMREAD_COLOR) if probe.stdout else None
            if first is not None:
                h, w = first.shape[:2]
                vf = f"fps={fps}" + (f",select=not(mod(n\\,{step}))" if step > 1 else "") + f",scale={DEC_W}:-2"
                cmd = [FF, "-v", "error", *(["-hwaccel", "auto"] if hw else []), "-ss", f"{max(0, t0):.3f}",
                       "-t", f"{max(0.05, t1 - t0):.3f}", "-i", path, "-vf", vf, "-fps_mode", "passthrough",   # no refill of the gaps
                       "-pix_fmt", "bgr24", "-f", "rawvideo", "-"]
                p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=w * h * 3 * 4)
                i = 0
                while True:
                    buf = p.stdout.read(w * h * 3)
                    if len(buf) < w * h * 3:
                        break
                    k = round((t0 + i * step / fps) * fps)
                    i += 1
                    if k in want:
                        r = head_top(np.frombuffer(buf, np.uint8).reshape(h, w, 3))
                        c[str(k)] = None if r is None else [round(float(r[0]), 5), round(float(r[1]), 4)]
                p.stdout.close()
                p.wait()
            for k in ks:                     # asked but not decoded (past the end): no person, as heads_for marks it
                c.setdefault(str(k), None)
        cache_save(path, c)
    return {round(t * fps): c.get(str(round(t * fps))) for t in times}


def head_photo(path):
    c = cache_load(path)
    if "photo" not in c:
        im = cv2.imread(path, cv2.IMREAD_COLOR)
        r = head_top(im) if im is not None else None
        c["photo"] = None if r is None else [round(float(r[0]), 5), round(float(r[1]), 4)]
        cache_save(path, c)
    return c["photo"]


# ---------- the project ----------
def _real(proj, p):
    m = re.match(r"^##_draftpath_placeholder_[^#]*_##[\\/]?(.*)$", p or "")
    return os.path.join(proj, m.group(1)) if m else (p or "")


def project_timelines(proj):
    from review_render import timelines
    return timelines(proj)


def check(job, proj, sample=3, log=None):
    from review_render import placement, contain
    TOP, BOT = safe_lines()
    proj = proj if os.path.isdir(proj) else os.path.join(DRAFTS, proj)
    out = []
    stats = {"frames": 0, "people": 0, "timelines": 0}
    for tname, f in project_timelines(proj):
        d = json.load(open(f, encoding="utf-8"))
        cc = d.get("canvas_config") or {}
        CW, CH = cc.get("width", 1080), cc.get("height", 1920)
        fps = float(d.get("fps") or 30)
        mats = {m["id"]: m for l in (d.get("materials") or {}).values() if isinstance(l, list) for m in l if isinstance(m, dict) and "id" in m}
        nfr = int(round(d["duration"] * fps / 1e6))
        layers = []
        for ti, t in enumerate(d.get("tracks", [])):
            if t.get("type") != "video" or (t.get("attribute", 0) & 1):
                continue
            for s in t.get("segments", []):
                if s.get("visible") is False:
                    continue
                m = mats.get(s["material_id"], {})
                p = _real(proj, m.get("path", ""))
                if not p or not os.path.isfile(p):
                    continue
                a = int(round(s["target_timerange"]["start"] * fps / 1e6))
                b = int(round((s["target_timerange"]["start"] + s["target_timerange"]["duration"]) * fps / 1e6))
                layers.append(((s.get("track_render_index", ti), s.get("render_index", 0)), ti, t.get("name") or "", s, m, p, a, b))
        layers.sort(key=lambda q: (q[0], q[1]))
        # which clip is "the picture" at each sampled frame, and where it sits
        want = {}                    # layer idx -> [(frame, src_t, (sx, sy, px, py, flipv), fit_h)]
        boxes = []                   # (frame, layer idx, top, bottom)
        for fr in range(0, nfr, sample):
            here = [i for i, L in enumerate(layers) if L[6] <= fr < L[7]]
            base, above = None, []
            for i in reversed(here):
                _, ti, tn, s, m, p, a, b = layers[i]
                sx, sy, px, py, rot, alpha, fh_, fv_ = placement(s, (fr - a) / fps * 1e6)
                if alpha < 0.05:
                    continue
                fw, fh = contain(m.get("width") or CW, m.get("height") or CH, CW, CH)
                w, h = fw * abs(sx), fh * abs(sy)
                cx, cy = CW / 2 + px * CW / 2, CH / 2 - py * CH / 2
                if min(cx + w / 2, CW) - max(cx - w / 2, 0) >= 0.9 * CW and min(cy + h / 2, CH) - max(cy - h / 2, 0) >= 0.9 * CH:
                    base = (i, sx, sy, px, py, fv_, fh, cy, h)
                    break
                above.append((i, cy - h / 2, cy + h / 2))
            for i, t0, t1 in above:
                boxes.append((fr, i, t0, t1))
            if base is None:
                continue
            i, sx, sy, px, py, fv_, fh, cy, h = base
            s, a = layers[i][3], layers[i][6]
            src = s.get("source_timerange") or {}
            st = src.get("start", 0) / 1e6 + (fr - a) / fps * (s.get("speed") or 1.0)
            want.setdefault(i, []).append((fr, st, fv_, cy, h))
        tops = {}                    # frame -> (canvas y of head top, layer idx)
        for i, rows in want.items():
            p = layers[i][5]
            if p.lower().endswith(PHOTO):
                r = head_photo(p)
                res = {None: r}
                for fr, st, fv_, cy, h in rows:
                    if r is not None:
                        v = 1 - r[0] if fv_ else r[0]
                        tops[fr] = (cy + (v - 0.5) * h, i)
                continue
            if not p.lower().endswith(VIDEO):
                continue
            hv = heads_for(p, [st for _, st, _, _, _ in rows])
            for fr, st, fv_, cy, h in rows:
                r = hv.get(round(st * 10))
                if r is not None:
                    v = 1 - r[0] if fv_ else r[0]
                    tops[fr] = (cy + (v - 0.5) * h, i)
        stats["frames"] += len(range(0, nfr, sample))
        stats["people"] += len(tops)
        stats["timelines"] += 1
        # runs of frames over the top line, per clip
        over = sorted((fr, y, i) for fr, (y, i) in tops.items() if y < TOP - 1.0)
        run = []
        for item in over + [None]:
            if run and (item is None or item[0] - run[-1][0] > sample or item[2] != run[-1][2]):
                L = layers[run[0][2]]
                aroll = L[2] == "A-ROLL" or os.path.basename(L[5]).lower().startswith("master")
                if not aroll and len(run) < 3:
                    # B-roll: hands holding a product read as "person"; only a crossing held 3 samples or more counts
                    run = [item] if item is not None else []
                    continue
                fr0, fr1 = run[0][0], min(run[-1][0] + sample - 1, nfr - 1)
                ymin = min(y for _, y, _ in run)
                px_over = int(np.ceil(TOP - ymin))
                L = layers[run[0][2]]
                clip = os.path.basename(L[5])
                tn = L[2] or ("A-ROLL" if L[1] == 0 else f"video track {L[1] + 1}")
                if not aroll:
                    tn += ", a person in a B-roll clip: check it is a head, not hands"
                out.append({"check": "4:5-head", "timeline": tname, "t": fr0 / fps,
                            "msg": f"head top at y {ymin:.0f} on f{fr0}-f{fr1} ({fr1 - fr0 + 1} frames): {px_over} px over the 4:5 top "
                                   f"line y {TOP:.0f} ({tn}, {clip}, src {L[3]['source_timerange']['start'] / 1e6:.2f} s)",
                            "fix": f"lower this clip about {px_over + 6} px (CapCut Y -{px_over + 6}) or zoom it less, keeping its top "
                                   f"edge on the frame; check a still with both lines (a raised hand or held object reads as head)",
                            "frames": [fr0, fr1], "px": px_over})
                run = []
            if item is not None:
                run.append(item)
        # smaller clips' boxes
        seen = {}
        for fr, i, t0, t1 in boxes:
            if t0 < TOP - 1.0 or t1 > BOT + 1.0:
                k = seen.setdefault(i, [fr, fr, t0, t1])
                k[1], k[2], k[3] = fr, min(k[2], t0), max(k[3], t1)
        for i, (fr0, fr1, t0, t1) in seen.items():
            L = layers[i]
            out.append({"check": "4:5-overlay", "timeline": tname, "t": fr0 / fps,
                        "msg": f"{os.path.basename(L[5])} box y {t0:.0f}-{t1:.0f} crosses the 4:5 lines {TOP:.0f}-{BOT:.0f} on f{fr0}-f{fr1}",
                        "fix": "move or scale it inside the lines (R-MOVE-02); fine if what crosses is transparent: check a still",
                        "frames": [fr0, fr1]})
    if log is not None:
        log.update(stats)
    return out


def findings(job, proj):
    if not os.path.isfile(MODEL):
        raise RuntimeError("model file missing: tools\\models\\human_segmentation_pphumanseg_2023mar.onnx")
    return check(job, proj)


# ---------- prep ----------
def measure(job, workers=MEASURE_WORKERS, hw=True, legacy=False):
    """Each take's head top at 1.0x (fitted to 1080x1920) every half second: highest, median, share of time over y 285.
    Since 2026-11-23 the model runs only on the half-second frames (heads_sparse; before, heads_for ran it on all 10 a
    second and kept 1 in 5), decoded by the hardware (hw, -hwaccel auto: the same pixels, checked on HEVC 4K, HEVC 1080
    and H.264 takes) and `workers` takes are measured at once. The same frames, so the same numbers.
    legacy=True: the old way (heads_for, one take at a time), for comparison."""
    TOP, _ = safe_lines()
    job = os.path.abspath(job)
    takes = [p for p in glob.glob(os.path.join(job, "**", "*"), recursive=True)
             if p.lower().endswith(VIDEO) and "_analysis" not in p and "_edit" not in p
             and not os.path.basename(p).lower().startswith("master") and os.path.isfile(p)]

    def one(p):
        try:
            dur = float(subprocess.run([FF.replace("ffmpeg.exe", "ffprobe.exe") if FF.endswith("ffmpeg.exe") else "ffprobe", "-v", "error",
                                        "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True).stdout.strip() or 0)
        except Exception:
            dur = 0
        if dur <= 0:
            return None
        ts = [t / 2 for t in range(int(dur * 2))]
        hv = heads_for(p, ts) if legacy else heads_sparse(p, ts, hw=hw)
        vs = [r[0] for r in hv.values() if r]
        if not vs:
            return {"take": os.path.relpath(p, job), "found": 0}
        # at 1.0x a portrait take fills the 1080x1920 canvas: y = v * 1920 (other aspects: fitted, centred)
        ys = np.array(vs) * 1920
        return {"take": os.path.relpath(p, job), "found": len(vs), "of": len(ts),
                "highest_y": round(float(ys.min())), "median_y": round(float(np.median(ys))),
                "over_share": round(float((ys < TOP).mean()), 3)}

    order = sorted(takes)
    if legacy or workers <= 1 or len(order) <= 1:
        got = [one(p) for p in order]
    else:
        from concurrent.futures import ThreadPoolExecutor
        sess()                               # one model session, made before the threads share it
        big_first = sorted(order, key=lambda p: -os.path.getsize(p))        # longest takes start first
        with ThreadPoolExecutor(max_workers=workers) as ex:
            res = dict(zip(big_first, ex.map(one, big_first)))
        got = [res[p] for p in order]
    rows = [r for r in got if r is not None]
    outd = os.path.join(job, "_analysis", "prep")
    os.makedirs(outd, exist_ok=True)
    json.dump(rows, open(os.path.join(outd, "HEADTOPS.json"), "w", encoding="utf-8"), indent=1)
    L = [f"# Head tops at 1.0x (tools\\headroom_check.py measure, {time.strftime('%Y-%m-%d %H:%M')})", "",
         f"Top 4:5 line: y {TOP:.0f}. Each take sampled every 0.5 s; y in canvas px for a take fitted to 1080x1920 at 1.0x.", "",
         "| take | highest y | median y | time over the line |", "|---|---|---|---|"]
    for r in rows:
        if not r.get("found"):
            L.append(f"| {r['take']} | no person found | | |")
        else:
            L.append(f"| {r['take']} | {r['highest_y']} | {r['median_y']} | {r['over_share'] * 100:.0f}% |")
    open(os.path.join(outd, "HEADTOPS.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    return rows


def main():
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "measure":
        workers = int(a[a.index("--workers") + 1]) if "--workers" in a else MEASURE_WORKERS
        t0 = time.time()
        rows = measure(a[1], workers=workers, hw="--sw" not in a, legacy="--legacy" in a)
        print(f"headroom_check measure: {len(rows)} takes in {time.time() - t0:.0f} s", file=sys.stderr)
        for r in rows:
            print(r)
        return 0
    if len(a) >= 3 and a[0] == "check":
        sample = int(a[a.index("--sample") + 1]) if "--sample" in a else 3
        t0 = time.time()
        st = {}
        res = check(a[1], a[2], sample, st)
        L = [f"# 4:5 head check: {a[2]}", "", f"{st.get('timelines')} timelines, {st.get('frames')} frames sampled every {sample}, "
             f"a person found on {st.get('people')}, {time.time() - t0:.0f} s.", ""]
        L += [f"- {r['check']} | {r['timeline']} | {r['msg']} | fix: {r['fix']}" for r in res] or ["No crossings."]
        txt = "\n".join(L)
        print(txt)
        if "--out" in a:
            open(a[a.index("--out") + 1], "w", encoding="utf-8").write(txt + "\n")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
