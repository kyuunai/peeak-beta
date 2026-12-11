r"""Build the editable CapCut project with one VO clip per segment, each from its own WAV with handles.

usage: build_capcut_seg.py <job folder> <render script> <project name>
Reviewer note on C-90: one long audio file is hard to retime. Each cutlist piece gets its own file in _edit\audio_segments,
cut from the raw take at the final level, with 0.5 s of real audio either side. Dragging a clip edge in CapCut reveals
the true word, not the next line. A-roll clips are flipped, because the take is mirrored. Run with CapCut closed."""
import os, subprocess, sys, wave
import numpy as np

JOB, RENDER = sys.argv[1], sys.argv[2]
NAME = sys.argv[3]
KEEP_RENDERS = "--keep-renders" in sys.argv   # storage rule (user, 2026-11-18): test MP4s are cleared once the project passes
sys.argv = ["render", JOB]
g = {"__file__": os.path.abspath(RENDER)}  # fast render scripts find tools\fastrender.py through __file__ (C-92)
exec(open(RENDER, encoding="utf-8").read().split("def reader")[0], g)
camera, cut, BR, CAPS, HOOKS, N, BODY_F, HR, FPS, SW, SH, MAIN, ED, mult = (g[k] for k in ("camera", "cut", "BR", "CAPS", "HOOKS", "N", "BODY_F", "HOOK_RANGE", "FPS", "SW", "SH", "MAIN", "ED", "mult"))

CP = os.path.expanduser("~/.claude/skills/manly-ad-standards/scripts/capcut_preset")
sys.path[:0] = [CP, os.path.dirname(CP)]
import manly_config as MC
import capcut_lib as C
from write_project import write_project_multi

if MC.capcut_running():
    sys.exit("Quit CapCut first.")
if os.path.exists(os.path.join(C.ROOT, NAME)):
    sys.exit("refusing to overwrite " + NAME)


def projects_using(folder):
    """2026-12-05: the CapCut projects (folders under the drafts root, CapCut's trash included) whose timelines use a
    file in `folder`. The VO clips below are rewritten in place, so a project already using them would play the new cut."""
    key = os.path.abspath(folder).replace("\\", "/").rstrip("/").lower() + "/"
    hits = set()
    for root, dirs, files in os.walk(C.ROOT):
        dirs[:] = [d for d in dirs if not d.startswith(("_", ".cloud_cache"))]
        if os.path.normcase(os.path.abspath(root)) == os.path.normcase(os.path.abspath(C.ROOT)):
            continue                   # CapCut's own list files, not a project
        for f in files:
            if f.endswith(".json") or f == "template-2.tmp":
                try:
                    t = open(os.path.join(root, f), encoding="utf-8", errors="ignore").read()
                except OSError:
                    continue
                if key in t.replace("\\\\", "/").replace("\\", "/").lower():
                    rel = os.path.relpath(root, C.ROOT).split(os.sep)
                    hits.add(os.path.join(*rel[:2]) if rel[0] == ".recycle_bin" else rel[0])
    return sorted(hits)


# R-CAPCUT-03: one project per job. The VO clips in _edit\audio_segments belong to the project built from them; a second
# build (another name, a test, or one REFUSED below after the clips are written) used to overwrite them under V1.
_SEGDIR = os.path.join(g.get("ED", ""), "audio_segments")
if os.path.isdir(_SEGDIR) and any(f.lower().endswith(".wav") for f in os.listdir(_SEGDIR)):
    _users = projects_using(_SEGDIR)
    if _users:
        sys.exit("REFUSED: the VO clips in " + _SEGDIR + " are used by the CapCut project(s) " + ", ".join(_users) +
                 " (R-CAPCUT-03: one project per job, fixed in place). Building again would change that project's voice. "
                 "Fix it in place with quick_fix.py, or delete it in CapCut (and empty CapCut's trash) before building again. "
                 "Nothing was written.")
AUDIO = ED + r"\final_audio.wav"
SRCP = g.get("src_path", lambda c: MAIN)   # C-80: a job can link some A-roll clips to another file (stabilized hooks)
APATHS = {SRCP(c) for c in cut} | {MAIN}
for p in (*APATHS, AUDIO, *[B["file"] for B in BR.values()], *[o["png"] for o in g.get("OVERLAYS_CAPCUT", []) if "png" in o], *([g["MUSIC_CAPCUT"][0]] if g.get("MUSIC_CAPCUT") else [])):
    if not os.path.isfile(p):
        sys.exit("missing " + p)
S = C.S
us = lambda f: int(round(f / FPS * S))
# CR-059 review (2026-11-18): start and length were rounded to microseconds separately, so every join that fell on a third
# of a frame came out 1 us apart: a gap on A-ROLL showed a black frame, an overlap on CAPTIONS showed two captions at once
# (and a caption ending 1 us early read as cut short). A segment's length is now end minus start, both from whole frames.
du = lambda f0, n: us(f0 + n) - us(f0)
HANDLE = 0.5


def read(p):
    with wave.open(p) as f:
        sr, ch = f.getframerate(), f.getnchannels()
        return sr, np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).reshape(-1, ch).astype(np.float32).mean(1)


def true_peak_db(z):
    """4x oversampled peak of int16 samples, in dBFS (the inter-sample peaks a sample-peak limiter misses)."""
    x = z.astype(np.float64) / 32768
    if len(x) < 8:
        return 20 * np.log10(np.abs(x).max() + 1e-12)
    X = np.fft.rfft(x)
    n4 = 4 * len(x)
    x4 = np.fft.irfft(np.concatenate([X, np.zeros(n4 // 2 + 1 - len(X))]), n4) * 4
    return 20 * np.log10(max(np.abs(x4).max(), np.abs(x).max()) + 1e-12)


def write_limited(p, y, sr, core, target_rms, tp_db=None):
    """C-92 fix: the level-matching gain goes on the raw take, but the MP4 mix was peak-limited by loudnorm, so plain
    clipping to int16 hard-clipped every job's VO clips since C-90 (C-80: 25,714 clipped samples; the reviewer's C-92 H2
    final peaked +2.8 dBFS). A lookahead limiter at -1.5 dBFS (latency compensated, so timing doesn't move) replaces it,
    with makeup gain re-measured on the clip's own words until it matches the MP4 mix within 0.3 dB (A2.13).
    CR-111 r1 (2026-11-21, R-AUD-01): tp_db (job.json "vo_true_peak_db") also holds every clip's true peak (4x
    oversampled) at or under tp_db dBTP: the same limiter, its ceiling lowered until the clip measures under. None: as before."""
    rms = lambda v: np.sqrt((v.astype(np.float64) ** 2).mean() + 1e-9)
    make = 1.0
    lim_db = -1.5 if tp_db is None else tp_db - 0.5
    for _try in range(8):
        for _ in range(3):
            r = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-",
                                "-af", f"alimiter=limit={10 ** (lim_db / 20):.4f}:attack=2:release=60:level=0:latency=1", "-ar", str(sr),
                                "-c:a", "pcm_s16le", "-y", p],
                               input=(y * make / 32768).astype(np.float32).tobytes(), capture_output=True)
            if r.returncode:
                raise SystemExit("limiter failed for " + p + ": " + r.stderr.decode(errors="replace")[-300:])
            with wave.open(p) as f:
                z = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16)
            short = target_rms / rms(z[core])
            if abs(20 * np.log10(short)) < .3:
                break
            make *= short
        if tp_db is None:
            break
        tp = true_peak_db(z)
        if tp <= tp_db:
            break
        lim_db -= max(0.2, tp - tp_db + 0.1)
    else:
        raise SystemExit(f"{p}: true peak {tp:.2f} dBTP still over {tp_db} dBTP after 8 tries")
    if len(z) != len(y) or np.abs(z.astype(np.int32)).max() >= 32767:
        raise SystemExit(f"{p}: length {len(z)} vs {len(y)} or still clipping")
    return 20 * np.log10(target_rms / rms(z[core]))


AN = g.get("AN", os.path.join(JOB, "_analysis"))   # C-80 v2: a second version keeps its cut list and cut audio in _analysis_v2
SEGDIR = os.path.join(ED, "audio_segments")
os.makedirs(SEGDIR, exist_ok=True)
sr, raw = read(g.get("RAW", os.path.join(AN, "main_44k.wav")))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bleep  # same censor bleeps as cut_clean.py, so the CapCut VO clips match the MP4s (C-94)
raw = bleep.apply(raw, sr, JOB)
fin, ca = read(AUDIO)[1], read(os.path.join(AN, "cut_audio.wav"))[1]
SEG = {}
gains, off = [], []
for c in cut:
    a = max(0.0, c["src_in"] - HANDLE); b = min(len(raw) / sr, c["src_out"] + HANDLE)
    j = int(c["tl_f"] / FPS * sr); k = j + int(c["len"] / FPS * sr)
    # C-70: loudnorm leaves linear mode on quiet takes and rides the level 12-21 dB clip to clip, so one overall gain does not match the MP4. Match each clip.
    gain = float(np.sqrt((fin[j:k] ** 2).mean() / ((ca[j:k] ** 2).mean() + 1e-9)))
    gains.append(20 * np.log10(gain))
    y = raw[int(a * sr):int(b * sr)] * gain * 10 ** (c["gain_db"] / 20)
    p = os.path.join(SEGDIR, c["n"] + ".wav")
    h0 = int((c["src_in"] - a) * sr)
    off.append(write_limited(p, y, sr, slice(h0, h0 + (k - j)), float(np.sqrt((fin[j:k].astype(np.float64) ** 2).mean() + 1e-9)),
                             g["SPEC"].get("vo_true_peak_db")))
    SEG[c["n"]] = (p, c["src_in"] - a)
print("clip gain", round(min(gains), 1), "to", round(max(gains), 1), "dB; after the limiter every clip is within", round(max(abs(v) for v in off), 2), "dB of the MP4 mix, no clipping")
if g["SPEC"].get("vo_true_peak_db") is not None:   # CR-111 r1: report the loudest true peak of the VO clips
    _tps = []
    for _n, (_p, _h) in SEG.items():
        with wave.open(_p) as _f:
            _tps.append((true_peak_db(np.frombuffer(_f.readframes(_f.getnframes()), dtype=np.int16)), _n))
    print("VO true peak: highest %.2f dBTP (%s), limit %s dBTP" % (*max(_tps), g["SPEC"]["vo_true_peak_db"]))


def kf(prop, pts):
    return {"id": C.U(), "material_id": "", "property_type": prop, "keyframe_list": [
        {"curveType": "Line", "graphID": "", "id": C.U(), "left_control": {"x": 0.0, "y": 0.0}, "right_control": {"x": 0.0, "y": 0.0},
         "time_offset": t, "values": [v]} for t, v in pts]}


def rotated(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream_side_data=rotation", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    return "90" in r


ROT = {p: rotated(p) for p in {*APATHS, *[B["file"] for B in BR.values()]}}


def place(track, path, start, dur, src, samples, flip=False):
    """samples: (offset_us, zoom, crop_cx, crop_cy) in the 1620x2880 working frame."""
    conv = [(t, z, (.5 - cx / SW) * 2 * z, (cy / SH - .5) * 2 * z) for t, z, cx, cy in samples]
    C.vseg(track, path, start, dur, src_in=src, scale=conv[0][1], pos=(conv[0][2], conv[0][3]), volume=0.0)
    m = C.M["videos"][-1]
    if ROT[path] and m["width"] > m["height"]:
        m["width"], m["height"] = m["height"], m["width"]
    s = C.tracks[track]["segments"][-1]
    s["uniform_scale"] = {"on": True, "value": 1.0}
    s["clip"]["flip"]["horizontal"] = flip
    # CapCut times a clip's keyframes in SOURCE time: the media's own clock, source_timerange.start + offset x speed,
    # not from the clip's start on the timeline (2026-11-21, R-CAPCUT-04: counted from the clip start, every keyframe of
    # a clip cut from later in the take was "already past", so CapCut's export held the last zoom for the whole clip).
    s0, sp = s["source_timerange"]["start"], float(s.get("speed") or 1.0)
    st = lambda t: int(round(s0 + t * sp))
    s["common_keyframes"] = [kf("KFTypeScaleX", [(st(t), z) for t, z, _, _ in conv]),
                             kf("KFTypePositionX", [(st(t), x) for t, _, x, _ in conv]),
                             kf("KFTypePositionY", [(st(t), y) for t, _, _, y in conv])]


def timeline(name, hook):
    """Frames in the cut timeline map onto this timeline through spans: (cut frame start, cut frame end, timeline frame start)."""
    spans = []
    t = 0
    if hook:
        a, b = HR[hook]
        spans.append((a, b, 0)); t = b - a
    spans.append((BODY_F, N, t))
    total_f = t + N - BODY_F
    tf = lambda f: next(o + f - a for a, b, o in spans if a <= f < b + 1)
    inside = lambda f: any(a <= f < b for a, b, _ in spans)
    C.init(name)
    # TRIM ONLY (A2.8, user 2026-11-09): every A-roll clip is its cut segment, trimmed, from the same source moment as
    # the VO clip under it. PIECES from a render script are refused if any one shows another moment (no swaps, ever).
    for c in (g.get("PIECES") or [dict(v, src=v["src_in"]) for v in cut]):
        own = next((v for v in cut if v["tl_f"] <= c["tl_f"] < v["tl_f"] + v.get("len", v["f_out"] - v["f_in"])), None)
        if own is None or abs(c["src"] - (own["src_in"] + (c["tl_f"] - own["tl_f"]) / FPS)) > 0.5 / FPS:
            sys.exit(f"REFUSED: A-roll piece {c['n']} at {c['tl_f'] / FPS:.2f} s shows another moment than its audio. Trim only, no swaps (A2.8).")
        a, n = c["tl_f"], c["len"]
        if not inside(a):
            continue
        idx = {0, n - 1} if a >= BODY_F else set(range(0, n, g.get("KF_EVERY", 15))) | {n - 1}  # C-89 review: body clips get a simple start-to-end move plus the chosen emphasis; handheld hooks still need the follow
        for i in range(1, n):
            if abs(mult[a + i] - mult[a + i - 1]) > 1e-6:
                idx |= {i - 1, i}
        place("A-ROLL", SRCP(c), us(tf(a)), du(tf(a), n), int(c["src"] * S), [(us(i), *camera(a + i, c["src"] + i / FPS)) for i in sorted(idx)], flip=g.get("FLIP", True))
    for B in BR.values():
        if not inside(B["a"]):
            continue
        z0, z1 = B["z"]
        pts = []
        for t2, z, cc in ((0, z0, B["c"]), (us(B["e"] - B["a"] - 1), z1, B.get("c2", B["c"]))):
            wv, hv = SW / z, SH / z
            pts.append((t2, z, min(max(cc[0] * SW, wv / 2), SW - wv / 2), min(max(cc[1] * SH, hv / 2), SH - hv / 2)))
        place("B-ROLL", B["file"], us(tf(B["a"])), du(tf(B["a"]), B["e"] - B["a"]), int(B["src"] * S), pts)
    POP = (g.get("LOOK") or {}).get("pop")   # CR-052: {"f": [frames], "s": [scales]} pop-in on captions and caption emoji
    META, CONT = g.get("CAP_META") or [], g.get("CAP_CONT") or []
    for ci, (a, b, lines) in enumerate(CAPS):
        fa, fb = round(a * FPS), round(b * FPS)
        if not inside(fa):
            continue
        # CR-066 (2026-11-16): a job can set its own caption and hook look (INSPO white box / black box); defaults unchanged
        cy = g["CAP_TY_AT"](a) if g.get("CAP_TY_AT") else g.get("CAP_TY", -0.24)   # CR-071: per-caption height (hook lines centred)
        C.tseg("CAPTIONS", g.get("CAP_STYLE", "caption_system9"), "\n".join(lines), us(tf(fa)), du(tf(fa), fb - fa), y=cy)
        if g.get("CAPCUT_LOOK", {}).get("CAPTIONS"):   # CR-061 QC: a look can restyle the preset (bold, drop shadow, size)
            import capcut_text_look as CTL
            CTL.apply(C.M["texts"][-1], **g["CAPCUT_LOOK"]["CAPTIONS"])
        if META and META[ci].get("size"):   # CR-055: a caption's own size (look.caption_size_at, the brief's big captions)
            import capcut_text_look as CTL
            CTL.apply(C.M["texts"][-1], size=META[ci]["size"])
        if META and META[ci].get("keys"):   # CR-052: the brief's key word per line in its own colour range
            import capcut_text_look as CTL
            CTL.key_colors(C.M["texts"][-1], META[ci]["keys"], g.get("KEY_RGB", (255, 214, 10)))
        if POP and not (CONT and CONT[ci]):   # CR-052: pop in; a text clip has no source clock, keyframes run from its start
            C.tracks["CAPTIONS"]["segments"][-1]["common_keyframes"] = [kf("KFTypeScaleX", [(us(f), v) for f, v in zip(POP["f"], POP["s"]) if f < fb - fa])]
    # CR-071 (2026-11-16): optional overlays a brief asks for (emoji pops, labels, offer text, end card), each on its own track.
    # OVERLAYS_CAPCUT: [{"a": s, "b": s, "png": path, "scale": s, "pos": (x, y)} or {"a", "b", "text", "style", "x", "y"}] in cut seconds.
    # CR-111 (2026-11-21): an item can name its own track ("track", e.g. OFFER CARD for an offer card the brief keeps on
    # screen the whole video) and its CapCut font size ("size"); without them nothing changes.
    for o in g.get("OVERLAYS_CAPCUT", []):
        fa, fb = round(o["a"] * FPS), round(o["b"] * FPS)
        if not inside(fa):
            continue
        if "png" in o:
            C.vseg(o.get("track", "OVERLAY PNG"), o["png"], us(tf(fa)), du(tf(fa), fb - fa), scale=o["scale"], pos=o["pos"])
            if o.get("pop") and POP:   # CR-052: a still's source clock starts at 0, so source time = time from its start
                _s = C.tracks[o.get("track", "OVERLAY PNG")]["segments"][-1]
                _s["uniform_scale"] = {"on": True, "value": 1.0}
                _s["common_keyframes"] = [kf("KFTypeScaleX", [(us(f), o["scale"] * v) for f, v in zip(POP["f"], POP["s"]) if f < fb - fa])]
        else:
            trk = o.get("track", "OVERLAY TEXT")
            C.tseg(trk, o["style"], o["text"], us(tf(fa)), du(tf(fa), fb - fa), y=o["y"])
            C.tracks[trk]["segments"][-1]["clip"]["transform"]["x"] = o.get("x", 0.0)
            look = dict(g.get("CAPCUT_LOOK", {}).get(trk) or {})
            if o.get("size"):
                look["size"] = o["size"]
            if look:   # CR-061 QC: bold pills; before edge_x so widths use the final font
                import capcut_text_look as CTL
                CTL.apply(C.M["texts"][-1], **look)
            if o.get("mat"):   # CR-111 r1: text-material fields over the preset's (e.g. background_width / _height 0.3)
                C.M["texts"][-1].update(o["mat"])
            if o.get("text_scale", 1.0) != 1.0:   # CR-061 remake: big pills keep their size in CapCut
                C.tracks[trk]["segments"][-1]["clip"]["scale"] = {"x": o["text_scale"], "y": o["text_scale"]}
            if o.get("align") in ("l", "r") and "edge" in o:   # CR-061 review: edge pills share one edge in CapCut's own metrics
                from pill_edges import edge_x
                C.tracks[trk]["segments"][-1]["clip"]["transform"]["x"] = edge_x(C.M["texts"][-1], o["align"], o["edge"], o.get("text_scale", 1.0))
    if hook:
        a, b = HR[hook]
        if hook in g.get("HOOKS_CAPCUT", HOOKS):   # CR-071: a job can have no hook box (the hook line is a caption)
            # CR-111 r1: a hook can have its own height (HOOK_TY_AT, from look.hook_y_at) and the hook text its own CapCut
            # size (CAPCUT_LOOK["HOOK"], from look.cc_hook_size); without them nothing changes
            C.tseg("HOOK", g.get("HOOK_STYLE", "hook_redbox"), g.get("HOOKS_CAPCUT", HOOKS)[hook], 0, us(b - a),
                   y=(g.get("HOOK_TY_AT") or {}).get(hook, g.get("HOOK_TY", 0.62)))
            if g.get("CAPCUT_LOOK", {}).get("HOOK"):
                import capcut_text_look as CTL
                CTL.apply(C.M["texts"][-1], **g["CAPCUT_LOOK"]["HOOK"])
        if (g.get("HOOK_EMOJI") or {}).get(hook):   # C-80 review: iOS emoji as a PNG on its own track over spaces left in the hook text
            png, sc, pos = g["HOOK_EMOJI"][hook]
            C.vseg("EMOJI", png, 0, us(b - a), scale=sc, pos=pos)
    for c in cut:
        if inside(c["tl_f"]):
            p, head = SEG[c["n"]]
            C.aseg("VO", p, us(tf(c["tl_f"])), du(tf(c["tl_f"]), c["len"]), volume=1.0, src_in=int(head * S))
    if g.get("MUSIC_CAPCUT"):   # CR-071: soft music under the voice on its own track, from the timeline start
        mp, mv = g["MUSIC_CAPCUT"]
        C.aseg("MUSIC", mp, 0, us(total_f), volume=mv, src_in=0)
    order = ["A-ROLL", "B-ROLL", "OVERLAY PNG", "CAPTIONS", "OVERLAY TEXT", "OFFER CARD", "HOOK", "EMOJI", "VO", "MUSIC"]
    order[order.index("VO"):order.index("VO")] = [k for k in C.tracks if k not in order]   # a named overlay track is never dropped
    C.d["tracks"] = [C.tracks[k] for k in order if k in C.tracks]
    # CR-111 (2026-11-21): every clip's track_render_index = its track's place in the list, as CapCut writes it when it saves
    # (CR-019 v1 after an open: A-ROLL 0, CAPTIONS 1, HOOK 2, EMOJI 3). capcut_lib stores 0 on every new clip and peeak.'s
    # previews layer by this value, so a fresh build's hook emoji was drawn under the hook box there.
    for i, tr in enumerate(C.d["tracks"]):
        for s in tr["segments"]:
            s["track_render_index"] = i
    total = us(total_f)
    # CR-059 gate: no join may miss by less than a frame (1 us gaps showed black frames, 1 us overlaps doubled captions),
    # and nothing may end a hair before or after the timeline end.
    for k in order:
        if k not in C.tracks:
            continue
        ss = sorted(C.tracks[k]["segments"], key=lambda s: s["target_timerange"]["start"])
        ends = [(s["target_timerange"]["start"], s["target_timerange"]["start"] + s["target_timerange"]["duration"]) for s in ss]
        for (a0, e0), (a1, e1) in zip(ends, ends[1:]):
            if 0 < abs(a1 - e0) < S / FPS:
                sys.exit(f"REFUSED: {name} {k} join at {e0 / S:.3f} s misses by {a1 - e0} us (black frame / doubled caption)")
        if ends and 0 < abs(ends[-1][1] - total) < S / FPS:
            sys.exit(f"REFUSED: {name} {k} ends {ends[-1][1] - total} us off the timeline end")
    C.d["duration"] = total
    print(name, {k: len(C.tracks[k]["segments"]) for k in order if k in C.tracks}, round(total / S, 2), "s")
    return (name, C.d, total)


built = [timeline(h, h) for h in HR] + [timeline("BODY", None)]
OUT = write_project_multi(C, NAME, built)
print("OUT", OUT)
# Sync gate on the project as written (2026-11-09): every A-roll frame against the VO clip under it, in every timeline.
r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "sync_check.py"), JOB,
                    OUT if os.path.isdir(str(OUT)) else os.path.join(C.ROOT, NAME), "draft_info.json"])
if r.returncode:
    sys.exit("SYNC GATE FAILED on the CapCut project: fix the trims and rebuild. Do not hand this project over.")

# Storage rule (user, 2026-11-18): the build hands over only the CapCut project. Nothing is exported to FINAL EDITS
# until the reviewer finishes the final edit, and the QC test renders (clean_*.mp4, v_*.mp4) are deleted here once the
# project has passed. render_job.py can make them again. A file any CapCut project uses as media is kept.
if not KEEP_RENDERS:
    import glob
    tests = [p for p in glob.glob(os.path.join(ED, "clean_*.mp4")) + glob.glob(os.path.join(ED, "v_*.mp4"))]
    used = set()
    if tests:
        for root, dirs, files in os.walk(C.ROOT):
            dirs[:] = [d for d in dirs if not d.startswith("_")]
            for f in files:
                if f.endswith(".json"):
                    t = open(os.path.join(root, f), encoding="utf-8", errors="ignore").read()
                    used |= {p for p in tests if os.path.basename(p) in t and p.replace("\\", "/") in t.replace("\\\\", "/").replace("\\", "/")}
    freed = 0
    for p in tests:
        if p in used:
            print("kept (used in CapCut):", p)
            continue
        freed += os.path.getsize(p)
        os.remove(p)
    print(f"test renders cleared: {len(tests) - len(used)} file(s), {freed / 1e9:.2f} GB (rule 2026-11-18; --keep-renders to keep)")
