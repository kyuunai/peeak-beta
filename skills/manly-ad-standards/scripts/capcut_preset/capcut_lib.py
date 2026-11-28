"""Shared CapCut draft helpers (from the proven CR-020 builder). Import after setting globals via init()."""
import copy, json, os, shutil, subprocess, sys, time, uuid
sys.path.insert(0, os.path.expanduser("~/.claude/skills/manly-ad-standards/scripts")); import manly_config as MC
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = MC.CAPCUT_DRAFTS
SKEL = os.path.join(HERE, "skeleton")
S = 1_000_000
U = lambda: str(uuid.uuid4()).upper()
T = json.load(open(os.path.join(SKEL, "templates.json")))
MAC_FONT = "/Applications/CapCut.app/Contents/Resources/Font/SystemFont/en.ttf"
def _font():
    """CapCut's own default font on this PC. The templates were captured on a Mac, so their path doesn't exist on Windows."""
    if not MC.IS_WIN: return MAC_FONT
    import glob
    found = sorted(glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "CapCut", "Apps", "*", "Resources", "Font", "SystemFont", "en.ttf")))
    return found[-1].replace("\\", "/") if found else MAC_FONT
TP = json.loads(open(os.path.join(HERE, "templates_text_photo.json"), encoding="utf-8").read().replace(MAC_FONT, _font()))
d = M = None; tracks = {}
def init(name):
    global d, M, tracks
    base = json.load(open(os.path.join(SKEL, "project", "draft_info_base.json")))
    d = copy.deepcopy(base); tracks = {}
    d.update({"id": U(), "name": name, "fps": 30.0, "canvas_config": {"ratio": "9:16", "width": 1080, "height": 1920, "background": None}})
    for k in d["materials"]: d["materials"][k] = []
    M = d["materials"]
    return d
def probe(f):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=codec_type,width,height", "-of", "json", f], capture_output=True, text=True).stdout)
    v = next((s for s in j.get("streams", []) if s["codec_type"] == "video"), None)
    a = any(s["codec_type"] == "audio" for s in j.get("streams", []))
    dur = int(float(j.get("format", {}).get("duration", 0) or 0) * S)
    return dur, (v or {}).get("width", 1080), (v or {}).get("height", 1920), a


def track(kind, name, tmpl_key):
    if name not in tracks:
        tr = copy.deepcopy(T[tmpl_key]) if tmpl_key in T else {"type": kind, "flag": 0, "attribute": 0}
        tr.update({"id": U(), "type": kind, "name": name, "is_default_name": False, "segments": []})
        tracks[name] = tr
    return tracks[name]

def extras(kind):
    refs = []
    for k, tmpl in T[kind + "_extras"].items():
        e = copy.deepcopy(tmpl); e["id"] = U(); M.setdefault(k, []).append(e); refs.append(e["id"])
    return refs

def vseg(trackname, path, start, dur, src_in=0, scale=None, pos=(0.0, 0.0), visible=True, volume=0.0):
    fdur, w, h, has_a = probe(path)
    photo = os.path.splitext(path)[1].lower() in (".png", ".jpg", ".jpeg", ".webp")
    mid = U()
    m = copy.deepcopy(T["video_material"])
    m.update({"id": mid, "path": path, "media_path": "", "width": w, "height": h, "has_audio": has_a and not photo,
              "material_name": os.path.basename(path), "local_material_id": "", "material_id": "", "local_id": "",
              "unique_id": "", "category_name": "local", "type": "photo" if photo else "video",
              "duration": 10800000000 if photo else fdur,
              "crop": {"upper_left_x": 0.0, "upper_left_y": 0.0, "upper_right_x": 1.0, "upper_right_y": 0.0,
                       "lower_left_x": 0.0, "lower_left_y": 1.0, "lower_right_x": 1.0, "lower_right_y": 1.0},
              "crop_ratio": "free", "crop_scale": 1.0})
    M["videos"].append(m)
    if not photo:
        src_in = min(src_in, max(0, fdur - dur))
        dur = min(dur, fdur - src_in)
    if scale is None:  # cover the 9:16 frame (landscape stock fills height instead of letterboxing)
        fit_h = 1080 * h / w
        scale = max(1.0, 1920 / fit_h)
    s = copy.deepcopy(T["video_segment"])
    s.update({"id": U(), "material_id": mid, "extra_material_refs": extras("video"),
              "source_timerange": {"start": src_in, "duration": dur}, "target_timerange": {"start": start, "duration": dur},
              "render_timerange": {"start": 0, "duration": 0}, "speed": 1.0, "volume": volume,
              "last_nonzero_volume": 1.0, "keyframe_refs": [], "common_keyframes": [], "reverse": False,
              "visible": visible, "render_index": 0, "track_render_index": 0, "raw_segment_id": "", "group_id": "",
              "desc": ""})
    s["clip"] = {"scale": {"x": scale, "y": scale}, "rotation": 0.0, "transform": {"x": pos[0], "y": pos[1]},
                 "flip": {"vertical": False, "horizontal": False}, "alpha": 1.0}
    track("video", trackname, "video_track")["segments"].append(s)
    return dur

def aseg(trackname, path, start, dur, volume=1.0, src_in=0):
    fdur, _, _, _ = probe(path)
    dur = min(dur, max(0, fdur - src_in))
    mid = U()
    m = copy.deepcopy(T["audio_material"])
    m.update({"id": mid, "path": path, "name": os.path.basename(path), "duration": fdur, "category_name": "local",
              "type": "extract_music", "unique_id": "", "wave_points": []})
    M["audios"].append(m)
    s = copy.deepcopy(T["audio_segment"])
    s.update({"id": U(), "material_id": mid, "extra_material_refs": extras("audio"),
              "source_timerange": {"start": src_in, "duration": dur}, "target_timerange": {"start": start, "duration": dur},
              "render_timerange": {"start": 0, "duration": 0}, "speed": 1.0, "volume": volume,
              "last_nonzero_volume": volume, "keyframe_refs": [], "common_keyframes": [], "reverse": False,
              "visible": True, "render_index": 0, "track_render_index": 0, "raw_segment_id": "", "group_id": "", "desc": ""})
    track("audio", trackname, "audio_track")["segments"].append(s)

def tseg(trackname, style, text, start, dur, visible=True, y=None):
    tp = TP["texts"][style]
    m = copy.deepcopy(tp["material"]); m["id"] = U()
    c = json.loads(m["content"])
    st = c["styles"][0]; st["range"] = [0, len(text)]
    c["styles"] = [st]; c["text"] = text
    m["content"] = json.dumps(c, ensure_ascii=False)
    for k in ("words", "current_words"):
        if k in m: m[k] = {"start_time": [], "end_time": [], "text": []} if isinstance(m[k], dict) else []
    M.setdefault("texts", []).append(m)
    refs = []
    for k, lst in tp["extras"].items():
        for e in lst:
            e = copy.deepcopy(e); e["id"] = U(); M.setdefault(k, []).append(e); refs.append(e["id"])
    s = copy.deepcopy(tp["segment"])
    s.update({"id": U(), "material_id": m["id"], "extra_material_refs": refs, "keyframe_refs": [], "common_keyframes": [],
              "source_timerange": None, "target_timerange": {"start": start, "duration": dur},
              "render_timerange": {"start": 0, "duration": 0}, "visible": visible, "raw_segment_id": "", "group_id": ""})
    if y is not None:
        s["clip"]["transform"]["y"] = y
    if trackname not in tracks:
        tr = copy.deepcopy(tp["track"]); tr.update({"id": U(), "name": trackname, "is_default_name": False, "segments": []})
        tracks[trackname] = tr
    tracks[trackname]["segments"].append(s)

