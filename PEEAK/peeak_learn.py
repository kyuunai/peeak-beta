r"""peeak. learns from every revision (user, 2026-11-23: "I want Peak to self-learn ... every time a revision is being done
or being sent ... I chose a very bad B-roll ... did not time the B-roll properly").

After a revision round is fixed, learn() hands a small worker the job, its strategist and what the round fixed; the worker
turns each note into a general lesson ("B-roll must show the action word, not the topic"), with a kind (broll, timing,
captions, hook, audio, cut, look, emoji, framing, other) and the evidence (the note it came from). A lesson that says the
same as one already kept counts up instead of adding a copy, so the lessons that keep coming back rise to the top.

Every build and revision prompt then gets lessons_file(<strategist>): the lessons for everyone plus that strategist's own,
most repeated first, so the editor and the strategist agent don't make the same mistake twice.

Kept in %APPDATA%\peeak\lessons.json (this PC's, like the standing answers); Setup ▸ What peeak. learned lists them and
deletes a wrong one. Nothing is learned while peeak. is paused (the engine doesn't run rounds then).
"""
import contextlib, hashlib, json, os, re, threading, time

HOME = os.path.expanduser("~")
HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(os.environ.get("APPDATA") or HOME, "peeak", "lessons.json")
BRIEFS = os.path.join(HERE, "cache", "briefs")
CATS = ("broll", "timing", "captions", "hook", "audio", "cut", "look", "emoji", "framing", "other")
CAT_NAMES = {"broll": "B-roll choice", "timing": "Timing", "captions": "Captions", "hook": "Hooks", "audio": "Audio",
             "cut": "Cuts and pauses", "look": "Look and colour", "emoji": "Emoji and graphics", "framing": "Framing (4:5)", "other": "Other"}
MAX_IN_PROMPT = 40
_LOCK = globals().get("_LOCK", threading.Lock())
_FLOCK = globals().get("_FLOCK", threading.Lock())

def _replace(tmp, dst, tries=40):
    """os.replace that waits out Windows' "Access is denied" while another thread or program has dst open for a moment
    (stress test 2026-11-24: 60 writers at once lost 14 lesson saves), about 2 s at most, then raises."""
    for k in range(tries):
        try:
            os.replace(tmp, dst)
            return
        except PermissionError:
            if k == tries - 1:
                raise
            time.sleep(0.05)



def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _read_or_keep(p):
    """The JSON in p, or None when there's no file. A read that fails (a backup or antivirus holding it for a moment) is
    tried again for a second; a file that still won't read is copied aside as <file>.broken-<time> before anything is
    saved over it (stress-test review 2026-11-25: one failed read wiped the whole store)."""
    import shutil as _sh
    for _ in range(20):
        try:
            with open(p, encoding="utf-8-sig") as f:
                return json.load(f)
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            time.sleep(0.05)
    try:
        _sh.copyfile(p, p + time.strftime(".broken-%Y%m%d-%H%M%S"))
    except OSError:
        pass
    return None


def load():
    """For showing and for prompts: a file that can't be read gives no lessons (a change goes through _edit, never this)."""
    d = _read_or_keep(STORE)
    if isinstance(d, dict):
        d.setdefault("lessons", [])
        d.setdefault("learned", {})
        return d
    return {"lessons": [], "learned": {}}


@contextlib.contextmanager
def _edit():
    """Read-change-save of the lessons: a strict read (busy = peeak_store.Busy, nothing saved; broken = the .bak), never
    the empty list a failed read gives load() saved over the real file (review 2026-12-04)."""
    import peeak_store
    with _LOCK, peeak_store.edit(STORE, {"lessons": [], "learned": {}}) as d:
        d.setdefault("lessons", [])
        d.setdefault("learned", {})
        yield d


def save(d):
    os.makedirs(os.path.dirname(STORE), exist_ok=True)
    tmp = f"{STORE}.{os.getpid()}.{os.urandom(4).hex()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    _replace(tmp, STORE)


def _norm(t):
    return re.sub(r"[^a-z0-9 ]+", "", " ".join(str(t or "").lower().split()))


def _lid(text):
    return hashlib.sha1(_norm(text).encode("utf-8")).hexdigest()[:8]


def lessons():
    """Every kept lesson, most repeated first."""
    return sorted(load()["lessons"], key=lambda l: (-(l.get("count") or 1), str(l.get("last") or "")))


def add(new, job=None, strategist=None):
    """Keep the worker's lessons: [{lesson, category, evidence, strategist_only, same_as}]. A lesson with same_as (an id
    already kept) or the same words counts up instead of adding a copy. Returns how many were new."""
    added = 0
    with _edit() as d:
        by_id = {l["id"]: l for l in d["lessons"]}
        by_norm = {_norm(l.get("lesson")): l for l in d["lessons"]}
        for n in new or []:
            if not isinstance(n, dict):
                continue
            text = " ".join(str(n.get("lesson") or "").split())[:300]
            if len(text) < 8:
                continue
            cat = n.get("category") if n.get("category") in CATS else "other"
            hit = by_id.get(str(n.get("same_as") or "")) or by_norm.get(_norm(text))
            ev = " ".join(str(n.get("evidence") or "").split())[:300]
            if hit:
                hit["count"] = (hit.get("count") or 1) + 1
                hit["last"] = now()
                if job and job not in (hit.get("jobs") or []):
                    hit.setdefault("jobs", []).append(job)
                if ev:
                    hit["evidence"] = ev
                continue
            l = {"id": _lid(text), "lesson": text, "category": cat, "evidence": ev, "job": job, "jobs": [job] if job else [],
                 "strategist": strategist if n.get("strategist_only") and strategist else None, "count": 1, "at": now(), "last": now()}
            d["lessons"].append(l)
            by_id[l["id"]], by_norm[_norm(text)] = l, l
            added += 1
    write_all()
    return added


def write_all():
    """Keep the files the BETA-01 brain reads current (PR-REVISION-04 step 2, editor.md, strategist.md, 2026-11-23): after every
    change, PEEAK/cache/briefs/lessons_everyone.md (the general lessons) and lessons_<strategist>.md for every strategist that
    has lessons of its own or already has a file. <strategist> = the last "_" part of the full Notion name with anything
    that isn't a letter or digit made "_" (a strategist -> lessons_a strategist.md). No lessons at all: the files are removed."""
    ls = load()["lessons"]
    try:
        have = [f for f in os.listdir(BRIEFS) if f.startswith("lessons_") and f.endswith(".md")]
    except OSError:
        have = []
    if not ls:
        for f in have:
            try:
                os.remove(os.path.join(BRIEFS, f))
            except OSError:
                pass
        return []
    whos = {None} | {l["strategist"] for l in ls if l.get("strategist")}
    slugs = {_slug(w) for w in whos}
    whos |= {f[len("lessons_"):-3] for f in have if f[len("lessons_"):-3] not in slugs}
    return [lessons_file(w) for w in sorted(whos, key=lambda w: w or "")]


def delete(lid):
    import peeak_store
    try:
        with _edit() as d:
            n = len(d["lessons"])
            d["lessons"] = [l for l in d["lessons"] if l.get("id") != lid]
            gone = n != len(d["lessons"])
    except peeak_store.Busy:              # the file stayed locked: nothing deleted, nothing saved
        return False
    write_all()
    return gone


def view():
    """For Setup ▸ What peeak. learned: the lessons grouped by kind, plus the last time it learned."""
    ls, d = lessons(), load()
    last = max((v for v in d["learned"].values() if isinstance(v, str)), default=None)
    return {"lessons": ls, "cats": CAT_NAMES, "last": last, "count": len(ls)}


def _slug(t):
    return re.sub(r"[^A-Za-z0-9]+", "_", str(t or "everyone")).strip("_")[:40] or "everyone"


def lessons_file(who=None):
    """Write the lessons a build or revision should read (everyone's + this strategist's own, most repeated first) to
    cache\\briefs\\lessons_<who>.md and return its path, or "" when nothing has been learned yet."""
    ls = [l for l in load()["lessons"] if not l.get("strategist") or (who and l.get("strategist") == who)]
    if not ls:
        return ""
    ls.sort(key=lambda l: (-(l.get("count") or 1), str(l.get("last") or "")))
    ls = ls[:MAX_IN_PROMPT]
    lines = ["# What peeak. learned from past revisions", "",
             "Each line is a mistake a strategist had to point out before. Check the edit against every one; the number is how",
             "many times it came up.", ""]
    for cat in CATS:
        mine = [l for l in ls if l.get("category") == cat]
        if not mine:
            continue
        lines.append(f"## {CAT_NAMES[cat]}")
        for l in mine:
            lines.append(f"- {l['lesson']}" + (f"  (x{l['count']})" if (l.get("count") or 1) > 1 else "")
                         + (f"  [{l['strategist']} only]" if l.get("strategist") else ""))
        lines.append("")
    os.makedirs(BRIEFS, exist_ok=True)
    p = os.path.join(BRIEFS, f"lessons_{_slug(who)}.md")
    with _FLOCK:                              # one writer per file at a time; readers never see half a file
        tmp = p + f".{threading.get_ident()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        _replace(tmp, p)
    return p


LEARN_PROMPT = """You are peeak.'s learner (no chat, no user to ask). A strategist sent revision notes on a video peeak. built, and
the round that fixed them just finished. Turn what went wrong into short, general lessons for the next builds.

Job: {code} · Notion name: {title} · strategist: {strategist}
What was fixed: {result}
(A revision round's result, or for a build \"strategist_reviews\": the strategist's review files inside the build,
where the editor was sent back before the user saw it: read them.)

You may read more about the notes: python -X utf8 tools\\strategist_notes.py profile --job {code} (this job's Frame.io notes),
and the job's round notes. Read only; change nothing.

Lessons already kept (id: lesson):
{known}

Rules:
- One lesson per real mistake: what to do next time, in one plain sentence (e.g. "B-roll lands on the action word at its
  peak, not on the topic word"). No job names, timestamps or file names in the lesson.
- category: one of broll, timing, captions, hook, audio, cut, look, emoji, framing, other.
- evidence: the note it came from, short.
- same_as: the id of a kept lesson that says the same thing (then it counts up), else null.
- strategist_only: true only when it is clearly this strategist's own taste, not a general rule.
- Skip notes that were a change of mind or new material (a new script line, a product swap): those aren't mistakes.
- Nothing worth learning: an empty list.

End with exactly one line:
LESSONS_RESULT {{"lessons": [{{"lesson": "...", "category": "...", "evidence": "...", "same_as": null, "strategist_only": false}}]}}
"""


def _known_text():
    ls = load()["lessons"]
    if not ls:
        return "(none yet)"
    return "\n".join(f"{l['id']}: {l['lesson']}" for l in ls[:120])


def parse(txt):
    """The worker's LESSONS_RESULT list, or None when the line is missing or broken."""
    i = (txt or "").rfind("LESSONS_RESULT")
    if i < 0 or "{" not in txt[i:]:
        return None
    try:
        out, _ = json.JSONDecoder().raw_decode(txt[txt.index("{", i):])
    except ValueError:
        return None
    ls = out.get("lessons") if isinstance(out, dict) else None
    return ls if isinstance(ls, list) else None


def learn(key, code, title, strategist, result, run=None):
    """Learn from one finished revision round (once per round key). run = peeak_worker.run (a stub in tests).
    Returns {"ok", "added", "seen"}."""
    d = load()
    if key in d["learned"]:
        return {"ok": True, "added": 0, "seen": True}
    if run is None:
        import peeak_worker
        run = peeak_worker.run
    res_txt = json.dumps(result or {}, ensure_ascii=False)[:4000]
    prompt = LEARN_PROMPT.format(code=code, title=title or code, strategist=strategist or "unknown", result=res_txt, known=_known_text())
    res = run(prompt, what="learn", job=code, model="sonnet", timeout=900,
              tools=["Read", "Glob", "Grep", "Bash(python:*)"])
    ls = parse((res or {}).get("text") or "")
    if ls is None:
        return {"ok": False, "added": 0, "error": (res or {}).get("error") or "no LESSONS_RESULT line"}
    added = add(ls, job=code, strategist=strategist)
    with _edit() as d:
        d["learned"][key] = now()
    return {"ok": True, "added": added, "seen": False}


def learn_async(key, code, title, strategist, result, done=None):
    """learn() on its own thread, so the round's hand-over never waits for it; done(res) is called when it ends."""
    def go():
        try:
            r = learn(key, code, title, strategist, result)
        except Exception as e:
            r = {"ok": False, "added": 0, "error": f"{e.__class__.__name__}: {e}"}
        if done:
            try:
                done(r)
            except Exception:
                pass
    t = threading.Thread(target=go, name=f"learn-{code}", daemon=True)
    t.start()
    return t
