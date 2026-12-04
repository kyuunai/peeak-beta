r"""The Control panel (2026-11-23, user: "do the one control place"): ONE place in peeak. for what needs you, what's ready
for you, and what's working, each with its action. Before, these were spread over the top banner, the bell, the nudges,
the Standing answers tab, the Review highlights, the export strip, the batch panel and the morning card.

build() is pure: review_server's /api/control gathers the inputs (the engine's status and questions, the job records,
the export/post/batch jobs, the pot's items, the pings) and this turns them into three lists of items:

    {"id", "icon", "code", "title", "text", "actions": [{"label", "do", ...}], ...}

"do" tells the page what a button does: resume | answer | review | open | tab | setup | post_uploaded | post_folder |
batch | night_seen. Items the user already handled on this PC (a Review opened, a run dismissed) are filtered by the page,
which keeps its own seen-list, so the server stays stateless.
"""


EXPORTS = False   # peeak.'s export / Approve & post / batch export are set aside (user, 2026-11-23); True brings their items back


def _short(t, n=220):
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[: n - 1] + "…"


def _ai_items(ai):
    """AI jobs (peeak_ai.py): a quote to approve, the check gate, a stop, running steps, a finished video."""
    needs, ready, working = [], [], []
    for j in ai or []:
        st, code, q = j.get("state"), j.get("code"), j.get("quote") or {}
        base = {"code": code, "ai_key": j.get("key")}
        if j.get("in_tab") and st != "done":   # the job's own tab is finishing it (CR-108, 2026-11-28): no Go on here meanwhile
            working.append(dict(base, id=f"ai|{j['key']}|tab", icon="🤖", title=f"AI · {code}",
                                text=f"Being finished in {j['in_tab']}: peeak. waits, and shows it done when the tab hands over its videos",
                                actions=[{"label": "Open folder", "do": "ai_folder"}] if j.get("folder") or q.get("folder") else []))
            continue
        if st == "quoted":
            cr, bal = q.get("credits"), q.get("balance")
            redo = q.get("redo_credits") or 0
            warn = ""
            if q.get("covered") is False:     # say it plainly (OPTIMUM PRIDE review, 2026-11-23), never a quietly smaller cap
                warn += f"\n⚠ The balance ({bal:g}) doesn't cover the whole job (about {q.get('needed'):g} with redos): top up first, or a smaller cap may stop it half way."
            if q.get("open_points"):          # 2026-11-27: a priced quote with points to confirm; Approve says yes to them
                warn += f"\n❓ Open points (Approve means yes to the plan as quoted; Decline to change it first): {q['open_points']}"
            if q.get("voices_needed"):
                warn += ("\n🎙 Make these voices in ElevenLabs first, and put the recordings in the job's VO folder"
                         + (f" ({q['folder']}\\VO)" if q.get("folder") else "") + ", one file per line: " + "; ".join(q["voices_needed"]))
            needs.append(dict(base, id=f"ai|{j['key']}|quoted|{j.get('updated')}", icon="🤖", title=f"{code} · AI quote: about {cr:g} credits" if cr else f"{code} · AI quote",
                              text=(q.get("summary") or "") + (f" · + about {redo:g} for redos" if redo else "") + (f" · balance now {bal:g}" if bal is not None else "") + warn,
                              cap=q.get("suggested_cap") or round(((cr or 0) + redo) * 1.1), balance=bal,
                              actions=[{"label": "Approve", "do": "ai_approve"}, {"label": "Open the plan", "do": "ai_folder"}, {"label": "Decline", "do": "ai_decline"}]))
        elif st == "refs_ready":
            r = j.get("refs") or {}
            hooks = [h for h in (r.get("hooks") or []) if isinstance(h, str)]
            needs.append(dict(base, id=f"ai|{j['key']}|gate|{j.get('updated')}", icon="🖼", title=f"{code} · AI references ready (check gate)",
                              text=f"{r.get('refs') or '?'} references · spent {j.get('spent') or 0:g} of your {j.get('cap') or 0:g} cap"
                                   + (f" · the rest is about {r['rest_credits']:g}" if isinstance(r.get("rest_credits"), (int, float)) else "")
                                   + (" · the shot list is in CONSISTENCY_LOCK.md" if r.get("lock_file") else "")
                                   + ("".join(f"\nHook {i + 1}: {_short(h, 160)}" for i, h in enumerate(hooks[:5]))),
                              actions=[{"label": "Go on", "do": "ai_go"}, {"label": "Open folder", "do": "ai_folder"}, {"label": "Stop", "do": "ai_decline"}]))
        elif st == "failed":
            again = "video" in j and (j.get("refs") or {}).get("ok")    # the video run stopped: fix what it says, then go on again
            needs.append(dict(base, id=f"ai|{j['key']}|failed|{j.get('updated')}", icon="🤖", title=f"{code} · AI job stopped", dismiss=True,
                              text=_short(j.get("step")) + (f" · spent {j.get('spent'):g}" if j.get("spent") else "")
                                   + (" · fix what it says, then Go on again (what's made stays)" if again else ""),
                              actions=([{"label": "Go on again", "do": "ai_go"}] if again else [])
                                      + ([{"label": "Open folder", "do": "ai_folder"}] if j.get("folder") or q.get("folder") else [])))
        elif st in ("quoting", "refs", "generating"):
            working.append(dict(base, id=f"ai|{j['key']}|{st}", icon="🤖", title=f"AI · {code}", text=_short(j.get("step")),
                                actions=[{"label": "Open folder", "do": "ai_folder"}] if st != "quoting" else []))
        elif st == "done":
            ready.append(dict(base, id=f"ai|{j['key']}|done|{j.get('updated')}", icon="🎬", title=f"{code} · AI video ready", dismiss=True,
                              text=f"{len(j.get('files') or [])} video(s) in its FULL folder"
                                   + (" · finished in its own Claude tab · peeak.'s own runs spent about" if j.get("finished_in") == "tab" else " · spent about")
                                   + f" {j.get('spent') or 0:g} credits",
                              actions=[{"label": "Open folder", "do": "ai_folder"}]))
    return needs, ready, working


def build(status, questions, jobs, runs, cooking, feed, night=None, ai=None, stopped=None, speed=None, diag=None):
    """status = peeak_engine.status_view(); questions = peeak_engine.questions(); jobs = the job list with records
    (peeak_record.attach); runs = {"export"|"post"|"batch": job_view}; cooking = the pot's items; feed = the newest pings;
    night = peeak_engine.night_view(); speed = peeak_engine.notes_times() (how long each fix round took)."""
    s = (status or {}).get("settings") or {}
    needs, ready, working = [], [], []

    # ---------- needs you ----------
    if s.get("paused"):
        needs.append({"id": "paused", "icon": "⏸", "title": "peeak. is paused",
                      "text": "Nothing runs by itself: no Notion checks, builds, fixes, Frame.io auto-fix or phone answers.",
                      "actions": [{"label": "Resume", "do": "resume"}]})
    if (status or {}).get("frameio_reader") is False:   # A1 (2026-11-24): started without its window
        needs.append({"id": "no_reader", "icon": "🚨", "title": "peeak. can't read Frame.io",
                      "text": "It was started without its window (the server alone), so no Frame.io comment is read and no fix "
                              "starts. Quit peeak. from the tray and open it from the desktop shortcut.", "actions": []})
    beat = (status or {}).get("beat") or {}
    if beat.get("stalled"):                           # fix #6 (2026-11-25): the engine never stops silently
        needs.append({"id": "engine_stalled", "icon": "🚨", "title": "peeak.'s engine stopped",
                      "text": f"Its last beat was {beat.get('age_s')} s ago (at the step {beat.get('step') or '?'}): nothing runs by "
                              "itself. Quit peeak. from the tray and open it again.", "actions": []})
    for name, f in sorted((beat.get("failing") or {}).items()):
        needs.append({"id": f"engine_{name}", "icon": "⚠", "title": f"peeak.'s engine: the {name.replace('_', ' ')} step keeps failing",
                      "text": f"{f.get('n')} beats in a row since {str(f.get('since') or '')[11:16]}: {_short(f.get('error'), 160)}. "
                              "The other steps still run.", "actions": []})
    if ((status or {}).get("usage") or {}).get("limited"):
        needs.append({"id": "usage", "icon": "⏳", "title": "Claude's usage limit is reached",
                      "text": "Background work waits until it resets" + (f" (about {status['usage']['reset']})"
                              if status["usage"].get("reset") else ", checked every 15 min") + "; nothing is lost.", "actions": []})
    if (status or {}).get("work") and (status or {}).get("capcut_open"):
        needs.append({"id": "capcut", "icon": "⚠", "title": "Close CapCut",
                      "text": "peeak. is working on a job: CapCut open can overwrite it.", "actions": []})
    asked = set()
    for q in questions or []:
        asked.add(q.get("code"))
        needs.append({"id": f"q|{q.get('kind')}|{q.get('key')}", "icon": "✋", "code": q.get("code"), "title": f"{q.get('code')} · Claude needs you",
                      "text": _short(q.get("question"), 600), "options": q.get("options") or [], "answer": {"kind": q.get("kind"), "key": q.get("key")},
                      "job_title": q.get("title"), "actions": [{"label": "Answer", "do": "answer"}]})
    for x in stopped or []:              # stopped by peeak. closing, a crash or a limit: one click runs it again
        asked.add(x.get("code"))
        needs.append({"id": f"stop|{x['kind']}|{x['key']}|{x.get('ended')}", "icon": "⟲", "code": x.get("code"),
                      "title": f"{x.get('code')} · {'fix' if x['kind'] == 'revision' else 'build'} stopped", "text": _short(x.get("step")),
                      "rerun": {"kind": x["kind"], "key": x["key"]}, "actions": [{"label": "Run again", "do": "rerun"}]})
    for j in jobs or []:
        if j.get("needs_you") and j.get("code") not in asked:
            needs.append({"id": f"nu|{j['code']}", "icon": "❗", "code": j["code"], "title": f"{j['code']} · stopped",
                          "text": _short(j["needs_you"]), "actions": [{"label": "Show the job", "do": "tab", "tab": j.get("kind") or "doing", "code": j["code"]}]})
    for kind, name in (("export", "Export"), ("post", "Approve & post"), ("batch", "Batch export")):
        r = (runs or {}).get(kind)
        if r and r.get("state") == "failed":
            needs.append({"id": f"run|{kind}|{r.get('started')}", "icon": "✗", "code": r.get("project"), "title": f"{name} didn't finish",
                          "text": _short(((r.get("result") or {}).get("error")) or r.get("stage") or ""), "dismiss": True,
                          "actions": [{"label": "Open it", "do": "open", "project": r.get("project")}] if r.get("project") else []})

    # ---------- ready for you ----------
    for j in jobs or []:
        rd = j.get("ready")
        if rd and rd.get("project"):
            fixed = rd.get("what") == "revision" or j.get("phase") == "fixed"
            ready.append({"id": f"rv|{j['code']}|{rd.get('at')}", "icon": "✨", "code": j["code"], "seen_key": f"{j['code']}|{rd.get('at')}",
                          "title": f"{j['code']} · {'fix ready' if fixed else 'ready to review'}",
                          "text": f"{rd['project']} · {'fixed' if fixed else 'handed over'} {str(rd.get('at') or '')[5:16]}",
                          "actions": [{"label": "Review", "do": "review", "project": rd["project"]}]})
    p = (runs or {}).get("post") if EXPORTS else None   # exporting/posting set aside (user, 2026-11-23)
    if p and p.get("state") == "done":
        filed = list((p.get("filed") or {}).keys())
        ready.append({"id": f"post|{p.get('started')}", "icon": "⤓", "code": p.get("project"), "dismiss": True,
                      "title": f"{len(filed)} hook{'s' if len(filed) != 1 else ''} ready to upload",
                      "text": "Drag them into Frame.io (a revision goes on top of the old video), then press Uploaded.",
                      "actions": [{"label": "Uploaded", "do": "post_uploaded", "project": p.get("project")},
                                  {"label": "Open folder", "do": "post_folder"}]})
    b = (runs or {}).get("batch") if EXPORTS else None
    if b and b.get("state") != "running":
        left = [it for it in b.get("items") or [] if it.get("filed") and not it.get("uploaded")]
        if left:
            ready.append({"id": f"batch|{b.get('started')}", "icon": "⤓", "title": f"Batch export: {len(left)} job{'s' if len(left) != 1 else ''} to upload",
                          "text": ", ".join(it.get("code") or "" for it in left), "dismiss": True,
                          "actions": [{"label": "Show the batch", "do": "batch"}]})
    sm = (night or {}).get("summary")
    if sm and sm.get("rows") and (night or {}).get("seen") != sm.get("night"):
        ready.append({"id": f"night|{sm.get('night')}", "icon": "☀️", "title": "While you slept",
                      "text": f"{sm.get('built', 0)} ready to view" + (f", {sm['needs_you']} need you" if sm.get("needs_you") else "")
                              + (f", {sm['running']} still running" if sm.get("running") else ""),
                      "actions": [{"label": "Got it", "do": "night_seen"}]})
    found = [f for f in ((diag or {}).get("findings") or []) if f.get("level") in ("high", "medium")]
    if found:                                          # roadmap 1.4: the nightly self-check's morning summary
        ready.append({"id": f"diag|{diag.get('run')}", "icon": "🩺", "dismiss": True,
                      "title": f"peeak.'s morning check: {len(found)} thing{'s' if len(found) != 1 else ''} to look at",
                      "text": _short(" · ".join(f.get("what") or "" for f in found[:3]), 400), "actions": []})

    # ---------- working now ----------
    for it in cooking or []:
        if it.get("done") or it.get("failed"):
            continue
        working.append({"id": f"ck|{it.get('id')}", "icon": "🍳", "code": it.get("code"), "title": it.get("title") or it.get("code"),
                        "text": _short(it.get("needs_you") and f"Needs you: {it['needs_you']}" or it.get("text") or ""),
                        "step": it.get("step"), "of": it.get("of"), "progress": it.get("progress"), "eta_s": it.get("eta_s"),
                        "hold": bool(it.get("hold")), "team": it.get("team") or [], "live": it.get("live"),
                        "checklist": it.get("checklist") or [], "kind": it.get("kind"), "actions": [{"label": "Open", "do": "open", "project": it["project"]}] if it.get("project") else []})

    an, ar, aw = _ai_items(ai)
    aq = [j for j in s.get("ai_queue") or [] if isinstance(j, dict) and j.get("code")]
    aw += [{"id": f"aiq|{j['code']}", "icon": "⏳", "title": f"AI · {j['code']}", "actions": [],
            "text": f"Queued, {n} of {len(aq)}: its free quote starts by itself when the AI job before it is through (Setup ▸ AI jobs at once)"}
           for n, j in enumerate(aq, 1)]
    needs += an
    ready += ar
    working += aw

    recent = [{"title": _short(i.get("title"), 120), "text": _short(i.get("text"), 160), "level": i.get("level"), "at": i.get("at"),
               "code": i.get("job")} for i in (feed or [])[:6]]
    rows = [dict(r, min=round(r["secs"] / 60, 1)) for r in (speed or [])][::-1]          # roadmap 1.1: newest first
    mids = sorted(r["secs"] for r in rows)
    speed_out = {"rows": rows, "median_min": round(mids[len(mids) // 2] / 60, 1) if mids else None}
    return {"needs": needs, "ready": ready, "working": working, "recent": recent, "speed": speed_out,
            "counts": {"needs": len(needs), "ready": len(ready), "working": len(working)}}
