r"""Trim-only resync for older CapCut builds whose voice is one long final_audio.wav cut into pieces (C-84 to C-89 era).
Every visible take clip is split at the voice edges (audio piece edges and cut-list segment edges inside them) and each
piece is trimmed to show the take moment its voice was recorded. No clip is replaced or moved to another moment.

usage: resync_trim_longaudio.py <job folder> <CapCut project name> <timeline name> check|fix [flatten]

Made 2026-11-09 for C-84/C-89 (user: "DO NOT REPLACE THE CLIPS, JUST TRIM IT SO THAT THEY SYNC PROPERLY WITH THE AUDIO").
Voice moment: final_audio time -> _analysis\cutlist.json (tl_f frames -> src_in seconds) -> take time. Picture moment: the
clip's source time in the take file (a .MOV/.mp4 in the job folder). Hidden clips, B-roll, captions and audio are untouched;
each piece keeps its clip's framing. "flatten" works as in resync_trim.py (a keyframed clip that must be split gets the
framing CapCut shows at its new source start, as a still framing). fix backs up the timeline files first; CapCut closed.
"""
import copy, json, os, shutil, subprocess, sys, time, uuid

JOB, PROJ, TL, MODE = sys.argv[1:5]
FLAT = len(sys.argv) > 5 and sys.argv[5] == "flatten"
DRAFTS = os.path.join(os.environ["LOCALAPPDATA"], "CapCut", "User Data", "Projects", "com.lveditor.draft")
P = os.path.join(DRAFTS, PROJ)
lay = json.load(open(os.path.join(P, "timeline_layout.json"), encoding="utf-8"))["dockItems"][0]
TDIR = os.path.join(P, "Timelines", dict(zip(lay["timelineNames"], lay["timelineIds"]))[TL])
DC = os.path.join(TDIR, "draft_content.json")
S, FPS = 10 ** 6, 30
FRAME = S // FPS
cut = json.load(open(os.path.join(JOB, "_analysis", "cutlist.json")))
for c in cut:
    c.setdefault("len", c["f_out"] - c["f_in"])
TAKES = {f.lower() for f in os.listdir(JOB) if f.lower().endswith((".mov", ".mp4"))}

d = json.load(open(DC, encoding="utf-8"))
matlist = {m["id"]: k for k, v in d["materials"].items() if isinstance(v, list) for m in v if isinstance(m, dict) and "id" in m}
mat = {m["id"]: m for k, v in d["materials"].items() if isinstance(v, list) for m in v if isinstance(m, dict) and "id" in m}
base = lambda s: os.path.basename((mat.get(s["material_id"]) or {}).get("path", "")).lower()

# voice spans: (timeline start, end, offset) with take_us = t + offset
vo = []
for t in d["tracks"]:
    if t["type"] != "audio":
        continue
    for s in t["segments"]:
        if base(s) != "final_audio.wav" or s.get("volume", 1) <= 0:
            continue
        a, du = s["target_timerange"]["start"], s["target_timerange"]["duration"]
        f0 = s["source_timerange"]["start"] - a          # final_us = t + f0
        for c in cut:
            ca, cb = c["tl_f"] * S // FPS, (c["tl_f"] + c["len"]) * S // FPS
            x, y = max(a, ca - f0), min(a + du, cb - f0)
            if y - x >= FRAME // 2:
                vo.append((x, y, round(c["src_in"] * S) - ca + f0, c["n"]))
vo.sort()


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


def plan(seg):
    a = seg["target_timerange"]["start"]; b = a + seg["target_timerange"]["duration"]
    return [(max(a, va), min(b, vb), max(a, va) + off, n) for va, vb, off, n in vo if min(b, vb) - max(a, va) >= FRAME // 2]


changes, report = [], []
for ti, t in enumerate(d["tracks"]):
    if t["type"] != "video":
        continue
    for si, s in enumerate(t["segments"]):
        if base(s) not in TAKES or not s.get("visible", True):
            continue
        pcs = plan(s)
        a = s["target_timerange"]["start"]; src = s["source_timerange"]["start"]
        ok = all(abs((src + x - a) - want) <= FRAME // 2 for x, y, want, n in pcs)
        report.append(f"track {ti} clip {a / S:6.2f}-{(a + s['target_timerange']['duration']) / S:6.2f} s: "
                      + ("in sync" if ok else "OUT OF SYNC -> " + ", ".join(f"{n} {x / S:.2f}-{y / S:.2f} src {w / S:.3f}" for x, y, w, n in pcs)))
        if not ok and pcs:
            keyed = any(k["keyframe_list"] for k in s.get("common_keyframes") or [])
            if len(pcs) > 1 and keyed and not FLAT:
                sys.exit(f"track {ti} clip at {a / S:.2f} s has keyframes and spans {len(pcs)} voice pieces: add 'flatten'")
            changes.append((ti, si, pcs, len(pcs) > 1 and keyed))
print("\n".join(report))
print(len(changes), "clip(s) to re-trim")
if MODE != "fix" or not changes:
    sys.exit()
if "capcut.exe" in subprocess.run(["tasklist"], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.lower():
    sys.exit("Quit CapCut first.")
bk = os.path.join(JOB, "_edit", f"capcut_backup_before_resync_{TL}_" + time.strftime("%Y-%m-%d_%H%M"))
os.makedirs(bk, exist_ok=True)
for f in ("draft_content.json", "draft_content.json.bak"):
    if os.path.isfile(os.path.join(TDIR, f)):
        shutil.copy2(os.path.join(TDIR, f), os.path.join(bk, f))
for ti, si, pcs, flat in sorted(changes, reverse=True):
    t = d["tracks"][ti]; s = t["segments"][si]
    if flat:
        cl = s["clip"]
        shown = [(kf_val(s, "KFTypeScaleX", w, cl["scale"]["x"]), kf_val(s, "KFTypePositionX", w, cl["transform"]["x"]),
                  kf_val(s, "KFTypePositionY", w, cl["transform"]["y"])) for x, y, w, n in pcs]
    new = []
    for k, (x, y, want, n) in enumerate(pcs):
        g = s if k == 0 else copy.deepcopy(s)
        if k:
            g["id"] = str(uuid.uuid4()).upper()
            m = copy.deepcopy(mat[s["material_id"]]); m["id"] = str(uuid.uuid4()).upper()
            d["materials"][matlist[s["material_id"]]].append(m); g["material_id"] = m["id"]
            refs = []
            for r in s.get("extra_material_refs", []):
                e = copy.deepcopy(mat[r]); e["id"] = str(uuid.uuid4()).upper()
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
