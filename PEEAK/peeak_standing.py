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
import json, os, re, threading, time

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


def _load():
    d = _read_or_keep(FILE)
    if not isinstance(d, dict):
        d = {"answers": [{"id": f"S{i + 1}", "when": w, "answer": a, "scope": "all", "value": None, "source": "your past answer",
                          "created": now(), "uses": 0} for i, (w, a) in enumerate(SEED)],
             "always_ask": list(ALWAYS_ASK), "answered": []}
        _save(d)
    d.setdefault("answers", []); d.setdefault("always_ask", list(ALWAYS_ASK)); d.setdefault("answered", [])
    return d


def _save(d):
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    tmp = f"{FILE}.{os.getpid()}.{os.urandom(4).hex()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)
    os.replace(tmp, FILE)


def view():
    with _LOCK:
        return _load()


def _clean(s, n=400):
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]


def _scope(scope, value):
    scope = scope if scope in ("all", "strategist", "job") else "all"
    value = _clean(value, 60) or None
    if scope != "all" and not value:
        raise ValueError("say which strategist or job")
    if scope == "job":
        value = value.upper()
        if not re.match(r"^(CR|C)-\d+$", value):
            raise ValueError("a job code like CR-111")
    return scope, value


def add(when, answer, scope="all", value=None, source="you"):
    when, answer = _clean(when), _clean(answer, 600)
    if not when or not answer:
        return {"ok": False, "error": "both the situation and the answer are needed"}
    try:
        scope, value = _scope(scope, value)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    with _LOCK:
        d = _load()
        n = max([int(a["id"][1:]) for a in d["answers"] if re.match(r"^S\d+$", a.get("id") or "")] or [0]) + 1
        a = {"id": f"S{n}", "when": when, "answer": answer, "scope": scope, "value": value, "source": source, "created": now(), "uses": 0}
        d["answers"].append(a)
        _save(d)
    return {"ok": True, "answer": a}


def update(aid, **kw):
    with _LOCK:
        d = _load()
        a = next((x for x in d["answers"] if x.get("id") == aid), None)
        if not a:
            return {"ok": False, "error": "no such standing answer"}
        if "when" in kw:
            a["when"] = _clean(kw["when"]) or a["when"]
        if "answer" in kw:
            a["answer"] = _clean(kw["answer"], 600) or a["answer"]
        if "scope" in kw:
            try:
                a["scope"], a["value"] = _scope(kw.get("scope"), kw.get("value"))
            except ValueError as e:
                return {"ok": False, "error": str(e)}
        a["edited"] = now()
        _save(d)
        return {"ok": True, "answer": a}


def delete(aid):
    with _LOCK:
        d = _load()
        n = len(d["answers"])
        d["answers"] = [x for x in d["answers"] if x.get("id") != aid]
        _save(d)
        return {"ok": len(d["answers"]) < n}


def set_always(items):
    items = [_clean(i, 120) for i in (items or []) if _clean(i, 120)][:30]
    with _LOCK:
        d = _load()
        d["always_ask"] = items
        _save(d)
        return {"ok": True, "always_ask": items}


def strategist_of(title):
    """The strategist from a Notion job name: its last "_" part (…_the editor_a strategist -> a strategist)."""
    parts = [p.strip() for p in str(title or "").split("_") if p.strip()]
    return parts[-1] if len(parts) > 2 else None


def applies(code=None, title=None):
    st = (strategist_of(title) or "").lower()
    out = []
    for a in view()["answers"]:
        if a["scope"] == "all" or (a["scope"] == "job" and code and a["value"] == str(code).upper()) or \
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
    with _LOCK:
        d = _load()
        norm = lambda s: re.sub(r"[^a-z0-9 ]+", "", s.lower()).strip()
        same = sum(1 for x in d["answered"] if norm(x.get("a") or "") == norm(a))
        d["answered"] = (d["answered"] + [{"q": q, "a": a, "code": code, "at": now()}])[-200:]
        have = any(norm(x["answer"]) == norm(a) for x in d["answers"])
        _save(d)
    return {"ok": True, "saved": saved, "suggest": bool(not saved and not have and same >= 1)}


def used(ids):
    """Count uses when a worker's decisions cite standing answers."""
    ids = set(ids or [])
    if not ids:
        return
    with _LOCK:
        d = _load()
        for a in d["answers"]:
            if a["id"] in ids:
                a["uses"] = int(a.get("uses") or 0) + 1
                a["last_used"] = now()
        _save(d)
