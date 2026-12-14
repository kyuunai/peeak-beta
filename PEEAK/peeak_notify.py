r"""peeak.'s notifications (user, 2026-11-21: "add a notification feature ... when peeak. is making something or working on a
revision, we no longer need to keep on looking back into these chats just to know if its done, just do the same chime thing
but for when a job is done, a revision is done, something new is being added to the news tab, etc. anything related to the
process of making the video").

One feed for all of it, notifications.json:
- what peeak. sees by itself (tick(), every 5 s on the server's thread): notes Claude starts and finishes, requests (Start
  job, setup, AI clips), exports and warning fixes, new Frame.io comments, jobs moving between the tabs (a new job,
  revisions, ready for upload, uploaded), points and the weekly quota, and a request stuck while Claude isn't listening;
- what Claude says (PEEAK\notify.py, or POST /api/notify): a job or revision started or done, QA failed, Claude needs you.
"Done" is said once, when all of it is done (user, 2026-11-27: "no ghost notifications"): while peeak.'s engine is on a
job, its own end line (after the render and QA) is the only one, and a fix round's "Fix ready" waits for the round's end.
The app plays the ping and shows a Windows pop-up for each item marked "chime"; the page lists them under the bell and in
News. review_server.py loads this file fresh when it changes, so an update here needs no restart.
"""
import glob, json, os, random, re, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
FEED = os.path.join(HERE, "notifications.json")          # {"items": [...]}, oldest first, the last 300
STATE = os.path.join(HERE, "cache", "notify_state.json")  # what each detector saw last time
INBOX = os.path.join(HERE, "notify")                      # Claude's events, one file each (notify.py), taken in by tick()
KEEP = 300
LEVELS = ("done", "ask", "warn", "new", "start", "info")
CHIME = ("done", "ask", "warn", "new")                    # these ping; "start" and "info" only show in the list
JOB_SETTLE_S = 180  # a job's new status must hold this long before it's news (det_jobs)
ONE_PING_S = 180   # one ping per fix round (2026-11-21): the same round's second "done" line (Claude's "Revision ready" after
                   # peeak. saw the notes done) lands within seconds and is listed without a ping. Not 15 min: the next round
                   # on the same video takes minutes and rings again (2026-11-27, CR-019's third round of the morning was silent)
SAME_NEWS_S = 180  # 2026-11-26 app.log: Claude's line and the engine's for the same news, 20 s-2.5 min apart, both rang
                   # ("Job ready" + "is built", "Claude needs you" + "needs you", "Prepped" twice): one ping per job and kind
NEWS_KIND = {"warn": "done"}   # "is built" with a QA note is a warn after Claude's "Job ready" (done): the same news
TABS = {"new": "New", "doing": "Working on", "review": "In Review", "lead_review": "Lead Editor Review", "strat_review": "Strategist Review",
        "revision": "Revisions", "upload": "Ready for upload",
        "uploaded": "Uploaded"}
WHAT = {"start_job": "Start job", "start_ai_job": "AI ad", "job_tab": "Job tab", "ai_clip": "AI clip", "setup": "Setup check", "refresh_jobs": "Job list refresh",
        "picsio_search": "Pics.io search"}


def jload(p, default=None):
    """For showing things: a busy file is read again for ~2 s (peeak_store.read). A read-change-save uses peeak_store's strict
    read instead (2026-12-04)."""
    import peeak_store
    return peeak_store.read(p, default)


def jsave(p, obj):
    """Through a .tmp file of this writer's own, on disk before the swap; the swap is tried again for 2 s (Windows refuses it
    while another process reads the file). A save that still fails raises, so the caller knows, and takes its .tmp away."""
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.{os.getpid()}.{threading.get_ident()}.tmp"     # one per writer: two threads shared one (friends' bug report, 2026-12-01)
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        for i in range(40):
            try:
                return os.replace(tmp, p)
            except PermissionError:
                if i == 39:
                    raise
                time.sleep(0.05)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def ver(name):
    m = re.search(r"(?:^|[^A-Za-z0-9])[vV](\d+)(?![0-9])", name or "")
    return int(m.group(1)) if m else 1


def short(title, n=90):
    return re.sub(r"\s+", " ", (title or "").replace("_", " ").replace("\\", "")).strip()[:n]


# ---------- the feed ----------
def feed(n=50):
    items = (jload(FEED, {}) or {}).get("items") or []
    st = jload(STATE, {}) or {}
    return {"items": items[-n:][::-1], "newest": items[-1]["id"] if items else None, "errors": (st.get("errors") or [])[-5:]}


def post(title, text="", level="info", job=None, project=None, src="claude", chime=None, tg=None):
    """An event for the feed, left in the inbox (works with peeak. closed too; it shows when peeak. next runs)."""
    os.makedirs(INBOX, exist_ok=True)
    ev = {"title": title, "text": text, "level": level, "job": job, "project": project, "src": src, "at": now()}
    if chime is not None:
        ev["chime"] = bool(chime)
    if tg is not None:                                     # False: Telegram already has it (a question with buttons)
        ev["tg"] = bool(tg)
    p = os.path.join(INBOX, f"{int(time.time() * 1000)}_{random.randint(1000, 9999)}.json")
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(ev, f, ensure_ascii=False)
    os.replace(p + ".tmp", p)
    return p


def _age(at):
    try:
        return time.time() - time.mktime(time.strptime(at, "%Y-%m-%d %H:%M:%S"))
    except (TypeError, ValueError):
        return float("inf")


def round_of(ctx, project):
    """The fix round a "done" line belongs to: its job and the version it made ("CR-019|v4")."""
    code = ctx["job_code"](project) if project else None
    return f"{code}|v{ctx['version_of'](project)}" if code else None


def _busy(ctx, code):
    """Is peeak.'s engine on this job right now (a build, a fix or notes round, a prep)? Then its own end line is the news."""
    try:
        return bool(code and ctx.get("engine_busy") and ctx["engine_busy"](code))
    except Exception:
        return False


def _add(items, ev, quiet, pings=None):
    """Into the feed (only tick() writes it). A "key" makes an event once-only.
    pings: a list to put the phone line in, sent by the caller once the feed is saved (a failed save pings nothing, so the
    next look's retry doesn't ping twice); None sends it at once."""
    key = ev.get("key")
    if key and any(i.get("key") == key for i in items):
        return
    level = ev.get("level") if ev.get("level") in LEVELS else "info"
    it = {"id": f"n{int(time.time() * 1000)}{random.randint(100, 999)}", "at": ev.get("at") or now(), "level": level,
          "title": str(ev.get("title") or "")[:140], "text": str(ev.get("text") or "")[:400], "job": ev.get("job"),
          "project": ev.get("project"), "src": ev.get("src") or "peeak"}
    chime = ev.get("chime")
    it["chime"] = bool(level in CHIME if chime is None else chime) and not quiet
    rk = ev.get("round")
    if rk:
        it["round"] = rk
        if it["chime"] and any(i.get("round") == rk and i.get("chime") and _age(i.get("at")) < ONE_PING_S for i in items):
            it["chime"] = False                            # this round already pinged: listed, no second ping
    kind = NEWS_KIND.get(level, level)
    if it["chime"] and it["job"] and any(i.get("job") == it["job"] and NEWS_KIND.get(i.get("level"), i.get("level")) == kind and i.get("chime")
                                         and _age(i.get("at")) < SAME_NEWS_S for i in items):
        it["chime"] = False                                # the same job's same kind of news just pinged: listed, no second ping
    if key:
        it["key"] = key
    items.append(it)
    if it["chime"] and ev.get("tg") is not False:          # what pings on the PC also goes to the phone (Telegram, if set up)
        line = it["title"] + (f"\n{it['text']}" if it["text"] else "")
        if pings is None:
            _tg(line)
        else:
            pings.append(line)
    time.sleep(0.002)                                      # ids stay unique and in order


def _tg(line):
    try:
        import peeak_telegram
        peeak_telegram.send(line)
    except Exception:
        pass


# ---------- what peeak. sees by itself (each detector: (ctx, its last state) -> (its state now, events)) ----------
def label(ctx, name):
    code = ctx["job_code"](name) or short(name, 40)
    return f"{code} v{ctx['version_of'](name)}"


def det_notes(ctx, prev):
    pv, cur_n, cur_m, ev = ctx["previews"], {}, {}, []
    pn, pm = (prev or {}).get("n", {}), (prev or {}).get("m", {})
    pend = dict((prev or {}).get("pend") or {})          # {project: note ids seen done while their round went on}
    for name in (os.listdir(pv) if os.path.isdir(pv) else []):
        p = os.path.join(pv, name, "notes.json")
        try:
            mt = os.path.getmtime(p)
        except OSError:
            continue
        if prev is not None and pm.get(name) == mt:
            cur_n[name], cur_m[name] = pn.get(name, {}), mt
            continue
        ns = [n for n in (jload(p, []) or []) if isinstance(n, dict) and n.get("id")]
        cur_n[name], cur_m[name] = {n["id"]: n.get("status") for n in ns}, mt
        if prev is None:
            continue
        old = pn.get(name, {})
        ids = list(dict.fromkeys((pend.pop(name, None) or [])
                                 + [n["id"] for n in ns if n.get("status") == "done" and old.get(n["id"]) not in (None, "done")]))
        done = [n for n in ns if n["id"] in ids and n.get("status") == "done"]
        took = [n for n in ns if n.get("status") in ("queued", "working") and old.get(n["id"]) in ("sent", "open")]
        lab = label(ctx, name)
        if done and any(n.get("status") in ("queued", "working") for n in ns):
            pend[name] = [n["id"] for n in done]           # the round goes on: "Fix ready" once, when it's over
        elif done and not _busy(ctx, ctx["job_code"](name)):   # an engine round's end line comes from the engine itself
            fixed = next((n.get("fixed_in") for n in done if n.get("fixed_in")), None)
            target = name
            if fixed and re.fullmatch(r"v\d+", str(fixed)):
                target = re.sub(r"v\d+$", str(fixed), name) if re.search(r"\bv\d+$", name) else f"{name} {fixed}"
            elif fixed and os.path.isdir(os.path.join(pv, str(fixed))):
                target = str(fixed)                  # only a preview project that exists (not a file path)
            ev.append({"level": "done", "title": f"Fix ready · {label(ctx, target)}", "project": target, "job": ctx["job_code"](name),
                       "round": round_of(ctx, target),
                       "text": f"{len(done)} note{'s' if len(done) > 1 else ''} done" + (f", in {fixed}" if fixed else "") + ". Open it in peeak. to check."})
        if took:
            ev.append({"level": "start", "title": f"Claude is on it · {lab}", "project": name, "job": ctx["job_code"](name),
                       "text": f"Working on {len(took)} note{'s' if len(took) > 1 else ''}: " + short(took[0].get("text"), 70)})
    return {"n": cur_n, "m": cur_m, "pend": {k: v for k, v in pend.items() if k in cur_n}}, ev


def det_requests(ctx, prev):
    cur, ev, info = {}, [], {}
    for p in glob.glob(os.path.join(ctx["requests_dir"], "*.json")):
        r = jload(p, None)
        if isinstance(r, dict):
            f = os.path.basename(p)
            cur[f], info[f] = r.get("status"), r
    if prev is None:
        return cur, []
    lis = None
    for f, st in cur.items():
        r, old = info[f], prev.get(f)
        kind, code = r.get("kind"), (r.get("job") or {}).get("code") if isinstance(r.get("job"), dict) else None
        what = WHAT.get(kind, "Request") + (f" {code}" if code else "")
        quiet_kind = kind in ("refresh_jobs", "picsio_search", "job_tab")
        if st == old:
            if st == "waiting":                         # waiting a while with no one listening: say so once
                try:
                    age = time.time() - os.path.getmtime(os.path.join(ctx["requests_dir"], f))
                except OSError:
                    age = 0
                if age > 300 and kind not in ("refresh_jobs", "picsio_search"):
                    lis = lis if lis is not None else (ctx["listeners"]() or {})
                    role = r.get("role") or ("ai" if kind in ("start_ai_job", "ai_clip") else "clip")
                    if not lis.get(role):
                        name = r.get("mother") or lis.get(f"{role}_tab") or "mother"
                        ev.append({"level": "warn", "key": "stuck|" + f, "title": f"Waiting for Claude · {what}",
                                   "text": f"Your “{name}” tab in Claude isn't listening, so it hasn't started. In that tab, type "
                                           f"“be the peeak. mother tab for {'AI ads' if role == 'ai' else 'clip jobs'}”; it starts then."})
            continue
        if st == "taken" and old in (None, "waiting") and not quiet_kind:
            ev.append({"level": "start", "title": f"Claude took it · {what}", "text": short(r.get("reply"), 160), "job": code})
        elif st in ("done", "failed") and old not in ("done", "failed"):
            # a Start job request is "done" once Claude has the job (the brief is written) while the build goes on: listed,
            # no chime; the chime is Claude's own "Job ready" (2026-11-21, CR-111: it had chimed "done" at the very start)
            starts = kind in ("start_job", "start_ai_job") and st == "done"
            ev.append({"level": ("info" if quiet_kind or starts else "done") if st == "done" else "warn", "job": code,
                       "title": f"{what}: {'building' if starts else 'done' if st == 'done' else 'did not go through'}", "text": short(r.get("reply") or st, 200)})
    return cur, ev


def det_runs(ctx, prev):
    cur = {k: [j.get("started"), j.get("state")] for k, j in (ctx.get("run") or {}).items() if isinstance(j, dict)}
    if prev is None:
        return cur, []
    ev = []
    for k, (started, st) in cur.items():
        old = prev.get(k)
        if old == [started, "running"] and st in ("done", "failed", "stopped"):
            r = (ctx["run"].get(k) or {}).get("result") or {}
            if k == "export" and st == "stopped":    # 1.0.5: waiting ended without an export: a line in the list, no alarm
                ev.append({"level": "info", "title": "Export stopped", "text": short(r.get("error"), 200), "project": r.get("project")})
            elif k == "export":
                m = r.get("match") or {}
                diff = st == "done" and m.get("ok") is False
                ev.append({"level": "done" if st == "done" else "warn", "title": ("Export done · have a look" if diff else "Export done") if st == "done" else "Export didn't finish",
                           "text": (os.path.basename(r.get("path") or "") + (f": different from the preview at {', '.join(x.get('tc', '') for x in m.get('moments') or [])}" if diff else ""))
                           or short(r.get("error"), 200), "project": r.get("project")})
            else:
                what = {"warnfix": "Warning fixes", "edit": "Edit applied", "post": "Approve & post", "batch": "Batch export"}.get(k)
                if not what:
                    continue                    # a kind with no name of its own: not a "Warning fixes" ping
                ev.append({"level": "done" if st == "done" else "warn", "title": f"{what} done" if st == "done" else f"{what} didn't finish",
                           "text": short(r.get("project") or r.get("error"), 200), "project": r.get("project")})
    return cur, ev


def _note_states(pv):
    """{note source: status} across every preview project: which Frame.io comments are handled already."""
    out = {}
    for name in (os.listdir(pv) if pv and os.path.isdir(pv) else []):
        for n in jload(os.path.join(pv, name, "notes.json"), []) or []:
            if isinstance(n, dict) and n.get("source"):
                out[n["source"]] = n.get("status")
    return out


def det_frameio(ctx, prev):
    # the engine's own share reads (every few minutes) laid over the hourly file: it used to read only the hourly file,
    # so it announced a comment an hour after the engine had handled it (2026-11-25, CR-051's "nice!")
    w = (ctx["fio_watch"]() if ctx.get("fio_watch") else None) or jload(ctx["watch"], {}) or {}
    found = {}
    for link, j in (w.get("jobs") or {}).items():
        code = ctx["job_code"]((j or {}).get("job") or "")
        for upload, text in ((j or {}).get("uploads") or {}).items():
            for c in ctx["parse_panel"](text):
                found[f"fio|{upload}|{c['n']}"] = {"code": code, "upload": upload, "by": c.get("by"), "text": c.get("text"), "tc": c.get("tc"),
                                                   "old": c.get("age_h") is not None and c["age_h"] > 3}
    if prev is None:
        return {"seen": sorted(found)}, []
    seen = set(prev.get("seen") or [])
    states = _note_states(ctx.get("previews"))
    praise = ctx.get("is_praise") or (lambda t: False)
    new = [dict(v, key=k) for k, v in found.items() if k not in seen and not v.get("old")   # an old comment read late isn't news
           and states.get(k) != "done" and not praise(v.get("text"))]                    # handled already, or only praise
    ev, by_job = [], {}
    for v in new:
        by_job.setdefault(v["code"] or "?", []).append(v)
    auto = (jload(ctx["fio_auto"], {}) or {}).get("on")
    for code, cs in by_job.items():
        c0 = cs[0]
        ev.append({"level": "new", "job": code, "title": f"New Frame.io comment{'s' if len(cs) > 1 else ''} · {code} v{ver(c0['upload'])}",
                   "text": f"{c0['by'] or 'Reviewer'} at {c0['tc']}: “{short(c0['text'], 90)}”" + (f" (+{len(cs) - 1} more)" if len(cs) > 1 else "")
                   + ((" Claude is on it." if any(states.get(c["key"]) in ("sent", "working") for c in cs) else " Auto-fix is on: it goes to Claude now.")
                      if auto else " Open the job's Frame.io tab in peeak. to decide.")})
    keep = set(found)
    rest = sorted(seen - keep)
    return {"seen": sorted(keep | set(rest[-max(0, 4000 - len(keep)):] if len(keep) < 4000 else []))}, ev


def det_jobs(ctx, prev):
    """Jobs moving between the tabs. A new status is news only once it has held for JOB_SETTLE_S: the job list is rewritten
    in two steps (the watch file, then jobs.json), and what a job shows for a minute in between isn't real (2026-11-21
    08:09-08:10: 13 "Uploaded" and then 11 "Ready for upload" lines for jobs that hadn't moved). A job missing from the list
    for a while keeps its last status. The first look after peeak. starts takes changes in at once (listed, no ping)."""
    data = ctx["jobs"]() or {}
    js = [j for j in (data.get("jobs") or []) if j.get("code")]
    ed = ((data.get("editor") or {}) or {}).get("id")
    if not data.get("ok") or not js:
        return prev, []                                    # nothing readable now: keep what we knew, say nothing
    cur = {j["code"]: {"kind": j.get("kind"), "title": j.get("title"), "fio": bool((j.get("frameio") or {}).get("comments"))} for j in js}
    if prev is None or prev.get("editor") != ed:
        return {"editor": ed, "jobs": cur, "pending": {}}, []
    old = dict(prev.get("jobs") or {})
    if len(set(cur) - set(old)) > 6:                      # a whole new list (another source or board): take it in quietly
        return {"editor": ed, "jobs": {**old, **cur}, "pending": {}}, []
    pend, now_t, ev = dict(prev.get("pending") or {}), time.time(), []
    for code, j in cur.items():
        o, k = old.get(code), j["kind"]
        if o is not None and o.get("kind") == k:
            pend.pop(code, None)                           # where it was before: whatever it showed in between wasn't real
            old[code] = j
            continue
        p = pend.get(code)
        if not ctx.get("catchup"):
            if not p or p.get("kind") != k:
                pend[code] = {"kind": k, "since": now_t}  # seen once: news only if it still says so in JOB_SETTLE_S
                continue
            if now_t - p.get("since", now_t) < JOB_SETTLE_S:
                continue
        pend.pop(code, None)
        old[code] = j
        t = short(j["title"], 90)
        if o is None:
            if k == "new":
                ev.append({"level": "new", "job": code, "title": f"New job · {code}", "text": t + " is on your board."})
            continue
        if o.get("kind") == k:
            continue
        if k == "doing":
            ev.append({"level": "start", "job": code, "title": f"Working on · {code}", "text": t})
        elif k in ("review", "lead_review", "strat_review"):
            ev.append({"level": "info", "job": code, "title": f"{TABS.get(k, 'In review')} · {code}",
                       "text": "With the lead editor now." if k == "lead_review" else "With the strategist now."})
        elif k == "revision" and not j["fio"]:              # Frame.io comments say it themselves (det_frameio)
            ev.append({"level": "new", "job": code, "title": f"Revision needed · {code}", "text": "Its Notion status asks for a revision."})
        elif k == "upload":
            ev.append({"level": "done", "job": code, "title": f"Ready for upload · {code}", "text": "Approved. " + t})
        elif k == "uploaded":
            ev.append({"level": "info", "job": code, "title": f"Uploaded · {code}", "text": t})
    pend = {c: p for c, p in pend.items() if c in cur}
    if len(old) > 400:                                     # keep the state small: every job on the list, then the newest others
        keep = set(cur) | set(list(old)[-(400 - len(cur)):])
        old = {c: j for c, j in old.items() if c in keep}
    return {"editor": ed, "jobs": old, "pending": pend}, ev


def det_tally(ctx, prev):
    t = ctx["tally"]() or {}
    w = t.get("week") or {}
    if not t.get("ok") or not w.get("start"):
        return prev, []
    cur = {"start": w["start"], "points": w.get("points"), "met": bool(w.get("met")), "codes": [j.get("code") for j in w.get("jobs") or []]}
    if prev is None or prev.get("start") != cur["start"]:   # first look, or a new week: no news yet
        return cur, []
    ev = []
    for j in w.get("jobs") or []:
        if j.get("code") not in (prev.get("codes") or []):
            ev.append({"level": "info", "job": j.get("code"), "title": f"+{j.get('points')} points · {j.get('code')}",
                       "text": f"{cur['points']}/{w.get('quota')} points this week."})
    if cur["met"] and not prev.get("met"):
        ev.append({"level": "done", "title": "Weekly quota met", "text": f"{cur['points']}/{w.get('quota')} points this week. Nice work!"})
    return cur, ev


DETECTORS = [("notes", det_notes, 0), ("requests", det_requests, 0), ("runs", det_runs, 0),
             ("frameio", det_frameio, 0), ("jobs", det_jobs, 30), ("tally", det_tally, 30)]   # (name, check, every n s)


def tick(ctx):
    """One look at everything; new events go into the feed. ctx["catchup"]: the first look after peeak. starts, so what
    happened while it was closed is listed without a ping storm.
    The detectors' state and the feed are read strictly (2026-12-04): a read that failed for a moment gave {} here, and the
    save at the end wiped the feed, or made every detector see everything as new (a ping storm). A file that stays busy
    raises (peeak_store.Busy): this look is skipped and the next one, 5 s later, does it."""
    import peeak_store
    with peeak_store.locked(STATE), peeak_store.locked(FEED):
        return _tick(ctx, peeak_store.load_strict(STATE, {}) or {})


def _tick(ctx, st):
    import peeak_store
    events, t = [], time.time()
    for name, fn, every in DETECTORS:
        if every and t - (st.get("t") or {}).get(name, 0) < every:
            continue
        try:
            new_state, ev = fn(ctx, st.get(name))
            st[name] = new_state
            events += ev
        except Exception as e:
            st["errors"] = ((st.get("errors") or []) + [f"{now()} {name}: {type(e).__name__}: {e}"[:300]])[-10:]
        st.setdefault("t", {})[name] = t
    inbox, taken = [], []
    for p in sorted(glob.glob(os.path.join(INBOX, "*.json"))):
        e = jload(p, None)                                  # post() swaps each one in whole: None is a broken one
        taken.append(p)
        if isinstance(e, dict) and e.get("title"):
            try:                                            # an old one (peeak. was closed): listed, no ping
                old = time.time() - time.mktime(time.strptime(e.get("at") or now(), "%Y-%m-%d %H:%M:%S")) > 1800
            except ValueError:
                old = False
            e = dict(e, job=e.get("job") or ctx["job_code"](e.get("project") or e.get("title") or ""))
            if e.get("level") == "done" and e.get("project"):   # Claude's round-end line ("Revision ready · CR-019 v4")
                e = dict(e, round=round_of(ctx, e["project"]))
            inbox.append(dict(e, chime=False) if old else e)
    # one "done" per piece of work, from whoever did all of it: while the engine is on a job, Claude's own lines from inside
    # its run ("Job ready", "Prepped", "Revision ready") go, and so does a "Fix ready" landing with the engine's end line
    ends = {e["job"] for e in inbox if e.get("src") == "peeak" and e.get("level") in ("done", "ask", "warn") and e.get("job")}
    events = [e for e in events if not (e.get("round") and e.get("job") in ends)]
    inbox = [e for e in inbox if e.get("src") == "peeak" or e.get("level") not in ("done", "new") or not _busy(ctx, e["job"])]
    pings = []
    if events or inbox:
        fd = peeak_store.load_strict(FEED, {}) or {}
        items = fd.get("items") or []
        for e in events:
            _add(items, e, bool(ctx.get("catchup")), pings)
        for e in inbox:
            _add(items, e, False, pings)
        fd["items"] = items[-KEEP:]
        jsave(FEED, fd)
    jsave(STATE, st)
    for p in taken:                                         # only once they're in the saved feed: a failed save loses none
        try:
            os.remove(p)
        except OSError:
            pass
    for line in pings:                                      # the phone last: a save that failed above repeats no ping
        _tg(line)
    return len(events) + len(inbox)
