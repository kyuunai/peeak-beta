r"""QC on a CapCut project, read straight from its timelines: the studio loop's machine gate and the final check
(BETA 0.05 PR-STUDIO-01, PR-FINAL-01). Built 2026-11-19 from the one-off CR-061 final-QC scripts.

usage: qc_project.py <job folder> <CapCut project folder or name> [--out <dir>] [--previews <dir>] [--deep]
                     [--exports <dir>]

Each timeline is read from the file CapCut loads (draft_content.json once CapCut has opened the project, else
draft_info.json). Every finding has a timeline, a time (seconds, frame, HH:MM:SS:FF) and what to fix.
FAIL  missing media; a clip running past its media's end; frames with no picture; sub-frame edges (capcut.joins);
      lip sync (sync_check.py); the same or an earlier A-roll frame shown again at a join (stutter); captions
      overlapping; commas or full stops in captions (caption.punctuation); a VO clip with no caption starting on its
      first frame (caption.lock_to_vo); words heard with no caption on screen; VO clips running past their file end;
      holes in the VO with speech either side (dropouts); a B-roll clip used twice (broll.reuse); a root copy of
      the main timeline that differs from it; a hook emoji whose visible face crosses its red hook box, or sits in it
      with gaps that differ by more than EMOJI_GAP_FAIL_PX (emoji-box, measured with the layout tools\quick_fix.py
      places emoji with).
      The Lead Editor's 10 (PR-QC-02, team Slack 2026-11-27): B-roll held over broll.hold_s (2 s); B-roll sound on;
      VO clipping (vo-peak); dead air before the first VO; a caption off the captions' one position (higher only
      while a picture pop-up shows); US spelling in an AU ad (au-spelling); no hook text on a hook's first frame; a
      CapCut sticker, a sticker or text animation, an emoji not from the iOS EMOJI library; a product shot before the
      VO names Manly (manly-early; a file-name-only match is a WARN); an export whose last frame is black (--exports).
WARN  jumps of 1-3 frames inside continuous footage (jitter); caption gaps (caption.back_to_back); captions shorter
      than caption.min_s; caption starts far from their word (Whisper timing, so check flagged ones by ear); clicks
      at VO joins; A-roll sound under the VO; B-roll held under broll.hold_s or moving (broll.zoom); a hook shot over
      hook.clip_max_s (hook-clip); a CapCut animation on a clip (clip-anim); more animated moves than keyframes.max;
      speed changes; dead air at the end;
      draft_info.json newer than draft_content.json; CapCut running; project name (name.capcut); a hook emoji inside its
      box with uneven gaps after the last word and before the box edge (emoji-box); caption words against the speech
      (caption-words, tools\caption_words.py: a caption word no model hears, or a content word every model hears that
      the caption lacks; the voice clips are heard again without the script, cached by the audio in
      <job>\_analysis\qc_cache\caption_words.json; settle each by ear).
--no-words        skip caption-words (tools\warn_fix.py's trial gates: it can't add a FAIL, and a cold run takes minutes).
                  Also skips the 4:5 head line.
--no-head         skip the 4:5 head line (4:5-head / 4:5-overlay WARNs, tools\headroom_check.py; 2026-11-21).
--since <file>    an earlier qc_report.json (the hand-over's): prints the FAIL / WARN count per check then and now; a
                  round's brief quotes these lines, never "the same N WARN" from memory (2026-11-24).
                  Also (2026-11-24): popup-edge FAIL (a pop-up / overlay / emoji edge under half a frame off a text edge,
                  R-CAPCUT-02) and brand-text WARN (readable printed words on a photo, pop-up or outside clip, or a real
                  brand in the file name: tools\brand_text.py; skipped with --no-words).
--previews <dir>  black frames in the peeak. previews (stand-in renders: WARN only). Default:
                  PEEAK\previews\<project> when it exists.
--deep            duplicate frames inside the A-roll master itself (decoded once, cached in <job>\_analysis\qc_cache).
--no-footage      skip the footage WARN: a B-roll clip soft, dark or blown out in 2 of 3 frames of the part used (the lead's
                  footage_quality.py heuristics, team default 2026-11-24; cached in <job>\_analysis\qc_cache\footage.json).
--exports <dir>   the reviewer's exports: names (name.files), size and fps (export.video), audio length = video
                  length, loudness (loudness.lufs, loudness.true_peak_dbtp). PR-FINAL-01 step 3.
Writes <out>\qc_report.md and qc_report.json (default <job>\_analysis\studio\qc_<date_time>). Exit 1 on any FAIL.
The FINGERPRINT line (sha1 of every timeline file) lets the producer prove a review left the project untouched.
Read-only: never writes into the project.
"""
import glob, hashlib, json, os, re, shutil, subprocess, sys, time, wave
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    from brain_settings import S
except Exception:  # brain not readable: keep the defaults below
    def S(key, default=None):
        return default

FPS = S("fps", 30)
F = 1e6 / FPS                                   # one frame in CapCut microseconds
CAP_MIN = S("caption.min_s", 0.35)
HOLD = S("broll.hold_s", (1.0, 2.0))
NHOLD = S("broll.named_hold_s", (1.0, 2.0))
HOOK_CLIP = S("hook.clip_max_s", 2.5)
KF_MAX = S("keyframes.max", 4)
LUFS, LUFS_TOL = S("loudness.lufs", -14), S("loudness.lufs_tol", 1)
TP_MAX = S("loudness.true_peak_dbtp", -1.5)
DRAFTS = os.path.expandvars(r"%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft")
REVIEW = os.path.join(os.path.dirname(HERE), "PEEAK", "previews")
PY = sys.executable

ARGS = sys.argv[1:]


def take(flag, val=True):
    if flag not in ARGS:
        return None
    i = ARGS.index(flag)
    if not val:
        ARGS.pop(i)
        return True
    v = ARGS[i + 1]
    del ARGS[i:i + 2]
    return v


OUT, PREV, EXPORTS, DEEP = take("--out"), take("--previews"), take("--exports"), take("--deep", False)
NOWORDS = take("--no-words", False)
NOHEAD = take("--no-head", False)
NOFOOT = take("--no-footage", False)    # skip the footage-quality WARN (soft / dark / blown-out B-roll; 2026-11-27)
SINCE = take("--since")       # an earlier qc_report.json: counts per check, then and now (2026-11-24, REVISION PROBLEMS D4)
if len(ARGS) != 2:
    print(__doc__)
    sys.exit(2)
JOB = os.path.abspath(ARGS[0]).rstrip("\\/")
PROJ = ARGS[1] if os.path.isdir(ARGS[1]) else os.path.join(DRAFTS, ARGS[1])
PROJ = os.path.abspath(PROJ).rstrip("\\/")
if not os.path.isfile(os.path.join(PROJ, "Timelines", "project.json")):
    sys.exit(f"not a CapCut project with timelines: {PROJ}")
PNAME = os.path.basename(PROJ)
AN = os.environ.get("MANLY_AN_DIR") or os.path.join(JOB, "_analysis")
OUT = OUT or os.path.join(AN, "studio", "qc_" + time.strftime("%Y%m%d_%H%M%S"))

FIND, NOTCHECKED = [], []
EARS = None                                     # caption-words: the models and their cache (tools\caption_words.py)
if not NOWORDS:
    try:
        import importlib.util
        if importlib.util.find_spec("faster_whisper") is None:
            raise ImportError("faster-whisper is not installed")
        import caption_words as CW
        EARS = CW.Ears(os.path.join(AN, "qc_cache", "caption_words.json"))
    except Exception as e:
        NOTCHECKED.append(f"caption words against the speech: not heard ({e})")
else:
    NOTCHECKED.append("caption words against the speech: skipped (--no-words)")


def tc(t):
    if t is None:
        return ""
    f = int(round(t * FPS))
    s, ff = divmod(f, FPS)
    m, ss = divmod(s, 60)
    h, mm = divmod(m, 60)
    return f"{h:02d}:{mm:02d}:{ss:02d}:{ff:02d}"


def add(sev, check, tl, t, msg, fix=""):
    FIND.append({"sev": sev, "check": check, "timeline": tl, "t": None if t is None else round(t, 3),
                 "frame": None if t is None else int(round(t * FPS)), "tc": tc(t), "msg": msg, "fix": fix})


def jload(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return None


CUT = jload(os.path.join(AN, "cutlist.json")) or []
CUTN = {c["n"]: c for c in CUT if "n" in c}
WORDS = jload(os.path.join(AN, "cut_words.json")) or []
JOBBASE = os.path.basename(JOB).lower()


def real(p):
    """CapCut writes files it copied into the project as ##_draftpath_placeholder_<id>_##\\name."""
    if not p:
        return ""
    m = re.match(r"^##_draftpath_placeholder_[^#]*_##[\\/]?(.*)$", p)
    return os.path.join(PROJ, m.group(1)) if m else p


def is_aroll(p):
    b, par = os.path.basename(p).lower(), os.path.basename(os.path.dirname(p)).lower()
    return b in ("master.mov", "master_blur.mov") or par == JOBBASE


def is_vo(p):
    return os.path.splitext(os.path.basename(p))[0] in CUTN or "\\audio_segments\\" in p.lower().replace("/", "\\")


def text_of(m):
    c = m.get("content")
    if isinstance(c, str):
        try:
            return json.loads(c).get("text", "")
        except Exception:
            return c
    return m.get("text", "") or ""


def animated(seg):
    """An animated move: some property with 2+ keyframes whose values differ. A static crop set once does not count."""
    for k in seg.get("common_keyframes") or []:
        vals = [tuple(x.get("values") or []) for x in k.get("keyframe_list") or []]
        if len(vals) >= 2 and len(set(vals)) > 1:
            return True
    return False


def runs(frames):
    """[(start, end)] of consecutive frame numbers."""
    out = []
    for f in sorted(frames):
        if out and f == out[-1][1] + 1:
            out[-1][1] = f
        else:
            out.append([f, f])
    return out


# Footage quality (team default 2026-11-24 from the lead's kit, taken 2026-11-27; WARN only: look at the clip before acting).
# 3 frames of the used part, shorter side at most 1080; a flag needs 2 of the 3 frames. Sharpness = the Laplacian variance
# of the SHARPEST of 4x4 tiles (the subject), not the whole frame: the lead's whole-frame 60 flagged 7 of CR-051's 13 approved
# clips (shallow focus, phone footage). Calibrated 2026-11-27 on those 13: approved 54-1320; the same frames blurred
# sigma 1.5 read 5-41, sigma 3 under 6. Upscales can't be told apart this way (720p-up read 26-431): not checked.
FQ_BLUR_MIN, FQ_DARK_MAX, FQ_BRIGHT_MAX = 20.0, 0.55, 0.35   # sharpest-tile variance; share of pixels under 16 / over 240
_FQ_PATH = os.path.join(AN, "qc_cache", "footage.json")
_FQ = jload(_FQ_PATH) if os.path.isfile(_FQ_PATH) else {}


def footage_flags(p, s0, dur):
    """['soft', 'dark', 'blown out'] seen in 2 of 3 frames of a clip's used part (s0 .. s0 + dur, seconds)."""
    st_ = os.stat(p)
    key = f"{os.path.normcase(p)}|{st_.st_size}|{int(st_.st_mtime)}|{s0:.2f}|{dur:.2f}"
    if key not in _FQ:
        import cv2
        cap, hits = cv2.VideoCapture(p), {}
        for k in (0.2, 0.5, 0.8):
            cap.set(cv2.CAP_PROP_POS_MSEC, (s0 + dur * k) * 1000)
            ok, img = cap.read()
            if not ok:
                continue
            h, w = img.shape[:2]
            if min(h, w) > 1080:
                img = cv2.resize(img, (round(w * 1080 / min(h, w)), round(h * 1080 / min(h, w))), interpolation=cv2.INTER_AREA)
            g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            lap, (H, W) = cv2.Laplacian(g, cv2.CV_64F), g.shape
            sharp = max(lap[y:y + H // 4, x:x + W // 4].var() for y in range(0, H - H // 4 + 1, H // 4) for x in range(0, W - W // 4 + 1, W // 4))
            for name, bad in (("soft", sharp < FQ_BLUR_MIN),
                              ("dark", (g < 16).mean() > FQ_DARK_MAX), ("blown out", (g > 240).mean() > FQ_BRIGHT_MAX)):
                hits[name] = hits.get(name, 0) + bool(bad)
        cap.release()
        _FQ[key] = sorted(n for n, c in hits.items() if c >= 2)
        try:
            os.makedirs(os.path.dirname(_FQ_PATH), exist_ok=True)
            json.dump(_FQ, open(_FQ_PATH, "w", encoding="utf-8"))
        except OSError:
            pass
    return _FQ[key]


# ---------------------------------------------------------------- project level
pj = json.load(open(os.path.join(PROJ, "Timelines", "project.json"), encoding="utf-8"))
TIMELINES = [(t["id"], t.get("name") or t["id"][:8]) for t in pj.get("timelines", [])]
MAIN = pj.get("main_timeline_id")
MAIN_NAME = dict(TIMELINES).get(MAIN, "main")


def fingerprint():
    h = hashlib.sha1()
    files = [os.path.join(PROJ, "Timelines", "project.json")] + [os.path.join(PROJ, n) for n in ("draft_info.json", "draft_content.json")]
    files += sorted(glob.glob(os.path.join(PROJ, "Timelines", "*", "draft_*.json")))
    for f in files:
        if os.path.isfile(f):
            h.update(os.path.relpath(f, PROJ).encode("utf-8"))
            h.update(open(f, "rb").read())
    return h.hexdigest()


FP = fingerprint()
try:
    tl_out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/NH"], capture_output=True, text=True, timeout=30).stdout
    if "capcut.exe" in tl_out.lower():
        add("WARN", "capcut-open", "-", None, "CapCut is running: unsaved edits are not in these files yet",
            "save in CapCut, close it, run the check again")
except Exception:
    pass
if not re.match(r"^\S.*_[A-Z]+-\d+ .+ v\d+$", PNAME):
    add("WARN", "name", "-", None, f"project name {PNAME!r} doesn't follow name.capcut (<batch>_<code> <Creator Name> v<N>)")
for fn in ("draft_info.json", "draft_content.json"):
    a, b = os.path.join(PROJ, fn), os.path.join(PROJ, "Timelines", MAIN or "-", fn)
    if os.path.isfile(a) and os.path.isfile(b) and open(a, "rb").read() != open(b, "rb").read():
        add("FAIL", "root-mirror", "-", None, f"the project-root {fn} differs from the main timeline's ({MAIN_NAME}): CapCut can open a stale copy",
            f"CapCut closed and backed up: copy Timelines\\<{MAIN_NAME}>\\{fn} over the root copy")
    elif os.path.isfile(b) and not os.path.isfile(a):
        add("WARN", "root-mirror", "-", None, f"the main timeline has {fn} but the project root has none")
# The project-root template-2.tmp (CapCut's backup copy of the main timeline) too (2026-11-22, CR-007 v3: kf_clock.py
# left it on the old keyframe clock and nothing caught it until the quality checker). In every project CapCut saved it is
# byte-identical to the main timeline's draft_content.json, the file CapCut loads; compared with that (else the main
# timeline's own template-2.tmp). Not part of the FINGERPRINT.
_rt = os.path.join(PROJ, "template-2.tmp")
_ref = next((p for p in (os.path.join(PROJ, "Timelines", MAIN or "-", n) for n in ("draft_content.json", "template-2.tmp"))
             if os.path.isfile(p)), None)
if os.path.isfile(_rt) and _ref and open(_rt, "rb").read() != open(_ref, "rb").read():
    add("FAIL", "root-mirror", "-", None,
        f"the project-root template-2.tmp differs from the main timeline's {os.path.basename(_ref)} ({MAIN_NAME}): CapCut can restore a stale copy",
        f"CapCut closed and backed up: copy Timelines\\<{MAIN_NAME}>\\{os.path.basename(_ref)} over the root template-2.tmp")

# ---------------------------------------------------------------- CapCut's main-track magnet (tools\capcut_magnet.py, 2026-11-21)
try:
    sys.path.insert(0, HERE)
    import capcut_magnet as _mag
    for r in _mag.check_project(PROJ):
        if r["packed"]:
            add("FAIL", "broll-packed", r["timeline"], 0.0, f"CapCut packed this timeline's B-roll back to back from f0 (now at f{r['starts_content'][:4]}, built at f{r['starts_info'][:4]}): every insert is off its word",
                f'CapCut closed: tools\\capcut_magnet.py "{PNAME}" --unpack --write, then --off --write')
        elif not r["main"] and not r["opened"] and (r["content_magnet"] if r["content_magnet"] is not None else r["info_magnet"]):
            add("WARN", "magnet-on", r["timeline"], None, "the main-track magnet is on in this timeline and CapCut hasn't opened it yet: opening it can pack its B-roll to f0",
                f'CapCut closed: tools\\capcut_magnet.py "{PNAME}" --off --write')
except Exception as e:
    add("WARN", "magnet-check", "-", None, f"the magnet check didn't run: {e}")

# ---------------------------------------------------------------- lip sync (sync_check.py, per file CapCut loads)
USE = {}
for tid, tname in TIMELINES:
    d = os.path.join(PROJ, "Timelines", tid)
    have = [fn for fn in ("draft_content.json", "draft_info.json") if os.path.isfile(os.path.join(d, fn))]
    USE[tid] = have[0] if have else None
    if len(have) == 2 and os.path.getmtime(os.path.join(d, "draft_info.json")) > os.path.getmtime(os.path.join(d, "draft_content.json")) + 2:
        add("WARN", "stale-file", tname, None, "draft_info.json is newer than draft_content.json, the file CapCut loads: an edit may be in the wrong file",
            "find which file holds the latest edit and make draft_content.json match")
SYNC = {}
if CUT:
    for fn in sorted({u for u in USE.values() if u}):
        r = subprocess.run([PY, "-I" if sys.flags.isolated else "-E", "-X", "utf8", os.path.join(HERE, "sync_check.py"), JOB, PROJ, fn], capture_output=True, text=True, encoding="utf-8", errors="replace")
        cur = None
        for line in r.stdout.splitlines():
            m = re.match(r"^(\S+)\s+" + re.escape(fn) + r"\s+(.*)$", line)
            if m:
                cur = m.group(1)
                SYNC.setdefault((cur, fn), {"summary": m.group(2), "runs": []})
                continue
            m = re.match(r"^\s+([\d.]+)-\s*([\d.]+) s\s+picture is ([+-][\d.]+) s from its voice \((.*)\)", line)
            if m and cur:
                SYNC[(cur, fn)]["runs"].append((float(m.group(1)), float(m.group(2)), float(m.group(3)), m.group(4)))
        if r.returncode not in (0, 1):
            add("WARN", "sync", "-", None, f"sync_check.py stopped on {fn}: {(r.stderr or '').strip()[-200:]}")
else:
    NOTCHECKED.append("lip sync, VO clips, caption-to-word timing: no _analysis\\cutlist.json in the job folder")

# ---------------------------------------------------------------- per timeline
_WAV = {}


def wav(p):
    if p in _WAV:
        return _WAV[p]
    try:
        w = wave.open(p)
        sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
        w.close()
        if sw == 3:
            a = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
            x = a[:, 0] | (a[:, 1] << 8) | (a[:, 2] << 16)
            x = np.where(x >= 1 << 23, x - (1 << 24), x).astype(np.float64) / (1 << 23)
        elif sw == 1:
            x = (np.frombuffer(raw, np.uint8).astype(np.float64) - 128) / 128
        else:
            x = np.frombuffer(raw, {2: np.int16, 4: np.int32}[sw]).astype(np.float64) / (2 ** (8 * sw - 1))
        if ch > 1:
            x = x.reshape(-1, ch).mean(1)
        _WAV[p] = (x, sr)
    except Exception:
        _WAV[p] = None
    return _WAV[p]


def norm(s):
    return re.sub(r"[^a-z0-9$%]", "", s.lower())


def cut2src(t):
    for c in CUT:
        a = c["tl_f"] / FPS
        n = (c["f_out"] - c["f_in"]) / FPS
        if a - 1e-6 <= t < a + n + 1e-6:
            return c["src_in"] + (t - a)
    return None


EMOJI_GAP_TOL_PX = 4   # emoji-box: the gap after the last word and the gap to the box edge may differ this much (canvas px,
# 1080 wide, about 1.5 px on a phone) before a WARN. CR-019 v2 (approved) is within 1.5; CR-059 v5's hooks differ by 3.5-7
EMOJI_GAP_FAIL_PX = 9  # emoji-box: gaps that differ by more than this are a FAIL, not a WARN (user 2026-11-19 on CR-019:
# "the spacing between the emoji and textbox should be equal"); CR-019 v1 H3 had 28 px after the word and 6 px to the edge
EMOJI_CROSS_PX = 1     # emoji-box: a face edge past the red box by more than this (anti-aliased edge pixels) is a FAIL


def emoji_box(tname, d, mats, hook_segs, emoji_segs):
    """emoji-box (R-HOOK-03; user 2026-11-19 on CR-019 v1: "the emoji is outside the red text box"): each hook emoji's
    visible face (its PNG's alpha box at the clip's scale, contain-fit to the canvas) must lie inside the red box drawn
    round its hook line (the boxes of touching lines count as one), with equal gaps after the last word and before the
    box's right edge. Measured with quick_fix.hook_line_geometry, the layout quick_fix.py --emoji-fit and render_job.py
    place emoji with (PEEAK\\review_render.text_layout, calibrated on CapCut)."""
    try:
        import math
        import quick_fix as QF
        import review_render as RR
    except Exception as e:
        NOTCHECKED.append(f"emoji inside its hook box ({tname}): the layout model didn't load ({type(e).__name__}: {e})")
        return
    cc = d.get("canvas_config") or {}
    CW, CH = cc.get("width", 1080), cc.get("height", 1920)
    for k, es in enumerate(emoji_segs, 1):
        e0 = es["target_timerange"]["start"]
        e1 = e0 + es["target_timerange"]["duration"]

        def ov(s):
            a = s["target_timerange"]["start"]
            return min(a + s["target_timerange"]["duration"], e1) - max(a, e0)
        hs = max(hook_segs, key=ov)
        if ov(hs) <= 0:
            continue
        t = e0 / 1e6
        em, hm = mats.get(es["material_id"], {}), mats.get(hs["material_id"], {})
        png = real(em.get("path", ""))
        if not png or not os.path.isfile(png):
            continue                                     # missing media is its own FAIL
        c = es.get("clip") or {}
        if hs.get("common_keyframes") or es.get("common_keyframes") or abs(c.get("rotation") or 0) > 0.01:
            NOTCHECKED.append(f"emoji inside its hook box: {tname} emoji #{k} or its hook moves or turns (look at it by eye)")
            continue
        G = QF.hook_line_geometry(hs, hm, CW, CH)
        if G["mask"] is None or G["rotated"]:
            continue                                     # a hook with no box has nothing to be inside
        w, h, fl, ft, fr, fb = QF.png_face(png)
        if (c.get("flip") or {}).get("horizontal"):
            fl, fr = w - fr, w - fl
        if (c.get("flip") or {}).get("vertical"):
            ft, fb = h - fb, h - ft
        sc = c.get("scale") or {}
        fw, fh = RR.contain(em.get("width") or w, em.get("height") or h, CW, CH)
        dw, dh = fw * abs(sc.get("x", 1.0)), fh * abs(sc.get("y", sc.get("x", 1.0)))
        cx = CW / 2 + (c.get("transform") or {}).get("x", 0.0) * CW / 2
        cy = CH / 2 - (c.get("transform") or {}).get("y", 0.0) * CH / 2
        L_, R_ = cx - dw / 2 + dw * fl / w, cx - dw / 2 + dw * fr / w      # the visible face on the canvas
        T_, B_ = cy - dh / 2 + dh * ft / h, cy - dh / 2 + dh * fb / h
        xa, ya = G["from_canvas"](L_, T_)
        xb, yb = G["from_canvas"](R_, B_)
        kx = G["to_canvas"](1, 0)[0] - G["to_canvas"](0, 0)[0]            # picture px -> canvas px
        ky = G["to_canvas"](0, 1)[1] - G["to_canvas"](0, 0)[1]
        mask = G["mask"]
        Hm, Wm = mask.shape
        xc, yc = int((xa + xb) / 2), int((ya + yb) / 2)
        name = os.path.basename(png)
        if not (0 <= xc < Wm and 0 <= yc < Hm and mask[yc, xc]):
            add("FAIL", "emoji-box", tname, t, f"emoji #{k} ({name}) sits outside its red hook box (its centre is off the box)",
                "place it inside the box: tools\\quick_fix.py --emoji-fit (PR-STUDIO-04)")
            continue
        cross = {"left": 0.0, "right": 0.0, "top": 0.0, "bottom": 0.0}
        for y in range(max(0, int(math.ceil(ya))), min(Hm, int(math.floor(yb)))):     # each face row: the red run round it
            if not mask[y, xc]:
                continue
            l = xc
            while l > 0 and mask[y, l - 1]:
                l -= 1
            r = xc + 1
            while r < Wm and mask[y, r]:
                r += 1
            cross["left"] = max(cross["left"], (l - xa) * kx)
            cross["right"] = max(cross["right"], (xb - r) * kx)
        for x in range(max(0, int(math.ceil(xa))), min(Wm, int(math.floor(xb)))):     # each face column
            if not mask[yc, x]:
                continue
            tt = yc
            while tt > 0 and mask[tt - 1, x]:
                tt -= 1
            bb = yc + 1
            while bb < Hm and mask[bb, x]:
                bb += 1
            cross["top"] = max(cross["top"], (tt - ya) * ky)
            cross["bottom"] = max(cross["bottom"], (yb - bb) * ky)
        over = {s: v for s, v in cross.items() if v > EMOJI_CROSS_PX}
        if over:
            add("FAIL", "emoji-box", tname, t, f"emoji #{k} ({name}) crosses its red hook box: "
                + ", ".join(f"{s} edge by {v:.0f} px" for s, v in over.items()),
                "place it inside the box: tools\\quick_fix.py --emoji-fit (PR-STUDIO-04)")
            continue
        if G.get("side") == "start" and G.get("box_l") is not None:   # CR-111: an emoji typed before the first word
            gl = G["to_canvas"](G["ink_l"], 0)[0] - R_                   # emoji to the first word's ink
            gr = L_ - G["to_canvas"](G["box_l"], 0)[0]                   # box's left edge to the emoji
            if abs(gl - gr) > EMOJI_GAP_TOL_PX:
                add("FAIL" if abs(gl - gr) > EMOJI_GAP_FAIL_PX else "WARN", "emoji-box", tname, t,
                    f"emoji #{k} ({name}) is inside its box but off centre: {gl:.0f} px before "
                    f"{G['visible'].split(' ')[0]!r}, {gr:.0f} px to the box edge (equal gaps: user, 2026-11-19)",
                    "centre it: tools\\quick_fix.py --emoji-fit (PR-STUDIO-04)")
        elif G["box_r"] is not None:
            gl = L_ - G["to_canvas"](G["ink_r"], 0)[0]
            gr = G["to_canvas"](G["box_r"], 0)[0] - R_
            if abs(gl - gr) > EMOJI_GAP_TOL_PX:
                add("FAIL" if abs(gl - gr) > EMOJI_GAP_FAIL_PX else "WARN", "emoji-box", tname, t,
                    f"emoji #{k} ({name}) is inside its box but off centre: {gl:.0f} px after "
                    f"{G['visible'].split(' ')[-1]!r}, {gr:.0f} px to the box edge (equal gaps: user, 2026-11-19)",
                    "centre it: tools\\quick_fix.py --emoji-fit (PR-STUDIO-04)")


WSRC = [(norm(w.get("w", "")), cut2src(w["s"])) for w in WORDS if "s" in w]
BR = jload(os.path.join(AN, "breaks.json")) or {}
BRSRC = sorted(v for v in (cut2src(t) for t in BR.values() if isinstance(t, (int, float))) if v is not None)
SUMMARY = []


# ---------------------------------------------------------------- the Lead Editor's 10 (team Slack, 2026-11-27; BETA 0.05 PR-QC-02)
def notion_title():
    """The full Notion name: BRIEF.md (saved at intake), else a long job folder name, else JOB_NOTES.md line 1 if it looks like one."""
    named = re.compile(r"^(?:Batch \d+|\S+)_[A-Z]+-\d+\s?_\S")        # "Oct26_C-54 _..." and "Batch 46_CR-013 _..." / "Batch 42_CR-052_..."
    brief = os.path.join(AN, "BRIEF.md")
    if os.path.isfile(brief):                                         # "Full Notion name (for name.files): <name>", with or without backticks
        m = re.search(r"Full Notion name[^:\n]*:\s*`?([^`\n]+?)`?\s*$", open(brief, encoding="utf-8").read(), re.M)
        if m and named.match(m.group(1).strip()):
            return m.group(1).strip()
    if named.match(os.path.basename(JOB)):
        return os.path.basename(JOB)
    notes = os.path.join(AN, "JOB_NOTES.md")
    if os.path.isfile(notes):
        first = open(notes, encoding="utf-8").readline().strip().lstrip("# ").strip()
        if named.match(first):
            return first
    return None


TITLE = notion_title()
_mk = re.search(r"_\s*((?:USA|US|AUSTRALIA|AUS|AU)(?:\s*,\s*(?:USA|US|AUSTRALIA|AUS|AU))*)\s*(?=_|$)", TITLE or "", re.I)   # CO-BRAND-03: the market is in the name
_mset = {"AU" if t.strip().upper().startswith("AU") else "USA" for t in _mk.group(1).split(",")} if _mk else set()
MARKET = "BOTH" if len(_mset) > 1 else (next(iter(_mset)) if _mset else None)   # BOTH = "USA,Australia": spelling is the Lead Editor's call
US_AU = {"odor": "odour", "odors": "odours", "odorless": "odourless", "color": "colour", "colors": "colours",
         "colorful": "colourful", "flavor": "flavour", "flavors": "flavours", "favorite": "favourite",
         "favorites": "favourites", "favor": "favour", "honor": "honour", "neighbor": "neighbour", "behavior": "behaviour",
         "humor": "humour", "labor": "labour", "realize": "realise", "realized": "realised",   # spelling only: mom/mum is a different spoken word
         "apologize": "apologise", "organize": "organise", "deodorize": "deodorise", "deodorizer": "deodoriser",
         "center": "centre", "gray": "grey", "fiber": "fibre", "liter": "litre", "jewelry": "jewellery",
         "traveled": "travelled", "canceled": "cancelled", "analyze": "analyse", "aluminum": "aluminium", "cozy": "cosy",
         "pajamas": "pyjamas", "skeptical": "sceptical"}
HOOK_TL = re.compile(r"(?i)h\d+")                                 # hook timelines: H1, H2, ...
PROD_DIR = re.compile(r"MANLY PRODUCT|[\\/]SOLUTION[\\/]PRODUCT", re.I)   # broll_suggest.py's product folders: a FAIL
PROD_NAME = re.compile(r"manly|bottle|packshot|product|box|kit", re.I)   # shortcut: job-local copies keep only their name, so a WARN the strategist rules on

EMOJI_DIR = re.compile(r"09 POP-UPS & GRAPHICS[\\/]EMOJI[\\/]", re.I)    # the iOS emoji library (quick_fix.py EMOJI_LIB)
CAPPOS, FIRST_MANLY, PRODUCT, HOOK_NAMED = {}, {}, {}, {}

for tid, tname in TIMELINES:
    use = USE[tid]
    if not use:
        add("FAIL", "files", tname, None, "this timeline has no draft_content.json or draft_info.json")
        continue
    d = json.load(open(os.path.join(PROJ, "Timelines", tid, use), encoding="utf-8"))
    dur_us = d.get("duration") or 0
    NF = int(round(dur_us / F))
    mats = {}
    for k, l in (d.get("materials") or {}).items():
        if isinstance(l, list):
            for m in l:
                if isinstance(m, dict) and "id" in m:
                    mats[m["id"]] = m

    # --- classify tracks
    tracks, text_idx = [], []
    for ti, t in enumerate(d.get("tracks", [])):
        nm = (t.get("name") or "").strip()
        segs = sorted(t.get("segments", []), key=lambda s: s["target_timerange"]["start"])
        paths = [real(mats.get(s["material_id"], {}).get("path", "")) for s in segs]
        role = None
        if t["type"] == "video":
            small_png = segs and all(p.lower().endswith(".png") and abs(((s.get("clip") or {}).get("scale") or {}).get("x", 1)) < 0.6
                                     for s, p in zip(segs, paths))
            if nm == "A-ROLL" or (not nm and any(paths) and sum(is_aroll(p) for p in paths if p) > len([p for p in paths if p]) / 2):
                role = "A-ROLL"
            elif nm == "EMOJI" or (not nm and small_png):
                role = "EMOJI"
            elif nm in ("", "B-ROLL"):
                role = "B-ROLL"
            else:
                role = nm
        elif t["type"] == "audio":
            role = "VO" if nm == "VO" or any(is_vo(p) for p in paths if p) else (nm or "AUDIO")
        elif t["type"] == "text":
            role = nm or None
            text_idx.append(len(tracks))
        else:
            role = nm or t["type"]
        tracks.append({"i": ti, "role": role, "name": nm, "type": t["type"], "segs": segs, "paths": paths})
    if not any(x["role"] == "CAPTIONS" for x in tracks):
        un = [i for i in text_idx if tracks[i]["role"] is None]
        if un:
            big = max(un, key=lambda i: len(tracks[i]["segs"]))
            tracks[big]["role"] = "CAPTIONS"
            add("INFO", "tracks", tname, None, f"track names missing: captions taken as the text track with the most items ({len(tracks[big]['segs'])})")
    for x in tracks:
        x["role"] = x["role"] or "TEXT"
    by = lambda role: [x for x in tracks if x["role"] == role]
    st = lambda s: s["target_timerange"]["start"] / 1e6
    en = lambda s: (s["target_timerange"]["start"] + s["target_timerange"]["duration"]) / 1e6

    # --- media: missing, past its end, speed, sub-frame edges
    missing = {}
    for x in tracks:
        for s, p in zip(x["segs"], x["paths"]):
            a, b = s["target_timerange"]["start"], s["target_timerange"]["start"] + s["target_timerange"]["duration"]
            for v in (a, b):
                if abs(v / F - round(v / F)) > 0.02:
                    add("FAIL", "sub-frame", tname, v / 1e6, f"{x['role']} item edge {v / F:.2f} f is not on a whole frame (capcut.joins)",
                        "snap it to the frame: capcut_snap_joins.py")
                    break
            if x["type"] not in ("video", "audio") or not p:
                continue
            if not os.path.isfile(p):
                missing.setdefault(p, []).append(st(s))
                continue
            m = mats.get(s["material_id"], {})
            srt = s.get("source_timerange")
            if m.get("type") != "photo" and srt and m.get("duration"):
                over = (srt["start"] + srt["duration"] - m["duration"]) / F
                if over > 0.5:
                    add("FAIL", "past-media-end", tname, en(s) - over / FPS,
                        f"{x['role']} clip {os.path.basename(p)} runs {over:.1f} f past the end of its media: black or frozen frames",
                        "trim the clip's tail back inside the media")
            sp = s.get("speed", 1.0) or 1.0
            if x["role"] in ("A-ROLL", "VO") and abs(sp - 1) > 1e-6:
                add("WARN", "speed", tname, st(s), f"{x['role']} clip plays at speed {sp:g}: not a trim (sync.trim_only)", "set speed 1 and trim instead")
    for p, ts in missing.items():
        add("FAIL", "missing-media", tname, min(ts), f"media missing on disk ({len(ts)} item(s)): {p}", "relink or restore the file (never move files a project uses)")

    # --- picture: frames with no picture, stutter, jitter (visible = top video track at each frame, overlays excluded)
    vis = [None] * NF
    for x in tracks:
        if x["type"] != "video" or x["role"] == "EMOJI":
            continue
        for s, p in zip(x["segs"], x["paths"]):
            if not s.get("visible", True):
                continue
            a, n = s["target_timerange"]["start"] / F, s["target_timerange"]["duration"] / F
            srt = s.get("source_timerange") or {"start": 0}
            sp = s.get("speed", 1.0) or 1.0
            for f in range(max(0, int(round(a))), min(NF, int(round(a + n)))):
                vis[f] = (x["i"], id(s), x["role"], p, srt["start"] / F + (f - a) * sp)
    for a, b in runs([f for f in range(NF) if vis[f] is None]):
        add("FAIL", "no-picture", tname, a / FPS, f"no picture for {b - a + 1} frame(s) (frames {a}-{b}): black on screen", "close the gap or cover it")
    for f in range(1, NF):
        p0, p1 = vis[f - 1], vis[f]
        if not p0 or not p1 or p0[1] == p1[1] or p0[2] != "A-ROLL" or p1[2] != "A-ROLL" or p0[3] != p1[3]:
            continue
        g = p1[4] - p0[4] - 1                      # source frames skipped (+) or repeated (-) at this join
        if g <= -0.5 and g >= -15.5:
            add("FAIL", "stutter", tname, f / FPS, f"A-roll goes back {-g:.0f} f at this join: the same moment plays twice (stutter)",
                "trim the earlier clip's tail or the later clip's head so the source runs forward")
        elif 0.5 <= g <= 3.5:
            add("WARN", "jitter", tname, f / FPS, f"A-roll skips {g:.0f} f of continuous footage at this join: reads as a jump/jitter",
                "cut a real pause instead, or cover the join with B-roll")
    for x in by("A-ROLL"):
        for s in x["segs"]:
            srt = s.get("source_timerange")
            if srt and abs(srt["start"] / F - round(srt["start"] / F)) > 0.02:
                add("WARN", "offgrid-source", tname, st(s), f"A-roll clip starts {srt['start'] / F:.2f} f into its source, between frames: a frame can repeat or drop")

    # --- B-roll: reuse, hold, moves, sound
    seen = {}
    lo, hi = min(HOLD[0], NHOLD[0]), max(HOLD[1], NHOLD[1])
    for x in by("B-ROLL"):
        for s, p in zip(x["segs"], x["paths"]):
            if not p:
                continue
            key = os.path.normcase(p)
            if key in seen:
                add("FAIL", "broll-reuse", tname, st(s), f"B-roll {os.path.basename(p)} is used twice in this video (also at {seen[key]:.2f} s) (broll.reuse)", "pick a fresh clip")
            seen.setdefault(key, st(s))
            dd = en(s) - st(s)
            if dd > hi + 0.5 / FPS:                                      # PR-QC-02 item 4: B-roll 2 s max (the user, 2026-11-27)
                add("FAIL", "broll-hold", tname, st(s), f"B-roll {os.path.basename(p)} held {dd:.2f} s, over {hi:g} s (broll.hold_s / broll.named_hold_s)",
                    "cut it to 2 s or less; a long line gets a second shot")
            elif dd < lo - 1e-3:
                add("WARN", "broll-hold", tname, st(s), f"B-roll {os.path.basename(p)} held {dd:.2f} s, under {lo:g} s (broll.hold_s / broll.named_hold_s)")
            if animated(s):
                add("WARN", "broll-move", tname, st(s), f"B-roll {os.path.basename(p)} moves (keyframes): B-roll is held still (broll.zoom)")
            if (s.get("volume", 1.0) or 0) > 0.01 and mats.get(s["material_id"], {}).get("type") != "photo":   # a still has no sound
                add("FAIL", "broll-sound", tname, st(s), f"B-roll {os.path.basename(p)} has its own sound on (volume {s.get('volume'):g}): B-roll is always muted (PR-QC-02 item 9)", "mute it")
            srt = s.get("source_timerange")
            if not NOFOOT and srt and mats.get(s["material_id"], {}).get("type") != "photo" and os.path.isfile(p):
                try:
                    bad = footage_flags(p, srt["start"] / 1e6, srt["duration"] / 1e6)
                except Exception as e:                       # no OpenCV, or a file it can't read: say so once
                    bad = []
                    msg = f"footage quality: not checked ({type(e).__name__}: {str(e)[:100]})"
                    if msg not in NOTCHECKED:
                        NOTCHECKED.append(msg)
                if bad:
                    add("WARN", "footage", tname, st(s), f"B-roll {os.path.basename(p)} looks {' and '.join(bad)} in the part used (a heuristic: look at it)",
                        "swap the clip or fix exposure in the edit: every clip sharp and properly exposed")
    # Keyframe clock (R-CAPCUT-04, 2026-11-21): CapCut times a clip's keyframes in SOURCE time (source_timerange.start +
    # offset x speed). An animated move written from the clip's start (0 .. duration) on a clip cut from later in the take
    # is "already past" on every frame, so CapCut holds its last value for the whole clip (CR-007 v2's export).
    for tr in tracks:
        if tr.get("type") != "video":
            continue
        for s in tr["segs"]:
            s0 = (s.get("source_timerange") or {}).get("start") or 0
            sp = float(s.get("speed") or 1.0)
            dd = s["target_timerange"]["duration"]
            for k in s.get("common_keyframes") or []:
                kl = k.get("keyframe_list") or []
                vals = {tuple(x.get("values") or []) for x in kl}
                if len(kl) < 2 or len(vals) < 2:
                    continue
                offs = [x["time_offset"] for x in kl]
                lo_s, hi_s = s0 - F / 2, s0 + dd * sp + F / 2
                nm = k.get("property_type", "?").replace("KFType", "")
                if all(o < lo_s or o > hi_s for o in offs):
                    last = max(kl, key=lambda q: q["time_offset"]) if max(offs) < lo_s else min(kl, key=lambda q: q["time_offset"])
                    add("FAIL", "kf-clock", tname, st(s),
                        f"{tr['role'] or 'video'} clip's {nm} move never plays in CapCut: its keyframes are timed from the clip start "
                        f"(0-{dd / 1e6:.2f} s) but CapCut reads source time ({s0 / 1e6:.2f}-{(s0 + dd * sp) / 1e6:.2f} s), so it "
                        f"holds {round((last.get('values') or [0])[0], 3)} the whole clip (R-CAPCUT-04)",
                        "rebuild with the fixed build_capcut_seg.py, or tools\\kf_clock.py --write on a new version")
                elif any(o < lo_s or o > hi_s for o in offs):
                    add("WARN", "kf-clock", tname, st(s),
                        f"{tr['role'] or 'video'} clip's {nm} move has keyframes outside the clip's own source time "
                        f"({s0 / 1e6:.2f}-{(s0 + dd * sp) / 1e6:.2f} s): only part of it plays (R-CAPCUT-04)", "check it on a still")
    moves = sum(animated(s) for x in by("A-ROLL") + by("B-ROLL") for s in x["segs"])
    if moves > KF_MAX:
        add("WARN", "keyframes", tname, None, f"{moves} animated moves in this video, keyframes.max is {KF_MAX}")
    for x in by("A-ROLL"):
        loud = [s for s in x["segs"] if (s.get("volume", 1.0) or 0) > 0.01]
        if loud and by("VO"):
            add("WARN", "aroll-sound", tname, st(loud[0]), f"{len(loud)} A-roll clip(s) have their own sound on under the VO (doubled voice or echo)", "set the A-roll volume to 0")

    # --- VO: rebuild the voice track, holes, past file end, clicks, peaks
    vsegs = sorted([s for x in by("VO") for s in x["segs"]], key=lambda s: s["target_timerange"]["start"])
    vo, sr = None, None
    for s in vsegs:
        p = real(mats.get(s["material_id"], {}).get("path", ""))
        w = wav(p) if p.lower().endswith(".wav") and os.path.isfile(p) else None
        if w is None:
            continue
        x, r = w
        if sr is None:
            sr = r
            vo = np.zeros(int(dur_us / 1e6 * sr) + sr)
        if r != sr:
            add("WARN", "vo-rate", tname, st(s), f"VO clip {os.path.basename(p)} is {r} Hz, the others {sr} Hz: not rebuilt")
            continue
        srt = s.get("source_timerange") or {"start": 0}
        a, n = round(srt["start"] / 1e6 * sr), round(s["target_timerange"]["duration"] / 1e6 * sr)
        t0 = round(s["target_timerange"]["start"] / 1e6 * sr)
        seg = x[a:a + n] * float(s.get("volume", 1.0) or 0)
        if len(seg) < n - sr * 0.002:
            add("FAIL", "vo-past-end", tname, (t0 + len(seg)) / sr, f"VO clip {os.path.basename(p)} runs {(n - len(seg)) / sr * 1000:.0f} ms past its file end: silence",
                "trim its tail back inside the file")
        vo[t0:t0 + len(seg)] += seg
    if vo is not None:
        vo = vo[:int(dur_us / 1e6 * sr)]
        env = 20 * np.log10(np.sqrt(np.convolve(vo ** 2, np.ones(int(sr * .01)) / int(sr * .01), "same")) + 1e-9)
        speech = lambda t1, t2: float((env[int(t1 * sr):max(int(t1 * sr) + 1, int(t2 * sr))] > -40).mean()) if t2 > t1 else 0.0
        # holes between VO clips with speech either side
        for s0, s1 in zip(vsegs, vsegs[1:]):
            g0, g1 = en(s0), st(s1)
            if g1 - g0 > 0.5 / FPS and speech(g0 - 0.05, g0) > 0.5 and speech(g1, g1 + 0.05) > 0.5:
                add("FAIL", "vo-hole", tname, g0, f"{(g1 - g0) * 1000:.0f} ms with no VO between two speaking clips: a dropout", "close the gap (ripple) or check the trim")
        # clicks: a join that breaks the waveform shows as a one-sample outlier of the second difference, far above
        # anything in the 10 ms around it (a plosive or hiss onset raises the whole neighbourhood, so it doesn't count)
        d2 = np.abs(vo[2:] - 2 * vo[1:-1] + vo[:-2])
        w10 = int(sr * .01)
        for s in vsegs[1:]:
            j = int(round(st(s) * sr)) - 2                       # d2 index of the first sample of the new clip
            if j < w10 or j + w10 > len(d2):
                continue
            at = d2[j - 1:j + 3].max()
            ref = np.percentile(np.r_[d2[j - w10:j - 3], d2[j + 4:j + w10]], 99.5)
            if at > 6 * ref and at > 0.03:
                add("WARN", "vo-click", tname, (j + 2) / sr, f"possible click at a VO join: the waveform jumps {at:.3f} where {ref:.3f} is normal around it",
                    "listen (per-clip VO has no edge fades, L7.3 item 9); trim a frame if it ticks")
        clip_n = int((np.abs(vo) >= 0.9886).sum())
        if clip_n:
            add("FAIL", "vo-peak", tname, float(np.argmax(np.abs(vo))) / sr, f"{clip_n} VO samples at or above -0.1 dBFS (clipping): no distorted VO (PR-QC-02 item 9)",
                "turn the clip down (warn_fix.py vo-peak); if it's distorted in the file itself, flag it for a re-take")
        if vsegs:
            if st(vsegs[0]) > 2 / FPS:
                add("FAIL", "dead-air", tname, 0.0, f"{st(vsegs[0]) * FPS:.0f} f before the first VO clip: start the moment they talk (PR-QC-02 item 6)",
                    "trim the head so the voice starts on frame 0")
            if dur_us / 1e6 - en(vsegs[-1]) > 2 / FPS:
                add("WARN", "dead-air", tname, en(vsegs[-1]), f"{(dur_us / 1e6 - en(vsegs[-1])) * FPS:.0f} f of picture after the last VO clip")
    elif vsegs:
        NOTCHECKED.append(f"{tname}: VO not rebuilt (no readable .wav clips): dropouts, clicks, speech in caption gaps")

    # --- captions
    caps = sorted([s for x in by("CAPTIONS") for s in x["segs"]], key=lambda s: s["target_timerange"]["start"])
    # CR-111 (2026-11-21): an OFFER CARD track (an offer the brief keeps on screen the whole video) carries no spoken words,
    # so it never counts as text covering a VO head or a caption gap (it would hide every caption-lock and caption-missing)
    others = [s for x in tracks if x["type"] == "text" and x["role"] not in ("CAPTIONS", "OFFER CARD", "OFFER LINES") for s in x["segs"]]   # CR-105: OFFER LINES, the timed lines under the card, carry no spoken words either
    txt = lambda s: text_of(mats.get(s["material_id"], {})).replace("\n", " ").strip()
    vo_heads = sorted({int(round(s["target_timerange"]["start"] / F)) for s in vsegs
                       if is_vo(real(mats.get(s["material_id"], {}).get("path", "")))})
    cap_iv = [(int(round(st(s) * FPS)), int(round(en(s) * FPS)), s) for s in caps]
    other_iv = sorted((int(round(st(o) * FPS)), int(round(en(o) * FPS))) for o in others)
    text_on = lambda f: any(a <= f < b for a, b in other_iv)          # a pill or hook text on screen at frame f
    for h in vo_heads:
        on = [c for c in cap_iv if c[0] <= h < c[1]]
        if on and on[0][0] < h:
            add("FAIL", "caption-lock", tname, h / FPS, f"caption {txt(on[0][2])!r} runs across a VO clip cut ({h - on[0][0]} f after it starts): "
                "a caption splits at each clip head (caption.lock_to_vo)", "end it on this frame and start the next caption here")
        elif not on and not text_on(h) and vo is not None and speech(h / FPS, h / FPS + 0.2) > 0.3:
            add("FAIL", "caption-lock", tname, h / FPS, "a VO clip starts here with no caption or text on screen (caption.lock_to_vo)", "start a caption on this frame")
    for i, s in enumerate(caps):
        t = txt(s)
        if re.search(r"(?<!\d)[.,](?!com\b)|[.,](?!\d|com\b)", t):
            add("FAIL", "caption-punct", tname, st(s), f"caption {t!r} has a comma or full stop (caption.punctuation)", "remove it")
        # a caption split at a clip cut reads as one: measure the run of same-text captions that touch
        prev_same = i > 0 and txt(caps[i - 1]) == t and abs(st(s) - en(caps[i - 1])) * FPS <= 0.5
        if not prev_same:
            j, end = i, en(s)
            while j + 1 < len(caps) and txt(caps[j + 1]) == t and abs(st(caps[j + 1]) - end) * FPS <= 0.5:
                j += 1
                end = en(caps[j])
            dd = end - st(s)
            if dd < CAP_MIN - 1e-3:
                at_cut = int(round(st(s) * FPS)) in vo_heads or int(round(end * FPS)) in vo_heads
                add("WARN", "caption-short", tname, st(s), f"caption {t!r} shows {dd:.2f} s, under caption.min_s" + (" (at a clip cut)" if at_cut else ""))
        if i + 1 < len(caps):
            g = (st(caps[i + 1]) - en(s)) * FPS
            if g < -0.5:
                add("FAIL", "caption-overlap", tname, st(caps[i + 1]), f"captions {t!r} and {txt(caps[i + 1])!r} overlap {-g:.0f} f: two captions on screen", "end the first where the next starts")
            elif g > 0.5:
                g0, g1 = en(s), st(caps[i + 1])
                if all(text_on(f) for f in range(int(round(g0 * FPS)), int(round(g1 * FPS)))):
                    continue                                              # pills or hook text cover the whole gap
                if vo is not None and speech(g0, g1) > 0.15:
                    add("FAIL", "caption-missing", tname, g0, f"{g:.0f} f after {t!r} with words heard and no caption or text on screen", "extend or add the caption")
                else:
                    add("WARN", "caption-gap", tname, g0, f"{g:.0f} f gap after caption {t!r} (caption.back_to_back)")
    if caps and vsegs and abs(en(caps[-1]) - en(vsegs[-1])) * FPS > 0.5:
        add("WARN", "caption-end", tname, en(caps[-1]), f"last caption ends {(en(caps[-1]) - en(vsegs[-1])) * FPS:+.0f} f from the last VO frame (caption.back_to_back)")
    # mid-clip caption starts: on a measured break (breaks.json, set on the onset at build time) they are fine; otherwise
    # say how far Whisper puts the first word (Whisper jitters ~0.1 s, so these are "check by ear", never proof)
    if caps and CUT:
        ar = [(s["target_timerange"]["start"] / 1e6, s["target_timerange"]["duration"] / 1e6, (s.get("source_timerange") or {"start": 0})["start"] / 1e6, s.get("speed", 1.0) or 1.0)
              for x in by("A-ROLL") for s in x["segs"]]
        def src2tl(ts):
            return [a + (ts - s0) / sp for a, n, s0, sp in ar if s0 - 1e-4 <= ts < s0 + n * sp + 1e-4]
        def tl2src(t):
            return next((s0 + (t - a) * sp for a, n, s0, sp in ar if a - 1e-6 <= t < a + n - 1e-6), None)
        heads = set(vo_heads)
        mids = []
        for s in caps:
            if int(round(st(s) * FPS)) in heads:
                continue
            src = tl2src(st(s))
            on_break = src is not None and any(abs(b - src) * FPS <= 0.6 for b in BRSRC)
            words = txt(s).split()
            fw = norm(words[0]) if words else ""
            cand = [tl for wn, ws in WSRC if fw and wn == fw and ws is not None for tl in src2tl(ws) if abs(tl - st(s)) < 0.6]
            df = (st(s) - min(cand, key=lambda v: abs(v - st(s)))) * FPS if cand else None
            mids.append((s, on_break, df))
        # breaks.json describes this project only if most mid-clip captions sit on it (hand edits move captions off it)
        breaks_fit = bool(BRSRC) and mids and sum(m[1] for m in mids) >= 0.5 * len(mids)
        if BRSRC and mids and not breaks_fit:
            add("INFO", "caption-break", tname, None, f"only {sum(m[1] for m in mids)} of {len(mids)} mid-clip captions sit on breaks.json "
                "(hand edits since the build?): their timing is checked against Whisper only")
        for s, on_break, df in mids:
            if on_break:
                continue                                              # on a measured break
            if breaks_fit:
                add("WARN", "caption-break", tname, st(s), f"caption {txt(s)!r} starts mid-clip on no measured break"
                    + (f"; Whisper puts its first word {df:+.0f} f from it" if df is not None else ""),
                    "check the onset on a band strip and start it there (caption.break)")
            elif df is not None and (df > 2 or df < -3):
                add("WARN", "caption-late" if df > 0 else "caption-early", tname, st(s),
                    f"caption {txt(s)!r} starts {abs(df):.0f} f {'after' if df > 0 else 'before'} its first word (Whisper time)", "check the onset on a band strip (caption.break)")

    # --- caption words against what is said (caption-words; time saver 5, user 2026-11-21: CR-019's N15-N17 were captions
    # holding a word nobody says). Two models hear each voice clip again; every finding is a WARN, settled by ear.
    if EARS is not None and caps and vo is not None:
        try:
            cw = CW.check(vo, sr, [(st(s), en(s), txt(s)) for s in caps], [(st(s), en(s)) for s in vsegs], EARS)
        except Exception as e:
            cw = []
            NOTCHECKED.append(f"{tname}: caption words not heard ({type(e).__name__}: {str(e)[:160]})")
        for f in cw:
            hv = "; ".join(f"{m} hears {t!r}" for m, t in f["heard"].items())
            ws = ", ".join(repr(w) for w in f["words"])
            if f["kind"] == "extra":
                add("WARN", "caption-words", tname, f["t"], f"caption {f['caption']!r} has {ws}, which neither model hears ({hv})",
                    "listen: if it isn't said, take it out of the caption (R-CAP-04, word for word)")
            else:
                add("WARN", "caption-words", tname, f["t"], f"caption {f['caption']!r} lacks {ws}, which both models hear ({hv})",
                    "listen: if it is said, put it in the caption (R-CAP-04, word for word)")
    elif EARS is not None and caps:
        NOTCHECKED.append(f"{tname}: caption words not heard (no VO track rebuilt)")

    # --- hook emoji inside its red box (emoji-box)
    if by("HOOK") and by("EMOJI"):
        emoji_box(tname, d, mats, [s for x in by("HOOK") for s in x["segs"]], [s for x in by("EMOJI") for s in x["segs"]])

    # --- the Lead Editor's 10 (PR-QC-02, team Slack 2026-11-27)
    if MARKET in ("AU", "BOTH"):                                             # item 5: AU spelling in AU ads
        for s in [s for x in tracks if x["type"] == "text" for s in x["segs"]]:
            for w in re.findall(r"[A-Za-z]+", txt(s)):
                if w.lower() in US_AU:
                    add("FAIL" if MARKET == "AU" else "WARN", "au-spelling", tname, st(s),
                        f"{txt(s)!r}: {w!r} is US spelling" + (" in an AU ad" if MARKET == "AU" else "; this ad runs in the USA and Australia, so AU or US spelling is the Lead Editor's call"),
                        f"spell it {US_AU[w.lower()]!r}" if MARKET == "AU" else f"ask; AU would be {US_AU[w.lower()]!r}")
    pos = lambda s: tuple(round(((s.get("clip") or {}).get("transform") or {}).get(k, 0.0), 3) for k in ("x", "y"))
    if caps:                                                                 # item 5: one caption position
        ps = [pos(c) for c in caps]
        main = max(set(ps), key=ps.count)
        CAPPOS[tname] = main
        pops = [(st(s), en(s)) for x in tracks if x["type"] == "video" and x["role"] not in ("A-ROLL", "B-ROLL", "EMOJI") for s in x["segs"]]
        for s, p in zip(caps, ps):
            if abs(p[0] - main[0]) <= 0.002 and abs(p[1] - main[1]) <= 0.002:
                continue
            if abs(p[0] - main[0]) <= 0.002 and p[1] > main[1] and any(a < en(s) and st(s) < b for a, b in pops):
                continue                                                     # higher while a picture pop-up shows (CR-019; the user, 2026-11-27)
            add("FAIL", "caption-position", tname, st(s), f"caption {txt(s)!r} sits at x {p[0]:g}, y {p[1]:g}; the captions sit at x {main[0]:g}, y {main[1]:g}",
                "put it back at the captions' position (higher only while a picture pop-up is on screen)")
    if HOOK_TL.fullmatch(tname):
        hooks = [s for x in tracks if x["type"] == "text" and x["role"] not in ("CAPTIONS", "OFFER CARD", "OFFER LINES") for s in x["segs"]]
        if not any(st(s) * FPS < 0.5 for s in hooks):                        # item 6: hook text from frame 1 on every hook
            first = min((st(s) for s in hooks), default=None)
            add("FAIL", "hook-text", tname, first or 0.0, "no hook text on this hook's first frame" + (f" (it starts at {first * FPS:.0f} f)" if hooks else " (no hook text at all)"),
                "start the hook text on frame 0, in the brief's words")
        box = [s for x in by("HOOK") for s in x["segs"]] or [s for s in hooks if st(s) * FPS < 0.5]
        hook_f = min(NF, int(round(max((en(s) for s in box), default=0) * FPS)))   # an H timeline holds the whole video: the hook ends with its text
        f0 = 0
        for f in range(1, hook_f + 1):                                       # item 4: hook clips about 2 s
            if f < hook_f and vis[f] and vis[f0] and vis[f][1] == vis[f0][1]:
                continue
            if vis[f0] and (f - f0) / FPS > HOOK_CLIP + 1e-6:
                add("WARN", "hook-clip", tname, f0 / FPS, f"one shot holds {(f - f0) / FPS:.1f} s of the hook: hook clips are about 2 s (hook.clip_max_s {HOOK_CLIP:g})",
                    "cut to B-roll or another angle near the 2 s mark")
            f0 = f
    anim = {m["id"] for m in (d.get("materials") or {}).get("material_animations", []) if isinstance(m, dict) and m.get("animations")}
    for x in tracks:                                                         # items 12-13: no stickers, no sticker animations
        overlay = x["type"] in ("text", "sticker") or x["role"] == "EMOJI" or (x["type"] == "video" and x["role"] not in ("A-ROLL", "B-ROLL"))
        for s in x["segs"]:
            if x["type"] == "sticker":
                add("FAIL", "sticker", tname, st(s), "a CapCut sticker is on screen: iOS emoji PNGs only, no stickers", "replace it with the iOS PNG from the EMOJI library")
            elif anim & set(s.get("extra_material_refs") or []):
                add("FAIL" if overlay else "WARN", "sticker-anim" if overlay else "clip-anim", tname, st(s),
                    f"{x['role']} item has a CapCut animation: " + ("no sticker or text animations (keep it organic)" if overlay else "hard cuts by default (R-MOVE-01)"),
                    "remove it (Animation: None)")
    for x in by("EMOJI"):
        for s, p in zip(x["segs"], x["paths"]):
            if p and not EMOJI_DIR.search(p):
                add("FAIL", "emoji-ios", tname, st(s), f"emoji {os.path.basename(p)} isn't from the iOS EMOJI library", "use the iOS PNG from MANLY CONTENTS\\09 POP-UPS & GRAPHICS\\EMOJI")
    names = [st(c) for c in caps if re.search(r"\bmanly\b", txt(c), re.I)]  # item 3: the VO names Manly here first
    if CUT and WSRC:   # CR-105 (2026-12-14): hooks with no captions (a printed post) name Manly in the VO itself: the cut's
        # own word "Manly" (cut_words.json, on the A-ROLL clip that plays it) counts as much as a caption holding it
        _ar = [(s["target_timerange"]["start"] / 1e6, s["target_timerange"]["duration"] / 1e6,
                (s.get("source_timerange") or {"start": 0})["start"] / 1e6, s.get("speed", 1.0) or 1.0) for x in by("A-ROLL") for s in x["segs"]]
        names += [a + (ws - s0) / sp for wn, ws in WSRC if wn == "manly" and ws is not None
                  for a, n, s0, sp in _ar if s0 - 1e-4 <= ws < s0 + n * sp - 1e-4]
    FIRST_MANLY[tname] = min(names) if names else None
    if HOOK_TL.fullmatch(tname):                                             # named inside the hook itself (before its text ends)
        HOOK_NAMED[tname] = bool(names) and min(names) < hook_f / FPS
    PRODUCT[tname] = [(st(s), p, "FAIL" if PROD_DIR.search(p) else "WARN") for x in tracks
                      if x["type"] == "video" and x["role"] not in ("A-ROLL", "EMOJI")
                      for s, p in zip(x["segs"], x["paths"]) if p and (PROD_DIR.search(p) or PROD_NAME.search(os.path.basename(p)))]

    # --- sync results for this timeline
    sres = SYNC.get((tname, use))
    if sres:
        for a, b, off, w in sres["runs"]:
            add("FAIL", "lip-sync", tname, a, f"picture is {off:+.3f} s from its voice for {a:.2f}-{b:.2f} s ({w})", "trim picture and voice together (resync_trim.py)")
    SUMMARY.append(f"{tname}: {use}, {dur_us / 1e6:.2f} s, tracks " + ", ".join(f"{x['role']}({len(x['segs'])})" for x in tracks)
                   + (f"; sync: {sres['summary']}" if sres else ""))

# ---------------------------------------------------------------- the Lead Editor's 10 across the timelines (PR-QC-02)
if len(set(CAPPOS.values())) > 1:                                            # item 5: the hooks and the body share one position
    _ps = list(CAPPOS.values())
    _main = max(set(_ps), key=_ps.count)
    for _t, _p in CAPPOS.items():
        if abs(_p[0] - _main[0]) > 0.003 or abs(_p[1] - _main[1]) > 0.003:   # rounded to 3 places: the same room as within a timeline
            add("FAIL", "caption-position", _t, None, f"this timeline's captions sit at x {_p[0]:g}, y {_p[1]:g}, the others' at x {_main[0]:g}, y {_main[1]:g}",
                "use one caption position in every hook and the body")
_all_named = bool(HOOK_NAMED) and all(HOOK_NAMED.values())                  # every hook says Manly before its body plays
for _t, _shots in PRODUCT.items():                                           # item 3: no product shot before the VO names Manly
    _first = FIRST_MANLY.get(_t)                                             # each H timeline is checked whole (hook + body)
    if not HOOK_TL.fullmatch(_t) and _all_named:
        continue                                                             # BODY plays after a hook that already named Manly
    for _a, _p, _sev in _shots:
        if _first is None or _a < _first - 0.5 / FPS:
            add(_sev, "manly-early", _t, _a, f"product shot {os.path.basename(_p)} before the VO names Manly"
                + (f" (first at {_first:.2f} s)" if _first is not None else " (not named in this timeline)")
                + ("" if _sev == "FAIL" else ": its file name looks like a product shot, so check it is one"),
                "move it to the first 'Manly' or later (the user, 2026-11-27: all funnel stages)")
if MARKET is None:
    NOTCHECKED.append("AU spelling: no AU/USA in the Notion name")

# ---------------------------------------------------------------- B-roll coverage (tools\broll_coverage.py, 2026-11-21)
# WARN only: beats that name Manly / the product / the offer with nothing shown, low insert density, AI clips. The
# strategist agent rules on each line; PASS/FAIL and the fingerprint never depend on it.
try:
    import broll_coverage as _BC
    for _f in _BC.findings(JOB, PROJ):
        add("WARN", _f["check"], _f["timeline"], _f["t"], _f["msg"], _f.get("fix", ""))
except Exception as _e:
    NOTCHECKED.append(f"B-roll coverage: not checked ({str(_e)[:120]})")

# ---------------------------------------------------------------- 4:5 head line (tools\headroom_check.py, 2026-11-21)
# WARN only (R-MOVE-02): the main person's head top above the top framing.safe_y_px line, measured with a person-outline
# model on every 3rd frame and mapped with each clip's CapCut framing; smaller clips' boxes across a line. The editor fixes
# or rules each one before reporting. Cached per source file (%LOCALAPPDATA%\manly_headtops): a cold run reads the footage
# once (minutes), a warm one takes seconds. Skipped with --no-head or --no-words (warn_fix.py's quick trial gates).
if NOHEAD or NOWORDS:
    NOTCHECKED.append("4:5 head line: skipped (--no-head / --no-words)")
else:
    try:
        import headroom_check as _HC
        for _f in _HC.findings(JOB, PROJ):
            add("WARN", _f["check"], _f["timeline"], _f["t"], _f["msg"], _f.get("fix", ""))
    except Exception as _e:
        NOTCHECKED.append(f"4:5 head line: not checked ({str(_e)[:120]})")

# ---------------------------------------------------------------- captions over printed words (tools\caption_over_text.py, 2026-11-23)
# WARN only (R-CAP, PR-QC-01): a caption or hook text over printed words on a B-roll (a label, an ingredient list), the
# CR-111 engine round's whole extra QA round. Scores cached per frame (%LOCALAPPDATA%\manly_captext): cold runs decode
# each overlap's frames once (about 2 min on CR-111's 6 timelines), warm ones take under a second. Skipped with --no-words.
if NOWORDS:
    NOTCHECKED.append("captions over printed words: skipped (--no-words)")
else:
    try:
        import caption_over_text as _CT
        for _f in _CT.findings(JOB, PROJ):
            add("WARN", _f["check"], _f["timeline"], _f["t"], _f["msg"], _f.get("fix", ""))
    except Exception as _e:
        NOTCHECKED.append(f"captions over printed words: not checked ({str(_e)[:120]})")

# ---------------------------------------------------------------- pop-up edges on text edges (R-CAPCUT-02, 2026-11-24)
# FAIL (REVISION PROBLEMS B7, CR-019 H1): a pop-up, overlay or emoji edge that misses a caption / hook / text edge by less
# than half a frame (1 us on CR-019: the editor's script rounded where the timeline floors) is a sub-frame miss, never a
# choice. A whole frame or more apart is a choice and is not reported. warn_fix.py popup-edge snaps it onto the text edge.
# Reads the same files as the rest of the gate; not part of the FINGERPRINT.
import bisect as _bis
for _tid, _tname in TIMELINES:
    if not USE.get(_tid):
        continue
    try:
        _d = json.load(open(os.path.join(PROJ, "Timelines", _tid, USE[_tid]), encoding="utf-8"))
    except Exception:
        continue
    _mt = {m["id"]: m for l in (_d.get("materials") or {}).values() if isinstance(l, list)
           for m in l if isinstance(m, dict) and "id" in m}
    _tx = sorted({e for t in _d.get("tracks", []) if t.get("type") == "text" for s in t.get("segments", [])
                  for e in (s["target_timerange"]["start"], s["target_timerange"]["start"] + s["target_timerange"]["duration"])})
    if not _tx:
        continue
    for t in _d.get("tracks", []):
        _nm = (t.get("name") or "").strip()
        _sg = sorted(t.get("segments", []), key=lambda s: s["target_timerange"]["start"])
        if t.get("type") != "video" or _nm.upper() in ("A-ROLL", "B-ROLL") or not _sg:
            continue
        if not _nm and not all(_mt.get(s.get("material_id"), {}).get("type") == "photo" for s in _sg):
            continue                                  # an unnamed track of footage is B-roll, not pop-ups
        for _k, s in enumerate(_sg, 1):
            _a = s["target_timerange"]["start"]
            for _side, _e in (("start", _a), ("end", _a + s["target_timerange"]["duration"])):
                _i = _bis.bisect_left(_tx, _e)
                _c = min((_tx[j] for j in (_i - 1, _i) if 0 <= j < len(_tx)), key=lambda c: abs(c - _e))
                if 0 < abs(_e - _c) < F / 2:
                    add("FAIL", "popup-edge", _tname, _e / 1e6,
                        f"{_nm or 'photo track'} #{_k} {_side} is {int(_e - _c):+d} us off the text edge at {_c / 1e6:.6f} s: "
                        "a sub-frame miss (R-CAPCUT-02: a pop-up shares its caption's edge exactly)",
                        "snap it onto the text edge: tools\\warn_fix.py --fix (popup-edge), or quick_fix.py --move "
                        f"\"{_tname}:{_nm or 'TRACK'}:{_k}:{_side}=@CAPTIONS:<n>:{'start' if _side == 'start' else 'end'}\"")

# ---------------------------------------------------------------- readable labels on new outside media (tools\brand_text.py, 2026-11-24)
# WARN only (REVISION PROBLEMS B3): printed words inside 4:5 on a photo, a pop-up or a clip from outside the B-roll library,
# or a real brand in its file name: no real brand's label may show. The editor looks and blurs / swaps, or rules
# "Manly's own label"; the strategist checks the ruling. Skipped with --no-words (warn_fix.py's quick trial gates).
if NOWORDS:
    NOTCHECKED.append("readable brand labels: skipped (--no-words)")
else:
    try:
        import brand_text as _BT
        _bres, _bnc = _BT.check(JOB, PROJ)
        for _f in _bres:
            add("WARN", _f["check"], _f["timeline"], _f["t"], _f["msg"], _f.get("fix", ""))
        NOTCHECKED.extend(f"readable brand labels: {x}" for x in _bnc[:10])
    except Exception as _e:
        NOTCHECKED.append(f"readable brand labels: not checked ({str(_e)[:120]})")

# ---------------------------------------------------------------- previews (stand-in renders)
FF = shutil.which("ffmpeg") or next(iter(glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_*\*\bin\ffmpeg.exe"))), None)
pdir = PREV or os.path.join(REVIEW, PNAME)
if os.path.isdir(pdir) and FF:
    newest = max(os.path.getmtime(os.path.join(PROJ, "Timelines", tid, USE[tid])) for tid, _ in TIMELINES if USE[tid])
    for tid, tname in TIMELINES:
        mp4 = os.path.join(pdir, tname + ".mp4")
        if not os.path.isfile(mp4):
            continue
        if os.path.getmtime(mp4) < newest - 2:
            add("INFO", "previews", tname, None, "the preview is older than the project: re-render before reviewing frames")
        raw = subprocess.run([FF, "-v", "error", "-i", mp4, "-vf", "scale=54:96", "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True).stdout
        fr = np.frombuffer(raw, np.uint8).reshape(-1, 96, 54).astype(np.float32) if raw else np.zeros((0, 96, 54))
        for a, b in runs(np.where(fr.mean((1, 2)) < 16)[0].tolist()):
            add("WARN", "preview-black", tname, a / FPS, f"preview frames {a}-{b} are black (stand-in render: confirm in CapCut)")
elif not os.path.isdir(pdir):
    NOTCHECKED.append("preview frames (no peeak. previews for this project)")

# ---------------------------------------------------------------- --deep: duplicate frames inside the A-roll master
if DEEP and FF:
    cache = os.path.join(AN, "qc_cache")
    os.makedirs(cache, exist_ok=True)
    masters = {}
    for tid, tname in TIMELINES:
        if not USE[tid]:
            continue
        d = json.load(open(os.path.join(PROJ, "Timelines", tid, USE[tid]), encoding="utf-8"))
        vm = {m["id"]: real(m.get("path", "")) for m in d["materials"].get("videos", [])}
        for t in d["tracks"]:
            for s in t["segments"]:
                p = vm.get(s["material_id"], "")
                if p and is_aroll(p) and os.path.isfile(p):
                    masters.setdefault(p, []).append((tname, s))
    for p, items in masters.items():
        key = hashlib.sha1(f"{p}|{os.path.getsize(p)}|{os.path.getmtime(p):.0f}".encode()).hexdigest()[:16]
        cf = os.path.join(cache, f"framediff_{key}.npy")
        if os.path.isfile(cf):
            md = np.load(cf)
        else:
            raw = subprocess.run([FF, "-v", "error", "-i", p, "-vf", "scale=108:192", "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True).stdout
            mf = np.frombuffer(raw, np.uint8).reshape(-1, 192, 108).astype(np.float32)
            md = np.r_[99.0, np.abs(np.diff(mf, axis=0)).mean((1, 2))]
            np.save(cf, md)
        rep = np.array(sorted(np.where(md < 0.05)[0].tolist()))
        rate = len(rep) / max(1, len(md))
        if rate > 0.02:
            # phone footage recorded unevenly: say it once, then show only the dense runs a viewer would see as a stutter
            add("WARN", "source-judder", "-", None, f"{os.path.basename(p)} repeats {len(rep)} of {len(md)} frames ({rate:.1%}, about "
                f"{len(rep) / (len(md) / FPS):.1f} a second): the footage itself hitches (uneven phone recording, plus the CFR conversion); "
                "the edit doesn't cause it", "nothing to fix in the timeline; tell the user if it shows")
            show = {int(f) for f in rep if ((rep >= f - 7) & (rep <= f + 7)).sum() >= 4}
            label = f"a dense run of duplicate frames in {os.path.basename(p)} (a visible stutter in the footage)"
        else:
            show = {int(f) for f in rep}
            label = f"{os.path.basename(p)} repeats a frame here (a duplicate frame in the footage itself): a 1-frame hitch"
        hit = {}
        for tname, s in items:
            a, n = s["target_timerange"]["start"] / F, s["target_timerange"]["duration"] / F
            s0 = (s.get("source_timerange") or {"start": 0})["start"] / F
            for i in range(1, int(round(n))):
                if int(round(s0 + i)) in show:
                    hit.setdefault(tname, []).append(int(round(a + i)))
        for tname, fl in hit.items():
            for a, b in runs(fl):
                add("WARN", "source-repeat", tname, a / FPS, label, "cover it with B-roll or trim around it if it shows")
elif not DEEP:
    NOTCHECKED.append("duplicate frames inside the A-roll master (run with --deep)")

# ---------------------------------------------------------------- --exports: the reviewer's files
if EXPORTS:
    title = TITLE
    probe = shutil.which("ffprobe") or (FF and os.path.join(os.path.dirname(FF), "ffprobe.exe"))
    files = sorted(glob.glob(os.path.join(EXPORTS, "**", "*.mp4"), recursive=True))
    if not files:
        add("INFO", "exports", "-", None, f"no MP4s in {EXPORTS}")
    for f in files:
        b = os.path.basename(f)
        if title and not re.fullmatch(re.escape(title) + r"_(H\d+|body)\.mp4", b):
            add("FAIL", "export-name", b, None, f"{b} doesn't follow name.files ({title}_H<n>.mp4)")
        elif not title:
            add("INFO", "export-name", b, None, "no full Notion title found in JOB_NOTES.md line 1: name not checked")
        if probe:
            info = subprocess.run([probe, "-v", "error", "-show_streams", "-show_format", "-of", "json", f], capture_output=True, text=True).stdout
            try:
                info = json.loads(info)
                v = next(s for s in info["streams"] if s["codec_type"] == "video")
                a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
                num, den = (int(x) for x in v.get("avg_frame_rate", "0/1").split("/"))
                fps = num / den if den else 0
                if (int(v["width"]), int(v["height"])) != (1080, 1920) or abs(fps - FPS) > 0.01:
                    add("FAIL", "export-spec", b, None, f"{v['width']}x{v['height']} at {fps:.3f} fps, not export.video")
                if a is not None and abs(float(a.get("duration", 0)) - float(v.get("duration", 0))) > 1 / FPS:
                    add("WARN", "export-av", b, None, f"audio {float(a.get('duration', 0)):.3f} s vs video {float(v.get('duration', 0)):.3f} s")
            except Exception as e:
                add("WARN", "export-spec", b, None, f"ffprobe couldn't read it: {e}")
        if FF:                                                               # PR-QC-02 item 6: never end on black
            raw = subprocess.run([FF, "-v", "error", "-sseof", "-0.25", "-i", f, "-vf", "scale=64:114,format=gray", "-f", "rawvideo", "-"],
                                 capture_output=True).stdout
            if len(raw) >= 64 * 114:
                lum = float(np.frombuffer(raw[-64 * 114:], np.uint8).mean())
                if lum < 16:
                    add("FAIL", "export-end-black", b, None, f"the last frame is black (mean {lum:.0f}/255): never end on black",
                        "end on picture: trim the tail or hold the last shot")
        if FF:
            r = subprocess.run([FF, "-hide_banner", "-nostats", "-i", f, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
            mi = re.findall(r"I:\s+(-?[\d.]+) LUFS", r)
            mp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r)
            if not mi or not mp:
                add("WARN", "export-loudness", b, None, "loudness not measured (ffmpeg ebur128 gave no reading)")
            else:
                i_l, tp = float(mi[-1]), float(mp[-1])
                add("INFO", "export-measure", b, None, f"{i_l:.1f} LUFS integrated, true peak {tp:.1f} dBTP")
                if abs(i_l - LUFS) > LUFS_TOL:
                    add("FAIL", "export-loudness", b, None, f"{i_l:.1f} LUFS, loudness.lufs is {LUFS} +/- {LUFS_TOL}")
                if tp > TP_MAX:
                    add("FAIL", "export-peak", b, None, f"true peak {tp:.1f} dBTP, over loudness.true_peak_dbtp ({TP_MAX})")

NOTCHECKED += ["hook box and emoji inside the 4:5 area, caption look, framing and mirror, B-roll fit, compliance, caption words verbatim: by eye (strategist / quality checker)"]

# ---------------------------------------------------------------- report
WORDS_LINE = None
if EARS is not None:
    EARS.save()
    WORDS_LINE = f"caption words heard by {' and '.join(EARS.models)}: {EARS.heard_now} new hearing(s), the rest from the cache"
os.makedirs(OUT, exist_ok=True)
ORDER = {"FAIL": 0, "WARN": 1, "INFO": 2}
FIND.sort(key=lambda x: (ORDER[x["sev"]], x["timeline"], x["t"] if x["t"] is not None else -1))
n = {k: sum(1 for x in FIND if x["sev"] == k) for k in ORDER}
result = "FAIL" if n["FAIL"] else "PASS"
md = [f"# QC report: {PNAME}", "", f"Checked {time.strftime('%Y-%m-%d %H:%M')} by tools\\qc_project.py (read-only).", f"Job folder: {JOB}",
      f"FINGERPRINT {FP}", f"**Result: {result}** ({n['FAIL']} FAIL, {n['WARN']} WARN, {n['INFO']} INFO)", "", "## Timelines", ""]
md += [f"- {s}" for s in SUMMARY] + ([f"- {WORDS_LINE}"] if WORDS_LINE else [])
GROUPS = []          # the same finding in several timelines (a body moment repeats in every hook timeline) -> one row
for x in FIND:
    g = next((g for g in GROUPS if (g["sev"], g["check"], g["msg"]) == (x["sev"], x["check"], x["msg"])), None)
    if g is None:
        g = {"sev": x["sev"], "check": x["check"], "msg": x["msg"], "fix": x["fix"], "where": []}
        GROUPS.append(g)
    g["where"].append(x["timeline"] + (f" {x['t']:.2f} s f{x['frame']} ({x['tc']})" if x["t"] is not None else ""))
for sev in ("FAIL", "WARN", "INFO"):
    rows = [g for g in GROUPS if g["sev"] == sev]
    if not rows:
        continue
    md += ["", f"## {sev}", "", "| # | Where (timeline, time, frame, timecode) | Check | What | Fix |", "|---|---|---|---|---|"]
    for i, g in enumerate(rows, 1):
        md.append(f"| {sev[0]}{i} | {'<br>'.join(g['where'])} | {g['check']} | {g['msg'].replace('|', '/')} | {g['fix'].replace('|', '/')} |")
# --since: the counts per check against an earlier report, so a brief never says "the same N WARN" from memory (CR-007 R1
# said "same 16 WARN as hand-over" while vo-click had gone from 1 to 3)
SINCE_LINES, SINCE_DATA = [], None
if SINCE:
    try:
        _old = json.load(open(SINCE, encoding="utf-8"))
        def _per(fl):
            c = {}
            for x in fl:
                if x["sev"] in ("FAIL", "WARN"):
                    c[(x["sev"], x["check"])] = c.get((x["sev"], x["check"]), 0) + 1
            return c
        _a, _b = _per(_old.get("findings", [])), _per(FIND)
        _on = _old.get("counts", {})
        SINCE_LINES.append(f"since {os.path.basename(os.path.dirname(os.path.abspath(SINCE)))} ({_old.get('project', '?')}): "
                           f"FAIL {_on.get('FAIL', '?')} -> {n['FAIL']}, WARN {_on.get('WARN', '?')} -> {n['WARN']}")
        for k in sorted(set(_a) | set(_b), key=lambda k: (ORDER[k[0]], k[1])):
            if _a.get(k, 0) != _b.get(k, 0):
                SINCE_LINES.append(f"  {k[0]} {k[1]}: {_a.get(k, 0)} -> {_b.get(k, 0)} ({_b.get(k, 0) - _a.get(k, 0):+d})")
        if len(SINCE_LINES) == 1:
            SINCE_LINES.append("  every check has the same count")
        SINCE_DATA = {"report": os.path.abspath(SINCE), "lines": SINCE_LINES}
    except Exception as _e:
        SINCE_LINES = [f"since {SINCE}: not compared ({str(_e)[:120]})"]
if SINCE_LINES:
    md += ["", "## Since the earlier report", ""] + [f"- {s.strip()}" for s in SINCE_LINES]
md += ["", "## Not checked by this tool", ""] + [f"- {s}" for s in NOTCHECKED]
open(os.path.join(OUT, "qc_report.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
json.dump({"project": PNAME, "job": JOB, "fingerprint": FP, "result": result, "counts": n, "timelines": SUMMARY,
           "findings": FIND, "not_checked": NOTCHECKED, **({"since": SINCE_DATA} if SINCE_DATA else {})}, open(os.path.join(OUT, "qc_report.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print(f"{PNAME}: {result}  ({n['FAIL']} FAIL, {n['WARN']} WARN, {n['INFO']} INFO)")
for s in SUMMARY + ([WORDS_LINE] if WORDS_LINE else []):
    print("  " + s)
for sev in ("FAIL", "WARN"):
    for i, g in enumerate([g for g in GROUPS if g["sev"] == sev], 1):
        where = "; ".join(w.split(" (")[0] for w in g["where"][:6]) + (f"; +{len(g['where']) - 6} more" if len(g["where"]) > 6 else "")
        print(f"  {sev[0]}{i:<3} {g['check']:15} {g['msg']}\n        at {where}")
for s in SINCE_LINES:
    print(s)
print(f"FINGERPRINT {FP}")
print(f"report: {os.path.join(OUT, 'qc_report.md')}")
sys.exit(1 if n["FAIL"] else 0)
