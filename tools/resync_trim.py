r"""Trim-only resync of a saved CapCut timeline: every visible A-roll clip is split at the VO clip edges and each piece is
trimmed to show the same source moment as the voice under it. No clip is replaced or moved to another moment.

usage: resync_trim.py <job folder> <CapCut project name> <timeline name> check|fix [flatten]

Made 2026-11-09 for C-93 (user: "DO NOT REPLACE THE CLIPS, JUST TRIM IT SO THAT THEY SYNC PROPERLY WITH THE AUDIO").
- Only visible master.mov / take clips are touched. Hidden clips, B-roll, captions, hook boxes and every audio clip stay
  exactly as saved, and each piece keeps its clip's framing (scale, position, flip).
- A clip with keyframes is only re-trimmed if it needs no split; a keyframed clip that spans two VO clips stops the fix.
- fix backs up the timeline folder's draft_content.json(.bak) to <job>\_edit\capcut_backup_before_resync_<time> first.
  CapCut must be closed.
"""
import copy, json, os, shutil, subprocess, sys, time, uuid

JOB, PROJ, TL, MODE = sys.argv[1:5]
# C-70 (2026-11-09): "flatten" after check|fix lets a keyframed clip that spans several VO clips be split too. Each piece
# gets the framing CapCut shows at its new source start as a still framing (keyframes off). CapCut reads these keyframe
# offsets as source-media time (measured on C-54, see resync_body.camera), so a piece from a take sits on its last
# keyframe value anyway and the picture doesn't change. Without "flatten" such a clip still stops the fix.
FLAT = len(sys.argv) > 5 and sys.argv[5] == "flatten"


def kf_val(seg, prop, t_us, default):
    for k in seg.get("common_keyframes") or []:
        if k["property_type"] == prop and k["keyframe_list"]:
            L = sorted(k["keyframe_list"], key=lambda q: q["time_offset"])
            xs = [q["time_offset"] for q in L]; ys = [q["values"][0] for q in L]
            if t_us <= xs[0]:
                return ys[0]
            if t_us >= xs[-1]:
                return ys[-1]
            for i in range(1, len(xs)):
                if t_us <= xs[i]:
                    return ys[i - 1] + (ys[i] - ys[i - 1]) * (t_us - xs[i - 1]) / (xs[i] - xs[i - 1])
    return default
DRAFTS = os.path.join(os.environ["LOCALAPPDATA"], "CapCut", "User Data", "Projects", "com.lveditor.draft")
P = os.path.join(DRAFTS, PROJ)
lay = json.load(open(os.path.join(P, "timeline_layout.json"), encoding="utf-8"))["dockItems"][0]
TDIR = os.path.join(P, "Timelines", dict(zip(lay["timelineNames"], lay["timelineIds"]))[TL])
DC = os.path.join(TDIR, "draft_content.json")
cut = {c["n"]: c for c in json.load(open(os.path.join(JOB, "_analysis", "cutlist.json")))}
S, FPS, HANDLE = 10 ** 6, 30, 0.5
FRAME = S // FPS

d = json.load(open(DC, encoding="utf-8"))
matlist = {m["id"]: k for k, v in d["materials"].items() if isinstance(v, list) for m in v if isinstance(m, dict) and "id" in m}
mat = {m["id"]: m for k, v in d["materials"].items() if isinstance(v, list) for m in v if isinstance(m, dict) and "id" in m}
path = lambda s: (mat.get(s["material_id"]) or {}).get("path", "")
is_aroll = lambda s: os.path.basename(path(s)).lower() == "master.mov"

# VO clips: timeline span and the raw-take time of their first timeline frame
vo = []
for t in d["tracks"]:
    if t["type"] != "audio":
        continue
    for s in t["segments"]:
        n = os.path.splitext(os.path.basename(path(s)))[0]
        if n in cut and s.get("volume", 1) > 0:
            a, du = s["target_timerange"]["start"], s["target_timerange"]["duration"]
            origin = max(0.0, cut[n]["src_in"] - HANDLE)
            vo.append((a, a + du, round((origin * S) + s["source_timerange"]["start"]) - a, n))   # raw_us = t + off
vo.sort()


def plan(seg):
    """Pieces (timeline start, end, source start) that put this clip in sync, split at VO edges."""
    a = seg["target_timerange"]["start"]; b = a + seg["target_timerange"]["duration"]
    out = []
    for va, vb, off, n in vo:
        x, y = max(a, va), min(b, vb)
        if y - x >= FRAME // 2:
            out.append((x, y, x + off, n))
    return out


def new_id():
    return str(uuid.uuid4()).upper()


changes, report = [], []
for ti, t in enumerate(d["tracks"]):
    if t["type"] != "video":
        continue
    for si, s in enumerate(t["segments"]):
        if not is_aroll(s) or not s.get("visible", True):
            continue
        pcs = plan(s)
        a = s["target_timerange"]["start"]; src = s["source_timerange"]["start"]
        ok = all(abs((src + x - a) - want) <= FRAME // 2 for x, y, want, n in pcs)
        report.append(f"track {ti} clip {a / S:6.2f}-{(a + s['target_timerange']['duration']) / S:6.2f} s: "
                      + ("in sync" if ok else "OUT OF SYNC -> " + ", ".join(f"{n} {x / S:.2f}-{y / S:.2f} src {w / S:.3f}" for x, y, w, n in pcs)))
        if not ok:
            keyed = any(k["keyframe_list"] for k in s.get("common_keyframes") or [])
            if len(pcs) > 1 and keyed and not FLAT:
                sys.exit(f"track {ti} clip at {a / S:.2f} s has keyframes and spans {len(pcs)} VO clips: fix it by hand, or add 'flatten'")
            changes.append((ti, si, pcs, len(pcs) > 1 and keyed))
print("\n".join(report))
print(len(changes), "clip(s) to re-trim")
if MODE != "fix" or not changes:
    sys.exit()

out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe"], capture_output=True, text=True,
                     stdin=subprocess.DEVNULL, timeout=30).stdout
if "capcut.exe" in out.lower():
    sys.exit("Quit CapCut first.")
bk = os.path.join(JOB, "_edit", "capcut_backup_before_resync_" + time.strftime("%Y-%m-%d_%H%M"))
os.makedirs(bk, exist_ok=True)
for f in ("draft_content.json", "draft_content.json.bak"):
    if os.path.isfile(os.path.join(TDIR, f)):
        shutil.copy2(os.path.join(TDIR, f), os.path.join(bk, f))

for ti, si, pcs, flat in sorted(changes, reverse=True):    # from the end, so indexes stay valid
    t = d["tracks"][ti]; s = t["segments"][si]
    if flat:
        cl = s["clip"]
        shown = [(kf_val(s, "KFTypeScaleX", want, cl["scale"]["x"]), kf_val(s, "KFTypePositionX", want, cl["transform"]["x"]),
                  kf_val(s, "KFTypePositionY", want, cl["transform"]["y"])) for x, y, want, n in pcs]
    new = []
    for k, (x, y, want, n) in enumerate(pcs):
        g = s if k == 0 else copy.deepcopy(s)
        if k:                                               # a split piece gets its own id and its own copies of materials
            g["id"] = new_id()
            m = copy.deepcopy(mat[s["material_id"]]); m["id"] = new_id()
            d["materials"][matlist[s["material_id"]]].append(m); g["material_id"] = m["id"]
            refs = []
            for r in s.get("extra_material_refs", []):
                e = copy.deepcopy(mat[r]); e["id"] = new_id()
                d["materials"][matlist[r]].append(e); refs.append(e["id"])
            g["extra_material_refs"] = refs
        g["target_timerange"] = {"start": x, "duration": y - x}
        g["source_timerange"] = {"start": want, "duration": y - x}
        if g.get("render_timerange"):
            g["render_timerange"] = {"start": 0, "duration": 0}
        if flat:
            z, px, py = shown[k]
            g["clip"]["scale"] = {"x": z, "y": z}
            g["clip"]["transform"] = {"x": px, "y": py}
            g["common_keyframes"] = []
        new.append(g)
    t["segments"][si:si + 1] = new

txt = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
for f in ("draft_content.json", "draft_content.json.bak"):
    open(os.path.join(TDIR, f), "w", encoding="utf-8").write(txt)
print(f"{TL} timeline re-trimmed ({len(changes)} clips); backup in {bk}")
