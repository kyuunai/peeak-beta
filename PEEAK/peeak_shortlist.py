r"""peeak.'s B-roll shortlist (Phase 3 speed, user 2026-11-23: "lets do 2 - 5 first").

The CR-111 engine round (2026-11-22) spent its first 11 minutes hunting B-roll, and two more rounds on one clip the
library didn't have. This hands a worker everything at once: for each line that needs a clip, the library's best
candidates (tools\broll_suggest.py: keywords, beats, the job's people, recent jobs and AI clips left out) on ONE contact
sheet, 3 frames per clip with its ID and length, so a single look decides. Weak or empty lines say so, which is the
cue for free stock (peeak_stock.py).

    shortlist(code, lines, k=6) -> {"ok", "lines": [{"line", "sheet", "clips": [...], "weak"}], "secs"}

Sheets go to <job>\_analysis\prep\shortlist\, frames are cached per clip in PEEAK\cache\shortlist\ (the next job that
shows the same clip is instant). Read-only on the library.
Since 2026-11-26 the rows come in the order of Setup's "B-roll mainly from" (broll_suggest.py: Pics.io by default, newest
upload first, then the media folders; or the other way round). A Pics.io row's frames are read straight from its Drive file
(ffmpeg over HTTP, nothing downloaded); it shows its upload date and name, and carries the "get" command that fetches it
into the job (tools\picsio_get.py, recorded for R-BROLL-03).
"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), "tools")
import peeak_paths as _paths
CACHE = os.path.join(HERE, "cache", "shortlist")
NOWIN = 0x08000000
FRAME_H = 220
DRIVE = "https://drive.usercontent.google.com/download?id={}&export=download&confirm=t"   # a Pics.io clip's file (link-shared)
sys.path.insert(0, HERE)
import peeak_media as media          # noqa: E402  (FFMPEG, library_root)


def _python():
    return _paths.python_exe()


def job_dir(code):
    code = str(code or "").upper().strip()
    if not re.match(r"^(CR|C)-\d+$", code):
        return None
    hits = [d for d in _paths.job_dirs(code) if os.path.isdir(d)]      # month folders too (friends' bug report, 2026-12-01)
    return hits[0] if hits else None


def _lib_path(p):
    if str(p).startswith("LIB:"):
        root = media.library_root()
        if not root:
            return None
        full = os.path.normpath(os.path.join(root, p[4:].replace("/", os.sep)))
        return full if full.startswith(os.path.join(os.path.normpath(root), "")) and os.path.isfile(full) else None
    return p if os.path.isfile(str(p)) else None


def _duration(path):
    try:
        ffprobe = os.path.join(os.path.dirname(media.FFMPEG), "ffprobe.exe")
        r = subprocess.run([ffprobe if os.path.isfile(ffprobe) else "ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", path], capture_output=True, timeout=30, creationflags=NOWIN)
        return float(r.stdout.decode().strip() or 0)
    except (ValueError, OSError, subprocess.SubprocessError):
        return 0.0


def _frames(cid, path, dur, tag=None):
    """3 frames (15 %, 50 %, 85 %) of a clip, cached by clip ID and file size (a Pics.io clip: its URL, tag given)."""
    os.makedirs(CACHE, exist_ok=True)
    try:
        tag = tag or f"{cid}_{os.path.getsize(path)}"
    except OSError:
        return []
    out = [os.path.join(CACHE, f"{tag}_{i}.jpg") for i in range(3)]
    if all(os.path.isfile(o) for o in out):
        return out
    d = dur or _duration(path) or 3.0
    for i, frac in enumerate((0.15, 0.5, 0.85)):
        if os.path.isfile(out[i]):
            continue
        try:
            subprocess.run([media.FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{d * frac:.2f}", "-i", path, "-frames:v", "1",
                            "-vf", f"scale=-2:{FRAME_H}", "-q:v", "4", out[i]], capture_output=True, timeout=60, creationflags=NOWIN)
        except (OSError, subprocess.SubprocessError):     # a frame that hangs (a slow Drive read): that frame is left out,
            try:                                          # and a half-written one never goes into the cache
                os.remove(out[i])
            except OSError:
                pass
    return [o for o in out if os.path.isfile(o)]


def _sheet(line, clips, dest):
    """One image: a row per clip (its 3 frames), its ID, length and what the index says it shows."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.truetype("arial.ttf", 18)
        small = ImageFont.truetype("arial.ttf", 15)
    except OSError:
        font = small = ImageFont.load_default()
    rows = [c for c in clips if c.get("frames")]
    if not rows:
        return None
    ims = [[Image.open(f).convert("RGB") for f in c["frames"]] for c in rows]
    cell_w = max(sum(i.width for i in r) + 8 * (len(r) - 1) for r in ims)
    labels = []
    for c in rows:
        if c.get("get"):                       # a Pics.io row: its asset id, upload date and name
            bits, sub = [f"Pics.io {c['id']}", f"uploaded {str(c.get('uploaded') or '')[:10]}", f"score {c.get('score')}"], c.get("name")
        else:
            bits, sub = [c["id"], f"{float(c.get('dur') or 0):.1f} s", c.get("orient") or "", f"score {c.get('score')}", "AI" if c.get("ai") else ""], c.get("action")
        labels.append(("  ·  ".join(b for b in bits if b), sub))
    label_h, pad = 44, 10
    W = int(max([cell_w] + [font.getlength(t) for t, _ in labels])) + 2 * pad   # the whole ID line fits (a Pics.io id is long)
    H = 40 + sum(FRAME_H + label_h + pad for _ in rows) + pad
    sheet = Image.new("RGB", (W, H), (24, 24, 24))
    dr = ImageDraw.Draw(sheet)
    dr.text((pad, 10), f"“{line[:110]}”", fill=(255, 255, 255), font=font)
    y = 40
    for (tag, sub), r in zip(labels, ims):
        dr.text((pad, y + 4), tag, fill=(255, 214, 102), font=font)
        dr.text((pad, y + 24), str(sub or "")[:120], fill=(200, 200, 200), font=small)
        x = pad
        for im in r:
            sheet.paste(im, (x, y + label_h))
            x += im.width + 8
        y += FRAME_H + label_h + pad
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    sheet.save(dest, quality=82)
    return dest


def shortlist(code, lines, k=6):
    t0 = time.time()
    job = job_dir(code)
    if not job:
        return {"ok": False, "error": f"no job folder for {code} in MANLY WORKS\\GDRIVE CLIPS"}
    lines = [re.sub(r"\s+", " ", str(l or "")).strip()[:200] for l in (lines or []) if str(l or "").strip()][:20]
    k = max(1, min(int(k or 6), 8))
    folder = os.path.join(job, "_analysis", "prep", "shortlist")
    os.makedirs(folder, exist_ok=True)
    out_md = os.path.join(folder, "suggest.md")
    py = _python()
    if not py:                             # inside peeak.exe with no Python: never the app itself in its place
        return {"ok": False, "error": _paths.python_missing()}
    args = [py, "-I", "-X", "utf8", os.path.join(TOOLS, "broll_suggest.py"), job, "--k", str(k), "--out", out_md]
    for l in lines:
        args += ["--line", l]
    try:
        r = subprocess.run(args, capture_output=True, timeout=300, creationflags=NOWIN, cwd=TOOLS)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "broll_suggest took over 5 minutes: stopped"}
    try:
        data = json.load(open(os.path.splitext(out_md)[0] + ".json", encoding="utf-8"))
    except (OSError, ValueError):
        return {"ok": False, "error": (r.stderr.decode("utf-8", "replace") or r.stdout.decode("utf-8", "replace"))[-300:] or "broll_suggest gave nothing"}
    index = {}
    try:                                   # the library's orientation per ID, for the sheet label
        import csv
        root = media.library_root()
        with open(os.path.join(root, "_LIBRARY_INDEX.csv"), encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                index[row.get("id")] = row
    except (OSError, TypeError):
        pass
    todo = {}                                  # one frame grab per clip, however many lines show it
    for item in data:
        for c in item.get("clips") or []:
            c["full"] = _lib_path(c.get("path"))
            c["orient"] = (index.get(c.get("id")) or {}).get("orient")
            if c["full"] or c.get("storage"):
                todo.setdefault(c["id"], c)

    def grab(c):
        if c["full"]:
            return _frames(c["id"], c["full"], float(c.get("dur") or 0))
        return _frames(c["id"], DRIVE.format(c["storage"]), 0, f"{c['id']}_{c.get('size')}")   # Pics.io: read over HTTP, not downloaded

    disk = [c for c in todo.values() if c["full"]]
    net = [c for c in todo.values() if not c["full"]]
    with ThreadPoolExecutor(4) as ex, ThreadPoolExecutor(12) as ex_net:   # Pics.io frames wait on the network, not the disk
        f_disk, f_net = ex.map(grab, disk), ex_net.map(grab, net)
        got = dict(zip([c["id"] for c in disk], f_disk))
        got.update(zip([c["id"] for c in net], f_net))
    for item in data:
        for c in item.get("clips") or []:
            c["frames"] = got.get(c["id"]) or []
    res = []
    for n, item in enumerate(data):
        clips = item.get("clips") or []
        slug = re.sub(r"[^a-z0-9]+", "-", (item.get("line") or "").lower()).strip("-")[:40] or f"line{n + 1}"
        sheet = _sheet(item.get("line") or "", clips, os.path.join(folder, f"{n + 1:02d}_{slug}.jpg"))
        best = max([float(c.get("score") or 0) for c in clips] or [0])
        res.append({"line": item.get("line"), "sheet": sheet, "weak": best < 2,
                    "clips": [{k2: c.get(k2) for k2 in ("id", "full", "dur", "orient", "action", "score", "matched", "ai", "source", "name", "uploaded", "get")
                               if k2 in c} for c in clips]})
    pics = re.search(r"^picsio: (.*)$", r.stdout.decode("utf-8", "replace"), re.M)
    out = {"ok": True, "job": job, "lines": res, "secs": round(time.time() - t0, 1), "picsio": pics.group(1).strip() if pics else None,
           "note": "Read each sheet and pick from it: its rows come main B-roll source first (Setup: B-roll mainly from), take a main-source "
                   "row whenever one fits, the fallback rows only when none does. A Pics.io row: run its \"get\" command (into the job). "
                   "A weak or empty line: search further (both sources), then free stock (/api/stock)."}
    json.dump(out, open(os.path.join(folder, "shortlist.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return out
