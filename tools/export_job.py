r"""Mux the rendered videos with slices of the final audio into test or final MP4s, and check them.

usage: export_job.py <job folder> <out folder> <title> [test]
With "test", writes test_H1.mp4 and test_H2.mp4 into <job>\_edit. Otherwise writes FULL under <out folder> (FULL only since 2026-11-19, user: "the full folder is the only one"; set MANLY_EXPORT_PARTS=1 to also write BODY and HOOKS when the user asks for them).
Paths use the \\?\ prefix, so long titles cannot break a move or copy (see the C-68 entry in the errors log).
"""
import glob, json, os, re, subprocess, sys

JOB, OUT, TITLE = sys.argv[1:4]
TEST = len(sys.argv) > 4 and sys.argv[4] == "test"
ED = os.environ.get("MANLY_EDIT_DIR") or os.path.join(JOB, "_edit")   # C-80 v2: a second version renders into its own _edit_v2
SUF = os.environ.get("MANLY_SUFFIX", "")   # e.g. "_v2", added at the end of every file name
HN = (lambda h: h.lower()) if os.environ.get("MANLY_LOWER_HOOKS") else (lambda h: h)   # the reviewer's names use h1/h2/h3
BIN = os.path.dirname(glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_*\ffmpeg-*-full_build\bin\ffmpeg.exe"))[0])
FF, FP = os.path.join(BIN, "ffmpeg.exe"), os.path.join(BIN, "ffprobe.exe")
FPS = 30
plan = json.load(open(os.path.join(ED, "plan.json"), encoding="utf-8"))
N, BODY = plan["N"], plan["body_f"]
HR = plan["hook_range"]
L = lambda p: "\\\\?\\" + os.path.abspath(p)
AUD = os.path.join(ED, "final_audio.wav")


def audio(path, ranges):
    flt = "".join(f"[0:a]atrim=start={a / FPS:.6f}:end={b / FPS:.6f},asetpts=PTS-STARTPTS[a{i}];" for i, (a, b) in enumerate(ranges))
    flt += "".join(f"[a{i}]" for i in range(len(ranges))) + f"concat=n={len(ranges)}:v=0:a=1[o]"
    subprocess.run([FF, "-v", "error", "-y", "-i", AUD, "-filter_complex", flt, "-map", "[o]", "-c:a", "pcm_s16le", path], check=True)


MUSIC = os.environ.get("MANLY_MUSIC")   # CR-071 (2026-11-16): "<file>|<dB under the voice>", soft music under the voice, mixed per file
_MLUFS = {}


def music_mix(path):
    """Lays the music under one exported file from its own start (so every hook, body and full ad begins the music cleanly),
    at <dB> below the -14 LUFS voice, 0.4 s fade in, 0.8 s fade out at the end, limited at -1.5 dBTP."""
    f, rel = MUSIC.rsplit("|", 1)
    if f not in _MLUFS:
        r = subprocess.run([FF, "-hide_banner", "-i", f, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
        _MLUFS[f] = float(re.search(r"I:\s+(-?[\d.]+) LUFS", r[r.rfind("Summary:"):]).group(1))
    gain = -14 + float(rel) - _MLUFS[f]
    dur = float(json.loads(subprocess.run([FP, "-v", "error", "-show_entries", "format=duration", "-of", "json", path], capture_output=True, text=True).stdout)["format"]["duration"])
    tmp = path[:-4] + "_m.wav"
    flt = (f"[1:a]aresample=44100,aformat=channel_layouts=mono,volume={gain:.2f}dB,afade=t=in:st=0:d=0.4,afade=t=out:st={max(0, dur - .8):.3f}:d=0.8[m];"
           f"[0:a]aformat=channel_layouts=mono[v];[v][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.84:level=0[o]")
    subprocess.run([FF, "-v", "error", "-y", "-i", path, "-stream_loop", "-1", "-i", f, "-filter_complex", flt, "-map", "[o]", "-t", f"{dur:.6f}", "-c:a", "pcm_s16le", tmp], check=True)
    os.replace(tmp, path)


def mux(videos, ranges, out):
    a = os.path.join(ED, "tmp_a.wav")
    audio(a, ranges)
    if MUSIC:
        music_mix(a)
    lst = os.path.join(ED, "tmp_list.txt")
    open(lst, "w", encoding="utf-8").write("".join(f"file '{v.replace(chr(92), '/')}'\n" for v in videos))
    os.makedirs(L(os.path.dirname(out)), exist_ok=True)
    subprocess.run([FF, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-i", a, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2", "-movflags", "+faststart", L(out)], check=True)
    os.remove(a); os.remove(lst)


def check(p):
    d = json.loads(subprocess.run([FP, "-v", "error", "-show_entries", "stream=codec_name,width,height,pix_fmt,r_frame_rate,sample_rate,channels:format=duration,bit_rate", "-of", "json", L(p)], capture_output=True, text=True).stdout)
    r = subprocess.run([FF, "-hide_banner", "-i", L(p), "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    s = r[r.rfind("Summary:"):]
    i = re.search(r"I:\s+(-?[\d.]+) LUFS", s).group(1)
    t = re.search(r"Peak:\s+(-?[\d.]+) dBFS", s).group(1)
    v = d["streams"][0]
    print(os.path.basename(os.path.dirname(p))[:6], p[-10:], f'{float(d["format"]["duration"]):.2f}s', v["codec_name"], f'{v["width"]}x{v["height"]}', v["pix_fmt"], v["r_frame_rate"], f"{i} LUFS", f"peak {t} dB", len(p), "chars")


B, rb = os.path.join(ED, "v_body.mp4"), (BODY, N)
hk = {h: (os.path.join(ED, f"v_{h}.mp4"), tuple(r)) for h, r in HR.items()}
if TEST:
    jobs = [([v, B], [r, rb], os.path.join(ED, f"test_{h}.mp4")) for h, (v, r) in hk.items()]
else:
    jobs = [([v, B], [r, rb], os.path.join(OUT, "FULL", f"{TITLE}_{HN(h)}{SUF}.mp4")) for h, (v, r) in hk.items()]
    if os.environ.get("MANLY_EXPORT_PARTS"):   # BODY and HOOKS only on request (FULL only since 2026-11-19)
        jobs.append(([B], [rb], os.path.join(OUT, "BODY", TITLE + "_body" + SUF + ".mp4")))
        jobs += [([v], [r], os.path.join(OUT, "HOOKS", f"{TITLE}_{HN(h)}{SUF}.mp4")) for h, (v, r) in hk.items()]
for v, a, o in jobs:
    if not TEST and os.path.exists(L(o)):
        sys.exit("refusing to overwrite " + o)
    mux(v, a, o)
    check(o)
