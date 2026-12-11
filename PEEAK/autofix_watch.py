r"""Auto-fix watcher for peeak. (user, 2026-11-19: "when i make a comment and when i click enter it gets worked on
automatically instead of me waiting"; 2026-11-20 improvement 5: a "Send to Claude" button, so notes go in one round).
BETA 0.05 PR-BUILD-04 step 6.

usage: autofix_watch.py [--debounce <s>] [--port 8765] [--once]

The producer session runs this in the background while the player is in use. It never edits a project itself:
- Every few seconds it writes previews\_autofix_heartbeat.json, so the page can say "Claude is listening".
- Notes the user sent with "Send to Claude" (status "sent") are picked at once, in one round.
- Open notes go by themselves only where the project's Auto-send is on (previews\<project>\autofix.json "on";
  off by default since 2026-11-20): then it waits until the newest is --debounce seconds old (default L1
  review.autofix_debounce_s), so notes typed one after another go in the same round.
- Notes left "waiting" because CapCut was open come back once it closes.
- Picked notes are marked "queued" through the player's server; it prints one line "AUTOFIX {json}" and exits. Its exit
  wakes the session, which runs the fast lane or the studio loop on them (PR-STUDIO-04, PR-STUDIO-01 step 10), replies on
  each note, marks it done, and starts this watcher again.
- --once: check one time, print what it would pick, change nothing.
- peeak. 1.0.1 (2026-11-20): it also hands over the start screen's requests (PEEAK\requests\*.json, "waiting"):
  "Start job" and "Refresh the job list". The oldest is marked "taken", it prints one line "PEEAKREQ {json}" and exits;
  the session runs "next job" for that job code (or the new-job watch), then sets the file's status "done" or "failed"
  with a "reply". The port comes from PEEAK\port.json (the app writes it) unless --port is given.
- --kinds a,b (default start_job,refresh_jobs,picsio_search,setup): the request kinds this watcher takes ("setup" =
  peeak.'s Setup ▸ Ask Claude to set up: run the peeak-setup skill in BETA-01\.claude\skills).
  --requests-only: take requests only, never notes, with its own heartbeat (previews\_req_heartbeat_<kinds>.json).
- --mother clip|ai|all --tab "<name>" (2026-11-27, BETA 0.05 PR-BUILD-04 step 6 "Job tabs"): a mother tab's watcher, the
  tab peeak.'s Setup ▸ Claude tabs names for that kind of job (any name; one tab can be both, "all"). clip: clip starts,
  refresh, Pics.io searches, setup; ai: AI starts and AI clips. Never notes. Heartbeat
  previews\_req_heartbeat_mother_<role>.json with the tab's name. The mother opens each job in its own Claude tab (a card the
  user clicks once, under the mother tab in Claude's sidebar); no job runs in a mother tab.
"""
import glob, json, os, re, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PREVIEWS = os.path.join(HERE, "previews")
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
try:
    from brain_settings import S
except Exception:
    def S(key, default=None):
        return default

ARGS = sys.argv[1:]
DEB = float(ARGS[ARGS.index("--debounce") + 1]) if "--debounce" in ARGS else float(S("review.autofix_debounce_s", 20))
ONCE = "--once" in ARGS
REQ_DIR = os.path.join(HERE, "requests")
# which requests this watcher takes. --mother (user 2026-11-27: "make sure all jobs get their own claude work tabs instead
# of being run inside beta-01 and OPTIMUM PRIDE tabs"): the one Claude tab that opens a tab per job, clip or AI, takes every
# kind and never notes (peeak.'s engine and each job's own tab do those), with its own heartbeat. Without it: the clip-job
# kinds by default, or --kinds / --requests-only as before.
# Then (same day: "me and my friends can put whatever tab name we want as long as its existing in claude ... those tabs will
# work as the mother tabs for each type of job, either clip or ai"): --mother clip | ai | all, and --tab "<this tab's name>",
# which the heartbeat carries so peeak.'s Setup can check that the tab it names is the one listening.
MOTHER_KINDS = {"clip": ["start_job", "job_tab", "refresh_jobs", "picsio_search", "setup"], "ai": ["start_ai_job", "ai_clip", "job_tab"]}
MOTHER_KINDS["all"] = MOTHER_KINDS["clip"] + MOTHER_KINDS["ai"][:2]


def _arg(flag):
    i = ARGS.index(flag) + 1 if flag in ARGS else 0
    return ARGS[i] if 0 < i < len(ARGS) and not ARGS[i].startswith("--") else None


MOTHER = (_arg("--mother") or "all") if "--mother" in ARGS else None
MOTHER = MOTHER if MOTHER in MOTHER_KINDS or MOTHER is None else "all"
TAB = (_arg("--tab") or "").strip()[:40]
KINDS = MOTHER_KINDS[MOTHER] if MOTHER else (ARGS[ARGS.index("--kinds") + 1].split(",") if "--kinds" in ARGS else ["start_job", "refresh_jobs", "picsio_search", "setup"])
REQ_ONLY = bool(MOTHER) or "--requests-only" in ARGS
# user 2026-11-22: a synced Frame.io comment starts its own session named after the job, with no clicks. So the chat
# session's watcher leaves Frame.io auto-fix notes alone; the scheduled task peeak-autofix takes them even while a chat
# listens (L1 review.frameio_own_session; false = the chat session takes them, as before)
FIO_OWN = str(S("review.frameio_own_session", "true")).strip().lower() not in ("false", "0", "no", "off")
HB = os.path.join(PREVIEWS, (f"_req_heartbeat_mother_{MOTHER}.json" if MOTHER else f"_req_heartbeat_{'_'.join(KINDS)}.json")
                  if REQ_ONLY else "_autofix_heartbeat.json")


def jload(p, default=None):
    try:
        with open(p, encoding="utf-8-sig") as f:      # PowerShell writes a BOM (a team member's bug report, 2026-12-01)
            return json.load(f)
    except Exception:
        return default


# the peeak. app writes the port it got in port.json (1.0.1, 2026-11-20); --port, else that, else review.port
PORT = int(ARGS[ARGS.index("--port") + 1]) if "--port" in ARGS else int((jload(os.path.join(HERE, "port.json"), {}) or {}).get("port") or S("review.port", 8765))


def mine(r):
    """A waiting request of KINDS this watcher may take. One addressed to a mother tab ("mother": the name in peeak.'s Setup
    ▸ Claude tabs) is only that tab's: a mother watcher of its role, and of that name when the watcher gave one."""
    if not isinstance(r, dict) or r.get("status") != "waiting" or r.get("kind") not in KINDS:
        return False
    to = str(r.get("mother") or "").strip().lower()
    if not to:
        return True
    if not MOTHER:
        return False
    # the role too (a team member's bug report, 2026-12-01: with one tab named for both, its clip watcher took an AI job's tab)
    role = r.get("role") or ("ai" if r.get("kind") in ("start_ai_job", "ai_clip") else "clip")
    return MOTHER in (role, "all") and (not TAB or TAB.lower() == to)


def waiting_requests():
    """The requests of KINDS still waiting, without taking them (for --once)."""
    out = []
    for p in sorted(glob.glob(os.path.join(REQ_DIR, "*.json"))):
        r = jload(p, None)
        if mine(r):
            out.append({"file": os.path.basename(p), "kind": r.get("kind"), "code": (r.get("job") or {}).get("code"), "at": r.get("at")})
    return out


def take_request():
    """peeak.'s start screen (1.0.1): "Start job" and "Refresh" leave PEEAK\\requests\\*.json with status "waiting". The
    oldest one is marked "taken" and returned; the session runs it ("next job" for that job code, or the new-job watch),
    then sets "done" or "failed" with a "reply" (peeak_jobs.py has the format).
    A watcher claims a request first: it renames the file to <file>.<pid>.<time>.claimed (of two watchers only one can),
    then writes it back under its own name as "taken". None when no request was claimed and marked (nothing is printed)."""
    unclaim_stale()
    for p in sorted(glob.glob(os.path.join(REQ_DIR, "*.json"))):
        if not mine(jload(p, None)):
            continue
        held = f"{p}.{os.getpid()}.{int(time.time())}.claimed"
        try:
            os.replace(p, held)        # (a team member's bug report, 2026-12-01: two watchers both took one request)
        except FileNotFoundError:
            continue                   # another watcher has it
        except OSError:
            return None                # peeak. is reading it right now: the next look takes it (still oldest first)
        r = jload(held, None)
        if not mine(r):                # another watcher took it and wrote it back between our read and the claim
            put_back(held, p)
            continue
        r["status"], r["taken_at"] = "taken", time.strftime("%Y-%m-%d %H:%M:%S")
        r["reply"] = (f"Claude is opening {(r.get('job') or {}).get('code') or 'the job'}'s own tab"
                      + (f": click its card in the “{TAB}” tab." if TAB else ": click its card in the mother tab." if MOTHER else ".")
                      ) if r.get("kind") in ("start_job", "start_ai_job", "job_tab") else "Claude took it."
        tmp = f"{p}.{os.getpid()}.{os.urandom(4).hex()}.tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(r, f, ensure_ascii=False, indent=1)
            for i in range(40):
                try:
                    os.replace(tmp, p)
                    break
                except PermissionError:
                    if i == 39:
                        raise
                    time.sleep(0.05)
        except OSError:                # "taken" couldn't be saved: the request goes back as it was, and isn't handed over
            try:
                os.remove(tmp)
            except OSError:
                pass
            put_back(held, p)
            return None
        try:
            os.remove(held)
        except OSError:
            pass
        return dict(r, file=p)
    return None


def put_back(held, p):
    """A claimed request file back under its own name (unless a newer one is there now)."""
    try:
        if os.path.exists(p):
            os.remove(held)
        else:
            os.replace(held, p)
    except OSError:
        pass


def unclaim_stale(age=120):
    """Requests a watcher claimed but never wrote back (it stopped in between) go back to waiting after age seconds."""
    for held in glob.glob(os.path.join(REQ_DIR, "*.json.*.*.claimed")):
        p, _, t, _ = held.rsplit(".", 3)
        if t.isdigit() and time.time() - int(t) > age:
            put_back(held, p)


def code_of(name):
    m = re.search(r"(?<![A-Za-z])([A-Z]{1,3}-\d{2,4})(?!\d)", name)
    return m.group(1) if m else name


def ver(name):
    m = re.search(r"\bv(\d+)$", name)
    return int(m.group(1)) if m else 1


def capcut_open():
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/NH"], capture_output=True, text=True, timeout=20, creationflags=0x08000000 if os.name == "nt" else 0).stdout
        return "capcut.exe" in out.lower()
    except Exception:
        return False


def beat(busy=None):
    """The heartbeat. The server reads this file every few seconds, and on Windows the swap fails while it's open
    (2026-11-19 the watcher died on WinError 5), so try again a few times and never stop the watcher over it."""
    tmp = f"{HB}.{os.getpid()}.{os.urandom(4).hex()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"at": time.time(), "pid": os.getpid(), "busy": busy, "role": MOTHER, "tab": TAB or None}, f)
        for i in range(20):
            try:
                return os.replace(tmp, HB)
            except PermissionError:
                time.sleep(0.05)
    except OSError:
        pass                                      # a missed beat only shows "not listening" for a few seconds
    try:                                          # not swapped in: its .tmp goes (one a beat piled up beside the heartbeat)
        os.remove(tmp)
    except OSError:
        pass


def mark(project, note_id, status, reply=None):
    body = {"project": project, "id": note_id, "status": status}
    if reply is not None:
        body["reply"] = reply
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/notes/update", data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=10).read()


def pick():
    """{project: [notes]} to hand over now, and whether any of them must still wait for the debounce."""
    projects = [d for d in sorted(os.listdir(PREVIEWS)) if os.path.isfile(os.path.join(PREVIEWS, d, "index.json"))] if os.path.isdir(PREVIEWS) else []
    cc = None
    out, auto = {}, []
    for p in projects:
        if os.path.isfile(os.path.join(HERE, "engine", "claims", f"{code_of(p)}.json")):
            continue                              # peeak.'s engine owns this job's revision round (PR-ENGINE-01 step 0)
        st = jload(os.path.join(PREVIEWS, p, "autofix.json"), None)
        autosend = bool(st.get("on")) if isinstance(st, dict) and "on" in st else False
        for n in jload(os.path.join(PREVIEWS, p, "notes.json"), []) or []:
            s = n.get("status")
            if FIO_OWN and str(n.get("text", "")).startswith("[Frame.io auto-fix"):
                continue                          # its own session does it (scheduled task peeak-autofix, one job per run)
            if s == "waiting":
                cc = capcut_open() if cc is None else cc
                if cc:
                    continue
            # an open note Claude already answered with a question waits for the user, Auto-send or not (2026-11-22: it
            # looped on CR-019 v4); they answer with Send to Claude, which makes it "sent"
            if s in ("sent", "waiting") or (s == "open" and autosend and not str(n.get("reply") or "").strip()):
                out.setdefault(p, []).append(n)
                if s == "open":
                    auto.append(n)
    return out, auto


def created(n):
    try:
        return time.mktime(time.strptime(n.get("created", ""), "%Y-%m-%d %H:%M:%S"))
    except Exception:
        return 0


def already_listening():
    """Another live watcher of this mother tab's role (2026-11-28: the keep-alive may ask a busy tab twice): its pid, else None."""
    hb = jload(HB, {}) or {}
    try:
        fresh = time.time() - float(hb.get("at", 0)) < 20
    except (TypeError, ValueError):
        fresh = False
    if not (MOTHER and fresh and hb.get("pid") and hb.get("pid") != os.getpid()):
        return None
    from peeak_cache import pid_alive
    return hb["pid"] if pid_alive(hb["pid"]) else None


def main():
    os.makedirs(PREVIEWS, exist_ok=True)
    other = already_listening()
    if other:                                     # one watcher per mother tab: this copy stops, the running one listens
        print(f"MOTHER_ALREADY_LISTENING {TAB or MOTHER} (pid {other}): this copy stops", flush=True)
        return
    while True:
        if not ONCE:                              # a --once check isn't listening: no heartbeat (peeak. would show "listening")
            beat()
        if not ONCE:
            req = take_request()
            if req:                                   # the start screen asked for Claude: wake the session with it
                beat(busy=req.get("kind"))
                print("PEEAKREQ " + json.dumps(req, ensure_ascii=False), flush=True)
                return
        if REQ_ONLY:                              # e.g. the OPTIMUM PRIDE tab: requests only, never notes
            if ONCE:                              # --once: list what's waiting for these kinds (nothing is taken) and stop
                print(json.dumps(waiting_requests(), ensure_ascii=False, indent=1))   # (it looped forever before, 2026-11-23)
                return
            time.sleep(3)
            continue
        try:
            found, auto = pick()
        except Exception:                         # a preview folder mid-render or mid-delete: look again next pass
            found, auto = {}, []
        if ONCE:
            print(json.dumps({p: [n["id"] + " " + n.get("status", "") + " " + n.get("text", "")[:60] for n in ns] for p, ns in found.items()}, ensure_ascii=False, indent=1))
            return
        if found:
            # sent notes go now; notes that only Auto-send picked wait until the newest is DEB seconds old
            last = max((created(n) for n in auto), default=0)
            if not auto or time.time() - last >= DEB:
                job = {}
                for p, ns in found.items():
                    for n in ns:
                        try:
                            mark(p, n["id"], "queued", "Queued: Claude starts on this in a moment.")
                        except Exception:
                            pass                          # server down: the session still gets the list below
                        job.setdefault(p, []).append(n["id"])
                beat(busy="queued")
                print("AUTOFIX " + json.dumps(job, ensure_ascii=False), flush=True)
                return
        time.sleep(3)


if __name__ == "__main__":
    main()
