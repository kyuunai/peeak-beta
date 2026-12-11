r"""Pin a Frame.io revision comment to the exact moment in the clip and in the reviewer's CapCut timeline (BETA 0.04 A3.3).

usage:
  revision_locate.py --clip "Oct26_C-88 Creator A_h1.mp4" --tc 00:00:12:05 [--end 00:00:14:00]
                     [--note "comment text"] [--by "commenter"] [--no-words]

--clip   the file name exactly as it shows on Frame.io (the same file sits in the job's FULL / BODY / HOOKS folder);
         a stored name with " [V<n>]" (a comment on an older version, peeak. 2026-11-25) is looked up without it and flagged
--tc     the comment's timecode: HH:MM:SS:FF (Frame.io), HH:MM:SS, MM:SS, or seconds
--end    the end of a range comment, if it has one
--note   the comment text; when given, the result is added to <job export folder>\REVISION\REVISION_R<n>.md
         (REVISION sits beside BODY, FULL and HOOKS; the fixed clip is saved there too, as <same name>_revised.mp4)
--by     who wrote the comment

What it does (read-only on video and CapCut):
1. finds the local copy of the clip and its frame rate, and turns the timecode into seconds and a frame number
2. finds the CapCut timeline that was exported as this clip (same project, matching name and length) and lists everything
   on every track at that moment: A-roll, B-roll, captions, hook text, audio, each with its timeline span and source in-point.
   If the moment falls inside an exported body MP4, it follows it into the BODY timeline as well.
3. saves stills at the moment (and range end) in REVISION\notes, and transcribes 2 s either side so the words are known
4. prints all of it, and writes it to the round's notes file when --note is given
"""
import argparse, glob, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # whisper_model.py; python -I leaves this folder off sys.path

H = os.path.expanduser("~")
def _exports():
    """This PC's FINAL EDITS (peeak_paths, 2026-12-11: a friend's work folder can be anywhere), else Desktop\\MANLY WORKS's."""
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK"))
        import peeak_paths
        return peeak_paths.exports_root()
    except Exception:
        return os.path.join(H, "Desktop", "MANLY WORKS", "FINAL EDITS")


EXPORTS = os.environ.get("MANLY_EXPORTS_DIR") or _exports()  # the env var: tests only
DRAFTS = os.path.join(os.environ.get("LOCALAPPDATA", ""), "CapCut", "User Data", "Projects", "com.lveditor.draft")
FF = glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg_*", "ffmpeg-*", "bin"))
FFMPEG = os.path.join(FF[0], "ffmpeg.exe") if FF else "ffmpeg"
FFPROBE = os.path.join(FF[0], "ffprobe.exe") if FF else "ffprobe"


def find_clip(name):
    hits = []
    for root, dirs, files in os.walk(EXPORTS):
        dirs[:] = [d for d in dirs if d.upper() not in ("REVISION", "REVISIONS")]  # the original upload, never a _revised copy
        hits += [os.path.join(root, f) for f in files if f.lower() == name.lower()]
    if not hits:
        sys.exit(f"No local copy of {name} under {EXPORTS}.")
    return sorted(hits, key=lambda p: ("FULL" not in p, p))[0]


def probe(path):
    out = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                          "-show_entries", "format=duration", "-of", "json", path], capture_output=True, text=True).stdout
    j = json.loads(out)
    n, d = j["streams"][0]["r_frame_rate"].split("/")
    return float(n) / float(d), float(j["format"]["duration"])


def parse_tc(tc, fps):
    tc = tc.strip()
    p = tc.split(":")
    if len(p) == 4:
        h, m, s, f = map(float, p)
        return h * 3600 + m * 60 + s + f / fps
    if len(p) == 3:
        h, m, s = map(float, p)
        return h * 3600 + m * 60 + s
    if len(p) == 2:
        m, s = map(float, p)
        return m * 60 + s
    return float(tc)


def fmt(t, fps):
    f = round(t * fps)
    s, fr = divmod(f, round(fps))
    return f"{int(s // 3600):02d}:{int(s % 3600 // 60):02d}:{int(s % 60):02d}:{int(fr):02d}"


def timelines():
    """Every CapCut timeline: (project, timeline name, data)."""
    out = []
    for proj in os.listdir(DRAFTS) if os.path.isdir(DRAFTS) else []:
        P = os.path.join(DRAFTS, proj)
        if not os.path.isdir(P):
            continue
        names = {}
        lay = os.path.join(P, "timeline_layout.json")
        if os.path.isfile(lay):
            for dock in json.load(open(lay, encoding="utf-8")).get("dockItems", []):
                names.update(zip(dock.get("timelineIds", []), dock.get("timelineNames", [])))
        for f in glob.glob(os.path.join(P, "Timelines", "*", "draft_content.json")):
            tid = os.path.basename(os.path.dirname(f))
            try:
                out.append((proj, names.get(tid, tid), json.load(open(f, encoding="utf-8"))))
            except (OSError, ValueError):
                pass
    return out


def label(kind, m):
    if kind == "texts":
        try:
            return json.loads(m["content"])["text"].replace("\n", " / ")
        except Exception:
            return str(m.get("content", ""))[:80]
    return os.path.basename(m.get("path") or m.get("name") or m.get("material_name") or "")


def at(data, t0, t1):
    """Track items overlapping t0..t1 (seconds)."""
    byid = {m["id"]: (k, m) for k, v in data["materials"].items() if isinstance(v, list) for m in v if isinstance(m, dict) and "id" in m}
    rows = []
    for tr in data["tracks"]:
        for s in tr["segments"]:
            a = s["target_timerange"]["start"] / 1e6
            b = a + s["target_timerange"]["duration"] / 1e6
            if b <= t0 or a > t1 or (t0 == t1 and not a <= t0 < b):
                continue
            kind, m = byid.get(s["material_id"], ("?", {}))
            src = (s.get("source_timerange") or {}).get("start", 0) / 1e6
            rows.append({"track": tr.get("name") or tr["type"], "type": tr["type"], "kind": kind, "what": label(kind, m),
                         "from": a, "to": b, "src_at": src + max(t0, a) - a, "hidden": s.get("visible") is False})
    return rows


def words(path, t0, t1):
    try:
        import faster_whisper  # noqa: F401 (whisper_model loads it; here only to say when it is missing)
    except ImportError:
        return "(faster-whisper not installed)"
    import whisper_model
    a, b = max(0, t0 - 2), t1 + 2
    wav = os.path.join(os.environ.get("TEMP", "."), "revision_window.wav")
    subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", path, "-ac", "1", "-ar", "16000", wav], check=True)
    segs, _ = whisper_model.load("medium", cpu_threads=0).transcribe(wav, word_timestamps=True, language="en")
    out = []
    for s in segs:
        for w in s.words or []:
            mark = "*" if a + w.start <= t1 and a + w.end >= t0 else ""
            out.append(f"{mark}{w.word.strip()}{mark}")
    os.remove(wav)
    return " ".join(out) or "(no speech)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip", required=True)
    ap.add_argument("--tc", required=True)
    ap.add_argument("--end")
    ap.add_argument("--note")
    ap.add_argument("--by", default="")
    ap.add_argument("--no-words", action="store_true")
    a = ap.parse_args()
    # 2026-11-25: peeak.'s Frame.io reader stores comments on a stack's older versions as "<upload name> [V<n>]";
    # the local file is the plain name (one project, fixed in place), so look that up and say which version was commented
    vm = re.fullmatch(r"(.*?)\s*\[V(\d+)\]\s*", a.clip)
    older = vm.group(2) if vm else ""
    if vm:
        a.clip = vm.group(1)

    clip = find_clip(a.clip)
    fps, dur = probe(clip)
    t0 = parse_tc(a.tc, fps)
    t1 = parse_tc(a.end, fps) if a.end else t0
    if not 0 <= t0 <= dur or t1 < t0:
        sys.exit(f"Timecode {a.tc}{' - ' + a.end if a.end else ''} is outside the clip (0 - {dur:.2f} s).")
    jobdir = os.path.dirname(os.path.dirname(clip))
    code = (re.search(r"(?<![A-Z])CR?-\d+", a.clip) or re.search(r"(?<![A-Z])CR?-\d+", jobdir) or [""])[0]  # C-88 and CR-019
    part = (re.search(r"_(h\d+|body)\.mp4$", a.clip, re.I) or [None, ""])[1].upper()

    L = [f"### {a.clip} at {fmt(t0, fps)}" + (f" to {fmt(t1, fps)}" if a.end else ""),
         f"- Comment: \"{a.note}\"" + (f" ({a.by})" if a.by else "") if a.note else "- Comment: (not given)",
         f"- Time: {t0:.3f} s (frame {round(t0 * fps)})" + (f" to {t1:.3f} s (frame {round(t1 * fps)}), {t1 - t0:.2f} s long" if a.end else "") + f", in a {dur:.2f} s clip at {fps:g} fps",
         f"- Local file: {clip}"]
    if older:
        L.insert(1, f"- Frame.io version: V{older}, an OLDER version of this upload. The local file and the CapCut timeline are the "
                    "newest state, so this moment may have moved or already been fixed: check it before changing anything.")

    # the CapCut timeline this clip was exported from
    cands = [(abs(d["duration"] / 1e6 - dur), p, n, d) for p, n, d in timelines() if code and code in p and (not part or n.upper() == part)]
    cands.sort(key=lambda c: c[0])
    if cands and cands[0][0] < 0.1:
        _, proj, name, data = cands[0]
        L.append(f"- CapCut: project \"{proj}\", timeline {name} (length matches the clip)")
        rows = at(data, t0, t1)
        for r in rows:
            L.append(f"  - {r['track']} ({r['kind']}): {r['what']} | on timeline {r['from']:.2f}-{r['to']:.2f} s | source time here {r['src_at']:.2f} s" + (" | HIDDEN" if r["hidden"] else ""))
            if r["type"] == "video" and r["what"].lower().endswith("_body.mp4"):
                body = next((d for p, n, d in timelines() if p == proj and n.upper() == "BODY"), None)
                if body:
                    b0 = r["src_at"]
                    b1 = b0 + (t1 - t0)
                    L.append(f"    Inside the body MP4 this is {b0:.2f} s. BODY timeline at that moment:")
                    for q in at(body, b0, b1):
                        L.append(f"    - {q['track']} ({q['kind']}): {q['what']} | on BODY timeline {q['from']:.2f}-{q['to']:.2f} s | source time {q['src_at']:.2f} s" + (" | HIDDEN" if q["hidden"] else ""))
                    if not any(q["type"] == "text" for q in at(body, b0, b1)):
                        L.append("    (No caption track in BODY here: the captions are burned into its video, so a caption fix means re-rendering that body or covering it.)")
    else:
        L.append("- CapCut: no timeline in a project for " + (code or "this job") + " has the same length as this clip, so it may have been exported from an edit that isn't saved. Ask before changing anything.")

    # stills go with the round's notes only for a real comment; a lookup without --note leaves the export folder untouched
    notes = os.path.join(jobdir, "REVISION", "notes") if a.note else os.path.join(os.environ.get("TEMP", "."), "revision_locate")
    os.makedirs(notes, exist_ok=True)
    stem = os.path.splitext(a.clip)[0]
    shots = []
    for t in sorted({t0, t1}):
        jp = os.path.join(notes, f"{stem}_{fmt(t, fps).replace(':', '-')}.jpg")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", clip, "-frames:v", "1", "-q:v", "3", jp], check=True)
        shots.append(jp)
    L.append("- Stills: " + " ; ".join(shots))
    if not a.no_words:
        L.append("- Words around it (2 s either side; *starred* = inside the commented time): " + words(clip, t0, t1))
    L += ["- Fix: (to be filled in)", "- Status: open"]
    text = "\n".join(L)
    print(text)

    if a.note:
        rev = os.path.join(jobdir, "REVISION")
        rounds = sorted(int(m.group(1)) for f in os.listdir(rev) if (m := re.fullmatch(r"REVISION_R(\d+)\.md", f)))
        n = rounds[-1] if rounds and "Status: open" in open(os.path.join(rev, f"REVISION_R{rounds[-1]}.md"), encoding="utf-8").read() else (rounds[-1] + 1 if rounds else 1)
        path = os.path.join(rev, f"REVISION_R{n}.md")
        new = not os.path.exists(path)
        with open(path, "a", encoding="utf-8") as fh:
            if new:
                fh.write(f"# Revision round {n}: {os.path.basename(jobdir)}\n\nEach note: the comment, its exact time, what is there in the clip and in CapCut, the fix, and its status.\n\n")
            fh.write(text + "\n\n")
        print(f"\nAdded to {path}")


main()
