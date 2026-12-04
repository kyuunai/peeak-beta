r"""broll_suggest.py - B-roll candidates for each script line of a job (BETA 0.05 R-BROLL-01 to R-BROLL-04, 2026-11-21).

usage: broll_suggest.py "<job folder>" [--k 3] [--line "<text>" ...] [--all] [--out <file.md>] [--source picsio|folder]

For the editor's dress step: it reads the script lines from <job>\_analysis\BRIEF.md (prep_job.script_lines), or the
--line texts, and ranks B-roll from two sources for each line (2026-11-26, user: "make sure that there is a choice inside
peeak. for the user where the b-rolls will be mainly taken from, either from pics.io or a drive that they use", "but let
pics.io be the default option"):
  - Pics.io: its B-ROLL collection (/MANLY (New)/B-ROLL) through tools\picsio_get.py --list (search only; kept an hour in
    <job>\_analysis\prep\picsio_broll.json). BAR SOAP B-ROLL SHOTS and AI-made, pump-bottle, old-pack or old-website
    clips are left out. The clips that fit a line are listed newest upload first.
  - The media folders: peeak.'s Setup > Media folders (%APPDATA%\peeak\media.json), else MANLY CONTENTS (manly-config
    library_dir). A folder with _LIBRARY_INDEX.csv is ranked from it, any other folder by its file and folder names.
  The main source is peeak.'s Setup choice "B-roll mainly from" (engine.json broll_source, read with job_limits.py;
  --source overrides it): about two thirds of each line's slots; the other source, the fallback, keeps at least a third.
It suggests; the brief's own B-roll, the concept and the editor's eye decide (R-BROLL-04: match the named thing exactly,
fit the person and the side of the story). The strategist notes are not used here: they are for checking (user, 2026-11-21).
  - Strong match: the clip's keywords, beats and good_ad_lines (Pics.io: its name, keywords and collection); weak: action,
    objects, setting, people, emotion. Common spoken forms are widened (smell / odor / B.O. / stink, mum / mom, son / teen /
    boy, gyno / man boobs ...).
  - The job's people (from its name: Mum, Son, Grandma, Dad ...) lift clips with the same people.
  - A line naming Manly, the product or the offer lifts PRODUCT clips.
  - Left out: clips used in the last broll.recent_skip_jobs jobs (broll_recent.py; Pics.io clips by asset id from each
    job's _edit\picsio.json, and by name), clips already in this job's job.json / plan.json / _edit\picsio.json
    (broll.reuse), and clips the index rates "poor". AI-made clips (L5 CO-AI) are listed only with --all, last and marked AI.
Writes <job>\_analysis\prep\BROLL_SUGGEST.md (and .json) unless --out says otherwise, and prints "picsio: <state>".
Read-only on the library and on Pics.io.
"""
import csv, json, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
ID_RX = re.compile(r"_([A-Z]\d{4}(?:-\d)?)\.\w+$")
STOP = set("""a an the and or but so to of in on at for with is it its i you he she we they me my your our that this just like
be was were are do did does if as by oh yeah okay ok well really very then there here what when how why who not no yes all
any some more most much can could would should will im ive id ill dont didnt doesnt isnt wasnt cant wont youre theyre thats
about from into out up down over than too also only even still now been being have has had get got go going went make made
know think say said one two thing things way because thought told tell telling look looked came come back day days week every
same first time little lot many doing done probably exact honestly simply finally actually almost where right never always
ever something nothing anything everything someone them him her his hers their us whom which while again ago after before
lets let us mean literally gonna wanna kind sort pretty fine completely case happened thinking reason feel felt wrong myself
towards years nothing need understand remember ask asked tried older slowly different person stopped noticing avoiding
excitement whole knew give gave bad sitting started change total looked eyes grind months surprise finally paid way age
start started keep kept put took take using use used want wanted find found trying try better best good great""".split())
PEOPLE_WORDS = {"mum", "mom", "son", "teen", "boy", "kid", "girl", "dad", "grandma", "grandmother", "mother", "father", "man",
                "woman", "sister", "daughter", "brother", "family", "parent", "parents", "child", "children"}
WIDEN = [  # spoken words -> the words the library index uses
    ({"smell", "smells", "smelly", "stink", "stinks", "stinky", "odor", "odour", "bo", "funk", "funky", "reek", "reeks", "sweat", "sweaty"},
     {"smell", "odor", "bo", "stink", "sweat"}),
    ({"mum", "mom", "mother", "mums", "moms", "mama"}, {"mum", "mom"}),
    ({"son", "sons", "teen", "teenager", "teenage", "boy", "boys", "kid", "kids", "lad"}, {"son", "teen", "boy"}),
    ({"gyno", "gynecomastia", "moobs", "boobs", "chest"}, {"gynecomastia", "man boobs", "chest"}),
    ({"hormone", "hormones", "estrogen", "oestrogen", "testosterone", "endocrine", "puberty"}, {"hormone", "estrogen", "testosterone", "puberty"}),
    ({"bacteria", "germs", "germ", "microbes"}, {"bacteria", "germs"}),
    ({"chemicals", "chemical", "toxins", "toxic", "parabens", "sulfates", "phthalates", "fragrance", "ingredients", "label", "labels"},
     {"chemicals", "ingredients", "label", "parabens"}),
    ({"shower", "showers", "showering", "bath", "wash", "washing"}, {"shower", "wash"}),
    ({"deodorant", "deo", "spray", "sprays", "antiperspirant"}, {"deodorant", "spray"}),
    ({"gift", "gifts", "present", "presents", "christmas", "thanksgiving", "holiday"}, {"gift", "christmas", "present"}),
    ({"price", "expensive", "cheap", "cost", "costs", "dollars", "money", "afford"}, {"price", "money", "expensive"}),
    ({"school", "class", "teacher", "classroom"}, {"school", "teacher", "class"}),
    ({"sport", "sports", "basketball", "football", "footy", "soccer", "practice", "training", "gym"}, {"sport", "basketball", "football", "gym"}),
    ({"tired", "energy", "sleep", "lazy", "exhausted"}, {"tired", "energy", "sleep"}),
    ({"hoodie", "clothes", "laundry", "shirt", "sheets"}, {"hoodie", "laundry", "clothes"}),
    ({"natural", "plant", "plants", "kakadu", "australian"}, {"natural", "plant", "kakadu"}),
    ({"lift", "lifted", "lifting", "weights", "workout", "gym", "exercise"}, {"gym", "workout", "weights", "exercise"}),
    ({"diet", "food", "eat", "eating", "meal", "meals", "dinner", "breakfast", "lunch"}, {"food", "meal", "eating", "dinner"}),
    ({"supplement", "supplements", "vitamins", "pills", "zinc", "magnesium", "ashwagandha"}, {"supplements", "pills", "vitamins"}),
    ({"mirror", "reflection"}, {"mirror"}),
    ({"dance", "dancing", "wedding", "party", "prom"}, {"dance", "party"}),
    ({"crush", "dating", "date", "girlfriend", "girls"}, {"girls", "dating", "crush"}),
    ({"phone", "texting", "scrolling", "instagram", "tiktok"}, {"phone", "texting"}),
]
PEOPLE = {"mum": {"mum", "mom"}, "mom": {"mum", "mom"}, "son": {"son", "teen boy", "teen"}, "grandma": {"grandma", "grandmother"},
          "dad": {"dad", "father", "man"}, "girl": {"girl", "girls"}, "sister": {"sister", "girl"}, "daughter": {"daughter", "girl"},
          "girlfriend": {"girlfriend", "girl"}, "boyfriend": {"boyfriend", "boy"}}
PRODUCT_LINE = re.compile(r"\bmanly\b|body ?wash|deodorant|\bdeo\b|\bkit\b|\bbottles?\b|\d+ ?(%|percent) ?off|\bfree\b|\bgifts?\b|\boffer\b|\bdeal\b", re.I)
PICS_BROLL = "6a7db900b5f22e9bdd4058ba"   # Pics.io /MANLY (New)/B-ROLL (732 videos on 2026-11-26); its AI collections sit outside it
PICS_SKIP = re.compile(r"bar soap|\bpump\b|old (website|bottle|pack|label)|\bai\b|\bveo\b|\bsora\b|\bkling\b|higgsfield|midjourney", re.I)
MEDIA_CFG = os.path.join(os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming"), "peeak", "media.json")
VIDEO_EXT = (".mp4", ".mov", ".m4v")
PICSIO_GET = os.path.join(HERE, "picsio_get.py")      # it reads the Pics.io key, so the shared kit leaves it out (build_share.py)
NO_PICSIO = "not reachable: this kit has no tools\\picsio_get.py"
BAN_NOTE = {"note": None, "said": False}               # banned(): why the reviewers' lists couldn't be read, said once


def words(t):
    return [w for w in re.sub(r"[^a-z0-9' ]", " ", (t or "").lower().replace("\u2019", "'")).replace("'", "").split() if w]


def widen(ws):
    out = set(ws)
    for spoken, lib in WIDEN:
        if out & spoken:
            out |= lib
    return out - STOP


def _paths():
    """PEEAK\\peeak_paths.py: where the B-roll library is on this PC (friends' bug report, 2026-12-01: no more drive guessing)."""
    p = os.path.join(os.path.dirname(HERE), "PEEAK")
    if p not in sys.path:
        sys.path.append(p)
    import peeak_paths
    return peeak_paths


def library_root():
    """The B-roll library "LIB:" paths are under: manly-config.json library_dir, found by its drive label when the letter
    changes."""
    return _paths().library_dir()


def folder_roots():
    """peeak.'s Setup > Media folders (%APPDATA%\\peeak\\media.json), else the B-roll library."""
    try:
        ch = (json.load(open(MEDIA_CFG, encoding="utf-8-sig")) or {}).get("folders") or []
    except (OSError, ValueError, AttributeError):
        ch = []
    ch = [os.path.normpath(p) for p in ch if isinstance(p, str) and os.path.isdir(p)]
    return ch or [r for r in [library_root()] if r]


def folder_rows():
    """The media folders' clips: a folder's _LIBRARY_INDEX.csv when it has one, else its video files by name."""
    rows, roots = [], folder_roots()
    lib = os.path.normcase(os.path.normpath(library_root() or "?"))
    for root in roots:
        idx = os.path.join(root, "_LIBRARY_INDEX.csv")
        if os.path.isfile(idx):
            pre = "LIB:" if os.path.normcase(os.path.normpath(root)) == lib else os.path.join(root, "")
            for r in csv.DictReader(open(idx, encoding="utf-8-sig")):
                r["ref"] = pre + (r.get("path") or "")
                rows.append(r)
            continue
        # shortcut: a folder without an index is walked on every run; cache it when a big drive makes this slow
        for dp, dn, fn in os.walk(root):
            dn[:] = [x for x in dn if not x.startswith((".", "_backup", "$"))]
            for f in fn:
                if f.lower().endswith(VIDEO_EXT):
                    p = os.path.join(dp, f)
                    text = re.sub(r"[_\-.]+", " ", os.path.splitext(os.path.relpath(p, root))[0].replace(os.sep, " "))
                    rows.append({"path": p, "ref": p, "keywords": text, "people": text.lower(),
                                 "source": "ai" if re.search(r"\bai\b", text, re.I) else "folder"})
    if not roots:
        return rows, f"none reachable ({_paths().library_missing()}; or choose them in peeak.'s Setup > Media folders)"
    return rows, f"{len(rows)} clips in {'; '.join(roots)}"


def _pics_words(path):
    """A collection path's useful words: what comes after B-ROLL, without the creators' names."""
    parts = [p.strip() for p in (path or "").split("/") if p.strip()]
    parts = parts[parts.index("B-ROLL") + 1:] if "B-ROLL" in parts else parts
    return " ".join(p for p in parts if not re.search(r"\((US|AU|UK|CA|NZ)\)", p))


def picsio_rows(job):
    """Pics.io's B-ROLL videos as rows (tools\\picsio_get.py --list, search only), kept an hour in the job's prep folder."""
    cache = os.path.join(job, "_analysis", "prep", "picsio_broll.json") if job else None
    data, r = None, None
    try:
        if cache and time.time() - os.path.getmtime(cache) < 3600:
            data = json.load(open(cache, encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    if data is None:
        if not os.path.isfile(PICSIO_GET):          # no Python started for a tool that isn't there, again and again
            return [], NO_PICSIO
        try:
            r = subprocess.run([PY, "-I", "-X", "utf8", PICSIO_GET, "--list", PICS_BROLL], capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=300)
            data = json.loads(next(l for l in reversed(r.stdout.splitlines()) if l.startswith("{")))
        except Exception as e:
            why = ((r.stderr or r.stdout or "").strip().splitlines() or [""])[-1] if r else ""
            return [], "not reachable: " + (why or e.__class__.__name__)[:160]
        if cache:
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            json.dump(data, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
    rows, seen = [], set()
    for a in data.get("assets") or []:              # newest first (picsio_get.py --list)
        where = " ".join(_pics_words(c) for c in a.get("collections") or [])
        text = " ".join([a.get("name") or "", a.get("title") or "", " ".join(a.get("keywords") or []), where])
        if not a.get("id") or not a.get("storage_id") or PICS_SKIP.search(text + " " + " ".join(a.get("collections") or [])):
            continue
        twin = ((a.get("name") or "").strip().lower(), a.get("size"))   # the same file uploaded twice: keep the newest
        if twin in seen:
            continue
        seen.add(twin)
        rows.append({"src": "pics", "pid": a["id"], "ref": "PICS:" + a["id"], "path": "", "name": (a.get("name") or "").strip(),
                     "keywords": text, "action": " ".join([a.get("name") or "", a.get("description") or ""]).strip()[:200],
                     "people": text.lower(), "group": "PRODUCT" if re.search(r"body ?wash|product|bottle|packshot", text, re.I) else "",
                     "source": "pics.io", "quality": "", "dur": a.get("duration") or "", "uploaded": a.get("uploaded") or "",
                     "size": a.get("size"), "storage": a["storage_id"], "preview": a.get("preview") or ""})
    newest = max((x["uploaded"] for x in rows), default="-")
    return rows, f"{len(rows)} B-ROLL clips, newest upload {newest}"


def recent_avoid():
    """IDs and file names used in the last broll.recent_skip_jobs jobs (broll_recent.py's AVOID line), junk left out;
    also the Pics.io asset ids (PICS:<id>) and the whole line, lower case, to find Pics.io clips by name."""
    n = "5"
    try:
        sys.path.insert(0, HERE)
        from brain_settings import S
        n = str(int(S("broll.recent_skip_jobs", 5)))
    except Exception:
        pass
    try:
        r = subprocess.run([PY, "-I", "-X", "utf8", os.path.join(HERE, "broll_recent.py"), n], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=300)
        line = next((l for l in r.stdout.splitlines() if l.startswith("AVOID")), "")
    except Exception:
        line = ""
    ids = set(re.findall(r"\b[A-Z]\d{4}(?:-\d)?\b", line))
    names = {n.strip().lower() for n in re.findall(r"[\w\- ]+\.(?:mov|mp4)", line, re.I)}
    return ids, names, set(re.findall(r"PICS:([0-9a-f]{24})", line)), line.lower()


def used_in_job(job):
    ids, names, pics = set(), set(), set()
    for fn in (os.path.join(job, "job.json"), os.path.join(job, "_edit", "plan.json")):
        try:
            t = open(fn, encoding="utf-8").read()
        except Exception:
            continue
        ids |= set(re.findall(r"_([A-Z]\d{4}(?:-\d)?)\.\w+", t))
        names |= {os.path.basename(x).lower() for x in re.findall(r"[^\"\\/]+\.(?:mov|mp4)", t, re.I)}
    try:                                     # Pics.io clips this job downloaded (tools\picsio_get.py into the job)
        pics = {x["id"] for x in json.load(open(os.path.join(job, "_edit", "picsio.json"), encoding="utf-8"))}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return ids, names, pics


def job_people(job):
    name = os.path.basename(job.rstrip("\\/")).lower()
    try:
        name += " " + json.load(open(os.path.join(job, "job.json"), encoding="utf-8")).get("name", "").lower()
    except Exception:
        pass
    try:
        name += " " + open(os.path.join(job, "_analysis", "BRIEF.md"), encoding="utf-8").readline().lower()
    except Exception:
        pass
    toks = set(re.split(r"[^a-z]+", name))
    return {p for p in PEOPLE if p in toks}


def banned():
    """File names reviewers rejected (STANDARDS\\library: blocklist.json "files" and rejected.json "lib", from the lead's kit
    2026-11-26; R-BROLL-04): never suggested, from any source."""
    d, out, bad = os.path.join(os.path.dirname(HERE), "STANDARDS", "library"), set(), []
    try:
        out |= {os.path.basename(f).lower() for f in json.load(open(os.path.join(d, "blocklist.json"), encoding="utf-8")).get("files") or []}
    except (OSError, ValueError, AttributeError) as e:
        bad.append("blocklist.json " + ("missing" if isinstance(e, FileNotFoundError) else f"unreadable ({e.__class__.__name__})"))
    try:
        out |= {os.path.basename(x["lib"]).lower() for x in json.load(open(os.path.join(d, "rejected.json"), encoding="utf-8")) if x.get("lib")}
    except (OSError, ValueError, TypeError, KeyError) as e:
        bad.append("rejected.json " + ("missing" if isinstance(e, FileNotFoundError) else f"unreadable ({e.__class__.__name__})"))
    # friends' bug report, 2026-12-01: a kit without these lists offered rejected clips again, silently
    BAN_NOTE["note"] = f"the reviewers' banned-clip lists aren't read ({', '.join(bad)} in {d}), so clips they rejected can come back" if bad else None
    if bad and not BAN_NOTE["said"]:
        BAN_NOTE["said"] = True
        print("note: " + BAN_NOTE["note"], file=sys.stderr)
    return out


def rank(lines, rows, job, k=3, show_ai=False, main="picsio"):
    """main: the Setup's main source, picsio | folder; the other one keeps at least a third of each line's slots."""
    ban = banned()
    avoid_ids, avoid_names, avoid_pics, avoid_text = recent_avoid()
    used_ids, used_names, used_pics = used_in_job(job) if job else (set(), set(), set())
    used_text = " | ".join(sorted(used_names))
    pics_dir = os.path.join(job, "B-roll", "pics") if job else r"<job>\B-roll\pics"   # Pics.io clips go into the job (PHAT BOI)
    people = job_people(job) if job else set()
    lib = []
    for r in rows:
        if (r.get("quality") or "").lower() in ("poor", "bad", "reject"):
            continue
        path = r.get("path") or ""
        if "CREATOR RAW" in path.upper():   # other creators' talking-head takes are not B-roll
            continue
        if os.path.basename(path).lower() in ban or str(r.get("name") or "").lower() in ban:
            continue
        if r.get("src") == "pics":          # R-BROLL-03: by asset id (the jobs' _edit\picsio.json), or by name when placed as is
            nm = r["name"].lower()
            if r["pid"] in avoid_pics or r["pid"] in used_pics or len(nm) >= 6 and (nm in avoid_text or nm in used_text):
                continue
            cid = r["pid"]
        else:
            m = ID_RX.search(path)
            cid = m.group(1) if m else ""
            base = os.path.basename(path).lower()
            if cid and (cid in avoid_ids or cid in used_ids) or base in avoid_names or base in used_names:
                continue
        strong = widen(words(" ".join(r.get(f, "") for f in ("keywords", "beats", "good_ad_lines"))))
        weak = widen(words(" ".join(r.get(f, "") for f in ("action", "objects", "setting", "people", "emotion")))) - strong
        ai = "ai" in (r.get("source") or "").lower()
        lib.append((r, cid, strong, weak, ai))
    out = []
    manly_at = next((i for i, (_, l) in enumerate(lines) if re.search(r"\bmanly\b", l, re.I)), None)
    for idx, (label, line) in enumerate(lines):
        lw = widen(words(line))
        if not lw:
            continue
        prod = bool(PRODUCT_LINE.search(line))
        solution_side = manly_at is not None and idx >= manly_at and not label.lower().startswith("hook")
        sciencey = bool(re.search(r"stud(y|ies)|bacteria|chemical|hormone|estrogen|testosterone|label|ingredient|research|doctor", line, re.I))
        scored = []
        for r, cid, strong, weak, ai in lib:
            if ai and not show_ai:
                continue
            hs, hw = (lw & strong) - PEOPLE_WORDS, (lw & weak) - PEOPLE_WORDS
            sc = 2 * len(hs) + len(hw)
            if sc < 2:                       # a real content match first (one strong keyword will do); people words only lift
                continue
            ppl = (r.get("people") or "").lower()
            said = lw & PEOPLE_WORDS
            if said and any(w in ppl for w in said):
                sc += 1
            if people and any(any(x in ppl for x in PEOPLE[p]) for p in people):
                sc += 1
            path_u = (r.get("path") or "").upper().replace("\\", "/")
            beats = (r.get("beats") or "").lower()
            is_product = r.get("group") == "PRODUCT" or "manly" in strong or "MANLY PRODUCT" in path_u or "/SOLUTION/PRODUCT" in path_u
            competitor = "BRAND X" in path_u
            problem = "/PROBLEM/" in path_u or ("problem" in beats and "solution" not in beats)
            if prod:                         # R-BROLL-04: the named thing exactly; never a competitor's product on our line
                if competitor or not is_product:
                    continue
                sc += 2
            if solution_side and (problem or competitor):
                sc -= 3                      # problem shots only on problem lines
            elif not solution_side and is_product and not prod:
                sc -= 2                      # story first: product shots wait for Manly
            if (r.get("source") or "") == "graphic" and not sciencey:
                sc -= 2
            try:
                if float(r.get("dur") or 0) > 120:
                    sc -= 1                  # long vlogs are hard to cut a clean insert from
            except ValueError:
                pass
            if (r.get("quality") or "").lower() == "good":
                sc += 0.5
            if ai:
                sc -= 3
            scored.append((sc, r, cid, sorted(hs | hw), ai))
        scored = [q for q in scored if q[0] >= 2]
        pics = sorted((q for q in scored if q[1].get("src") == "pics"), key=lambda q: (q[1].get("uploaded") or "", q[0]), reverse=True)
        rest = sorted((q for q in scored if q[1].get("src") != "pics"), key=lambda q: -q[0])
        first, second = (rest, pics) if main == "folder" else (pics, rest)   # Pics.io: the newest upload that fits first
        n2 = min(len(second), max(k // 3, k - len(first)))                    # the fallback keeps at least a third of the slots
        clips = []
        for sc, r, cid, hits, ai in first[:k - n2] + second[:n2]:
            c = {"id": cid or r.get("id"), "path": r.get("ref") or "LIB:" + (r.get("path") or ""), "dur": r.get("dur"), "source": r.get("source"),
                 "quality": r.get("quality"), "action": r.get("action"), "matched": hits, "ai": ai, "score": round(sc, 1)}
            if r.get("src") == "pics":
                c.update(name=r["name"], uploaded=r["uploaded"], size=r.get("size"), storage=r["storage"],
                         get=f'tools\\picsio_get.py {cid} "{pics_dir}"')
            clips.append(c)
        out.append({"label": label, "line": line, "product_line": prod, "clips": clips})
    return out, len(avoid_ids) + len(avoid_names) + len(avoid_pics), len(used_ids) + len(used_names) + len(used_pics), people


def main():
    args = sys.argv[1:]
    k, out_md, show_ai, given, src = 3, None, False, [], None
    while "--k" in args:
        i = args.index("--k"); k = int(args[i + 1]); del args[i:i + 2]
    while "--source" in args:
        i = args.index("--source"); src = args[i + 1]; del args[i:i + 2]
    while "--out" in args:
        i = args.index("--out"); out_md = args[i + 1]; del args[i:i + 2]
    while "--line" in args:
        i = args.index("--line"); given.append(("", args[i + 1])); del args[i:i + 2]
    if "--all" in args:
        args.remove("--all"); show_ai = True
    job = os.path.abspath(args[0]).rstrip("\\/") if args else None
    if not job and not given:
        print(__doc__); sys.exit(2)
    lines = given
    if not lines:
        sys.path.insert(0, HERE)
        import prep_job
        lines = prep_job.script_lines(job)
        if not lines:
            sys.exit(f"no script lines in {os.path.join(job, '_analysis', 'BRIEF.md')}: pass --line \"...\"")
    if src not in ("picsio", "folder"):      # peeak.'s Setup: B-roll mainly from (peeak.'s API first, engine.json if it's off)
        try:
            sys.path.insert(0, HERE)
            from job_limits import limits
            src = limits()["broll_source"]
        except Exception:
            src = "picsio"
    prows, pstat = picsio_rows(job)
    frows, fstat = folder_rows()
    print(f"picsio: {pstat}")
    if not prows and not frows:
        sys.exit(f"no B-roll source reachable: Pics.io {pstat}; media folders {fstat}")
    res, n_recent, n_used, people = rank(lines, prows + frows, job, k, show_ai, src)
    main_src, other = ("the media folders", "Pics.io") if src == "folder" else ("Pics.io (newest upload first)", "the media folders")
    md = [f"# B-roll suggestions: {os.path.basename(job) if job else 'lines'}", "",
          f"Main source (peeak. Setup, B-roll mainly from): {main_src}; the fallback: {other}. Pics.io: {pstat}. Media folders: {fstat}.",
          f"Left out: {n_recent} clips from the last jobs (broll_recent.py), {n_used} already in this job, "
          f"clips rated poor{'' if show_ai else ', and AI-made clips (L5 CO-AI; --all lists them last)'}. People lifted: {', '.join(sorted(people)) or 'none'}.",
          "Suggestions only: the brief, the concept and R-BROLL-04 (the named thing exactly, the right person and story side) decide; "
          "a main-source clip whenever one fits, the fallback only when none does."]
    md += [f"Note: {BAN_NOTE['note']}.", ""] if BAN_NOTE["note"] else [""]
    for x in res:
        md.append(f"## {('[' + x['label'] + '] ') if x['label'] else ''}{x['line']}")
        if not x["clips"]:
            md.append("- (no clip matches: stay on the creator, or search further: both sources, then AIR / Drive / Envato)")
        for c in x["clips"]:
            if c.get("get"):
                md.append(f"- Pics.io, uploaded {c['uploaded']} | {c['name']} | {c['id']} | matched: {', '.join(c['matched'])}")
                md.append(f"  get it: `{c['get']}`")
                continue
            md.append(f"- {c['id']}{' (AI)' if c['ai'] else ''} | {c['dur']} s | {c['source']}, {c['quality']} | {c['action']} | matched: {', '.join(c['matched'])}")
            md.append(f"  `{c['path']}`")
        md.append("")
    text = "\n".join(md) + "\n"
    if job or out_md:
        p = out_md or os.path.join(job, "_analysis", "prep", "BROLL_SUGGEST.md")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(text)
        json.dump(res, open(os.path.splitext(p)[0] + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"wrote {p} ({len(res)} lines, {sum(1 for x in res if x['clips'])} with candidates)")
    else:
        print(text)


if __name__ == "__main__":
    main()
