r"""Fast render helpers (2026-11-09, after C-54). Import from a render_<job>.py script.

What it speeds up (measured on this PC, i5-8265U + Intel UHD 620):
- Encode with Intel Quick Sync (h264_qsv): 2.8x faster than libx264 veryfast at the same 15 Mb/s. Falls back to libx264.
- Decode with "-hwaccel auto" (DXVA2 here): 1.4x faster on the 4K HEVC B-roll, upright. Plain QSV decode can't feed the
  auto-rotate filter, so it is not used. Falls back to software.
- Work at the output size (1080x1920) instead of 1620x2880: 2.25x fewer pixels per frame through the pipe and the warp.
- Picture and captions are rendered in separate passes: a caption fix only needs the caption pass (about 1 minute).
- The picture pass is split into chunks rendered in parallel processes (4 cores), then joined without re-encoding.

The render script must keep a "def reader" line: build_capcut_seg.py runs the script's text up to that line.
"""
import os, subprocess, sys, time
import numpy as np

FFMPEG = "ffmpeg"


def _works(args):
    try:
        return subprocess.run([FFMPEG, "-v", "error", *args], capture_output=True, timeout=60).returncode == 0
    except Exception:
        return False


_CACHE = {}


def qsv_encode():
    if "enc" not in _CACHE:
        _CACHE["enc"] = os.environ.get("MANLY_NO_QSV") != "1" and _works(["-f", "lavfi", "-i", "color=s=320x240:d=0.2", "-c:v", "h264_qsv", "-f", "null", "-"])
    return _CACHE["enc"]


def encoder_args(bitrate="15M"):
    """Same target as the old libx264 setting (15 Mb/s, max 18): QC and export expectations don't change."""
    if qsv_encode():
        return ["-c:v", "h264_qsv", "-preset", "medium", "-b:v", bitrate, "-maxrate", "18M", "-bufsize", "30M", "-g", "60"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-b:v", bitrate, "-maxrate", "18M", "-bufsize", "30M", "-g", "60"]


def reader(path, t, nf, w, h, fps=30, flip=False, hw=True):
    """Raw bgr24 frames at w x h from time t, nf frames. hw=True tries the hardware decoder first."""
    vf = ("hflip," if flip else "") + f"scale={w}:{h}:flags=bicubic"
    pre = ["-hwaccel", "auto"] if hw and os.environ.get("MANLY_NO_HWDEC") != "1" else []
    return subprocess.Popen([FFMPEG, "-v", "error", *pre, "-ss", f"{t:.3f}", "-i", path, "-frames:v", str(nf), "-r", str(fps), "-vf", vf,
                             "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, bufsize=10 ** 8)


def grab(p, w, h):
    b = p.stdout.read(w * h * 3)
    return None if len(b) < w * h * 3 else np.frombuffer(b, np.uint8).reshape(h, w, 3)


def writer(path, w, h, fps=30):
    return subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
                             *encoder_args(), "-pix_fmt", "yuv420p" if not qsv_encode() else "nv12", "-r", str(fps), path], stdin=subprocess.PIPE)


def blend(fr, rgb, a, y):
    r = fr[y:y + rgb.shape[0]].astype(np.float32)
    fr[y:y + rgb.shape[0]] = (r * (1 - a) + rgb * a).astype(np.uint8)


def caption_pass(clean, out, f0, n, caps, cap_y, hook=None, hook_y=0, w=1080, h=1920, fps=30):
    """Burn captions (and a hook box) onto a clean picture render. caps: [(start_f, end_f, rgb, alpha)] in timeline frames;
    f0 is the timeline frame of the clean file's first frame. Only the caption band is touched."""
    t0 = time.time()
    p = reader(clean, 0, n, w, h, fps, hw=True)
    o = writer(out, w, h, fps)
    for i in range(n):
        fr = grab(p, w, h)
        if fr is None:
            raise SystemExit(f"caption pass: short read at frame {i} of {clean}")
        fr = fr.copy()
        f = f0 + i
        for ca, cb, rgb, al in caps:
            if ca <= f < cb:
                blend(fr, rgb, al, cap_y)
        if hook is not None:
            blend(fr, hook[0], hook[1], hook_y)
        o.stdin.write(fr.tobytes())
    p.stdout.close(); p.wait(); o.stdin.close(); o.wait()
    print(os.path.basename(out), "caption pass", n, "frames", round(time.time() - t0), "s", flush=True)


def caption_pass_ff(clean, out, f0, n, caps, cap_y, hook=None, hook_y=0, w=1080, h=1920, fps=30, timed=None, timed_y=0):
    """Same result as caption_pass, done inside ffmpeg: each caption is a PNG, the PNGs play as one timed image stream
    (concat demuxer, transparent PNG in the gaps), and one overlay burns them in. No frames pass through Python.
    caps: [(start_f, end_f, rgb float 0-255 BGR, alpha 0-1)] in timeline frames; f0 = timeline frame of clean's first frame."""
    import tempfile
    from PIL import Image
    t0 = time.time()
    d = tempfile.mkdtemp(prefix="caps_", dir=os.path.dirname(out))
    band = caps[0][2].shape[0] if caps else 240
    def png(rgb, a, path):
        im = np.concatenate([rgb[..., ::-1], a * 255], 2).clip(0, 255).astype(np.uint8)
        Image.fromarray(im, "RGBA").save(path)
    empty = os.path.join(d, "empty.png")
    Image.new("RGBA", (w, band), (0, 0, 0, 0)).save(empty)
    # Each image is read at 30 fps ("option framerate"): at the image reader's default 25 fps the change times snapped to a
    # 40 ms grid and 6 of 65 C-54 captions switched a frame early.
    lines, cur, k = [], 0, 0
    for ca, cb, rgb, al in sorted(caps, key=lambda c: c[0]):
        a, b = max(ca - f0, 0), min(cb - f0, n)
        if b <= a:
            continue
        if a > cur:
            lines.append((empty, a - cur))
        p = os.path.join(d, f"c{k:03d}.png"); k += 1
        png(rgb, al, p)
        lines.append((p, b - a)); cur = b
    if cur < n:
        lines.append((empty, n - cur))
    lst = os.path.join(d, "caps.txt")
    # durations as whole frames; the last entry is repeated, as the concat demuxer needs for images
    ent = lambda p: f"file '{p.replace(chr(92), '/')}'\noption framerate {fps}\n"
    open(lst, "w").write("ffconcat version 1.0\n" + "".join(ent(p) + f"duration {f / fps:.9f}\n" for p, f in lines) + ent(lines[-1][0]))
    inputs = ["-i", clean, "-f", "concat", "-safe", "0", "-i", lst]
    fil = f"[1:v]fps={fps},format=rgba[c];[0:v][c]overlay=0:{cap_y}:eof_action=pass:format=auto"
    if hook is not None:
        hp = os.path.join(d, "hook.png"); png(hook[0], hook[1], hp)
        inputs += ["-loop", "1", "-i", hp]
        fil += f"[v1];[v1][2:v]overlay=0:{hook_y}:shortest=1"
    if timed:   # CR-105 (2026-11-22): a second timed image stream (offer card and its lines), the same concat method
        nin = 3 if hook is not None else 2
        if hook is None:
            fil += "[v1];[v1]null"
        tband = timed[0][2].shape[0]
        tempty = os.path.join(d, "tempty.png"); Image.new("RGBA", (w, tband), (0, 0, 0, 0)).save(tempty)
        tl, tcur, k2 = [], 0, 0
        for ta, tb_, trgb, tal in sorted(timed, key=lambda c: c[0]):
            a, b = max(ta - f0, 0), min(tb_ - f0, n)
            if b <= a:
                continue
            if a > tcur:
                tl.append((tempty, a - tcur))
            p = os.path.join(d, f"t{k2:03d}.png"); k2 += 1
            png(trgb, tal, p); tl.append((p, b - a)); tcur = b
        if tcur < n:
            tl.append((tempty, n - tcur))
        tlst = os.path.join(d, "timed.txt")
        open(tlst, "w").write("ffconcat version 1.0\n" + "".join(ent(p) + f"duration {f / fps:.9f}\n" for p, f in tl) + ent(tl[-1][0]))
        inputs += ["-f", "concat", "-safe", "0", "-i", tlst]
        fil += f"[v2];[{nin}:v]fps={fps},format=rgba[t];[v2][t]overlay=0:{timed_y}:eof_action=pass:format=auto"
    fil += f",format={'nv12' if qsv_encode() else 'yuv420p'}[v]"
    subprocess.run([FFMPEG, "-v", "error", "-y", *inputs, "-filter_complex", fil, "-map", "[v]", "-frames:v", str(n), *encoder_args(), "-r", str(fps), out], check=True)
    import shutil; shutil.rmtree(d, ignore_errors=True)
    print(os.path.basename(out), "caption pass (ffmpeg)", n, "frames", round(time.time() - t0), "s", flush=True)


def split(pieces, f0, f1, k):
    """Cut the frame range [f0, f1) into k chunks of similar length, only at piece boundaries."""
    bounds = sorted({p["tl_f"] for p in pieces if f0 < p["tl_f"] < f1})
    out, start = [], f0
    for j in range(1, k):
        target = f0 + (f1 - f0) * j / k
        b = min(bounds, key=lambda v: abs(v - target), default=None)
        if b and start < b < f1 and (not out or b > out[-1][1]):
            out.append((start, b)); start = b
    out.append((start, f1))
    return out


def run_parallel(cmds, limit=4):
    """Run worker commands, at most `limit` at a time. Each worker prints its own timing."""
    t0, running, queue, failed = time.time(), [], list(cmds), []
    while queue or running:
        while queue and len(running) < limit:
            running.append(subprocess.Popen(queue.pop(0)))
        time.sleep(.5)
        for r in running[:]:
            if r.poll() is not None:
                running.remove(r)
                if r.returncode:
                    failed.append(r.args)
    if failed:
        raise SystemExit(f"{len(failed)} render worker(s) failed: {failed[0]}")
    print("parallel picture pass", len(cmds), "workers", round(time.time() - t0), "s", flush=True)


def concat(parts, out):
    lst = out + ".txt"
    open(lst, "w", encoding="utf-8").write("".join(f"file '{p.replace(chr(92), '/')}'\n" for p in parts))
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out], check=True)
    os.remove(lst)
