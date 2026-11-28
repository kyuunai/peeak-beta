r"""One record per job (2026-11-23, the foundation pass): the single answer to "where is this job?".

Before this, the start screen's tab, "Working on", the Review highlight and the engine's view each pieced a job's state
together from different files (Notion's Status, Start requests, the engine's builds and revisions, HANDOVER.json, pings,
history), and they could disagree (CR-003 lit "Ready to review" from a stale ping). Now context() reads every source once
and decide() turns them into one record per job:

    phase   new | building | ready_to_review | in_review | in_revision | fixing | fixed | ready_for_upload | uploaded
    tab     the start screen tab it belongs to: new | doing | review | revision | upload | uploaded
    needs_you   the reason, when a build or a fix stopped and waits for the user (else None)
    ready   {"at", "project", "what"} when it's done and waiting for the user's review (the Review button lights up)
    started {"by": "engine"|"tab", "status", "at"} when Start was pressed or the engine took it
    build   the engine's background build {"state", "project", "step"}
    revision the engine's revision round {"state", "step"} while there is one

Sources (read-only): the job list (peeak_jobs.jobs()), peeak_engine (builds, revisions, started requests, history),
PEEAK\notifications.json (Claude's pings), <job>\_analysis\studio\HANDOVER.json (tools), PEEAK\previews (projects).
decide() is pure (no files), so the tests can check every case. CONTRACTS.md lists who owns each source.
"""
import json, os, re

READY_RX = re.compile(r"^(job|revision|fix) ready", re.I)
TAB_OF = {"new": "new", "building": "doing", "ready_to_review": "doing", "in_review": "review", "in_revision": "revision",
          "fixing": "revision", "fixed": "revision", "ready_for_upload": "upload", "uploaded": "uploaded"}


def _jload(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def context(pj, eng, pc, previews, notifications):
    """Every source, read once: pj = peeak_jobs, eng = peeak_engine, pc = peeak_cooking (job folders), previews = the
    previews folder, notifications = PEEAK\\notifications.json."""
    ctx = {"builds": {}, "revisions": {}, "started": {}, "feed": [], "since_revision": {}, "handover": {}, "projects": {}}
    try:                                 # what's being worked on right now, besides builds and revision rounds
        ctx["notes_working"] = {r.get("code") for r in eng.notes_view() if r.get("state") == "working" and r.get("code")}
        ctx["preps_working"] = {p.get("code") for p in eng.preps_view() if p.get("state") == "working" and p.get("code")}
    except Exception:
        pass
    try:
        ctx["builds"] = {b.get("code"): b for b in eng.builds_view() if b.get("code")}
    except Exception:
        pass
    try:
        ctx["revisions"] = {r.get("code"): r for r in eng.revision_view() if r.get("code")}
    except Exception:
        pass
    try:
        ctx["started"] = eng.started_codes(pj)
    except Exception:
        pass
    try:                                   # videos peeak. saw posted on Frame.io before Notion's Status caught up
        ctx["posted"] = eng.posted_view()
    except Exception:
        ctx["posted"] = {}
    ctx["feed"] = (_jload(notifications, {}) or {}).get("items") or []
    try:
        for h in (eng.history().get("jobs") or {}).values():
            ev = [e.get("at") or "" for e in h.get("events") or []
                  if e.get("field") == "status" and str(e.get("to") or "").lower() == "in revision"]
            if ev and h.get("code"):
                ctx["since_revision"][h["code"]] = max(ev)
    except Exception:
        pass
    ctx["job_folder"] = getattr(pc, "job_folder", lambda code: None)
    if previews and os.path.isdir(previews):
        for n in os.listdir(previews):
            ip = os.path.join(previews, n, "index.json")
            m = re.search(r"(?<![A-Za-z])((?:CR|C)-\d{2,4})(?!\d)", n)
            if m and os.path.isfile(ip):
                code, mt = m.group(1).upper(), os.path.getmtime(ip)
                if code not in ctx["projects"] or mt > ctx["projects"][code][0]:
                    ctx["projects"][code] = (mt, n)
    ctx["has_project"] = lambda name: bool(name and previews and os.path.isfile(os.path.join(previews, name, "index.json")))
    return ctx


def ready_of(code, kind, ctx):
    """{"at", "project", "what"} when the job is done and waits for the user's review, else None. A build: its
    HANDOVER.json. A revision: a "Job / Revision / Fix ready" ping after the job last went In Revision, and after its last
    new-comments ping or question (those make an older "ready" stale)."""
    feed = ctx.get("feed") or []
    since = ""
    if kind == "revision":
        since = ctx.get("since_revision", {}).get(code, "")
        later = [str(i.get("at") or "") for i in feed if i.get("job") == code and (i.get("level") == "ask" or
                 (i.get("level") == "new" and "comment" in str(i.get("title") or "").lower()))]
        since = max([since] + later)
    cands = []
    hand = ctx.get("handover", {}).get(code)
    if hand is None:
        folder = (ctx.get("job_folder") or (lambda c: None))(code)
        hand = _jload(os.path.join(folder, "_analysis", "studio", "HANDOVER.json"), None) if folder else None
        ctx.setdefault("handover", {})[code] = hand
    if isinstance(hand, dict) and hand.get("at") and str(hand["at"]) > since:
        cands.append({"at": str(hand["at"]), "project": hand.get("project"), "what": "build"})
    for i in feed:
        if i.get("job") == code and i.get("level") == "done" and READY_RX.match(str(i.get("title") or "")) and str(i.get("at") or "") > since:
            cands.append({"at": str(i.get("at")), "project": None, "what": "revision" if kind == "revision" else "build"})
    until = ctx.get("until")                   # ignore a "ready" dated after now (a wrong clock; a replay of the past)
    if until:
        cands = [c for c in cands if c["at"] <= until]
    if not cands:
        return None
    rd = max(cands, key=lambda c: c["at"])
    p = rd.get("project")
    if not p or not (ctx.get("has_project") or (lambda n: False))(p):
        p = (ctx.get("projects", {}).get(code) or (0, None))[1]
    return dict(rd, project=p) if p else None


def decide(j, ctx):
    """The record for one job from the list (j has "code" and "kind", the tab Notion's Status gives) and the sources."""
    code, kind = j.get("code"), j.get("kind")
    b = ctx.get("builds", {}).get(code)
    r = ctx.get("revisions", {}).get(code)
    st = ctx.get("started", {}).get(code)
    rec = {"phase": None, "tab": kind, "needs_you": None, "ready": None, "started": None, "build": None, "revision": None,
           "work": None, "label": None}
    if kind in ("new", "doing") and code in (ctx.get("posted") or {}):
        kind = "review"                          # posted on Frame.io: In Review now, Notion catches up (user, 2026-11-24)
        rec["posted"] = ctx["posted"][code]
    if b:
        rec["build"] = {"state": b.get("state"), "project": b.get("project"), "step": b.get("step")}
    in_engine = bool(b and (b.get("state") in ("working", "done") or (b.get("manual") and b.get("state") == "queued")))
    if kind in ("new", "doing") and (in_engine or st):   # once it's further along, Start is history
        rec["started"] = {"by": "engine" if in_engine else "tab",
                          "status": (st or {}).get("status"), "at": (st or {}).get("at") or (b or {}).get("queued_at")}
    if kind == "new":
        if rec["started"]:
            kind = "doing"                       # Start pressed (or the engine took it): Working on, even while Notion says Not started
        elif b and b.get("state") == "failed":
            rec["needs_you"] = b.get("step") or "the background build stopped"
    if kind == "doing":
        rec["ready"] = ready_of(code, "doing", ctx) if code else None
        rec["phase"] = "ready_to_review" if rec["ready"] else "building"
        if b and b.get("state") == "failed" and not rec["ready"]:
            rec["needs_you"] = b.get("step") or "the build stopped"
    elif kind == "revision":
        if r:
            rec["revision"] = {"state": r.get("state"), "step": r.get("step")}
        rec["ready"] = ready_of(code, "revision", ctx) if code else None
        if r and r.get("state") == "done" and not r.get("posted") and not r.get("closed_by_hand"):
            rec["phase"] = "fixed"     # a round that was only closed (fixed another way, or by mistake) isn't "fixed"
        elif r and r.get("state") == "working":
            rec["phase"] = "fixing"
        elif rec["ready"]:
            rec["phase"] = "fixed"
        else:
            rec["phase"] = "in_revision"
        if r and r.get("state") == "failed":
            rec["needs_you"] = ((r.get("result") or {}).get("needs_you")) or r.get("step") or "the fix stopped"
    elif kind == "new":
        rec["phase"] = "new"
    else:
        rec["phase"] = {"review": "in_review", "upload": "ready_for_upload", "uploaded": "uploaded"}.get(kind, kind)
    rec["tab"] = TAB_OF.get(rec["phase"], kind)
    # Working on holds everything being worked on now, with what kind of work it is (the user, 2026-11-25: "put everything
    # that's being worked on in the working on tab with what type of job it is ... a fresh video or a revision")
    work = None
    if b and b.get("state") == "working":
        work = "New video"
    elif code in (ctx.get("preps_working") or ()):
        work = "New video · prepping"
    elif r and r.get("state") == "working":
        work = "Revision"
    elif code in (ctx.get("notes_working") or ()):
        work = "Revision · your notes"
    if work:
        rec["tab"], rec["work"] = "doing", work
    rec["label"] = notion_label(j)
    return rec


def notion_label(j):
    """What Notion says, as it says it: the Stage when it has moved past Editing (Final QA, Ready for Upload, Uploaded),
    else the Status (In Review, In Revision, Not started). On the Content Pipeline the Status goes back to "Not started" after
    a job moves on, so the Status alone would say the wrong thing (CR-051: Stage Final QA, Status Not started)."""
    stage, status = str(j.get("stage") or "").strip(), str(j.get("status") or "").strip()
    if stage and stage.lower() not in ("editing", "not started", ""):
        return stage
    return status or stage or None


KEEP_DONE_S = 20                  # a finished pot stays this long (seconds after its "ready"), so it can settle on screen


def _ts(s):
    import time
    try:
        return time.mktime(time.strptime(str(s)[:19], "%Y-%m-%d %H:%M:%S"))
    except (TypeError, ValueError):
        return 0.0


def cooking_view(items, ctx, now=None):
    """The cooking pot reads the same record as the tabs (2026-11-23, the foundation pass): a build (Start job, a chat
    build, the engine's build) or the engine's fix is done when its record says it's ready to review, and only if that
    "ready" came after this piece of work began. It then settles (done), points at the ready project, and leaves the stove
    KEEP_DONE_S after its "ready". A record that needs the user puts its reason on the item. Other items (exports, fix
    rounds on notes, setup checks) are left as they are. Changes items in place; returns it."""
    import time
    now = now or time.time()
    ctx = dict(ctx, until=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now + 5)))
    keep = []
    for it in items:
        code, kind = it.get("code"), it.get("kind")
        what = "doing" if kind in ("start_job", "build") else "revision" if kind == "fix" and str(it.get("id", "")).startswith("engine|") else None
        if not code or not what or it.get("hold"):
            keep.append(it)
            continue
        r = decide({"code": code, "kind": what}, ctx)
        it["phase"] = r["phase"]
        rd = r["ready"]
        if rd and not it.get("done"):
            at = _ts(rd.get("at"))
            began = float(it.get("started") or 0)
            if at and at >= began - 1:                 # this work's own "ready", not one from an earlier round
                if now - at > KEEP_DONE_S:
                    continue                           # finished a while ago: off the stove
                it.update(done=True, failed=False, project=rd.get("project") or it.get("project"),
                          text=f"Ready to review · {rd.get('project') or code}")
        if r["needs_you"] and not it.get("done"):
            it["needs_you"] = r["needs_you"]
        keep.append(it)
    items[:] = keep
    return items


def attach(jobs, ctx):
    """Write each job's record onto it (the start screen's rows read these): kind = its tab, phase, needs_you, and
    ready / started / build / revision when there are any. Returns {code: record}."""
    out = {}
    for j in jobs:
        rec = decide(j, ctx)
        j["kind"], j["phase"] = rec["tab"], rec["phase"]
        for k in ("needs_you", "ready", "started", "build", "revision", "work", "label"):
            if rec[k] is not None:
                j[k] = rec[k]
            else:
                j.pop(k, None)
        if j.get("code"):
            out[j["code"]] = rec
    return out
