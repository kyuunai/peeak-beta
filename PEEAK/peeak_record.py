r"""One record per job (2026-11-23, the foundation pass): the single answer to "where is this job?".

Before this, the start screen's tab, "Working on", the Review highlight and the engine's view each pieced a job's state
together from different files (Notion's Status, Start requests, the engine's builds and revisions, HANDOVER.json, pings,
history), and they could disagree (CR-003 lit "Ready to review" from a stale ping). Now context() reads every source once
and decide() turns them into one record per job:

    phase   new | building | ready_to_review | lead_review | strat_review | in_revision | fixing | fixed | ready_for_upload | uploaded
    tab     the start screen tab it belongs to: new | doing | review | revision | upload | uploaded
    needs_you   the reason, when a build or a fix stopped and waits for the user (else None)
    ready   {"at", "project", "what"} when it's done and waiting for the user's review (the Review button lights up)
    started {"by": "engine"|"tab", "status", "at"} when Start was pressed or the engine took it
    build   the engine's background build {"state", "project", "step"}
    revision the engine's revision round {"state", "step"} while there is one

Sources (read-only): the job list (peeak_jobs.jobs()), peeak_engine (builds, revisions, started requests, history),
PEEAK\notifications.json (Claude's pings), <job>\_analysis\studio\HANDOVER.json (tools), PEEAK\previews (projects).
decide() is pure (no files), so the tests can check every case. CONTRACTS.md lists who owns each source.

Every source is keyed by the job's batch AND code (peeak_key.label, "batch44|CR-036"; 2026-12-04): codes repeat across
batches, and keyed by the code alone Batch 44's CR-036 took Batch 48's build, revision round, Start, posted mark and project.
A source keyed by a bare code (a record from before, or a test's) still counts, as a record with no batch (peeak_key.find).
"""
import json, os, re, time
import peeak_key as K

READY_NEW_DAYS = 14               # a "ready" this recent moves a job Notion still calls Not started to Ready to review
TAB_CLAIM_H = 12                  # a tab's claim counts this long after it was made or renewed (as peeak_ai.TAB_CLAIM_H)
START_PING_DAYS = 3               # a tab's "Job started" ping keeps a Not started job under Working on this long (as Start)
READY_RX = re.compile(r"^(job|revision|fix) ready", re.I)
TAB_OF = {"new": "new", "building": "doing", "ready_to_review": "doing", "in_review": "strat_review", "lead_review": "lead_review",
          "strat_review": "strat_review", "in_revision": "revision",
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
        ctx["notes_working"] = {K.label_of(r.get("project") or r.get("title"), r.get("code")): True for r in eng.notes_view()
                                if r.get("state") == "working" and r.get("code")}
        ctx["preps_working"] = {K.label_of(p.get("title"), p.get("code")): True for p in eng.preps_view()
                                if p.get("state") == "working" and p.get("code")}
    except Exception:
        pass
    try:
        ctx["builds"] = {K.label_of(b.get("title"), b.get("code")): b for b in eng.builds_view() if b.get("code")}
    except Exception:
        pass
    try:
        ctx["revisions"] = {K.label_of(r.get("title"), r.get("code")): r for r in eng.revision_view() if r.get("code")}
    except Exception:
        pass
    try:
        ctx["started"] = eng.started_codes(pj)     # {label: the newest Start request}
    except Exception:
        pass
    try:                                   # videos peeak. saw posted on Frame.io before Notion's Status caught up
        ctx["posted"] = eng.posted_view()
    except Exception:
        ctx["posted"] = {}
    # jobs worked in their own Claude tab with no Start request (sent from a mother tab; 2026-12-05, CR-056 stayed "Not
    # started" after its tab finished it): the tab's claim (tools\job_tab.py claim) and AI jobs finished (POST
    # /api/ai/finished, or peeak.'s own run) count, and so does a ready ping from the last READY_NEW_DAYS (decide())
    ctx["tab_claims"] = {}
    try:
        cdir = getattr(eng, "CLAIMS", None)
        for n in (os.listdir(cdir) if cdir and os.path.isdir(cdir) else []):
            p = os.path.join(cdir, n)
            c = _jload(p, {}) or {}
            if n.endswith(".json") and c.get("owner") == "tab" and time.time() - os.path.getmtime(p) < TAB_CLAIM_H * 3600:
                ctx["tab_claims"][K.label_of(c.get("title"), c.get("code") or n[:-5])] = c
    except Exception:
        pass
    ctx["ai_done"] = {}
    try:
        import peeak_ai
        for k, a in (peeak_ai.state().get("jobs") or {}).items():
            if a.get("state") == "done" and (a.get("ended") or a.get("updated")):
                ctx["ai_done"][K.label_of(a.get("title") or a.get("folder"), a.get("code") or k)] = str(a.get("ended") or a.get("updated"))
    except Exception:
        pass
    ctx["fresh_after"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - READY_NEW_DAYS * 86400))
    ctx["feed"] = (_jload(notifications, {}) or {}).get("items") or []
    try:
        for h in (eng.history().get("jobs") or {}).values():
            ev = [e.get("at") or "" for e in h.get("events") or []
                  if e.get("field") == "status" and str(e.get("to") or "").lower() == "in revision"]
            lb = K.label_of(h.get("title"), h.get("code"))
            if ev and lb:
                ctx["since_revision"][lb] = max([max(ev), ctx["since_revision"].get(lb, "")])
    except Exception:
        pass
    ctx["job_folder"] = getattr(pc, "job_folder", lambda code, title=None: None)    # (code, title): only the title's batch's
    if previews and os.path.isdir(previews):
        for n in os.listdir(previews):
            ip = os.path.join(previews, n, "index.json")
            lb = K.label(n)                            # "batch44|CR-036": one newest project per job, never per code
            if lb and os.path.isfile(ip):
                mt = os.path.getmtime(ip)
                if lb not in ctx["projects"] or mt > ctx["projects"][lb][0]:
                    ctx["projects"][lb] = (mt, n)
    ctx["has_project"] = lambda name: bool(name and previews and os.path.isfile(os.path.join(previews, name, "index.json")))
    return ctx


def _feed_mine(i, code, title):
    """A feed item (a ping: "job" = its code, "project" = the preview project) is this job's: same code, and same batch when
    both the project and the job's title name one."""
    return K.match(K.label_of(i.get("project"), i.get("job")), title, code)


def _folder(ctx, code, title):
    jf = ctx.get("job_folder") or (lambda c, t=None: None)
    try:
        return jf(code, title)
    except TypeError:                          # a one-argument job_folder (older callers, tests)
        return jf(code)


def ready_of(code, kind, ctx, title=None):
    """{"at", "project", "what"} when the job is done and waits for the user's review, else None. A build: its
    HANDOVER.json. A revision: a "Job / Revision / Fix ready" ping after the job last went In Revision, and after its last
    new-comments ping or question (those make an older "ready" stale). title: the job's Notion name, for its batch."""
    feed = ctx.get("feed") or []
    since = ""
    if kind == "revision":
        since = K.find(ctx.get("since_revision"), title, code, "")
        later = [str(i.get("at") or "") for i in feed if _feed_mine(i, code, title) and (i.get("level") == "ask" or
                 (i.get("level") == "new" and "comment" in str(i.get("title") or "").lower()))]
        since = max([since] + later)
    cands = []
    hs, lb = ctx.setdefault("handover", {}), K.label_of(title, code)
    hand = hs[lb] if lb in hs else hs.get(code)      # cached per job; a bare code key: a handover given by code (tests)
    if lb not in hs and code not in hs:
        folder = _folder(ctx, code, title)
        hand = _jload(os.path.join(folder, "_analysis", "studio", "HANDOVER.json"), None) if folder else None
        hs[lb] = hand
    if isinstance(hand, dict) and hand.get("at") and str(hand["at"]) > since:
        cands.append({"at": str(hand["at"]), "project": hand.get("project"), "what": "build"})
    for i in feed:
        if _feed_mine(i, code, title) and i.get("level") == "done" and READY_RX.match(str(i.get("title") or "")) and str(i.get("at") or "") > since:
            cands.append({"at": str(i.get("at")), "project": i.get("project"), "what": "revision" if kind == "revision" else "build"})
    ai_at = K.find(ctx.get("ai_done"), title, code)   # an AI job finished (by peeak.'s run, or its tab via /api/ai/finished)
    if ai_at and kind != "revision" and ai_at > since:
        cands.append({"at": ai_at, "project": None, "what": "build"})
    until = ctx.get("until")                   # ignore a "ready" dated after now (a wrong clock; a replay of the past)
    if until:
        cands = [c for c in cands if c["at"] <= until]
    if not cands:
        return None
    rd = max(cands, key=lambda c: c["at"])
    p = rd.get("project")
    if not p or not (ctx.get("has_project") or (lambda n: False))(p):
        p = (K.find(ctx.get("projects"), title, code) or (0, None))[1]
    return dict(rd, project=p) if p else None


def started_ping(code, ctx, title=None):
    """When this job's tab said "Job started · <code>" (notify.py --level start; BETA 0.05 PR-STUDIO-01 step 11, OPTIMUM PRIDE
    CLAUDE.md) in the last START_PING_DAYS, newest first; else None. The pot already showed these (peeak_cooking.chat_builds);
    the tabs now read the same ping."""
    cut = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - START_PING_DAYS * 86400))
    ats = [str(i.get("at") or "") for i in ctx.get("feed") or []
           if i.get("level") == "start" and i.get("src") != "peeak" and str(i.get("title") or "").lower().startswith("job started")
           and _feed_mine(i, code, title) and str(i.get("at") or "") >= cut]
    until = ctx.get("until")
    ats = [a for a in ats if not until or a <= until]
    return max(ats) if ats else None


def decide(j, ctx):
    """The record for one job from the list (j has "code" and "kind", the tab Notion's Status gives) and the sources."""
    code, kind, title = j.get("code"), j.get("kind"), j.get("title")
    b = K.find(ctx.get("builds"), title, code)          # this job's (batch + code), never another batch's of the same code
    r = K.find(ctx.get("revisions"), title, code)
    st = K.find(ctx.get("started"), title, code)
    posted = K.find(ctx.get("posted"), title, code)
    rec = {"phase": None, "tab": kind, "needs_you": None, "ready": None, "started": None, "build": None, "revision": None,
           "work": None, "label": None}
    if kind in ("new", "doing") and posted is not None:
        kind = "lead_review"                     # posted on Frame.io: in review now (the lead editor first), Notion catches up
        rec["posted"] = posted
    if b:
        rec["build"] = {"state": b.get("state"), "project": b.get("project"), "step": b.get("step")}
    in_engine = bool(b and (b.get("state") in ("working", "done") or (b.get("manual") and b.get("state") == "queued")))
    if kind == "new" and code and not (in_engine or st):
        # worked in its own Claude tab without a Start request (a mother tab sent it, 2026-12-05): its claim, or a recent
        # "ready" (HANDOVER.json, a Job ready ping, /api/ai/finished), moves it on while Notion still says Not started
        claim = K.find(ctx.get("tab_claims"), title, code)
        rd = ready_of(code, "doing", ctx, title)
        if rd and rd["at"] < (ctx.get("fresh_after") or ""):
            rd = None
        began = started_ping(code, ctx, title)  # its tab's "Job started · <code>" ping: Working on from the start, not
        if rd or claim or began:                # only once it's done (2026-12-05: CR-056 sat in New, no pot, the whole build)
            st = {"status": "done" if rd else "taken", "at": rd["at"] if rd else (claim or {}).get("at") or began, "via": "tab"}
    if kind in ("new", "doing") and (in_engine or st):   # once it's further along, Start is history
        rec["started"] = {"by": "engine" if in_engine else "tab",
                          "status": (st or {}).get("status"), "at": (st or {}).get("at") or (b or {}).get("queued_at")}
    if kind == "new":
        if rec["started"]:
            kind = "doing"                       # Start pressed (or the engine took it): Working on, even while Notion says Not started
        elif b and b.get("state") == "failed":
            rec["needs_you"] = b.get("step") or "the background build stopped"
    if kind == "doing":
        rec["ready"] = ready_of(code, "doing", ctx, title) if code else None
        rec["phase"] = "ready_to_review" if rec["ready"] else "building"
        if b and b.get("state") == "failed" and not rec["ready"]:
            rec["needs_you"] = b.get("step") or "the build stopped"
    elif kind == "revision":
        if r:
            rec["revision"] = {"state": r.get("state"), "step": r.get("step")}
        rec["ready"] = ready_of(code, "revision", ctx, title) if code else None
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
        rec["phase"] = {"review": "strat_review", "upload": "ready_for_upload", "uploaded": "uploaded"}.get(kind, kind)
    rec["tab"] = TAB_OF.get(rec["phase"], kind)
    # Working on holds everything being worked on now, with what kind of work it is (the user, 2026-11-25: "put everything
    # that's being worked on in the working on tab with what type of job it is ... a fresh video or a revision")
    work = None
    if b and b.get("state") == "working":
        work = "New video"
    elif K.find(_as_map(ctx.get("preps_working")), title, code):
        work = "New video · prepping"
    elif r and r.get("state") == "working":
        work = "Revision"
    elif K.find(_as_map(ctx.get("notes_working")), title, code):
        work = "Revision · your notes"
    if work:
        rec["tab"], rec["work"] = "doing", work
    rec["label"] = notion_label(j)
    return rec


def _as_map(x):
    """A set of keys (older callers) or a {key: True} map: a map."""
    return x if isinstance(x, dict) else {k: True for k in (x or ())}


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
        title = it.get("title") if K.code(it.get("title")) == K.code(code) else it.get("project")   # its batch, when it has one
        r = decide({"code": code, "kind": what, "title": title}, ctx)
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
    ready / started / build / revision when there are any. Returns {job key (peeak_key.label_of): record}."""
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
            out[K.label_of(j.get("title"), j["code"])] = rec
    return out
