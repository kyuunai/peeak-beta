r"""One Claude tab per job: the request file side of it (BETA 0.05 PR-BUILD-04 step 6, "Job tabs"; user 2026-11-23 in the
peeak. tab: "let the job make new tabs for itself inside the mother tab, call it WORK ... so that they wont queue", then
"Click per job").

A start_job, start_ai_job, job_tab or ai_clip request from peeak. becomes a "New task" card in its mother tab: the Claude
tab named in peeak.'s Setup (Claude for clip jobs / Claude for AI ads, the request's "mother"), which runs "autofix_watch.py
--mother <role> --tab <its name>" (since 2026-11-27 every job, clip or AI, any tab name the user picks); the user clicks it
once and the job runs in its own tab, under the mother tab in Claude's sidebar (user 2026-11-27: "Yes, keep them
nested"; it is never detached or moved). job_tab: a job peeak.'s engine builds (or prices, for
an AI ad); its tab is for work by hand and never builds while the engine's claim is there. This tool keeps the request
file (PEEAK\requests\*.json) telling peeak. where the job is, in the fields peeak. shows:
  "tab_state": "waiting_click" | "running" | "built" | "failed"
  "card": {"title", "task_id", "at"}          the card in the mother tab (waiting for the user's click)
  "tab":  {"name", "id"}                      the job's own tab (peeak. shows "in tab <name>")
A card waiting for its click does not count against max_jobs (tools\job_limits.py); a running tab does, until its build is
handed over ("built"). A job_tab tab never counts (the engine's build has the slot).

usage (python -I -X utf8 tools\job_tab.py ...):
  card    "<request file>" --task <task_id> [--title "CR-051"]   the mother, right after proposing the card
  running "<request file>" [--name "CR-051"]   the job's tab, first thing: its own id from CLAUDE_CODE_HOST_SESSION_ID
  done    "<request file>" --reply "<one line>"         the job's tab, once BRIEF.md is written (status "done", as before)
  built   "<request file>" [--reply "<one line>"]       the job's tab, at the hand-over (PR-BUILD-04): the slot frees up
  failed  "<request file>" --reply "<one line>"         either side: the job stopped (status "failed")
  claim   <code> --by "<this tab's name>"               the job's tab, before it generates or upscales anything paid (an AI
                                                         ad), and again when it resumes: peeak.'s AI runs wait (exit 1 while
                                                         peeak.'s engine has the job: make nothing paid then)
  release <code>                                         the job's tab, when that work stops or is handed over
  active                                                 running job tabs now: {"count", "codes", "max_jobs"}
  find    <code>                                         the newest start_job request file for that job code
What peeak.'s Jobs tab reads for a job tab with no Start request (peeak_record.decide, 2026-12-05 CR-056): the claim
above (Working on), then at the hand-over notify.py "Job ready · <code> ..." --job <code> --project "<preview>" (and for an
AI ad POST /api/ai/finished {"key": "<code>", "title": "<Batch NN_code ...>"}): Ready to review. release after those,
never instead of them.
Writes only PEEAK\requests\*.json, and for claim/release PEEAK\engine\claims\<code>.json (Python, UTF-8, no BOM). One maker
per job (CR-108, 2026-11-28: the tab and peeak.'s video run each made the whole job, about $45 twice).
"""
import glob, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "PEEAK"))
import peeak_where  # noqa: E402
# the running peeak.'s folder, not the copy this tool sits in (2026-12-05: a claim made through BETA-01\tools went to
# BETA-01\PEEAK while the installed peeak. ran and read its own; peeak_where.py)
PEEAK = peeak_where.home(os.path.join(ROOT, "PEEAK"))
REQ = os.path.join(PEEAK, "requests")
CLAIMS = os.path.join(PEEAK, "engine", "claims")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
STALE_H = 48                   # a "running" tab older than this with no update is not counted (a tab that died)


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def save(p, r):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def path_of(arg):
    if os.path.isfile(arg):
        return arg
    p = os.path.join(REQ, arg)
    if os.path.isfile(p):
        return p
    sys.exit(f"job_tab.py: no request file {arg!r}")


def title_of(r):
    return f"{(r.get('job') or {}).get('code') or '?'}"            # the tab is named by the job code alone (user 2026-11-23)


def requests():
    out = []
    for p in sorted(glob.glob(os.path.join(REQ, "*_start_job.json")) + glob.glob(os.path.join(REQ, "*_start_ai_job.json"))
                    + glob.glob(os.path.join(REQ, "*_job_tab.json")) + glob.glob(os.path.join(REQ, "*_ai_clip.json"))):
        try:
            out.append((p, load(p)))
        except (OSError, ValueError):
            pass
    return out


def active():
    from job_limits import limits
    codes, cut = [], time.time() - STALE_H * 3600
    for p, r in requests():
        if r.get("tab_state") == "running" and r.get("kind") != "job_tab" and os.path.getmtime(p) >= cut:
            codes.append((r.get("job") or {}).get("code") or "?")
    return {"count": len(codes), "codes": codes, "max_jobs": limits()["max_jobs"]}


def main(a):
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    def opt(flag):
        if flag in a:
            i = a.index(flag)
            v = a[i + 1]
            del a[i:i + 2]
            return v
        return None
    cmd = a.pop(0)
    if cmd == "active":
        print(json.dumps(active(), ensure_ascii=False))
        return 0
    if cmd == "find":
        code = a[0].upper()
        hits = [p for p, r in requests() if ((r.get("job") or {}).get("code") or "").upper() == code]
        if not hits:
            print("none")
            return 1
        print(hits[-1])
        return 0
    if cmd in ("claim", "release"):
        code = (a[0] if a else "").upper()
        if not code:
            print(__doc__)
            return 2
        by = opt("--by") or code
        p = os.path.join(CLAIMS, f"{code}.json")
        cur = load(p) if os.path.isfile(p) else {}
        if cmd == "claim":
            if cur and cur.get("owner") != "tab":
                print(f"job_tab.py: {code} is peeak.'s now ({cur.get('why') or 'its engine'}): make nothing paid for it until that ends")
                return 1
            os.makedirs(CLAIMS, exist_ok=True)
            save(p, {"code": code, "by": f"the {by} tab", "owner": "tab", "at": now(), "why": "paid work by hand in the job's own tab"})
            print(f"claimed {code} for the {by} tab: peeak.'s AI runs wait until job_tab.py release {code}")
        elif cur.get("owner") == "tab":
            os.remove(p)
            print(f"released {code}")
        else:
            print(f"{code} had no tab claim")
        return 0
    if not a:
        print(__doc__)
        return 2
    p = path_of(a[0])
    task, title, name, reply = opt("--task"), opt("--title"), opt("--name"), opt("--reply")
    r = load(p)
    t = title or name or title_of(r)
    if cmd == "card":
        if not task:
            sys.exit("job_tab.py card: give --task <task_id> (from start_session)")
        r.update(status="taken", tab_state="waiting_click", card={"title": t, "task_id": task, "at": now()},
                 reply=f"Waiting for your click in your \u201c{r.get('mother') or 'mother'}\u201d tab (card \u201c{t}\u201d).")
    elif cmd == "running":
        sid = os.environ.get("CLAUDE_CODE_HOST_SESSION_ID") or ""
        if not sid.startswith("local_"):
            print("job_tab.py: no CLAUDE_CODE_HOST_SESSION_ID here; the tab's id is left for the mother tab to fill in")
        r.update(tab_state="running", tab={"name": t, "id": sid or None}, running_at=now(),
                 reply=f"Claude is on it in tab {t}.")
        if r.get("status") not in ("done", "failed"):
            r["status"] = "taken"
    elif cmd == "done":
        r.update(status="done", done_at=now(), reply=reply or r.get("reply"))
    elif cmd == "built":
        r.update(tab_state="built", built_at=now(), reply=reply or f"Built in tab {(r.get('tab') or {}).get('name') or t}.")
        if r.get("status") not in ("done", "failed"):
            r["status"] = "done"
    elif cmd == "failed":
        r.update(status="failed", tab_state="failed", done_at=now(), reply=reply or "The job stopped.")
    else:
        print(__doc__)
        return 2
    save(p, r)
    print(json.dumps({k: r.get(k) for k in ("status", "tab_state", "card", "tab", "reply")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
