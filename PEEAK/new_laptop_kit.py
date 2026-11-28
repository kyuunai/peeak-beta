r"""Everything we've made, in one folder on PHAT BOI, ready to move to a new laptop (the user, 2026-11-25: "backup everything
we've made, the brain, the beta 0.05, the build of peeak. ... make sure that i can easily move all of them to a new laptop
and also make sure that the claude in the new laptop can actually read everything so that we wont lose any progress").

usage: python new_laptop_kit.py            build or refresh <PHAT BOI>:\CLAUDE BACKUP\NEW LAPTOP KIT, then check every file
       python new_laptop_kit.py --check    compare the kit with this PC; change nothing

What goes in (video and audio never; logins and keys never):
  BETA-01\              the brain (MANLY EDITING BRAIN - shared copy.txt), its tools, the agents, CLAUDE.md, and peeak. (source, git history, notes,
                        previews' notes and indexes) - not peeak.'s rebuildable folders (.venv, build, dist, cache)
  OPTIMUM PRIDE\        the AI-ads brain and kit, documents and pictures (its videos stay on this PC / PHAT BOI)
  claude\memory\        Claude's memory for each project (BETA-01, OPTIMUM PRIDE, ...), with memory_map.json
  claude\skills\        Claude skills (manly-ad-standards, ...)
  claude\scheduled-tasks\  the scheduled tasks' instructions (recreated in the app on the new laptop)
  claude\config\        manly-config.json and the watch files
  peeak-appdata\        peeak.'s own data: settings, standing answers, lessons, job memory, history (exported through
                        peeak., since Claude's tools only see a private copy of %APPDATA%)
  requirements\         the exact Python packages (global Python 3.12 and peeak.'s .venv)
  RESTORE ON NEW LAPTOP.ps1, READ ME FIRST.txt
Never copied: video/audio, .pyc, the Pics.io key file, a Notion key file, Telegram or GitHub tokens, Claude's logins. The
build stops a file that holds a key (ntn_/secret_ Notion keys, the Pics.io key, sk-ant-, ghp_/github_pat_, a Telegram bot token).
"""
import ctypes, hashlib, json, os, re, shutil, string, subprocess, sys, time

H = os.path.expanduser("~")
HERE = os.path.dirname(os.path.abspath(__file__))
KIT_FILES = ("START HERE.bat", "START HERE - automatic.bat", "RESTORE ON NEW LAPTOP.ps1", "READ ME FIRST - HOW TO USE THIS KIT.txt",
             "CLAUDE - READ THIS FIRST.md")
BETA = os.path.dirname(HERE)
LABEL = "PHAT BOI"
KIT = "NEW LAPTOP KIT"
MEDIA = re.compile(r"\.(pyc|pyo|wav|mp4|mov|mp3|m4a|aac|avi|mkv|webm|npy|npz|mxf|braw|r3d|prores|crdownload|tmp)$|\.tmp\.|^_(autofix|req)_heartbeat.*\.json$", re.I)
SKIP_DIRS = {"__pycache__", "node_modules", ".pytest_cache"}
PEEAK_SKIP = {".venv", "venv", "build", "dist", "cache"}      # rebuilt on the new laptop (the restore makes .venv)
SECRET_FILES = {"notion.json", "notion_mcp.json", "telegram.json", "pics api.txt", ".credentials.json", "credentials.json", "connections_secrets.json"}
KEYS = re.compile(r"\b(?:ntn|secret)_[A-Za-z0-9]{40,}|\bsk-ant-[A-Za-z0-9_\-]{20,}|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}"
                  r"|\b\d{8,10}:AA[A-Za-z0-9_\-]{33}\b")
PICS_KEY_FILE = os.path.join(H, "Desktop", "PICS API.txt")


def drive(label):
    buf = ctypes.create_unicode_buffer(261)
    for d in string.ascii_uppercase:
        root = d + ":\\"
        if os.path.exists(root) and ctypes.windll.kernel32.GetVolumeInformationW(root, buf, 261, None, None, None, None, 0) and buf.value == label:
            return root
    sys.exit(f"The {label} drive is not plugged in.")


def walk(src, rel, out, skip_dirs=(), media_ok=False, max_mb=None):
    for root, dirs, fs in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not (root == src and d in skip_dirs)]
        for f in fs:
            p = os.path.join(root, f)
            if f.lower() in SECRET_FILES or (not media_ok and MEDIA.search(f)):
                continue
            try:
                if max_mb and os.path.getsize(p) > max_mb * 1e6:
                    continue
            except OSError:
                continue
            out[os.path.join(rel, os.path.relpath(p, src))] = p
    return out


def peeak_appdata():
    """peeak.'s real %APPDATA%\\peeak, exported by peeak. itself into PEEAK\\cache\\appdata_export (GET /api/appdata/export)."""
    import urllib.request
    try:
        urllib.request.urlopen("http://127.0.0.1:8765/api/appdata/export", timeout=60).read()
    except Exception as e:
        print(f"  (peeak. isn't answering, so its data folder can't be exported: {e}; the last export is used if there is one)")
    return os.path.join(HERE, "cache", "appdata_export")


def files():
    out = {}
    # BETA-01, with peeak. minus its rebuildable folders (but WITH its git history)
    for name in os.listdir(BETA):
        p = os.path.join(BETA, name)
        if name in SKIP_DIRS:
            continue
        if os.path.isdir(p):
            if name == "PEEAK":
                walk(p, os.path.join("BETA-01", "PEEAK"), out, skip_dirs=PEEAK_SKIP)
            else:
                walk(p, os.path.join("BETA-01", name), out)
        elif not MEDIA.search(name) and name.lower() not in SECRET_FILES:
            out[os.path.join("BETA-01", name)] = p
    op = os.path.join(H, "Desktop", "OPTIMUM PRIDE")
    if os.path.isdir(op):
        walk(op, "OPTIMUM PRIDE", out, max_mb=60)
    proj = os.path.join(H, ".claude", "projects")
    mem_map = {}
    for key in (os.listdir(proj) if os.path.isdir(proj) else []):
        m = os.path.join(proj, key, "memory")
        prefix = re.sub(r"[^A-Za-z0-9]", "-", H) + "-"
        if os.path.isdir(m) and key.startswith(prefix) and "-AppData-" not in key:
            rel = key[len(prefix):]                       # e.g. "Desktop-BETA-01" (the folder under the user's profile)
            walk(m, os.path.join("claude", "memory", rel), out)
            mem_map[rel] = _guess_folder(rel)
    for sub in ("skills", "scheduled-tasks"):
        d = os.path.join(H, ".claude", sub)
        if os.path.isdir(d):
            walk(d, os.path.join("claude", sub), out)
    for name in os.listdir(os.path.join(H, ".claude")):
        if re.fullmatch(r"manly-.*\.json", name):
            out[os.path.join("claude", "config", name)] = os.path.join(H, ".claude", name)
    if os.path.isfile(os.path.join(H, ".claude", "CLAUDE.md")):
        out[os.path.join("claude", "config", "CLAUDE.md")] = os.path.join(H, ".claude", "CLAUDE.md")
    dist = os.path.join(HERE, "dist")
    for n in (os.listdir(dist) if os.path.isdir(dist) else []):
        if re.fullmatch(r"peeak-[\d.]+-beta-setup\.exe", n):
            out[os.path.join("peeak installer", n)] = os.path.join(dist, n)
    ad = peeak_appdata()
    if os.path.isdir(ad):
        walk(ad, "peeak-appdata", out)
    return out, mem_map


def _guess_folder(rel):
    """The project folder a memory key stands for: "Desktop-BETA-01" -> "Desktop\\BETA-01" (checked against the disk)."""
    for cand in (os.path.join(H, "Desktop", rel[len("Desktop-"):].replace("-", " ")) if rel.startswith("Desktop-") else None,
                 os.path.join(H, "Desktop", rel[len("Desktop-"):]) if rel.startswith("Desktop-") else None):
        if cand and os.path.isdir(cand):
            return os.path.relpath(cand, H)
    return rel.replace("-", "\\", 1)


md5 = lambda p: hashlib.md5(open(p, "rb").read()).hexdigest()


def requirements(kit):
    os.makedirs(os.path.join(kit, "requirements"), exist_ok=True)
    py = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Python", "Python312", "python.exe")
    for name, exe in (("python312.txt", py), ("peeak-venv.txt", os.path.join(HERE, ".venv", "Scripts", "python.exe"))):
        try:
            r = subprocess.run([exe, "-m", "pip", "freeze"], capture_output=True, text=True, timeout=120, creationflags=0x08000000)
            with open(os.path.join(kit, "requirements", name), "w", encoding="utf-8") as f:
                f.write(r.stdout)
        except Exception as e:
            print(f"  couldn't list the packages of {exe}: {e}")


def full_copies(root):
    """CLAUDE BACKUP\\FULL COPY, brought up to date with robocopy (copies new and changed files, never deletes): MANLY WORKS,
    OPTIMUM PRIDE (with videos), the CapCut projects (only while CapCut is closed) and Claude's past sessions. One refresh
    updates the kit and these together, so the move takes the newest of everything."""
    full = os.path.join(root, "FULL COPY")
    la = os.environ.get("LOCALAPPDATA", "")
    pairs = [(os.path.join(H, "Desktop", "MANLY WORKS"), os.path.join(full, "MANLY WORKS"), []),
             (os.path.join(H, "Desktop", "OPTIMUM PRIDE"), os.path.join(full, "OPTIMUM PRIDE"), [])]
    capcut_open = "capcut.exe" in subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/NH"], capture_output=True, text=True,
                                                 creationflags=0x08000000).stdout.lower()
    if not capcut_open:
        pairs.append((os.path.join(la, "CapCut", "User Data", "Projects", "com.lveditor.draft"),
                      os.path.join(full, "CapCut projects", "com.lveditor.draft"), []))
    proj = os.path.join(H, ".claude", "projects")
    prefix = re.sub(r"[^A-Za-z0-9]", "-", H) + "-"
    for key in (os.listdir(proj) if os.path.isdir(proj) else []):
        if key.startswith(prefix + "Desktop-"):
            pairs.append((os.path.join(proj, key), os.path.join(full, "Claude sessions", key[len(prefix):]), ["/XD", "memory"]))
    out = {"capcut_projects": "skipped: CapCut is open" if capcut_open else "copied"}
    for src, dst, extra in pairs:
        if not os.path.isdir(src):
            continue
        r = subprocess.run(["robocopy", src, dst, "/E", "/COPY:DAT", "/DCOPY:T", "/R:1", "/W:1", "/MT:8", "/NP", "/NFL", "/NDL", "/NJH"] + extra,
                           capture_output=True, text=True, errors="replace", creationflags=0x08000000)
        files = next((l.split() for l in r.stdout.splitlines() if l.strip().startswith("Files :")), [])
        out[os.path.relpath(dst, full)] = {"ok": r.returncode < 8, "copied_now": int(files[3]) if len(files) > 3 else None,
                                          "failed": int(files[6]) if len(files) > 6 else None}
        print(f"  FULL COPY\\{os.path.relpath(dst, full)}: {'ok' if r.returncode < 8 else 'PROBLEM'} ({out[os.path.relpath(dst, full)]['copied_now']} new or changed)", flush=True)
    return out


def main():
    root = os.path.join(drive(LABEL), "CLAUDE BACKUP")
    kit = os.path.join(root, KIT)
    fs, mem_map = files()
    pics = open(PICS_KEY_FILE, encoding="utf-8", errors="ignore").read().strip() if os.path.isfile(PICS_KEY_FILE) else ""
    held = []
    for r, p in list(fs.items()):
        if os.path.getsize(p) > 20e6 or os.path.splitext(p)[1].lower() in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".exe", ".zip", ".pdf"):
            continue
        t = open(p, encoding="utf-8", errors="ignore").read()
        if KEYS.search(t) or (len(pics) >= 12 and pics in t):
            held.append(r)
            del fs[r]
    if "--check" in sys.argv:
        bad = [r for r, p in fs.items() if not os.path.isfile(os.path.join(kit, r)) or md5(p) != md5(os.path.join(kit, r))]
        print(f"{kit}: {len(fs)} files, {len(bad)} missing or different")
        for r in bad[:20]:
            print("  ", r)
        return
    os.makedirs(kit, exist_ok=True)
    copied = 0
    for r, src in fs.items():
        out = os.path.join(kit, r)
        if os.path.isfile(out) and os.path.getsize(out) == os.path.getsize(src) and md5(out) == md5(src):
            continue
        os.makedirs(os.path.dirname(out), exist_ok=True)
        shutil.copy2(src, out)
        copied += 1
    keep = set(fs) | set(KIT_FILES) | {os.path.join("claude", "memory_map.json")}
    for d, _, names in os.walk(kit):         # what left this PC leaves the kit too (the requirements are rewritten below)
        for n in names:
            r = os.path.relpath(os.path.join(d, n), kit)
            if r not in keep and not r.startswith("requirements" + os.sep):
                os.remove(os.path.join(d, n))
    for d, _, _ in sorted(os.walk(kit), reverse=True):
        if d != kit and not os.listdir(d):
            os.rmdir(d)
    with open(os.path.join(kit, "claude", "memory_map.json"), "w", encoding="utf-8") as f:
        json.dump(mem_map, f, indent=1)
    requirements(kit)
    for name in KIT_FILES:
        shutil.copy2(os.path.join(HERE, "packaging", "new_laptop", name), os.path.join(kit, name))
    live = []
    for _ in range(3):                      # a file peeak. rewrote while it was copied (jobs.json each minute): copy it again
        bad = [r for r, p in fs.items() if md5(p) != md5(os.path.join(kit, r))]
        if not bad:
            break
        for r in bad:
            shutil.copy2(fs[r], os.path.join(kit, r))
        time.sleep(1)
    live = [r for r in bad if re.search(r"(jobs|engine_state|notify_state|frameio_autofix|feed|history|durations)\.json$|\.log$", r)]
    bad = [r for r in bad if r not in live]
    mb = round(sum(os.path.getsize(p) for p in fs.values()) / 1e6, 1)
    stamp = {"made": time.strftime("%Y-%m-%d %H:%M:%S"), "files": len(fs), "mb": mb, "copied_now": copied, "md5_mismatch": len(bad),
             "held_back_for_keys": held, "from_user": os.path.basename(H), "changing_while_copied": live,
             "installers": sorted((n for n in os.listdir(os.path.join(kit, "peeak installer")) if n.endswith(".exe")), reverse=True)
             if os.path.isdir(os.path.join(kit, "peeak installer")) else []}
    if "--kit-only" not in sys.argv:
        stamp["full_copy"] = full_copies(root)
    with open(os.path.join(kit, "kit.json"), "w", encoding="utf-8") as f:
        json.dump(stamp, f, indent=1)
    print(json.dumps(stamp, indent=1))
    if bad:
        sys.exit("MD5 mismatch: " + ", ".join(bad[:10]))


if __name__ == "__main__":
    main()
