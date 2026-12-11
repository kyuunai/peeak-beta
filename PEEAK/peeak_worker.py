r"""peeak.'s own background Claude workers (PEEAK\ENGINE_PLAN.md: no Claude tab needed).

peeak. starts a headless Claude Code run (claude -p) for each judgement step: reading the job boards through the Notion
connector, turning revision notes into fixes, building. Each run is a separate process that ends when the step is done.
It uses the Claude account signed in on this PC (Setup ▸ Claude sign-in: the user signs in themselves in the browser;
peeak. never types or sees a password).

- find_claude(): a real claude.exe (on PATH, the standalone install ~\.local\bin, or the Claude desktop app's own copy,
  newest), else an npm install's cli.js, started with node (_argv); never the npm claude.cmd shim.
- auth(): signed in or not (claude auth status), cached for a minute.
- sign_in(): opens a console window running "claude auth login" (the browser opens; the user signs in there).
- run(prompt, ...): one headless run; returns {"ok", "text", "cost", "limited", "error", "secs", "session", "last_words",
  "timed_out", "resumed"} (helpers in the foreground, resumed once without its result line). Usage limits are
  spotted from Claude's own answer, so peeak. can pause and warn (the shared account's heads-up).
- WORKERS: what runs now, for the pot and the usage view; running() lists them, stop_all() stops them all when the user
  quits peeak. and says so (peeak_app.ok_to_quit).
"""
import glob, json, os, re, shutil, subprocess, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
BETA = os.path.dirname(HERE)
NOWIN = 0x08000000                   # CREATE_NO_WINDOW
NEWCON = 0x00000010                  # CREATE_NEW_CONSOLE
_AUTH = globals().get("_AUTH", {"at": 0, "res": None})
_EXE = globals().get("_EXE", {"at": 0, "path": None})
WORKERS = globals().get("WORKERS", {})                         # id -> {"what", "job", "started", "pid"}
_PROCS = globals().get("_PROCS", {})                           # id -> that run's process (stop_all)
_CLOSING = globals().get("_CLOSING", {"on": False})            # peeak. is quitting: no new run starts
_WLOCK = globals().get("_WLOCK", threading.Lock())
USAGE = globals().get("USAGE", {"limited": False, "since": None, "text": None, "runs": 0, "last_ok": None})
LIMIT_WORDS = re.compile(r"(?i)(usage limit|limit reached|out of (usage|credits)|hit your limit|5-hour limit|weekly limit|limit[^|\n]{0,40}\|\d{10})")
# (not "rate limit" or "try again in a moment": a per-minute throttle isn't the account's limit; review 2026-11-25)


def _vkey(p):
    m = re.search(r"claude-code[\\/](\d+)\.(\d+)\.(\d+)", p)
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def _is_exe(p):
    return bool(p) and p.lower().endswith(".exe") and os.path.isfile(p)


def _npm_claude(shim):
    """[node.exe, cli.js] for an npm install of Claude Code, as its claude.cmd shim starts it ("%dp0%\\node_modules\\...\\cli.js"
    %*, node.exe beside the shim or on PATH), or [the .exe the shim starts]; None when there's none."""
    d = os.path.dirname(shim)
    try:
        with open(shim, encoding="utf-8", errors="replace") as f:
            m = re.search(r'"%~?dp0%?\\([^"%]+)"\s*%\*', f.read())
    except OSError:
        m = None
    node = next((n for n in (os.path.join(d, "node.exe"), shutil.which("node.exe"),
                             os.path.join(os.environ.get("ProgramFiles") or r"C:\Program Files", "nodejs", "node.exe")) if _is_exe(n)), None)
    for t in ([os.path.normpath(os.path.join(d, m.group(1)))] if m else []) + [os.path.join(d, "node_modules", "@anthropic-ai", "claude-code", "cli.js")]:
        if _is_exe(t):
            return [t]
        if node and t.lower().endswith((".js", ".mjs", ".cjs")) and os.path.isfile(t):
            return [node, t]
    return None


def find_claude():
    # never a .cmd/.bat: cmd.exe cut the -p prompt at its first newline and dropped every flag after it (friends' bug report, 2026-12-01)
    if _EXE.get("argv") and time.time() - _EXE["at"] < 600 and os.path.isfile(_EXE["path"]):
        return _EXE["path"]
    la = os.environ.get("LOCALAPPDATA", "")
    app = sorted(glob.glob(os.path.join(la, "Claude-Data", "*", "claude-code", "*", "*", "claude.exe")), key=_vkey, reverse=True)
    real = os.environ.get("PEEAK_REAL_USERPROFILE")   # a test profile finds the program, not the sign-in; unset in a normal run
    users = [os.path.expanduser("~")] + ([real] if real else [])   # (2026-12-04 audit: os.environ[...] raised KeyError there)
    exe = next((c for c in [shutil.which("claude.exe")] + [os.path.join(u, ".local", "bin", "claude.exe") for u in users] + app if _is_exe(c)), None)
    shims = [shutil.which("claude.cmd"), os.environ.get("APPDATA") and os.path.join(os.environ["APPDATA"], "npm", "claude.cmd")]
    argv = [exe] if exe else next((a for a in (_npm_claude(s) for s in shims if s) if a), None)
    _EXE.update(path=argv[-1] if argv else None, argv=argv, at=time.time())
    return _EXE["path"]


def _argv(exe):
    """The start of the command line for find_claude()'s answer: node.exe first for an npm install's cli.js."""
    a = _EXE.get("argv")
    return list(a) if a and a[-1] == exe else [exe]


def auth(force=False):
    if not force and _AUTH["res"] and time.time() - _AUTH["at"] < 60:
        return _AUTH["res"]
    exe = find_claude()
    if not exe:
        res = {"found": False, "signed_in": False, "detail": "Claude Code isn't installed on this PC"}
    else:
        try:
            r = subprocess.run(_argv(exe) + ["auth", "status", "--json"], capture_output=True, timeout=40, creationflags=NOWIN, cwd=BETA)
            d = json.loads((r.stdout or b"{}").decode("utf-8", "replace") or "{}")
            acct = d.get("account") if isinstance(d.get("account"), dict) else {}
            email = d.get("email") or d.get("emailAddress") or acct.get("email") or acct.get("emailAddress")
            org = d.get("orgName") or d.get("organizationName") or acct.get("orgName") or acct.get("organizationName")
            plan = d.get("subscriptionType") or acct.get("subscriptionType")
            who = " as " + email if email else ""
            res = {"found": True, "signed_in": bool(d.get("loggedIn")), "method": d.get("authMethod"),
                   "expires": d.get("loginExpiresAt"), "exe": exe, "email": email, "org": org, "plan": plan,
                   "detail": ("Signed in" + who + (f" ({plan})" if plan else (f" ({d.get('authMethod')})" if d.get("authMethod") not in (None, "none") else ""))
                              + " · uses this PC's Claude account") if d.get("loggedIn")
                             else "Not signed in: press Sign in to Claude"}
        except Exception as e:
            res = {"found": True, "signed_in": False, "exe": exe, "detail": f"Couldn't ask Claude: {e.__class__.__name__}"}
    _AUTH.update(res=res, at=time.time())
    _follow_account(res)
    return res


def _follow_account(res):
    """peeak. always uses whichever Claude account is signed in on this PC (Claude Code's own login). When that account
    changes (Setup ▸ Switch Claude account, or `claude auth login` anywhere on the PC), a usage limit noted on the old
    account no longer applies: the flag clears so the waiting work tries again on the new account (run() sets it again
    if the new account is limited too). User, 2026-11-26: "sync automatically with the current claude account"."""
    if not res.get("signed_in"):
        return
    key = res.get("email") or res.get("org") or None
    if not key:
        return
    seen = _AUTH.get("account")
    _AUTH["account"] = key
    if seen and seen != key:
        _AUTH["switched"] = {"from": seen, "to": key, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
        if USAGE.get("limited"):
            USAGE.update(limited=False, reset_t=None, cleared=time.strftime("%Y-%m-%d %H:%M:%S"), cleared_by="account switched")


def sign_in():
    """A console window with "claude auth login": Claude opens the browser, the user signs in there, the window closes."""
    exe = find_claude()
    if not exe:
        return {"ok": False, "error": "Claude Code isn't installed on this PC"}
    # claude itself in its own console window (a cmd /c wrapper lost its quotes, 2026-11-22): it opens the browser, waits
    # for the sign-in there, then ends and the window closes
    subprocess.Popen(_argv(exe) + ["auth", "login", "--claudeai"], creationflags=NEWCON, cwd=BETA)
    _AUTH["at"] = 0
    return {"ok": True}


def switch_account():
    """Setup ▸ Switch Claude account: signs this PC's Claude Code out, then opens the same sign-in window as sign_in(),
    so the user picks the account in the browser. It's the one Claude Code login on this PC, so the Claude sessions
    (BETA-01, OPTIMUM PRIDE) move to the new account too. peeak. never sees a password."""
    exe = find_claude()
    if not exe:
        return {"ok": False, "error": "Claude Code isn't installed on this PC"}
    with _WLOCK:
        busy = [v.get("what") for v in WORKERS.values()]
    if busy:
        return {"ok": False, "error": "Claude is working on " + ", ".join(str(b) for b in busy[:3])
                + ": switch when it's done, so that work isn't cut off"}
    try:
        subprocess.run(_argv(exe) + ["auth", "logout"], capture_output=True, timeout=40, creationflags=NOWIN, cwd=BETA)
    except Exception as e:
        return {"ok": False, "error": f"Couldn't sign out of Claude: {e.__class__.__name__}"}
    _AUTH["at"] = 0
    return sign_in()


# A headless run ends the moment Claude ends its turn, and helpers (Agent) still running in the background are stopped
# about 10 min later: CR-007's two notes rounds on 2026-11-25 launched their strategist + quality checker, wrote "waiting on
# them" and ended, so neither round printed its ENGINE_RESULT (peeak. self-diagnosis, fix #1). So every run starts with
# background tasks off (each Agent call then returns its result), the prompt says so, and a run that still ends without
# its result line is resumed once to finish.
FOREGROUND_ENV = {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}
# Everything Claude Code (the ecc plugin) stays out of peeak.'s own runs: it adds ~50k tokens to every session (user,
# 2026-11-27: "keep it out" of the background workers). A --settings value beats the user's enabledPlugins for this run only.
WORKER_SETTINGS = json.dumps({"enabledPlugins": {"ecc@ecc": False}})
HEADLESS_NOTE = ("\n\npeeak.'s headless run: helpers (the Agent tool: editor, strategist, quality checker) run in the foreground "
                 "here, so each call returns its result; wait for it. Helpers that don't need each other's result (the "
                 "strategist and the quality checker on a fixed project) go in ONE message, two Agent calls side by side: then "
                 "they run at the same time (one after the other doubles the wait). Never end your turn while anything is still running or "
                 "unchecked: the run ends when you stop, and every helper still running is stopped with it. A long command (a "
                 "render, a download) gets the Bash timeout 600000; if it still times out, run it again (review_render.py reuses "
                 "the frames it already made). End with the {marker} line.")
FINISH_PROMPT = ("peeak.: your run ended before it printed its {marker} line{last}. Any helper that was still running then was "
                 "stopped, so its result is lost. Finish the round now, in this run: re-run only the checks that didn't come "
                 "back (helpers run in the foreground: wait for each result), reply on any note you haven't answered, change "
                 "nothing the notes didn't ask for, then print the {marker} line exactly as asked.")
FINISH_MIN_S = 300                   # no resume with less than 5 min of the run's time left


def run(prompt, what="work", job=None, cwd=None, model=None, tools=None, timeout=1800, on_line=None, extra=None, finish=None,
        env=None):
    """One headless Claude run. tools = the tools it may use without asking (e.g. ["Read", "Bash(python:*)"]); nothing
    else runs. finish = the result marker the run must end with ("ENGINE_RESULT"): the prompt gets the headless note and
    a run that ends without the marker is resumed once to finish. Returns {"ok", "text", "cost", "limited", "error",
    "secs", "session", "last_words", "timed_out", "resumed"}."""
    exe = find_claude()
    if not exe:
        return {"ok": False, "error": "Claude Code isn't installed on this PC", "limited": False}
    if not auth().get("signed_in"):
        return {"ok": False, "error": "Claude isn't signed in on this PC (Setup ▸ Sign in to Claude)", "limited": False}
    opts = ["--settings", WORKER_SETTINGS]
    if model:
        opts += ["--model", model]
    if tools:
        opts += ["--allowedTools", ",".join(tools)]
    opts += list(extra or [])
    if finish:
        prompt += HEADLESS_NOTE.format(marker=finish)
    res = _once(exe, ["-p", prompt] + opts, what, job, cwd, timeout, on_line, env)
    if not _needs_finish(res, finish, timeout):
        return res
    last = (res.get("last_words") or "").strip().replace("\n", " ")
    more = _once(exe, ["-p", FINISH_PROMPT.format(marker=finish, last=f' (your last words: "{last[:200]}")' if last else ""),
                       "--resume", res["session"]] + opts, what, job, cwd, timeout - res.get("secs", 0), on_line, env)
    more["secs"] = round(res.get("secs", 0) + more.get("secs", 0), 1)
    more["cost"] = (res.get("cost") or 0) + (more.get("cost") or 0) if (res.get("cost") or more.get("cost")) else None
    more["resumed"], more["first_last_words"] = True, res.get("last_words")
    return more


def kill_tree(p):
    """Stop a run and everything it started (self-diagnosis 2026-11-25, fix #7). p.kill() stopped claude.exe alone: its
    Bash commands, renders and helpers ran on, still writing the project while the auto-retry started a second writer,
    and since they hold the run's output pipe, the read loop could wait on them for good. Since 2026-12-04 each run is in a
    job object of its own (peeak_proc.py), which ends every process in it, at any depth, even once the run itself has ended;
    a run started outside one falls back to taskkill /T."""
    import peeak_proc
    peeak_proc.kill(p)


def running():
    """The runs going now ({"what", "job", "started", "pid"}), without asking Claude anything (view() checks the sign-in)."""
    with _WLOCK:
        return [dict(v) for v in WORKERS.values()]


def stop_all():
    """peeak. is quitting and the user said to stop Claude's work: no new run starts, and every run going now stops with
    everything it started. Returns how many were stopped."""
    _CLOSING["on"] = True
    with _WLOCK:
        procs = list(_PROCS.values())
    for p in procs:
        kill_tree(p)
    return len(procs)


def _needs_finish(res, finish, timeout):
    # rc != 0: stopped from outside (taskkill, the user, 2026-11-26 "Stop them"): never resumed behind their back
    return bool(finish and finish not in (res.get("text") or "") and res.get("session") and not res.get("limited") and res.get("rc", 0) == 0
                and not res.get("timed_out") and timeout - (res.get("secs") or 0) >= FINISH_MIN_S)


def _once(exe, args, what, job, cwd, timeout, on_line, env_extra=None):
    argv = _argv(exe) + args[:2] + ["--output-format", "stream-json", "--verbose"] + args[2:]
    wid = f"{int(time.time()*1000)}-{os.urandom(3).hex()}-{what}"
    t0, text, cost, err, limited, sid, last, dead = time.time(), "", None, None, False, None, "", {"timed_out": False}
    env = dict(os.environ, **FOREGROUND_ENV, **(env_extra or {}))
    if _CLOSING["on"]:
        return {"ok": False, "error": "peeak. is closing", "limited": False}
    import peeak_proc
    try:
        p = peeak_proc.popen(argv, cwd=cwd or BETA, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             creationflags=NOWIN, env=env)
    except Exception as e:
        return {"ok": False, "error": f"Couldn't start Claude: {e}", "limited": False}
    # once Claude has ended, what it left running (a render, a Bash command) gets 20 s, then ends: it held the output pipe,
    # and the read below waited on it for good (2026-12-04)
    peeak_proc.reap(p, grace=20)
    with _WLOCK:
        WORKERS[wid] = {"what": what, "job": job, "started": t0, "pid": p.pid}
        _PROCS[wid] = p
        closing = _CLOSING["on"]
    if closing:                              # stop_all ran while this one started: it stops too
        kill_tree(p)

    def kill():
        dead["timed_out"] = True
        kill_tree(p)
    killer = threading.Timer(max(1, timeout), kill)
    killer.start()
    try:
        for raw in p.stdout:
            line = raw.decode("utf-8", "replace").strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if on_line:
                try:
                    on_line(ev)
                except Exception:
                    pass
            if ev.get("session_id"):          # the conversation's id: a follow-up can --resume it (Ask peeak., 2026-11-24)
                sid = ev.get("session_id")
            if ev.get("type") == "assistant":  # its last words: why a run that ends without a result stopped
                for c in (ev.get("message") or {}).get("content") or []:
                    if isinstance(c, dict) and c.get("type") == "text" and (c.get("text") or "").strip():
                        last = c["text"].strip()
            if ev.get("type") == "result":
                text = ev.get("result") or ""
                cost = ev.get("total_cost_usd")
                if ev.get("is_error"):
                    err = text or ev.get("terminal_reason") or "Claude reported an error"
        p.wait()
    finally:
        killer.cancel()
        peeak_proc.close(p)
        with _WLOCK:
            WORKERS.pop(wid, None)
            _PROCS.pop(wid, None)
    if err and LIMIT_WORDS.search(err):
        limited = True
    USAGE["runs"] += 1
    if limited:
        USAGE.update(limited=True, since=time.strftime("%Y-%m-%d %H:%M:%S"), since_t=time.time(), text=err[:300],
                     reset_t=_future(reset_at(err)))
    elif not err:
        USAGE.update(limited=False, last_ok=time.strftime("%Y-%m-%d %H:%M:%S"))
    return {"ok": not err and p.returncode == 0, "text": text, "cost": cost, "limited": limited, "error": err, "secs": round(time.time() - t0, 1),
            "session": sid, "last_words": last[-600:], "timed_out": dead["timed_out"], "resumed": False, "rc": p.returncode}


# The usage flag used to clear only after a run that worked, but nothing runs while it's set: one limit hit froze
# peeak. until a restart (self-diagnosis 2026-11-25, fix #3). Now it clears at the reset time Claude gave, and when
# there's none, a tiny probe (haiku, no tools) asks every 15 min.
PROBE_EVERY_S = 15 * 60
PROBE_PROMPT = "Reply with the single word OK."
_PROBE = globals().get("_PROBE", {"running": False})


def reset_at(text, now=None):
    """When Claude's limit message says it resets, as a time (seconds), or None: "…|1764000000", "resets 5pm",
    "resets at 3:30 AM (Asia/Manila)", "try again at 17:00", "try again in 2 hours", "in 45 minutes"."""
    s, t = str(text or ""), now or time.time()
    m = re.search(r"\|(\d{10})\b", s)
    if m:
        return float(m.group(1))
    m = re.search(r"(?i)\bin\s+((?:\d+\s*(?:hours?|hrs?|h|minutes?|mins?|m)\b[\s,]*(?:and\s+)?)+)", s)
    if m:
        pairs = re.findall(r"(?i)(\d+)\s*(hours?|hrs?|h|minutes?|mins?|m)\b", m.group(1))
        return t + sum(int(n) * (3600 if u.lower().startswith("h") else 60) for n, u in pairs)
    m = re.search(r"(?i)\b(?:resets?|again)\s+(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", s)
    if m:
        h, mi, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower()
        if ap == "pm" and h < 12:
            h += 12
        if ap == "am" and h == 12:
            h = 0
        if h > 23 or mi > 59 or (not ap and not m.group(2)):
            return None                  # "resets 5" alone is too vague to trust
        lt = time.localtime(t)
        r = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, h, mi, 0, 0, 0, -1))
        return r if r > t - 60 else r + 86400
    return None


def _future(rt):
    """A reset time only when it's ahead: a past one would clear the flag at once and the next run hit the limit again."""
    return rt if rt and rt > time.time() else None


def usage_check(now=None, probe=None):
    """Called every engine beat. While the usage flag is set: past the reset time it clears; with no reset time (or
    once it's past and Claude still says no), a probe runs in the background at most every PROBE_EVERY_S. Returns
    True when the flag cleared on this call."""
    if not USAGE.get("limited"):
        return False
    t = now or time.time()
    rt = USAGE.get("reset_t")
    if rt and t >= rt + 60:
        USAGE.update(limited=False, reset_t=None, cleared=time.strftime("%Y-%m-%d %H:%M:%S"), cleared_by="reset time")
        return True
    if rt and t < rt + 60:
        return False
    last = USAGE.get("probe_t") or USAGE.get("since_t") or 0
    if _PROBE["running"] or t - last < PROBE_EVERY_S:
        return False
    USAGE["probe_t"] = t

    def go():
        try:
            (probe or _probe)()
        finally:
            _PROBE["running"] = False
    _PROBE["running"] = True
    threading.Thread(target=go, name="peeak-usage-probe", daemon=True).start()
    return False


def _probe():
    """One tiny run; run() itself sets the flag again (limited) or clears it (it worked)."""
    res = run(PROBE_PROMPT, what="usage check", model="haiku", tools=[], timeout=120,
              extra=["--disallowedTools", "Bash,PowerShell,Agent,Task,Write,Edit,NotebookEdit,WebFetch,WebSearch,Read,Grep,Glob"])
    if not res.get("limited") and not res.get("error"):
        USAGE.update(cleared=time.strftime("%Y-%m-%d %H:%M:%S"), cleared_by="check")
    return res


def view():
    with _WLOCK:
        w = [dict(v, id=k, secs=int(time.time() - v["started"])) for k, v in WORKERS.items()]
    return {"auth": auth(), "workers": w, "usage": dict(USAGE)}
