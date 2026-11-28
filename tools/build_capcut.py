"""Build the editable CapCut project for C-68 from the same plan as the MP4s: BODY, H1 and H2 timelines."""
import os, subprocess, json, sys

JOB, DEO, RENDER = sys.argv[1], sys.argv[2], sys.argv[3]
sys.argv = ["render", JOB, DEO]
g = {}
exec(open(RENDER, encoding="utf-8").read().split("def reader")[0], g)
camera, cut, BR, CAPS, HOOKS, N, HOOK_F, FPS, SW, SH, MAIN, ED = (g[k] for k in ("camera", "cut", "BR", "CAPS", "HOOKS", "N", "HOOK_F", "FPS", "SW", "SH", "MAIN", "ED"))

CP = os.path.expanduser("~/.claude/skills/manly-ad-standards/scripts/capcut_preset")
sys.path[:0] = [CP, os.path.dirname(CP)]
import manly_config as MC
import capcut_lib as C
from write_project import write_project_multi

NAME = "Oct26_C-68 Creator B v1"
if MC.capcut_running(): sys.exit("Quit CapCut first.")
if os.path.exists(os.path.join(C.ROOT, NAME)): sys.exit("refusing to overwrite " + NAME)
AUDIO = ED + r"\final_audio.wav"
for p in (MAIN, DEO, AUDIO, *[B["file"] for B in BR.values()]):
    if not os.path.isfile(p): sys.exit("missing " + p)
S = C.S
us = lambda f: int(round(f / FPS * S))


def kf(prop, pts):
    return {"id": C.U(), "material_id": "", "property_type": prop, "keyframe_list": [
        {"curveType": "Line", "graphID": "", "id": C.U(), "left_control": {"x": 0.0, "y": 0.0}, "right_control": {"x": 0.0, "y": 0.0},
         "time_offset": t, "values": [v]} for t, v in pts]}


def rotated(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream_side_data=rotation", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    return any(c in r for c in ("90",))


ROT = {p: rotated(p) for p in {MAIN, DEO, *[B["file"] for B in BR.values()]}}


def place(track, path, start, dur, src, samples):
    """samples: (offset_us, zoom, crop_cx, crop_cy) in the 1620x2880 working frame."""
    conv = [(t, z, (.5 - cx / SW) * 2 * z, (cy / SH - .5) * 2 * z) for t, z, cx, cy in samples]
    C.vseg(track, path, start, dur, src_in=src, scale=conv[0][1], pos=(conv[0][2], conv[0][3]), volume=0.0)
    m = C.M["videos"][-1]
    if ROT[path] and m["width"] > m["height"]:
        m["width"], m["height"] = m["height"], m["width"]
    s = C.tracks[track]["segments"][-1]
    s["uniform_scale"] = {"on": True, "value": 1.0}
    s["common_keyframes"] = [kf("KFTypeScaleX", [(t, z) for t, z, _, _ in conv]),
                             kf("KFTypePositionX", [(t, x) for t, _, x, _ in conv]),
                             kf("KFTypePositionY", [(t, y) for t, _, _, y in conv])]


def timeline(name, f0, f1, hook):
    C.init(name)
    for c in cut:
        a, n = c["tl_f"], c["f_out"] - c["f_in"]
        if a + n <= f0 or a >= f1: continue
        idx = sorted(set(list(range(0, n, 30)) + [n - 1]))
        place("A-ROLL", MAIN, us(a - f0), us(n), int(c["src_in"] * S),
              [(us(i), *camera(a + i, c["src_in"] + i / FPS)) for i in idx])
    for B in BR.values():
        if B["e"] <= f0 or B["a"] >= f1: continue
        z0, z1 = B["z"]
        pts = []
        for t, z in ((0, z0), (us(B["e"] - B["a"] - 1), z1)):
            wv, hv = SW / z, SH / z
            pts.append((t, z, min(max(B["c"][0] * SW, wv / 2), SW - wv / 2), min(max(B["c"][1] * SH, hv / 2), SH - hv / 2)))
        place("B-ROLL", B["file"], us(B["a"] - f0), us(B["e"] - B["a"]), int(B["src"] * S), pts)
    for a, b, lines in CAPS:
        fa, fb = round(a * FPS), round(b * FPS)
        if fb <= f0 or fa >= f1: continue
        C.tseg("CAPTIONS", "caption_system9", "\n".join(lines), us(fa - f0), us(fb - fa), y=-0.24)
    if hook:
        C.tseg("HOOK", "hook_redbox", HOOKS[hook], 0, us(HOOK_F), y=0.62)
    C.aseg("VO", AUDIO, 0, us(f1 - f0), volume=1.0, src_in=us(f0))
    order = ["A-ROLL", "B-ROLL", "CAPTIONS", "HOOK", "VO"]
    C.d["tracks"] = [C.tracks[k] for k in order if k in C.tracks]
    total = us(f1 - f0)
    C.d["duration"] = total
    print(name, {k: len(C.tracks[k]["segments"]) for k in order if k in C.tracks}, round(total / S, 2), "s")
    return (name, C.d, total)


built = [timeline("H1", 0, N, "H1"), timeline("H2", 0, N, "H2"), timeline("BODY", HOOK_F, N, None)]
print("OUT", write_project_multi(C, NAME, built))
