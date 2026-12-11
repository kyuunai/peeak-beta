r"""One-click fixes for the machine gate's findings: the engine behind peeak.'s auto-fix on the gate markers (BETA 0.05
PR-STUDIO-05; user 2026-11-20: "theres an auto fix for all the machine check WARN tabs in the timeline, just one click and
it fixes itself, removing the need to manually send it to the editor").

usage: warn_fix.py "<project>" --list
       warn_fix.py "<project>" --fix all|<key>[,<key>...]               dry run: every field each fix changes, nothing written
       warn_fix.py "<project>" --fix all|<key>[,<key>...] --write        fix the project itself, in place (V1)
       warn_fix.py "<project>" --fix all|<key>[,<key>...] --write --new-version | --to "<name>" | --out-dir <dir>
                                                                        a copy instead (only when the user asks for one)
options: --report <qc_report.json>  this gate report (default: the newest one naming the project under <job>\_analysis\studio
                                    whose FINGERPRINT is the project's, else the cached run in PEEAK\cache\warnfix\<project>,
                                    else the gate runs now into that cache: --list and the dry run never write the job folder)
         --gate-out <dir>           the cache folder for that run instead
         --job <folder>             the job folder (default: from the name, else the A-roll master's folder)
         --backup-dir <dir>         where the backups go (default: the job folder's _edit, as quick_fix.py)
         --report-dir <dir>         where --write keeps the new version's gate report (default <job>\_analysis\studio\
                                    autofix_<date_time>_v<N>, where peeak. finds it)

A key is the marker's key in peeak.: gate|<check>|<timeline>|<frame> (the gate's timeline and frame). A fix asked for on one
key also fixes the same moment on the other timelines (a body moment repeats in every hook timeline), like a note's "all".
--write: (1) applies the fixes to a trial copy in the temp folder and runs the gate on it: a fix that adds a FAIL stops
everything and nothing is made; (2) writes the same fixes into the project itself, in place, exactly like quick_fix.py
(the project's lock, backups to <job>\_edit\capcut_backup_<date_time>_<version>, the root copy of the main timeline;
user 2026-11-23: one CapCut project per job, V1, no new versions; --in-place is still taken and means the same); a project
saved again since the trial began stops it (click fix again); (3) the saved files must be byte for byte the trial's, else
every file is put back as it was. With --new-version, --to or --out-dir: a copy, registered in CapCut's list, and
project_diff.py proves nothing outside the fixes' scope moved.
The last line is always RESULT {json}. Exit 0 = done (or listed), 1 = a check failed or nothing could be fixed, 2 = usage.

What each check gets (the WARNs, plus the FAILs that have a mechanical fix):
  jitter           join the two clips: the 1-3 skipped frames come back on the picture and its voice clip together (a skip
                   shorter than pause.cut_min_s is not a pause cut; the voice clips carry vo.handle_s of real audio), the
                   caption ending there holds through them, and everything after moves the same number of frames later
                   on every track of that timeline (whole frames; every join stays exact)
  caption-gap      the caption holds until the next one starts (split at a voice clip's first frame when one starts in the
                   gap) (caption.back_to_back)
  caption-end      the last caption ends on the last voice frame (caption.back_to_back)
  caption-short    merged into its neighbour on the same voice clip, when the merged line still fits caption.line_max_px
                   (measured with peeak.'s text layout); a split part at a clip cut is allowed (R-CAP-03)
  aroll-sound      the A-roll clips' own sound off (volume 0): only the VO speaks
  broll-sound      that B-roll clip's own sound off (volume 0)
  vo-peak          each clipping voice clip turned down until its peak sits at loudness.true_peak_dbtp
  caption-punct    (FAIL) commas and full stops taken out; numbers keep theirs (caption.punctuation)
  caption-overlap  (FAIL) the first caption ends where the next starts
  popup-edge       (FAIL) the pop-up / overlay / emoji edge goes exactly onto the text edge it missed by under half a
                   frame; its other edge stays (R-CAPCUT-02, 2026-11-24)
Everything else (an onset by ear, clicks, B-roll holds and moves, keyframes, speed, dead air, judder in the footage, names,
CapCut open, which file holds an edit, export checks, lip sync ...) is listed with the reason a person or the editor has to
decide it, in words for the player.
"""
import copy, glob, json, os, re, shutil, subprocess, sys, tempfile, time, wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "PEEAK"))
import project_diff as PD
import quick_fix as QF
try:
    from brain_settings import S
except Exception:
    def S(key, default=None):
        return default

FPS = S("fps", 30)
F = 1e6 / FPS                                   # one frame in CapCut microseconds
HALF = F / 2
CAP_MIN = S("caption.min_s", 0.35)
LINE_MAX = S("caption.line_max_px", 980)
TP_DB = S("loudness.true_peak_dbtp", -1.5)
CUT_MIN = S("pause.cut_min_s", 0.15)
CLIP_LEVEL = 0.9886                             # the gate's "at or above -0.1 dBFS"
PUNCT = re.compile(r"(?<!\d)[.,](?!com\b)|[.,](?!\d|com\b)")   # the gate's caption.punctuation test
PY = sys.executable
QC = os.path.join(HERE, "qc_project.py")
# gate runs made only to list or plan fixes live here, never in the job folder (peeak.'s server caches its list on the
# job's report files: a report written there would start a new listing each time); reused while the project is unchanged
CACHE = os.path.join(os.path.dirname(HERE), "PEEAK", "cache", "warnfix")

WHY = {   # one line each, shown in the player when a marker has no machine fix
    "caption-break": "says where Whisper heard the word, which drifts about 0.1 s: the onset needs an ear (caption.break), so the editor checks it",
    "caption-late": "Whisper timing, not proof: the onset needs an ear (caption.break), so the editor checks it on a band strip",
    "caption-early": "Whisper timing, not proof: the onset needs an ear (caption.break), so the editor checks it on a band strip",
    "caption-words": "two speech models disagree with the caption's words, and models miss words too: listen, then fix the words (a caption-word note takes the fast lane, PR-STUDIO-04)",
    "vo-click": "a possible click needs listening: a frame is trimmed only if it really ticks (the editor)",
    "broll-hold": "how long a B-roll holds depends on its line (broll.hold_s / broll.named_hold_s): a craft call for the editor",
    "broll-move": "holding a moving B-roll still changes its framing, which needs an eye on the 4:5 frame (the editor)",
    "keyframes": "which moves to keep is a craft call (keyframes.max): the editor",
    "speed": "a speed change has to become a trim of picture and voice together (sync.trim_only): the editor",
    "offgrid-source": "a clip starting between source frames needs picture and voice re-trimmed together: the editor",
    "dead-air": "trimming the start or end changes where the video opens or ends: your call or the editor's",
    "source-judder": "the footage itself hitches (the phone recording): nothing in the timeline to fix; cover it if it shows",
    "source-repeat": "a repeated frame inside the footage: cover it with B-roll or trim around it if it shows (the editor)",
    "preview-black": "a stand-in render artefact: check that frame in CapCut",
    "capcut-open": "close CapCut and run the check again",
    "name": "the project's name is yours to change (name.capcut)",
    "stale-file": "which file holds your latest edit needs a person: open the project in CapCut and save it",
    "vo-rate": "this voice clip's sample rate differs from the others: the audio has to be cut again (the editor)",
    "sync": "the lip-sync check didn't run: see the gate report",
    "lip-sync": "picture and voice drifted apart: the editor re-trims them together (resync_trim.py)",
    "stutter": "the same moment plays twice: the editor trims so the footage runs forward",
    "no-picture": "frames with no picture: the editor closes the gap or covers it",
    "missing-media": "a file the project uses is missing: relink or restore it (files a project uses are never moved)",
    "past-media-end": "a clip runs past the end of its file: the editor trims its tail",
    "caption-lock": "a caption runs across a voice-clip cut: the editor splits it on the onset",
    "caption-missing": "words are heard with no caption: the editor writes the caption",
    "vo-hole": "a dropout in the voice: the editor closes it",
    "vo-past-end": "a voice clip runs past its file: the editor trims it",
    "broll-reuse": "a B-roll is used twice: the editor picks a fresh one",
    "sub-frame": "an edge between frames: capcut_snap_joins.py, run by the editor",
    "root-mirror": "the project-root copy differs from the main timeline: the editor copies it over with CapCut closed",
    "files": "a timeline has no project file: the editor rebuilds or restores it",
}


class Stop(Exception):
    pass


# ---------------------------------------------------------------- the job and its gate report
def job_of(name, given, P=None):
    """The job folder: given, else from the name (<batch>_<code>), else the folder of the A-roll master the project uses
    (as peeak.'s server finds it), else a studio gate report that names the project."""
    j = given or QF.job_folder(name, None)
    if (not j or not os.path.isdir(j)) and P is not None:
        for t in P.tl.values():
            for m in (t["doc"].get("materials") or {}).get("videos", []):
                p = m.get("path") or ""
                if os.path.basename(p).lower() in ("master.mov", "master_blur.mov") and os.path.isdir(os.path.dirname(p)):
                    j = os.path.dirname(p)
                    break
            if j and os.path.isdir(j):
                break
    if not j or not os.path.isdir(j):
        for f in (glob.glob(os.path.join(QF.WORKS, "*", "_analysis", "studio", "**", "qc_report.json"), recursive=True)
                  + glob.glob(os.path.join(QF.WORKS, "*", "*", "_analysis", "studio", "**", "qc_report.json"), recursive=True)):
            try:
                r = json.load(open(f, encoding="utf-8"))
            except Exception:
                continue
            if r.get("project") == name and os.path.isdir(r.get("job") or ""):
                j = r["job"]
                break
    if not j or not os.path.isdir(j):
        raise Stop(f"no job folder found for {name!r}: give it with --job")
    return j


def fail_counts(r):
    out = {}
    for x in r.get("findings", []):
        if x["sev"] == "FAIL":
            out[x["check"]] = out.get(x["check"], 0) + 1
    return out


def run_gate(job, proj, out):
    os.makedirs(out, exist_ok=True)
    # --no-words: the caption-words check (two speech models, WARN only) can't add a FAIL and takes minutes on changed
    # clips, so the one-click fixes skip it; the studio loop's gate runs it (2026-11-21, time saver 5)
    r = subprocess.run([PY, "-I", "-X", "utf8", QC, job, proj, "--out", out, "--no-words"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    rp = os.path.join(out, "qc_report.json")
    if not os.path.isfile(rp):
        raise Stop(f"the gate didn't run: {(r.stderr or r.stdout or '').strip()[-300:]}")
    return json.load(open(rp, encoding="utf-8")), rp


def newest_report(job, name):
    best = None
    for f in glob.glob(os.path.join(job, "_analysis", "studio", "**", "qc_report.json"), recursive=True):
        try:
            r = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        if r.get("project") == name and (best is None or os.path.getmtime(f) > best[0]):
            best = (os.path.getmtime(f), f, r)
    return best


def gate_line(r):
    n = r.get("counts") or {}
    return f"{r.get('result', '?')} ({n.get('FAIL', 0)} FAIL, {n.get('WARN', 0)} WARN, {n.get('INFO', 0)} INFO)"


# ---------------------------------------------------------------- a timeline, as the gate sees it
def real_path(proj, p):
    m = re.match(r"^##_draftpath_placeholder_[^#]*_##[\\/]?(.*)$", p or "")
    return os.path.join(proj, m.group(1)) if m else (p or "")


def fr(us):
    return int(round(us / F))


def a_of(s):
    return fr(s["target_timerange"]["start"])


def b_of(s):
    return fr(s["target_timerange"]["start"] + s["target_timerange"]["duration"])


def end_us(s):
    return s["target_timerange"]["start"] + s["target_timerange"]["duration"]


class View:
    """Roles of a timeline's tracks the way qc_project.py gives them (A-ROLL, B-ROLL, EMOJI, VO, CAPTIONS, HOOK ...)."""

    def __init__(self, doc, proj, job, cutnames):
        self.d = doc
        self.mats = QF.mats(doc)
        jb = os.path.basename(job).lower()
        is_aroll = lambda p: os.path.basename(p).lower() in ("master.mov", "master_blur.mov") or os.path.basename(os.path.dirname(p)).lower() == jb
        is_vo = lambda p: os.path.splitext(os.path.basename(p))[0] in cutnames or "\\audio_segments\\" in p.lower().replace("/", "\\")
        self.tracks, text_idx = [], []
        for t in doc.get("tracks", []):
            nm = (t.get("name") or "").strip()
            paths = [real_path(proj, self.mats.get(s["material_id"], ("", {}))[1].get("path", "")) for s in t["segments"]]
            role = None
            if t["type"] == "video":
                segs = t["segments"]
                small_png = segs and all(p.lower().endswith(".png") and abs(((s.get("clip") or {}).get("scale") or {}).get("x", 1)) < 0.6
                                         for s, p in zip(segs, paths))
                if nm == "A-ROLL" or (not nm and any(paths) and sum(is_aroll(p) for p in paths if p) > len([p for p in paths if p]) / 2):
                    role = "A-ROLL"
                elif nm == "EMOJI" or (not nm and small_png):
                    role = "EMOJI"
                elif nm in ("", "B-ROLL"):
                    role = "B-ROLL"
                else:
                    role = nm
            elif t["type"] == "audio":
                role = "VO" if nm == "VO" or any(is_vo(p) for p in paths if p) else (nm or "AUDIO")
            elif t["type"] == "text":
                role = nm or None
                text_idx.append(len(self.tracks))
            else:
                role = nm or t["type"]
            self.tracks.append({"t": t, "role": role, "paths": paths})
        if not any(x["role"] == "CAPTIONS" for x in self.tracks):
            un = [i for i in text_idx if self.tracks[i]["role"] is None]
            if un:
                self.tracks[max(un, key=lambda i: len(self.tracks[i]["t"]["segments"]))]["role"] = "CAPTIONS"
        for x in self.tracks:
            x["role"] = x["role"] or "TEXT"
        names = PD.Doc(doc).tracks                          # the names project_diff reports (scopes use them)
        for x, (tn, t) in zip(self.tracks, names):
            x["name"] = tn

    def segs(self, role, with_track=False):
        out = []
        for x in self.tracks:
            if x["role"] == role:
                for s, p in zip(x["t"]["segments"], x["paths"]):
                    out.append((s, p, x) if with_track else s)
        return sorted(out, key=lambda q: (q[0] if with_track else q)["target_timerange"]["start"])

    def mat(self, s):
        return self.mats.get(s["material_id"], ("", {}))[1]

    def text(self, s):
        return QF.text_of(self.mat(s)).replace("\n", " ").strip()

    def vo_heads(self):
        return sorted({a_of(s) for s in self.segs("VO")})


def wav_info(path):
    try:
        with wave.open(path) as w:
            return w.getnframes() / w.getframerate()
    except Exception:
        return None


def wav_slice(path, start_us, dur_us):
    """Samples of a WAV slice as mono floats, and the rate (16/24/32-bit)."""
    import numpy as np
    try:
        with wave.open(path) as w:
            sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
            w.setpos(max(0, int(round(start_us / 1e6 * sr))))
            raw = w.readframes(int(round(dur_us / 1e6 * sr)))
    except Exception:
        return None, None
    if sw == 3:
        a = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
        x = a[:, 0] | (a[:, 1] << 8) | (a[:, 2] << 16)
        x = np.where(x >= 1 << 23, x - (1 << 24), x).astype(np.float64) / (1 << 23)
    elif sw == 1:
        x = (np.frombuffer(raw, np.uint8).astype(np.float64) - 128) / 128
    else:
        x = np.frombuffer(raw, {2: np.int16, 4: np.int32}[sw]).astype(np.float64) / (2 ** (8 * sw - 1))
    if ch > 1:
        x = x.reshape(-1, ch).mean(1)
    return x, sr


def click_after_join(VLp, VLs, VRp, VRs, D):
    """Would the voice switch from VL's restored tail to VR's head click? The gate's own test (qc_project.py vo-click):
    the second difference at the join far above the 10 ms around it. The voice clips are cut and levelled one by one,
    so the same moment of the take doesn't always match sample for sample in two clips (CR-019 v2, 2026-11-20)."""
    import numpy as np
    W = 15000                                                   # 15 ms of each side
    end = VLs["source_timerange"]["start"] + VLs["source_timerange"]["duration"] + D
    xl, sr = wav_slice(VLp, end - W, W)
    xr, sr2 = wav_slice(VRp, VRs["source_timerange"]["start"], W)
    if xl is None or xr is None or sr != sr2 or len(xl) < 20 or len(xr) < 20:
        return False
    x = np.r_[xl * float(VLs.get("volume", 1.0) or 0), xr * float(VRs.get("volume", 1.0) or 0)]
    d2 = np.abs(x[2:] - 2 * x[1:-1] + x[:-2])
    w10 = int(sr * .01)
    j = len(xl) - 2
    if j < w10 or j + w10 > len(d2):
        return False
    at = d2[j - 1:j + 3].max()
    ref = np.percentile(np.r_[d2[j - w10:j - 3], d2[j + 4:j + w10]], 99.5)
    return bool(at > 6 * ref and at > 0.03)


def wav_peak(path, start_us, dur_us):
    """Peak of a WAV slice (0..1)."""
    x, sr = wav_slice(path, start_us, dur_us)
    if x is None:
        return None
    return float(abs(x).max()) if len(x) else 0.0


# ---------------------------------------------------------------- the fixes
class Fix:
    def __init__(self, item, ok, text, scope=(), apply=None, order=0, ident=None):
        self.item, self.ok, self.text, self.scope, self.apply, self.order, self.ident = item, ok, text, list(scope), apply, order, ident


def no(item, why):
    return Fix(item, False, why)


def plan_jitter(ctx, v, item):
    f = item["frame"]
    ar = [(s, p) for s, p, x in v.segs("A-ROLL", True) if s.get("visible", True)]
    L = next(((s, p) for s, p in ar if b_of(s) == f), None)
    R = next(((s, p) for s, p in ar if a_of(s) == f), None)
    if not L or not R:
        return no(item, "the A-roll join isn't where the gate saw it (the project changed since the check)")
    (Ls, Lp), (Rs, Rp) = L, R
    if os.path.normcase(Lp) != os.path.normcase(Rp):
        return no(item, "the two clips come from different footage")
    if abs((Ls.get("speed") or 1) - 1) > 1e-6 or abs((Rs.get("speed") or 1) - 1) > 1e-6:
        return no(item, "a clip at this join has a speed change (sync.trim_only): the editor")
    g = (Rs["source_timerange"]["start"] - Ls["source_timerange"]["start"] - Ls["source_timerange"]["duration"]) / F
    k = int(round(g))
    if not 1 <= k <= 3 or abs(g - k) > 0.1:
        return no(item, f"the skip is {g:.2f} frames, not 1-3 whole frames")
    if k / FPS >= CUT_MIN - 1e-9:
        return no(item, "the skip is as long as a pause cut (pause.cut_min_s): it stays cut")
    vo = v.segs("VO", True)
    VL = next(((s, p) for s, p, x in vo if b_of(s) == f), None)
    VR = next(((s, p) for s, p, x in vo if a_of(s) == f), None)
    if not VL or not VR:
        return no(item, "the voice doesn't cut on this frame, so picture and voice can't be joined together here")
    (VLs, VLp), (VRs, VRp) = VL, VR
    if abs((VLs.get("speed") or 1) - 1) > 1e-6:
        return no(item, "the voice clip has a speed change: the editor")
    D = int(round(k * F))
    need = VLs["source_timerange"]["start"] + VLs["source_timerange"]["duration"] + D
    wl = wav_info(VLp)
    if wl is None or wl * 1e6 < need + 1000:
        return no(item, f"the voice clip {os.path.basename(VLp)} has no {k} f of real audio after its end to bring back")
    md = v.mat(VLs).get("duration")
    if md and md < need:
        return no(item, f"the voice clip {os.path.basename(VLp)} ends in CapCut before the frames to bring back")
    lm = v.mat(Ls).get("duration")
    if lm and lm < Ls["source_timerange"]["start"] + Ls["source_timerange"]["duration"] + D:
        return no(item, "the footage ends before the frames to bring back")
    if click_after_join(VLp, VLs, VRp, VRs, D):
        return no(item, "joining here would leave a click where the voice switches clips (the two voice clips were cut and "
                        "levelled one by one, so they don't match sample for sample): the editor listens and decides")
    # anything else running across the join must be able to run k frames longer
    f_us = end_us(Ls)
    for x in v.tracks:
        for s in x["t"]["segments"]:
            if s is Ls or s is VLs:
                continue
            a, b = s["target_timerange"]["start"], end_us(s)
            if a < f_us - HALF and b > f_us + HALF and x["t"]["type"] in ("video", "audio") and s.get("source_timerange"):
                m = v.mat(s)
                if m.get("type") != "photo" and m.get("duration") and s["source_timerange"]["start"] + s["source_timerange"]["duration"] + D > m["duration"]:
                    return no(item, f"{x['name']} clip {os.path.basename(m.get('path') or '')} runs across the join and has no {k} f more to show")
    ident = ("jitter", os.path.normcase(Lp), fr(Ls["source_timerange"]["start"] + Ls["source_timerange"]["duration"]), fr(Rs["source_timerange"]["start"]))
    cap = next((v.text(s) for s in v.segs("CAPTIONS") if abs(end_us(s) - f_us) <= HALF), None)

    def apply(doc_v=v, Ls=Ls, VLs=VLs, D=D):
        f_us = end_us(Ls)
        for x in doc_v.tracks:
            ttype = x["t"]["type"]
            for s in x["t"]["segments"]:
                tr = s["target_timerange"]
                if s is Ls or s is VLs:
                    tr["duration"] += D
                    s["source_timerange"]["duration"] += D
                    continue
                a, b = tr["start"], tr["start"] + tr["duration"]
                if a >= f_us - HALF:                                   # after the join: k frames later
                    tr["start"] += D
                elif b > f_us + HALF:                                  # across the join: k frames longer
                    tr["duration"] += D
                    if s.get("source_timerange"):
                        s["source_timerange"]["duration"] += D
                elif abs(b - f_us) <= HALF and (ttype == "text" or (ttype == "video" and doc_v.mat(s).get("type") == "photo")):
                    tr["duration"] += D                                # a caption, the hook, its emoji ending here hold on
                    if s.get("source_timerange"):
                        s["source_timerange"]["duration"] += D
        doc_v.d["duration"] = doc_v.d.get("duration", 0) + D

    plan = (f"joins the two clips here: the {k} skipped frame{'s' if k > 1 else ''} come back on the picture and its voice clip "
            f"together" + (f", the caption {cap!r} holds through them" if cap else "") +
            f", and everything after on {item['timeline']} moves {k} f later (the timeline gets {k} f longer)")
    return Fix(item, True, plan, ["timing"], apply, order=-f, ident=ident)


def plan_caption_missing(ctx, v, item):
    """(FAIL) Words heard in a gap between two captions. A gap of a word's release or onset (up to 3 f) closes like a
    caption gap; a longer stretch needs words written by the editor."""
    f = item["frame"]
    caps = v.segs("CAPTIONS")
    nxt = next((s for s in caps if a_of(s) > f), None)
    if nxt is not None and a_of(nxt) - f > 3:
        return no(item, "a longer stretch of words has no caption: the editor writes it")
    return plan_caption_gap(ctx, v, item)


def plan_caption_gap(ctx, v, item):
    f = item["frame"]
    caps = v.segs("CAPTIONS")
    i = next((s for s in caps if b_of(s) == f), None)
    if i is None:
        return no(item, "the caption isn't where the gate saw it (the project changed since the check)")
    nxt = next((s for s in caps if a_of(s) >= f and s is not i), None)
    if nxt is None:
        return no(item, "no caption after this gap")
    heads = [h for h in v.vo_heads() if f < h < a_of(nxt)]
    if len(heads) > 1:
        return no(item, "several voice clips start inside this gap: the editor captions them")
    tname = next(x["name"] for x in v.tracks if any(s is i for s in x["t"]["segments"]))
    t1, g = v.text(i), a_of(nxt) - f
    if heads:
        h = heads[0]
        h_us = next(s["target_timerange"]["start"] for s in v.segs("VO") if a_of(s) == h)

        def apply(i=i, nxt=nxt, h_us=h_us):
            i["target_timerange"]["duration"] = h_us - i["target_timerange"]["start"]
            e = end_us(nxt)
            nxt["target_timerange"]["start"] = h_us
            nxt["target_timerange"]["duration"] = e - h_us
        plan = f"caption {t1!r} holds until the voice clip that starts {h - f} f later, and the next caption starts with that clip"
    else:
        def apply(i=i, nxt=nxt):
            i["target_timerange"]["duration"] = nxt["target_timerange"]["start"] - i["target_timerange"]["start"]
        plan = f"caption {t1!r} holds until the next caption starts ({g} f later)"
    return Fix(item, True, plan, [f"track:{tname}"], apply)


def plan_caption_end(ctx, v, item):
    caps, vo = v.segs("CAPTIONS"), v.segs("VO")
    if not caps or not vo:
        return no(item, "no captions or no voice clips")
    last = max(caps, key=end_us)
    ve = max(end_us(s) for s in vo)
    if ve <= last["target_timerange"]["start"]:
        return no(item, "the last caption starts after the last voice frame")
    tname = next(x["name"] for x in v.tracks if any(s is last for s in x["t"]["segments"]))
    d = fr(ve) - b_of(last)

    def apply(last=last, ve=ve):
        last["target_timerange"]["duration"] = ve - last["target_timerange"]["start"]
    return Fix(item, True, f"the last caption {v.text(last)!r} {'holds' if d > 0 else 'ends'} {abs(d)} f {'longer' if d > 0 else 'earlier'}, "
               "on the last voice frame", [f"track:{tname}"], apply)


def plan_popup_edge(ctx, v, item):
    """(FAIL) a pop-up / overlay / emoji edge under half a frame off a text edge (R-CAPCUT-02; 2026-11-24, REVISION
    PROBLEMS B7): that edge goes exactly onto the text edge; the clip's other edge stays where it is."""
    t_us = (item.get("t") or 0) * 1e6
    tx = sorted({e for x in v.tracks if x["t"]["type"] == "text" for s in x["t"]["segments"]
                 for e in (s["target_timerange"]["start"], end_us(s))})
    if not tx:
        return no(item, "no text clips on this timeline")
    hits = []
    for x in v.tracks:
        if x["t"]["type"] != "video" or x["role"] in ("A-ROLL", "B-ROLL"):
            continue
        for s in x["t"]["segments"]:
            for side, e in (("start", s["target_timerange"]["start"]), ("end", end_us(s))):
                if abs(e - t_us) > F:
                    continue
                c = min(tx, key=lambda c: abs(c - e))
                if 0 < abs(e - c) < HALF:
                    hits.append((x, s, side, e, c))
    if not hits:
        return no(item, "no pop-up edge off a text edge here any more (the project changed since the check)")
    if len(hits) > 1:
        return no(item, "several pop-up edges are off here: the editor places them")
    x, s, side, e, c = hits[0]
    photo = v.mat(s).get("type") == "photo"

    def apply(s=s, side=side, c=c, photo=photo):
        tr, sr = s["target_timerange"], s.get("source_timerange")
        if side == "start":
            delta = c - tr["start"]
            tr["start"], tr["duration"] = c, tr["duration"] - delta
            if sr:
                sr["duration"] -= delta
                if not photo:
                    sr["start"] += int(round(delta * float(s.get("speed") or 1.0)))
        else:
            delta = c - end_us(s)
            tr["duration"] += delta
            if sr:
                sr["duration"] += delta
    return Fix(item, True, f"{x['name']} {side} goes {int(c - e):+d} us onto the text edge at {c / 1e6:.6f} s (exactly, "
               "R-CAPCUT-02); its other edge stays", [f"track:{x['name']}"], apply)


def plan_caption_short(ctx, v, item):
    if "(at a clip cut)" in item.get("msg", ""):
        return no(item, "a split part at a clip cut is allowed under caption.min_s (R-CAP-03)")
    import review_render as RR
    f = item["frame"]
    caps = v.segs("CAPTIONS")
    i = next((s for s in caps if a_of(s) == f), None)
    if i is None:
        return no(item, "the caption isn't where the gate saw it (the project changed since the check)")
    t = v.text(i)
    prev = next((s for s in caps if s is not i and abs(end_us(s) - i["target_timerange"]["start"]) <= HALF), None)
    nxt = next((s for s in caps if s is not i and abs(s["target_timerange"]["start"] - end_us(i)) <= HALF), None)
    if (prev is not None and v.text(prev) == t) or (nxt is not None and v.text(nxt) == t):
        return no(item, "this caption is split across clips: the editor joins it")
    heads = set(v.vo_heads())
    uses = {}
    for x in v.tracks:
        for s in x["t"]["segments"]:
            uses[s["material_id"]] = uses.get(s["material_id"], 0) + 1
    cc = v.d.get("canvas_config") or {}
    CW, CH = cc.get("width", 1080), cc.get("height", 1920)
    tname = next(x["name"] for x in v.tracks if any(s is i for s in x["t"]["segments"]))
    for side, other in (("prev", prev), ("next", nxt)):
        if other is None or uses.get(other["material_id"], 0) != 1:
            continue
        if side == "prev" and a_of(i) in heads:
            continue                                           # a voice clip starts with this caption: not the same clip
        if side == "next" and b_of(i) in heads:
            continue
        merged = (v.text(other) + " " + t) if side == "prev" else (t + " " + v.text(other))
        m2 = copy.deepcopy(v.mat(other))
        QF.set_text(m2, merged)
        L = RR.text_layout(m2, CW, CH)
        L0 = RR.text_layout(v.mat(other), CW, CH)
        if len(L["lines"]) > max(1, len(L0["lines"])) or max(L["widths"] + [0]) > LINE_MAX:
            continue
        def apply(i=i, other=other, side=side, merged=merged, tname=tname):
            QF.set_text(v.mat(other), merged)
            if side == "prev":
                other["target_timerange"]["duration"] = end_us(i) - other["target_timerange"]["start"]
            else:
                e = end_us(other)
                other["target_timerange"]["start"] = i["target_timerange"]["start"]
                other["target_timerange"]["duration"] = e - i["target_timerange"]["start"]
            for x in v.tracks:
                if any(s is i for s in x["t"]["segments"]):
                    x["t"]["segments"] = [s for s in x["t"]["segments"] if s is not i]
        return Fix(item, True, f"{t!r} joins the {'caption before' if side == 'prev' else 'caption after'} on the same voice clip: "
                   f"{merged!r} ({max(L['widths']):.0f} px of caption.line_max_px)", [f"track:{tname}"], apply)
    return no(item, "no neighbour on the same voice clip that the words fit into (caption.line_max_px): the editor re-breaks it")


def plan_aroll_sound(ctx, v, item):
    loud = [(s, x) for s, p, x in v.segs("A-ROLL", True) if (s.get("volume", 1.0) or 0) > 0.01]
    if not loud:
        return no(item, "no A-roll clip has its sound on any more")
    names = sorted({x["name"] for s, x in loud})

    def apply(loud=loud):
        for s, x in loud:
            s["volume"] = 0.0
    return Fix(item, True, f"turns off the own sound of {len(loud)} A-roll clip(s), so only the voice track speaks", [f"sound:{n}" for n in names], apply)


def plan_broll_sound(ctx, v, item):
    f = item["frame"]
    hit = next(((s, x) for s, p, x in v.segs("B-ROLL", True) if a_of(s) == f and (s.get("volume", 1.0) or 0) > 0.01), None)
    if not hit:
        return no(item, "the B-roll clip isn't where the gate saw it, or its sound is already off")
    s, x = hit

    def apply(s=s):
        s["volume"] = 0.0
    return Fix(item, True, f"turns off the B-roll clip's own sound ({os.path.basename(v.mat(s).get('path') or '')})", [f"sound:{x['name']}"], apply)


def plan_vo_peak(ctx, v, item):
    target = 10 ** (TP_DB / 20)
    hot = []
    for s, p, x in v.segs("VO", True):
        vol = float(s.get("volume", 1.0) or 0)
        if vol <= 0 or not p.lower().endswith(".wav"):
            continue
        pk = wav_peak(p, s["source_timerange"]["start"], s["target_timerange"]["duration"])
        if pk and pk * vol >= CLIP_LEVEL:
            hot.append((s, x, vol, pk * vol))
    if not hot:
        return no(item, "no voice clip reaches the clipping level any more")
    import math
    names = sorted({x["name"] for s, x, vol, pk in hot})

    def apply(hot=hot):
        for s, x, vol, pk in hot:
            s["volume"] = round(vol * target / pk, 6)
            if s.get("last_nonzero_volume") is not None:
                s["last_nonzero_volume"] = s["volume"]
    dbs = [20 * math.log10(target / pk) for s, x, vol, pk in hot]
    return Fix(item, True, f"turns {len(hot)} clipping voice clip(s) down {min(dbs):.1f} to {max(dbs):.1f} dB so their peaks sit at "
               f"loudness.true_peak_dbtp (if the recording itself clipped, it still needs a listen)", [f"sound:{n}" for n in names], apply)


def plan_caption_punct(ctx, v, item):
    f = item["frame"]
    i = next((s for s in v.segs("CAPTIONS") if a_of(s) == f), None)
    if i is None:
        return no(item, "the caption isn't where the gate saw it (the project changed since the check)")
    m = v.mat(i)
    old = QF.text_of(m)
    new = re.sub(r"[ \t]{2,}", " ", PUNCT.sub("", old)).strip(" ")
    if new == old:
        return no(item, "no comma or full stop left in this caption")
    tname = next(x["name"] for x in v.tracks if any(s is i for s in x["t"]["segments"]))

    def apply(m=m, new=new):
        QF.set_text(m, new)
    return Fix(item, True, f"takes the punctuation out: {old!r} -> {new!r}", [f"text:{tname}"], apply)


def plan_caption_overlap(ctx, v, item):
    f = item["frame"]
    caps = v.segs("CAPTIONS")
    later = next((s for s in caps if a_of(s) == f), None)
    first = next((s for s in caps if s is not later and a_of(s) < f < b_of(s)), None) if later else None
    if not later or not first:
        return no(item, "the captions aren't where the gate saw them (the project changed since the check)")
    tname = next(x["name"] for x in v.tracks if any(s is first for s in x["t"]["segments"]))

    def apply(first=first, later=later):
        first["target_timerange"]["duration"] = later["target_timerange"]["start"] - first["target_timerange"]["start"]
    return Fix(item, True, f"{v.text(first)!r} ends where {v.text(later)!r} starts ({b_of(first) - f} f earlier)", [f"track:{tname}"], apply)


def plan_caption_lock(ctx, v, item):
    """(FAIL) A caption running across a voice clip's first frame. Machine-fixable only when the next caption already
    starts on that frame (the two overlap): the first one ends there. A missing break needs the onset by ear."""
    h = item["frame"]
    caps = v.segs("CAPTIONS")
    run = next((s for s in caps if a_of(s) < h < b_of(s)), None)
    nxt = next((s for s in caps if s is not run and a_of(s) == h), None)
    if run is None:
        return no(item, "the caption isn't where the gate saw it (the project changed since the check)")
    if nxt is None:
        return no(item, WHY["caption-lock"])
    tname = next(x["name"] for x in v.tracks if any(s is run for s in x["t"]["segments"]))

    def apply(run=run, nxt=nxt):
        run["target_timerange"]["duration"] = nxt["target_timerange"]["start"] - run["target_timerange"]["start"]
    return Fix(item, True, f"{v.text(run)!r} ends on the voice clip's first frame, where {v.text(nxt)!r} already starts", [f"track:{tname}"], apply)


PLANS = {"caption-lock": plan_caption_lock, "caption-missing": plan_caption_missing, "jitter": plan_jitter, "caption-gap": plan_caption_gap, "caption-end": plan_caption_end, "caption-short": plan_caption_short,
         "aroll-sound": plan_aroll_sound, "broll-sound": plan_broll_sound, "vo-peak": plan_vo_peak,
         "caption-punct": plan_caption_punct, "caption-overlap": plan_caption_overlap, "popup-edge": plan_popup_edge}


def shown_path(path, start):
    """`path` relative to `start` for messages, else in full: os.path.relpath raises when they're on different drives
    (2026-12-05: --list crashed with the job on D: and the gate's cached run in PEEAK\\cache on C:)."""
    try:
        return os.path.relpath(path, start)
    except ValueError:
        return path


# ---------------------------------------------------------------- planning a project
class Ctx:
    def __init__(self, project, job=None, report=None, gate_out=None):
        self.src = PD.find_project(project)
        self.P = QF.Project(self.src)
        self.name = self.P.name
        self.job = job_of(self.name, job, self.P)
        try:
            self.cutnames = {c["n"] for c in json.load(open(os.path.join(self.job, "_analysis", "cutlist.json"), encoding="utf-8")) if "n" in c}
        except Exception:
            self.cutnames = set()
        fp = self.fp = QF.fingerprint(self.src)
        cache = gate_out or os.path.join(CACHE, self.name)
        if report:
            self.report, self.report_path, self.fresh = json.load(open(report, encoding="utf-8")), report, False
        else:
            best = newest_report(self.job, self.name)
            cached = os.path.join(cache, "qc_report.json")
            try:
                cr = json.load(open(cached, encoding="utf-8")) if os.path.isfile(cached) else None
            except Exception:
                cr = None
            if best and best[2].get("fingerprint") == fp:            # the studio's own report is current
                self.report, self.report_path, self.fresh = best[2], best[1], False
            elif cr and cr.get("fingerprint") == fp and cr.get("project") == self.name:
                self.report, self.report_path, self.fresh = cr, cached, False
            else:                                                     # run it now, into the cache (never the job folder)
                self.report, self.report_path = run_gate(self.job, self.src, cache)
                self.fresh = True
        self.views = {n: View(t["doc"], self.src, self.job, self.cutnames) for n, t in self.P.tl.items()}

    def items(self):
        out = []
        for x in self.report.get("findings", []):
            if x.get("frame") is None or x.get("timeline") not in self.views:
                continue
            out.append({"key": f"gate|{x['check']}|{x['timeline']}|{x['frame']}", "sev": x["sev"], "check": x["check"],
                        "timeline": x["timeline"], "frame": x["frame"], "t": x.get("t"), "tc": x.get("tc"), "msg": x.get("msg", "")})
        return out

    def plan(self, item):
        if item["sev"] == "INFO":
            return no(item, "information only")
        fn = PLANS.get(item["check"])
        if fn is None:
            return no(item, WHY.get(item["check"], "not a machine fix: send it to the editor"))
        try:
            return fn(self, self.views[item["timeline"]], item)
        except Exception as e:                                   # a fixer that trips stays a "no", never a crash
            return no(item, f"couldn't plan this fix ({type(e).__name__}: {e})")


def describe(fx):
    d = {k: fx.item[k] for k in ("key", "sev", "check", "timeline", "frame", "t", "msg")}
    d["fixable"] = fx.ok
    d["plan" if fx.ok else "why"] = fx.text
    return d


def select(ctx, plans, spec):
    """The fixes to make for 'all' or a list of keys (each key also brings the same moment on the other timelines)."""
    byk = {p.item["key"]: p for p in plans}
    skipped = []
    if spec.strip().lower() == "all":
        return [p for p in plans if p.ok], [{"key": p.item["key"], "why": p.text} for p in plans if not p.ok and p.item["sev"] != "INFO"]
    chosen = {}
    for k in [k.strip() for k in spec.split(",") if k.strip()]:
        p = byk.get(k)
        if p is None:
            skipped.append({"key": k, "why": "this marker isn't in the newest gate report (the project changed since the check?)"})
            continue
        if not p.ok:
            skipped.append({"key": k, "why": p.text})
            continue
        chosen[k] = p
        for q in plans:                                        # the same moment on the other timelines
            if q.ok and q.item["key"] not in chosen and q.item["check"] == p.item["check"] and q.item["timeline"] != p.item["timeline"]:
                same = (q.ident == p.ident) if p.ident else (q.item["msg"] == p.item["msg"])
                if same:
                    chosen[q.item["key"]] = q
    return list(chosen.values()), skipped


def apply_all(ctx, fixes):
    """Every fix that doesn't move time first (they find their clips by the gate's frames), then the joins, latest first."""
    done = []
    for fx in sorted(fixes, key=lambda q: (q.item["check"] == "jitter", q.order)):
        fx.apply()
        done.append(fx)
    return done


# ---------------------------------------------------------------- main
KIND = {"v": "fix"}


def emit(res, code):
    """The last line, always with the keys peeak.'s server reads (--list: items; --fix: fixed, skipped, gate, fingerprint)."""
    res.setdefault("error", None)
    if KIND["v"] == "list":
        res.setdefault("items", [])
    else:
        for k, v in (("fixed", []), ("skipped", []), ("gate", None), ("fingerprint", None)):
            res.setdefault(k, v)
    print("RESULT " + json.dumps(res, ensure_ascii=False))
    return code


def main(argv):
    args = list(argv)
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    def take(flag, n=1):
        if flag not in args:
            return None
        i = args.index(flag)
        if n == 0:
            del args[i]
            return True
        v = args[i + 1]
        del args[i:i + 2]
        return v
    lst, write = take("--list", 0), take("--write", 0)
    in_place, new_version = take("--in-place", 0), take("--new-version", 0)
    spec, to, out_dir = take("--fix"), take("--to"), take("--out-dir")
    if in_place and (new_version or to or out_dir):
        print("--in-place fixes the project itself; --new-version, --to and --out-dir make a copy: pick one")
        return 2
    in_place = bool(in_place) or (QF.V1_IN_PLACE and not (new_version or to or out_dir))
    report, gate_out, job, bdir = take("--report"), take("--gate-out"), take("--job"), take("--backup-dir")
    rdir = take("--report-dir")
    if len(args) != 1 or (not lst and spec is None):
        print(__doc__)
        return 2
    KIND["v"] = "list" if lst else "fix"
    t0 = time.time()
    try:
        ctx = Ctx(args[0], job, report, gate_out)
    except (Stop, SystemExit) as e:
        return emit({"ok": False, "project": args[0], "error": str(e)}, 1)
    items = ctx.items()
    plans = [ctx.plan(it) for it in items]
    if lst:
        nfix = sum(p.ok for p in plans)
        print(f"warn_fix: {ctx.name!r}: {len(items)} gate findings with a place; {nfix} with a machine fix "
              f"(gate report {shown_path(ctx.report_path, ctx.job)}{', run just now' if ctx.fresh else ''}: {gate_line(ctx.report)})")
        for p in plans:
            print(f"  {p.item['key']:<38} {'fix' if p.ok else ' - '}  {p.text}")
        return emit({"ok": True, "project": ctx.name, "report": ctx.report_path, "gate": gate_line(ctx.report),
                     "items": [describe(p) for p in plans]}, 0)
    fixes, skipped = select(ctx, plans, spec)
    if not fixes:
        return emit({"ok": False, "project": ctx.name, "fixed": [], "skipped": skipped, "error": "nothing to fix with a machine fix"}, 1)
    scope = sorted({s for fx in fixes for s in fx.scope})
    apply_all(ctx, fixes)
    print(f"warn_fix: {ctx.name!r}: {len(fixes)} fix(es); scope {','.join(scope)}")
    changed = 0
    for n, t in ctx.P.tl.items():
        if t["doc"] == t["orig"]:
            continue
        ch = PD.compare_timeline(n, t["orig"], t["doc"])
        changed += len(ch)
        for c in ch[:400]:
            print(f"    {n:5s} {c['track']}{' #' + str(c['clip']) if c.get('clip') else ''} [{c['cls']}] {c['what']}")
        if len(ch) > 400:
            print(f"    {n:5s} ... and {len(ch) - 400} more")
    for fx in fixes:
        print(f"  fix {fx.item['key']}: {fx.text}")
    fixed = [fx.item["key"] for fx in fixes]
    if not write:
        print(f"  {changed} field(s) change. Dry run: add --write to make it.")
        return emit({"ok": True, "dry_run": True, "project": ctx.name, "would_fix": fixed, "skipped": skipped,
                     "plans": {fx.item["key"]: fx.text for fx in fixes}, "fields": changed}, 0)
    dst_name = ctx.name if in_place else (to or QF.next_name(ctx.name))
    if not out_dir and QF.capcut_open():
        return emit({"ok": False, "project": ctx.name, "fixed": [], "skipped": skipped,
                     "error": "CapCut is open: save and close it, then click fix again (the fix is made from the saved files)"}, 1)
    # 1. a trial copy, the scope check and the gate on it, before anything real is written
    trial = tempfile.mkdtemp(prefix="warnfix_")
    try:
        try:
            tdst, _ = QF.write_version(ctx.P, dst_name, trial, False, trial)
        except QF.Stop as e:
            return emit({"ok": False, "project": ctx.name, "fixed": [], "skipped": skipped, "error": str(e)}, 1)
        res = PD.run(ctx.src, tdst, scope)
        if res.get("pass") is False:
            bad = "; ".join(f"{c['timeline']} {c['track']} [{c['cls']}] {c['what']}" for c in res["out_of_scope"][:5])
            return emit({"ok": False, "project": ctx.name, "fixed": [], "skipped": skipped,
                         "error": f"the fix changed something outside its scope, so nothing was made: {bad}"}, 1)
        after, after_path = run_gate(ctx.job, tdst, os.path.join(trial, "_gate"))
        b4, af = fail_counts(ctx.report), fail_counts(after)
        new_fail = {c: n for c, n in af.items() if n > b4.get(c, 0)}
        if new_fail and not ctx.fresh:
            # the report may be older than the gate's own checks: compare with the gate run on the original now
            src_now, _ = run_gate(ctx.job, ctx.src, os.path.join(trial, "_gate_src"))
            b4 = fail_counts(src_now)
            new_fail = {c: n for c, n in af.items() if n > b4.get(c, 0)}
        if new_fail:
            lines = [f"{x['timeline']} {x.get('tc') or ''} {x['check']}: {x['msg']}" for x in after["findings"]
                     if x["sev"] == "FAIL" and x["check"] in new_fail][:5]
            return emit({"ok": False, "project": ctx.name, "fixed": [], "skipped": skipped, "gate": gate_line(after),
                         "error": "the fix would add a gate FAIL, so nothing was made: " + " | ".join(lines)}, 1)
        tfp = QF.fingerprint(tdst)
        bk_job = bdir or ctx.job
        if in_place:
            # 2. the same fixes into the project itself, under its lock; the saved files must be the trial's exactly
            from capcut_lock import project_lock
            try:
                with project_lock(ctx.name, f"warn_fix --write (in place) pid {os.getpid()}"):
                    if QF.fingerprint(ctx.src) != ctx.fp:
                        return emit({"ok": False, "project": ctx.name, "fixed": [], "skipped": skipped,
                                     "error": "the project was saved again while the fix was being checked: click fix again"}, 1)
                    saved = {}
                    for t in ctx.P.tl.values():
                        for f in t["files"]:
                            saved[f] = open(f, "rb").read()
                    for fn in ("draft_content.json", "draft_info.json", "template-2.tmp"):
                        f = os.path.join(ctx.src, fn)
                        if os.path.isfile(f):
                            saved[f] = open(f, "rb").read()
                    try:
                        dst, bk = QF.write_version(ctx.P, dst_name, None, True, bk_job)
                        fp = QF.fingerprint(dst)
                        why = None if fp == tfp else "the saved files are not the checked trial's"
                    except QF.Stop as e:
                        return emit({"ok": False, "project": ctx.name, "fixed": [], "skipped": skipped, "error": str(e)}, 1)
                    except Exception as e:
                        why = f"the write failed ({type(e).__name__}: {e})"
                    if why:
                        bad = QF.restore(saved)
                        return emit({"ok": False, "project": ctx.name, "fixed": [], "skipped": skipped,
                                     "error": why + (f"; could NOT put back {bad}: copy them back from the backup" if bad
                                                     else "; every file was put back as it was")}, 1)
            except RuntimeError as e:
                return emit({"ok": False, "project": ctx.name, "fixed": [], "skipped": skipped, "error": str(e)}, 1)
            res2 = dict(res, new=ctx.name, new_dir=dst)       # the trial's scope check, on the same bytes
        else:
            # 2. a copy (only when the user asked for one)
            try:
                dst, bk = QF.write_version(ctx.P, dst_name, out_dir, False, bk_job)
            except QF.Stop as e:
                return emit({"ok": False, "project": ctx.name, "fixed": [], "skipped": skipped, "error": str(e)}, 1)
            res2 = PD.run(ctx.src, dst, scope)
        fp = QF.fingerprint(dst)
        gate = gate_line(after)
        if fp != tfp:                                          # not the trial's files: check the real one again
            after, after_path = run_gate(ctx.job, dst, os.path.join(trial, "_gate2"))
            gate = gate_line(after)
        # keep the new version's report beside the job's other gate reports, so peeak. shows its markers (as the fast lane)
        keep = rdir or os.path.join(ctx.job, "_analysis", "studio", "autofix_" + time.strftime("%Y%m%d_%H%M%S") + "_" + dst_name.split()[-1])
        if not out_dir or rdir:
            os.makedirs(keep, exist_ok=True)
            for fn in ("qc_report.json", "qc_report.md"):
                p = os.path.join(os.path.dirname(after_path), fn)
                if os.path.isfile(p):
                    shutil.copy2(p, os.path.join(keep, fn))
        print(PD.report(res2))
        print(f"FINGERPRINT {fp}")
        ok = res2.get("pass") is not False
        return emit({"ok": ok, "project": os.path.basename(dst), "project_dir": dst, "from": ctx.name, "fixed": fixed if ok else [],
                     "skipped": skipped, "gate": gate, "gate_before": gate_line(ctx.report), "fingerprint": fp, "backup": bk,
                     "plans": {fx.item["key"]: fx.text for fx in fixes}, "secs": round(time.time() - t0, 1),
                     "in_place": bool(in_place),
                     "error": None if ok else "project_diff found a change outside the fixes' scope in the new version: check it"},
                    0 if ok else 1)
    finally:
        shutil.rmtree(trial, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
