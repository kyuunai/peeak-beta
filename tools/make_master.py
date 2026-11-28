r"""Join a job's takes into one upright 1080x1920 30 fps master.mov, fast (2026-11-09, after C-54; stream copy 2026-11-23).

usage: make_master.py <job folder> <take> [<take> ...] [--reencode]   (takes in timeline order, file names inside the job folder)

Two ways, the same master to every tool after it:
- COPY (default when every take allows it, 2026-11-23 speed-up): the pictures are joined as they are, without re-encoding
  (ffmpeg concat demuxer, -c:v copy), and only the sound goes through the same filter as before (48 kHz stereo PCM, padded
  to its true start, cut to the picture's length: bit-identical sound). Allowed only when every take has the same video
  codec (H.264 / HEVC), profile, pixel format, coded size, time base, rotation and codec setup (extradata), plays upright
  at 1080x1920, has NO reordered frames (B-frames), runs at 30 fps with every frame on its own 1/30 s slot (packet times:
  the fps=30 re-time would keep every frame as it is) and as many frames as its length says, starts its picture at 0, and
  has the same audio codec, rate and channels. Frame times are then set exactly on their slots (f / 30, time base 1/15360
  as in the re-encoded master; setts, time stamps only). The joined master is checked packet for packet against the takes,
  slot for slot, its length and rotation, decoded across every join, and seek-read (as fastrender.reader seeks) on the
  frames before keyframes and at the joins against a straight read; anything off and it is thrown away and the re-encode
  runs. Why no B-frames: CR-052's iPhone HEVC takes (B-frames, a keyframe every 28 frames) copied fine, but ffmpeg's -ss
  seek then landed up to 3 frames late on the 2-3 frames before each keyframe (test renders and head checks would differ
  from a re-encoded master's); the takes without B-frames (CR-105's 1080x1920 bodies) seek exactly.
  A rotated take (an iPhone's 1920x1080 picture with a -90 rotation flag) keeps its flag in a copied master: ffmpeg,
  OpenCV and peeak.'s proxies turn it upright as they read, and build_capcut_seg.py swaps the material's width and height
  for a rotated file (ROT), as it does for rotated B-roll (checked 2026-11-23 on a copy of CR-052's takes: same frames
  through cv2 and the proxies, same 1080x1920 material, bit-identical sound).
- RE-ENCODE (--reencode, or any take that doesn't allow the copy): the old way, the same command. Rotated or 4K takes are
  scaled upright (ffmpeg applies the rotation), audio goes to 48 kHz stereo PCM. Encodes with Intel Quick Sync (h264_qsv,
  ICQ 16) when it works, else libx264 CRF 14. On C-54 the libx264 join of 4 takes (148 s) took about 10 minutes.
  Since 2026-11-23 a take whose frames are all on their 1/30 s slots, as many as its length says, skips frames30's decode
  pass (its frame count is its packet count, provably what fps=30 gives): CR-052's three takes no longer decode twice.
Writes _analysis\takes.json (start second and frame of each take) and checks that the master has exactly the sum of the
takes' frames and that its sound starts with its picture. The last line ("master frames ... | OK | ...") is what
prep_job.py reads.
"""
import hashlib, json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fastrender as FR

ARGS = sys.argv[1:]
FORCE_REENCODE = "--reencode" in ARGS
ARGS = [a for a in ARGS if a != "--reencode"]
JOB, TAKES = ARGS[0], ARGS[1:]
AN = os.path.join(JOB, "_analysis"); os.makedirs(AN, exist_ok=True)
OUT = os.path.join(JOB, "master.mov")
if os.path.exists(OUT):
    sys.exit("master.mov already exists; CapCut projects may link to it. Move it aside by hand first.")


def probe(p):
    """Video duration, and where the audio starts relative to the picture. iPhone takes (C-92) start their audio 0.04 s
    late; that offset must be kept, or every cut lands 40 ms off the picture."""
    r = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,start_time,duration", "-of", "json", p], capture_output=True, text=True).stdout)
    v = next(s for s in r["streams"] if s["codec_type"] == "video")
    a = next(s for s in r["streams"] if s["codec_type"] == "audio")
    return float(v["duration"]), float(a["start_time"]) - float(v["start_time"])


def frames(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets", "-of", "json", p], capture_output=True, text=True)
    return int(json.loads(r.stdout)["streams"][0]["nb_read_packets"])


def frames30(p, dur):
    """Frames the fps=30 filter really gives. CR-066 (2026-11-16): a 60 fps variable-frame-rate iPhone take of 28.453 s gives
    853 frames at 30 fps, but round(dur * 30) said 854 (its nb_frames/avg_frame_rate metadata says 865); the master came out
    1 frame short and every later take's picture sat a frame ahead of its audio. Count through the same fps filter
    (small frames, hardware decode: about 20 s for a 4K minute)."""
    import re
    r = subprocess.run(["ffmpeg", "-hide_banner", "-hwaccel", "auto", "-i", p, "-vf", "scale=64:-2,fps=30", "-an", "-f", "null", "-"], capture_output=True, text=True, errors="replace")
    m = re.findall(r"frame=\s*(\d+)", r.stderr)
    return min(round(dur * 30), int(m[-1])) if m else round(dur * 30)


# ---------- the copy check ----------
def stream_info(p):
    """The first video and audio streams as ffprobe sees them, extradata hashed (the codec setup must match to join)."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_data_hash", "MD5", "-show_streams", "-of", "json", p],
                       capture_output=True, text=True, errors="replace")
    d = json.loads(r.stdout or "{}")
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), None)
    return v, a


def rotation(v):
    rot = 0
    for sd in v.get("side_data_list") or []:
        if "rotation" in sd:
            rot = int(round(float(sd["rotation"])))
    return rot or int(float((v.get("tags") or {}).get("rotate", 0) or 0))


def packet_times(p):
    """[(pts seconds, md5 of the packet)] of the first video stream, in file (decode) order; demux only, no decode."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_data_hash", "MD5",
                        "-show_entries", "packet=pts_time,data_hash", "-of", "csv=p=0", p], capture_output=True, text=True, errors="replace")
    out = []
    for l in r.stdout.split():
        f = l.split(",")
        if len(f) >= 2 and f[0] not in ("", "N/A"):
            out.append((float(f[0]), f[1]))
    return out


def on_slots(pts, exact=False):
    """True when the sorted frame times sit each on its own 1/30 s slot 0, 1, 2 ...: the fps=30 filter then keeps every
    frame as it is (no frame dropped or doubled), so a copied picture shows the same frame at every frame number.
    exact: each time exactly on its slot (the joined master, after the re-time), as the re-encode's are."""
    return all(round(x * 30) == i and (not exact or abs(x * 30 - i) < 1e-3) for i, x in enumerate(sorted(pts)))


def take_facts(p):
    """What the copy and the frame count need from one take: its streams, its picture packets, and whether every frame sits
    on its own 1/30 s slot with as many frames as its length says (then the fps=30 re-time keeps every frame as it is, and
    the frame count is the packet count, with no decode pass: frames30 = min(round(dur * 30), fps count) = n)."""
    v, a = stream_info(p)
    f = {"path": p, "v": v, "a": a}
    if v is None:
        return f
    pk = packet_times(p)
    dur = float(v.get("duration") or 0)
    f.update(packets=pk, dur=dur, n=len(pk), R=round(dur * 30), tag=v.get("codec_tag_string"),
             cfr=(v.get("r_frame_rate") == "30/1" and len(pk) == round(dur * 30) and abs(float(v.get("start_time") or 0)) <= 0.001
                  and on_slots([t for t, _ in pk])))
    return f


def copy_plan(facts):
    """(plan, None) when the takes can be joined without re-encoding, else (None, why not)."""
    keys, plan = None, []
    first = os.path.basename(facts[0]["path"])
    for f in facts:
        v, a, name = f["v"], f["a"], os.path.basename(f["path"])
        if v is None or a is None:
            return None, f"{name}: no {'picture' if v is None else 'sound'} stream"
        rot = rotation(v)
        if rot % 90:
            return None, f"{name}: rotation {rot}"
        w, h = (v.get("height"), v.get("width")) if rot % 180 else (v.get("width"), v.get("height"))
        if (w, h) != (1080, 1920):
            return None, f"{name}: plays at {w}x{h}, not 1080x1920 (the re-encode scales it)"
        if v.get("codec_name") not in ("h264", "hevc"):
            return None, f"{name}: video codec {v.get('codec_name')}"
        if int(v.get("has_b_frames") or 0) > 0:
            # CR-052's HEVC takes (2026-11-23): with reordered frames, ffmpeg's -ss seek in a copied master lands up to 3
            # frames late on the 2-3 frames before each keyframe (fastrender.reader, headroom_check.decode), where the
            # re-encoded master's closed GOPs land exactly: test renders and head checks would differ, so re-encode
            return None, f"{name}: reordered frames (B-frames): a copied master seeks differently before each keyframe"
        if not f["cfr"]:
            return None, (f"{name}: {f['n']} frames in the file but {f['R']} by its length" if f["n"] != f["R"] else
                          f"{name}: variable frame timing (frames off their 1/30 s slots)") + " (the re-encode re-times it)"
        k = {"vcodec": v.get("codec_name"), "profile": v.get("profile"), "pix_fmt": v.get("pix_fmt"), "coded": (v.get("width"), v.get("height")),
             "tb": v.get("time_base"), "rot": rot, "extradata": v.get("extradata_hash"), "field_order": v.get("field_order"),
             "acodec": a.get("codec_name"), "rate": a.get("sample_rate"), "ch": a.get("channels")}
        if keys is None:
            keys = k
        elif k != keys:
            diff = [f"{x} {keys[x]} vs {k[x]}" for x in k if k[x] != keys[x]]
            return None, f"{name} differs from {first}: {'; '.join(diff)[:200]}"
        plan.append({"path": f["path"], "frames": f["n"], "dur": f["dur"], "packets": f["packets"], "tag": f["tag"]})
    return plan, None


def audio_filter(info):
    # Each take: audio padded to its true start (first_pts=0 fills the late start with silence), padded or cut to exactly
    # the picture's length, so every take joins frame-exact and in sync. The same chain on both ways.
    return "".join(f"[{i}:a:0]aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo,apad,atrim=end={x['frames'] / 30:.6f},asetpts=PTS-STARTPTS[a{i}];"
                   for i, x in enumerate(info))


def make_copy(plan, info, out):
    """Pictures joined as they are; sound as before. Returns None when the master checks out, else why not."""
    lst = out + ".concat.txt"
    with open(lst, "w", encoding="utf-8") as fh:
        fh.write("ffconcat version 1.0\n")
        for x in info:                     # each take lasts exactly its frames / 30, so the next one starts on its frame
            fh.write(f"file '{os.path.abspath(os.path.join(JOB, x['take'])).replace(chr(92), '/').replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'\n"
                     f"duration {x['frames'] / 30:.9f}\n")
    n = len(info)
    # 1) the sound: the very same inputs and filter chain as the re-encode (no -copyts there, so every take's timestamps are
    #    read exactly as before), into a PCM wav
    wav = out + ".audio.wav"
    fil = audio_filter(info) + "".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[a]"
    r = subprocess.run(["ffmpeg", "-v", "error", "-y"] + sum([["-i", os.path.join(JOB, k)] for k in TAKES], [])
                       + ["-filter_complex", fil, "-map", "[a]", "-c:a", "pcm_s16le", wav], capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        return f"ffmpeg (sound) failed: {(r.stderr or '').strip()[-200:]}"
    # 2) the pictures copied through the concat demuxer, with the sound. -copyts keeps the takes' own frame times: without it
    #    ffmpeg shifts the whole picture by the first take's B-frame delay (43 ms on CR-052's HEVC takes, 2026-11-23).
    #    setts puts every frame exactly on its 1/30 s slot (time base 1/15360, as the re-encoded master has): an iPhone
    #    take's frame times wander a few ms (CR-052: up to 8 ms), and a frame 3 ms late would show a frame late wherever a
    #    tool or CapCut asks for "the frame at f / 30". Only the time stamps change; every picture packet is the take's own.
    tag = plan[0]["tag"] if plan[0]["tag"] in ("hvc1", "hev1", "avc1") else None
    cmd = (["ffmpeg", "-v", "error", "-y", "-copyts", "-f", "concat", "-safe", "0", "-i", lst, "-i", wav,
            "-map", "0:v:0", "-map", "1:a:0", "-c", "copy",
            "-bsf:v", "setts=pts=round(PTS*TB*30)/(TB*30):dts=round(DTS*TB*30)/(TB*30):time_base=1/15360"]
           + (["-tag:v", tag] if tag else []) + ["-f", "mov", out])
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    for p in (lst, wav):
        try:
            os.remove(p)
        except OSError:
            pass
    if r.returncode != 0 or not os.path.exists(out):
        return f"ffmpeg (join) failed: {(r.stderr or '').strip()[-200:]}"
    # 1. packet for packet: the master's pictures are the takes' pictures, in order, none lost or doubled
    got = packet_times(out)
    want = [h for x in plan for _, h in x["packets"]]
    if [h for _, h in got] != want:
        return f"picture packets differ from the takes' ({len(got)} vs {len(want)})"
    # 2. every frame on its own slot across the whole master, and each take starting on its own first frame
    if not on_slots([t for t, _ in got], exact=True):
        return "master frames not exactly on their 1/30 s slots"
    if frames(out) != sum(x["frames"] for x in info) or abs(probe(out)[0] - sum(x["frames"] for x in info) / 30) > 0.0005:
        return "master length is not its frames / 30"
    rot = rotation(stream_info(out)[0] or {})
    if rot != rotation(stream_info(plan[0]["path"])[0]):
        return f"rotation flag {rot} in the master, not the takes'"
    # 3. decodes cleanly across every join (half a second either side; hardware decode as the render tools use it)
    for x in info[1:]:
        t0 = max(0.0, x["start_f"] / 30 - 0.5)
        r = subprocess.run(["ffmpeg", "-v", "error", "-hwaccel", "auto", "-ss", f"{t0:.3f}", "-t", "1.0", "-i", out, "-map", "0:v:0",
                            "-f", "framemd5", "-"], capture_output=True, text=True, errors="replace")
        nfr = sum(1 for l in r.stdout.splitlines() if l and not l.startswith("#"))
        if r.returncode != 0 or (r.stderr or "").strip() or nfr < 29:
            return f"decode check at the join to {x['take']}: {nfr} frames, {(r.stderr or '').strip()[:160]}"
    # 4. seeks land where they land in a re-encoded master: frame f read the way fastrender.reader reads it (-hwaccel auto,
    #    -ss f/30) is frame f of a straight read, on the 3 frames before keyframes and around the joins
    keys = sorted(round(tt * 30) for tt in keyframe_times(out))
    probe_f = sorted({g for kf in keys[1:7] + [x["start_f"] for x in info[1:]] for g in (kf - 3, kf - 2, kf - 1, kf, kf + 1) if 0 <= g < sum(x["frames"] for x in info)})
    bad = seek_mismatch(out, probe_f, keys)
    if bad:
        return f"a seek lands off its frame at {bad[:5]}"
    return None


def keyframe_times(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags", "-of", "csv=p=0", p],
                       capture_output=True, text=True, errors="replace")
    return [float(l.split(",")[0]) for l in r.stdout.split() if "," in l and "K" in l.split(",")[1] and l.split(",")[0] not in ("", "N/A")]


def seek_mismatch(p, fs, keys):
    """The frames among fs whose seek-read (as the readers do it: -hwaccel auto, -ss with 3 decimals, the first frame at or
    after that time) is not that frame of a straight read from the keyframe before it (small grey frames, md5 each)."""
    import math

    def grab(ss, n):
        return subprocess.run(["ffmpeg", "-v", "error", "-hwaccel", "auto", "-ss", ss, "-i", p, "-frames:v", str(n), "-r", "30",
                               "-vf", "scale=64:-2,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    one = len(grab("0", 1))
    if not one:
        return ["no frame read"]
    bad = []
    for f in fs:
        t = round(f / 30, 3)
        e = math.ceil(t * 30 - 1e-6)         # frame 2 -> 0.067 s -> frame 3, in a re-encoded master too
        k = max([0] + [x for x in keys if x <= e])
        # starts on keyframe k itself (a time just at or under k / 30, so -r 30 keeps it on its own slot), then straight on
        ref = grab(f"{math.floor(k / 30 * 10000) / 10000:.4f}", e - k + 1)
        got = grab(f"{t:.3f}", 1)
        if len(ref) != (e - k + 1) * one or got != ref[-one:]:
            bad.append(f)
    return bad


def make_reencode(info, out):
    fil = "".join(f"[{i}:v:0]scale=1080:1920:flags=lanczos,setsar=1,fps=30,trim=end_frame={x['frames']},setpts=PTS-STARTPTS[v{i}];"
                  for i, x in enumerate(info))
    fil += audio_filter(info)
    fil += "".join(f"[v{i}][a{i}]" for i in range(len(TAKES))) + f"concat=n={len(TAKES)}:v=1:a=1[v][a]"
    enc = ["-c:v", "h264_qsv", "-global_quality", "16", "-g", "30"] if FR.qsv_encode() else ["-c:v", "libx264", "-preset", "fast", "-crf", "14", "-g", "30", "-pix_fmt", "yuv420p"]
    cmd = ["ffmpeg", "-v", "error", "-y"] + sum([["-i", os.path.join(JOB, k)] for k in TAKES], []) + ["-filter_complex", fil, "-map", "[v]", "-map", "[a]", *enc, "-c:a", "pcm_s16le", out]
    subprocess.run(cmd, check=True)


t0 = time.time()
facts = [take_facts(os.path.join(JOB, k)) for k in TAKES]
plan, why = (None, "--reencode") if FORCE_REENCODE else copy_plan(facts)
info, t = [], 0
for k, f in zip(TAKES, facts):
    dur, aoff = probe(os.path.join(JOB, k))
    # frames as the fps=30 filter gives them: the packet count when every frame is on its slot (provably the same number,
    # without frames30's decode pass: half of a re-encode's time on CR-052's takes), else counted through the filter
    n30 = f["n"] if f.get("cfr") else frames30(os.path.join(JOB, k), dur)
    info.append({"take": k, "start_s": round(t / 30, 4), "start_f": t, "frames": n30, "audio_offset_s": round(aoff, 4)})
    t += n30
mode = None
if plan:
    tmp = os.path.join(JOB, "master.copy_tmp.mov")
    bad = make_copy(plan, info, tmp)
    if bad is None:
        os.replace(tmp, OUT)
        mode = "copy"
    else:
        why = f"copy join failed its check ({bad})"
        try:
            os.remove(tmp)
        except OSError:
            pass
if mode is None:
    print(f"make_master: re-encoding ({why})", flush=True)
    make_reencode(info, OUT)
    mode = "QSV" if FR.qsv_encode() else "libx264"
else:
    print("make_master: joined without re-encoding (every take the same format, every frame on its 1/30 s slot)", flush=True)
got = frames(OUT)
vd, ao = probe(OUT)
json.dump(info, open(os.path.join(AN, "takes.json"), "w"), indent=1)
for i in info:
    print(f'{i["take"]:50} starts {i["start_s"]:8.3f} s (frame {i["start_f"]}), {i["frames"]} frames, source audio offset {i["audio_offset_s"]:+.3f} s')
ok = got == t and abs(ao) < .001
print("master frames", got, "expected", t, "| audio starts", f"{ao:+.3f} s from picture", "| OK" if ok else "| MISMATCH", "|", mode, round(time.time() - t0), "s")
