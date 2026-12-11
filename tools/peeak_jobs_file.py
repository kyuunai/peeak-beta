r"""Write PEEAK\jobs.json, the job list for peeak.'s start screen, from the new-job watch's Notion rows (2026-11-20).

peeak. 1.0.1's start screen has the tabs New, Working on, Revisions and Ready for upload (the user asked in the app
session). Without a Notion key it shows the jobs Claude saw. manly-job-watch.json only holds the editing views, so the
new-job watch (scheduled task manly-new-job-watch, step 6, and peeak.'s Refresh = a refresh_jobs request) also reads
every live stage of the editor's jobs in rows mode and hands the rows to this tool.

usage: peeak_jobs_file.py "<board>=<rows file>" ["<board>=<rows file>" ...] [--uploaded 30] [--check]
  <board>      Creator Program Pipeline or Content Pipeline. Give every query's file: both boards' live stages and
               both boards' Uploaded stage (a board may come twice). A query that failed: don't run this.
  <rows file>  The Notion query tool's rows-mode JSON ({"results": [...]}, as saved when it was too big to show), or
               the same rows copied into a small file (a list, or {"results": [...]}) with the Notion column names
               (url, Concept Name, Stage, Status Type / "Status ", Priority, Creative Code, Ad Format,
               date:Uploaded Date:start, Frame Link) or short ones (url, title, stage, status, priority, code,
               ad_format, uploaded, frame_link). "empty" = the query ran and found no rows.
  --uploaded N how many uploaded jobs to keep, newest first (default 30; the user's Uploaded tab, 2026-11-20).
  --keep-uploaded  no Uploaded rows given: keep the uploaded jobs of the current PEEAK\jobs.json (peeak.'s Refresh
               re-reads only the live stages; also when an Uploaded query hit the allowance).
  --age        print how old PEEAK\jobs.json is ("updated" and minutes) and stop.
  --check      print the list, write nothing.
Rows mode is not free: it shares the workspace's small hourly Query Data Source allowance with SQL (on 2026-11-20 it
ran out after about 6 calls in an hour, workspace-wide). So the watch makes four calls per run, peeak.'s Refresh two
(and none when the list is under 30 minutes old), and nothing retries a call that answered usage_limit_reached.

Writes {"source": "claude", "updated", "editor": {name, id}, "jobs": [{code, title, url, board, stage, status, priority,
created, uploaded, kind, ai, frame_link}]} with a retrying replace (peeak. reads it while it is open). Kept stages: Ready
for Editing, Editing, Final QA, Ready for Upload, Uploaded (Strategy, Creator Filming, Backlog and Cancelled are left out).
kind: Uploaded -> uploaded, In Revision -> revision, Ready for Upload -> upload (most of those say "Done"), In Review ->
review, Not started -> new (never in Final QA), else doing; peeak. moves a doing job under Revisions when the Frame.io check
has comments on its newest upload. ai: the title or Ad Format has AI as a standalone capital word, or an AI ad format
(AI Animation, AI Song Animation, AI-UGC, AI-Scene); those jobs go to the OPTIMUM PRIDE tab (PR-INTAKE-02 step 4, user
2026-11-20).
Live jobs come first, oldest first: by created when every row has it; else by the page id, whose first hex digits grow
with time on Notion's newer pages (on 2026-11-20 their order matched each job's Strategy Start Date), then by the code
number. Uploaded jobs follow, newest first: by Uploaded Date (Content Pipeline has one), else by the page id.
"updated" is never earlier than the watch file's last_check, so peeak. takes this list over the watch file.
"""
import json, os, re, sys, time

H = os.path.expanduser("~")
_OWN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK")
sys.path.insert(0, _OWN)
import peeak_where  # noqa: E402
OUT = os.path.join(peeak_where.home(_OWN), "jobs.json")   # the running peeak.'s list, not always BETA-01's (2026-12-05)
CFG = os.path.join(H, ".claude", "manly-config.json")
WATCH = os.path.join(H, ".claude", "manly-job-watch.json")
BOARDS = ("Creator Program Pipeline", "Content Pipeline")
KEEP = {"ready for editing", "editing", "final qa", "ready for upload", "uploaded"}
AI = ("ai animation", "ai song animation", "ai-ugc", "ai ugc", "ai-scene", "ai scene")
AI_WORD = re.compile(r"(?<![A-Za-z0-9])AI(?![A-Za-z0-9])")      # "_AI Animation_", "AI-UGC"; not "Australia", "FAIR"
ID = re.compile(r"([0-9a-f]{32})", re.I)
STAMP = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")


def jload(p):
    """A file being swapped in by peeak. can't be opened for a moment (Windows): read again for ~2 s before giving up."""
    for i in range(40):
        try:
            with open(p, encoding="utf-8-sig") as f:
                return json.load(f)
        except PermissionError:
            if i == 39:
                raise
            time.sleep(0.05)


def lock_out():
    """peeak.'s lock on jobs.json (peeak_store.py in PEEAK: "jobs.json.lock", one byte held with msvcrt.locking), so this write
    and peeak.'s own don't cross (2026-12-04). Held until this program ends; after 10 s without it, it goes ahead."""
    try:
        import msvcrt
        f = open(OUT + ".lock", "a+b")
    except (ImportError, OSError):
        return None
    for _ in range(200):
        try:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            return f
        except OSError:
            time.sleep(0.05)
    return f


def val(r, *keys):
    for k in keys:
        v = r.get(k)
        if v not in (None, ""):
            return v
    return None


def code_of(title):
    m = re.search(r"(?<![A-Za-z0-9])(CR-\d+|C-\d+)(?!\d)", title or "")
    return m.group(1) if m else None


def editor():
    try:
        e = (jload(CFG).get("editor") or {})
    except (OSError, ValueError):
        e = {}
    if not re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", str(e.get("notion_user_id", ""))):
        sys.exit("No editor saved (tools\\set_editor.py): nothing written.")
    return {"name": e.get("name"), "id": e["notion_user_id"]}


def rows_of(spec):
    board, _, path = spec.partition("=")
    board, path = board.strip(), path.strip().strip('"')
    if board not in BOARDS:
        sys.exit(f"Unknown board {board!r}: use {' or '.join(BOARDS)}. Nothing written.")
    if path.lower() == "empty":
        return board, [], False
    d = jload(path)
    rows = d.get("results", []) if isinstance(d, dict) else d
    return board, rows, bool(isinstance(d, dict) and d.get("has_more"))


def job(board, r, ed):
    stage = val(r, "Stage", "stage") or ""
    if stage.strip().lower() not in KEEP:
        return None
    eds = val(r, "Editor", "editor")
    if eds and ed["id"] not in str(eds):                 # rows from the filtered query always hold the editor
        return None
    title = (val(r, "Concept Name", "title") or "").replace("\\", "").strip()
    status = val(r, "Status ", "Status Type", "Status", "status") or ""
    st, sg = status.lower(), stage.lower()
    # Final QA is never new, whatever its Status says; In Review is "review", which peeak.'s per-minute Frame.io reads
    # follow (friends' bug report, 2026-12-01: a finished job was built again, and no In Review job was read)
    kind = ("uploaded" if sg == "uploaded" else "revision" if "revision" in st or "revision" in sg
            else "upload" if sg == "ready for upload" else "review" if "in review" in st or "in review" in sg
            else "new" if st == "not started" and sg != "final qa" else "doing")
    fmt = val(r, "Ad Format", "ad_format") or ""
    return {"code": (val(r, "Creative Code", "code") or "").strip() or code_of(title), "title": title,
            "url": val(r, "url"), "board": board, "stage": stage, "status": status or None,
            "priority": val(r, "Priority", "priority"), "created": val(r, "createdTime", "created"),
            "uploaded": val(r, "date:Uploaded Date:start", "uploaded"), "kind": kind,
            "frame_link": val(r, "Frame Link", "frame_link"),   # (friends' bug report, 2026-12-01: no Frame.io reads)
            "ai": bool(AI_WORD.search(title) or AI_WORD.search(fmt))
                  or any(a in (title + " " + fmt).lower().replace("_", " ") for a in AI)}


def order(j):
    m = ID.search((j.get("url") or "").replace("-", ""))
    n = re.search(r"\d+", j.get("code") or "")
    return (m.group(1)[:4].lower() if m else "ffff", int(n.group()) if n else 0, j["title"])


def args():
    specs, keep, check, a = [], 30, False, sys.argv[1:]
    i = 0
    while i < len(a):
        if a[i] == "--uploaded" and i + 1 < len(a):
            keep, i = int(a[i + 1]), i + 2
            continue
        if a[i] == "--check":
            check = True
        elif not a[i].startswith("--"):
            specs.append(a[i])
        i += 1
    return specs, keep, check


def age():
    try:
        up = str(jload(OUT).get("updated") or "")
        mins = (time.time() - time.mktime(time.strptime(up[:16], "%Y-%m-%d %H:%M"))) / 60
        print(f"jobs.json updated {up[:16]}, {mins:.0f} min ago")
    except (OSError, ValueError):
        print("jobs.json: none yet (or unreadable)")


def old_uploads(ed):
    """The uploaded jobs of the current list, for a Refresh that re-reads only the live stages."""
    try:
        d = jload(OUT)
    except (FileNotFoundError, ValueError):
        return []
    except OSError as e:     # still busy: stop rather than write a list without the uploads (2026-12-04: they were dropped)
        sys.exit(f"jobs.json is busy ({e}): nothing written, run it again")
    if d.get("source") != "claude" or (d.get("editor") or {}).get("id") != ed["id"]:
        return []
    return [j for j in d.get("jobs") or [] if j.get("kind") == "uploaded"]


def main():
    if "--age" in sys.argv:
        return age()
    specs, keep, check = args()
    if not specs:
        sys.exit(__doc__)
    ed = editor()
    held = None if check else lock_out()                 # noqa: F841 (kept open: the lock lasts until the program ends)
    carried = old_uploads(ed) if "--keep-uploaded" in sys.argv else []
    jobs, seen, cut = [], set(), []
    for spec in specs:
        board, rows, more = rows_of(spec)
        if more:
            cut.append(board)
        for r in rows:
            j = job(board, r, ed)
            if j and j["url"] not in seen:
                seen.add(j["url"])
                jobs.append(j)
    done = [j for j in jobs if j["kind"] == "uploaded"]
    jobs = [j for j in jobs if j["kind"] != "uploaded"]
    if carried and not done:                             # Refresh: keep the last list's uploads as they were
        live = {j["url"] for j in jobs}
        done = [j for j in carried if j.get("url") not in live]
    if jobs and all(j["created"] for j in jobs):
        jobs.sort(key=lambda j: (j["created"], j["title"]))
    else:
        jobs.sort(key=order)
    done.sort(key=lambda j: (j.get("uploaded") or "",) + order(j), reverse=True)     # newest upload first
    jobs += done[:max(0, keep)]
    updated = time.strftime("%Y-%m-%d %H:%M")
    try:
        last = str(jload(WATCH).get("last_check") or "").replace("T", " ", 1)[:16]   # an ISO time too (2026-12-01)
        if STAMP.match(last) and last > updated:
            updated = last
    except (OSError, ValueError):
        pass
    out = {"source": "claude", "updated": updated, "editor": ed, "jobs": jobs}
    counts = {k: sum(j["kind"] == k for j in jobs) for k in ("new", "doing", "review", "revision", "upload", "uploaded")}
    line = (f"jobs.json: {len(jobs)} jobs for {ed['name']} (new {counts['new']}, working on {counts['doing']}, "
            f"in review {counts['review']}, revisions {counts['revision']}, ready for upload {counts['upload']}, "
            f"uploaded {counts['uploaded']}), "
            f"updated {updated}")
    if cut:
        line += f"; more rows than one query returns on {', '.join(cut)}, list cut"
    if check:
        print(json.dumps(out, ensure_ascii=False, indent=1))
        print("(check only, nothing written) " + line)
        return
    tmp = f"{OUT}.{os.getpid()}.tmp"                     # this writer's own (a shared ".tmp" could be cut short by another)
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    for i in range(40):                                  # peeak. may be reading it: retry the swap for up to 2 s
        try:
            os.replace(tmp, OUT)
            break
        except PermissionError:
            if i == 39:
                raise
            time.sleep(0.05)
    print(line)


if __name__ == "__main__":
    main()
