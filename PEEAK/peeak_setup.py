r"""peeak. setup report: is this PC ready for peeak. and Claude, and what is still to set up (user, 2026-11-20: "an option
where claude can automatically detect peeak. on their laptops so that it can easily set it up like the connectors for
everything, for notion, frame.io, higgsfield, pics.io and all that").

Claude runs this from the peeak-setup skill (BETA-01\.claude\skills\peeak-setup) on any PC that has peeak.; people can
run it too. It never changes anything except, with --save-connections, the record of what Claude found connected.

usage: python PEEAK\peeak_setup.py                 the report, as a checklist
       python PEEAK\peeak_setup.py --json          the same, as JSON (for Claude)
       python PEEAK\peeak_setup.py --save-connections "{\"notion\": \"connected\", \"picsio\": \"missing\"}"
                                                   record what Claude found (connected | missing | not needed), with the
                                                   time, in %APPDATA%\peeak\connections.json; peeak.'s Setup shows it
"""
import json, os, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), "tools")
for p in (HERE, TOOLS):
    if p not in sys.path:
        sys.path.insert(0, p)
APPDATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak")
CONN = os.path.join(APPDATA, "connections.json")
# what Claude connects for the clip-job and AI-ad workflows: key, name, what it is for, how Claude reaches it
SERVICES = [
    ("notion", "Notion", "your job boards: new jobs, status, briefs", "connector"),
    ("google_drive", "Google Drive", "each job's footage and Concept Brief", "connector"),
    ("picsio", "Pics.io", "B-roll search for the Media tab", "connector"),
    ("revana", "Revana", "AI ads and AI clips: makes every AI image and video (in each AI job's own tab)", "connector"),
    ("higgsfield", "Higgsfield", "the Topaz upscale for AI clips (its CLI, signed in), nothing else", "connector"),
    ("chrome", "Claude in Chrome", "Frame.io share links and Drive files over 10 MB", "extension"),
    ("frameio", "Frame.io", "reviewer comments, read from share links in Chrome", "through Chrome"),
]


def jload(p, default=None):
    try:
        with open(p, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return default


def connections():
    saved = jload(CONN, {}) or {}
    out = []
    for key, name, why, how in SERVICES:
        v = (saved.get("services") or {}).get(key) or {}
        out.append({"key": key, "name": name, "why": why, "how": how, "status": v.get("status", "unknown"), "checked": v.get("checked")})
    return {"services": out, "checked": saved.get("checked")}


def save_connections(found):
    saved = jload(CONN, {}) or {}
    svc = saved.get("services") or {}
    now = time.strftime("%Y-%m-%d %H:%M")
    for k, v in (found or {}).items():
        if k in [s[0] for s in SERVICES] and v in ("connected", "missing", "not needed"):
            svc[k] = {"status": v, "checked": now}
    saved.update(services=svc, checked=now, by="Claude (peeak-setup skill)")
    os.makedirs(APPDATA, exist_ok=True)
    tmp = f"{CONN}.{os.getpid()}.{os.urandom(4).hex()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(saved, f, ensure_ascii=False, indent=1)
    os.replace(tmp, CONN)
    return connections()


def app_state():
    pj = jload(os.path.join(HERE, "port.json"), {}) or {}
    running = False
    if pj.get("port"):
        try:
            running = "server_loaded" in json.loads(urllib.request.urlopen(f"http://127.0.0.1:{pj['port']}/api/build", timeout=2).read())
        except Exception:
            running = False
    exe = next((p for p in (os.path.join(HERE, "app", "peeak.exe"),      # the beta installer's place (2026-11-21)
                            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "peeak", "peeak.exe")) if os.path.isfile(p)), "")
    return {"folder": HERE, "installed_exe": exe if os.path.isfile(exe) else None, "running": running, "port": pj.get("port") if running else None,
            "version": (open(os.path.join(HERE, "VERSION"), encoding="utf-8").read().strip() if os.path.isfile(os.path.join(HERE, "VERSION")) else None)}


def report():
    import review_server as rs                       # for py_exe(): the Python the tools run with
    import peeak_jobs, peeak_media
    st = peeak_media.setup_status(rs.py_exe(), TOOLS, HERE, peeak_jobs.listeners)
    ed = peeak_jobs.editor()
    con = connections()
    todo = []
    if not ed.get("editor"):
        todo.append("Save the editor: ask their name on Notion, look it up with the Notion connector, then tools\\set_editor.py")
    for c in st["checks"]:
        if c["need"] and not c["ok"]:
            todo.append(f"{c['name']}: {c['detail']}")
    for s in con["services"]:
        if s["status"] != "connected" and s["status"] != "not needed":
            todo.append(f"Connect {s['name']} ({s['how']}): {s['why']}")
    if not st["media"]["roots"]:
        todo.append("Choose the media folders (where their B-roll lives): peeak. ▸ Setup, or POST /api/media/folders")
    return {"app": app_state(), "editor": ed.get("editor"), "notion_key": ed.get("key"), "ready": st["ready"], "checks": st["checks"],
            "media": st["media"], "connections": con, "todo": todo}


def main():
    a = sys.argv[1:]
    if "--save-connections" in a:
        found = json.loads(a[a.index("--save-connections") + 1])
        print(json.dumps(save_connections(found), ensure_ascii=False, indent=1))
        return
    r = report()
    if "--json" in a:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return
    app = r["app"]
    print(f"peeak. {app['version'] or '?'} in {app['folder']} · {'running on port ' + str(app['port']) if app['running'] else 'not running'}"
          + (f" · installed: {app['installed_exe']}" if app["installed_exe"] else ""))
    print(f"editor: {r['editor']['name'] + ' (' + r['editor']['id'] + ')' if r['editor'] else 'NOT SET'}")
    for c in r["checks"]:
        print(f"  [{'x' if c['ok'] else ' '}] {c['name']}{'' if c['need'] else ' (optional)'}: {c['detail']}")
    for s in r["connections"]["services"]:
        print(f"  [{'x' if s['status'] == 'connected' else ' '}] {s['name']} ({s['how']}): {s['status']}{' · ' + s['checked'] if s['checked'] else ''}")
    print("to do:" if r["todo"] else "nothing left to set up.")
    for t in r["todo"]:
        print("  - " + t)


if __name__ == "__main__":
    main()
