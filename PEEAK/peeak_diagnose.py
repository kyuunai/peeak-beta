"""peeak.'s self-diagnosis (user, 2026-11-25: "make peeak. do a self diagnosis of itself and what it need to improve on").

collect() runs inside peeak. (GET /api/diagnose), so it reads peeak.'s real files: the engine record, the job memory, every
preview's notes, app.log, the debug reports and the Frame.io reads. It writes PEEAK/diagnosis/<stamp>/facts.json (the
evidence) and findings.json (what peeak. flags about itself, by its own rules below), and returns both. Read-only on
everything else: it changes no job, note, setting or record. No keys or tokens go into the files (Frame.io links are cut
at "?")."""
import collections, glob, json, os, re, statistics, time

HERE = os.path.dirname(os.path.abspath(__file__))
APPDATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak")
PREVIEWS = os.path.join(HERE, "previews")
OUT = os.path.join(HERE, "diagnosis")
CODE = re.compile(r"(?<![A-Za-z])((?:CR|C)-\d{2,5})(?!\d)")


def _load(p, d=None):
    try:
        with open(p, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return d


def _ts(s):
    try:
        return time.mktime(time.strptime(str(s)[:19], "%Y-%m-%d %H:%M:%S"))
    except Exception:
        return None


def _mins(xs):
    xs = [x for x in xs if x is not None and x >= 0]
    if not xs:
        return None
    return {"n": len(xs), "median_min": round(statistics.median(xs) / 60, 1), "max_min": round(max(xs) / 60, 1),
            "total_min": round(sum(xs) / 60, 1)}


def _log_facts(days=7):
    """app.log: starts, server-only starts, in-place reloads, pings (kinds, doubles), over the last `days` days."""
    since = time.time() - days * 86400
    starts, reloads, pings, other = [], 0, [], collections.Counter()
    try:
        lines = open(os.path.join(HERE, "app.log"), encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        lines = []
    for l in lines:
        t = _ts(l[:19])
        if t is None or t < since:
            continue
        body = l[20:].split("] ", 1)[-1]
        if body.startswith("start peeak."):
            starts.append(l[:19])
        elif "reloaded in place" in body:
            reloads += 1
        elif body.startswith("ping: "):
            pings.append((t, body[6:]))
        elif re.search(r"(?i)error|failed|traceback|can't|couldn't", body):
            other[body[:120]] += 1
    kinds = collections.Counter(re.sub(r"\s*[·:].*$", "", p) for _, p in pings)
    doubles = []                    # one finished round, two pings (the notifier's "Fix ready" and the engine's own)
    for i, (t, p) in enumerate(pings):
        c = CODE.search(p)
        for t2, p2 in pings[i + 1:i + 4]:
            if c and t2 - t <= 30 and CODE.search(p2) and CODE.search(p2).group(1) == c.group(1) and p2 != p:
                doubles.append([p[:90], p2[:90]])
                break
    per_day = collections.Counter(time.strftime("%Y-%m-%d", time.localtime(t)) for t, _ in pings)
    return {"days": days, "starts": starts, "reloads": reloads, "pings": len(pings), "ping_kinds": kinds.most_common(12),
            "pings_per_day": dict(sorted(per_day.items())), "double_pings": doubles[:12], "double_ping_count": len(doubles),
            "error_lines": other.most_common(10)}


def _notes_facts():
    """Every preview's notes: how they ended, how fast they got a first answer, which sit untouched."""
    by_status, untouched, cant, notq, asked, firsts = collections.Counter(), [], [], [], [], []
    now = time.time()
    for f in glob.glob(os.path.join(PREVIEWS, "*", "notes.json")):
        project = os.path.basename(os.path.dirname(f))
        for n in _load(f, []) or []:
            if not isinstance(n, dict):
                continue
            st, reply, text = n.get("status") or "?", str(n.get("reply") or ""), str(n.get("text") or "")
            src = "frameio" if text.startswith("[Frame.io auto-fix") else ("review" if text.startswith("[") else "user")
            by_status[(src, st)] += 1
            made, at = _ts(n.get("created")), _ts(n.get("status_at"))
            if st == "done" and made and at and at >= made:
                firsts.append(at - made)
            item = {"project": project, "id": n.get("id"), "status": st, "src": src, "created": n.get("created"),
                    "text": text.split("\n")[0][:140], "reply": reply[:160]}
            if st in ("open", "sent") and not reply.strip() and made and now - made > 86400:
                untouched.append(item)
            elif st == "open" and reply.startswith("peeak. couldn't finish"):
                cant.append(item)
            elif st == "open" and reply.strip() and "?" in reply:
                asked.append(item)
            elif st == "open" and reply.strip() and not (n.get("ai_tab") or reply.startswith("AI job:") or "OPTIMUM PRIDE" in reply):
                notq.append(item)                       # an AI job's note waits for the OPTIMUM PRIDE tab: that's owned
            if st == "working" and at and now - at > 3 * 3600:
                untouched.append(dict(item, why="working for over 3 h"))
    per_project = collections.Counter(r for r in (os.path.basename(os.path.dirname(f)) for f in glob.glob(os.path.join(PREVIEWS, "*", "notes.json"))))
    return {"by_status": {f"{a} {b}": c for (a, b), c in sorted(by_status.items())}, "projects_with_notes": len(per_project),
            "time_to_done": _mins(firsts), "untouched_over_a_day": untouched[:40], "untouched_count": len(untouched),
            "couldnt_finish": cant[:20], "open_with_question": asked[:30], "open_not_done_no_question": notq[:30],
            "open_not_done_count": len(notq)}


def _rounds_facts(st):
    out = {}
    for kind in ("revisions", "notes_rounds", "builds"):
        rows = list((st.get(kind) or {}).values())
        secs = [(_ts(r.get("ended")) or 0) - (r.get("started_t") or _ts(r.get("started")) or 0) for r in rows
                if r.get("ended") and (r.get("started_t") or r.get("started"))]
        out[kind] = {"count": len(rows), "states": dict(collections.Counter(r.get("state") for r in rows)),
                     "duration": _mins(secs),
                     "stopped": [{"code": r.get("code"), "step": str(r.get("step") or "")[:160], "ended": r.get("ended")}
                                 for r in rows if r.get("state") == "failed"][:10],
                     "closed_by_hand": [r.get("code") for r in rows if r.get("closed_by_hand")],
                     "unanswered": [{"code": r.get("code"), "ids": (r.get("result") or {}).get("unanswered")} for r in rows
                                    if (r.get("result") or {}).get("unanswered")]}
    out["notes_retries"] = st.get("notes_retries") or {}
    return out


def _memory_facts():
    feed = _load(os.path.join(APPDATA, "memory", "feed.json"), []) or []
    kinds = collections.Counter(e.get("kind") for e in feed)
    stops = [e for e in feed if re.search(r"(?i)stopped|didn't|failed|needs you|couldn't", str(e.get("text") or ""))]
    return {"feed_events": len(feed), "from": (feed[0].get("at") if feed else None), "to": (feed[-1].get("at") if feed else None),
            "kinds": dict(kinds), "stops": [{"at": e.get("at"), "code": e.get("code"), "text": str(e.get("text"))[:200]} for e in stops[-15:]],
            "jobs_remembered": len(glob.glob(os.path.join(APPDATA, "memory", "jobs", "*.json")))}


def _frameio_facts(st):
    reads = (_load(os.path.join(HERE, "cache", "frameio_reads.json"), {}) or {}).get("jobs") or {}
    rows = []
    for link, e in reads.items():
        ups = e.get("uploads") or {}
        n = sum(len(re.findall(r"(?m)^#\d+\s*$", t or "")) for t in ups.values())
        rows.append({"job": e.get("job"), "link": link.split("?")[0], "read": e.get("peeak_read"), "uploads": len(ups), "comments": n,
                     "attachments": sum(len(v or []) for v in (e.get("attachments") or {}).values())})
    errs = [{"code": r.get("code"), "error": r.get("read_error")} for r in (st.get("revisions") or {}).values() if r.get("read_error")]
    return {"shares": len(rows), "reads": sorted(rows, key=lambda r: str(r["read"] or ""))[-15:], "read_errors": errs}


def _code_facts():
    mods = {}
    for f in sorted(glob.glob(os.path.join(HERE, "*.py")) + glob.glob(os.path.join(HERE, "*.js"))):
        try:
            mods[os.path.basename(f)] = sum(1 for _ in open(f, encoding="utf-8", errors="replace"))
        except OSError:
            pass
    tests = sum(len(re.findall(r"(?m)^\s+def test_", open(f, encoding="utf-8", errors="replace").read()))
                for f in glob.glob(os.path.join(HERE, "tests", "test_*.py")))
    big = sorted(mods.items(), key=lambda kv: -kv[1])[:6]
    return {"modules": len(mods), "lines": sum(mods.values()), "biggest": big, "tests": tests}


def collect(errs=None, runtime=None, settings=None, version=None):
    """errs = review_server's handled errors; runtime = peeak_engine._RT; settings = peeak_engine.settings()."""
    st = _load(os.path.join(APPDATA, "engine_state.json"), {}) or {}
    facts = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "version": version, "pid": os.getpid(),
             "settings": {k: v for k, v in (settings or {}).items() if not re.search(r"(?i)key|token|secret|password", k)},
             "runtime_errors": {k: v for k, v in (runtime or {}).items() if k.endswith("_error") and v},
             "frameio_reader": (runtime or {}).get("reader"),
             "handled_errors": [{"at": e.get("at"), "path": e.get("path"), "error": str(e.get("error"))[-300:]} for e in list(errs or [])][-25:],
             "debug_reports": sorted(os.path.basename(f) for f in glob.glob(os.path.join(HERE, "debug", "reports", "*.json")))[-10:],
             "log": _log_facts(), "notes": _notes_facts(), "rounds": _rounds_facts(st), "durations": _load(os.path.join(APPDATA, "durations.json"), {}),
             "memory": _memory_facts(), "frameio": _frameio_facts(st), "code": _code_facts()}
    found = findings(facts)
    stamp = time.strftime("%Y-%m-%d_%H%M")
    d = os.path.join(OUT, stamp)
    os.makedirs(d, exist_ok=True)
    for name, obj in (("facts.json", facts), ("findings.json", found)):
        with open(os.path.join(d, name + ".tmp"), "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1, default=str)
        os.replace(os.path.join(d, name + ".tmp"), os.path.join(d, name))
    return {"ok": True, "folder": d, "findings": found, "facts": facts}


def findings(f):
    """What peeak. flags about itself: [{area, level (high|medium|low), what, evidence}], worst first."""
    out = []
    add = lambda area, level, what, evidence: out.append({"area": area, "level": level, "what": what, "evidence": evidence})
    if f.get("frameio_reader") is False:
        add("Frame.io", "high", "Running without a Frame.io reader: no comment is read", "started without its window")
    lg, nt, rd = f.get("log") or {}, f.get("notes") or {}, f.get("rounds") or {}
    if lg.get("double_ping_count"):
        add("Pings", "medium", f"{lg['double_ping_count']} finished rounds sent two pings each (the notifier and the engine both announce it)",
            lg.get("double_pings")[:3])
    if nt.get("untouched_count"):
        add("Notes", "high", f"{nt['untouched_count']} notes sat a day or more with no answer (or stuck working)",
            [f"{x['project']} {x['id']}: {x['text'][:70]}" for x in nt.get("untouched_over_a_day")[:6]])
    if nt.get("couldnt_finish"):
        add("Notes", "medium", f"{len(nt['couldnt_finish'])} notes ended \"peeak. couldn't finish\"", [x["reply"][:120] for x in nt["couldnt_finish"][:4]])
    if nt.get("open_not_done_count"):
        add("Notes", "medium", f"{nt['open_not_done_count']} notes are open with a 'not done' reply that asks nothing: nobody owns the next step",
            [f"{x['project']} {x['id']}: {x['reply'][:90]}" for x in nt.get("open_not_done_no_question")[:4]])
    for kind in ("revisions", "notes_rounds", "builds"):
        r = rd.get(kind) or {}
        if r.get("stopped"):
            add("Rounds", "medium", f"{len(r['stopped'])} {kind.replace('_', ' ')} stopped", [f"{x['code']}: {x['step']}" for x in r["stopped"][:4]])
        if r.get("unanswered"):
            add("Rounds", "high", f"{kind.replace('_', ' ')} left notes unanswered", r["unanswered"][:4])
        dur = r.get("duration") or {}
        if kind == "notes_rounds" and dur.get("median_min") and dur["median_min"] > 15:
            add("Speed", "medium", f"A notes round takes {dur['median_min']} min (median, {dur['n']} rounds) for one to five small notes", dur)
    fix = ((f.get("durations") or {}).get("fix") or [])
    if fix and statistics.median(fix) > 900:
        add("Speed", "medium", f"Fixes take {round(statistics.median(fix) / 60)} min median (longest {round(max(fix) / 60)} min)", fix[-8:])
    if len(lg.get("starts") or []) > 3:
        add("Stability", "low", f"peeak. started {len(lg['starts'])} times in {lg.get('days')} days", lg["starts"][-6:])
    if f.get("handled_errors"):
        add("Errors", "medium", f"{len(f['handled_errors'])} handled errors since this run started", [f"{e['path']}: {e['error'][-120:]}" for e in f["handled_errors"][-4:]])
    if f.get("runtime_errors"):
        add("Errors", "medium", "The engine's heartbeat reports errors", f["runtime_errors"])
    if (f.get("frameio") or {}).get("read_errors"):
        add("Frame.io", "medium", "Frame.io reads failed", f["frameio"]["read_errors"])
    burst = [d for d, n in (lg.get("pings_per_day") or {}).items() if n > 60]
    if burst:
        add("Pings", "low", "More than 60 pings in a day", {d: lg["pings_per_day"][d] for d in burst})
    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(out, key=lambda x: order.get(x["level"], 3))
