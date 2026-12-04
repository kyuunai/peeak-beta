r"""Prep a new job as soon as it lands, so "next job" or peeak.'s Start job begins at the edit (BETA 0.05 PR-INTAKE-05;
time saver 6, user 2026-11-21: "Yes, prep them" to "OK to download each new job's footage as soon as it lands?").

usage: prep_job.py <job folder> [--model small.en] [--no-words] [--no-broll]
                   [--no-master] [--no-analyse] [--no-suggest] [--no-head] [--no-notify] [--engine]
A job claimed by peeak.'s engine (PEEAK\engine\claims\<code>.json) is left alone (exit 3); only the engine's own run for it
passes --engine (PR-ENGINE-02 step 1).
Run after the footage is in the job folder (the new-job watch downloads and files it: PR-INTAKE-03, PR-INTAKE-04).
Read-only outside the job folder; writes <job>\_analysis\prep\, <job>\_analysis\PREP.md and, in steps 6 and 7 only,
the build's own first files (master.mov, _analysis\takes.json, the analyse_audio.py outputs):
  1. Takes: every video file (not master*.mov, not _analysis or _edit*): length, frame rate (and whether it is
     constant), size, rotation, audio, and whether picture and sound run the same length. A variable frame rate or a
     short or missing sound track drifts out of sync once cut, so it is a question before the build.
  2. Footage check: each take's sha1 against the raws of every other job folder in GDRIVE CLIPS (peeak_paths.job_dirs(),
     also in month folders), only for files of the same size; a repeat is a question for the user (C-87's raws were
     byte-identical to C-85's).
  3. Transcripts: each take heard once (faster-whisper, default small.en) with word times and NO script as context: a
     script prompt fills in words nobody says (CR-019 N15-N17). Cached by the take's sha1 in prep\transcripts.json.
     Then each script line (the VO lines of _analysis\BRIEF.md) is matched to the take that says it best; a line no
     take seems to say is a question (a briefed line not filmed). Heard on the GPU when there is one (whisper_model.py,
     its own cache keys): CR-055's 10 takes in 13-24 s instead of 60-78 s. A video without sound is not heard (its
     probe question says so); spelled numbers match digits ("one six" = "1-6").
  4. B-roll options: for each script line, the library clips (<library>\_LIBRARY_INDEX.csv, peeak_paths.library_file():
     keywords, action, objects, beats, setting, good-ad lines) that match it best, leaving out the last 5 jobs' clips
     (broll_recent.py).
     Options only: the editor picks (R-BROLL-01 to -04).
  5. PREP.md: the takes table, the checks, the script coverage, the open questions for "next job", one status line.
     The producer's own questions (a download that stopped, a folder left out, a brief mismatch) go one per line in
     _analysis\prep\extra_questions.txt and are listed with the rest on every run.
  Then the build's slow first steps (speed-up 7, user 2026-11-21 "Do all eight"), so the editor starts at the cut. Each
  one logs one PREP.md line (done / skipped and why / seconds); one failing is logged and the next one still runs:
  6. Master (--no-master): tools\make_master.py <job> <takes in order>, exactly PR-BUILD-02 step 1 -> master.mov and
     _analysis\takes.json. Only when the order is sure: every A-roll take (B-roll folders and _folders left out) named
     hook / body / script / VO / CTA (or a bare number) with a place no other take shares, hooks first, then body, then
     CTA, by the numbers in the names, or, when the names can't tell (2026-11-23: CR-052's "Hooks & Body" and "HOOKS"),
     by what each take says (transcript_order: the transcripts against the brief's labelled script lines; hooks, body,
     CTA, then by the first and last line said; skipped when a take says none of the script, a label isn't hook / body /
     CTA, two takes say the same body or CTA lines (a retake), or two takes sit in the same place); every script line
     found in a take (no footage still missing); no repeat, no
     sync flag but a variable frame rate (make_master re-times it), no retake / previous / alternate / flipped take, no
     producer question open, and the build not started (no job.json, _edit, studio, takes.json). Never overwrites a
     master; a failed or mismatched join is moved aside (master_prep_failed_*). prep\master_prep.json records the takes;
     a later run that finds the takes changed asks for the master to be moved aside.
  7. Audio analysis (--no-analyse): tools\analyse_audio.py <job> master.mov (the medium model, its default prompt),
     exactly PR-BUILD-02 step 2, on a master this prep made. analyse_audio.py reuses main_16k.wav, main_44k.wav and
     words.json when they exist, so the build's run takes seconds. Skipped when its outputs are already newer than the
     master; an output older than the master is stale (it would be reused): a question.
  8. B-roll suggestions (--no-suggest): tools\broll_suggest.py <job> -> _analysis\prep\BROLL_SUGGEST.md (needs BRIEF.md).
  9. Head survey (--no-head): tools\headroom_check.py measure <job> -> _analysis\prep\HEADTOPS.md, when that tool is there.
Exit 0 = prepped (open questions are listed, not failures), 1 = no takes found or a tool error.
The tools it starts run with -E, or -I when the prep itself was started with -I (on this laptop numpy, cv2 and
faster-whisper live in the user site-packages, which -I leaves out: 2026-11-27).
"""
import csv, difflib, glob, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # whisper_model.py; python -I leaves this folder off sys.path
sys.path.append(os.path.join(os.path.dirname(HERE), "PEEAK"))
import peeak_paths  # noqa: E402  (friends' bug report, 2026-12-01: the job root and the library were the author's C:\ and Z:\)
WORKS = peeak_paths.work_root()
LIBRARY, LIBRARY_LOOKED = peeak_paths.library_file("_LIBRARY_INDEX.csv")
VIDEO = (".mov", ".mp4", ".m4v", ".mxf", ".avi", ".mkv")
PY = sys.executable
PY_FLAG = "-I" if sys.flags.isolated else "-E"   # tools it starts run like the prep: -I hides this laptop's user packages
STOP = set("""a an the and or but so to of in on at for with is it its i you he she we they me my your our that this
just like be was were are do did does if as by oh yeah okay ok well really very then there here what when how why who
not no yes all any some more most much can could would should will im ive id ill dont didnt doesnt isnt wasnt cant
wont youre theyre thats its about from into out up down over than too also only even still now been being have has
had get got go going went make made know think say said one two thing things way because thought told tell telling
look looked came come back day days week every same first time little lot many doing done probably exact honestly
simply finally actually almost where right never always ever something nothing anything everything someone them
him her his hers their us who whom which while again ago after before than""".split())


def ffbin(name):
    p = shutil.which(name)
    if p:
        return p
    hit = glob.glob(os.path.expandvars(rf"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_*\*\bin\{name}.exe"))
    return hit[0] if hit else name


FFPROBE, FFMPEG = ffbin("ffprobe"), ffbin("ffmpeg")


def takes_in(job):
    """The job's raw takes: every video file outside _analysis, _edit*, REFERENCE / INSPO folders, not a master or an
    INSPO file (a reference ad is not a take, and two jobs often share one: CR-066 and CR-111)."""
    out = []
    for root, dirs, files in os.walk(job):
        parts = [p.lower() for p in os.path.relpath(root, job).split(os.sep)]
        if parts[0].startswith(("_analysis", "_edit")) or any(p.startswith(("reference", "inspo")) for p in parts):
            continue
        for f in files:
            if f.lower().endswith(VIDEO) and not f.lower().startswith(("master", "inspo")):
                out.append(os.path.join(root, f))
    return sorted(out, key=lambda p: os.path.relpath(p, job).lower())


def sha1(path, cache):
    st = os.stat(path)
    key = f"{os.path.normcase(path)}|{st.st_size}|{int(st.st_mtime)}"
    if key not in cache:
        h = hashlib.sha1()
        with open(path, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        cache[key] = h.hexdigest()
    return cache[key]


def rate(s):
    try:
        a, b = s.split("/")
        return float(a) / float(b) if float(b) else 0.0
    except Exception:
        return 0.0


def probe(path):
    r = subprocess.run([FFPROBE, "-v", "error", "-show_streams", "-show_format", "-of", "json", path], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    d = json.loads(r.stdout or "{}")
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
    au = [s for s in d.get("streams", []) if s.get("codec_type") == "audio"]
    info = {"file": path, "size_mb": round(os.path.getsize(path) / 1e6, 1), "flags": []}
    if v is None:
        info["flags"].append("no picture stream")
        return info
    rot = 0
    for sd in v.get("side_data_list") or []:
        if "rotation" in sd:
            rot = int(float(sd["rotation"]))
    rot = rot or int(float((v.get("tags") or {}).get("rotate", 0) or 0))
    fr, avg = rate(v.get("r_frame_rate", "0/1")), rate(v.get("avg_frame_rate", "0/1"))
    vd = float(v.get("duration") or d.get("format", {}).get("duration") or 0)
    w, h = v.get("width") or 0, v.get("height") or 0
    if abs(rot) in (90, 270):
        w, h = h, w                                         # as it plays (upright)
    info.update(w=w, h=h, rotation=rot, fps=round(avg or fr, 3), dur=round(vd, 2), codec=v.get("codec_name"), audio=len(au))
    one = 1 / max(avg or fr or 30, 1)
    if fr and avg and abs(fr - avg) / fr > 0.005:
        info["flags"].append(f"variable frame rate ({avg:.2f} average, {fr:.2f} nominal): make_master.py re-times it to "
                             "a constant 30 fps; check lip sync on this take after the master")
    if not au:
        info["flags"].append("no sound track")
    else:
        # sync shows where sound and picture START (a phone file's sound usually runs a sliver past the picture at the
        # end: AAC padding, not drift), and in a sound track far shorter or longer than the picture
        v0, a0 = float(v.get("start_time") or 0), float(au[0].get("start_time") or 0)
        info["av_offset"] = round(a0 - v0, 3)
        if abs(a0 - v0) > 0.1:                              # a phone file's 20-70 ms is normal: ffmpeg keeps it in step
            info["flags"].append(f"sound starts {abs(a0 - v0):.3f} s {'after' if a0 > v0 else 'before'} the picture")
        elif abs(a0 - v0) > one:
            info.setdefault("notes", []).append(f"sound starts {abs(a0 - v0):.3f} s {'after' if a0 > v0 else 'before'} the picture "
                                                "(normal for a phone file; ffmpeg keeps it in step)")
        ad = float(au[0].get("duration") or 0)
        if ad and vd and abs(ad - vd) > 0.25:
            info["flags"].append(f"sound track {ad - vd:+.2f} s against the picture's length")
        info["audio_rate"] = int(au[0].get("sample_rate") or 0)
    return info


def other_raws(job):
    """{size: [paths]} of video files in the other job folders (the same size is the only reason to hash one)."""
    by = {}
    for d in peeak_paths.job_dirs():               # job folders only: a month folder holding this job is never compared with it
        if os.path.normcase(os.path.abspath(d)) == os.path.normcase(os.path.abspath(job)):
            continue
        for p in takes_in(d):
            try:
                by.setdefault(os.path.getsize(p), []).append(p)
            except OSError:
                pass
    return by


def script_lines(job):
    """The VO lines of BRIEF.md's script section, in order, as [(label, sentence)]: "- VO: ..." lines, plain paragraphs
    under a **label** (a body written as prose), and the Audio / VO column of a markdown table."""
    p = os.path.join(job, "_analysis", "BRIEF.md")
    if not os.path.isfile(p):
        return []
    out, label, in_script, col = [], "", False, None
    texts = []
    for raw in open(p, encoding="utf-8"):
        l = raw.strip()
        if l.startswith("#"):
            in_script, col = "script" in l.lower(), None
            continue
        if not in_script or not l:
            continue
        m = re.match(r"^\*\*(.+?)\*\*", l)
        if m:
            label = m.group(1)
            continue
        if l.startswith("|"):
            cells = [c.strip() for c in l.strip("|").split("|")]
            if col is None:
                col = next((i for i, c in enumerate(cells) if re.search(r"\b(audio|vo)\b", c, re.I)), None)
            elif col < len(cells) and not set(cells[col]) <= set("-: "):
                texts.append((label, cells[col]))
            continue
        m = re.match(r'^[-*]\s*(?:VO|Audio|Line)\s*:\s*(.+)$', l, re.I)
        if m:
            texts.append((label, m.group(1)))
        elif not l.startswith(("-", "*", ">")):
            texts.append((label, l))                          # prose under a label: the body's VO
    for label, t in texts:
        t = t.strip().strip('"“”')
        for s in re.split(r"(?<=[.!?])\s+", t):
            if len(s.split()) >= 3:
                out.append((label, s.strip()))
    return out


def norm_words(t):
    return [w for w in re.sub(r"[^a-z0-9' ]", " ", t.lower().replace("\u2019", "'")).replace("'", "").split() if w]


SPELLED = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                      "fifteen sixteen seventeen eighteen nineteen".split())}
SPELLED.update({w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)})


def said_words(t):
    """norm_words with spelled numbers as digits, for script lines against transcripts: the brief's "1-6, not 61" and a
    hearing's "one six, not sixty-one" are the same words (CR-055: the GPU transcript wrote "one six", 2026-11-27)."""
    out, tens = [], False
    for w in norm_words(t):
        n = SPELLED.get(w)
        if tens and n is not None and 0 < n < 10:
            out[-1], tens = str(int(out[-1]) + n), False      # "sixty one" -> "61"
            continue
        out.append(w if n is None else str(n))
        tens = n is not None and n >= 20
    return out


assert said_words("1-6, not 61.") == said_words("one six, not sixty-one") == ["1", "6", "not", "61"]


def transcribe(takes, model_name, cache):
    import whisper_model
    m = None
    out = {}
    for t in takes:
        if t.get("audio") == 0:   # a video with no sound track (a silent B-roll clip): nothing to hear; probe() asks about it
            continue
        key = f"{model_name}|{'float16|cuda|' if whisper_model.gpu() else ''}{t['sha1']}"   # GPU hearings apart; CPU keys as before
        if key not in cache:
            if m is None:
                m = whisper_model.load(model_name, cpu_threads=os.cpu_count() or 4)
            tmp = os.path.join(tempfile.gettempdir(), f"prep_{t['sha1'][:12]}.wav")
            subprocess.run([FFMPEG, "-y", "-v", "error", "-i", t["file"], "-vn", "-ac", "1", "-ar", "16000", tmp], check=True)
            segs, _ = m.transcribe(tmp, language="en", beam_size=5, word_timestamps=True, condition_on_previous_text=False,
                                   vad_filter=False, temperature=0.0)
            cache[key] = [[w.word.strip(), round(w.start, 3), round(w.end, 3)] for s in segs for w in (s.words or [])]
            try:
                os.remove(tmp)
            except OSError:
                pass
        out[t["file"]] = cache[key]
    return out


def coverage(lines, words_by_take):
    """Each script line -> the take that says it best (ratio of the line's words found in order)."""
    texts = {f: said_words(" ".join(w for w, _, _ in ws)) for f, ws in words_by_take.items()}
    res = []
    for label, line in lines:
        lw = said_words(line)
        best = (0.0, None)
        for f, tw in texts.items():
            if not tw:
                continue
            sm = difflib.SequenceMatcher(None, lw, tw, autojunk=False)
            got = sum(b.size for b in sm.get_matching_blocks())
            if got / max(1, len(lw)) > best[0]:
                best = (got / max(1, len(lw)), f)
        res.append({"label": label, "line": line, "take": best[1], "score": round(best[0], 2)})
    return res


def avoid_list():
    try:
        r = subprocess.run([PY, PY_FLAG, "-X", "utf8", os.path.join(HERE, "broll_recent.py"), "5", "--ids"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=300)
        line = next((l for l in r.stdout.splitlines() if l.startswith("AVOID")), "")
        return set(re.findall(r"\b[A-Z]\d{4}\b", line)), set(re.findall(r"[\w\- ]+\.(?:mov|mp4|png)", line, re.I))
    except Exception:
        return set(), set()


def broll_options(lines, k=3):
    if not LIBRARY or not os.path.isfile(LIBRARY):
        return None, "the library index isn't reachable: " + (("looked for " + " and ".join(LIBRARY_LOOKED)) if LIBRARY_LOOKED
                                                               else "no library folder is set (library_dir in ~\\.claude\\manly-config.json)")
    rows = list(csv.DictReader(open(LIBRARY, encoding="utf-8-sig")))
    ids, names = avoid_list()
    lib = []
    for r in rows:
        if (r.get("quality") or "").lower() in ("bad", "reject"):
            continue
        code = re.search(r"_([A-Z]\d{4})\.\w+$", r.get("path") or "")
        if (code and code.group(1) in ids) or os.path.basename(r.get("path") or "") in names:
            continue
        strong = set(norm_words(" ".join([r.get("keywords", ""), r.get("beats", ""), r.get("good_ad_lines", "")])))
        weak = set(norm_words(" ".join([r.get("action", ""), r.get("objects", ""), r.get("setting", ""), r.get("people", "")])))
        lib.append((r, strong - STOP, weak - STOP))
    out = []
    for label, line in lines:
        lw = set(norm_words(line)) - STOP
        if not lw:
            continue
        scored = []
        for r, strong, weak in lib:
            hit_s, hit_w = lw & strong, (lw & weak) - strong
            sc = 2 * len(hit_s) + len(hit_w)
            if sc >= 3 or (("manly" in lw) and "manly" in strong):
                scored.append((sc, r, sorted(hit_s | hit_w)))
        scored.sort(key=lambda q: (-q[0], q[1].get("quality", "") != "good"))
        if scored:
            out.append({"label": label, "line": line, "clips": [{"id": r.get("id"), "path": r.get("path"), "dur": r.get("dur"),
                                                                 "orient": r.get("orient"), "matched": hits}
                                                                for sc, r, hits in scored[:k]]})
    return out, f"{len(ids) + len(names)} recent clips left out; paths under {os.path.dirname(LIBRARY)}"


# --- the build's first steps, done at prep (speed-up 7) ---
BROLL_DIR = re.compile(r"b[\s_-]?roll", re.I)
SECTION = re.compile(r"(?<![a-z])(hooks?|body|bodies|cta|script|voiceover|vo|main)(?![a-z])")
NOT_SURE = re.compile(r"(?<![a-z])(re-?takes?|redo|previous|revision|revised|old|alt|alternate|backup|unused|spare|flipped|"
                      r"mirror(?:ed)?)(?![a-z])")
DIRECTION_WORD = re.compile(r"^\s*(visual|hook text|on[- ]?screen text|on[- ]?screen|text|captions?|b-?roll|cut|quick cut|optional|"
                            r"flash|note|sfx|music|pop-?up)\b", re.I)


def is_direction(line):
    """A brief line nobody says: wholly in brackets, the tail of a bracket opened on the line before, a "Visual:" /
    "Hook text:" / "Cut to" kind of line, or a heading ending in a colon. Brackets inside a spoken line are dropped first."""
    if re.match(r"^[^(\[]*[)\]]\s*$", line):                 # "... spraying.)": closes a direction from the line before
        return True
    said = re.sub(r"[(\[][^)\]]*([)\]]|$)", " ", line).strip()
    return not norm_words(said) or said.endswith(":") or bool(DIRECTION_WORD.match(said))
BLOCKS = ("no picture", "no sound", "byte-identical", "sound starts", "sound track")   # a variable frame rate does not block
AUDIO_OUT = ("main_16k.wav", "main_44k.wav", "words.json", "word_map.json", "transcript_medium.txt", "full_db.npy", "hi_db.npy")


def run_tool(cmd, timeout, env=None):
    """Run one tool, never interactive; on a timeout the whole process tree goes (ffmpeg children too)."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True,
                         encoding="utf-8", errors="replace", cwd=HERE, env=env)
    try:
        out, err = p.communicate(timeout=timeout)
        return p.returncode, out or "", err or ""
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        out, err = p.communicate()
        return None, out or "", (err or "") + f"\ntimed out after {timeout} s"


def last_line(*texts):
    for t in texts:
        ls = [l.strip() for l in (t or "").splitlines() if l.strip()]
        if ls:
            return ls[-1][:200]
    return ""


def tool_env():
    env = dict(os.environ)
    if os.path.isabs(FFMPEG):                                 # make_master.py calls a bare "ffmpeg" / "ffprobe"
        env["PATH"] = os.path.dirname(FFMPEG) + os.pathsep + env.get("PATH", "")
    return env


def master_takes(job, takes):
    """The A-roll takes for the master: not in a B-roll folder or a _folder (an editor's _prep copies)."""
    out = []
    for t in takes:
        rel = os.path.relpath(t["file"], job)
        parts = rel.split(os.sep)
        if any(BROLL_DIR.search(p) for p in parts) or any(p.startswith("_") for p in parts[:-1]):
            continue
        out.append((rel, t))
    return out


def take_key(rel):
    """(section, numbers) from the file name: hooks 0, body / script / VO 1, CTA 2; a bare number is body. None = unsure."""
    name = re.sub(r"^copy of\s+", "", os.path.splitext(os.path.basename(rel))[0].lower())
    nums = tuple(float(n) for n in re.findall(r"\d+(?:\.\d+)?", name))
    m = SECTION.search(name)
    if m:
        return ({"hook": 0, "hooks": 0, "cta": 2}.get(m.group(1), 1), nums)
    if re.fullmatch(r"[\s_-]*\d+[\s_-]*", name):
        return (1, nums)
    return None


def take_sig(job, rels):
    return [[r, os.path.getsize(os.path.join(job, r)), int(os.path.getmtime(os.path.join(job, r)))] for r in rels]


def master_order(job, cands, lines, cov, xq, words=None):
    """The take order make_master.py gets, or (None, why not) when it needs the brief, a question or the editor's eye."""
    started = [n for n in ("job.json", "_edit", os.path.join("_analysis", "studio")) if os.path.exists(os.path.join(job, n))]
    if started:
        return None, f"the build has started ({', '.join(started)} there): the master is the editor's"
    if os.path.exists(os.path.join(job, "_analysis", "takes.json")):
        return None, "_analysis\\takes.json is there without master.mov: left to the build"
    if not cands:
        return None, "no A-roll takes (B-roll only)"
    for rel, t in cands:
        if NOT_SURE.search(rel.lower()):
            return None, f"{rel} reads as a retake / previous / alternate / flipped take: which takes go in is the editor's call"
        bad = [f for f in t["flags"] if f.startswith(BLOCKS)]
        if bad:
            return None, f"{rel}: {bad[0]}: a question first"
    shas = [t["sha1"] for _, t in cands]
    if len(set(shas)) < len(shas):
        return None, "two takes are the same file"
    if xq:
        return None, "the producer's questions (prep\\extra_questions.txt) are open"
    if not lines:
        return None, "no script in BRIEF.md to check the footage against"
    if not cov:
        return None, "no transcripts to check the footage against"
    miss = [c for c in cov if c["score"] < 0.6 and not is_direction(c["line"])]    # a stage direction isn't said
    if miss:
        return None, f"{len(miss)} spoken script line(s) not clearly in any take: footage may still be missing"
    if len(cands) == 1:
        return [cands[0][0]], None
    keys, name_why = {}, None
    for rel, _ in cands:
        k = take_key(rel)
        if k is None:
            name_why = f"{rel}: the name doesn't say where it goes (hook / body / CTA / a number)"
            break
        if k in keys:
            name_why = f"{keys[k]} and {rel} take the same place by their names"
            break
        keys[k] = rel
    if name_why is None:
        return [keys[k] for k in sorted(keys)], None
    # the names can't tell: what each take SAYS can (2026-11-23 speed-up; CR-052 "Hooks & Body.MOV" + "HOOKS.MOV")
    order, why = transcript_order(job, cands, lines, words or {})
    if order:
        return order, None
    return None, f"{name_why}; by what they say: {why}"


def take_line_scores(lines, ws):
    """For one take's words: each script line's share of words found in order in it (coverage()'s measure)."""
    tw = said_words(" ".join(w for w, _, _ in ws))
    out = []
    for _, line in lines:
        lw = said_words(line)
        if not tw or not lw:
            out.append(0.0)
            continue
        sm = difflib.SequenceMatcher(None, lw, tw, autojunk=False)
        out.append(sum(b.size for b in sm.get_matching_blocks()) / len(lw))
    return out


def transcript_order(job, cands, lines, words):
    """The take order from the transcripts and the brief, when the file names can't give it: (order, None) or (None, why).
    The script's lines come in labelled groups (Hook 1, Hook 2 ... Body, CTA). A take SAYS a group's lines when it says
    (coverage score 0.6 or more) at least half of that group's spoken lines, or two of them in a row (a body split over
    takes): a lone short line heard by chance ("help us" in a hook take) doesn't make it a body take. Takes go hooks first, then body, then CTA, then by the first and last script line
    they say. Unsure, so skipped: a take that says none of the script, a script label that isn't a hook / body / CTA, two
    takes that say the same body or CTA lines (a retake: which goes in is the editor's call; hook alternates are normal and
    all go in), or two takes in the same place."""
    spoken = [i for i, (_, line) in enumerate(lines) if not is_direction(line)]
    if not spoken:
        return None, "no spoken script lines"
    groups, sec = [], {}
    for i in spoken:
        label = lines[i][0] or ""
        m = SECTION.search(label.lower())
        if not m:
            return None, f"the script label \"{label or '(none)'}\" isn't a hook / body / CTA"
        s = {"hook": 0, "hooks": 0, "cta": 2}.get(m.group(1), 1)
        sec[i] = s
        if groups and groups[-1][0] == label:
            groups[-1][1].append(i)
        else:
            groups.append((label, [i]))
    said, placed = {}, []
    for rel, t in cands:
        ws = words.get(t["file"])
        if not ws:
            return None, f"{rel} has no transcript"
        sc = take_line_scores(lines, ws)
        mine = set()
        for label, idx in groups:
            hit = [i for i in idx if sc[i] >= 0.6]
            if len(hit) * 2 >= len(idx):
                mine |= set(hit)
            else:                          # part of a long group (a body split over takes): two script lines in a row
                mine |= {i for a, b in zip(idx, idx[1:]) if sc[a] >= 0.6 and sc[b] >= 0.6 for i in (a, b)}
        if not mine:
            return None, f"{rel} says none of the script's line groups"
        said[rel] = mine
        placed.append(((min(sec[i] for i in mine), min(mine), max(mine)), rel))
    rels = [r for r, _ in cands]
    for a in range(len(rels)):
        for b in range(a + 1, len(rels)):
            both = [i for i in said[rels[a]] & said[rels[b]] if sec[i] > 0]
            small = min(len([i for i in said[r] if sec[i] > 0]) for r in (rels[a], rels[b]))
            if both and len(both) >= max(2, small / 2):
                return None, (f"{rels[a]} and {rels[b]} both say {len(both)} of the same body / CTA lines: a retake? "
                              "which goes in is the editor's call")
    placed.sort()
    for (ka, ra), (kb, rb) in zip(placed, placed[1:]):
        if ka == kb:
            return None, f"{ra} and {rb} say the same script lines (same place)"
    return [r for _, r in placed], None


def step_master(job, takes, lines, cov, xq, questions, words=None):
    master = os.path.join(job, "master.mov")
    mark = os.path.join(job, "_analysis", "prep", "master_prep.json")
    cands = master_takes(job, takes)
    if os.path.exists(master):
        try:
            m = json.load(open(mark, encoding="utf-8"))
        except Exception:
            return "skipped: master.mov is already there (the build's; never overwritten)", False
        now = take_sig(job, [r for r, _ in cands])
        if sorted(map(tuple, m.get("sig", []))) != sorted(map(tuple, now)):
            questions.append(f"master.mov was made by the prep on {m.get('at')} from {len(m.get('takes', []))} takes, and the takes have "
                             "changed since: move master.mov, _analysis\\takes.json and the analyse_audio outputs aside before the build")
            return "skipped: master.mov from an earlier prep no longer matches the takes (a question)", False
        return f"done by the prep on {m.get('at')} ({len(m['takes'])} takes, {m.get('seconds')} s)", True
    order, why = master_order(job, cands, lines, cov, xq, words)
    if not order:
        return f"skipped: {why}", False
    t0 = time.time()
    rc, out, err = run_tool([PY, PY_FLAG, "-X", "utf8", os.path.join(HERE, "make_master.py"), job] + order, 3600, tool_env())
    secs = round(time.time() - t0)
    res = next((l.strip() for l in out.splitlines() if l.startswith("master frames")), "")
    if rc == 0 and "| OK |" in res:
        json.dump({"at": time.strftime("%Y-%m-%d %H:%M"), "takes": order, "sig": take_sig(job, order), "seconds": secs, "result": res},
                  open(mark, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        return f"done in {secs} s: {len(order)} takes in order ({', '.join(os.path.basename(r) for r in order)}) -> master.mov, _analysis\\takes.json; {res}", True
    stamp, moved = time.strftime("%Y%m%d_%H%M"), []
    for src, dst in ((master, os.path.join(job, f"master_prep_failed_{stamp}.mov")),
                     (os.path.join(job, "_analysis", "takes.json"), os.path.join(job, "_analysis", f"takes_prep_failed_{stamp}.json"))):
        if os.path.exists(src) and os.path.getmtime(src) >= t0 - 1:
            try:
                os.replace(src, dst)
                moved.append(os.path.basename(dst))
            except OSError as e:
                questions.append(f"the prep's master join failed and {os.path.basename(src)} could not be moved aside ({e}): move it by hand before the build")
    why = res or last_line(err, out) or f"exit {rc}"
    return f"failed after {secs} s ({why}); " + (f"moved aside: {', '.join(moved)}" if moved else "nothing written") + "; the build makes the master", False


def step_analyse(job, have_master, questions):
    an, master = os.path.join(job, "_analysis"), os.path.join(job, "master.mov")
    if not os.path.exists(master):
        return "skipped: no master.mov (see Master)"
    if not have_master:
        return "skipped: master.mov isn't this prep's (or no longer matches the takes): its analysis is the build's"
    mt = os.path.getmtime(master)
    there = {n: os.path.getmtime(os.path.join(an, n)) for n in AUDIO_OUT if os.path.exists(os.path.join(an, n))}
    stale = [n for n in ("main_16k.wav", "main_44k.wav", "words.json") if n in there and there[n] < mt]
    if stale:
        questions.append(f"_analysis\\{', '.join(stale)} older than master.mov: analyse_audio.py would reuse them; move them aside before the build")
        return f"skipped: {', '.join(stale)} older than master.mov (a question)"
    if all(n in there for n in ("words.json", "word_map.json")):
        return "done earlier (words.json and word_map.json newer than master.mov)"
    t0 = time.time()
    rc, out, err = run_tool([PY, PY_FLAG, "-X", "utf8", os.path.join(HERE, "analyse_audio.py"), job, "master.mov"], 5400, tool_env())
    secs = round(time.time() - t0)
    try:
        open(os.path.join(an, "prep", "analyse_audio_out.txt"), "w", encoding="utf-8").write(out + ("\n" + err if err.strip() else ""))
    except OSError:
        pass
    wm = os.path.join(an, "word_map.json")
    if rc == 0 and os.path.exists(os.path.join(an, "words.json")) and os.path.exists(wm) and os.path.getmtime(wm) >= t0 - 1:
        json.dump({"at": time.strftime("%Y-%m-%d %H:%M"), "clip": "master.mov", "model": "medium", "prompt": "analyse_audio.py default",
                   "seconds": secs}, open(os.path.join(an, "prep", "analysis_prep.json"), "w", encoding="utf-8"), indent=1)
        head = next((l for l in out.splitlines() if l.startswith("words ")), "")
        return f"done in {secs} s: analyse_audio.py <job> master.mov (medium, its default prompt) -> _analysis\\words.json, word_map.json; {head}"
    moved = []                       # a half-made wav or words.json would be reused by the build: move this run's files aside
    for n in AUDIO_OUT:
        p = os.path.join(an, n)
        if os.path.exists(p) and os.path.getmtime(p) >= t0 - 1:
            try:
                os.replace(p, p + ".prep_failed")
                moved.append(n)
            except OSError:
                questions.append(f"analyse_audio.py failed at prep and _analysis\\{n} could not be moved aside: move it before the build")
    return f"failed after {secs} s ({last_line(err, out) or f'exit {rc}'}); " + (f"moved aside as *.prep_failed: {', '.join(moved)}" if moved else "nothing written")


def step_suggest(job):
    if not os.path.isfile(os.path.join(job, "_analysis", "BRIEF.md")):
        return "skipped: no _analysis\\BRIEF.md"
    t0 = time.time()
    rc, out, err = run_tool([PY, PY_FLAG, "-X", "utf8", os.path.join(HERE, "broll_suggest.py"), job], 900)
    secs = round(time.time() - t0)
    if rc == 0:
        m = re.search(r"\(([^()]*)\)\s*$", (out.strip().splitlines() or [""])[-1])
        return f"done in {secs} s -> _analysis\\prep\\BROLL_SUGGEST.md" + (f" ({m.group(1)})" if m else "")
    return f"failed after {secs} s ({last_line(err, out) or f'exit {rc}'})"


def step_head(job):
    tool = os.path.join(HERE, "headroom_check.py")
    if not os.path.isfile(tool):
        return "tool not there yet (tools\\headroom_check.py)"
    t0 = time.time()
    rc, out, err = run_tool([PY, PY_FLAG, "-X", "utf8", tool, "measure", job], 1800)
    secs = round(time.time() - t0)
    if rc != 0:
        return f"failed after {secs} s ({last_line(err, out) or f'exit {rc}'})"
    try:
        rows = json.load(open(os.path.join(job, "_analysis", "prep", "HEADTOPS.json"), encoding="utf-8"))
        over = [r["take"] for r in rows if r.get("found") and r.get("over_share", 0) > 0]
        return (f"done in {secs} s: {len(rows)} takes measured -> _analysis\\prep\\HEADTOPS.md; head over the 4:5 top line at 1.0x in "
                f"{len(over)}" + (f" ({', '.join(os.path.basename(t) for t in over[:6])}{'...' if len(over) > 6 else ''})" if over else ""))
    except Exception:
        return f"done in {secs} s -> _analysis\\prep\\HEADTOPS.md"


def unmark(prep):
    """The new-job check writes _analysis\\prep\\prepping.json before a job's first download, so peeak.'s engine (overnight
    builds) leaves a job alone while its footage lands and this prep runs (PR-INTAKE-05 step 1); the prep's end removes it."""
    try:
        os.remove(os.path.join(prep, "prepping.json"))
    except OSError:
        pass


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    job = os.path.abspath(argv[0]).rstrip("\\/")
    # a job peeak.'s engine has claimed is the engine's (PR-ENGINE-02 step 0, PR-INTAKE-05 step 1): only its own run preps it
    m = re.search(r"(?<![A-Za-z])(C|CR)-\d+", os.path.basename(job), re.I)
    claim = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK", "engine", "claims",
                         f"{m.group(0).upper()}.json") if m else None
    if claim and os.path.isfile(claim) and "--engine" not in argv:
        print(f"prep_job: {m.group(0).upper()} is claimed by peeak.'s engine ({claim}); left alone. "
              "peeak.'s own run for this job passes --engine.")
        return 3
    model = argv[argv.index("--model") + 1] if "--model" in argv else "small.en"
    prep = os.path.join(job, "_analysis", "prep")
    os.makedirs(prep, exist_ok=True)
    cpath = os.path.join(prep, "cache.json")
    try:
        cache = json.load(open(cpath, encoding="utf-8"))
    except Exception:
        cache = {}
    cache.setdefault("sha1", {})
    cache.setdefault("words", {})
    files = takes_in(job)
    if not files:
        unmark(prep)
        print(f"prep_job: no takes in {job}")
        return 1
    questions, takes = [], []
    for f in files:
        t = probe(f)
        t["sha1"] = sha1(f, cache["sha1"])
        takes.append(t)
        for fl in t["flags"]:
            questions.append(f"{os.path.relpath(f, job)}: {fl}")
    sizes = other_raws(job)
    for t in takes:
        for p in sizes.get(os.path.getsize(t["file"]), []):
            if sha1(p, cache["sha1"]) == t["sha1"]:
                t["flags"].append(f"byte-identical to {p}")
                questions.append(f"{os.path.relpath(t['file'], job)} is byte-identical to {p}: the same footage as another job?")
    lines = script_lines(job)
    cov, words = [], {}
    if "--no-words" not in argv:
        try:
            words = transcribe(takes, model, cache["words"])
        except Exception as e:
            questions.append(f"transcripts not made ({type(e).__name__}: {str(e)[:160]})")
        json.dump({os.path.relpath(f, job): w for f, w in words.items()}, open(os.path.join(prep, "transcripts.json"), "w", encoding="utf-8"), ensure_ascii=False)
        if lines and words:
            cov = coverage(lines, words)
            miss = [c for c in cov if c["score"] < 0.6]
            for c in miss[:12]:
                questions.append(f"script line not clearly in any take ({c['label']}): \"{c['line']}\" (best {c['score']:.0%}"
                                 + (f" in {os.path.relpath(c['take'], job)})" if c["take"] else ")"))
            if len(miss) > 12:
                questions.append(f"... and {len(miss) - 12} more script lines not clearly in any take (all {len(miss)} in prep\\coverage.json): "
                                 "footage still missing from the Drive folder?")
            json.dump(cov, open(os.path.join(prep, "coverage.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    json.dump(cache, open(cpath, "w", encoding="utf-8"))
    xq = os.path.join(prep, "extra_questions.txt")           # the producer's own notes (a download that stopped, a
    xq_lines = []                                             # folder left out, a brief mismatch): kept on every run
    if os.path.isfile(xq):
        xq_lines = [l.strip().lstrip("- ") for l in open(xq, encoding="utf-8") if l.strip()]
        questions += xq_lines
    bro, bnote = (None, "skipped (--no-broll)") if "--no-broll" in argv else broll_options(lines) if lines else (None, "no script in BRIEF.md yet")
    # --- the build's first steps (6-9 in the docstring): each logged, none stops the prep
    steps, have_master = {}, False
    for key, label, flag in (("master", "Master (make_master.py, PR-BUILD-02 step 1)", "--no-master"),
                             ("analyse", "Audio analysis (analyse_audio.py, PR-BUILD-02 step 2)", "--no-analyse"),
                             ("suggest", "B-roll suggestions (broll_suggest.py)", "--no-suggest"),
                             ("head", "Head survey (headroom_check.py measure)", "--no-head")):
        t0 = time.time()
        try:
            if flag in argv:
                msg = f"skipped ({flag})"
            elif key == "master":
                msg, have_master = step_master(job, takes, lines, cov, xq_lines, questions, words)
            elif key == "analyse":
                msg = step_analyse(job, have_master, questions)
            elif key == "suggest":
                msg = step_suggest(job)
            else:
                msg = step_head(job)
        except Exception as e:
            msg = f"failed ({type(e).__name__}: {str(e)[:160]})"
        steps[key] = {"line": f"{label}: {msg}", "seconds": round(time.time() - t0)}
        print(f"prep_job: {label}: {msg}")
    # --- files
    md = [f"# Takes: {os.path.basename(job)} (prep {time.strftime('%Y-%m-%d %H:%M')}, transcripts by {model}, no script as context)", ""]
    for t in takes:
        rel = os.path.relpath(t["file"], job)
        md.append(f"## {rel}  ({t.get('dur', '?')} s, {t.get('fps', '?')} fps, {t.get('w')}x{t.get('h')}, rotation {t.get('rotation', 0)}, "
                  f"{t['size_mb']} MB, audio {t.get('audio', 0)})")
        if t["flags"]:
            md += [f"- CHECK: {fl}" for fl in t["flags"]]
        md += [f"- note: {n}" for n in t.get("notes", [])]
        ws = words.get(t["file"])
        if ws:
            md.append("> " + " ".join(w for w, _, _ in ws))
        md.append("")
    open(os.path.join(prep, "TAKES.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    if bro is not None:
        bm = [f"# B-roll options: {os.path.basename(job)} ({bnote}; options only, the editor picks: R-BROLL)", ""]
        for b in bro:
            bm.append(f"## {b['label']}: \"{b['line']}\"")
            bm += [f"- {c['path']} ({c['dur']} s, {c['orient']}; matched {', '.join(c['matched'])})" for c in b["clips"]]
            bm.append("")
        open(os.path.join(prep, "BROLL_OPTIONS.md"), "w", encoding="utf-8").write("\n".join(bm) + "\n")
    total = sum(t["size_mb"] for t in takes)
    covered = sum(1 for c in cov if c["score"] >= 0.6)
    formats = {}
    for t in takes:
        if t.get("w"):
            formats.setdefault(f"{t['w']}x{t['h']} {round(t.get('fps') or 0)} fps", []).append(os.path.basename(t["file"]))
    fmt_line = "; ".join(f"{k}: {len(v)} ({', '.join(v[:4])}{'...' if len(v) > 4 else ''})" for k, v in sorted(formats.items()))
    low = [k for k in formats if int(k.split("x")[0]) < 1080]
    if low and len(formats) > 1:
        fmt_line += f". Below 1080 wide: {', '.join(low)}: it will look softer than the rest once upscaled"
    status = "PREPPED" if not questions else f"PREPPED, {len(questions)} question(s) for next job"
    pm = [f"# PREP: {os.path.basename(job)}", "",
          f"{status} on {time.strftime('%Y-%m-%d %H:%M')} by tools\\prep_job.py (BETA 0.05 PR-INTAKE-05)", "",
          f"- Takes: {len(takes)}, {total:.0f} MB; details and transcripts in _analysis\\prep\\TAKES.md",
          f"- Formats (as they play): {fmt_line or 'not read'}",
          f"- Sync check (frame rate, sound against picture): {sum(1 for t in takes if not any('frame rate' in f or 'sound' in f for f in t['flags']))} of {len(takes)} clean",
          f"- Footage check against the other job folders: {sum(1 for t in takes if any('byte-identical' in f for f in t['flags']))} repeat(s)",
          f"- Script lines found in a take: {covered} of {len(cov)}" if cov else "- Script lines: " + ("no script in BRIEF.md yet" if not lines else "not matched (no transcripts)"),
          f"- B-roll options: " + (f"{len(bro)} line(s) with options in _analysis\\prep\\BROLL_OPTIONS.md ({bnote})" if bro is not None else bnote)]
    pm += [f"- {s['line']}" for s in steps.values()]
    if have_master:
        pm.append("- Before the cut: check the mirror on the master (label text, ring hand: PR-BUILD-02 step 1); a mirrored take "
                  "means moving master.mov, _analysis\\takes.json and the analyse_audio outputs aside and joining again")
    pm += ["", "## Questions for next job", ""]
    pm += [f"- {q}" for q in questions] or ["- none"]
    pm += ["", "Next: on \"next job\" (or Start job) read this, list the Drive folder again for anything new, settle the questions, "
           "then the build from PR-BUILD-01 step 2 (a master and audio analysis marked done above are the build's own first "
           "steps: reuse them)."]
    open(os.path.join(job, "_analysis", "PREP.md"), "w", encoding="utf-8").write("\n".join(pm) + "\n")
    json.dump({"status": status, "at": time.strftime("%Y-%m-%d %H:%M"), "takes": len(takes), "mb": round(total), "questions": questions,
               "script_found": f"{covered}/{len(cov)}" if cov else None,
               "steps": {k: s["line"].split(": ", 1)[1] for k, s in steps.items()},
               "step_seconds": {k: s["seconds"] for k, s in steps.items()}}, open(os.path.join(prep, "prep.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    unmark(prep)
    print(f"prep_job: {status}: {len(takes)} takes, {total:.0f} MB; script {covered}/{len(cov)}; questions {len(questions)}")
    for q in questions:
        print("  ?", q)
    print("PREP.md:", os.path.join(job, "_analysis", "PREP.md"))
    if "--no-notify" not in argv:
        notify_prepped(job, len(takes), total, questions)
    return 0


def notify_prepped(job, n_takes, mb, questions):
    """peeak. ping when a prep is done (user 2026-11-23: "notify in peeak. when a prep is done like cr-051 is done with the
    prep and downloads and ready for job build"). Every prep path ends here, the new-job check's and a chat's alike."""
    m = re.search(r"((?:CR|C)-\d+)$", os.path.basename(job), re.I)
    code = m.group(1).upper() if m else os.path.basename(job)
    nq = len(questions)
    text = (f"Footage downloaded and prepped ({n_takes} takes, {mb:.0f} MB). "
            + ("Ready for the build: press Start job." if not nq else
               f"{nq} question{'s' if nq != 1 else ''} to settle at the build (PREP.md), then it's ready: press Start job."))
    notifier = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK", "notify.py")
    if not os.path.isfile(notifier):
        print("prep_job: no PEEAK\\notify.py, no ping")
        return
    try:
        r = subprocess.run([sys.executable, PY_FLAG, "-X", "utf8", notifier, f"Prepped · {code}", text, "--level", "new", "--job", code],
                           capture_output=True, text=True, timeout=30)
        print("prep_job: peeak. ping", "sent" if r.returncode == 0 else f"failed ({(r.stderr or r.stdout).strip()[:160]})")
    except Exception as e:
        print(f"prep_job: peeak. ping failed ({type(e).__name__}: {e})")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
