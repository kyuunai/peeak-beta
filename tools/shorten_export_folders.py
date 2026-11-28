"""Shorten job export folders in FINAL EDITS to just the batch and job code.

  "Batch 46_CR-059 _USA_Yapper_..._the editor_a strategist"  ->  "Batch 46_CR-059"
  "Oct26_C-54 _Creator C_USA_..."         ->  "Oct26_C-54"

Usage: shorten_export_folders.py [--write]
Without --write it only prints what it would do.

CapCut projects that use a file from an export folder as media (old C-code jobs used
REVISION files) get their paths moved to the new folder name, so nothing goes offline.
Each changed CapCut file is backed up to <project>\\_rename_backup_<time>\\ first.
A project whose files were written in the last 15 minutes is treated as open and refused.
"""
import json, os, re, shutil, sys, time

H = os.path.expanduser("~")
CFG = json.load(open(os.path.join(H, ".claude", "manly-config.json"), encoding="utf-8"))
EXPORTS = os.path.join(CFG["work_dir"].replace("/", os.sep), "FINAL EDITS")
DRAFTS = CFG["capcut_drafts_dir"].replace("/", os.sep)
WRITE = "--write" in sys.argv
L = lambda p: p if p.startswith("\\\\?\\") else "\\\\?\\" + os.path.abspath(p)
CODE = re.compile(r"^\s*(\S.*?_(?:CR|C)-\d+)")


def plan():
    out = []
    for month in sorted(os.listdir(EXPORTS)):
        mdir = os.path.join(EXPORTS, month)
        if not os.path.isdir(mdir) or not re.match(r"^[A-Z]{3} WORKS \d{4}$", month):
            continue
        names = os.listdir(mdir)
        for name in sorted(names):
            if not os.path.isdir(os.path.join(mdir, name)):
                continue
            m = CODE.match(name)
            if not m:
                print(f"skip (no batch/code found): {month}\\{name}")
                continue
            new = m.group(1).strip()
            if new == name:
                continue
            if new in names or any(o[1] == month and o[3] == new for o in out):
                sys.exit(f"REFUSED: {month}\\{new} would exist twice.")
            out.append((mdir, month, name, new))
    return out


def capcut_edits(renames):
    """Return {file: new_text} for CapCut files that point into a renamed folder."""
    pairs = []
    for mdir, month, old, new in renames:
        for sep in ("/", "\\\\", "\\"):
            a = sep.join(["FINAL EDITS", month, old]) + sep
            b = sep.join(["FINAL EDITS", month, new]) + sep
            pairs.append((a, b))
    edits = {}
    for root, dirs, files in os.walk(DRAFTS):
        dirs[:] = [d for d in dirs if not d.startswith(("_rename_backup_", "_snap_backup_", "_cut_restore_backup_"))]
        for f in files:
            p = os.path.join(root, f)
            if not f.endswith((".json", ".bak", ".tmp", ".json.bak")) or os.path.getsize(p) > 80_000_000:
                continue
            try:
                t = open(p, encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                continue
            if "FINAL EDITS" not in t:
                continue
            n = t
            for a, b in pairs:
                n = n.replace(a, b)
            if n != t:
                edits[p] = n
    return edits


def main():
    renames = plan()
    if not renames:
        print("Nothing to rename.")
        return
    for _, month, old, new in renames:
        print(f"{month}\\{old}\n    -> {new}")
    edits = capcut_edits(renames)
    projects = {}
    for p in edits:
        proj = os.path.relpath(p, DRAFTS).split(os.sep)[0]
        projects.setdefault(proj, []).append(p)
    now = time.time()
    for proj, files in sorted(projects.items()):
        pdir = os.path.join(DRAFTS, proj)
        recent = [p for p in files if now - os.path.getmtime(p) < 900]
        print(f"CapCut {proj}: {len(files)} file(s) to repoint" + (" - REFUSED, written in the last 15 min (open?)" if recent else ""))
        if recent:
            sys.exit("Close that project in CapCut (or wait) and run again. Nothing was changed.")
    if not WRITE:
        print(f"\nDry run: {len(renames)} folder(s), {len(edits)} CapCut file(s). Add --write to do it.")
        return
    stamp = time.strftime("%Y%m%d_%H%M%S")
    for proj, files in projects.items():
        bdir = os.path.join(DRAFTS, proj, "_rename_backup_" + stamp)
        for p in files:
            dst = os.path.join(bdir, os.path.relpath(p, os.path.join(DRAFTS, proj)))
            os.makedirs(L(os.path.dirname(dst)), exist_ok=True)
            shutil.copy2(L(p), L(dst))
    done = []
    try:
        for mdir, month, old, new in renames:
            os.rename(L(os.path.join(mdir, old)), L(os.path.join(mdir, new)))
            done.append((mdir, old, new))
    except OSError as e:
        for mdir, old, new in reversed(done):
            os.rename(L(os.path.join(mdir, new)), L(os.path.join(mdir, old)))
        sys.exit(f"REFUSED: could not rename ({e}); a file there may be open. Everything put back as it was.")
    for p, t in edits.items():
        with open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write(t)
    print(f"\nRenamed {len(done)} folder(s); repointed {len(edits)} CapCut file(s) in {len(projects)} project(s) (backups _rename_backup_{stamp}).")


if __name__ == "__main__":
    main()
