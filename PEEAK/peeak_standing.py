r"""Standing answers (roadmap item 1; the user, 2026-11-23: "Yes, build it").

The user's standing decisions, so background work (and the tabs) stop asking the same kinds of questions. Each answer
has a scope: everywhere (the default), one strategist, or one job. Topics on the always-ask list are never answered
for the user. When the user answers a "needs you" question, they can tick "Always answer this way"; answering the same
way twice makes peeak. offer it.

%APPDATA%\peeak\standing.json:
  {"answers": [{"id", "when", "answer", "scope": "all"|"strategist"|"job", "value", "source", "created", "uses"}],
   "always_ask": ["..."], "answered": [{"q", "a", "code", "at"}]}
Workers get the answers that apply to their job in their prompt (prompt_text) and cite "standing answer S<n>" in
"Decided for you".
"""
import contextlib, os, re, threading, time

FILE = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak", "standing.json")
_LOCK = globals().get("_LOCK") or threading.Lock()
ALWAYS_ASK = ["Compliance exceptions (claims, medical, legal)", "Money and AI credits", "Posting to Frame.io",
              "Anything in Notion", "Deleting anything"]
SEED = [   # the user's own past answers (approved as the starting list, 2026-11-23)
    ("No real clip fits a line", "Use the nearest real clip; if none fits, keep the talking head (no insert)."),
    ("A clip the line needs isn't in the library", "Download free stock (Pexels, Pixabay, Mixkit) into the job; never AI, never paid."),
    ("A real photo or an AI image", "Keep the real photo."),
    ("Brand items that are in the kit show on screen", "That's fine: keep them."),
    ("An emoji is missing from the library", "Download it, no asking."),
    ("Something the job needs has to be downloaded (a picture, a file)", "Download it directly into the job's folder."),
]


BUSY = {"ok": False, "error": "the standing answers file is busy (another program has it open): try again"}


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _seed():
    return {"answers": [{"id": f"S{i + 1}", "when": w, "answer": a, "scope": "all", "value": None, "source": "your past answer",
                         "created": now(), "uses": 0} for i, (w, a) in enumerate(SEED)],
            "always_ask": list(ALWAYS_ASK), "answered": []}


def _fill(d):
    d.setdefault("answers", []); d.setdefault("always_ask", list(ALWAYS_ASK)); d.setdefault("answered", [])
    return d


@contextlib.contextmanager
def _edit():
    """Read-change-save: a strict read (no file = the starting list; busy = peeak_store.Busy and nothing is saved; broken =
    kept aside and the .bak used), never a failed read's starting list saved over the user's answers (review 2026-12-04)."""
    import peeak_store
    with _LOCK, peeak_store.edit(FILE, _seed()) as d:
        yield _fill(d)


def _load():
    """For showing: the file, or (no file yet, or a broken one) the starting list saved through _edit; a file that stays
    busy shows the starting list and is left as it is."""
    import peeak_store
    d = peeak_store.read(FILE, None)
    if isinstance(d, dict):
        return _fill(d)
    try:
        with _edit() as d:
            return d
    except peeak_store.Busy:
        return _fill(_seed())


def view():
    return _load()


def _clean(s, n=400):
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]


def _scope(scope, value):
    scope = scope if scope in ("all", "strategist", "job") else "all"
    value = _clean(value, 60) or None
    if scope != "all" and not value:
        raise ValueError("say which strategist or job")
    if scope == "job":
        value = job_value(value)
        if not value:
            raise ValueError("a job code like CR-111, or with its batch: Batch 44_CR-111")
    return scope, value


JOB_RX = re.compile(r"^\s*(?:(batch\s*\d+|[a-z]{3}\d{2})\s*[_|\s]\s*)?((?:CR|C)-\d+)\s*$", re.I)


def job_value(value):
    """A job scope's value with its batch (2026-12-04: "CR-036" alone was Batch 44's AND Batch 48's job): "Batch 44_CR-036",
    "Oct26_C-54", from "Batch 44_CR-036", "batch 44 cr-036", "batch44|CR-036" or a Notion name; a bare code ("CR-036") stays
    as it is (an answer saved before batches were kept, or a job with no batch: it counts for every batch of the code).
    None when it isn't a job."""
    import peeak_key as K
    v = str(value or "").strip()
    m = JOB_RX.match(v)
    if m:
        b, c = m.group(1), m.group(2).upper()
    elif K.code(v):
        b, c = K.batch(v), K.code(v)
    else:
        return None
    if not b:
        return c
    b = re.sub(r"\s+", "", b).lower()
    nice = f"Batch {b[5:]}" if b.startswith("batch") else b[:1].upper() + b[1:]
    return f"{nice}_{c}"


def add(when, answer, scope="all", value=None, source="you"):
    when, answer = _clean(when), _clean(answer, 600)
    if not when or not answer:
        return {"ok": False, "error": "both the situation and the answer are needed"}
    try:
        scope, value = _scope(scope, value)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    import peeak_store
    try:
        with _edit() as d:
            n = max([int(a["id"][1:]) for a in d["answers"] if re.match(r"^S\d+$", a.get("id") or "")] or [0]) + 1
            a = {"id": f"S{n}", "when": when, "answer": answer, "scope": scope, "value": value, "source": source, "created": now(), "uses": 0}
            d["answers"].append(a)
    except peeak_store.Busy:
        return dict(BUSY)
    return {"ok": True, "answer": a}


def update(aid, **kw):
    import peeak_store
    if "scope" in kw:                      # checked first: a wrong scope changes nothing
        try:
            sc = _scope(kw.get("scope"), kw.get("value"))
        except ValueError as e:
            return {"ok": False, "error": str(e)}
    try:
        with _edit() as d:
            a = next((x for x in d["answers"] if x.get("id") == aid), None)
            if not a:
                return {"ok": False, "error": "no such standing answer"}
            if "when" in kw:
                a["when"] = _clean(kw["when"]) or a["when"]
            if "answer" in kw:
                a["answer"] = _clean(kw["answer"], 600) or a["answer"]
            if "scope" in kw:
                a["scope"], a["value"] = sc
            a["edited"] = now()
            return {"ok": True, "answer": a}
    except peeak_store.Busy:
        return dict(BUSY)


def delete(aid):
    import peeak_store
    try:
        with _edit() as d:
            n = len(d["answers"])
            d["answers"] = [x for x in d["answers"] if x.get("id") != aid]
            return {"ok": len(d["answers"]) < n}
    except peeak_store.Busy:
        return dict(BUSY)


def set_always(items):
    items = [_clean(i, 120) for i in (items or []) if _clean(i, 120)][:30]
    import peeak_store
    try:
        with _edit() as d:
            d["always_ask"] = items
            return {"ok": True, "always_ask": items}
    except peeak_store.Busy:
        return dict(BUSY)


def strategist_of(title):
    """The strategist from a Notion job name: its last "_" part (…_the editor_a strategist -> a strategist)."""
    parts = [p.strip() for p in str(title or "").split("_") if p.strip()]
    return parts[-1] if len(parts) > 2 else None


def _job_is(value, code, title):
    """A job scope's value is this job: the same code, and the same batch when both the value and the title name one."""
    import peeak_key as K
    return bool(code or title) and K.match(job_value(value) or "", title, code)


def applies(code=None, title=None):
    st = (strategist_of(title) or "").lower()
    out = []
    for a in view()["answers"]:
        if a["scope"] == "all" or (a["scope"] == "job" and _job_is(a["value"], code, title)) or \
                (a["scope"] == "strategist" and st and (a["value"] or "").lower() == st):
            out.append(a)
    return out


def prompt_text(code=None, title=None):
    """The lines a worker prompt carries: the standing answers for this job, and what always goes to the user."""
    d = view()
    ans = applies(code, title)
    lines = ["Standing answers (the user's own decisions, peeak. Standing answers tab): before you decide something or stop to "
             "ask, check these; when one fits, follow it and put \"standing answer <id>\" in that decision's \"from\"."]
    for a in ans:
        sc = "" if a["scope"] == "all" else f" [only {a['scope']} {a['value']}]"
        w = a["when"][:1].lower() + a["when"][1:]
        lines.append(f"  {a['id']}{sc}: when {w} -> {a['answer']}")
    if not ans:
        lines.append("  (none yet)")
    lines.append("Always ask the user, never decide (end with needs_you): " + "; ".join(d["always_ask"]) + ".")
    return "\n".join(lines)


def answered(question, answer, code=None, always=False, scope="all", value=None):
    """The user answered a "needs you" question. Kept (for "answered the same way twice"); with always, saved as a
    standing answer. Returns {"ok", "saved", "suggest"}."""
    q, a = _clean(question, 600), _clean(answer, 600)
    if not a:
        return {"ok": False, "error": "the answer is empty"}
    saved = None
    if always:
        r = add(q[:300] or "this kind of question", a, scope, value, source=f"your answer on {code}" if code else "your answer")
        if not r.get("ok"):
            return r
        saved = r["answer"]
    import peeak_store
    try:
        with _edit() as d:
            norm = lambda s: re.sub(r"[^a-z0-9 ]+", "", s.lower()).strip()
            same = sum(1 for x in d["answered"] if norm(x.get("a") or "") == norm(a))
            d["answered"] = (d["answered"] + [{"q": q, "a": a, "code": code, "at": now()}])[-200:]
            have = any(norm(x["answer"]) == norm(a) for x in d["answers"])
    except peeak_store.Busy:
        return dict(BUSY)
    return {"ok": True, "saved": saved, "suggest": bool(not saved and not have and same >= 1)}


def used(ids):
    """Count uses when a worker's decisions cite standing answers."""
    ids = set(ids or [])
    if not ids:
        return
    import peeak_store
    try:
        with _edit() as d:
            for a in d["answers"]:
                if a["id"] in ids:
                    a["uses"] = int(a.get("uses") or 0) + 1
                    a["last_used"] = now()
    except peeak_store.Busy:               # a use count isn't worth waiting for: skipped, the file left as it is
        pass
