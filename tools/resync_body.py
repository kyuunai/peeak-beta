r"""Put every A-roll piece of a hand-edited CapCut BODY timeline back under its own VO clip, then render that timeline.

Made for C-54 (2026-11-09): the reviewer's BODY kept the VO clips in voice order but moved the A-roll segments, so the
mouth showed a different line than the voice. Each A-roll piece is one whole cut-list segment, so it goes back to the
spot of the VO clip cut from the same source moment, keeping its own framing and keyframes. B-roll, captions and audio
are left exactly as the reviewer had them.

usage:
  resync_body.py <job> <project> check            list each VO clip and the A-roll piece that belongs under it
  resync_body.py <job> <project> fix              back up and rewrite the BODY timeline in sync (CapCut must be closed)
  resync_body.py <job> <project> still <sec> <o>  one frame of the (fixed) timeline as a PNG, for checking framing
  resync_body.py <job> <project> render <out>     render the BODY timeline picture + captions (no audio) to <out>
"""
import json, os, shutil, subprocess, sys, time
import cv2
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fastrender as FAST
from PIL import Image, ImageDraw, ImageFilter, ImageFont

JOB, PROJ, MODE = sys.argv[1], sys.argv[2], sys.argv[3]
AN, ED = os.path.join(JOB, "_analysis"), os.path.join(JOB, "_edit")
DRAFTS = os.path.join(os.environ["LOCALAPPDATA"], "CapCut", "User Data", "Projects", "com.lveditor.draft")
P = os.path.join(DRAFTS, PROJ)
lay = json.load(open(os.path.join(P, "timeline_layout.json"), encoding="utf-8"))["dockItems"][0]
TID = dict(zip(lay["timelineNames"], lay["timelineIds"]))["BODY"]
DC = os.path.join(P, "Timelines", TID, "draft_content.json")
FPS, W, H = 30, 1080, 1920
S = 10 ** 6
HANDLE = 0.5

d = json.load(open(DC, encoding="utf-8"))
mats = {m["id"]: m for v in d["materials"].values() if isinstance(v, list) for m in v if isinstance(m, dict) and "id" in m}
# Older projects (C-84/C-88, 2026-11-06/07) still point at D:/WORK/MANLY CONTENTS; the library is now on the PHAT BOI drive
# with new folder and file names, but every clip keeps its ID (P1492, S0433, ...). Find a moved clip by its ID, in memory only.
_LIB = next((f"{c}:/MANLY CONTENTS" for c in "DEFGHIJKLMNOPQRSTUVWXYZ" if os.path.isdir(f"{c}:/MANLY CONTENTS/01 MANLY PRODUCT")), None)
for _m in mats.values():
    _p = _m.get("path") or ""
    if _p and not os.path.isfile(_p) and _LIB:
        _id = os.path.splitext(os.path.basename(_p))[0].split("_")[-1]
        _hit = [os.path.join(r, f) for r, _, fs in os.walk(_LIB) for f in fs if os.path.splitext(f)[0].endswith("_" + _id)]
        if len(_hit) == 1:
            _m["path"] = _hit[0].replace("\\", "/")
trk = {}
for t in d["tracks"]:
    trk.setdefault(t["type"], []).append(t)
VID = trk["video"]          # [0] A-roll, [1] B-roll
AROLL, BROLL = VID[0], VID[1] if len(VID) > 1 else {"segments": []}
VO = trk["audio"][0]
cut = {c["n"]: c for c in json.load(open(os.path.join(AN, "cutlist.json")))}
name = lambda s: os.path.basename(mats[s["material_id"]].get("path", ""))
rng = lambda s, k: (s[k]["start"], s[k]["start"] + s[k]["duration"])


def match():
    """For each VO clip: its master-source start, and the A-roll piece that was cut from the same moment."""
    out, used = [], set()
    for a in VO["segments"]:
        n = os.path.splitext(name(a))[0]
        c = cut[n]
        head = c["src_in"] - max(0.0, c["src_in"] - HANDLE)
        src = c["src_in"] - head + a["source_timerange"]["start"] / S
        hit = [i for i, v in enumerate(AROLL["segments"])
               if abs(v["source_timerange"]["start"] / S - src) < .02 and abs(v["target_timerange"]["duration"] - a["target_timerange"]["duration"]) < 20000]
        if len(hit) != 1 or hit[0] in used:
            raise SystemExit(f"{n}: no single A-roll piece from source {src:.3f} s ({hit})")
        used.add(hit[0])
        out.append((a, hit[0], src))
    if len(used) != len(AROLL["segments"]):
        raise SystemExit("A-roll pieces left without a VO clip: " + str(sorted(set(range(len(AROLL["segments"]))) - used)))
    return out


if MODE in ("check", "fix"):
    moved = 0
    for a, i, src in match():
        v = AROLL["segments"][i]
        ok = abs(v["target_timerange"]["start"] - a["target_timerange"]["start"]) < 20000
        moved += not ok
        print(f"{name(a):9s} VO {a['target_timerange']['start'] / S:7.3f}-{sum(rng(a, 'target_timerange')) / 2 / S * 0 + rng(a, 'target_timerange')[1] / S:7.3f}"
              f"  picture now at {v['target_timerange']['start'] / S:7.3f}  {'in sync' if ok else 'OUT OF SYNC'}")
    print(moved, "of", len(AROLL["segments"]), "A-roll pieces out of sync")
    if MODE == "fix" and moved:
        bk = os.path.join(ED, "capcut_backup_before_resync_" + time.strftime("%Y-%m-%d_%H%M"))
        os.makedirs(bk, exist_ok=True)
        for f in ("draft_content.json", "draft_content.json.bak"):
            if os.path.isfile(os.path.join(os.path.dirname(DC), f)):
                shutil.copy2(os.path.join(os.path.dirname(DC), f), os.path.join(bk, f))
        new = []
        for a, i, src in match():
            v = AROLL["segments"][i]
            v["target_timerange"]["start"] = a["target_timerange"]["start"]
            v["target_timerange"]["duration"] = a["target_timerange"]["duration"]
            v["source_timerange"]["duration"] = a["target_timerange"]["duration"]
            new.append(v)
        AROLL["segments"] = new
        txt = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
        for f in ("draft_content.json", "draft_content.json.bak"):
            open(os.path.join(os.path.dirname(DC), f), "w", encoding="utf-8").write(txt)
        print("BODY timeline rewritten in sync; old files in", bk)
    sys.exit()


# ---------- render the timeline as it stands ----------
def kf_val(seg, prop, t_us, default):
    for k in seg.get("common_keyframes") or []:
        if k["property_type"] == prop and k["keyframe_list"]:
            L = sorted(k["keyframe_list"], key=lambda q: q["time_offset"])
            xs = [q["time_offset"] for q in L]; ys = [q["values"][0] for q in L]
            return float(np.interp(t_us, xs, ys))
    return default


def camera(seg, f):
    # Measured on the reviewer's C-54 export (ORB match, every shot within 0.001): CapCut read these keyframe offsets as
    # source-media time, so a piece cut from late in the take sits on its last keyframe value for its whole length.
    t = seg["source_timerange"]["start"] + f * S / FPS - seg["target_timerange"]["start"]
    cl = seg["clip"]
    z = kf_val(seg, "KFTypeScaleX", t, cl["scale"]["x"])
    px = kf_val(seg, "KFTypePositionX", t, cl["transform"]["x"])
    py = kf_val(seg, "KFTypePositionY", t, cl["transform"]["y"])
    return z, W * (.5 - px / (2 * z)), H * (.5 + py / (2 * z))  # inverse of build_capcut_seg.place()


def warp(fr, z, cx, cy):
    M = np.array([[z, 0, W / 2 - z * cx], [0, z, H / 2 - z * cy]], np.float32)
    return cv2.warpAffine(fr, M, (W, H), flags=cv2.INTER_LINEAR)


def covering(track, f):
    t = f * S / FPS + 1
    # hidden clips are not drawn (C-70: the reviewer hid two B-roll inserts instead of deleting them)
    return next((s for s in track["segments"] if s.get("visible", True) and rng(s, "target_timerange")[0] <= t < rng(s, "target_timerange")[1]), None)


NF = round(d["duration"] / S * FPS)


def spans(f0, f1):
    """Runs of frames shown from one segment: (segment, first frame, end frame)."""
    out = []
    for f in range(f0, f1):
        s = covering(BROLL, f) or covering(AROLL, f)
        if s is None:
            raise SystemExit(f"frame {f}: nothing on screen")
        if out and out[-1][0] is s:
            out[-1][2] = f + 1
        else:
            out.append([s, f, f + 1])
    return out


def src_time(s, f):
    return (s["source_timerange"]["start"] + f * S / FPS - s["target_timerange"]["start"]) / S


def render(f0, f1, path):
    o = FAST.writer(path, W, H, FPS)
    for s, a, b in spans(f0, f1):
        p = FAST.reader(mats[s["material_id"]]["path"], src_time(s, a), b - a, W, H, FPS)
        for f in range(a, b):
            fr = FAST.grab(p, W, H)
            if fr is None:
                raise SystemExit(f"short read {name(s)} at timeline frame {f}")
            if (s.get("clip") or {}).get("flip", {}).get("horizontal"):  # C-84/C-89: selfie takes are flipped in CapCut
                fr = fr[:, ::-1]
            o.stdin.write(np.ascontiguousarray(warp(fr, *camera(s, f))).tobytes())
        p.stdout.close(); p.wait()
    o.stdin.close(); o.wait()


# CapCut's own caption look (caption_system9: font en.ttf = Metropolis Medium, size 9, black border 0.08), fitted on the
# reviewer's C-54 export: 56 px, 4.5 px border, 60 px line pitch, block centred at y 1190.25 (transform y -0.24).
EN = os.path.join(os.environ["LOCALAPPDATA"], "CapCut", "Apps", "9.7.1.4203", "Resources", "Font", "SystemFont", "en.ttf")
CAP_Y, BAND, SS = 1000, 400, 4
FT = ImageFont.truetype(EN, 56 * SS)


def cap_img(lines):
    m = Image.new("L", (W * SS, BAND * SS), 0); st = Image.new("L", (W * SS, BAND * SS), 0)
    dm, ds = ImageDraw.Draw(m), ImageDraw.Draw(st)
    for i, l in enumerate(lines):
        cy = (1190.25 - CAP_Y + (i - (len(lines) - 1) / 2) * 60) * SS
        ds.text((W * SS / 2, cy), l, font=FT, fill=255, anchor="mm", stroke_width=round(4.5 * SS), stroke_fill=255)
        dm.text((W * SS / 2, cy), l, font=FT, fill=255, anchor="mm")
    m = np.asarray(m.resize((W, BAND), Image.BOX), np.float32) / 255
    st = np.asarray(st.resize((W, BAND), Image.BOX), np.float32) / 255
    a = st + m - st * m                      # white fill over a black border
    rgb = np.repeat((255 * m / np.maximum(a, 1e-4))[..., None], 3, 2)
    return rgb.astype(np.float32), a[..., None].astype(np.float32)


def captions():
    out = []
    for s in trk["text"][0]["segments"]:
        lines = json.loads(mats[s["material_id"]]["content"])["text"].split("\n")
        a, b = rng(s, "target_timerange")
        out.append((round(a / S * FPS), round(b / S * FPS), *cap_img(lines)))
    return out


if MODE == "worker":
    render(int(sys.argv[4]), int(sys.argv[5]), sys.argv[6])
elif MODE == "still":
    f = round(float(sys.argv[4]) * FPS)
    tmp = sys.argv[5] + ".mp4"
    render(f, f + 1, tmp)
    FAST.caption_pass_ff(tmp, sys.argv[5] + "_c.mp4", f, 1, captions(), CAP_Y, None, 0, W, H, FPS)
    subprocess.run([FAST.FFMPEG, "-v", "error", "-y", "-i", sys.argv[5] + "_c.mp4", "-frames:v", "1", sys.argv[5]], check=True)
    os.remove(tmp); os.remove(sys.argv[5] + "_c.mp4")
elif MODE == "render":
    out = sys.argv[4]
    t0 = time.time()
    cuts = [0]
    for k in (1, 2, 3):  # 4 chunks, split on segment edges
        want = NF * k // 4
        edges = sorted({round(rng(s, "target_timerange")[0] / S * FPS) for s in AROLL["segments"] + BROLL["segments"]})
        cuts.append(min(edges, key=lambda e: abs(e - want)))
    cuts.append(NF)
    parts = [out + f".part{i}.mp4" for i in range(4)]
    FAST.run_parallel([[sys.executable, "-I", "-X", "utf8", os.path.abspath(__file__), JOB, PROJ, "worker", str(a), str(b), q]
                       for a, b, q in zip(cuts, cuts[1:], parts)], limit=4)
    clean = out + ".clean.mp4"
    FAST.concat(parts, clean)
    for q in parts:
        os.remove(q)
    FAST.caption_pass_ff(clean, out, 0, NF, captions(), CAP_Y, None, 0, W, H, FPS)
    os.remove(clean)
    print("render done", NF, "frames in", round(time.time() - t0), "s")
