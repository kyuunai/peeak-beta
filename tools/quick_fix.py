r"""Fast-lane fixes on a CapCut project, written into the job's one project, V1, in place (BETA 0.05 PR-STUDIO-04,
R-CAPCUT-03; user 2026-11-20, "Top 3 first": "A fast lane for small fixes"; user 2026-11-23: "only make v1 ... apply the
changes to v1 only ... so that no new versions are being made").

usage: quick_fix.py "<project>" <fixes ...>                    dry run: every field that would change, nothing written
       quick_fix.py "<project>" <fixes ...> --write            fix the project itself, in place (capcut.versions =
                                                               v1_in_place; --in-place says the same and is still taken)
       quick_fix.py "<project>" --write                        no fixes: only the round's snapshot (the backup below),
                                                               taken before an editor round on V1; nothing changes
       quick_fix.py "<project vN>" <fixes ...> --write --new-version   make "<... vN+1>" instead: only when the user asks
                                                               for a separate copy (capcut.versions = next_version did
                                                               this by default before 2026-11-23)

--write needs CapCut closed and the project not open in it (.locked). In place it holds the project's lock
(capcut_lock.project_lock: no other tool writes it meanwhile), backs up every timeline file and the project-root copies to
<job>\_edit\capcut_backup_<date_time>_<version> (the round's snapshot: copying them back undoes the round), applies the
fixes to the file CapCut loads on every timeline asked (draft_content.json and its template-2.tmp copy once CapCut has
opened the project, else draft_info.json), keeps the project-root copy of the main timeline identical, then reads the
saved files back and checks them against the project as it was, limited to the fixes' own scope. Anything else changed,
or a file that won't read back: every file is put back as it was and it stops. With --new-version (or --to, --out-dir) it
copies the project instead, registers the copy in CapCut's list and runs the before / after check (project_diff.py).

TL = timelines: H1,H2,BODY | hooks (every H<n>) | all.  TRACK = A-ROLL, B-ROLL, CAPTIONS, HOOK, EMOJI, VO ...
SEL = a clip: its number on the track counting from 1 (as the player shows it), its CapCut segment id, all, or for text
      tracks the clip's words in quotes ("free shipping").

fixes
  --emoji-fit TL               each hook's emoji fully inside its line's red box: centred between the last word's ink and
                               the box's right edge (equal gaps), centred on the line, sized by --emoji-scale. Measured
                               with peeak.'s text layout (review_render.text_layout, calibrated on CapCut)
  --emoji-scale 0.05           CapCut scale of the emoji (default: the low end of hook.emoji_scale_pct)
  --emoji-png FILE | "H1=FILE;H2=FILE"   the emoji picture; a bare file name is looked up in the library EMOJI folder
  --text "TL:TRACK:SEL=new words"        replace a text clip's words (\n = new line); the style range follows
  --replace "TL:TRACK:old=>new"          replace whole words in every text clip on the track (case-sensitive)
  --set "TL:TRACK:SEL:field=value"       a clip field: clip.transform.x / clip.transform.y (-1..1 from the centre, y up),
                               capcut.x / capcut.y (CapCut's own X / Y in px from the centre, y up), scale (x and y),
                               clip.rotation, clip.alpha, volume, visible
  --off "TL:TRACK:SEL"                   a clip turned off (hidden), exactly --set "TL:TRACK:SEL:visible=false": the
                               segment's "visible": false, which is how CapCut itself marks a clip hidden with Hide clip
                               (the only field that differs, seen in the reviewers' saved projects; CapCut's export and
                               peeak. both leave it out). The clip stays on the timeline; turn it back on with
                               --set "...:visible=true" ("H1:POP-UP:1", "all:B-ROLL:3")
  --look "TL:TRACK:SEL:field=value"      text look on the clip's material: size, bold (true/false), color (#rrggbb),
                               stroke (outline width, 0 = none), font (a font file, or "bold" = CapCut Sans Text Bold),
                               or any material field (line_spacing, background_color ...)
  --trim "TL:A-ROLL:SEL:head=N" | tail=N  a cut moved by N frames: N off the clip's head or tail (N < 0 gives frames back),
                               with its VO clip, and everything after moves with it on every track (a ripple: picture,
                               voice and captions stay together). A clip across the cut gets shorter or longer; a caption
                               starting on the clip head keeps that start (caption.lock_to_vo); one ending at a given-back
                               tail holds through. The build's framing keyframe pairs follow the new first and last frame.
                               Stops on: an animated keyframe, a speed change, a clip that would vanish, no media or audio
                               to give back, the same footage moment shown twice (stutter), a voice that doesn't cut with
                               the clip. With more than one timeline, SEL is the clip's moment: @<seconds> or f<frame> in
                               the first timeline named, or <TL>@<seconds>; the others are matched by the same footage
                               moment ("BODY,H1,H2,H3:A-ROLL:BODY@15.70:head=2").
                               N is at most studio.fast_lane_max_f (6) frames.
  --trim "TL:A-ROLL:SEL:tail=auto" | head=auto   the frames measured on the clip's own VO audio (the media past the
                               cut), then given back as above: tail = until the voice and any final fricative or release
                               (3 kHz+ band) have decayed to the take's floor, plus one frame of that floor so the decay
                               isn't clipped on its last audible bit (a stop release after a closure, R-CUT-05, is
                               followed); head = back to the frame where the first sound starts (R-CUT-03). Each frame's
                               level is its mean power, full band and 3 kHz+, against the floor of this timeline's VO
                               media (10th percentile). The dry run prints every frame's dB. It stops instead of guessing
                               when: the sound is already at the floor at the cut (nothing to give back), a new sound
                               starts (a breath or the next word: by ear), the sound doesn't settle within the cap, or
                               there is no VO clip or audio. At most studio.fast_lane_auto_max_f (12) frames.
  --move "TL:TRACK:SEL:start=N" | end=N | both=N   a caption's, the hook's, an emoji's or a B-roll clip's edge (or the
                               whole clip) N frames later (N < 0: earlier), no ripple. On a text track the back-to-back
                               neighbour keeps touching (the shared edge moves); on a video track a clip it would run
                               into stops the fix. SEL as above, or the caption's words in quotes, matched in each
                               timeline ("all:CAPTIONS:\"Old Spice or Axe why?\":start=-6"). N is at most
                               studio.fast_lane_max_f (6) frames.
  --move "TL:TRACK:SEL:end=@A-ROLL:<n>" | start=@A-ROLL:<n>   the edge lands exactly on A-roll clip n's end (or start),
                               n counted from 1 as the player shows it ("H1:B-ROLL:3:end=@A-ROLL:36"). Any track and
                               either edge of the target: @<TRACK>:<n>:start|end ("H1:B-ROLL:2:start=@CAPTIONS:40:start").
                               The target is found in each timeline: by number in the only (or first) timeline named,
                               and in the others by the same footage moment or words. It becomes a frame offset and takes
                               the --move checks above. On B-ROLL there is no frame cap (only those checks); on other
                               tracks studio.fast_lane_max_f still holds. Not with both=. If a --trim in the same call
                               moves the target's edge but not this one, it stops: run that move in a second call.
                               Several timing fixes run in one call: the moves first, then the trims, latest first.
pictures (2026-11-25, "fast food" revisions: a B-roll swap or a pop-up added is one command, no editor agent)
  --swap "TL:TRACK:SEL=<media>[@<source start s>]"   a B-roll / pop-up clip shows another video or picture, keeping its
                               timing, place, scale and keyframes (moved with the new source start: R-CAPCUT-04). A video
                               starts at the source time given, else the old one when the new media is long enough, else
                               0; a still keeps the clip's length. Not on A-ROLL or VO (trim only). SEL as --trim's, so
                               "all:B-ROLL:H1@4.2=..." swaps the same clip in every timeline ("H1:B-ROLL:3=D:\x\new.mov@2.5")
  --add "TL:TRACK:start=<edge>:end=<edge>=<media>[@<source start s>]"   a new clip on a B-roll or pop-up track; an edge is a
                               frame (123 / f123), @<seconds>, or @<TRACK>:<n>[:start|end] (clip n's same edge unless
                               named; the only form with several timelines, matched there by the same footage moment).
                               In the format of a clip already on that track (else another picture track); B-roll covers
                               the canvas, a pop-up fits inside the 4:5 area at studio.popup_fit_pct (70) % (a picture, not the whole frame), centred: then
                               --set capcut.x / capcut.y / scale in the same call. Stops when a clip is already there
                               ("H1:B-ROLL:start=@A-ROLL:4:end=@A-ROLL:5=D:\x\shower.mov@1.0")
  --remove "TL:TRACK:SEL"                the clip leaves the timeline (--off only hides it); the gap stays, nothing moves.
                               Not A-ROLL or VO. Removes run first, then swaps, then adds, then the other fixes, so clip
                               numbers in --set / --move / --trim count after them.
                               Look at every new clip's strip (project_diff.py --stills, newclip_*.png): 4:5, scale, faces.
other
  --relink "TRACK=<folder>"             every clip on TRACK (all timelines) shows the same-named file from <folder>
                               (the denoised VO: tools\vo_denoise.py writes <job>\_edit\audio_segments_dn); a wav must
                               have exactly the old file's samples, so no in or out point moves (2026-11-24)
  --new-version     a copy as v<N+1> instead of fixing in place (only on the user's ask)
  --to "<name>"     a copy under this name (implies a copy)       --job <folder>   the job folder (default from the name)
  --out-dir <dir>   write a copy there instead of CapCut's drafts folder, not registered (tests)
Exit 0 = done (or dry run shown), 1 = a fix could not be made or the before / after check found something else moved.
"""
import copy, glob, hashlib, json, os, re, shutil, subprocess, sys, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "PEEAK"))
import project_diff as PD
import peeak_paths
try:
    from brain_settings import S
except Exception:
    def S(key, default=None):
        return default

DRAFTS = PD.DRAFTS
# friends' bug report, 2026-12-01: the emoji folder and the job folders were the author's Z:\ and C:\ paths, written in
EMOJI_LIB, EMOJI_LOOKED = peeak_paths.library_file("09 POP-UPS & GRAPHICS", "EMOJI")
WORKS = peeak_paths.work_root()
_esp = S("hook.emoji_scale_pct", (5, 6))
EMOJI_SCALE = (_esp[0] if isinstance(_esp, (tuple, list)) else _esp) / 100.0
# one CapCut project per job (user 2026-11-23): --write fixes it in place unless a copy is asked for
V1_IN_PLACE = str(S("capcut.versions", "v1_in_place") or "v1_in_place").strip().lower() != "next_version"


class Stop(Exception):
    pass


# ---------------------------------------------------------------- the project's files
def capcut_open():
    """Is CapCut running? Asked twice; when Windows still can't tell (tasklist failed or timed out) it counts as open, as in
    peeak. since 2026-12-01: a write while CapCut has the project open can be overwritten or corrupt it (2026-12-05: an
    error used to mean "closed")."""
    err = None
    for _ in range(2):
        try:
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/NH"], capture_output=True, text=True, timeout=30).stdout
            return "capcut.exe" in out.lower()
        except Exception as e:
            err = e
    print(f"(could not tell whether CapCut is running: {type(err).__name__}: {err}; counted as open, to be safe)", file=sys.stderr)
    return True


def loaded_files(folder):
    """The files to fix in one timeline folder: draft_content.json (+ template-2.tmp when it is a copy of it) once
    CapCut has opened the project, else draft_info.json."""
    dc, ti, tp = (os.path.join(folder, n) for n in ("draft_content.json", "draft_info.json", "template-2.tmp"))
    if os.path.isfile(dc):
        out = [dc]
        if os.path.isfile(tp) and open(tp, "rb").read() == open(dc, "rb").read():
            out.append(tp)
        return out
    return [ti] if os.path.isfile(ti) else []


def json_format(raw, d):
    """The separators and escaping that reproduce the file exactly, so only the fixed fields change in it."""
    for kw in ({"ensure_ascii": False}, {"ensure_ascii": False, "separators": (",", ":")},
               {"ensure_ascii": True}, {"ensure_ascii": True, "separators": (",", ":")}):
        if json.dumps(d, **kw) == raw:
            return kw
    return {"ensure_ascii": False, "separators": (",", ":")}


def fingerprint(proj):                                     # the same as tools\qc_project.py
    h = hashlib.sha1()
    files = [os.path.join(proj, "Timelines", "project.json")] + [os.path.join(proj, n) for n in ("draft_info.json", "draft_content.json")]
    files += sorted(glob.glob(os.path.join(proj, "Timelines", "*", "draft_*.json")))
    for f in files:
        if os.path.isfile(f):
            h.update(os.path.relpath(f, proj).encode("utf-8"))
            h.update(open(f, "rb").read())
    return h.hexdigest()


class Project:
    def __init__(self, folder):
        self.dir = folder
        self.name = os.path.basename(folder.rstrip("\\/"))
        pj = json.load(open(os.path.join(folder, "Timelines", "project.json"), encoding="utf-8"))
        self.main = pj.get("main_timeline_id")
        self.tl = {}                                       # name -> (id, [files], doc, raw, fmt)
        self.read_bytes = {}                               # every file a write may replace, as read (unchanged() checks them)
        for t in pj["timelines"]:
            if t.get("is_marked_delete"):
                continue
            files = loaded_files(os.path.join(folder, "Timelines", t["id"]))
            if not files:
                continue
            for f in files:
                self.read_bytes[f] = open(f, "rb").read()
            raw = self.read_bytes[files[0]].decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")  # as text-mode read gave it
            d = json.loads(raw)
            self.tl[t["name"]] = {"id": t["id"], "files": files, "doc": d, "orig": copy.deepcopy(d), "fmt": json_format(raw, d)}
        for fn in ("draft_content.json", "draft_info.json", "template-2.tmp"):
            f = os.path.join(folder, fn)
            if os.path.isfile(f):
                self.read_bytes[f] = open(f, "rb").read()

    def changed_since_read(self):
        """2026-12-05: the files that differ on disk from what this run read (CapCut or another tool saved in between)."""
        out = []
        for f, b in self.read_bytes.items():
            try:
                now = open(f, "rb").read()
            except OSError:
                now = None
            if now != b:
                out.append(f)
        return out

    def names(self, spec):
        spec = spec.strip()
        if spec.lower() == "all":
            return list(self.tl)
        if spec.lower() == "hooks":
            return [n for n in self.tl if re.match(r"^H\d+$", n, re.I)]
        out = []
        for n in spec.split(","):
            n = n.strip()
            hit = [k for k in self.tl if k.upper() == n.upper()]
            if not hit:
                raise Stop(f"no timeline {n!r} (the project has {', '.join(self.tl)})")
            out.append(hit[0])
        return out


# ---------------------------------------------------------------- finding clips
def mats(d):
    out = {}
    for kind, lst in (d.get("materials") or {}).items():
        if isinstance(lst, list):
            for m in lst:
                if isinstance(m, dict) and "id" in m:
                    out[m["id"]] = (kind, m)
    return out


def track(d, name):
    for tn, t in PD.Doc(d).tracks:
        if tn.upper() == name.upper():
            return t
    return None


def text_of(m):
    try:
        return json.loads(m.get("content") or "{}").get("text", "")
    except Exception:
        return m.get("recognize_text", "")


def select(d, tname, sel):
    """[(clip number, segment)] on the track for a selector."""
    t = track(d, tname)
    if t is None:
        return []
    segs = list(enumerate(t["segments"], 1))
    sel = sel.strip()
    if sel.lower() == "all":
        return segs
    if re.fullmatch(r"\d+", sel):
        k = int(sel)
        return [x for x in segs if x[0] == k]
    if re.fullmatch(r"[0-9A-Fa-f-]{36}", sel):
        return [x for x in segs if x[1]["id"].upper() == sel.upper()]
    words = sel.strip("\"'")
    M = mats(d)
    return [x for x in segs if text_of(M.get(x[1]["material_id"], ("", {}))[1]).strip() == words.strip()]


def u16(s):
    return len(s.encode("utf-16-le")) // 2


# ---------------------------------------------------------------- fixes
def set_text(m, new):
    """New words in a CapCut text material, keeping its look. Returns the old words."""
    c = json.loads(m["content"])
    old = c.get("text", "")
    styles = c.get("styles") or []
    if len(styles) == 1 and list(styles[0].get("range") or [0, u16(old)]) == [0, u16(old)]:
        styles[0]["range"] = [0, u16(new)]
    elif u16(new) != u16(old) and styles:
        raise Stop(f"rich text with {len(styles)} styles: change these words in CapCut or through the editor ({old!r})")
    c["text"] = new
    m["content"] = json.dumps(c, ensure_ascii=False)
    if m.get("recognize_text") == old:
        m["recognize_text"] = new
    return old


def fix_text(P, spec, log):
    left, new = spec.split("=", 1)
    tls, tname, sel = left.split(":", 2)
    new = new.replace("\\n", "\n")
    for n in P.names(tls):
        d = P.tl[n]["doc"]
        hits = select(d, tname, sel)
        if not hits:
            raise Stop(f"{n}: no clip {sel!r} on {tname}")
        M = mats(d)
        for k, s in hits:
            old = set_text(M[s["material_id"]][1], new)
            log.append(f"{n} {tname} #{k}: words {old!r} -> {new!r}")
    return [f"text:{tname}"]


def fix_replace(P, spec, log):
    left, new = spec.split("=>", 1)
    tls, tname, old = left.split(":", 2)
    pat = re.compile(r"(?<!\w)" + re.escape(old) + r"(?!\w)")
    total = 0
    for n in P.names(tls):
        d = P.tl[n]["doc"]
        M = mats(d)
        t = track(d, tname)
        if t is None:
            continue
        done = set()
        for k, s in enumerate(t["segments"], 1):
            mid = s["material_id"]
            if mid in done:
                continue
            m = M.get(mid, ("", {}))[1]
            w = text_of(m)
            if pat.search(w):
                nw = pat.sub(new, w)
                set_text(m, nw)
                done.add(mid)
                total += 1
                log.append(f"{n} {tname} #{k}: {w!r} -> {nw!r}")
    if not total:
        raise Stop(f"{old!r} is not in any clip on {tname}")
    return [f"text:{tname}"]


def parse_value(v):
    try:
        return json.loads(v)
    except Exception:
        return v


def fix_relink(P, spec, log):
    """--relink "TRACK=<folder>": every clip on TRACK (all timelines) shows the same-named file from <folder> instead
    (2026-11-24, REVISION PROBLEMS D4: the denoised VO from tools\vo_denoise.py). Only when that file exists and, for a
    wav, has exactly the old one's samples, rate and channels, so every clip keeps its in and out points."""
    import wave
    tname, folder = spec.split("=", 1)
    tname, folder = tname.strip(), os.path.abspath(folder.strip().strip('"'))
    if not os.path.isdir(folder):
        raise Stop(f"--relink: no folder {folder}")

    def wav_shape(p):
        with wave.open(p) as w:
            return w.getnframes(), w.getframerate(), w.getnchannels()
    done, seen = 0, set()
    for n, t in P.tl.items():
        d = t["doc"]
        tr = track(d, tname)
        if tr is None:
            continue
        M = mats(d)
        for s in tr.get("segments", []):
            kind, m = M.get(s.get("material_id"), ("", {}))
            old = m.get("path") or ""
            if not old or old.startswith("##_draftpath"):
                continue
            new = os.path.join(folder, os.path.basename(old))
            if os.path.normcase(os.path.abspath(old)) == os.path.normcase(new):
                continue
            if not os.path.isfile(new):
                raise Stop(f"--relink: {os.path.basename(old)} is not in {folder}")
            if old.lower().endswith(".wav") and os.path.isfile(old) and wav_shape(old) != wav_shape(new):
                raise Stop(f"--relink: {os.path.basename(new)} is not the same length / rate / channels as the clip's "
                           f"file: every in and out point would move")
            m["path"] = new.replace("\\", "/") if "/" in old else new
            if (n, m.get("id")) not in seen:
                seen.add((n, m.get("id")))
                done += 1
    if not done:
        raise Stop(f"--relink: nothing on {tname} to point at {folder}")
    log.append(f"{tname}: {done} clip file(s) now from {folder}")
    return [f"media:{tname}"]


# ---------------------------------------------------------------- picture clips: swap, add, remove (2026-11-25, the
# peeak. session for the user's "fast food" revisions: "it's as easy as removing the old object and adding a new one, or
# adding an object that isn't there ... a b-roll here or ... a pop-up picture here")
PHOTO_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
PHOTO_US = 10800000000                 # CapCut's length of a still's material (3 h)
NO_SWAP = ("A-ROLL", "VO")             # trim only, never replaced (sync.trim_only); the voice is relinked, never swapped
SAFE_Y = S("framing.safe_y_px", (285, 1635))
_FFP = glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg_*", "ffmpeg-*", "bin", "ffprobe.exe"))
FFPROBE = _FFP[0] if _FFP else "ffprobe"


def media_info(path):
    """{photo, width, height (as shown, rotation applied), duration_us, has_audio} of a picture or video file."""
    if not os.path.isfile(path):
        raise Stop(f"no file {path}")
    photo = path.lower().endswith(PHOTO_EXT)
    if not photo and not path.lower().endswith((".mp4", ".mov", ".m4v", ".webm", ".mkv")):
        raise Stop(f"{os.path.basename(path)}: not a picture ({', '.join(PHOTO_EXT)}) or a video this tool places")
    try:
        out = subprocess.run([FFPROBE, "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                             capture_output=True, text=True, timeout=60).stdout
        j = json.loads(out or "{}")
    except Exception as e:
        raise Stop(f"{os.path.basename(path)}: ffprobe could not read it ({e})")
    vs = [s for s in j.get("streams", []) if s.get("codec_type") == "video"]
    if not vs:
        raise Stop(f"{os.path.basename(path)}: no picture in it")
    v = vs[0]
    w, h = int(v.get("width") or 0), int(v.get("height") or 0)
    rot = 0
    for sd in v.get("side_data_list") or []:
        if "rotation" in sd:
            rot = int(float(sd["rotation"]))
    rot = rot or int(float((v.get("tags") or {}).get("rotate", 0) or 0))
    if abs(rot) % 180 == 90:
        w, h = h, w
    if not (w and h):
        raise Stop(f"{os.path.basename(path)}: no width / height")
    dur = None if photo else int(round(float((j.get("format") or {}).get("duration") or v.get("duration") or 0) * 1e6))
    if not photo and not dur:
        raise Stop(f"{os.path.basename(path)}: no length")
    return {"photo": photo, "width": w, "height": h, "duration_us": dur,
            "has_audio": any(s.get("codec_type") == "audio" for s in j.get("streams", []))}


def new_id():
    return str(uuid.uuid4()).upper()


def media_material(tmpl, path, info):
    """A videos material for path, in the template material's own format, with a new id."""
    m = copy.deepcopy(tmpl)
    m["id"] = new_id()
    old = tmpl.get("path") or ""
    m["path"] = path.replace("\\", "/") if "/" in old and "\\" not in old else path
    m["material_name"] = os.path.basename(path)
    m["type"] = "photo" if info["photo"] else "video"
    m["duration"] = PHOTO_US if info["photo"] else info["duration_us"]
    m["width"], m["height"] = info["width"], info["height"]
    m["has_audio"] = bool(info["has_audio"])
    for k in ("unique_id", "media_path", "local_id", "local_material_id", "material_url", "material_id", "reverse_path",
              "intensifies_path", "reverse_intensifies_path", "intensifies_audio_path", "cartoon_path"):
        if k in m:
            m[k] = ""
    if isinstance(m.get("crop"), dict):
        m["crop"] = {"upper_left_x": 0.0, "upper_left_y": 0.0, "upper_right_x": 1.0, "upper_right_y": 0.0,
                     "lower_left_x": 0.0, "lower_left_y": 1.0, "lower_right_x": 1.0, "lower_right_y": 1.0}
    if "crop_ratio" in m:
        m["crop_ratio"] = "free"
    if "crop_scale" in m:
        m["crop_scale"] = 1.0
    return m


def drop_unused(d, ids):
    """Materials no segment uses any more leave the timeline (a swapped or removed clip's own)."""
    used = set()
    for t in d.get("tracks", []):
        for s in t["segments"]:
            used.add(s.get("material_id"))
            used.update(s.get("extra_material_refs") or [])
    for kind, lst in (d.get("materials") or {}).items():
        if isinstance(lst, list):
            lst[:] = [m for m in lst if not (isinstance(m, dict) and m.get("id") in ids and m["id"] not in used)]


def media_arg(val):
    """'<path>[@<source start s>]' -> (path, start_us or None)."""
    val = val.strip().strip('"')
    m = re.fullmatch(r"(.+?)@([\d.]+)s?", val)
    if m and not os.path.isfile(val):
        return os.path.abspath(m.group(1).strip('"')), int(round(float(m.group(2)) * 1e6))
    return os.path.abspath(val), None


def picture_track(d, tname, n, what):
    t = track(d, tname)
    if t is None:
        raise Stop(f"{n}: no {tname} track")
    if t.get("type") != "video":
        raise Stop(f"{n}: {tname} is not a picture track ({what} places pictures and videos)")
    if tname.upper() in NO_SWAP:
        raise Stop(f"{what} on {tname}: A-roll clips are only trimmed, never replaced (sync.trim_only)")
    return t


def fit_scale(info, d, broll):
    """CapCut scale (1 = the media fitted inside the canvas): B-roll covers the whole canvas; a pop-up fits inside the 4:5
    area (framing.safe_y_px) at studio.popup_fit_pct of its width or height."""
    cc = d.get("canvas_config") or {}
    CW, CH = cc.get("width", 1080), cc.get("height", 1920)
    w, h = info["width"], info["height"]
    f0 = min(CW / w, CH / h)
    if broll:
        return max(CW / w, CH / h) / f0
    pct = float(S("studio.popup_fit_pct", 70)) / 100.0
    return pct * min(CW / w, (SAFE_Y[1] - SAFE_Y[0]) / h) / f0


def fix_swap(P, spec, log):
    """--swap "TL:TRACK:SEL=<media>[@src_start_s]": the clip shows other media, keeping its timing, place, scale and
    keyframes. A video starts at the given source time, else at the old one if the new media is long enough, else at 0."""
    left, val = spec.split("=", 1)
    tls, tname, sel = left.split(":", 2)
    tname = tname.strip()
    path, want = media_arg(val)
    info = media_info(path)
    names = P.names(tls)
    for n in names:
        picture_track(P.tl[n]["doc"], tname, n, "--swap")
    for n, k, s in pick(P, names, tname, sel):
        d = P.tl[n]["doc"]
        M = mats(d)
        kind, old = M.get(s["material_id"], ("", {}))
        if kind != "videos":
            raise Stop(f"{n} {tname} #{k}: no picture material to swap")
        dur = s["target_timerange"]["duration"]
        sp = float(s.get("speed") or 1.0)
        st = s.setdefault("source_timerange", {"start": 0, "duration": dur})
        s0 = st.get("start") or 0
        if info["photo"]:
            if abs(sp - 1) > 1e-6:
                raise Stop(f"{n} {tname} #{k} plays at speed {sp:g}: a still can't; the editor")
            s1, sdur = 0, dur
        else:
            sdur = st.get("duration") or int(round(dur * sp))
            s1 = want if want is not None else (s0 if old.get("type") != "photo" and s0 + sdur <= info["duration_us"] else 0)
            if s1 + sdur > info["duration_us"] + 1:
                raise Stop(f"{n} {tname} #{k}: {os.path.basename(path)} has {info['duration_us'] / 1e6:.2f} s; the clip needs "
                           f"{sdur / 1e6:.2f} s from {s1 / 1e6:.2f} s")
        for kf in s.get("common_keyframes") or []:             # keyframes run on source time (R-CAPCUT-04): follow the new start
            kl = kf.get("keyframe_list") or []
            if kl and kf_in_source_time(s, kl):
                for x in kl:
                    x["time_offset"] = int(round(s1 + (x["time_offset"] - s0)))
        m = media_material(old, path, info)
        d["materials"]["videos"].append(m)
        oid = s["material_id"]
        s["material_id"] = m["id"]
        st["start"], st["duration"] = int(s1), int(sdur)
        drop_unused(d, {oid})
        log.append(f"{n} {tname} #{k}: {old.get('material_name') or os.path.basename(old.get('path') or '?')} -> "
                   f"{os.path.basename(path)}" + ("" if info["photo"] else f" from {s1 / 1e6:.2f} s") +
                   f" ({info['width']}x{info['height']}; timing, place and keyframes kept: look at its newclip strip)")
    return [f"track:{tname}"]


def edge_us(P, names, spec, edge):
    """An --add edge: <frame>, f<frame>, @<seconds>, or @<TRACK>:<n>[:start|end] -> {timeline: microseconds}."""
    spec = spec.strip()
    m = re.fullmatch(r"@([A-Za-z][\w -]*):(\d+)(?::(start|end))?", spec)
    if m:
        which = m.group(3) or edge
        home = names[0]
        hits = select(P.tl[home]["doc"], m.group(1), m.group(2))
        if not hits:
            raise Stop(f"{home}: no clip {m.group(2)} on {m.group(1)}")
        a, b = span(hits[0][1])
        if len(names) == 1:
            return {home: a if which == "start" else b}
        out = {}
        for n, _, s in pick(P, names, m.group(1), f"{home}@{(a + (b - a) / 2) / 1e6:.4f}"):
            sa, sb = span(s)
            out[n] = sa if which == "start" else sb
        return out
    if len(names) > 1:
        raise Stop(f"--add {edge}={spec}: a frame or a time is one timeline's; with several, use @<TRACK>:<n>")
    m = re.fullmatch(r"@([\d.]+)s?", spec)
    if m:
        return {names[0]: grid(float(m.group(1)) * 1e6, 0)}
    m = re.fullmatch(r"f?(\d+)", spec)
    if not m:
        raise Stop(f"--add {edge}={spec}: give a frame, @<seconds> or @<TRACK>:<n>")
    return {names[0]: int(round(int(m.group(1)) * F_US))}


def template_clip(P, n, tname, photo):
    """(doc, segment) to copy a new clip's CapCut format from: this track here, then this track in the other timelines,
    then any picture track but A-ROLL; a still for a still where there is one."""
    order = [n] + [x for x in P.tl if x != n]
    for same_track in (True, False):
        for want_kind in (True, False):
            for x in order:
                d = P.tl[x]["doc"]
                M = mats(d)
                for tn, t in PD.Doc(d).tracks:
                    if t.get("type") != "video" or tn.upper() in NO_SWAP or (same_track and tn.upper() != tname.upper()):
                        continue
                    for s in t["segments"]:
                        kind, m = M.get(s.get("material_id"), ("", {}))
                        if kind == "videos" and (not want_kind or (m.get("type") == "photo") == photo):
                            return d, s
    raise Stop(f"no picture clip anywhere in the project to copy a clip's CapCut format from: the editor adds this one")


def fix_add(P, spec, log):
    """--add "TL:TRACK:start=<edge>:end=<edge>=<media>[@src_start_s]": a new clip on a B-roll or pop-up track."""
    m = re.fullmatch(r"([^:]+):([^:]+):start=(.+?):end=(.+?)=(.+)", spec.strip())
    if not m:
        raise Stop(f"--add {spec!r}: the form is TL:TRACK:start=<edge>:end=<edge>=<media>")
    tls, tname, sa, sb, val = (g.strip() for g in m.groups())
    path, want = media_arg(val)
    info = media_info(path)
    names = P.names(tls)
    A, B = edge_us(P, names, sa, "start"), edge_us(P, names, sb, "end")
    broll = re.sub(r"[^A-Z]", "", tname.upper()) == "BROLL"
    for n in names:
        d = P.tl[n]["doc"]
        t = picture_track(d, tname, n, "--add")
        a, b = A[n], B[n]
        if b - a < F_US - 1:
            raise Stop(f"{n}: the new clip would last less than a frame ({tc_us(a)} to {tc_us(b)})")
        if b > (d.get("duration") or doc_end(d)) + HALF_US:
            raise Stop(f"{n}: the new clip ends after the timeline ({tc_us(b)})")
        for k, s in enumerate(t["segments"], 1):
            x, y = span(s)
            if x < b - HALF_US and y > a + HALF_US:
                raise Stop(f"{n}: {tname} #{k} is there already ({tc_us(x)} to {tc_us(y)}): --swap it, or --remove it first")
        if not info["photo"]:
            s1 = want or 0
            if s1 + (b - a) > info["duration_us"] + 1:
                raise Stop(f"{n}: {os.path.basename(path)} has {info['duration_us'] / 1e6:.2f} s; the clip needs "
                           f"{(b - a) / 1e6:.2f} s from {s1 / 1e6:.2f} s")
        td, ts = template_clip(P, n, tname, info["photo"])
        TM = mats(td)
        s = copy.deepcopy(ts)
        s["id"] = new_id()
        mat = media_material(TM[ts["material_id"]][1], path, info)
        d["materials"]["videos"].append(mat)
        s["material_id"] = mat["id"]
        refs = []
        for r in ts.get("extra_material_refs") or []:
            if r not in TM:
                continue
            k2, m2 = TM[r]
            c = copy.deepcopy(m2)
            c["id"] = new_id()
            if k2 == "speeds":
                c["speed"] = 1.0
                c.pop("curve_speed", None)
            d["materials"].setdefault(k2, []).append(c)
            refs.append(c["id"])
        s["extra_material_refs"] = refs
        s["speed"] = 1.0
        s["target_timerange"] = {"start": int(a), "duration": int(b - a)}
        s["source_timerange"] = {"start": 0 if info["photo"] else int(want or 0), "duration": int(b - a)}
        s["common_keyframes"], s["keyframe_refs"] = [], []
        sc = fit_scale(info, d, broll)
        s["clip"] = {"scale": {"x": sc, "y": sc}, "rotation": 0.0, "rotation3d": [], "transform": {"x": 0.0, "y": 0.0},
                     "flip": {"vertical": False, "horizontal": False}, "alpha": 1.0}
        s["uniform_scale"] = {"on": True, "value": 1.0}
        s["visible"] = True
        if broll or info["photo"]:
            s["volume"] = 0.0
        same = [x for x in t["segments"] if x.get("render_index") is not None]
        if same:
            s["render_index"] = same[0]["render_index"]
            s["track_render_index"] = same[0].get("track_render_index", s.get("track_render_index"))
        t["segments"].append(s)
        t["segments"].sort(key=lambda q: q["target_timerange"]["start"])
        k = next(i for i, q in enumerate(t["segments"], 1) if q is s)
        log.append(f"{n} {tname} #{k} added: {os.path.basename(path)} {tc_us(a)} to {tc_us(b)}" +
                   ("" if info["photo"] else f", from {(want or 0) / 1e6:.2f} s") +
                   f", {'covering the canvas' if broll else 'inside the 4:5 area'} (scale {sc:.4f}): look at its newclip strip")
    return [f"track:{tname}"]


def fix_remove(P, spec, log):
    """--remove "TL:TRACK:SEL": the clip leaves the timeline (its own materials too). Not A-ROLL or VO (trim only)."""
    tls, tname, sel = spec.split(":", 2)
    tname = tname.strip()
    if tname.upper() in NO_SWAP:
        raise Stop(f"--remove on {tname}: A-roll and voice clips are only trimmed (sync.trim_only): --trim")
    names = P.names(tls)
    for n, k, s in pick(P, names, tname, sel):
        d = P.tl[n]["doc"]
        t = track(d, tname)
        M = mats(d)
        what = M.get(s["material_id"], ("", {}))[1]
        label = text_of(what) if t.get("type") == "text" else (what.get("material_name") or os.path.basename(what.get("path") or "?"))
        a, b = span(s)
        t["segments"] = [q for q in t["segments"] if q is not s]
        drop_unused(d, {s["material_id"], *(s.get("extra_material_refs") or [])})
        log.append(f"{n} {tname} #{k} removed: {label!r} {tc_us(a)} to {tc_us(b)} (the gap stays; nothing moves)")
    return [f"track:{tname}"]


def static_kf(s, props, value):
    """CR-105 (2026-12-14): the builder gives every clip keyframes, even a still framing (every value the same). Those
    don't move anything, so --set may change them all to the new value: True when it did. A real move (values that
    differ) is left alone (False) and still stops the fix."""
    lists = [x for x in s.get("common_keyframes") or [] if x.get("property_type") in props]
    vals = {round(float(kv["values"][0]), 9) for x in lists for kv in x.get("keyframe_list") or []}
    if len(vals) > 1:
        return False
    for x in lists:
        for kv in x.get("keyframe_list") or []:
            kv["values"] = [value]
    return True


def fix_set(P, spec, log):
    left, val = spec.split("=", 1)
    tls, tname, sel, field = left.split(":", 3)
    v = parse_value(val)
    scope = set()
    for n in P.names(tls):
        d = P.tl[n]["doc"]
        cc = d.get("canvas_config") or {}
        CW, CH = cc.get("width", 1080), cc.get("height", 1920)
        hits = select(d, tname, sel)
        if not hits:
            raise Stop(f"{n}: no clip {sel!r} on {tname}")
        for k, s in hits:
            kf = {x.get("property_type") for x in s.get("common_keyframes") or []}
            clip = s.setdefault("clip", {})
            f = field.strip()
            if f in ("capcut.x", "capcut.y", "clip.transform.x", "clip.transform.y"):
                ax = f[-1]
                tv = float(v) / ((CW if ax == "x" else CH) / 2) if f.startswith("capcut.") else float(v)
                if ("KFTypePositionX" if ax == "x" else "KFTypePositionY") in kf:
                    if not static_kf(s, ["KFTypePositionX" if ax == "x" else "KFTypePositionY"], tv):
                        raise Stop(f"{n} {tname} #{k} has position keyframes: move it in CapCut or through the editor")
                    log.append(f"{n} {tname} #{k}: static position keyframes ({ax}) -> {tv:.6f}")
                old = clip.setdefault("transform", {}).get(ax)
                clip["transform"][ax] = tv
                log.append(f"{n} {tname} #{k}: transform.{ax} {old} -> {tv:.6f}" + (f" (CapCut {ax.upper()} {v})" if f.startswith("capcut.") else ""))
                scope.add(f"place:{tname}")
            elif f == "scale":
                if kf & {"KFTypeScaleX", "KFTypeScaleY"}:
                    if not static_kf(s, ["KFTypeScaleX", "KFTypeScaleY"], float(v)):
                        raise Stop(f"{n} {tname} #{k} has scale keyframes: change it in CapCut or through the editor")
                    log.append(f"{n} {tname} #{k}: static scale keyframes -> {float(v)}")
                old = dict(clip.get("scale") or {})
                clip["scale"] = {"x": float(v), "y": float(v)}
                log.append(f"{n} {tname} #{k}: scale {old} -> {float(v)}")
                scope.add(f"place:{tname}")
            elif f.startswith("clip."):
                keys = f.split(".")[1:]
                o = clip
                for kk in keys[:-1]:
                    o = o.setdefault(kk, {})
                old = o.get(keys[-1])
                o[keys[-1]] = v
                log.append(f"{n} {tname} #{k}: {f} {old!r} -> {v!r}")
                scope.add(f"place:{tname}")
            elif f in ("volume", "visible"):
                old = s.get(f)
                s[f] = v
                log.append(f"{n} {tname} #{k}: {f} {old!r} -> {v!r}")
                scope.add(f"sound:{tname}" if f == "volume" else f"track:{tname}")
            else:
                raise Stop(f"--set {f!r}: not a field this tool sets (see --help)")
    return sorted(scope)


def fix_look(P, spec, log):
    import capcut_text_look as CTL
    left, val = spec.split("=", 1)
    tls, tname, sel, field = left.split(":", 3)
    field, v = field.strip().lower(), parse_value(val)
    for n in P.names(tls):
        d = P.tl[n]["doc"]
        M = mats(d)
        hits = select(d, tname, sel)
        if not hits:
            raise Stop(f"{n}: no clip {sel!r} on {tname}")
        done = set()
        for k, s in hits:
            mid = s["material_id"]
            if mid in done:
                continue
            done.add(mid)
            kind, m = M[mid]
            if kind != "texts":
                raise Stop(f"{n} {tname} #{k} is not text")
            c = json.loads(m["content"])
            if field == "size":
                CTL.apply(m, size=float(v))
            elif field == "font":
                CTL.apply(m, font=CTL.bold_font() if str(v).lower() == "bold" else str(v).replace("\\", "/"))
            elif field == "stroke":
                if not float(v):
                    CTL.apply(m, stroke=False)
                else:
                    for st in c.get("styles") or []:
                        for sk in st.get("strokes") or []:
                            sk["width"] = float(v)
                    m["content"] = json.dumps(c, ensure_ascii=False)
                    m["border_width"] = float(v)
            elif field == "bold":
                for st in c.get("styles") or []:
                    st["bold"] = bool(v)
                m["content"] = json.dumps(c, ensure_ascii=False)
            elif field == "color":
                h = str(v).lstrip("#")
                rgb = [round(int(h[i:i + 2], 16) / 255, 6) for i in (0, 2, 4)]
                for st in c.get("styles") or []:
                    st["fill"] = {"content": {"render_type": "solid", "solid": {"color": rgb}}}
                m["content"] = json.dumps(c, ensure_ascii=False)
                m["text_color"] = "#" + h.lower()
            else:
                if field not in m:
                    raise Stop(f"--look {field!r}: the text material has no such field")
                m[field] = v
            log.append(f"{n} {tname} #{k}: look {field} = {v!r}")
    return [f"look:{tname}"]


# ---------------------------------------------------------------- timing: a cut or a clip edge moved by some frames
# (user 2026-11-21, time saver 2: "Skip the separate editor agent for small notes ... QA still runs after every fix":
# "a cut moved by some frames, a caption word, an emoji's size or position")
F_US = 1e6 / S("fps", 30)
HALF_US = F_US / 2


def nframes(v):
    v = str(v).strip().lower()
    v = v[:-1] if v.endswith("f") else v
    if not re.fullmatch(r"[+-]?\d+", v):
        raise Stop(f"{v!r}: give whole frames, for example +3 or -2 (or auto for --trim, @<TRACK>:<n> for --move)")
    if int(v) == 0:
        raise Stop("0 frames: nothing to move")
    cap_check(int(v))
    return int(v)


def cap_check(n, setting="studio.fast_lane_max_f", default=6):
    lim = S(setting, default)
    if abs(int(n)) > lim:
        raise Stop(f"{abs(int(n))} f is more than {setting} ({lim}): that is a re-cut for the editor (PR-STUDIO-04)")


# --trim ...=auto: the frames a word still needs, measured on the clip's own VO audio (user 2026-11-21, "Do all eight",
# item 1: CR-007 v2's "let her finish saying 'below'" and "'shelf'" waited for the editor). Tuned on CR-007 v1 H1, where
# the editor's hand fixes were A-roll 40 tail +4 f ("below") and A-roll 33 tail +5 f ("shelf"): these values give both.
AUTO_MAX_F = S("studio.fast_lane_auto_max_f", 12)   # the most frames auto gives back
AUTO_HI_HZ = 3000          # the release / fricative band (trim.tail: high band 3 kHz+, R-CUT-05)
AUTO_NEAR_DB = 1.5         # a frame within this of the take's floor in both bands is quiet (2.0 cut "below" a frame short)
AUTO_PLATEAU_DB = 1.5      # ... or a frame the level has stopped falling at (within this of the next 4 frames' lowest),
AUTO_PLATEAU_HI_DB = 6.0   # with the 3 kHz+ band within this of its floor (a held "s" or "f" is no plateau)
AUTO_RISE_DB = 6.0         # the full band rising this far above its lowest since the cut = a new sound (breath, next word)
AUTO_BURST_HI_DB = 10.0    # a stop release: the 3 kHz+ band this far over its floor for at most 2 frames after a closure
_FLOORS = {}


def _levels(x, sr, hp=None):
    """dB of 10 ms windows every 5 ms (full band, or above hp Hz)."""
    import numpy as np
    if hp:
        X = np.fft.rfft(x)
        x = np.fft.irfft(X * (np.fft.rfftfreq(len(x), 1 / sr) >= hp), len(x))
    win, hop = int(.010 * sr), int(.005 * sr)
    if len(x) <= win:
        return np.zeros(0)
    acc = np.concatenate([[0], np.cumsum(x.astype(np.float64) ** 2)])
    idx = np.arange(0, len(x) - win, hop)
    return 10 * np.log10((acc[idx + win] - acc[idx]) / win + 1e-12)


def _vo_audio(path):
    """(full-band levels, 3 kHz+ levels, length in s) of a VO media file, through warn_fix.wav_slice (16/24/32-bit)."""
    import warn_fix as WF
    x, sr = WF.wav_slice(path, 0, 24 * 3600e6)
    if x is None or not len(x):
        return None
    return _levels(x, sr), _levels(x, sr, AUTO_HI_HZ), len(x) / sr


def _frame_db(e, t0, k):
    """Mean power (dB) of frame k from t0 seconds (k < 0: the frames before t0), from 5 ms levels."""
    import numpy as np
    fr = F_US / 1e6
    a, b = int(round((t0 + k * fr) / .005)), int(round((t0 + (k + 1) * fr) / .005)) - 1
    if a < 0 or b > len(e) or b <= a:
        return None
    return float(10 * np.log10(np.mean(10 ** (e[a:b] / 10))))


def take_floor(P, d=None):
    """The take's floor in each band: the 10th percentile of the levels of every VO media file in the project (all
    timelines, so the same footage moment measures the same in the hooks and the body)."""
    import numpy as np
    paths = sorted({real_media(P, mats(t["doc"]).get(v["material_id"], ("", {}))[1].get("path"))
                    for t in P.tl.values() for v in (track(t["doc"], "VO") or {"segments": []})["segments"]})
    key = tuple(paths)
    if key not in _FLOORS:
        F, H = [], []
        for p in paths:
            au = _vo_audio(p)
            if au:
                F.append(au[0]); H.append(au[1])
        _FLOORS[key] = (float(np.percentile(np.concatenate(F), 10)), float(np.percentile(np.concatenate(H), 10))) if F else None
    return _FLOORS[key]


def auto_frames(P, d, V, edge, where):
    """--trim ...:tail=auto | head=auto: how many frames to give back, measured on the VO clip's media past the cut.
    Returns (frames, evidence lines); raises Stop when it can't decide."""
    if V is None:
        raise Stop(f"{where}: auto measures the clip's own VO audio and this timeline has no VO clip under it: give frames")
    path = real_media(P, mats(d).get(V["material_id"], ("", {}))[1].get("path"))
    au = _vo_audio(path) if path and os.path.isfile(path) else None
    fl = take_floor(P, d)
    if au is None or fl is None:
        raise Stop(f"{where}: auto can't read the VO audio ({path}): give frames")
    ef, eh, length = au
    ff, fh = fl
    fr = F_US / 1e6
    vst = V["source_timerange"]
    tail = edge == "tail"
    t0 = (vst["start"] + vst["duration"]) / 1e6 if tail else vst["start"] / 1e6
    avail = int(((length - t0) if tail else t0) / fr + 1e-6)
    scan = min(avail, AUTO_MAX_F + 6)
    ks = range(scan) if tail else range(-1, -scan - 1, -1)          # outward from the cut
    full = [_frame_db(ef, t0, k) for k in ks]
    hi = [_frame_db(eh, t0, k) for k in ks]
    side = "after the tail" if tail else "before the head"
    ev = [f"{where} {edge}=auto: VO {os.path.basename(path)} at {t0:.3f} s, {avail} f of audio {side}; take floor "
          f"full {ff:.1f} dB, 3k+ {fh:.1f} dB (quiet = within {AUTO_NEAR_DB:g} dB)"]
    if not full or full[0] is None:
        raise Stop(f"{where}: the VO clip has no audio {side} to measure (its media ends at the cut): give frames or the editor")
    i, why, lo = None, None, full[0]
    for j, (a, b) in enumerate(zip(full, hi)):
        if a is None or b is None:
            why = "the audio ends"
            break
        if a > lo + AUTO_RISE_DB:
            why = f"a new sound starts {j} f {side} (full band {a - lo:+.1f} dB over its low since the cut: a breath or the next word)"
            break
        lo = min(lo, a)
        if a <= ff + AUTO_NEAR_DB and b <= fh + AUTO_NEAR_DB:
            i, why = j, "at the floor"
            break
        nf, nh = [z for z in full[j:j + 4] if z is not None], [z for z in hi[j:j + 4] if z is not None]
        if len(nf) == 4 and a <= min(nf) + AUTO_PLATEAU_DB and b <= min(nh) + AUTO_PLATEAU_DB and b <= fh + AUTO_PLATEAU_HI_DB:
            i, why = j, "stopped falling (a low plateau)"
            break
    if i is not None and tail:                                       # a stop release after a closure (R-CUT-05)
        for j in range(i + 1, min(len(hi), i + 1 + int(S("trim.release_scan_s", 0.25) / fr + .5))):
            if hi[j] is None or full[j] is None or full[j] > lo + AUTO_RISE_DB:
                break
            if hi[j] > fh + AUTO_BURST_HI_DB:
                e = j
                while e + 1 < len(hi) and hi[e + 1] is not None and hi[e + 1] > fh + AUTO_NEAR_DB:
                    e += 1
                if e - j + 1 <= 2 and e + 1 < len(hi) and hi[e + 1] is not None and hi[e + 1] <= fh + AUTO_NEAR_DB:
                    ev.append(f"  a release burst {j}-{e} f {side}, after a {j - i} f closure: kept")
                    i, why = e + 1, "at the floor after the release"
                break
    for j, (a, b) in enumerate(zip(full, hi)):
        if j > (i if i is not None else len(full)) + 1 or j >= AUTO_MAX_F + 2:
            break
        if a is None:
            break
        lab = "f" + (f"+{j + 1}" if tail else f"-{j + 1}")
        mark = "  <- quiet: " + why if j == i else ""
        ev.append(f"  {lab:4s} full {a:6.1f} dB ({a - ff:+5.1f})  3k+ {b:6.1f} dB ({b - fh:+5.1f}){mark}")
    if i is None:
        raise Stop(f"{where}: {edge}=auto can't decide: {why or f'the sound does not settle within {scan} f'}. "
                   "Measure it by ear and give frames, or the editor\n    " + "\n    ".join(ev))
    if i == 0:
        raise Stop(f"{where}: {edge}=auto: the voice is already quiet right {side} ({why}): nothing to give back. "
                   "If the word still sounds cut, it's in the take: by ear, or the editor\n    " + "\n    ".join(ev))
    n = i + 1 if tail else i          # tail: one frame of the floor after the decay; head: from the first sounding frame
    if n > AUTO_MAX_F:
        raise Stop(f"{where}: {edge}=auto measured {n} f, more than studio.fast_lane_auto_max_f ({AUTO_MAX_F}): the editor\n    " + "\n    ".join(ev))
    ev.append(f"  -> {n} f given back on the {edge}" + (" (the sounding frames plus one frame of the floor)" if tail else " (to the first sounding frame)"))
    return n, ev


def grid(t, n):
    """t moved n frames, on CapCut's frame grid when t is on it (every edge stays a whole frame, capcut.joins)."""
    k = t / F_US
    return int(round((round(k) + n) * F_US)) if abs(k - round(k)) < 0.05 else int(round(t + n * F_US))


def span(s):
    tr = s["target_timerange"]
    return tr["start"], tr["start"] + tr["duration"]


def set_span(s, a, b):
    s["target_timerange"]["start"], s["target_timerange"]["duration"] = int(a), int(b - a)


def tc_us(t):
    f = int(round(t / F_US))
    fps = int(round(1e6 / F_US))
    return f"{t / 1e6:.2f} s f{f} ({f // fps // 3600:02d}:{f // fps // 60 % 60:02d}:{f // fps % 60:02d}:{f % fps:02d})"


def real_media(P, p):
    m = re.match(r"^##_draftpath_placeholder_[^#]*_##[\\/]?(.*)$", p or "")
    return os.path.join(P.dir, m.group(1)) if m else (p or "")


def wav_len_us(path):
    try:
        import wave
        with wave.open(path) as w:
            return w.getnframes() / w.getframerate() * 1e6
    except Exception:
        return None


def is_photo(d, s):
    return mats(d).get(s["material_id"], ("", {}))[1].get("type") == "photo"


def kf_in_source_time(s, kl):
    """True when a clip's keyframe offsets are in SOURCE time (CapCut's own: source_timerange.start + offset x speed),
    False for the old builds' clip-start offsets (0 .. duration), which CapCut reads as already past (R-CAPCUT-04)."""
    s0 = (s.get("source_timerange") or {}).get("start") or 0
    sp = float(s.get("speed") or 1.0)
    dur = s["target_timerange"]["duration"]
    offs = [x["time_offset"] for x in kl]
    return all(s0 - HALF_US <= o <= s0 + dur * sp + HALF_US for o in offs)


def refit_keyframes(s, head_us, new_dur, where, src_moves=True):
    """Keyframes of a clip that lost (head_us > 0) or gained (< 0) frames at its head and now lasts new_dur. Call it
    before the clip's source start moves (by head_us when src_moves). The build's framing pairs (the same values on the
    first and the last frame) go back on the new first and last frame, written in SOURCE time (CapCut's clock,
    R-CAPCUT-04; an old build's clip-start offsets are converted on the way); an animated keyframe stops the fix (the
    editor moves that cut). Returns True when a keyframe changed."""
    old_dur = s["target_timerange"]["duration"]
    s0 = (s.get("source_timerange") or {}).get("start") or 0
    sp = float(s.get("speed") or 1.0)
    s1 = s0 + (head_us * sp if src_moves else 0)
    moved = False
    for k in s.get("common_keyframes") or []:
        kl = k.get("keyframe_list") or []
        if not kl:
            continue
        if any(x.get("values") != kl[0].get("values") for x in kl):
            raise Stop(f"{where} has an animated keyframe ({k.get('property_type')}): the editor moves this one")
        src_t = kf_in_source_time(s, kl)
        rel = [((x["time_offset"] - s0) / sp) if src_t else x["time_offset"] for x in kl]      # from the clip's first frame
        last = max(0, new_dur - max(0, old_dur - rel[-1]))
        for i, x in enumerate(kl):
            to = rel[i]
            nt = last if i == len(kl) - 1 and len(kl) > 1 else (0 if to <= 0 else max(0, min(last, to - head_us)))
            nt = int(round(s1 + nt * sp))
            if nt != x["time_offset"]:
                x["time_offset"], moved = nt, True
    return moved


def grow_ok(d, s, more_us, where, head=False):
    """A footage clip can show more_us more of its media (at its tail, or at its head)."""
    st = s.get("source_timerange")
    if not st or is_photo(d, s):
        return
    m = mats(d).get(s["material_id"], ("", {}))[1]
    if head:
        if st["start"] - more_us < -1:
            raise Stop(f"{where}: its media has no {more_us / F_US:.0f} f before the clip's first frame")
    elif m.get("duration") and st["start"] + st["duration"] + more_us > m["duration"] + 1:
        raise Stop(f"{where}: its media ends before {more_us / F_US:.0f} more frames")


def ripple_out(d, r0, r1, where):
    """Frames [r0, r1) leave the timeline: every clip after them moves back, a clip across them gets shorter, a clip that
    ends inside them ends at r0, a clip that starts inside them starts at r0 (its media skips the cut part). Returns the
    tracks whose keyframes moved."""
    n = int(round((r1 - r0) / F_US))
    kf = set()
    for tn, t in PD.Doc(d).tracks:
        for k, s in enumerate(t["segments"], 1):
            a, b = span(s)
            w = f"{where} {tn} #{k}"
            if b <= r0 + HALF_US:
                continue
            if a >= r1 - HALF_US:                                       # after the cut: n frames earlier
                na = grid(a, -n)
                set_span(s, na, na + (b - a))
                continue
            if a >= r0 - HALF_US and b <= r1 + HALF_US:
                raise Stop(f"{w} sits inside the {n} frame(s) being cut and would be gone: the editor")
            if s.get("source_timerange") and abs((s.get("speed") or 1.0) - 1) > 1e-6:
                raise Stop(f"{w} plays at speed {s.get('speed'):g} (sync.trim_only): the editor")
            if a < r0 - HALF_US and b > r1 + HALF_US:                   # across the cut: n frames shorter
                na, nb, head = a, grid(b, -n), 0
            elif a < r0 - HALF_US:                                      # ends inside the cut
                na, nb, head = a, r0, 0
            else:                                                       # starts inside the cut
                na, nb, head = r0, grid(b, -n), r1 - a
            if nb - na < F_US - 1:
                raise Stop(f"{w} would last less than a frame: the editor")
            if s.get("common_keyframes") and refit_keyframes(s, head, nb - na, w):
                kf.add(tn)
            st = s.get("source_timerange")
            if st:
                st["start"] += int(head)
                st["duration"] = int(nb - na)
            set_span(s, na, nb)
    return kf


def ripple_in(d, c, n, owners, head_side, where):
    """n frames come into the timeline at c, shown by the owner clips (the A-roll clip and its voice clip) at their tail
    (c = their end) or their head (c = their start). Clips after c move n frames later; a clip across c gets longer; a
    caption, the hook, an emoji or a picture ending at c (tail) or starting at c (head) holds through the new frames."""
    kf = set()
    for tn, t in PD.Doc(d).tracks:
        for k, s in enumerate(t["segments"], 1):
            a, b = span(s)
            w = f"{where} {tn} #{k}"
            holder = t["type"] == "text" or is_photo(d, s)
            if any(s is o for o in owners):
                nb = grid(b, n)
                if s.get("common_keyframes") and refit_keyframes(s, -(nb - b) if head_side else 0, nb - a, w):
                    kf.add(tn)
                st = s["source_timerange"]
                if head_side:
                    st["start"] -= int(nb - b)
                st["duration"] = int(nb - a)
                set_span(s, a, nb)
                continue
            if head_side:
                if a > c + HALF_US or (abs(a - c) <= HALF_US and not holder):
                    mode = "shift"
                elif b > c + HALF_US and a <= c + HALF_US:
                    mode = "grow"                                       # across c, or a caption starting on the clip head
                else:
                    mode = None
            else:
                if a >= c - HALF_US:
                    mode = "shift"
                elif b > c + HALF_US or (abs(b - c) <= HALF_US and holder):
                    mode = "grow"
                else:
                    mode = None
            if mode == "shift":
                na = grid(a, n)
                set_span(s, na, na + (b - a))
            elif mode == "grow":
                nb = grid(b, n)
                if s.get("source_timerange") and abs((s.get("speed") or 1.0) - 1) > 1e-6:
                    raise Stop(f"{w} plays at speed {s.get('speed'):g} across the cut (sync.trim_only): the editor")
                grow_ok(d, s, nb - b, w)
                if s.get("common_keyframes") and refit_keyframes(s, 0, nb - a, w):
                    kf.add(tn)
                if s.get("source_timerange"):
                    s["source_timerange"]["duration"] = int(nb - a)
                set_span(s, a, nb)
    return kf


def doc_end(d):
    return max([span(s)[1] for t in d.get("tracks", []) for s in t["segments"]] or [0])


def mpath(d, s):
    return os.path.normcase(mats(d).get(s["material_id"], ("", {}))[1].get("path") or "")


def pick(P, names, tname, sel):
    """[(timeline, clip number, segment)]. SEL as select() (a number, a segment id, words: found in each timeline), or
    "@<seconds>" / "f<frame>" (the clip under that moment in the first timeline named, or "<TL>@<seconds>" in that
    one), then the same clip in the other timelines: the same words (text) or the same footage moment (video, audio)."""
    m = re.fullmatch(r"(?:(\w+))?(?:@([\d.]+)s?|f(\d+))", sel.strip())
    if not m:
        out = []
        for n in names:
            hits = select(P.tl[n]["doc"], tname, sel)
            if len(hits) != 1:
                raise Stop(f"{n}: {len(hits) or 'no'} clips {sel!r} on {tname}" + (": pick one with @<seconds>" if hits else ""))
            out.append((n, hits[0][0], hits[0][1]))
        return out
    home = P.names(m.group(1))[0] if m.group(1) else names[0]
    t_us = float(m.group(2)) * 1e6 if m.group(2) else int(m.group(3)) * F_US
    d0 = P.tl[home]["doc"]
    t0 = track(d0, tname)
    if t0 is None:
        raise Stop(f"{home}: no {tname} track")
    hits = [(k, s) for k, s in enumerate(t0["segments"], 1) if span(s)[0] - HALF_US <= t_us < span(s)[1] - HALF_US]
    if len(hits) != 1:
        raise Stop(f"{home}: {len(hits) or 'no'} {tname} clips at {t_us / 1e6:.2f} s")
    k0, s0 = hits[0]
    M0 = mats(d0)
    words = text_of(M0.get(s0["material_id"], ("", {}))[1]).strip() if t0["type"] == "text" else None
    src = (mpath(d0, s0), (s0.get("source_timerange") or {}).get("start"), (s0.get("source_timerange") or {}).get("duration"))
    out = []
    for n in names:                    # the home timeline only finds the clip; it changes only when it is named too
        if n == home:
            out.append((n, k0, s0))
            continue
        d = P.tl[n]["doc"]
        t = track(d, tname)
        M = mats(d)
        if t is None:
            raise Stop(f"{n}: no {tname} track")
        if words is not None:
            cand = [(k, s) for k, s in enumerate(t["segments"], 1) if text_of(M.get(s["material_id"], ("", {}))[1]).strip() == words]
        else:
            cand = [(k, s) for k, s in enumerate(t["segments"], 1) if mpath(d, s) == src[0] and s.get("source_timerange")
                    and abs(s["source_timerange"]["start"] - src[1]) <= HALF_US and abs(s["source_timerange"]["duration"] - src[2]) <= HALF_US]
        if len(cand) != 1:
            raise Stop(f"{n}: {len(cand) or 'no'} {tname} clips match {home}'s clip #{k0}" + (f" ({words!r})" if words else " (same footage moment)"))
        out.append((n, cand[0][0], cand[0][1]))
    return out


def fix_trim(P, spec, log):
    """--trim "TL:A-ROLL:SEL:head|tail=N": N frames off the clip's head or tail (N < 0 gives frames back), with its voice
    clip, and the rest of the timeline follows (a ripple: picture, voice and captions stay together)."""
    left, val = spec.rsplit("=", 1)
    rest, edge = left.rsplit(":", 1)
    tls, tname, sel = rest.split(":", 2)
    auto = str(val).strip().lower() == "auto"
    edge, n = edge.strip().lower(), (None if auto else nframes(val))
    if tname.strip().upper() != "A-ROLL":
        raise Stop("--trim moves an A-ROLL cut; captions, B-roll, the hook and the emoji move with --move")
    if edge not in ("head", "tail"):
        raise Stop(f"--trim {edge!r}: head or tail")
    scope = {"timing"}
    measured = None
    for nm, k, X in pick(P, P.names(tls), "A-ROLL", sel):
        d = P.tl[nm]["doc"]
        w = f"{nm} A-ROLL #{k}"
        if abs((X.get("speed") or 1.0) - 1) > 1e-6:
            raise Stop(f"{w} plays at speed {X.get('speed'):g} (sync.trim_only): the editor")
        a, b = span(X)
        vt = track(d, "VO")
        V = None
        if vt is not None and vt["segments"]:
            vv = [v for v in vt["segments"] if abs(span(v)[0] - a) <= HALF_US and abs(span(v)[1] - b) <= HALF_US]
            if len(vv) != 1:
                raise Stop(f"{w}: the voice doesn't cut with this clip (no VO clip on the same frames): the editor")
            V = vv[0]
        if auto:                       # measured per timeline: the same footage moment must measure the same
            got, ev = auto_frames(P, d, V, edge, w)
            if measured is not None and got != measured[0]:
                raise Stop(f"{w}: {edge}=auto measured {got} f here but {measured[0]} f in {measured[1]}: give frames")
            measured = (got, nm)
            n = -got
            log.extend(ev)
        end0 = doc_end(d)
        if n > 0:
            if (b - a) / F_US - n < 1 - 1e-6:
                raise Stop(f"{w} is {(b - a) / F_US:.0f} f long: {n} f off would leave nothing")
            r0, r1 = (grid(b, -n), b) if edge == "tail" else (a, grid(a, n))
            kf = ripple_out(d, r0, r1, nm)
        else:
            m = -n
            more = grid(b, m) - b
            ar = sorted(track(d, "A-ROLL")["segments"], key=lambda s: span(s)[0])
            i = next(j for j, s in enumerate(ar) if s is X)
            st = X["source_timerange"]
            if edge == "tail":
                grow_ok(d, X, more, w)
                nxt = ar[i + 1] if i + 1 < len(ar) else None
                if nxt is not None and mpath(d, nxt) == mpath(d, X) and st["start"] <= nxt["source_timerange"]["start"] < st["start"] + st["duration"] + more - HALF_US:
                    raise Stop(f"{w}: the next clip starts {(nxt['source_timerange']['start'] - st['start'] - st['duration']) / F_US:.0f} f after it in the "
                               f"footage: {m} f back would show the same moment twice (stutter)")
            else:
                grow_ok(d, X, more, w, head=True)
                prv = ar[i - 1] if i > 0 else None
                if prv is not None and mpath(d, prv) == mpath(d, X):
                    pe = prv["source_timerange"]["start"] + prv["source_timerange"]["duration"]
                    if prv["source_timerange"]["start"] <= st["start"] and pe > st["start"] - more + HALF_US:
                        raise Stop(f"{w}: the clip before ends {(st['start'] - pe) / F_US:.0f} f before it in the footage: "
                                   f"{m} f back would show the same moment twice (stutter)")
            if V is not None:
                vst = V["source_timerange"]
                if edge == "tail":
                    wl = wav_len_us(real_media(P, mats(d).get(V["material_id"], ("", {}))[1].get("path")))
                    if wl is None or vst["start"] + vst["duration"] + more > wl - 1000:
                        raise Stop(f"{w}: its voice clip has no {m} f of real audio after its end to give back")
                elif vst["start"] - more < -1:
                    raise Stop(f"{w}: its voice clip has no {m} f of audio before its start to give back")
            kf = ripple_in(d, b if edge == "tail" else a, m, [X] + ([V] if V is not None else []), edge == "head", nm)
        d["duration"] = int(d.get("duration", end0) + (doc_end(d) - end0))
        scope |= {f"place:{t}" for t in kf}
        what = "off" if n > 0 else "given back on"
        log.append(f"{w} ({tc_us(a)}): {abs(n)} f {what} its {edge}" + (" with its VO clip" if V is not None else "") +
                   f"; everything after moves {abs(n)} f {'earlier' if n > 0 else 'later'} (timeline {'-' if n > 0 else '+'}{abs(n)} f)")
    return sorted(scope)


def fix_move(P, spec, log):
    """--move "TL:TRACK:SEL:start|end|both=N": a caption's, the hook's, an emoji's or a B-roll clip's edge N frames later
    (N < 0: earlier), no ripple. A back-to-back neighbour on a text track keeps touching (the shared edge moves); on a video
    track a clip it would run into stops the fix."""
    left, val = spec.rsplit("=", 1)
    rest, edge = left.rsplit(":", 1)
    tls, tname, sel = rest.split(":", 2)
    target = str(val).strip() if str(val).strip().startswith("@") else None
    edge, n = edge.strip().lower(), (None if target else nframes(val))
    if tname.strip().upper() in ("A-ROLL", "VO"):
        raise Stop("an A-ROLL or VO cut moves with --trim (picture and voice together)")
    if edge not in ("start", "end", "both"):
        raise Stop(f"--move {edge!r}: start, end or both")
    names = P.names(tls)
    tmap = move_targets(P, names, target, edge) if target else {}
    scope = {"timing"}
    for nm, k, s in pick(P, names, tname, sel):
        d = P.tl[nm]["doc"]
        t = track(d, tname)
        w = f"{nm} {tname} #{k}"
        segs = sorted(t["segments"], key=lambda q: span(q)[0])
        i = next(j for j, q in enumerate(segs) if q is s)
        prv, nxt = (segs[i - 1] if i > 0 else None), (segs[i + 1] if i + 1 < len(segs) else None)
        a, b = span(s)
        if target:                     # the edge lands exactly on the target clip's edge
            tseg, tedge, tdesc = tmap[nm]
            T = span(tseg)[0 if tedge == "start" else 1]
            cur = a if edge == "start" else b
            if T == cur:
                log.append(f"{w}: its {edge} is already on {tdesc} ({tc_us(T)}): nothing to move")
                continue
            n = int(round((T - cur) / F_US))
            if not tname.strip().upper().startswith("B-ROLL"):
                cap_check(n)
            na, nb = (T, b) if edge == "start" else (a, T)
            PINS.append((w, s, edge, tseg, tedge, tdesc, spec))
        else:
            na = grid(a, n) if edge in ("start", "both") else a
            nb = grid(b, n) if edge in ("end", "both") else b
        if nb - na < F_US - 1:
            raise Stop(f"{w} would last less than a frame")
        if na < 0:
            raise Stop(f"{w} would start before the timeline")
        text = t["type"] == "text"
        st = s.get("source_timerange")
        footage = st is not None and not is_photo(d, s)
        if footage and abs((s.get("speed") or 1.0) - 1) > 1e-6:
            raise Stop(f"{w} plays at speed {s.get('speed'):g}: the editor")
        if footage and edge == "start":
            grow_ok(d, s, a - na, w, head=True) if na < a else None
        if footage and edge == "end" and nb > b:
            grow_ok(d, s, nb - b, w)
        nbrs = []
        if prv is not None:
            pa, pb = span(prv)
            if na != a and abs(pb - a) <= HALF_US and text:
                nbrs.append((prv, pa, na))                               # the shared edge moves
            elif na < pb - HALF_US:
                raise Stop(f"{w} would run into the clip before it on {tname}" + ("" if text else ": the editor"))
        if nxt is not None:
            xa, xb = span(nxt)
            if nb != b and abs(xa - b) <= HALF_US and text:
                nbrs.append((nxt, nb, xb))
            elif nb > xa + HALF_US:
                raise Stop(f"{w} would run into the clip after it on {tname}" + ("" if text else ": the editor"))
        for q, qa, qb in nbrs:
            if qb - qa < F_US - 1:
                raise Stop(f"{w}: its neighbour on {tname} would last less than a frame")
        if s.get("common_keyframes") and refit_keyframes(s, (na - a) if edge != "both" else 0, nb - na, w,
                                                         src_moves=bool(footage and st)):
            scope.add(f"place:{tname}")
        if footage and st:
            if edge != "both":
                st["start"] += int(na - a)
            st["duration"] = int(nb - na)
        set_span(s, na, nb)
        for q, qa, qb in nbrs:
            set_span(q, qa, qb)
        words = text_of(mats(d).get(s["material_id"], ("", {}))[1]).replace("\n", " ").strip() if text else os.path.basename(mpath(d, s))
        log.append(f"{w} {words!r}: {edge} {n:+d} f ({tc_us(a)} -> {tc_us(na)}, ends {tc_us(b)} -> {tc_us(nb)})"
                   + (f", onto {tmap[nm][2]}" if target else "")
                   + (f"; the touching neighbour{'s' if len(nbrs) > 1 else ''} moved with it" if nbrs else ""))
    return sorted(scope)


PINS = []   # (where, segment, edge, target segment, target edge, target words, spec) of every @-target move in this call


def move_targets(P, names, target, edge):
    """{timeline: (target segment, its edge, description)} for --move ...=@<TRACK>:<n>[:start|end]: clip n (from 1) on
    TRACK in the first timeline named, the same clip in the others by the same footage moment or words (as pick())."""
    m = re.fullmatch(r"@([A-Za-z][\w-]*):(\d+)(?::(start|end))?", target.strip(), re.I)
    if not m:
        raise Stop(f"{target!r}: an edge target is @<TRACK>:<clip number>[:start|end], for example @A-ROLL:36")
    if edge == "both":
        raise Stop("an edge target moves start= or end=, not both=")
    ttrack, num, tedge = m.group(1).upper(), int(m.group(2)), (m.group(3) or edge).lower()
    home = names[0]
    hits = select(P.tl[home]["doc"], ttrack, str(num))
    if len(hits) != 1:
        n_on = len((track(P.tl[home]["doc"], ttrack) or {"segments": []})["segments"])
        raise Stop(f"{home}: no clip {num} on {ttrack} (it has {n_on})")
    s0 = hits[0][1]
    out = {home: (s0, tedge, f"{ttrack} #{num} {tedge} in {home}")}
    if len(names) > 1:
        if not re.fullmatch(r"\w+", home):
            raise Stop(f"{home!r}: with several timelines, name the first one so it can be found again ({home} has spaces)")
        a, b = span(s0)
        for nm, k, s in pick(P, names, ttrack, f"{home}@{(a + b) / 2 / 1e6:.6f}"):
            out[nm] = (s, tedge, f"{ttrack} #{k} {tedge} in {nm}")
    return out


def check_pins():
    """After the trims: every @-target move still sits on its target's edge (a trim may have moved one and not the other)."""
    for w, s, edge, tseg, tedge, tdesc, spec in PINS:
        e, T = span(s)[0 if edge == "start" else 1], span(tseg)[0 if tedge == "start" else 1]
        if abs(e - T) > 1:
            raise Stop(f"{w}: after the trims its {edge} is {(e - T) / F_US:+.1f} f off {tdesc}: run --move {spec!r} "
                       "on its own after the trim (a second call on the new version, --in-place)")


def emoji_png(spec, name):
    if not spec:
        return None
    if "=" in spec:
        parts = dict(p.split("=", 1) for p in spec.split(";") if "=" in p)
        f = next((v for k, v in parts.items() if k.strip().upper() == name.upper()), None)
    else:
        f = spec
    if not f:
        return None
    f = f.strip().strip('"')
    if not os.path.isabs(f):
        if not EMOJI_LIB:
            where = ("looked for " + " and ".join(EMOJI_LOOKED)) if EMOJI_LOOKED else "no library folder is set (library_dir in ~\\.claude\\manly-config.json)"
            raise Stop(f"emoji picture {f}: the library's emoji folder isn't reachable: {where}")
        f = os.path.join(EMOJI_LIB, f)
    if not os.path.isfile(f):
        raise Stop(f"emoji picture not found: {f}")
    return f


def hook_line_geometry(hook_seg, hook_mat, CW=1080, CH=1920):
    """The hook line that holds the emoji, as peeak. draws it (review_render.text_layout, calibrated on CapCut): the last
    line with trailing spaces (room for the emoji), else the last line. Pure: reads, never changes the clip or material.
    Picture coordinates are pixels of the hook's text picture before its clip scale; to_canvas / from_canvas map them to
    and from the 1080x1920 canvas exactly as review_render.blend places the picture. Used by fix_emoji, render_job.py
    (the build) and qc_project.py (the emoji-box check), so all three measure the same box."""
    from PIL import Image, ImageDraw
    import numpy as np
    import review_render as RR
    L = RR.text_layout(hook_mat, CW, CH)
    lines = L["lines"]
    room = [i for i, l in enumerate(lines) if len(l) > len(l.rstrip(" "))]
    # CR-111 (2026-11-21): with no trailing room on any line, a line typed with leading spaces holds the emoji before its
    # first word (side "start": the brief's hook caption puts it first). Trailing room keeps the old behaviour.
    lead = [i for i, l in enumerate(lines) if l.strip(" ") and len(l) > len(l.lstrip(" "))] if not room else []
    side = "start" if lead else "end"
    i = room[-1] if room else (lead[0] if lead else len(lines) - 1)
    visible = lines[i].strip(" ") if side == "start" else lines[i].rstrip(" ")
    # the last word's visible ink: the line drawn as render_text draws it, first column right of the half-covered
    # pixels (as the CR-019 v2 placement was measured, which the user approved)
    pad = int(L["px"]) + L["sw"] + L["bold"] + 8
    d0 = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    wl = int(d0.textlength(visible, font=L["font"])) + 2 * pad
    li = Image.new("L", (wl, L["lh"] + 2 * pad), 0)
    ImageDraw.Draw(li).text((pad, pad), visible, font=L["font"], fill=255, stroke_width=L["sw"] + L["bold"], stroke_fill=255)
    cols = np.nonzero((np.array(li) > 127).any(0))[0]
    ink_r = L["line_x"][i] + (int(cols.max()) + 1 - pad if len(cols) else d0.textlength(visible, font=L["font"]))
    if L["box_per_line"]:
        box = L["boxes"][i]
    elif L["bg"]:
        box = L["boxes"][0]
    else:
        box = None
    box_r = int(box[2]) + 1 if box is not None else None     # first column right of the drawn box (PIL draws x1 itself)
    ink_l = box_l = None
    if side == "start":   # the first word's visible ink after the typed spaces, and the box's left edge
        lead_w = d0.textlength(lines[i][:len(lines[i]) - len(lines[i].lstrip(" "))], font=L["font"])
        ink_l = L["line_x"][i] + lead_w + (int(cols.min()) - pad if len(cols) else 0)
        box_l = int(box[0]) if box is not None else None
    yc = L["line_y"][i] + L["lh"] / 2 + 0.5
    # every red box as one mask (the boxes merge where lines meet), drawn as render_text draws them
    mask = None
    if L["bg"]:
        mi = Image.new("L", (L["img_w"], L["img_h"]), 0)
        rad = int(round((hook_mat.get("background_round_radius") or 0) * L["px"] * 0.4))   # the radius render_text uses
        for b in L["boxes"]:
            ImageDraw.Draw(mi).rounded_rectangle(b, radius=rad, fill=255)
        mask = np.array(mi) > 127
    sx, sy, px_, py_, rot, al, fh_, fv_ = RR.placement(hook_seg, 0)
    cxh, cyh = CW / 2 + px_ * CW / 2, CH / 2 - py_ * CH / 2
    iw, ih = L["img_w"], L["img_h"]
    unit = abs(sx - 1) < 1e-9 and abs(sy - 1) < 1e-9
    X0, Y0 = int(round(cxh - iw / 2)), int(round(cyh - ih / 2))

    def to_canvas(x, y):
        return (X0 + x, Y0 + y) if unit else (cxh + (x - iw / 2) * sx, cyh + (y - ih / 2) * sy)

    def from_canvas(x, y):
        return (x - X0, y - Y0) if unit else ((x - cxh) / sx + iw / 2, (y - cyh) / sy + ih / 2)

    return {"layout": L, "line": i, "visible": visible, "ink_r": ink_r, "box": box, "box_r": box_r, "yc": yc, "mask": mask,
            "rotated": abs(rot) > 0.01 or bool(fh_) or bool(fv_), "to_canvas": to_canvas, "from_canvas": from_canvas,
            "side": side, "ink_l": ink_l, "box_l": box_l}


def png_face(path):
    """A picture's size and the box round its visible part (alpha over half), in its own pixels:
    (w, h, left, top, right, bottom), right and bottom exclusive."""
    from PIL import Image
    import numpy as np
    im = Image.open(path).convert("RGBA")
    a = np.array(im)[:, :, 3]
    ys, xs = np.nonzero(a > 127)
    if not len(xs):
        return im.size[0], im.size[1], 0, 0, im.size[0], im.size[1]
    return im.size[0], im.size[1], int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def emoji_place(hook_seg, hook_mat, png_path, scale, CW=1080, CH=1920):
    """Where a hook emoji goes so it sits fully inside its line's red box: centred between the last word's ink and the
    box's right edge (equal gaps), centred on the line, at CapCut scale `scale`. Pure. Returns the CapCut transform
    (x, y) and the measurements; raises Stop when it can't (no room after the last word, a rotated or flipped hook)."""
    import review_render as RR
    G = hook_line_geometry(hook_seg, hook_mat, CW, CH)
    L, ink_r, box_r, yc, visible = G["layout"], G["ink_r"], G["box_r"], G["yc"], G["visible"]
    w, h, fl, ft, fr, fb = png_face(png_path)
    face_frac = (fr - fl) / w
    fw, fh = RR.contain(w, h, CW, CH)
    face = fw * scale * face_frac
    if G.get("side") == "start":   # CR-111: before the first word, centred between the box's left edge and that word's ink
        ink_l, box_l = G["ink_l"], G["box_l"]
        if box_l is not None:
            gap = (ink_l - box_l - face) / 2
            if gap < 2:
                raise Stop(f"no room for the emoji before {visible!r} inside the box ({ink_l - box_l:.0f} px for a "
                           f"{face:.0f} px face): type more spaces before that hook line or lower --emoji-scale")
            ex = (box_l + ink_l) / 2
        else:
            gap = 0.25 * L["px"]
            ex = ink_l - gap - face / 2
    elif box_r is not None:
        gap = (box_r - ink_r - face) / 2
        if gap < 2:
            raise Stop(f"no room for the emoji after {visible!r} inside the box ({box_r - ink_r:.0f} px for a "
                       f"{face:.0f} px face): add a space at the end of that hook line (--text) or lower --emoji-scale")
        ex = (ink_r + box_r) / 2
    else:
        gap = 0.25 * L["px"]
        ex = ink_r + gap + face / 2
    # picture coordinates -> canvas: the hook picture is centred on its clip's position (blend() rounds its corner)
    if G["rotated"]:
        raise Stop("the hook is rotated or flipped: place the emoji in CapCut or through the editor")
    ecx, ecy = G["to_canvas"](ex, yc)
    tx, ty = (ecx - CW / 2) / (CW / 2), (CH / 2 - ecy) / (CH / 2)
    return {"x": tx, "y": ty, "scale": scale, "centre_px": (ecx, ecy), "face_px": face, "gap_px": gap, "line": G["line"],
            "visible": visible, "png_wh": (w, h), "face_frac": face_frac}


def fix_emoji(P, tls, scale, png_spec, log):
    for n in P.names(tls):
        d = P.tl[n]["doc"]
        cc = d.get("canvas_config") or {}
        CW, CH = cc.get("width", 1080), cc.get("height", 1920)
        ht, et = track(d, "HOOK"), track(d, "EMOJI")
        if not ht or not et or not et["segments"]:
            if tls.lower() in ("all", "hooks"):
                continue
            raise Stop(f"{n}: no HOOK and EMOJI tracks")
        M = mats(d)
        for k, es in enumerate(et["segments"], 1):
            def overlap(s):
                a, b = s["target_timerange"]["start"], s["target_timerange"]["start"] + s["target_timerange"]["duration"]
                c, e = es["target_timerange"]["start"], es["target_timerange"]["start"] + es["target_timerange"]["duration"]
                return min(b, e) - max(a, c)
            hs = max(ht["segments"], key=overlap)
            if overlap(hs) <= 0:
                raise Stop(f"{n}: emoji #{k} has no hook text under it")
            if hs.get("common_keyframes") or es.get("common_keyframes"):
                raise Stop(f"{n}: the hook or its emoji has keyframes: place it in CapCut or through the editor")
            hm = M[hs["material_id"]][1]
            # the emoji picture: the one asked for, else the clip's own
            kind, em = M[es["material_id"]]
            newpng = emoji_png(png_spec, n)
            path = newpng or em.get("path")
            if not path or not os.path.isfile(path):
                gone = path and not os.path.isdir(os.path.dirname(path))
                raise Stop(f"{n}: the emoji picture is missing: {path}" + (f" (its folder isn't on this PC: {os.path.dirname(path)})" if gone else ""))
            try:
                pl = emoji_place(hs, hm, path, scale, CW, CH)
            except Stop as e:
                raise Stop(f"{n}: {e}")
            tx, ty = pl["x"], pl["y"]
            (ecx, ecy), face, gap, i, visible, (pw, ph) = pl["centre_px"], pl["face_px"], pl["gap_px"], pl["line"], pl["visible"], pl["png_wh"]
            old = (es["clip"]["scale"]["x"], es["clip"]["transform"]["x"], es["clip"]["transform"]["y"], em.get("path"))
            es["clip"]["scale"] = {"x": scale, "y": scale}
            es["clip"]["transform"] = {"x": tx, "y": ty}
            if newpng and os.path.normcase(newpng) != os.path.normcase(em.get("path") or ""):
                em.update(path=newpng, material_name=os.path.basename(newpng), width=pw, height=ph)
            log.append(f"{n} EMOJI #{k}: scale {old[0]:.4g} -> {scale:.4g}, x {old[1]:.6f} -> {tx:.6f}, y {old[2]:.6f} -> {ty:.6f}"
                       f" (centre {ecx:.1f},{ecy:.1f} px; face {face:.1f} px; gaps {('%.1f' % gap)} px each side, line {i + 1} {visible!r})"
                       + (f"; picture {os.path.basename(old[3] or '')} -> {os.path.basename(newpng)} ({pw}x{ph})" if newpng and newpng != old[3] else ""))
    return ["emoji"]


# ---------------------------------------------------------------- the new version
def next_name(name):
    m = re.match(r"^(.*) v(\d+)$", name)
    return f"{m.group(1)} v{int(m.group(2)) + 1}" if m else f"{name} v2"


def job_folder(name, given):
    if given:
        return given
    m = re.match(r"^(\S+ \d+)_([A-Za-z]+-\d+)", name)
    d = peeak_paths.job_folder(m.group(1), m.group(2)) if m else None       # also one month folder down (peeak_paths)
    return d if d and os.path.isdir(d) else None


def _root_source(proj, main_id, fn):
    """The main-timeline file a project-root copy must equal, the same pairing the gate's root-mirror check uses
    (qc_project.py): draft_content.json and draft_info.json mirror the same-named file, template-2.tmp mirrors the
    main timeline's draft_content.json (else its template-2.tmp)."""
    tdir = os.path.join(proj, "Timelines", main_id or "-")
    names = ("draft_content.json", "template-2.tmp") if fn == "template-2.tmp" else (fn,)
    return next((p for p in (os.path.join(tdir, n) for n in names) if os.path.isfile(p)), None)


def mirror_root(proj, main_id, root_files):
    """Copy the main timeline over every project-root copy that exists (2026-11-24, REVISION PROBLEMS C1: the old check
    compared the root with a timeline file this write had already replaced, so an in-place fix left the root stale and
    the gate failed root-mirror twice on CR-019)."""
    for fn in root_files:
        s = _root_source(proj, main_id, fn)
        if s:
            shutil.copyfile(s, os.path.join(proj, fn))


def root_mirror_problems(proj, main_id):
    out = []
    for fn in ("draft_content.json", "draft_info.json", "template-2.tmp"):
        a, s = os.path.join(proj, fn), _root_source(proj, main_id, fn)
        if os.path.isfile(a) and s and open(a, "rb").read() != open(s, "rb").read():
            out.append(f"the project-root {fn} differs from the main timeline's {os.path.basename(s)}")
    return out


def write_version(P, dst_name, out_dir, in_place, job):
    src = P.dir
    stamp = time.strftime("%Y%m%d_%H%M%S")
    dst = src if in_place else os.path.join(out_dir or DRAFTS, dst_name)
    if not in_place and os.path.exists(dst):
        raise Stop(f"{dst_name} already exists: fix that project in place (--write without --new-version), else pick --to")
    if not out_dir:
        if capcut_open():
            raise Stop("CapCut is open: close it (save first) so the project files can be written")
        if os.path.exists(os.path.join(src, ".locked")):
            raise Stop(f"{P.name} is marked open in CapCut (.locked): close it in CapCut first")
    # 2026-12-05: the fixes were made on the files as read. If CapCut was closed (and saved) or another tool wrote the
    # project since, writing now would throw that save away, and the read-back would still pass. Checked after the
    # CapCut check, right before the first write.
    moved = P.changed_since_read()
    if moved:
        raise Stop(f"{P.name} changed on disk since this run read it ({', '.join(os.path.basename(f) for f in moved[:3])}"
                   f"{'…' if len(moved) > 3 else ''}): CapCut or another tool saved it. Nothing was written; run the fix again")
    rp = os.path.join(DRAFTS, "root_meta_info.json")
    register = not in_place and not out_dir
    if register:                       # every check before anything is written
        r = json.load(open(rp, encoding="utf-8"))
        if any(e.get("draft_name") == dst_name for e in r.get("all_draft_store", [])):
            raise Stop(f"CapCut's list already has {dst_name}: pick another name with --to")
        if not any(e.get("draft_name") == P.name for e in r.get("all_draft_store", [])):
            raise Stop(f"{P.name} is not in CapCut's list (root_meta_info.json): register it first")
    # 1. backups
    bk = os.path.join(job or os.path.dirname(src), "_edit", f"capcut_backup_{stamp}_{dst_name.split()[-1]}")
    os.makedirs(bk, exist_ok=True)
    for n, t in P.tl.items():
        for f in t["files"]:
            shutil.copy2(f, os.path.join(bk, f"{P.name.split()[-1]}_{n}_{t['id']}_{os.path.basename(f)}"))
    for fn in ("draft_content.json", "draft_info.json", "draft_meta_info.json", "template-2.tmp"):
        if os.path.isfile(os.path.join(src, fn)):
            shutil.copy2(os.path.join(src, fn), os.path.join(bk, "root_" + fn))
    shutil.copy2(os.path.join(src, "Timelines", "project.json"), os.path.join(bk, "Timelines_project.json"))
    if register:
        shutil.copy2(rp, os.path.join(bk, "root_meta_info.json"))
        shutil.copy2(rp, rp + f".bak_before_{re.sub(r'[^A-Za-z0-9]+', '_', dst_name)}_{stamp}")
    # 2. the copy (never CapCut's lock file)
    root_before = {fn: open(os.path.join(src, fn), "rb").read() for fn in ("draft_content.json", "draft_info.json", "template-2.tmp")
                   if os.path.isfile(os.path.join(src, fn))}
    if not in_place:
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".locked"))
    # 3. the fixed timelines, in each file CapCut loads
    for n, t in P.tl.items():
        if t["doc"] == t["orig"]:
            continue
        text = json.dumps(t["doc"], **t["fmt"])
        for f in t["files"]:
            out = os.path.join(dst, os.path.relpath(f, src))
            with open(out, "w", encoding="utf-8") as fh:
                fh.write(text)
        if t["id"] == P.main:          # the project-root copies of the main timeline stay identical to it
            mirror_root(dst, t["id"], root_before)
    if in_place:
        return dst, bk
    # 4. a new identity for the copy
    mp = os.path.join(dst, "draft_meta_info.json")
    m = json.load(open(mp, encoding="utf-8"))
    old_id, new_id = m.get("draft_id"), str(uuid.uuid4()).upper()
    txt = json.dumps(m, ensure_ascii=False).replace(P.name, dst_name)
    if old_id:
        txt = txt.replace(old_id, new_id)
    m = json.loads(txt)
    now = int(time.time() * 1e6)
    m["tm_draft_create"] = m["tm_draft_modified"] = now
    if out_dir:                        # a test copy outside CapCut: its own folder path
        m["draft_fold_path"] = dst.replace("\\", "/")
    json.dump(m, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
    # 5. CapCut's list: the copy next to the original (the original's entry untouched)
    if register:
        from capcut_lock import list_lock   # one writer at a time on CapCut's list (PR-ENGINE-02 step 3, 2026-11-22)
        with list_lock(f"quick_fix {dst_name}"):
            r = json.load(open(rp, encoding="utf-8"))
            src_e = [e for e in r.get("all_draft_store", []) if e.get("draft_name") == P.name]
            e2 = json.loads(json.dumps(src_e[0], ensure_ascii=False).replace(P.name, dst_name).replace(old_id or "\0", new_id))
            e2["tm_draft_create"] = e2["tm_draft_modified"] = now
            r["all_draft_store"].insert(0, e2)
            if isinstance(r.get("draft_ids"), int):
                r["draft_ids"] += 1
            json.dump(r, open(rp, "w", encoding="utf-8"), ensure_ascii=False)
    return dst, bk


# ---------------------------------------------------------------- main
def main(argv):
    args = list(argv)
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    def take(flag, n=1):
        out = []
        while flag in args:
            i = args.index(flag)
            if n == 0:
                del args[i]
                out.append(True)
            else:
                out.append(args[i + 1])
                del args[i:i + 2]
        return out
    write, in_place, new_version = bool(take("--write", 0)), bool(take("--in-place", 0)), bool(take("--new-version", 0))
    to, job, out_dir = (take("--to") or [None])[0], (take("--job") or [None])[0], (take("--out-dir") or [None])[0]
    if in_place and (new_version or to or out_dir):
        print("STOP: --in-place fixes the project itself; --new-version, --to and --out-dir make a copy: pick one")
        return 2
    if not in_place:                   # V1 in place unless a copy is asked for (user 2026-11-23)
        in_place = V1_IN_PLACE and not (new_version or to or out_dir)
    o = {"to": to, "job": job, "out_dir": out_dir,
         "scale": float((take("--emoji-scale") or [EMOJI_SCALE])[0]),
         "png": (take("--emoji-png") or [None])[0],
         "fits": take("--emoji-fit"),
         "texts": take("--text"), "reps": take("--replace"), "sets": take("--set"), "looks": take("--look")}
    o["sets"] += [f"{t}:visible=false" for t in take("--off")]      # --off = --set ...:visible=false, exactly
    o["moves"], o["trims"] = take("--move"), take("--trim")
    o["relinks"] = take("--relink")
    o["removes"], o["swaps"], o["adds"] = take("--remove"), take("--swap"), take("--add")
    if len(args) != 1:
        print(__doc__)
        return 2
    src = PD.find_project(args[0])
    if not (write and in_place):
        return apply(src, write, in_place, o)
    from capcut_lock import project_lock   # one writer at a time on this project, from reading it to the last file written
    try:
        with project_lock(os.path.basename(src.rstrip("\\/")), f"quick_fix --write (in place) pid {os.getpid()}"):
            return apply(src, write, in_place, o)
    except RuntimeError as e:
        print("STOP:", e)
        return 1


def restore(saved):
    bad = []
    for f, b in saved.items():
        try:
            with open(f, "wb") as fh:
                fh.write(b)
        except OSError as e:
            bad.append(f"{f}: {e}")
    return bad


def apply(src, write, in_place, o):
    to, job, out_dir, scale, png, fits = o["to"], o["job"], o["out_dir"], o["scale"], o["png"], o["fits"]
    texts, reps, sets, looks, moves, trims = o["texts"], o["reps"], o["sets"], o["looks"], o["moves"], o["trims"]
    if write and not out_dir:          # 2026-12-05: before reading, not only before writing: CapCut saves when it closes
        if capcut_open():
            print("STOP: CapCut is open: close it (save first), then run the fix again")
            return 1
        if os.path.exists(os.path.join(src, ".locked")):
            print(f"STOP: {os.path.basename(src.rstrip(chr(92) + '/'))} is marked open in CapCut (.locked): close it in CapCut first")
            return 1
    P = Project(src)
    dst_name = P.name if in_place else (to or next_name(P.name))
    log, scope = [], []

    def when(spec):                    # the moment a timing fix names, so several run latest first
        m = re.search(r"@([\d.]+)|(?<![A-Za-z])f(\d+)", spec.rsplit("=", 1)[0])
        return float(m.group(1)) if m and m.group(1) else (int(m.group(2)) / S("fps", 30) if m else -1)
    try:
        for t in fits:
            scope += fix_emoji(P, t, scale, png, log)
        if png and not fits:
            raise Stop("--emoji-png goes with --emoji-fit (the emoji is placed for its new picture)")
        for t in texts:
            scope += fix_text(P, t, log)
        for t in reps:
            scope += fix_replace(P, t, log)
        for t in o.get("relinks") or []:
            scope += fix_relink(P, t, log)
        for t in o.get("removes") or []:                         # removes, swaps, adds before the rest: a --set, --move
            scope += fix_remove(P, t, log)                       # or --trim in the same call counts clips after them
        for t in o.get("swaps") or []:
            scope += fix_swap(P, t, log)
        for t in o.get("adds") or []:
            scope += fix_add(P, t, log)
        for t in sets:
            scope += fix_set(P, t, log)
        for t in looks:
            scope += fix_look(P, t, log)
        for t in sorted(moves, key=when, reverse=True):          # no ripple: before the trims, at the times given
            scope += fix_move(P, t, log)
        for t in sorted(trims, key=when, reverse=True):          # latest cut first: earlier times stay where they were
            if len(P.names(t.split(":", 1)[0])) > 1 and not re.search(r"@[\d.]+|(?<![A-Za-z])f\d+$", t.rsplit("=", 1)[0].rsplit(":", 1)[0]):
                raise Stop(f"--trim {t!r}: with more than one timeline, pick the clip by its moment (@<seconds> or <TL>@<seconds>), "
                           "since clip numbers differ between the hooks and the body")
            scope += fix_trim(P, t, log)
        check_pins()
    except Stop as e:
        print("STOP:", e)
        return 1
    except (ValueError, KeyError, IndexError) as e:
        print(f"STOP: could not read a fix ({type(e).__name__}: {e}); see --help for the forms")
        return 1
    scope = sorted(set(scope))
    print(f"quick_fix: {P.name!r} -> {dst_name!r}" + (" (in place)" if in_place else "") + f"; scope {','.join(scope) or 'none (copy only)'}")
    for l in log:
        print("  " + l)
    # what would change, field by field (the same check as after writing)
    changed = 0
    for n, t in P.tl.items():
        if t["doc"] == t["orig"]:
            continue
        ch = PD.compare_timeline(n, t["orig"], t["doc"])
        changed += len(ch)
        bad = [c for c in ch if scope and not PD.in_scope(c, PD.expand_scope(scope))]
        for l in PD.summarize(ch, limit=60, indent=f"    {n:5s} "):
            print(l)
        if bad:
            print(f"STOP: {len(bad)} change(s) outside the scope {scope}")
            return 1
    print(f"  {changed} field(s) change" + ("" if write else ". Dry run: add --write to make it."))
    if not write:
        return 0
    saved = {}
    if in_place:                       # every file an in-place write may touch, to put back if the read-back check fails
        for t in P.tl.values():
            for f in t["files"]:
                saved[f] = open(f, "rb").read()
        for fn in ("draft_content.json", "draft_info.json", "template-2.tmp"):
            f = os.path.join(src, fn)
            if os.path.isfile(f):
                saved[f] = open(f, "rb").read()
    try:
        dst, bk = write_version(P, dst_name, out_dir, in_place, job_folder(P.name, job))
    except Stop as e:
        print("STOP:", e)
        return 1
    except Exception as e:
        if in_place:
            bad = restore(saved)
            print(f"STOP: the write failed ({type(e).__name__}: {e}); " +
                  (f"could NOT put back: {bad}; copy them back from the backup" if bad else "every file was put back as it was"))
            return 1
        raise
    print("  backup:", bk)
    print("  written:", dst)
    if in_place:                       # read the saved files back: only the fixes changed, and every copy CapCut loads agrees
        why = []
        try:
            Q = Project(dst)
            for n, t in P.tl.items():
                if n not in Q.tl:
                    why.append(f"{n}: timeline missing after the write")
                    continue
                for f in (t["files"][1:] if t["doc"] != t["orig"] else []):
                    if json.loads(open(f, encoding="utf-8").read()) != Q.tl[n]["doc"]:
                        why.append(f"{n}: {os.path.basename(f)} differs from {os.path.basename(t['files'][0])}")
                ch = PD.compare_timeline(n, t["orig"], Q.tl[n]["doc"])
                why += [f"{n} {c['track']} [{c['cls']}] {c['what']}" for c in ch
                        if scope and not PD.in_scope(c, PD.expand_scope(scope))]
                if Q.tl[n]["doc"] != t["doc"]:
                    why.append(f"{n}: the saved timeline is not the fixed one")
            why += root_mirror_problems(dst, P.main)
        except Exception as e:
            why.append(f"read-back failed ({type(e).__name__}: {e})")
        if why:
            bad = restore(saved)
            print(f"STOP: the read-back check failed ({'; '.join(why[:5])}); " +
                  (f"could NOT put back: {bad}; copy them back from {bk}" if bad else "every file was put back as it was"))
            return 1
        print("  read-back: only the fixes changed; every copy CapCut loads agrees")
    # the before / after check on the saved files: nothing outside the scope
    if not in_place:
        res = PD.run(src, dst, scope or ["none:-"])
        print(PD.report(res))
        if res.get("pass") is False:
            print("STOP: something outside the fix changed: the new version is kept for checking; tell the user")
            return 1
    print("FINGERPRINT", fingerprint(dst))
    print("next: the gate (qc_project.py) and the previews (review_render.py) on " +
          ("this project" if in_place else "the new version") + ", at the same time")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
