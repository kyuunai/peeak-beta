"""Build a NEW CapCut project from AI-ad clips: generated shots in order on CLIPS, VO / music on audio tracks,
SRT captions on CAPTIONS, and a hidden SHOT LABELS track so every clip stays tied to its storyboard shot.
Mac only. Run with CapCut CLOSED. Never touches an existing project (refuses to overwrite).

  ~/.claude/skills/.venv-aaf/bin/python build_ai_ad.py shots.json

shots.json (one timeline, or several under "timelines"; the first timeline opens first):
{
  "project": "CR-0XX AI v1",
  "caption_style": "caption_system9",            # or caption_whitebox / caption_blackbox / keyword_greenbox
  "timelines": [
    {"name": "BODY",
     "vo": "/abs/path/VO_body.mp3",                 # optional: the timing master
     "music": "/abs/path/music.mp3", "music_volume": 0.18,   # optional
     "srt": "/abs/path/BODY.srt",                   # optional: one caption per cue
     "shots": [
       {"clip": "/abs/path/S01.mp4", "in": 0.0, "dur": 1.2, "label": "S01 mum frowns"},
       {"clip": "/abs/path/S02.mp4", "in": 0.4, "dur": 0.9, "at": 1.2, "keep_audio": true}
     ]}
  ]
}
- "at" = timeline start in seconds (default: right after the previous shot). "in" = source in point. "dur" = length.
- Generated clip audio is muted unless "keep_audio": true (e.g. Seedance dialogue shots).
- Kling 4.0 clips arrive at 1080p and are placed as they are (audio muted, no CapCut upscale needed).
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # scripts/ (manly_config)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import manly_config as MC
import capcut_lib as C
from write_project import write_project_multi

if MC.IS_WIN:
    sys.exit("CapCut project building is Mac-only in the Manly kit. Use the clips and the edit package README instead.")
if len(sys.argv) < 2:
    sys.exit(__doc__)
CFG = json.load(open(sys.argv[1], encoding="utf-8"))
NAME = CFG["project"]
STYLE = CFG.get("caption_style", "caption_system9")
TLS = CFG.get("timelines") or [dict(CFG, name=CFG.get("name", "BODY"))]
S = C.S

if MC.capcut_running():
    sys.exit("Quit CapCut first (it rewrites its project list on exit).")
if os.path.exists(os.path.join(C.ROOT, NAME)):
    sys.exit(f"refusing to overwrite existing project {NAME}")
if not os.path.isdir(C.ROOT):
    sys.exit(f"CapCut drafts folder not found: {C.ROOT} (set capcut_drafts_dir in {MC.CONFIG_PATH})")

# every linked file must exist before anything is written
need = []
for tl in TLS:
    need += [s["clip"] for s in tl["shots"]] + [tl[k] for k in ("vo", "music", "srt") if tl.get(k)]
missing = [p for p in need if not os.path.isfile(p)]
if missing:
    sys.exit("missing media (nothing written):\n" + "\n".join(missing))


def srt_cues(path):
    cues = []
    for blk in re.split(r"\n\s*\n", open(path, encoding="utf-8-sig").read().strip()):
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", blk)
        if not m:
            continue
        g = list(map(int, m.groups()))
        text = " ".join(l.strip() for l in blk.splitlines()[blk.splitlines().index(next(l for l in blk.splitlines() if "-->" in l)) + 1:] if l.strip())
        cues.append((g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000, g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000, text))
    return cues


built = []
for tl in TLS:
    C.init(tl["name"])
    t = 0.0
    for i, sh in enumerate(tl["shots"], 1):
        start = float(sh.get("at", t))
        dur_us = C.vseg("CLIPS", sh["clip"], int(start * S), int(float(sh["dur"]) * S), src_in=int(float(sh.get("in", 0)) * S),
                        volume=1.0 if sh.get("keep_audio") else 0.0)
        label = sh.get("label") or f"S{i:02d} {os.path.basename(sh['clip'])}"
        C.tseg("SHOT LABELS (hidden)", "caption_blackbox", label, int(start * S), dur_us, visible=False, y=-0.8)
        t = start + dur_us / S
    end = t
    if tl.get("vo"):
        vdur = C.probe(tl["vo"])[0]
        C.aseg("VO", tl["vo"], 0, vdur, volume=1.0)
        end = max(end, vdur / S)
    if tl.get("music"):
        C.aseg("MUSIC", tl["music"], 0, int(end * S), volume=float(tl.get("music_volume", 0.18)))
    for a, b, text in (srt_cues(tl["srt"]) if tl.get("srt") else []):
        C.tseg("CAPTIONS", STYLE, text, int(a * S), max(int((b - a) * S), int(0.3 * S)))
    order = ["CLIPS", "CAPTIONS", "SHOT LABELS (hidden)", "VO", "MUSIC"]
    C.d["tracks"] = [C.tracks[n] for n in order if n in C.tracks]
    total = int(end * S)
    C.d["duration"] = total
    built.append((tl["name"], C.d, total))
    print(f"{tl['name']}: {len(tl['shots'])} shots, {end:.1f}s")

out = write_project_multi(C, NAME, built)
print(f"OUT {out}\nOpen CapCut: the project '{NAME}' is at the top of the list. Kling 4.0 clips are already 1080p: no upscale needed.")
