r"""Render preview videos of a CapCut project, one per timeline, for the review player (user, 2026-11-19: "show me the
projects for viewing, then just like frame.io i can tell you what timestamps need changing").

usage:
  review_render.py "<CapCut project name or folder>"              every timeline
  review_render.py "<project>" --timeline H1,BODY                 only these timelines
  review_render.py "<project>" --timeline H1 --frame 12.5         one still (PNG) at 12.5 s, for checking the look
  review_render.py "<project>" --scale 0.5                        preview size (0.5 = 540x960 for a 1080x1920 canvas)
  review_render.py "<project>" --full                             draw every frame again (no reuse)
  review_render.py "<project>" --base "<other project>"           also reuse frames from that project's previews
  review_render.py "<project>" --jobs 1                           one timeline at a time (default review.parallel)

What it does (read-only on the CapCut project and the media):
- reads Timelines\<id>\draft_content.json for each timeline (names from Timelines\project.json)
- draws every frame itself, frame-exact from the project: video and photo tracks (scale, position, keyframes),
  text tracks (CapCut font, size, fill, outline, background box), in CapCut's render order
- mixes every audio segment (and any video segment with volume above 0) at its place and volume
- writes previews\<project>\<timeline>.mp4 (H.264, short GOP so seeking is exact) and previews\<project>\index.json,
  which lists every item on every track with its frames, so the player can say what is on screen at any moment
Timing is exact (whole frames from the project). The look is a close stand-in for CapCut's own render: CapCut's text
engine, effects, transitions, filters and masks are not reproduced. Export from CapCut for the final pixel check.

Re-renders reuse what didn't change (user 2026-11-20, "Top 3 first": "Re-render only what changed"):
- every frame gets a fingerprint of everything drawn on it (each layer's material, position, the source moment of a
  video), kept beside the render in frames_<timeline>.npz
- before drawing, the newest earlier render of the same timeline is looked up: this project's own previews, then the
  previous versions' (v3 -> v2 -> v1), then --base. A frame whose fingerprint is in it is copied from that render
  instead of drawn, also when it moved in time (a trim). A timeline with nothing changed is linked, not rendered.
- a copied frame is re-encoded; after review.reuse_generations copies it is drawn fresh again, so the picture never
  softens over many rounds. The sound is always mixed fresh.
- renders made before this (no frames_*.npz) are used when the project's timeline file is unchanged since that render
- timelines render at the same time (review.parallel), each in its own process
"""
import argparse, glob, hashlib, json, os, re, shutil, subprocess, sys, time, wave
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

NOWIN = 0x08000000 if os.name == "nt" else 0   # ffmpeg never flashes a console window (user, 2026-11-23)

HERE = os.path.dirname(os.path.abspath(__file__))
PREVIEWS = os.path.join(HERE, "previews")
CACHE = os.path.join(HERE, "cache")
CFG = os.path.expanduser(r"~\.claude\manly-config.json")
DRAFTS = os.path.join(os.environ.get("LOCALAPPDATA", ""), "CapCut", "User Data", "Projects", "com.lveditor.draft")
if os.path.exists(CFG):
    DRAFTS = json.load(open(CFG, encoding="utf-8-sig")).get("capcut_drafts_dir", DRAFTS)
FF = glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg_*", "ffmpeg-*", "bin"))
FFMPEG = os.path.join(FF[0], "ffmpeg.exe") if FF else "ffmpeg"
SR = 48000
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
if HERE not in sys.path:     # peeak_paths.py: the server runs this script with -I, which leaves its own folder off sys.path
    sys.path.insert(0, HERE)
try:
    from brain_settings import S
except Exception:   # brain not readable: the defaults below
    def S(key, default=None):
        return default

# Text calibration against CapCut's own export (CR-059 v2_h1, 2026-11-19). CapCut "size" -> pixels on a 1920-high canvas.
TEXT_PX_PER_SIZE = 6.25    # font em size in px per CapCut size unit (1920 canvas)
STROKE_K = 1.0            # outline px = border width x font px x STROKE_K
BG_PAD_X = 1.0             # background box padding: background_width x font px x BG_PAD_X (sides)
# Box height and line pitch recalibrated 2026-11-20 (improvement 7) on the reviewer's CapCut exports of CR-059 v5 (hook
# style en.ttf size 8 bold, line_spacing 0.17, box style 2, background 0.28): CapCut's red block is 139 px for two lines and
# 196 px for three, so a line pitch of 57 px and 15 px of box above and below; the old values (0.6, full line_spacing)
# drew it 127 px, 11-13 px short (the strategist, CR-019 v2).
BG_PAD_Y = 1.07            # and background_height x font px x BG_PAD_Y (top and bottom)
LINE_GAP_K = 0.706         # gap between lines = line_spacing x font px x LINE_GAP_K
BOLD_K = 0.012             # faux bold: extra stroke in the fill colour, x font px

# Frame fingerprints. Raise SIG_VERSION whenever draw(), render_text() or the constants above would draw any frame
# differently, so older renders are no longer copied from. Text layers also carry their laid-out geometry in their
# fingerprint (since version 2), so a text whose box or lines move is drawn again even without a raise.
SIG_VERSION = 2
LEGACY_OK_AFTER = "2026-11-19 20:00:00"   # renders without frames_*.npz from after this were drawn by version 1 code
LEGACY_SIG_VERSION = 1                    # ...so they are copied from only while SIG_VERSION is still 1
REUSE_GENERATIONS = int(S("review.reuse_generations", 2) or 0)
PARALLEL = int(S("review.parallel", 4) or 1)


def us2f(u, fps):
    return int(round(u * fps / 1e6))


def find_project(arg):
    if os.path.isdir(arg):
        return os.path.abspath(arg)
    p = os.path.join(DRAFTS, arg)
    if os.path.isdir(p):
        return p
    # else the job code, exactly (a team member's bug report, 2026-12-01: a part of the name matched, so "CR-05" took CR-050..059)
    code = lambda s: (re.search(r"(?<![A-Za-z0-9])((?:CR|C)-\d+)(?!\d)", s, re.I) or [None, ""])[1].upper()
    hits = [d for d in os.listdir(DRAFTS) if code(d) and code(d) == arg.strip().upper()
            and os.path.isdir(os.path.join(DRAFTS, d))]
    if len(hits) == 1:
        return os.path.join(DRAFTS, hits[0])
    sys.exit(f"Project not found or not unique: {arg} -> {hits}")


def timelines(proj):
    pj = os.path.join(proj, "Timelines", "project.json")
    out = []
    if os.path.exists(pj):
        for t in json.load(open(pj, encoding="utf-8"))["timelines"]:
            # CapCut writes draft_content.json on first open; a fresh build only has draft_info.json (what CapCut loads)
            for name in ("draft_content.json", "draft_info.json"):
                f = os.path.join(proj, "Timelines", t["id"], name)
                if not t.get("is_marked_delete") and os.path.exists(f):
                    out.append((t["name"], f))
                    break
    if not out:
        for name in ("draft_content.json", "draft_info.json"):
            if os.path.exists(os.path.join(proj, name)):
                out.append(("MAIN", os.path.join(proj, name)))
                break
    return out


# ---------- media ----------
def _proxy_path(path, w, h):
    st = os.stat(path)
    key = hashlib.md5(f"{path}|{st.st_size}|{st.st_mtime}|{w}x{h}".encode()).hexdigest()[:16]
    return os.path.join(CACHE, f"{os.path.splitext(os.path.basename(path))[0][:40]}_{key}.avi")


def proxy(path, w, h):
    """All-intra MJPEG copy of a video at w x h, cached, so any frame can be read exactly."""
    os.makedirs(CACHE, exist_ok=True)
    out = _proxy_path(path, w, h)
    if not os.path.exists(out):
        print(f"  proxy {os.path.basename(path)} -> {w}x{h}", flush=True)
        tmp = f"{out}.{os.getpid()}.tmp.avi"
        tail = ["-i", path, "-an", "-vf", f"scale={w}:{h}:flags=bicubic,format=yuvj420p", "-c:v", "mjpeg", "-q:v", "4", tmp]
        # roadmap 1.5 (2026-11-26): the GPU decodes (2.2x faster on a 626 MB take, the same 900 frames bit for bit);
        # software when the GPU route fails
        # bounded (2026-12-04): a GPU decoder that hangs (a driver) is stopped and the software route takes over
        try:
            gpu = subprocess.run([FFMPEG, "-v", "error", "-y", "-hwaccel", "auto"] + tail, creationflags=NOWIN, timeout=FFMPEG_MAX_S).returncode
        except subprocess.TimeoutExpired:
            gpu = -1
        if gpu != 0:
            subprocess.run([FFMPEG, "-v", "error", "-y"] + tail, check=True, creationflags=NOWIN, timeout=FFMPEG_MAX_S)
        try:
            os.replace(tmp, out)
        except PermissionError:            # another render made it meanwhile and has it open
            os.remove(tmp)
    else:
        mark_used(out)
    return out


def mark_used(p):
    """Stamp a cache file as used now (its modified time), so peeak.'s cache cleanup keeps what renders still read and only
    drops what nothing used for days (2026-11-23: a proxy read every day kept the date it was made)."""
    try:
        os.utime(p, None)
    except OSError:
        pass


def _audio_cache(path):
    st = os.stat(path)
    key = hashlib.md5(f"{path}|{st.st_size}|{st.st_mtime}".encode()).hexdigest()[:16]
    return os.path.join(CACHE, f"a_{key}.wav")


def _plain_wav(path):
    try:
        with wave.open(path) as f:
            return f.getframerate() == SR and f.getsampwidth() == 2
    except Exception:
        return False


def ensure_audio(path):
    """Make the 48 kHz mono copy of a non-WAV or odd WAV file now (before parallel renders read it)."""
    if _plain_wav(path):
        return True
    os.makedirs(CACHE, exist_ok=True)
    out = _audio_cache(path)
    if os.path.exists(out):
        mark_used(out)
    else:
        tmp = f"{out}.{os.getpid()}.tmp.wav"
        try:
            r = subprocess.run([FFMPEG, "-v", "error", "-y", "-i", path, "-vn", "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", tmp],
                               creationflags=NOWIN, timeout=FFMPEG_MAX_S)
        except subprocess.TimeoutExpired:
            return False
        if r.returncode:
            return False
        try:
            os.replace(tmp, out)
        except PermissionError:
            os.remove(tmp)
    return True


def audio_of(path):
    """The file's audio as mono float32 at 48 kHz (cached for non-WAV and odd WAVs)."""
    if _plain_wav(path):
        with wave.open(path) as f:
            x = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768
            return x.reshape(-1, f.getnchannels()).mean(1)
    if not ensure_audio(path):
        return np.zeros(0, np.float32)
    with wave.open(_audio_cache(path)) as f:
        return np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768


def contain(sw, sh, W, H):
    k = min(W / sw, H / sh)
    return sw * k, sh * k


# ---------- keyframes ----------
def kf_value(seg, prop, t_off, default):
    for k in seg.get("common_keyframes") or []:
        if k.get("property_type") != prop:
            continue
        kl = sorted(k.get("keyframe_list") or [], key=lambda q: q["time_offset"])
        if not kl:
            continue
        if t_off <= kl[0]["time_offset"]:
            return kl[0]["values"][0]
        for a, b in zip(kl, kl[1:]):
            if a["time_offset"] <= t_off <= b["time_offset"]:
                r = (t_off - a["time_offset"]) / max(1, b["time_offset"] - a["time_offset"])
                return a["values"][0] + (b["values"][0] - a["values"][0]) * r
        return kl[-1]["values"][0]
    return default


def kf_time(seg, t_off):
    """CapCut times a clip's keyframes in its SOURCE time (the media's own clock), not from the clip's start on the
    timeline (1.0.7, 2026-11-21). Found on CR-007 v2: on clips starting 47.9 s and 203.9 s into the take, CapCut's export
    held the last zoom (1.25, 1.38) for the whole clip, where keyframes counted from the clip's start would step at 1.9 s
    and 2.9 s; and keyframes CapCut writes itself sit at the clip's source start (C-94: 44.07 s on a clip from 44.07 s)."""
    src = (seg.get("source_timerange") or {}).get("start") or 0
    return src + t_off * float(seg.get("speed") or 1.0)


def placement(seg, t_off):
    t_off = kf_time(seg, t_off)
    c = seg.get("clip") or {}
    props = {k.get("property_type") for k in seg.get("common_keyframes") or []}
    sx = kf_value(seg, "KFTypeScaleX", t_off, c.get("scale", {}).get("x", 1.0))
    if "KFTypeScaleY" in props:
        sy = kf_value(seg, "KFTypeScaleY", t_off, c.get("scale", {}).get("y", 1.0))
    elif "KFTypeScaleX" in props and (seg.get("uniform_scale") or {}).get("on", True):
        sy = sx
    else:
        sy = c.get("scale", {}).get("y", 1.0)
    px = kf_value(seg, "KFTypePositionX", t_off, c.get("transform", {}).get("x", 0.0))
    py = kf_value(seg, "KFTypePositionY", t_off, c.get("transform", {}).get("y", 0.0))
    rot = kf_value(seg, "KFTypeRotation", t_off, c.get("rotation", 0.0))
    alpha = kf_value(seg, "KFTypeAlpha", t_off, c.get("alpha", 1.0))
    flip = c.get("flip") or {}
    return sx, sy, px, py, rot, alpha, flip.get("horizontal", False), flip.get("vertical", False)


# ---------- drawing ----------
def blend(canvas, img, cx, cy, alpha=1.0):
    """Alpha-blend an RGBA (H x W x 4, uint8, BGR order + A) image, or an opaque BGR one (H x W x 3), centred at (cx, cy).
    2026-11-23 ("make video generation and revision faster"): the same pixels as before, faster. An opaque picture at full
    opacity is copied straight in (the mix gave exactly the picture), and only the rows and columns where a text image isn't
    fully see-through are mixed (alpha 0 gave exactly the canvas). This was 3/4 of all drawing time."""
    h, w = img.shape[:2]
    x0, y0 = int(round(cx - w / 2)), int(round(cy - h / 2))
    X0, Y0, X1, Y1 = max(0, x0), max(0, y0), min(canvas.shape[1], x0 + w), min(canvas.shape[0], y0 + h)
    if X1 <= X0 or Y1 <= Y0:
        return
    sub = img[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0]
    if sub.shape[2] == 3:                       # opaque (a video frame without rotation)
        if alpha >= 1.0:
            canvas[Y0:Y1, X0:X1] = sub
            return
        a = np.float32(1.0) * np.float32(alpha)
        dst = canvas[Y0:Y1, X0:X1].astype(np.float32)
        canvas[Y0:Y1, X0:X1] = (sub * a + dst * (1 - a)).astype(np.uint8)
        return
    al = sub[:, :, 3]
    rows, cols = np.flatnonzero(al.any(axis=1)), np.flatnonzero(al.any(axis=0))
    if not len(rows):
        return                                  # fully see-through here
    r0, r1, c0, c1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    if r1 - r0 == sub.shape[0] and c1 - c0 == sub.shape[1] and alpha >= 1.0 and al.min() == 255:
        canvas[Y0:Y1, X0:X1] = sub[:, :, :3]    # opaque all over (a photo): the mix gave exactly the picture
        return
    sub = sub[r0:r1, c0:c1]
    a = sub[:, :, 3:4].astype(np.float32) / 255 * alpha
    dst = canvas[Y0 + r0:Y0 + r1, X0 + c0:X0 + c1].astype(np.float32)
    canvas[Y0 + r0:Y0 + r1, X0 + c0:X0 + c1] = (sub[:, :, :3] * a + dst * (1 - a)).astype(np.uint8)


def transform_img(img, sx, sy, rot, fh, fv):
    if fh:
        img = img[:, ::-1]
    if fv:
        img = img[::-1]
    h, w = img.shape[:2]
    nw, nh = max(1, int(round(w * abs(sx)))), max(1, int(round(h * abs(sy))))
    if (nw, nh) != (w, h):
        img = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if nw < w else cv2.INTER_LINEAR)
    if abs(rot) > 0.01:
        M = cv2.getRotationMatrix2D((nw / 2, nh / 2), -rot, 1.0)
        c, s = abs(M[0, 0]), abs(M[0, 1])
        bw, bh = int(nh * s + nw * c), int(nh * c + nw * s)
        M[0, 2] += bw / 2 - nw / 2
        M[1, 2] += bh / 2 - nh / 2
        img = cv2.warpAffine(img, M, (bw, bh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    return img


def hex2rgb(h, default=(0, 0, 0)):
    h = (h or "").lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) if len(h) >= 6 else default


_FONTS = {}


def font(path, px):
    key = (path, px)
    if key not in _FONTS:
        cands = [path, path.replace("/", "\\") if path else None,
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "CapCut", "Apps", "*", "Resources", "Font", "SystemFont", "en.ttf")]
        f = None
        for c in cands:
            for g in (glob.glob(c) if c and "*" in c else [c] if c else []):
                if g and os.path.exists(g):
                    try:
                        f = ImageFont.truetype(g, px)
                        break
                    except Exception:
                        pass
            if f:
                break
        _FONTS[key] = f or ImageFont.load_default()
    return _FONTS[key]


def text_layout(mat, W, H):
    """Where render_text puts everything for a CapCut text material, at canvas scale W x H and before the segment's own
    scale: the picture's size, each line's text start, width and background box, in pixels of that picture (before a
    drop shadow grows it evenly on every side, so positions measured from the picture's centre stay right).
    tools\\quick_fix.py places hook emoji with this, so the player's drawing and the placement can't drift apart."""
    try:
        c = json.loads(mat.get("content") or "{}")
    except Exception:
        c = {}
    text = (c.get("text") if isinstance(c, dict) else None) or mat.get("recognize_text") or ""
    text = text.rstrip("\r\n")   # trailing spaces stay: CapCut centres lines with them (room for an emoji)
    st = (c.get("styles") or [{}])[0] if isinstance(c, dict) else {}
    size = st.get("size", mat.get("font_size", 15)) or 15
    px = max(6, int(round(size * TEXT_PX_PER_SIZE * H / 1920)))
    fpath = (st.get("font") or {}).get("path") or mat.get("font_path") or ""
    fnt = font(fpath, px)
    fill = tuple(int(round(v * 255)) for v in (((st.get("fill") or {}).get("content") or {}).get("solid") or {}).get("color", [1, 1, 1]))
    if not st.get("fill"):
        fill = hex2rgb(mat.get("text_color"), (255, 255, 255))
    strokes = st.get("strokes") or []
    sw, scol = 0, (0, 0, 0)
    if strokes:
        sw = int(round(strokes[0].get("width", 0) * px * STROKE_K))
        scol = tuple(int(round(v * 255)) for v in ((strokes[0].get("content") or {}).get("solid") or {}).get("color", [0, 0, 0]))
    bold = int(round(px * BOLD_K)) if st.get("bold") else 0
    # wrap to line_max_width
    maxw = (mat.get("line_max_width") or 0.82) * W
    lines = []
    d0 = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    for para in text.split("\n"):
        # CR-111 (2026-11-21): a paragraph's leading spaces stay, as CapCut draws them (room for a hook emoji typed before
        # the first word). Text without leading spaces lays out exactly as before.
        lead = para[:len(para) - len(para.lstrip(" "))] if para.strip(" ") else ""
        words, cur = para[len(lead):].split(" "), lead
        for wd in words:
            t = (cur + " " + wd) if cur.strip(" ") else (cur + wd)
            if cur and d0.textlength(t, font=fnt) > maxw:
                lines.append(cur)
                cur = wd
            else:
                cur = t
        lines.append(cur)
    asc, desc = fnt.getmetrics()
    lh = asc + desc
    gap = int(round((mat.get("line_spacing") or 0) * px * LINE_GAP_K))
    widths = [d0.textlength(l, font=fnt) for l in lines]
    tw = int(max(widths + [1])) + 2 * (sw + bold) + 4
    th = len(lines) * lh + (len(lines) - 1) * gap + 2 * (sw + bold) + 4
    bg = mat.get("background_alpha", 0) and mat.get("background_color") and mat.get("background_style", 0)
    padx = int(round((mat.get("background_width") or 0.14) * px * BG_PAD_X)) if bg else 0
    pady = int(round((mat.get("background_height") or 0.14) * px * BG_PAD_Y)) if bg else 0
    pad = max(padx, pady)
    al = mat.get("alignment", 1)
    inner = tw - 2 * (sw + bold) - 4
    y0 = pad + sw + bold + 2
    line_x = [pad + sw + bold + 2 + ((inner - w) / 2 if al == 1 else 0 if al == 0 else inner - w) for w in widths]
    line_y = [y0 + i * (lh + gap) for i in range(len(lines))]
    boxes = []
    if bg:   # checked in CapCut 2026-11-19 (CR-059 v4): background style 1 = one box round the whole block; style 2 = one
        # box per line, each as wide as its own line (trailing spaces included), merging where lines meet. Two lines of
        # nearly equal width under style 2 look like one block, which is why the earlier export check could not tell them apart
        if mat.get("background_style") == 2:
            for i, w in enumerate(widths):
                x0 = pad + sw + bold + 2 + ((inner - w) / 2 if al == 1 else 0 if al == 0 else inner - w)
                yl = y0 + i * (lh + gap)
                boxes.append([x0 - padx, yl - pady, x0 + w + padx, yl + lh + pady])
        else:
            wmax = max(widths + [1])
            x0 = pad + sw + bold + 2 + ((inner - wmax) / 2 if al == 1 else 0 if al == 0 else inner - wmax)
            boxes.append([x0 - padx, y0 - pady, x0 + wmax + padx, y0 + len(lines) * lh + (len(lines) - 1) * gap + pady])
    return {"text": text, "lines": lines, "widths": widths, "font": fnt, "px": px, "fill": fill, "sw": sw, "scol": scol,
            "bold": bold, "lh": lh, "gap": gap, "tw": tw, "th": th, "bg": bool(bg), "padx": padx, "pady": pady, "pad": pad,
            "al": al, "inner": inner, "line_x": line_x, "line_y": line_y, "boxes": boxes,
            "box_per_line": bool(bg) and mat.get("background_style") == 2,
            "img_w": tw + 2 * pad, "img_h": th + 2 * pad}


def render_text(mat, W, H):
    """A CapCut text material as an RGBA image (BGR+A) at canvas scale W x H, before the segment's own scale."""
    L = text_layout(mat, W, H)
    lines, widths, fnt, fill, sw, scol, bold = L["lines"], L["widths"], L["font"], L["fill"], L["sw"], L["scol"], L["bold"]
    lh, gap, tw, pad, al, px = L["lh"], L["gap"], L["tw"], L["pad"], L["al"], L["px"]
    im = Image.new("RGBA", (L["img_w"], L["img_h"]), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if L["bg"]:
        bcol = hex2rgb(mat["background_color"]) + (int(255 * mat.get("background_alpha", 1)),)
        rad = int(round((mat.get("background_round_radius") or 0) * px * 0.4))
        for box in L["boxes"]:
            d.rounded_rectangle(box, radius=rad, fill=bcol)
    # CR-061 QC (2026-11-19): drop shadow (material has_shadow): a blurred, offset black copy under the text. Offset and blur
    # are a stand-in (not calibrated against a CapCut export yet), set to the MP4 look: distance 5 -> about 5 px offset and
    # smoothing 0.45 -> about 4 px blur at a 62 px font on the 1080 canvas
    if mat.get("has_shadow"):
        import math
        from PIL import ImageFilter
        dist = (mat.get("shadow_distance") or 5) * px * 0.016
        ang = math.radians(mat.get("shadow_angle") or -45)
        ox, oy = dist * math.cos(ang), -dist * math.sin(ang)
        blur = max(1, (mat.get("shadow_smoothing") or 0.45) * px * 0.14)
        grow = int(abs(ox) + abs(oy) + 3 * blur) + 2
        sh = Image.new("L", (im.width + 2 * grow, im.height + 2 * grow), 0)
        dsh = ImageDraw.Draw(sh)
        yy = pad + sw + bold + 2 + grow
        for l, w in zip(lines, widths):
            xx = pad + sw + bold + 2 + grow + ((tw - 2 * (sw + bold) - 4 - w) / 2 if al == 1 else 0 if al == 0 else (tw - 2 * (sw + bold) - 4 - w))
            dsh.text((xx + ox, yy + oy), l, font=fnt, fill=int(255 * (mat.get("shadow_alpha") or 0.9)), stroke_width=bold)
            yy += lh + gap
        sh = sh.filter(ImageFilter.GaussianBlur(blur))
        shc = hex2rgb(mat.get("shadow_color"), (0, 0, 0))
        scol = shc   # as drawn since 2026-11-19: with a shadow the outline takes the shadow's colour (both black so far)
        big = Image.new("RGBA", sh.size, shc + (0,))
        big.putalpha(sh)
        big.alpha_composite(im, (grow, grow))
        im, d, pad = big, ImageDraw.Draw(big), pad + grow
    y = pad + sw + bold + 2
    for l, w in zip(lines, widths):
        x = pad + sw + bold + 2 + ((tw - 2 * (sw + bold) - 4 - w) / 2 if al == 1 else 0 if al == 0 else (tw - 2 * (sw + bold) - 4 - w))
        if sw:
            d.text((x, y), l, font=fnt, fill=scol + (255,), stroke_width=sw + bold, stroke_fill=scol + (255,))
        d.text((x, y), l, font=fnt, fill=fill + (255,), stroke_width=bold, stroke_fill=fill + (255,))
        y += lh + gap
    a = np.array(im)
    return np.dstack([a[:, :, 2], a[:, :, 1], a[:, :, 0], a[:, :, 3]])


# ---------- frame fingerprints ----------


def h64(*parts):
    return int.from_bytes(hashlib.blake2b(repr(parts).encode("utf-8"), digest_size=8).digest(), "little")


def mix64(x):
    """splitmix64 finaliser on a uint64 array (wrapping arithmetic)."""
    with np.errstate(over="ignore"):
        x = x ^ (x >> np.uint64(30))
        x = x * np.uint64(0xBF58476D1CE4E5B9)
        x = x ^ (x >> np.uint64(27))
        x = x * np.uint64(0x94D049BB133111EB)
        return x ^ (x >> np.uint64(31))


def canon(v, key=None):
    """A value as the drawing sees it: numbers as rounded floats (CapCut writes 1 or 1.0, and cuts digits), rich-text
    content parsed, so a re-save by CapCut gives the same fingerprint."""
    if isinstance(v, bool) or v is None:
        return v
    if isinstance(v, (int, float)):
        r = round(float(v), 9)
        return 0.0 if r == 0 else r
    if isinstance(v, dict):
        return {k: canon(x, k) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [canon(x) for x in v]
    if key == "content" and isinstance(v, str):
        try:
            return canon(json.loads(v))
        except Exception:
            return v
    return v


def file_id(path):
    try:
        st = os.stat(path)
        return (st.st_size, int(st.st_mtime))
    except OSError:
        return None


def is_photo(m):
    return m.get("type") == "photo" or os.path.splitext(m.get("path") or "")[1].lower() in (".png", ".jpg", ".jpeg", ".webp")


# The material fields draw() reads. Only these go into a frame's fingerprint, so CapCut's own re-save (new default
# fields, re-probed media lengths) doesn't make every frame look changed. Add a field here when the drawing starts
# using it (and raise SIG_VERSION).
VIDEO_FIELDS = ("path", "type", "width", "height")
TEXT_FIELDS = ("content", "recognize_text", "font_size", "font_path", "text_color", "line_max_width", "line_spacing",
               "background_alpha", "background_color", "background_style", "background_width", "background_height",
               "background_round_radius", "alignment", "has_shadow", "shadow_distance", "shadow_angle", "shadow_smoothing",
               "shadow_alpha", "shadow_color")


# ---------- one timeline ----------
class Timeline:
    def __init__(self, name, path, scale):
        self.name, self.path = name, path
        d = json.load(open(path, encoding="utf-8"))
        self.d = d
        cc = d.get("canvas_config") or {}
        self.CW, self.CH = cc.get("width", 1080), cc.get("height", 1920)
        self.fps = float(d.get("fps") or 30)
        self.W, self.H = int(round(self.CW * scale / 2) * 2), int(round(self.CH * scale / 2) * 2)
        self.k = self.W / self.CW
        self.frames = us2f(d["duration"], self.fps)
        self.mats = {}
        for kind, lst in d["materials"].items():
            if isinstance(lst, list):
                for m in lst:
                    if isinstance(m, dict) and "id" in m:
                        self.mats[m["id"]] = (kind, m)
        self.layers = []          # (render_index, track_no, seg, kind, mat)
        self.items = []           # for index.json
        seen = {}
        DEFAULT_NAMES = {"video": ["A-ROLL", "B-ROLL"], "text": ["CAPTIONS", "HOOK"], "audio": ["VO"]}   # our build order; CapCut drops names on hand edits
        for ti, t in enumerate(d["tracks"]):
            k_ = seen[t["type"]] = seen.get(t["type"], -1) + 1
            dn = DEFAULT_NAMES.get(t["type"], [])
            tname = t.get("name") or (dn[k_] if k_ < len(dn) else f"{t['type'].upper()} {k_ + 1}")
            hidden = t.get("attribute", 0) & 1
            for s in t["segments"]:
                kind, m = self.mats.get(s["material_id"], ("?", {}))
                a = us2f(s["target_timerange"]["start"], self.fps)
                b = us2f(s["target_timerange"]["start"] + s["target_timerange"]["duration"], self.fps)
                label = os.path.basename(m.get("path") or "") if kind in ("videos", "audios") else ""
                if kind == "texts":
                    try:
                        label = json.loads(m.get("content") or "{}").get("text", "")
                    except Exception:
                        label = m.get("recognize_text", "")
                src = s.get("source_timerange") or {}
                self.items.append({"track": ti, "track_type": t["type"], "track_name": tname, "kind": kind,
                                   "a": a, "b": b, "label": label.strip(), "src": round(src.get("start", 0) / 1e6, 3) if src else None,
                                   "src_end": round((src.get("start", 0) + src.get("duration", 0)) / 1e6, 3) if src else None,
                                   # the CapCut segment behind this clip, so a note on a picked clip names it exactly (2026-11-19)
                                   "seg": s.get("id"), "volume": round(float(s.get("volume", 1.0) or 0), 3),
                                   "speed": round(float(s.get("speed", 1.0) or 1.0), 3)})
                if hidden or s.get("visible") is False:
                    continue
                if t["type"] in ("video", "text", "sticker"):
                    self.layers.append(((s.get("track_render_index", ti), s.get("render_index", 0)), ti, s, kind, m, a, b))
        self.layers.sort(key=lambda q: (q[0], q[1]))
        self.caps, self.pos, self.texts = {}, {}, {}

    def video_size(self, m):
        fw, fh = contain(m.get("width") or self.CW, m.get("height") or self.CH, self.CW, self.CH)
        return max(2, int(round(fw * self.k / 2) * 2)), max(2, int(round(fh * self.k / 2) * 2))

    def frame_of(self, seg, m, f, a):
        """The material's picture for timeline frame f, as BGR (videos) or BGRA (photos), at its fitted canvas size."""
        path = m.get("path") or ""
        w, h = self.video_size(m)
        if not path or not os.path.exists(path):   # missing media (the Z: drive offline): a gap, never a dead preview
            return np.zeros((h, w, 4 if is_photo(m) else 3), np.uint8)
        if is_photo(m):
            key = ("img", path, w, h)
            if key not in self.caps:
                im = Image.open(path).convert("RGBA").resize((w, h), Image.LANCZOS)
                a_ = np.array(im)
                self.caps[key] = np.dstack([a_[:, :, 2], a_[:, :, 1], a_[:, :, 0], a_[:, :, 3]])
            return self.caps[key]
        src = seg["source_timerange"]
        speed = seg.get("speed") or 1.0
        t_src = src["start"] / 1e6 + (f - a) / self.fps * speed
        key = ("vid", path, w, h)
        if key not in self.caps:
            pp = proxy(path, w, h)
            cap = cv2.VideoCapture(pp)
            self.caps[key] = cap
            self.pos[key] = -10
        cap = self.caps[key]
        sfps = cap.get(cv2.CAP_PROP_FPS) or self.fps
        n = int(round(t_src * sfps + 1e-6))
        if n != self.pos[key] + 1:
            cap.set(cv2.CAP_PROP_POS_FRAMES, n)
        ok, img = cap.read()
        self.pos[key] = n
        if not ok:
            img = np.zeros((h, w, 3), np.uint8)
        return img                        # (a reversed clip is drawn forward: CapCut's reverse isn't rendered here)

    def draw(self, f):
        canvas = np.zeros((self.H, self.W, 3), np.uint8)
        for ri, ti, s, kind, m, a, b in self.layers:
            if not (a <= f < b):
                continue
            t_off = (f - a) / self.fps * 1e6
            sx, sy, px, py, rot, alpha, fh, fv = placement(s, t_off)
            cx, cy = self.W / 2 + px * self.W / 2, self.H / 2 - py * self.H / 2
            if kind == "texts":
                key = s["material_id"]
                if key not in self.texts:
                    self.texts[key] = render_text(m, self.W, self.H)
                img = transform_img(self.texts[key], sx, sy, rot, fh, fv)
                blend(canvas, img, cx, cy, alpha)
            elif kind == "videos":
                img = self.frame_of(s, m, f, a)
                if img.shape[2] == 3 and abs(rot) > 0.01:   # rotated: the corners must stay see-through, so it needs an alpha
                    img = np.dstack([img, np.full(img.shape[:2], 255, np.uint8)])
                img = transform_img(img, sx, sy, rot, fh, fv)
                blend(canvas, img, cx, cy, alpha)
        return canvas

    def src_fps(self, path, w, h):
        """The frame rate frame_of() reads the video at (its proxy's, else the file's own)."""
        key = ("fps", path, w, h)
        if key not in self.pos:
            fps = 0
            try:
                pp = _proxy_path(path, w, h)
                cap = cv2.VideoCapture(pp if os.path.exists(pp) else path)
                fps = cap.get(cv2.CAP_PROP_FPS)
                cap.release()
            except Exception:
                pass
            self.pos[key] = fps or self.fps
        return self.pos[key]

    def sigs(self):
        """One 64-bit fingerprint per frame of everything draw(f) uses, layer by layer in draw order: the material fields
        the drawing reads (and its file), the placement at that moment, and for a video the source frame shown. Equal
        fingerprints = the same picture (frames with nothing on them are 0, black)."""
        acc = np.zeros(self.frames, np.uint64)
        mcache = {}
        P = np.uint64(0x9E3779B97F4A7C15)
        for ri, ti, s, kind, m, a, b in self.layers:
            if kind not in ("texts", "videos"):
                continue
            a0, b0 = max(0, a), min(self.frames, b)
            if b0 <= a0:
                continue
            mid = s["material_id"]
            if mid not in mcache:
                fields = TEXT_FIELDS if kind == "texts" else VIDEO_FIELDS
                body = json.dumps(canon({k: m.get(k) for k in fields}), sort_keys=True, ensure_ascii=False)
                geo = None
                if kind == "texts":     # what the drawing lays out: a text whose box or lines move gets a new fingerprint
                    L = text_layout(m, self.W, self.H)
                    geo = canon([L["lines"], L["widths"], L["line_x"], L["line_y"], L["boxes"], L["img_w"], L["img_h"],
                                 L["pad"], L["px"], L["sw"], L["bold"], L["lh"], L["gap"]])
                mcache[mid] = h64(kind, body, geo, file_id(m.get("path") or "") if kind == "videos" else None,
                                  self.video_size(m) if kind == "videos" else (self.W, self.H))
            base = h64(mcache[mid], kind, bool(s.get("reverse")))
            n = b0 - a0
            if s.get("common_keyframes"):
                pl = np.array([h64(canon(placement(s, (f - a) / self.fps * 1e6))) for f in range(a0, b0)], np.uint64)
            else:
                pl = np.full(n, h64(canon(placement(s, 0))), np.uint64)
            tok = mix64(pl ^ np.uint64(base))
            if kind == "videos" and not is_photo(m):
                src = s.get("source_timerange") or {"start": 0}
                speed = s.get("speed") or 1.0
                sfps = self.src_fps(m.get("path") or "", *self.video_size(m))
                t_src = src["start"] / 1e6 + (np.arange(a0, b0) - a) / self.fps * speed
                nsrc = np.round(t_src * sfps + 1e-6).astype(np.int64)       # the proxy frame frame_of() reads
                tok = mix64(tok ^ mix64(nsrc.astype(np.uint64) + np.uint64(1)))
            with np.errstate(over="ignore"):
                acc[a0:b0] = mix64(acc[a0:b0] * P + tok)
        return acc

    def audio_parts(self):
        """What audio() mixes, as (path, track mute, segment) in order."""
        out = []
        for t in self.d["tracks"]:
            if t["type"] not in ("audio", "video"):
                continue
            if t.get("attribute", 0) & 2:      # muted track
                continue
            for s in t["segments"]:
                vol = s.get("volume", 1.0)
                if vol is None or vol <= 0:
                    continue
                kind, m = self.mats.get(s["material_id"], ("?", {}))
                path = m.get("path") or ""
                if not path or not os.path.exists(path) or m.get("type") == "photo":
                    continue
                out.append((path, s))
        return out

    def audio_sig(self):
        """Fingerprint of the mix: each piece as the samples audio() takes (so 1 us of CapCut re-rounding doesn't count)."""
        parts = []
        for p, s in self.audio_parts():
            src = s["source_timerange"]
            parts.append((p, file_id(p), int(round(src["start"] / 1e6 * SR)), int(round(src["duration"] / 1e6 * SR)),
                          int(round(s["target_timerange"]["start"] / 1e6 * SR)), canon(s.get("volume", 1.0)),
                          int(round((s["target_timerange"].get("duration") or src["duration"]) / 1e6 * SR))))
        return h64(self.frames, self.fps, parts)

    def audio(self):
        n = int(round(self.frames / self.fps * SR)) + SR
        mix = np.zeros(n, np.float32)
        cache = {}
        for path, s in self.audio_parts():
            vol = s.get("volume", 1.0)
            if path not in cache:
                cache[path] = audio_of(path)
            x = cache[path]
            src = s["source_timerange"]
            i0 = int(round(src["start"] / 1e6 * SR))
            ln = int(round(src["duration"] / 1e6 * SR))
            piece = x[i0:i0 + ln]
            tl_ = int(round((s["target_timerange"].get("duration") or src["duration"]) / 1e6 * SR))
            if len(piece) > 1 and tl_ > 0 and abs(tl_ - len(piece)) > 1:   # a sped-up or slowed clip: its sound to the target length
                piece = np.interp(np.linspace(0, len(piece) - 1, tl_), np.arange(len(piece)), piece).astype(np.float32)
            o = int(round(s["target_timerange"]["start"] / 1e6 * SR))
            mix[o:o + len(piece)] += piece[: max(0, n - o)] * vol
        mix = mix[: int(round(self.frames / self.fps * SR))]
        return np.clip(mix, -1, 1)

    def media_to_draw(self, frames_mask):
        """{(path, w, h)} of the videos draw() will read for the frames marked True (so proxies exist beforehand)."""
        need = set()
        for ri, ti, s, kind, m, a, b in self.layers:
            if kind != "videos" or is_photo(m) or not m.get("path"):
                continue
            a0, b0 = max(0, a), min(self.frames, b)
            if b0 > a0 and frames_mask[a0:b0].any():
                need.add((m["path"],) + self.video_size(m))
        return need


SOFTWARE = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-g", "15", "-pix_fmt", "yuv420p"]


FFMPEG_MAX_S = 1800      # one ffmpeg step (a proxy, a sound track, a remux): stopped after this, not waited on for good


def encoder_args():
    """The Intel QSV encoder when it works, else software. The test is a 0.2 s clip: 60 s means a driver that hangs, and
    the render goes on in software instead of waiting with it (2026-12-04)."""
    try:
        test = subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=s=320x240:d=0.2", "-c:v", "h264_qsv", "-f", "null", "-"],
                              creationflags=NOWIN, timeout=60)
    except subprocess.TimeoutExpired:
        return SOFTWARE
    if test.returncode == 0:
        return ["-c:v", "h264_qsv", "-preset", "veryfast", "-b:v", "1600k", "-maxrate", "2500k", "-bufsize", "4000k", "-g", "15"]
    return SOFTWARE


class Reader:
    """Frames of an earlier render, read in order where possible (a jump back reopens the file)."""

    def __init__(self, path, W, H):
        self.path, self.W, self.H = path, W, H
        self.cap, self.next = None, 0

    def get(self, g):
        if self.cap is None or g < self.next or g - self.next > 300:
            if self.cap is not None:
                self.cap.release()
            self.cap = cv2.VideoCapture(self.path)
            self.next = 0
            if g > 0:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, g)
                self.next = g
        while self.next < g:
            if not self.cap.grab():
                return None
            self.next += 1
        ok, img = self.cap.read()
        self.next += 1
        if not ok or img is None or img.shape[1] != self.W or img.shape[0] != self.H:
            return None
        return img

    def close(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None


def encode(tl, wav, tmp, enc, plan=None):
    """One pass of a timeline through ffmpeg. False when the encoder dies (2026-11-19: the Intel QSV encoder hung, "GPU Hang").
    plan: (src, mp4) = for each frame the frame number to copy from the earlier render mp4, or -1 to draw it."""
    # frames go in as yuv420p, converted here (cv2: BT.601 studio range, as ffmpeg would): ffmpeg's own bgr24 -> nv12
    # conversion held the QSV encoder to about 60 fps; this way it takes about 160 (2026-11-20)
    cmd = [FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{tl.W}x{tl.H}", "-r", str(tl.fps), "-i", "-",
           "-i", wav] + enc + ["-c:a", "aac", "-b:a", "128k", "-ar", str(SR), "-shortest", "-movflags", "+faststart", tmp]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, creationflags=NOWIN)
    t0 = time.time()
    # plan = (src, mp4) from one earlier render, or (src, [mp4, ...], which) from several (2026-11-23: a hook timeline also
    # copies the frames it shares with this render's freshly drawn BODY; which[f] says which mp4 frame f comes from)
    if plan and not isinstance(plan[1], str):
        src, mp4s, which = plan
    elif plan:
        src, mp4s, which = plan[0], [plan[1]], None
    else:
        src, mp4s, which = None, [], None
    rds = [Reader(m, tl.W, tl.H) if m else None for m in mp4s]
    drawn = np.zeros(tl.frames, bool)
    try:
        for f in range(tl.frames):
            img = None
            if src is not None and src[f] >= 0:
                rd = rds[int(which[f]) if which is not None else 0]
                img = rd.get(int(src[f])) if rd else None
            if img is None:
                try:
                    img = tl.draw(f)
                except Exception as e:     # one frame that won't draw is black, the rest still renders (review 2026-11-25)
                    if not getattr(tl, "_draw_warned", False):
                        print(f"    {tl.name}: frame {f} couldn't be drawn ({e.__class__.__name__}: {e}); drawn black", flush=True)
                        tl._draw_warned = True
                    img = np.zeros((tl.H, tl.W, 3), np.uint8)
                drawn[f] = True
            p.stdin.write(cv2.cvtColor(img, cv2.COLOR_BGR2YUV_I420).tobytes())
            if f and f % 600 == 0:
                print(f"    {tl.name}: {f}/{tl.frames} frames ({f / (time.time() - t0):.0f} fps)", flush=True)
        p.stdin.close()
    except OSError:                       # BrokenPipeError: ffmpeg stopped taking frames
        p.kill()
        p.wait()
        return False, drawn
    finally:
        for rd in rds:
            if rd:
                rd.close()
    return p.wait() == 0, drawn


def write_wav(tl, wav):
    a = (tl.audio() * 32767).astype(np.int16)
    with wave.open(wav, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes(a.tobytes())


def replace_retry(src, dst, secs=10):
    """os.replace, tried again for a while: on Windows it fails while another program has the file open."""
    t0 = time.time()
    while True:
        try:
            os.replace(src, dst)
            return True
        except PermissionError:
            if time.time() - t0 > secs:
                return False
            time.sleep(0.2)


# ---------- earlier renders ----------
def manifest_path(outdir, name):
    return os.path.join(outdir, f"frames_{name}.npz")


def load_manifest(outdir, name):
    p = manifest_path(outdir, name)
    if not os.path.exists(p):
        return None
    try:
        z = np.load(p, allow_pickle=False)
        meta = json.loads(str(z["meta"]))
        return {"sig": z["sig"], "gen": z["gen"], "meta": meta}
    except Exception:
        return None


def save_manifest(outdir, name, tl, sig, gen, asig, mp4):
    st = os.stat(mp4)
    meta = {"sig_version": SIG_VERSION, "W": tl.W, "H": tl.H, "fps": tl.fps, "frames": tl.frames, "audio_sig": str(asig),
            "mp4": os.path.basename(mp4), "mp4_size": st.st_size, "mp4_mtime": int(st.st_mtime),
            "made": time.strftime("%Y-%m-%d %H:%M:%S")}
    tmp = manifest_path(outdir, name) + ".tmp.npz"
    np.savez_compressed(tmp, sig=sig, gen=gen.astype(np.uint8), meta=np.array(json.dumps(meta)))
    replace_retry(tmp, manifest_path(outdir, name))


def version_dirs(pname):
    """Preview folders of the earlier versions of this project, newest first (v3 -> v2 -> v1; v1 may have no version)."""
    m = re.match(r"^(.*) v(\d+)$", pname)
    if not m:
        return []
    stem, n = m.group(1), int(m.group(2))
    out = [os.path.join(PREVIEWS, f"{stem} v{k}") for k in range(n - 1, 0, -1)]
    out.append(os.path.join(PREVIEWS, stem))
    return [d for d in out if os.path.isdir(d)]


def drawn_from(pdir, name, source_mtime):
    """The timeline file an older render was drawn from, if it is still unchanged: draft_content.json or draft_info.json
    with that modified time. (CapCut writes draft_content.json when it opens a project and leaves draft_info.json as it
    was, so a render made from draft_info.json stays usable after the reviewer only opened the project.)"""
    pj = os.path.join(pdir, "Timelines", "project.json")
    if not source_mtime or not os.path.exists(pj):
        return None
    try:
        tid = next((t["id"] for t in json.load(open(pj, encoding="utf-8"))["timelines"] if t.get("name") == name), None)
    except Exception:
        return None
    for fn in ("draft_content.json", "draft_info.json"):
        f = os.path.join(pdir, "Timelines", tid or "-", fn)
        if os.path.exists(f) and time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(f))) == source_mtime:
            return f
    return None


WHY = {}   # timeline -> why no earlier render could be copied from (2026-11-21: CR-019 v3 drew all 24,799 frames and the
           # log blamed the layer indices; the real reason, v2 rendered before frame reuse, now gets printed)


def base_for(name, tl, dirs, sig_cache=None):
    """The first earlier render of this timeline that can be copied from: (mp4, sig, gen, audio_sig, label) or None, with
    WHY[name] saying why each earlier render was passed over."""
    WHY.pop(name, None)
    why = []
    for d in dirs:
        ip = os.path.join(d, "index.json")
        if not os.path.exists(ip):
            continue
        try:
            idx = json.load(open(ip, encoding="utf-8"))
        except Exception:
            continue
        e = (idx.get("timelines") or {}).get(name)
        if not e:
            continue
        mp4 = os.path.join(d, e.get("file") or f"{name}.mp4")
        if not os.path.exists(mp4):
            continue
        st = os.stat(mp4)
        man = load_manifest(d, name)
        if man:
            mt = man["meta"]
            if (mt.get("sig_version") == SIG_VERSION and mt.get("W") == tl.W and mt.get("H") == tl.H and mt.get("fps") == tl.fps
                    and mt.get("mp4_size") == st.st_size and mt.get("mp4_mtime") == int(st.st_mtime)):
                return mp4, man["sig"], man["gen"], mt.get("audio_sig"), os.path.basename(d)
            why.append(f"{os.path.basename(d)}: its fingerprints don't fit (another drawing version or size, or its video changed after)")
            continue
        # a render from before fingerprints: usable when the project's timeline file is the one it was drawn from, and
        # only while the drawing is still the one it was drawn with
        if SIG_VERSION != LEGACY_SIG_VERSION or (e.get("rendered") or "") < LEGACY_OK_AFTER:
            why.append(f"{os.path.basename(d)}: rendered {(e.get('rendered') or '?')[:16]}, before frame reuse, with older drawing code")
            continue
        pdir = idx.get("project_dir") or ""
        f = drawn_from(pdir, name, e.get("source_mtime"))
        if not f:
            why.append(f"{os.path.basename(d)}: its project changed after that render")
            continue
        old = Timeline(name, f, tl.W / tl.CW)
        if (old.W, old.H, old.fps) != (tl.W, tl.H, tl.fps) or old.frames != e.get("frames"):
            continue
        cap = cv2.VideoCapture(mp4)
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        cap.release()
        if abs(n - old.frames) > 1:
            continue
        return mp4, old.sigs(), np.zeros(old.frames, np.uint8), str(old.audio_sig()), os.path.basename(d) + " (older render)"
    WHY[name] = "; ".join(why) or None
    return None


def plan_reuse(sig, base):
    """For each new frame, the frame of the earlier render showing exactly the same picture (-1 = draw it)."""
    n = len(sig)
    src = np.full(n, -1, np.int64)
    if base is None:
        return src
    _, osig, ogen, _, _ = base
    ok = ogen < REUSE_GENERATIONS
    pos = {}
    for g in range(len(osig) - 1, -1, -1):
        if ok[g]:
            pos[int(osig[g])] = g
    m = len(osig)
    for f in range(n):
        s = sig[f]
        p = src[f - 1] + 1 if f and src[f - 1] >= 0 else -1
        if 0 <= p < m and osig[p] == s and ok[p]:
            src[f] = p                       # carries on a run (also a shifted one, after a trim)
        elif f < m and osig[f] == s and ok[f]:
            src[f] = f
        else:
            src[f] = pos.get(int(s), -1)
    return src


# ---------- one timeline, start to end ----------
def render_one(job):
    """Render one timeline; any failure comes back as {"name", "error"} (main still writes index.json for the others)
    and its temp files are removed (review 2026-11-25: one bad clip used to end the run with a stale index)."""
    try:
        return _render_one(job)
    except Exception as e:
        out_mp4 = os.path.join(job["outdir"], f"{job['name']}.mp4")
        for t in (out_mp4[:-4] + ".tmp.mp4", out_mp4[:-4] + ".tmp.wav"):
            try:
                os.remove(t)
            except OSError:
                pass
        return {"name": job["name"], "error": f"{job['name']}: {e.__class__.__name__}: {e}"[:300]}


def _render_one(job):
    """Render one timeline (runs in its own process when several render at once). Returns what index.json needs."""
    name, path, scale, outdir = job["name"], job["path"], job["scale"], job["outdir"]
    t0 = time.time()
    tl = Timeline(name, path, scale)
    sig, asig, src = job["sig"], job["audio_sig"], job["src"]
    base = job.get("base")              # (mp4, gen) of the earlier render, or None
    out_mp4 = os.path.join(outdir, f"{name}.mp4")
    os.makedirs(outdir, exist_ok=True)
    mode = job["mode"]
    tmp = out_mp4[:-4] + ".tmp.mp4"
    gen = np.zeros(tl.frames, np.uint8)
    drawn_n = tl.frames
    if mode == "keep":                  # this very render already shows exactly this
        print(f"  {name}: unchanged since its last render, kept", flush=True)
        save_manifest(outdir, name, tl, sig, job["base_gen"], asig, out_mp4)
        return {"name": name, "kept": False, "drawn": 0, "copied": 0, "mode": mode, "secs": round(time.time() - t0, 1),
                "items": tl.items, "frames": tl.frames, "fps": tl.fps, "source_mtime": job["source_mtime"]}
    if mode == "link":                  # same picture and sound as an earlier version's render: no rendering at all
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
            os.link(base[0], tmp)
        except OSError:
            shutil.copyfile(base[0], tmp)
        gen, drawn_n = job["base_gen"].astype(np.uint8), 0
        print(f"  {name}: same picture and sound as {job['base_label']}: linked, nothing rendered", flush=True)
    else:
        wav = out_mp4[:-4] + ".tmp.wav"
        write_wav(tl, wav)
        if mode == "remux":             # same picture, new sound: copy the video stream, mix the sound
            r = subprocess.run([FFMPEG, "-v", "error", "-y", "-i", base[0], "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                                "-c:a", "aac", "-b:a", "128k", "-ar", str(SR), "-shortest", "-movflags", "+faststart", tmp],
                               creationflags=NOWIN, timeout=FFMPEG_MAX_S)
            ok = r.returncode == 0
            gen, drawn_n = job["base_gen"].astype(np.uint8), 0
            print(f"  {name}: same picture as {job['base_label']}, new sound: video copied", flush=True)
        else:
            sb = job.get("src_b")               # frames shared with this render's BODY (drawn just before this)
            if sb is not None and (sb >= 0).any():
                own = src >= 0 if base else np.zeros(tl.frames, bool)
                which = np.where(own, 0, np.where(sb >= 0, 1, 0)).astype(np.int64)
                frm = np.where(own, src, sb)
                plan = (frm, [base[0] if base else None, job["b_mp4"]], which)
            else:
                which, frm = None, src
                plan = (src, base[0]) if (base and (src >= 0).any()) else None
            enc = encoder_args()
            ok, drawn = encode(tl, wav, tmp, enc, plan)
            if not ok and enc is not SOFTWARE:
                print(f"    {name}: the GPU encoder failed; rendering it again with the software encoder", flush=True)
                ok, drawn = encode(tl, wav, tmp, SOFTWARE, plan)
            if ok and plan:
                og = job["base_gen"] if job["base_gen"] is not None else np.zeros(1, np.uint8)
                bg = job.get("b_gen") if job.get("b_gen") is not None else np.zeros(1, np.uint8)
                g_own = og[np.clip(frm, 0, len(og) - 1)].astype(np.int64)
                g_body = bg[np.clip(frm, 0, len(bg) - 1)].astype(np.int64)
                g_from = np.where(which == 1, g_body, g_own) if which is not None else g_own
                gen = np.where(drawn, 0, np.minimum(g_from + 1, 255)).astype(np.uint8)
            drawn_n = int(drawn.sum())
        os.remove(wav)
        if not ok:
            return {"name": name, "error": f"ffmpeg failed on {name}"}
    kept = False
    # keep the render being replaced in prev\, for the player's before / after. One project per job (2026-11-23): fixes land
    # in place, and a round can re-render several times, so prev\ holds the render from BEFORE this round (job["keep_prev"]
    # is False for a render made during the round: it is simply replaced, and prev\ stays the round's "before").
    if os.path.exists(out_mp4) and not job.get("keep_prev", True):
        pass
    elif os.path.exists(out_mp4):
        prev = os.path.join(outdir, "prev")
        os.makedirs(prev, exist_ok=True)
        kept = replace_retry(out_mp4, os.path.join(prev, os.path.basename(out_mp4)))
        if kept and os.path.exists(manifest_path(outdir, name)):
            replace_retry(manifest_path(outdir, name), manifest_path(prev, name))
    if not replace_retry(tmp, out_mp4):
        return {"name": name, "error": f"{out_mp4} stayed in use (the player had it open); the new render is in {tmp}"}
    save_manifest(outdir, name, tl, sig, gen, asig, out_mp4)
    secs = time.time() - t0
    print(f"  {name}: done in {secs:.0f} s ({drawn_n} of {tl.frames} frames drawn, {tl.frames - drawn_n} reused)", flush=True)
    return {"name": name, "kept": kept, "drawn": drawn_n, "copied": tl.frames - drawn_n, "mode": mode, "secs": round(secs, 1),
            "items": tl.items, "frames": tl.frames, "fps": tl.fps, "source_mtime": job["source_mtime"]}


def plan_job(name, path, scale, outdir, base_dirs, full=False):
    """Decide per timeline: keep, link, remux, or render (drawing only the frames no earlier render has)."""
    tl = Timeline(name, path, scale)
    sig, asig = tl.sigs(), str(tl.audio_sig())
    job = {"name": name, "path": path, "scale": scale, "outdir": outdir, "sig": sig, "audio_sig": asig, "mode": "render",
           "src": np.full(tl.frames, -1, np.int64), "base": None, "base_gen": None, "base_label": None,
           "source_mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(path)))}
    base = None if full else base_for(name, tl, base_dirs)
    if base:
        src = plan_reuse(sig, base)
        job.update(src=src, base=(base[0],), base_gen=base[2], base_label=base[4])
        same_pic = len(base[1]) == tl.frames and bool((src == np.arange(tl.frames)).all())
        same_dir = os.path.normcase(os.path.dirname(base[0])) == os.path.normcase(outdir)
        if same_pic and base[3] == asig:
            job["mode"] = "keep" if same_dir else "link"
        elif same_pic:
            job["mode"] = "remux"
    draw_mask = job["src"] < 0
    return job, tl, draw_mask


def round_start(pname):
    """When this project's current fix round began: the newest backup the tools took of it before writing in place
    (<job>\\_edit\\capcut_backup_<time>_<version>). 0 when there is none."""
    _g = glob
    m = re.search(r"((?:CR|C)-\d+)", pname, re.I)
    if not m:
        return 0
    vm = re.search(r"(?i)\bv(\d+)\s*$", pname)
    ver = f"v{vm.group(1)}" if vm else "v1"
    dirs = [d for j in __import__("peeak_paths").job_dirs(m.group(1).upper())
            for d in _g.glob(os.path.join(_g.escape(j), "_edit", "capcut_backup_*")) if os.path.isdir(d)]
    mine = [d for d in dirs if d.lower().endswith("_" + ver)] or dirs
    ts = sorted((os.path.getmtime(d) for d in mine), reverse=True)
    if not ts:
        return 0
    start = ts[0]            # one round can take several backups (CR-111 R1: 23:51, 23:58, 00:22): backups under 40 min apart
    for t in ts[1:]:         # are the same round, and the round began at its first one
        if start - t > 40 * 60:
            break
        start = t
    return start


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--timeline", default="")
    ap.add_argument("--frame", type=float, default=None, help="write one PNG still at this time (s) instead of a video")
    ap.add_argument("--scale", type=float, default=0.5)
    ap.add_argument("--out", default="")
    ap.add_argument("--full", action="store_true", help="draw every frame again, reuse nothing")
    ap.add_argument("--base", action="append", default=[], help="another project (or previews folder) to reuse frames from")
    ap.add_argument("--jobs", type=int, default=PARALLEL, help="timelines rendered at the same time")
    a = ap.parse_args()
    proj = find_project(a.project)
    pname = os.path.basename(proj.rstrip("\\/"))
    want = [w.strip().upper() for w in a.timeline.split(",") if w.strip()]
    tls = [(n, p) for n, p in timelines(proj) if not want or n.upper() in want]
    if not tls:
        sys.exit(f"No timeline matches {want}")
    outdir = a.out or os.path.join(PREVIEWS, pname)
    if a.frame is not None:
        for n, p in tls:
            tl = Timeline(n, p, a.scale)
            f = int(round(a.frame * tl.fps))
            png = os.path.join(outdir, f"still_{n}_{f:05d}.png")
            os.makedirs(outdir, exist_ok=True)
            cv2.imwrite(png, tl.draw(f))
            print(png)
        return
    T0 = time.time()
    _project_lock(outdir)
    extra = []
    for b in a.base:
        bd = b if os.path.isdir(b) and os.path.exists(os.path.join(b, "index.json")) else os.path.join(PREVIEWS, os.path.basename(b.rstrip("\\/")))
        if os.path.isdir(bd):
            extra.append(bd)
        else:
            print(f"  --base {b}: no previews folder found, skipped")
    base_dirs = [outdir] + version_dirs(pname) + extra
    jobs, need, audio = [], set(), set()
    rs = round_start(pname)
    try:
        old_idx = json.load(open(os.path.join(outdir, "index.json"), encoding="utf-8")).get("timelines") or {}
    except (OSError, ValueError):
        old_idx = {}
    for n, p in tls:
        job, tl, mask = plan_job(n, p, a.scale, outdir, base_dirs, a.full)
        try:
            old_t = time.mktime(time.strptime(str((old_idx.get(n) or {}).get("rendered")), "%Y-%m-%d %H:%M:%S"))
        except (TypeError, ValueError):
            old_t = 0
        has_prev = os.path.exists(os.path.join(outdir, "prev", f"{n}.mp4"))
        job["keep_prev"] = not has_prev or not rs or old_t < rs     # the render on screen is from before this round
        jobs.append(job)
        if job["mode"] == "render":
            need |= tl.media_to_draw(mask)
        if job["mode"] in ("render", "remux"):
            audio |= {pp for pp, _ in tl.audio_parts()}
        reuse = int((job["src"] >= 0).sum())
        print(f"  {n}: {tl.frames} frames, {tl.W}x{tl.H}; " + (
            {"keep": "unchanged", "link": f"identical to {job['base_label']}", "remux": f"picture as {job['base_label']}, sound new"}.get(job["mode"])
            or (f"{reuse} frames from {job['base_label']}, {tl.frames - reuse} to draw" if job["base_label"]
                else f"nothing to copy from ({WHY[n]}): drawing every frame" if WHY.get(n) else "no earlier render: drawing every frame")), flush=True)
    for path, w, h in sorted(need):      # proxies and sound copies before the parallel renders, so no two make the same file
        if os.path.exists(path):
            proxy(path, w, h)
    for path in sorted(audio):
        ensure_audio(path)
    results = []
    # BODY first (2026-11-23, user via BETA-01: "is there any way to make it faster?"): every hook timeline is its hook plus
    # the same body (79-90% of their frames are BODY's), so BODY is drawn once, then each hook timeline copies the frames
    # it shares with it instead of drawing them again (a first render: ~6,500 frames drawn -> ~1,750; a body note: once, not
    # six times). The hook timeline's own earlier render still comes first; BODY fills what that can't.
    body = next((j for j in jobs if j["name"].upper() == "BODY" and j["mode"] == "render"), None)
    others = [j for j in jobs if j is not body]
    if body and any(j["mode"] == "render" and (j["src"] < 0).sum() > 0 for j in others):
        rb = render_one(body)
        results.append(rb)
        bman = load_manifest(outdir, body["name"]) if not rb.get("error") else None
        bmp4 = os.path.join(outdir, f"{body['name']}.mp4")
        if bman and os.path.exists(bmp4):
            bbase = (bmp4, bman["sig"], bman["gen"], None, body["name"])
            for j in others:
                if j["mode"] != "render":
                    continue
                sb = plan_reuse(j["sig"], bbase)
                sb[j["src"] >= 0] = -1               # its own earlier render first
                if (sb >= 0).any():
                    j.update(src_b=sb, b_mp4=bmp4, b_gen=bman["gen"])
                    left = int(((j["src"] < 0) & (sb < 0)).sum())
                    print(f"  {j['name']}: {int((sb >= 0).sum())} more frames from this render's {body['name']}, {left} left to draw", flush=True)
        jobs_left = others
    else:
        jobs_left = jobs
    njobs = max(1, min(a.jobs, sum(1 for j in jobs_left if j["mode"] in ("render", "remux")) or 1))
    if njobs > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=njobs) as ex:
            results += list(ex.map(render_one, jobs_left))
    else:
        results += [render_one(j) for j in jobs_left]
    errs = [r["error"] for r in results if r.get("error")]
    idx_path = os.path.join(outdir, "index.json")
    idx = json.load(open(idx_path, encoding="utf-8")) if os.path.exists(idx_path) else {}
    idx.update({"project": pname, "project_dir": proj, "rendered": time.strftime("%Y-%m-%d %H:%M:%S")})
    idx.setdefault("timelines", {})
    old = json.loads(json.dumps(idx["timelines"]))      # the renders replaced
    kept = {}
    order = [n for n, _ in timelines(proj)]
    for r in results:
        if r.get("error"):
            continue
        n = r["name"]
        if r["kept"] and n in old:
            kept[n] = old[n]
        prev_rendered = (old.get(n) or {}).get("rendered")
        idx["timelines"][n] = {"file": f"{n}.mp4", "fps": r["fps"], "frames": r["frames"], "duration": round(r["frames"] / r["fps"], 3),
                               "source_mtime": r["source_mtime"],
                               "rendered": prev_rendered if r["mode"] == "keep" and prev_rendered else time.strftime("%Y-%m-%d %H:%M:%S"),
                               "items": r["items"], "drawn": r["drawn"], "reused": r["copied"], "how": r["mode"]}
    idx["order"] = [n for n in order if n in idx["timelines"]]
    idx["rendered"] = time.strftime("%Y-%m-%d %H:%M:%S")
    tmpi = idx_path + ".tmp"
    json.dump(idx, open(tmpi, "w", encoding="utf-8"), ensure_ascii=False)
    replace_retry(tmpi, idx_path)
    if kept:                              # prev\index.json: one step back per timeline, as "<project>/prev" in the player
        pp = os.path.join(outdir, "prev", "index.json")
        prev = json.load(open(pp, encoding="utf-8")) if os.path.exists(pp) else {"timelines": {}}
        prev["timelines"].update(kept)
        prev.update({"project": pname + "/prev", "project_dir": proj, "order": [n for n in order if n in prev["timelines"]],
                     "rendered": max(t.get("rendered") or "" for t in prev["timelines"].values())})
        json.dump(prev, open(pp, "w", encoding="utf-8"), ensure_ascii=False)
        print("kept the previous render of", ", ".join(kept), "in", os.path.dirname(pp))
    drawn = sum(r.get("drawn", 0) for r in results)
    total = sum(r.get("frames", 0) for r in results)
    print(f"wrote {outdir} in {time.time() - T0:.0f} s: {drawn} of {total} frames drawn, {total - drawn} reused")
    if errs:
        sys.exit("; ".join(errs))


def _project_lock(outdir):
    """previews\\<project>\\.rendering: one render of a project at a time (the warning fixes, Edit > Apply, the engine and
    Claude can each start one). A lock whose render is gone is taken over."""
    import atexit
    os.makedirs(outdir, exist_ok=True)
    p = os.path.join(outdir, ".rendering")
    for _ in range(2):
        try:
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            atexit.register(lambda: os.path.exists(p) and os.remove(p))
            return p
        except FileExistsError:
            try:
                import peeak_cache
                pid = open(p).read().strip()
                alive = peeak_cache.pid_alive(pid)
            except Exception:
                alive = False
            if alive:
                sys.exit(f"another render of {os.path.basename(outdir)} is running (pid {pid}): try again when it's done")
            try:
                os.remove(p)              # its render is gone: take it over
            except OSError:
                pass
    sys.exit(f"couldn't take the render lock of {os.path.basename(outdir)}")


def render_lock():
    """cache\rendering_<pid>.lock while this render runs (self-diagnosis 2026-11-25, fix #9): the cache cleanup asks
    these files whether a render reads a proxy, instead of starting PowerShell to scan every process."""
    import contextlib

    @contextlib.contextmanager
    def held():
        p = os.path.join(CACHE, f"rendering_{os.getpid()}.lock")
        try:
            os.makedirs(CACHE, exist_ok=True)
            with open(p, "w") as f:
                f.write(str(os.getpid()))
        except OSError:
            p = None
        try:
            yield p
        finally:
            if p:
                try:
                    os.remove(p)
                except OSError:
                    pass
    return held()


if __name__ == "__main__":
    with render_lock():
        main()
