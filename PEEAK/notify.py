r"""Tell the editor something through peeak.: a ping and a Windows pop-up, plus a line under the bell and in News, so nobody
has to keep checking the chats to know a job is done (user, 2026-11-21).

usage: python PEEAK\notify.py "<title>" ["<text>"] [--level done|ask|warn|new|start|info] [--job CR-019] [--project "<preview project>"] [--quiet]

Levels:
  done   a job, a revision or a fix is finished (pings)
  ask    Claude needs the editor: a question or a choice is waiting in a tab (pings)
  warn   something failed or is stuck (pings)
  new    something new came in (pings)
  start  Claude started something (listed, no ping)
  info   anything else worth listing (no ping)
--quiet lists it without the ping. --project makes the line open that preview in peeak. when clicked.
It works with peeak. closed too: peeak. lists it the next time it runs.

The BETA-01 studio loop, for example:
  python PEEAK\notify.py "Revision ready · CR-019 v3" "2 Frame.io notes fixed, QA passed. Open peeak. to review." --level done --job CR-019 --project "Batch 41_CR-019 Creator I v3"
  python PEEAK\notify.py "Claude needs you · CR-019" "A choice is waiting in the BETA-01 tab." --level ask --job CR-019
"""
import argparse, json, os, random, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)                 # python -I leaves the script's folder off sys.path
import peeak_where  # noqa: E402

# the inbox of the peeak. that runs, not of the copy this script sits in (2026-12-05: CR-102's "Job started", sent through
# Desktop\BETA-01\PEEAK\notify.py, waited unread in that copy while the installed peeak. ran; peeak_where.py)
INBOX = os.path.join(peeak_where.home(HERE), "notify")


def main():
    ap = argparse.ArgumentParser(description="Send the editor a peeak. notification.")
    ap.add_argument("title")
    ap.add_argument("text", nargs="?", default="")
    ap.add_argument("--level", default="info", choices=["done", "ask", "warn", "new", "start", "info"])
    ap.add_argument("--job")
    ap.add_argument("--project")
    ap.add_argument("--quiet", action="store_true", help="list it without the ping")
    a = ap.parse_args()
    ev = {"title": a.title, "text": a.text, "level": a.level, "job": a.job, "project": a.project, "src": "claude",
          "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    if a.quiet:
        ev["chime"] = False
    os.makedirs(INBOX, exist_ok=True)
    p = os.path.join(INBOX, f"{int(time.time() * 1000)}_{random.randint(1000, 9999)}.json")
    tmp = f"{p}.{os.getpid()}.{os.urandom(4).hex()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(ev, f, ensure_ascii=False)
    os.replace(tmp, p)
    print("peeak. notification queued:", os.path.basename(p), "in", INBOX)


if __name__ == "__main__":
    main()
