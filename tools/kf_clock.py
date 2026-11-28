r"""Put a CapCut project's keyframes on CapCut's own clock: SOURCE time (BETA 0.05 R-CAPCUT-04, 2026-11-21).

usage: kf_clock.py "<CapCut project name or folder>"            dry run: every clip whose keyframes are timed from the
                                                                 clip start, and what its move does in CapCut today
       kf_clock.py "<project>" --write                          convert them in place (CapCut closed; backup first)

CapCut times a clip's keyframes as source_timerange.start + offset x speed (the media's own clock). The builds before
2026-11-21 wrote them from the clip's start (0 .. duration), so on a clip cut from later in the take every keyframe is
"already past" and CapCut holds the last value: a step zoom or a push never plays in the export (found on CR-007 v2's
export by the peeak. session; C-54's export showed the same on 2026-11-09). This adds each clip's source start (x speed)
to its offsets, so the move plays where the build planned it. Clips already on the source clock and clips starting at
source 0 are left alone. A clip with some keyframes on each clock (a reviewer's hand edit in CapCut on an old build) is
listed, not changed.
Use it only on a project the user OKs, in place (user 2026-11-23: one CapCut project per job, V1, no new versions;
R-CAPCUT-03): CapCut closed, its backup below is the snapshot that undoes it. It writes every timeline file CapCut may load (draft_info.json, draft_content.json and its template-2.tmp copy) and
the project-root copies, after backing them up to <project>\_kf_clock_backup_<date_time>.
"""
import glob, json, os, shutil, subprocess, sys, time

DRAFTS = os.path.expandvars(r"%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft")
HALF = 1e6 / 30 / 2


def classify(s, kl):
    s0 = (s.get("source_timerange") or {}).get("start") or 0
    sp = float(s.get("speed") or 1.0)
    dur = s["target_timerange"]["duration"]
    offs = [x["time_offset"] for x in kl]
    in_src = [s0 - HALF <= o <= s0 + dur * sp + HALF for o in offs]
    in_clip = [-HALF <= o <= dur + HALF for o in offs]
    if s0 <= HALF or all(in_src):
        return "ok"
    if all(in_clip) and (not any(in_src) or min(offs) < s0 - HALF):
        return "clip"                       # an old build's 0 .. duration (a hand-made CapCut keyframe is never before s0)
    return "mixed"


def scan(d, fix=False):
    rows = []
    for ti, t in enumerate(d.get("tracks", [])):
        if t.get("type") != "video":
            continue
        for k, s in enumerate(t.get("segments", []), 1):
            s0 = (s.get("source_timerange") or {}).get("start") or 0
            sp = float(s.get("speed") or 1.0)
            for kf in s.get("common_keyframes") or []:
                kl = kf.get("keyframe_list") or []
                if not kl:
                    continue
                c = classify(s, kl)
                if c == "ok":
                    continue
                vals = {tuple(x.get("values") or []) for x in kl}
                rows.append((t.get("name") or f"video {ti + 1}", k, kf.get("property_type", "?").replace("KFType", ""), c,
                             len(vals) > 1, s0, s["target_timerange"]["start"]))
                if fix and c == "clip":
                    for x in kl:
                        x["time_offset"] = int(round(s0 + x["time_offset"] * sp))
    return rows


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); return 2
    proj = a[0] if os.path.isdir(a[0]) else os.path.join(DRAFTS, a[0])
    write = "--write" in a
    if write and "CapCut.exe" in subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe"], capture_output=True, text=True).stdout:
        print("CapCut is open: close it first (it would overwrite the change)."); return 1
    files = [p for p in glob.glob(os.path.join(proj, "Timelines", "*", "*")) if os.path.basename(p) in
             ("draft_info.json", "draft_content.json", "template-2.tmp")]
    # project-root copies of the main timeline, template-2.tmp too (CR-007 v3 QC 2026-11-21: it was left on the old clock)
    files += [p for p in (os.path.join(proj, n) for n in ("draft_info.json", "draft_content.json", "template-2.tmp")) if os.path.isfile(p)]
    bk = os.path.join(proj, "_kf_clock_backup_" + time.strftime("%Y%m%d_%H%M%S")) if write else None
    total = moving = mixed = 0
    for p in files:
        try:
            d = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        rows = scan(d, fix=write)
        if not rows:
            continue
        rel = os.path.relpath(p, proj)
        for tn, k, prop, c, anim, s0, a0 in rows:
            total += 1; moving += anim and c == "clip"; mixed += c == "mixed"
            if anim or c == "mixed":
                print(f"{rel} | {tn} #{k} {prop} | {'MIXED clocks: left alone' if c == 'mixed' else 'moving, plays as one held value today'}"
                      f" | clip at {a0 / 1e6:.2f} s, source {s0 / 1e6:.2f} s")
        if write and any(r[3] == "clip" for r in rows):
            dst = os.path.join(bk, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(p, dst)
            tmp = p + ".kfclock.tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(d, fh, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, p)
    print(f"\n{total} keyframe tracks off CapCut's clock ({moving} of them moving moves that don't play today, {mixed} mixed)."
          + (f" Converted; backup in {bk}." if write and total - mixed > 0 else " Dry run: nothing written." if not write else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
