r"""Exactly how far a clip build is, from the files each step leaves (user, 2026-11-23: "let peeak. track it automatically,
no delays, no waiting time or guessing when it finishes just let it sync automatically with no delay").

No clock, no estimate: every step below is done when its file is there, so the share of finished steps is exact (memory
accurate-percentages). The plan grows when the strategist sends the editor back (one more editor/check/strategist round),
the same way peeak.'s pot already counts rounds.

Steps of a build (BETA 0.05 PR-STUDIO-01, PR-BUILD-02):
   1 brief       _analysis\BRIEF.md
   2 prep        _analysis\PREP.md                               (prep_job.py; a job started without a prep: skipped = done once the master is)
   3 master      master.mov + _analysis\takes.json                (make_master.py: the takes joined)
   4 audio       _analysis\words.json                             (analyse_audio.py)
   5 cut         _analysis\cutlist.json + _analysis\cut_audio.wav (the cut)
   6 cut_words   _analysis\cut_words.json                         (the cut's words timed: captions come from here)
   7 plan        job.json                                         (render_job.py's plan: hooks, captions, B-roll, look)
   8 capcut      a CapCut project of this code (draft_content.json in CapCut's project folder)
   9 editor      _analysis\studio\r0\editor.md                    (the editor's part done)
  10 gate        _analysis\studio\r0\qc_report.md|json            (qc_project.py, the machine check)
  11 strategist  _analysis\studio\r0\strategist\strategist.md or r0\strategist.md
     ... per fix round rN (N>=1): editor, gate, strategist again (no strategist in a quality-checker fix round)
  12 quality     _analysis\studio\[rN\]qc_final\*.md              (the quality checker)
  13 previews    PEEAK\previews\<newest project of this code>\index.json, newer than the last editor.md
  14 handover    _analysis\studio\HANDOVER.json                   (written by the producer at the hand-over: --handover)

usage: build_progress.py <job folder | code>               print the steps and write _analysis\studio\progress.json
       build_progress.py <job> --handover [--project "<name>"]   mark the hand-over done (the producer, after the ping)
       build_progress.py <job> --json                       print the JSON only
Import: from build_progress import scan; scan(folder) -> dict (no writes). peeak. calls scan() whenever a file changes
in the job folder, the studio folder, CapCut's project folder or its previews (a file watcher, so it moves the moment a
step's file lands). Read-only except progress.json and HANDOVER.json.
"""
import glob, json, os, re, sys, time

HOME = os.path.expanduser("~")
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK"))
import peeak_paths  # noqa: E402  (friends' bug report, 2026-12-01: the job root was the author's Desktop path)
WORK = peeak_paths.work_root()
BETA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import peeak_where  # noqa: E402  (on the path through the PEEAK folder above)
PREVIEWS = os.path.join(peeak_where.home(os.path.join(BETA, "PEEAK")), "previews")   # the running peeak.'s (2026-12-05)
CFG = os.path.join(HOME, "manly-config.json")
MAX_ROUNDS = 3                                   # BETA 0.05 studio.max_rounds: strategist reviews at most
REVIEW_ROUNDS = 2                                # BETA 0.05 studio.review_rounds: strategist reviews by default
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from brain_settings import S as _S
    MAX_ROUNDS = int(_S("studio.max_rounds", MAX_ROUNDS))
    REVIEW_ROUNDS = int(_S("studio.review_rounds", REVIEW_ROUNDS))
except Exception:
    pass

LABELS = {"brief": "Brief written", "prep": "Footage downloaded and prepped", "master": "Takes joined (master)",
          "audio": "Audio analysed", "cut": "Cut made", "cut_words": "Cut words timed", "plan": "Edit plan (captions, B-roll, look)",
          "capcut": "CapCut project written", "editor": "Editor's part done", "gate": "Machine check (gate)",
          "strategist": "Strategist's review", "quality": "Quality checker", "previews": "Previews rendered",
          "handover": "Handed over"}


def _drafts_root():
    root = os.path.join(os.environ.get("LOCALAPPDATA", ""), "CapCut", "User Data", "Projects", "com.lveditor.draft")
    try:
        with open(CFG, encoding="utf-8-sig") as f:
            return json.load(f).get("capcut_drafts_dir", root) or root
    except Exception:
        return root


def _code(folder):
    m = re.search(r"((?:CR|C)-\d+)$", os.path.basename(folder.rstrip("\\/")), re.I)
    return m.group(1).upper() if m else ""


def resolve(arg):
    if os.path.isdir(arg):
        return os.path.abspath(arg)
    code = arg.upper()
    found = [p for p in peeak_paths.job_dirs(code) if os.path.isdir(p)]     # newest first, month folders too
    return found[0] if found else None


def _mt(*paths):
    """Newest mtime of the paths that exist, or 0."""
    m = 0
    for p in paths:
        try:
            m = max(m, os.path.getmtime(p))
        except OSError:
            pass
    return m


def _strat_clean(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            head = f.read(4000)
    except OSError:
        return False
    return "CLEAN" in head and "MUST" not in head.split("CLEAN", 1)[0][-200:]


def _has_must(path):
    """A review that still has a MUST item (a numbered line marked MUST): that is what earns review 3."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read(60000)
    except OSError:
        return False
    return bool(re.search(r"(?m)^\W*N?\d+\W.*\bMUST\b", text))


def _projects(code):
    """CapCut projects of this code, newest first: [(name, draft_content mtime)]."""
    out = []
    for d in glob.glob(os.path.join(_drafts_root(), f"*{code}*")):
        mt = _mt(os.path.join(d, "draft_content.json"), os.path.join(d, "draft_info.json"))
        if mt and re.search(rf"(?<![A-Za-z0-9-]){re.escape(code)}(?![0-9])", os.path.basename(d), re.I):
            out.append((os.path.basename(d), mt))
    return sorted(out, key=lambda x: -x[1])


def scan(folder):
    folder = os.path.abspath(folder)
    code = _code(folder)
    an = os.path.join(folder, "_analysis")
    st = os.path.join(an, "studio")
    has = lambda *p: os.path.isfile(os.path.join(folder, *p))
    steps = []

    def add(key, done, label=None, rnd=None, files=()):
        # "at": when the step's file landed (its mtime, local time), for the timing review; None while not done
        m = _mt(*files) if done and files else 0
        steps.append({"id": key if rnd is None else f"{key}_r{rnd}", "label": label or LABELS[key], "done": bool(done),
                      "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(m)) if m else None})
    J = lambda *p: os.path.join(folder, *p)

    master = has("master.mov") and has("_analysis", "takes.json")
    add("brief", has("_analysis", "BRIEF.md"), files=[J("_analysis", "BRIEF.md")])
    add("prep", has("_analysis", "PREP.md") or master, files=[J("_analysis", "PREP.md")])
    add("master", master, files=[J("master.mov"), J("_analysis", "takes.json")])
    add("audio", has("_analysis", "words.json"), files=[J("_analysis", "words.json")])
    add("cut", has("_analysis", "cutlist.json") and has("_analysis", "cut_audio.wav"), files=[J("_analysis", "cutlist.json"), J("_analysis", "cut_audio.wav")])
    add("cut_words", has("_analysis", "cut_words.json"), files=[J("_analysis", "cut_words.json")])
    add("plan", has("job.json"), files=[J("job.json")])
    projects = _projects(code) if code else []
    add("capcut", bool(projects), files=[os.path.join(_drafts_root(), projects[-1][0], "draft_content.json")] if projects else ())

    rounds = []
    if os.path.isdir(st):
        rounds = sorted(int(d[1:]) for d in os.listdir(st) if d[:1] == "r" and d[1:].isdigit() and os.path.isdir(os.path.join(st, d)))
    if not rounds:
        rounds = [0]
    # PR-STUDIO-01 steps 3-8 (user 2026-11-23): review 1 in r0 after the whole build, review 2 in r1; a third (r2) only
    # when review 2 still has a MUST; never more than MAX_ROUNDS. A review with changes left and no review after it is
    # followed by one fix round with no review (editor + gate), then the final QA.
    def review_file(n):
        rd = os.path.join(st, f"r{n}")
        return next((q for q in (os.path.join(rd, "strategist", "strategist.md"), os.path.join(rd, "strategist.md"))
                     if os.path.isfile(q)), "")
    planned, over_at, over_clean = REVIEW_ROUNDS, None, False
    for n in rounds:
        sm = review_file(n)
        if not sm:
            break
        if _strat_clean(sm):
            over_at, over_clean = n, True
            break
        if n + 1 >= MAX_ROUNDS:
            over_at = n
            break
        if n + 1 >= REVIEW_ROUNDS:
            if _has_must(sm):
                planned = n + 2
            else:
                over_at = n
                break
    planned = min(planned, MAX_ROUNDS)
    last_editor = 0
    for n in rounds:
        rd = os.path.join(st, f"r{n}")
        ed = os.path.join(rd, "editor.md")
        last_editor = max(last_editor, _mt(ed))
        tag = "" if n == 0 else f" (fix round {n})"
        add("editor", os.path.isfile(ed), LABELS["editor"] + tag, n, files=[ed])
        gfiles = [os.path.join(rd, *p) for p in (("qc_report.md",), ("qc_report.json",), ("producer", "qc_report.md"), ("producer", "qc_report.json"))]
        gate = any(os.path.isfile(g) for g in gfiles)
        add("gate", gate, LABELS["gate"] + tag, n, files=gfiles)
        if (over_at is None or n <= over_at) and n < planned:
            sm = review_file(n) or os.path.join(rd, "strategist", "strategist.md")
            add("strategist", os.path.isfile(sm), f"Strategist review {n + 1} of {planned}", n, files=[sm])
    last = rounds[-1]
    nx = last + 1
    if over_at is None and review_file(last) and nx < planned:
        # a list of changes with another review to come: the plan grows by it now (editor, gate, strategist)
        add("editor", False, LABELS["editor"] + f" (fix round {nx})", nx)
        add("gate", False, LABELS["gate"] + f" (fix round {nx})", nx)
        add("strategist", False, f"Strategist review {nx + 1} of {planned}", nx)
    elif over_at == last and not over_clean:
        # the last review's changes: one fix round with no review, then the final QA
        add("editor", False, LABELS["editor"] + f" (fix round {nx})", nx)
        add("gate", False, LABELS["gate"] + f" (fix round {nx})", nx)
    qcs = [f for q in [os.path.join(st, f"r{n}", "qc_final") for n in rounds] + [os.path.join(st, "qc_final")]
           for f in glob.glob(os.path.join(q, "*.md"))
           # 2026-12-14 (CR-105): the gate run by the quality checker writes qc_report.md here too; that is not its report
           if not f.endswith("_debug.md") and os.path.basename(f).lower() != "qc_report.md"]
    add("quality", bool(qcs), files=qcs)
    newest = projects[0][0] if projects else ""
    idx = os.path.join(PREVIEWS, newest, "index.json") if newest else ""
    add("previews", bool(idx) and os.path.isfile(idx) and _mt(idx) >= last_editor > 0, files=[idx] if idx else ())
    ho = os.path.join(st, "HANDOVER.json")
    add("handover", os.path.isfile(ho), files=[ho])

    done = sum(1 for s in steps if s["done"])
    # the step being worked on: the first one not done (steps can finish out of order, e.g. a prep's master; the count stays exact)
    cur = next((s for s in steps if not s["done"]), None)
    return {"code": code, "folder": folder, "project": newest, "step": done, "of": len(steps),
            "progress": done / len(steps) if steps else None, "current": cur["label"] if cur else "Done",
            "done": cur is None, "steps": steps, "updated": time.strftime("%Y-%m-%d %H:%M:%S")}


def write(folder, data):
    st = os.path.join(folder, "_analysis", "studio")
    os.makedirs(st, exist_ok=True)
    p = os.path.join(st, "progress.json")
    keep = {k: v for k, v in data.items() if k != "updated"}
    try:
        with open(p, encoding="utf-8") as f:
            old = json.load(f)
        if {k: v for k, v in old.items() if k != "updated"} == keep:
            return p                                   # nothing moved: leave the file alone (no needless watcher events)
    except Exception:
        pass
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    for _ in range(20):
        try:
            os.replace(tmp, p)
            break
        except PermissionError:                        # peeak. reading it at that instant
            time.sleep(0.05)
    return p


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    folder = resolve(argv[0])
    if not folder:
        print(f"build_progress: no job folder for {argv[0]}")
        return 1
    if "--handover" in argv:
        proj = argv[argv.index("--project") + 1] if "--project" in argv else ""
        st = os.path.join(folder, "_analysis", "studio")
        os.makedirs(st, exist_ok=True)
        with open(os.path.join(st, "HANDOVER.json"), "w", encoding="utf-8") as f:
            json.dump({"at": time.strftime("%Y-%m-%d %H:%M:%S"), "project": proj}, f, indent=1, ensure_ascii=False)
    data = scan(folder)
    write(folder, data)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False, indent=1))
        return 0
    print(f"{data['code']}: step {data['step']} of {data['of']} done ({data['progress']:.0%}) · now: {data['current']}")
    for s in data["steps"]:
        print(("  [x] " if s["done"] else "  [ ] ") + s["label"] + (f"  ({s['at'][11:16]})" if s.get("at") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
