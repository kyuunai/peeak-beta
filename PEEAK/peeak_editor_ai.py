r"""Ask peeak.: the AI editor inside peeak. (stage 1, 2026-11-23; user: "start making the video AI editor or an AI itself inside
Peak"). In the player you talk to it about the video on screen:

  Ask     a question about this moment or the edit ("why this B-roll here?", "is the caption late?"). Read-only: it looks at
          the job's files, the strategist's notes and peeak.'s memory, and answers. Nothing changes.
  Do it   a change, in plain words ("start this B-roll on the word mom", "cut the breath before 'and'"). It makes exactly that
          change in the job's CapCut project V1 in place, by BETA 0.05's fast lane (PR-STUDIO-04: quick_fix.py, the gate),
          re-renders peeak.'s previews, and says what it did. It asks one short question instead when the change is unclear.

Each run is one of peeak.'s own workers (no Claude tab), knows where you are (project, timeline, frame, what's on every track
there) and the job's persistent memory, and is remembered in it afterwards. One run per project at a time; "Do it" waits while
CapCut is open or while the engine is working on the same job. It is your own click, so it runs even while peeak. is paused.

The conversation is kept in previews\<project>\chat.json: {"messages": [{id, role: user|peeak, mode, text, at, state, live, tc,
timeline, frame, changed}]}. peeak.'s file watcher sees it change, so the page updates as the worker goes.
Later stages (the built-in editing engine): edits drawn straight into peeak.'s own timeline, CapCut only for the final export.
"""
import json, os, re, threading, time, uuid

import peeak_store

_RUNS = globals().get("_RUNS", {})           # project -> thread name, in this process
_LOCK = globals().get("_LOCK", threading.Lock())
MAX_TEXT = 1500


ASK_PROMPT = """You are peeak.'s AI editor, answering the user inside peeak.'s player (no chat history: everything you need is here).
The user is watching {project} · timeline {timeline} · {tc} (frame {frame}, {fps} fps). Job {code}; job folder: {folder}.
On every track at this frame: {context}
{memory}
Useful: the CapCut project and PEEAK\\previews\\{project}\\index.json (every clip, caption and frame), the job's _analysis folder
(BRIEF.md, words, cut lists, the studio rounds), this strategist's notes (tools\\strategist_notes.py profile --concept "{concept}"; the full Notion name if you find a fuller one),
and peeak.'s lessons (GET http://127.0.0.1:{port}/api/lessons).
Read only: change nothing, run nothing that writes. Answer the user's question in plain, short words (what, where, why), with
timecodes when they help. If the honest answer is "I'd change it", say what you would change, and that "Do it" makes the change.

The user asks: {text}"""

DO_PROMPT = """You are peeak.'s AI editor (no chat, no user to ask). The user, watching {project} · timeline {timeline} · {tc}
(frame {frame}, {fps} fps), asks for a change. Job {code}; job folder: {folder}.
On every track at this frame: {context}
{memory}
Make exactly the change the user asked for, nothing else, in the job's CapCut project V1 IN PLACE, the way BETA 0.05 PR-STUDIO-04
(the fast lane) says: tools\\quick_fix.py for trims and moves of up to 6 frames and caption/B-roll edge moves, the editor agent in
FIX mode in place for anything bigger; sync_check and the gate as the card says; then re-render peeak.'s previews of this
project. Trim-only for A-roll (never replace, swap or reorder A-roll clips); everything inside 4:5; keep the CapCut lock rules.
Never export, never upload, never Notion or Frame.io, never a new version (V1 only).
If the request is unclear, risky, or would need more than this one change, change NOTHING and ask one short question instead.
At the very end print exactly one line:
EDITOR_RESULT {{"ok": true|false, "changed": true|false, "summary": "<what you did, in one or two plain sentences>", "question": null or "<your question>"}}

The user asks: {text}"""


FOLLOW_ASK = """(Ask peeak., the same video, a follow-up: you already know this job from earlier in this conversation.)
The user is now at timeline {timeline} · {tc} (frame {frame}). On every track there: {context}
Read only: change nothing. Answer in plain, short words, with timecodes when they help.

The user asks: {text}"""


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def chat_file(pdir):
    return os.path.join(pdir, "chat.json")


def load(pdir):
    try:
        with open(chat_file(pdir), encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("messages"), list):
            return d
    except (OSError, ValueError):
        pass
    return {"messages": []}


def _save(pdir, d):
    """Replace chat.json as a whole (clear): through a temp file, retried while a reader holds the old one."""
    with peeak_store.locked(chat_file(pdir)):
        peeak_store.save(chat_file(pdir), d)


def _change(pdir, fn):
    """Change chat.json under both locks with a strict read: a file that is busy for a moment is left as it is (the change
    is skipped) instead of being read as empty and saved over the conversation."""
    try:
        with _LOCK, peeak_store.edit(chat_file(pdir), {"messages": []}) as d:
            if not isinstance(d.get("messages"), list):
                d["messages"] = []
            fn(d)
        return True
    except peeak_store.Busy:
        return False


def _update(pdir, mid, **kw):
    def go(d):
        for m in d["messages"]:
            if m.get("id") == mid:
                m.update(kw)
    _change(pdir, go)


def view(pdir, project):
    d = load(pdir)
    return {"messages": d["messages"][-60:], "busy": project in _RUNS}


def clear(pdir, project):
    if project in _RUNS:
        return {"ok": False, "error": "peeak. is still answering: wait for it to finish"}
    with _LOCK:
        _save(pdir, {"messages": []})
    return {"ok": True}


def parse(txt):
    i = (txt or "").rfind("EDITOR_RESULT")
    if i < 0 or "{" not in txt[i:]:
        return None
    try:
        out, _ = json.JSONDecoder().raw_decode(txt[txt.index("{", i):])
        return out if isinstance(out, dict) else None
    except ValueError:
        return None


def _ctx_text(ctx):
    bits = []
    for c in ctx or []:
        lab = str(c.get("label") or c.get("kind") or "")[:80]
        bits.append(f"{c.get('track_name') or c.get('track')}: {lab} (frames {c.get('a')}-{c.get('b')}"
                    + (f", source {c['source_time']} s" if c.get("source_time") is not None else "") + ")")
    return "; ".join(bits) or "(nothing)"


def ask(pdir, project, info, text, mode, run=None, blocked=None):
    """Start one AI editor run. info = {code, folder, timeline, frame, tc, fps, context, port}; blocked() returns a reason a
    "do" can't run now (CapCut open, the engine on this job) or None. run = peeak_worker.run (a stub in tests).
    Returns {"ok", "id"} at once; the answer lands in chat.json."""
    text = " ".join(str(text or "").split())[:MAX_TEXT]
    if not text:
        return {"ok": False, "error": "type what you want to ask or change"}
    if mode not in ("ask", "do"):
        return {"ok": False, "error": "mode is ask or do"}
    if mode == "do" and blocked:
        why = blocked()
        if why:
            return {"ok": False, "error": why}
    with _LOCK:
        if project in _RUNS:
            return {"ok": False, "error": "peeak. is still on your last message for this video"}
        _RUNS[project] = mode
        try:
            with peeak_store.edit(chat_file(pdir), {"messages": []}) as d:
                if not isinstance(d.get("messages"), list):
                    d["messages"] = []
                um = {"id": uuid.uuid4().hex[:8], "role": "user", "mode": mode, "text": text, "at": now(),
                      "timeline": info.get("timeline"), "frame": info.get("frame"), "tc": info.get("tc")}
                pm = {"id": uuid.uuid4().hex[:8], "role": "peeak", "mode": mode, "text": "", "at": now(), "state": "working",
                      "live": "Reading the project and the job's memory" if mode == "ask" else "Getting ready to change V1"}
                d["messages"] += [um, pm]
                d["messages"] = d["messages"][-200:]
        except peeak_store.Busy:
            _RUNS.pop(project, None)
            return {"ok": False, "error": "this video's chat file is busy (another program has it open): try again in a moment"}
    t = threading.Thread(target=_go, args=(pdir, project, info, text, mode, pm["id"], run), name=f"ask-{project[:30]}", daemon=True)
    t.start()
    return {"ok": True, "id": pm["id"]}


def _go(pdir, project, info, text, mode, mid, run):
    code = info.get("code")
    try:
        if run is None:
            import importlib, peeak_worker
            try:                                  # the newest peeak_worker (an update needs no restart), as review_server._fresh does
                m = os.path.getmtime(peeak_worker.__file__)
                if getattr(peeak_worker, "_mt", m) != m:
                    peeak_worker = importlib.reload(peeak_worker)
                peeak_worker._mt = m
            except OSError:
                pass
            run = peeak_worker.run
        mem, concept = "", info.get("title") or ""
        try:
            import peeak_memory
            mem = peeak_memory.digest(code) if code else ""
            concept = concept or (peeak_memory.job(code).get("title") if code else "") or ""
        except Exception:
            pass
        if not concept:        # the job folder's name, else the batch and code from the project name
            concept = os.path.basename(str(info.get("folder") or "")) or \
                ((re.match(r"(Batch\s*\d+_(?:CR|C)-\d+)", project or "") or [None, code or ""])[1])
        fields = dict(project=project, timeline=info.get("timeline"), tc=info.get("tc"), frame=info.get("frame"), fps=info.get("fps"),
                      code=code or "?", folder=info.get("folder") or "(not found)", context=_ctx_text(info.get("context")),
                      memory=(mem + "\n") if mem else "", text=text, port=info.get("port") or 8765, concept=concept)
        last = {"t": 0}

        def on(ev):                                   # the worker's live step, at most every 1.5 s
            if ev.get("type") != "assistant" or time.time() - last["t"] < 1.5:
                return
            for c in (ev.get("message") or {}).get("content") or []:
                if c.get("type") == "tool_use":
                    inp = c.get("input") or {}
                    what = inp.get("description") or inp.get("command") or inp.get("file_path") or inp.get("pattern") or ""
                    last["t"] = time.time()
                    _update(pdir, mid, live=f"{c.get('name')}: {str(what)[:110]}")
        sid = load(pdir).get("session")              # this video's conversation so far: a follow-up continues it (faster)

        def go(prompt, follow, **kw):
            """One run; with a conversation to continue, --resume it with the short follow-up prompt, and start fresh if
            Claude no longer has it."""
            base = list(kw.pop("extra", None) or [])
            if sid:
                r = run(follow, extra=base + ["--resume", sid], **kw)
                gone = re.search(r"(?i)no conversation|session.{0,20}not found", str(r.get("error") or r.get("text") or ""))
                if r.get("ok") or r.get("limited") or r.get("timed_out") or (mode == "do" and not gone):
                    return r               # a "do" that may have edited V1 already is never run again from the start
            return run(prompt, **(dict(kw, extra=base) if base else kw))
        if mode == "ask":
            res = go(ASK_PROMPT.format(**fields), FOLLOW_ASK.format(**fields), what="ask", job=code, model="sonnet", timeout=900,
                     on_line=on, tools=["Read", "Glob", "Grep", "Bash(python:*)"])
            _keep_session(pdir, res)
            ans = (res.get("text") or "").strip()
            ok = bool(res.get("ok") and ans)
            _update(pdir, mid, state="done" if ok else "failed", live=None, at=now(),
                    text=ans[-4000:] if ok else f"I couldn't answer: {res.get('error') or 'no answer came back'}"
                    + (" (Claude's usage limit is reached; try again after it resets)" if res.get("limited") else ""))
            _remember(code, "ask", f"Asked peeak. at {info.get('timeline')} {info.get('tc')}: {text} -> {ans[:300]}" if ok else "")
        else:
            do_prompt = DO_PROMPT.format(**fields)        # the change rules go in full every time, also on a follow-up
            res = go(do_prompt, do_prompt, what="edit", job=code, timeout=3600, on_line=on, extra=["--permission-mode", "auto"])
            _keep_session(pdir, res)
            out = parse(res.get("text") or "") or {}
            if out.get("question"):
                msg, st = "❓ " + str(out["question"]), "done"
            elif out.get("ok"):
                msg, st = ("✓ " if out.get("changed") else "") + str(out.get("summary") or "Done."), "done"
            else:
                msg, st = f"I couldn't make the change: {out.get('summary') or res.get('error') or 'see the job folder'}", "failed"
            _update(pdir, mid, state=st, live=None, at=now(), text=msg, changed=bool(out.get("changed")))
            _remember(code, "edit", f"Told peeak. at {info.get('timeline')} {info.get('tc')}: {text} -> {msg[:300]}")
    except Exception as e:
        _update(pdir, mid, state="failed", live=None, text=f"Something broke: {e.__class__.__name__}: {e}"[:300])
    finally:
        with _LOCK:
            _RUNS.pop(project, None)


def _keep_session(pdir, res):
    """Keep the conversation's id in chat.json, so the next message on this video continues it instead of starting over."""
    sid = (res or {}).get("session")
    if not sid:
        return
    _change(pdir, lambda d: d.__setitem__("session", sid))


def _remember(code, kind, text):
    if not (code and text):
        return
    try:
        import peeak_memory
        peeak_memory.record(code, kind, text)
    except Exception:
        pass
