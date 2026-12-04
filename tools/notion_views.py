r"""peeak.'s Notion job views on this PC (friends' bug reports, 2026-12-01: the installed kit ships without the boards' view links,
so peeak. never got the job list). "set up peeak" finds them with the Notion connector and saves them here; peeak_engine.job_views()
reads them from %USERPROFILE%\.claude\manly-config.json "notion_views" (outside AppData, so a Claude tab and peeak. see the same file).

usage (python -I -X utf8 tools\notion_views.py ...):
  --check                 NEEDED (this kit ships without views and none are saved), SAVED <n> (the saved ones), or OWN
                          (this kit's peeak. has its own links)
  --save "<json list>"    [{"board": "Content Pipeline", "view": "Editing", "url": "view://<uuid>"}, ...]; every url must be a
                          view:// link; every other key in manly-config.json stays as it is
"""
import json, os, re, sys, time

CFG = os.path.join(os.path.expanduser("~"), ".claude", "manly-config.json")
ENGINE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK", "peeak_engine.py")
VIEW = re.compile(r"^view://[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}$")


def load(p):
    try:
        with open(p, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def check(cfg=CFG, engine=ENGINE):
    try:
        own = '"view://' in open(engine, encoding="utf-8", errors="replace").read().split("VIEWS = [", 1)[1].split("]", 1)[0]
    except (OSError, IndexError):
        own = False
    if own:
        return "OWN"
    saved = [v for v in load(cfg).get("notion_views") or [] if isinstance(v, dict) and VIEW.match(str(v.get("url") or ""))]
    return f"SAVED {len(saved)}" if saved else "NEEDED"


def save(views, cfg=CFG):
    if not isinstance(views, list) or not views:
        raise ValueError("give a list of views")
    out = []
    for v in views:
        if not isinstance(v, dict) or not VIEW.match(str(v.get("url") or "")) or not v.get("board") or not v.get("view"):
            raise ValueError(f"not a view: {v!r} (each needs board, view and a view://<uuid> url)")
        out.append({"board": str(v["board"]), "view": str(v["view"]), "url": str(v["url"])})
    d = load(cfg)
    d["notion_views"] = out
    os.makedirs(os.path.dirname(cfg), exist_ok=True)
    tmp = cfg + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    for i in range(40):                    # peeak. reading the file blocks the swap on Windows (2026-12-04): try for 2 s
        try:
            os.replace(tmp, cfg)
            break
        except PermissionError:
            if i == 39:
                raise
            time.sleep(0.05)
    return len(out)


def main(a):
    if a[:1] == ["--check"]:
        print(check())
        return 0
    if a[:1] == ["--save"] and len(a) == 2:
        try:
            print(f"saved {save(json.loads(a[1]))} view(s) in {CFG}")
            return 0
        except ValueError as e:
            print(f"notion_views.py: {e}")
            return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
