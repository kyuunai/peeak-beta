"""Build the "MANLY UGC PRESET" CapCut project: a beat-by-beat kit timeline (B-roll, overlays, text styles,
SFX, music) made from the lead's own most-used library assets, ready to Save as a Combination preset.

Method copied from the proven CR-020 builder: clean skeleton captured from the user's drafts, clips linked by
absolute path (never copied), new project folder only, root_meta_info.json backed up before registering.
Run with CapCut CLOSED.  python3 build_ugc_preset.py [selected.json] [project name]
"""
import copy, json, os, shutil, subprocess, sys, time, uuid
sys.path.insert(0, os.path.expanduser("~/.claude/skills/manly-ad-standards/scripts")); import manly_config as MC

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = MC.CAPCUT_DRAFTS
KIT = os.path.join(MC.need_library(), "_UGC PRESET KIT")
SEL = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "selected.json")
NAME = sys.argv[2] if len(sys.argv) > 2 else "MANLY UGC PRESET"
OUT = os.path.join(ROOT, NAME)
SKEL = os.path.join(HERE, "skeleton")
S = 1_000_000
U = lambda: str(uuid.uuid4()).upper()
NOW = int(time.time() * S)

if MC.capcut_running():
    sys.exit("CapCut is running - quit it first (it rewrites the project list on exit).")
if os.path.exists(OUT):
    sys.exit(f"refusing to overwrite existing {OUT}")

T = json.load(open(os.path.join(SKEL, "templates.json")))
TP = json.load(open(os.path.join(HERE, "templates_text_photo.json")))
base = json.load(open(os.path.join(SKEL, "project", "draft_info_base.json")))
sel = json.loads(open(SEL).read().replace("<MANLY_CONTENTS>", MC.LIBRARY))

def probe(f):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=codec_type,width,height", "-of", "json", f], capture_output=True, text=True).stdout)
    v = next((s for s in j.get("streams", []) if s["codec_type"] == "video"), None)
    a = any(s["codec_type"] == "audio" for s in j.get("streams", []))
    dur = int(float(j.get("format", {}).get("duration", 0) or 0) * S)
    return dur, (v or {}).get("width", 1080), (v or {}).get("height", 1920), a

d = copy.deepcopy(base)
tl_id = U()
d.update({"id": tl_id, "name": "UGC PRESET", "fps": 30.0,
          "canvas_config": {"ratio": "9:16", "width": 1080, "height": 1920, "background": None}})
for k in d["materials"]:
    d["materials"][k] = []
M = d["materials"]
tracks = {}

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

# ---------------- layout ----------------
BEATS = ["HOOK", "PROBLEM_SON", "PROBLEM_MOM", "VILLAIN", "MECHANISM", "PROOF", "PRODUCT", "SOLUTION_SON",
         "SOLUTION_MOM", "SOCIAL_PROOF", "OFFER"]
LABEL = {"HOOK": "HOOK 0-3s", "PROBLEM_SON": "PROBLEM - SON", "PROBLEM_MOM": "PROBLEM - MUM", "VILLAIN": "VILLAIN - BIG SOAP",
         "MECHANISM": "MECHANISM (CGI only)", "PROOF": "PROOF - real study", "PRODUCT": "REVEAL - only when VO says Manly",
         "SOLUTION_SON": "BENEFITS - SON", "SOLUTION_MOM": "BENEFITS - MUM", "SOCIAL_PROOF": "SOCIAL PROOF",
         "OFFER": "OFFER + CTA below"}
CLIP = 2 * S
by_beat = {}
for x in sel:
    by_beat.setdefault(x["beat"], []).append(x["path"])

t = 0
sections = []
# Hook: 3 s for the creator + hook box; no B-roll (the hook visual is the creator or a native clip)
sections.append(("HOOK", 0, 3 * S)); t = 3 * S
for b in BEATS[1:]:
    paths = by_beat.get(b, [])
    if not paths:
        continue
    st = t
    for p in paths:
        t += vseg("B-ROLL", p, t, CLIP, src_in=S // 2)
    sections.append((b, st, t - st))
TOTAL = t

# Main track placeholder (A-roll goes here)
os.makedirs(KIT, exist_ok=True)
ph = os.path.join(KIT, "A-ROLL_PLACEHOLDER.mp4")
if not os.path.exists(ph):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x202020:s=1080x1920:r=30:d=120",
                    "-vf", "drawtext=text='CREATOR A-ROLL':x=(w-tw)/2:y=(h-th)/2-40:fontsize=72:fontcolor=white@0.6,"
                           "drawtext=text='replace this track':x=(w-tw)/2:y=(h-th)/2+60:fontsize=44:fontcolor=white@0.4",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", ph], check=True)
d_main_dur = vseg("A-ROLL", ph, 0, TOTAL, scale=1.0, volume=0.0)

# Overlays: arrows / emoji / proof cards / gifts, placed in their beats
sec = {b: (s0, dd) for b, s0, dd in sections}
ov = by_beat.get("OVERLAY", [])
def at(beat, frac): s0, dd = sec[beat]; return s0 + int(dd * frac)
place = [("VILLAIN", 0.10, (0.25, 0.10), 0.35), ("VILLAIN", 0.55, (-0.30, 0.30), 0.22), ("PROBLEM_SON", 0.40, (0.30, -0.25), 0.20),
         ("SOLUTION_SON", 0.30, (0.30, -0.25), 0.20), ("PROOF", 0.10, (0.30, -0.30), 0.20)]
for p, (beat, frac, pos, sc) in zip(ov, place):
    if beat in sec:
        vseg("OVERLAYS", p, at(beat, frac), int(1.5 * S), scale=sc, pos=pos)
# Proof cards as PiP over the creator (photos in PROOF are placed on B-ROLL already; nothing else here)

# Safe-zone guide: full length, hidden (toggle the eye on to check framing)
for p in by_beat.get("GUIDE", []):
    vseg("GUIDE - safe zone (hidden)", p, 0, TOTAL, scale=1.0, visible=False)

# Text styles
tseg("HOOK BOX", "hook_redbox", "HOOK TEXT HERE - 5 TO 8 WORDS", 0, 3 * S)
cap_y = TP["texts"]["caption_whitebox"]["segment"]["clip"]["transform"]["y"]
tseg("CAPTIONS (styles)", "caption_whitebox", "caption style A - white box", 3 * S, 2 * S)
tseg("CAPTIONS (styles)", "caption_blackbox", "CAPTION STYLE B - BLACK BOX", 5 * S, 2 * S, y=cap_y)
tseg("CAPTIONS (styles)", "keyword_greenbox", "GOOD WORD / CODE", 7 * S, 2 * S, y=cap_y)
tseg("CAPTIONS (styles)", "hook_redbox", "BAD WORD / WARNING", 9 * S, 2 * S, y=cap_y)
for b, s0, dd in sections:
    tseg("BEAT LABELS (hidden)", "caption_blackbox", LABEL[b], s0, dd, visible=False, y=-0.80)

# SFX at the moments the winners use them
sfx = {os.path.basename(p).lower(): p for p in by_beat.get("SFX", [])}
def fx(key, when, vol=0.6, tr="SFX ACCENTS"):
    p = next((v for k, v in sfx.items() if key in k), None)
    if p: aseg(tr, p, when, int(1.2 * S), vol)
fx("cinematic boom", 0, 0.5, "SFX TRANSITIONS")
for b, s0, dd in sections[1:]:
    fx("fast whoosh", s0, 0.5, "SFX TRANSITIONS")
if "VILLAIN" in sec: fx("unforgivable error", at("VILLAIN", 0.55), 0.6)
if "PROOF" in sec: fx("digital counter", sec["PROOF"][0] + S // 4, 0.4)
if "PRODUCT" in sec: fx("correct ding", sec["PRODUCT"][0] + S // 3, 0.6)
if "SOLUTION_SON" in sec: fx("check mark", at("SOLUTION_SON", 0.30), 0.6)
if "OFFER" in sec: fx("pop finger", sec["OFFER"][0] + S // 3, 0.7)

# Music bed: tension until the reveal, uplifting after (low, under the VO)
mus = by_beat.get("MUSIC", [])
consp = next((p for p in mus if "conspiracy" in p.lower()), None)
up = next((p for p in mus if "mama knows" in p.lower()), None)
split = sec["PRODUCT"][0] if "PRODUCT" in sec else TOTAL // 2
if consp: aseg("MUSIC", consp, 0, split, volume=0.12)
if up: aseg("MUSIC", up, split, TOTAL - split, volume=0.12)

order = ["A-ROLL", "B-ROLL", "OVERLAYS", "GUIDE - safe zone (hidden)", "HOOK BOX", "CAPTIONS (styles)",
         "BEAT LABELS (hidden)", "SFX TRANSITIONS", "SFX ACCENTS", "MUSIC"]
d["tracks"] = [tracks[n] for n in order if n in tracks]
d["duration"] = TOTAL

# ---------------- write project ----------------
shutil.copytree(os.path.join(SKEL, "project"), OUT, ignore=shutil.ignore_patterns("draft_info_base.json", "EMPTY_DIRS", "._*"))
for e in open(os.path.join(SKEL, "project", "EMPTY_DIRS")).read().split():
    os.makedirs(os.path.join(OUT, e), exist_ok=True)
os.makedirs(os.path.join(OUT, "Timelines"))
tdir = os.path.join(OUT, "Timelines", tl_id)
shutil.copytree(os.path.join(SKEL, "timeline"), tdir, ignore=shutil.ignore_patterns("._*"))
json.dump(d, open(os.path.join(tdir, "draft_info.json"), "w"), ensure_ascii=False)
json.dump(d, open(os.path.join(OUT, "draft_info.json"), "w"), ensure_ascii=False)
json.dump({"config": {"color_space": -1, "hdr_vivid": False, "mixed_track_mode_on": False, "render_index_track_mode_on": False,
                      "use_float_render": False}, "create_time": NOW, "id": U(), "main_timeline_id": tl_id,
           "timelines": [{"create_time": NOW, "id": tl_id, "is_marked_delete": False, "name": "UGC PRESET", "update_time": NOW}],
           "update_time": NOW, "version": 0}, open(os.path.join(OUT, "Timelines", "project.json"), "w"))
json.dump({"dockItems": [{"dockIndex": 0, "ratio": 1, "timelineIds": [tl_id], "timelineNames": ["UGC PRESET"]}],
           "layoutOrientation": 1}, open(os.path.join(OUT, "timeline_layout.json"), "w"))
meta = json.load(open(os.path.join(SKEL, "project", "draft_meta_info.json")))
draft_id = U()
meta.update({"draft_id": draft_id, "draft_name": NAME, "draft_fold_path": OUT, "draft_root_path": ROOT, "draft_cover": "",
             "tm_draft_create": NOW, "tm_draft_modified": NOW, "tm_duration": TOTAL, "draft_timeline_materials_size_": 0,
             "tm_draft_cloud_entry_id": -1, "tm_draft_cloud_parent_entry_id": -1, "cloud_draft_sync": False,
             "draft_cloud_last_action_download": False})
if isinstance(meta.get("draft_materials"), list):
    for g in meta["draft_materials"]:
        if isinstance(g, dict) and "value" in g: g["value"] = []
json.dump(meta, open(os.path.join(OUT, "draft_meta_info.json"), "w"), ensure_ascii=False)
open(os.path.join(OUT, "draft_settings"), "w").write(
    f"[General]\ncloud_last_modify_platform=mac\ndraft_create_time={NOW // S}\ndraft_last_edit_time={NOW // S}\nreal_edit_keys=0\nreal_edit_seconds=0\n")

# register in CapCut's project list (backup first), cloning an entry the earlier builds used
rp = os.path.join(ROOT, "root_meta_info.json")
shutil.copy(rp, rp + f".bak_before_ugc_preset_{time.strftime('%Y%m%d_%H%M%S')}")
r = json.load(open(rp))
r["all_draft_store"] = [e for e in r["all_draft_store"] if e.get("draft_name") != NAME]
tmpl = next((x for x in r["all_draft_store"] if "CR020" in x.get("draft_name", "")), r["all_draft_store"][0])
e = copy.deepcopy(tmpl)
e.update({"draft_fold_path": OUT, "draft_id": draft_id, "draft_json_file": os.path.join(OUT, "draft_info.json"),
          "draft_name": NAME, "draft_cover": "", "tm_duration": TOTAL, "tm_draft_create": NOW, "tm_draft_modified": NOW,
          "draft_timeline_materials_size": 0, "cloud_draft_sync": False, "tm_draft_cloud_entry_id": -1,
          "tm_draft_cloud_parent_entry_id": -1})
r["all_draft_store"].insert(0, e)
json.dump(r, open(rp, "w"), ensure_ascii=False)
print(f"OUT {OUT}\nduration {TOTAL / S:.1f}s, tracks: " + ", ".join(f"{n}({len(tracks[n]['segments'])})" for n in order if n in tracks))
