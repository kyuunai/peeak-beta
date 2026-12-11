r"""CapCut's main-track magnet and packed B-roll (CR-007 v2, 2026-11-21).

What happens: a timeline saved with config.maintrack_adsorb = true (our Mac-captured template has it on) is fine until
CapCut switches to it the first time. On an extra timeline (H2, H3, ... BODY; never the main one, which CapCut opens
first and just switches the magnet off) CapCut then closes every gap on the B-ROLL track: all B-roll clips end up back
to back from frame 0, off their words, and that is saved in draft_content.json. Seen on C-88 H2/H3, C-89 H2,
C-90 v1 H2/H3 and CR-007 v2 H2/H3; a B-roll track with no gaps (CR-071) or no B-roll track is not touched.

usage: capcut_magnet.py "<project name or folder>" [--check | --off | --unpack] [--write]
  --check   (default) per timeline: magnet on/off in draft_info.json and draft_content.json, opened in CapCut or not,
            and PACKED when draft_content's B-ROLL runs back to back from f0 while draft_info's does not.
  --off     set maintrack_adsorb false in every timeline file (draft_info.json, draft_content.json, template-2.tmp)
            of the project, so no extra timeline can get packed. Changes nothing else.
  --unpack  put each packed timeline's B-roll back on its draft_info.json start (and length), matched by segment id.
            Only B-ROLL target starts and lengths change; hand edits elsewhere in draft_content.json stay.
  --write   make the change (without it: a dry run). CapCut must be closed. Backups go in the project folder
            (_magnet_backup_<time>). The file's own JSON layout is kept.
Exit 1 on --check when a timeline is PACKED. check_project() is also used by tools\qc_project.py (broll-packed FAIL).
"""
import json, os, shutil, subprocess, sys, time

ROOT = os.path.expandvars(r"%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft")
F = 1e6 / 30
FILES = ("draft_info.json", "draft_content.json", "template-2.tmp")


def project_dir(p):
    return p if os.path.isdir(os.path.join(p, "Timelines")) else os.path.join(ROOT, p)


def _load(fn):
    try:
        raw = open(fn, encoding="utf-8").read()
        return raw, json.loads(raw)
    except (OSError, ValueError):
        return None, None


def _fmt(raw, d):
    for kw in ({"ensure_ascii": False}, {"ensure_ascii": False, "separators": (",", ":")},
               {"ensure_ascii": True}, {"ensure_ascii": True, "separators": (",", ":")}):
        if json.dumps(d, **kw) == raw:
            return kw
    return {"ensure_ascii": False}


def _broll(j):
    t = [x for x in j.get("tracks", []) if x.get("name") == "B-ROLL"]
    return t[0]["segments"] if t else None


def _packed_from_zero(segs):
    if not segs or len(segs) < 2 or segs[0]["target_timerange"]["start"] > 2:
        return False
    for a, b in zip(segs, segs[1:]):
        if abs(a["target_timerange"]["start"] + a["target_timerange"]["duration"] - b["target_timerange"]["start"]) > 2:
            return False
    return True


def check_project(p):
    """[{timeline, main, info_magnet, content_magnet, opened, packed, starts_info, starts_content}] for every timeline."""
    P = project_dir(p)
    pj = json.load(open(os.path.join(P, "Timelines", "project.json"), encoding="utf-8"))
    rows = []
    for t in pj["timelines"]:
        d = os.path.join(P, "Timelines", t["id"])
        _, ci = _load(os.path.join(d, "draft_info.json"))
        _, cc = _load(os.path.join(d, "draft_content.json"))
        bi, bc = (_broll(ci) if ci else None), (_broll(cc) if cc else None)
        rows.append({
            "timeline": t.get("name"), "id": t["id"], "main": t["id"] == pj.get("main_timeline_id"),
            "info_magnet": (ci or {}).get("config", {}).get("maintrack_adsorb") if ci else None,
            "content_magnet": (cc or {}).get("config", {}).get("maintrack_adsorb") if cc else None,
            "opened": bool(cc and any(x.get("flag") == 2 for x in cc.get("tracks", []))),
            "packed": bool(bi and bc and _packed_from_zero(bc) and not _packed_from_zero(bi)),
            "starts_info": [round(s["target_timerange"]["start"] / F) for s in (bi or [])],
            "starts_content": [round(s["target_timerange"]["start"] / F) for s in (bc or [])],
        })
    return rows


def capcut_running():
    """Asked twice; when Windows still can't tell (tasklist failed or timed out) CapCut counts as open (2026-12-05, as
    peeak. and quick_fix.py): an error used to mean "closed", and the write then went into an open project."""
    err = None
    for _ in range(2):
        try:
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/NH"], capture_output=True, text=True, timeout=30).stdout
            return "capcut.exe" in out.lower()
        except (OSError, subprocess.SubprocessError) as e:
            err = e
    print(f"(could not tell whether CapCut is running: {type(err).__name__}: {err}; counted as open, to be safe)", file=sys.stderr)
    return True


def _backup(P, files):
    bk = os.path.join(P, "_magnet_backup_" + time.strftime("%Y%m%d_%H%M%S"))
    os.makedirs(bk, exist_ok=True)
    for fn in files:
        rel = os.path.relpath(fn, P).replace(os.sep, "__")
        shutil.copy2(fn, os.path.join(bk, rel))
    return bk


def main():
    if len(sys.argv) < 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    P = project_dir(sys.argv[1]); write = "--write" in sys.argv
    mode = "--off" if "--off" in sys.argv else "--unpack" if "--unpack" in sys.argv else "--check"
    rows = check_project(P)
    if mode == "--check":
        for r in rows:
            print(f'{r["timeline"]:6} {"main " if r["main"] else "extra"} magnet info={r["info_magnet"]} content={r["content_magnet"]}'
                  f' {"opened" if r["opened"] else "not opened"}{"  PACKED: B-roll " + str(r["starts_content"]) + " should be " + str(r["starts_info"]) if r["packed"] else ""}')
        sys.exit(1 if any(r["packed"] for r in rows) else 0)
    if write and capcut_running():
        sys.exit("Quit CapCut first (it would save over the change).")
    plan = []   # (file, raw, json, kw)
    for r in rows:
        d = os.path.join(P, "Timelines", r["id"])
        targets = [os.path.join(d, f) for f in FILES]
        if r["main"]:
            targets += [os.path.join(P, f) for f in FILES]      # the root copies mirror the main timeline
        for fn in targets:
            raw, j = _load(fn)
            if j is None or "config" not in j:
                continue
            changed = []
            if mode == "--off" and j["config"].get("maintrack_adsorb") is not False:
                j["config"]["maintrack_adsorb"] = False; changed.append("maintrack_adsorb -> false")
            if mode == "--unpack" and r["packed"] and os.path.basename(fn) != "draft_info.json":
                _, ci = _load(os.path.join(d, "draft_info.json"))
                want = {s["id"]: s for s in _broll(ci)}
                for s in _broll(j):
                    w = want.get(s["id"])
                    if not w or s["material_id"] != w["material_id"]:
                        sys.exit(f'{r["timeline"]}: B-roll segment {s["id"][:8]} has no match in draft_info.json; fix by hand')
                    if s["target_timerange"]["start"] != w["target_timerange"]["start"]:
                        changed.append(f'B-roll {s["id"][:8]} f{s["target_timerange"]["start"]/F:.0f} -> f{w["target_timerange"]["start"]/F:.0f}')
                        s["target_timerange"]["start"] = w["target_timerange"]["start"]
                        s["target_timerange"]["duration"] = w["target_timerange"]["duration"]
            if changed:
                plan.append((fn, raw, j, _fmt(raw, j)))
                print(f'{r["timeline"]:6} {os.path.relpath(fn, P)}: ' + "; ".join(changed))
    if not plan:
        print("nothing to change"); return
    if not write:
        print("dry run: add --write"); return
    bk = _backup(P, [p[0] for p in plan])
    for fn, raw, j, kw in plan:
        open(fn, "w", encoding="utf-8").write(json.dumps(j, **kw))
    print(f"written {len(plan)} file(s); backup {bk}")


if __name__ == "__main__":
    main()
