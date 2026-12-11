r"""Save, show or check the Notion editor this setup works for, so nobody edits the brain's text to change it (2026-11-18).

usage: set_editor.py --check                          exit 0 if an editor is saved, else print NO EDITOR SET and exit 1
       set_editor.py --show                           print the saved editor
       set_editor.py --name "<Notion name>" --id <Notion user id> [--email <address>]
                                                      save it (the old config is backed up beside it first)
       set_editor.py --clear                          no editor saved any more (backed up first; the rest stays)

Where: %USERPROFILE%\.claude\manly-config.json, key "editor" = {"name", "notion_user_id", "email", "set"}. The brain's
intake rules, the new-job watch and the Frame.io watch read it from there.

First-run setup (what Claude does when --check says NO EDITOR SET; the brain's intake section and CLAUDE.md say the same):
  1. Ask: "What's your editor name on Notion? (the name in the Editor column of your job board)"
  2. Look it up with the Notion connector (notion-get-users, search by that name). Several matches: list each name with
     its email and ask which. None: ask for the spelling as Notion shows it, or the Notion email.
  3. Confirm in one line: "I'll watch jobs where Editor is <name> (<email>). OK?"
  4. On yes: set_editor.py --name "<name>" --id <user id> --email <email>. Never guess an ID; never key off the
     signed-in account (it may be a shared team account).
To change editor later, the user says "change editor" (or "set editor"): do steps 1-4 again.
"""
import datetime, json, os, re, shutil, sys

CFG = os.path.join(os.path.expanduser("~"), ".claude", "manly-config.json")
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def load():
    if not os.path.isfile(CFG):
        return {}
    return json.load(open(CFG, encoding="utf-8-sig"))


def editor(cfg=None):
    e = (cfg if cfg is not None else load()).get("editor") or {}
    return e if UUID.match(str(e.get("notion_user_id", ""))) else None


def arg(name):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv and sys.argv.index(name) + 1 < len(sys.argv) else None


def main():
    cfg = load()
    if "--check" in sys.argv or len(sys.argv) == 1:
        e = editor(cfg)
        if not e:
            print("NO EDITOR SET: ask the user for their Notion editor name (first-run setup in this file's notes)")
            sys.exit(1)
        print(f"editor: {e['name']} ({e.get('email') or 'no email saved'}), Notion user {e['notion_user_id']}")
        return
    if "--clear" in sys.argv:
        return clear()
    if "--show" in sys.argv:
        print(json.dumps(cfg.get("editor"), indent=2) if cfg.get("editor") else "no editor saved")
        return
    name, uid, email = arg("--name"), (arg("--id") or "").strip().lower(), arg("--email")
    uid = uid.replace("user://", "")
    if not name or not UUID.match(uid):
        sys.exit("need --name \"<Notion name>\" and --id <Notion user id, 8-4-4-4-12 hex>")
    if UUID.match(name.strip().lower().replace("user://", "")) or re.fullmatch(r"[0-9a-fA-F]{32}", name.strip()):
        sys.exit("--name is the Notion user id: give the person's name, and the id with --id (friends' bug reports, 2026-12-01)")
    if os.path.isfile(CFG):
        shutil.copyfile(CFG, CFG + ".bak_before_set_editor_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    cfg["editor"] = {"name": name, "notion_user_id": uid, "email": email or "", "set": datetime.date.today().isoformat()}
    save(cfg)
    print(f"saved editor: {name} ({email or 'no email'}), Notion user {uid} -> {CFG}")


def save(cfg):
    """Through a temp file and a swap (2026-12-04): the config also holds the Notion views and the work folder, and a save
    cut short by a crash or a full disk used to leave it empty."""
    os.makedirs(os.path.dirname(CFG), exist_ok=True)
    tmp = f"{CFG}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=4)
    os.replace(tmp, CFG)


def clear():
    """--clear (peeak.'s setup "not you?", 2026-12-04): no editor saved any more, everything else in the config kept."""
    cfg = load()
    if "editor" not in cfg:
        print("no editor saved")
        return
    shutil.copyfile(CFG, CFG + ".bak_before_set_editor_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    cfg.pop("editor", None)
    save(cfg)
    print(f"cleared the editor -> {CFG}")


if __name__ == "__main__":
    main()
