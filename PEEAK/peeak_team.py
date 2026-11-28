r"""Each running job's team, for the "peeak. works" panel (user, 2026-11-23: "a peeak. jobs tab ... each job's tab shows its
editor, strategist and final QA").

lanes(checklist) is pure: it takes the build's exact steps (tools\build_progress.py scan()["steps"], each
{"id", "label", "done", "at"}) and groups them by who does them:

    editor      brief, prep, master, audio, cut, cut_words, plan, capcut, editor_r0  (the whole video first)
                + editor_rN / gate_rN of each fix round
    strategist  strategist_rN ("Strategist review n of 2" or "of 3")
    qa          quality (the final QA)
    handover    previews, handover

Each lane is {"who", "icon", "title", "state": "waiting"|"working"|"done", "text", "done", "of"}. The lane working now is
the one that owns the first step not done (the same "current step" the pot shows), so only one lane works at a time,
like the team itself: the editor builds, the strategist reviews, the editor fixes, the strategist re-checks, then QA.
Counts are exact (memory accurate-percentages): no clock and no guess.
"""

EDITOR_BUILD = ("brief", "prep", "master", "audio", "cut", "cut_words", "plan", "capcut")

LANES = (("editor", "✂", "Editor"), ("strategist", "🎯", "Strategist"), ("qa", "🔍", "Final QA"), ("handover", "📦", "Hand-over"))


def _who(sid):
    base = str(sid or "").partition("_r")[0]
    if base in EDITOR_BUILD or base in ("editor", "gate"):
        return "editor"
    if base == "strategist":
        return "strategist"
    if base == "quality":
        return "qa"
    if base in ("previews", "handover"):
        return "handover"
    return "editor"


# what each step's worker is doing while that step isn't done yet (the steps are named by the file they leave)
DOING = {"brief": "writing the brief", "prep": "downloading and prepping the footage", "master": "joining the takes",
         "audio": "analysing the audio", "cut": "making the cut", "cut_words": "timing the cut's words",
         "plan": "planning captions, B-roll and the look", "capcut": "writing the CapCut project",
         "editor": "finishing the editor's part", "gate": "running the machine check", "previews": "rendering the previews",
         "handover": "handing it over"}


def _doing(step):
    return DOING.get(str(step.get("id") or "").partition("_r")[0]) or str(step.get("label") or "")


def _planned(mine):
    """The number of reviews planned, from the labels ("Strategist review 1 of 2"), else the count of review steps."""
    import re
    ns = [int(m.group(1)) for s in mine for m in [re.search(r"of (\d+)", str(s.get("label") or ""))] if m]
    return max(ns) if ns else len(mine)


def _round(sid):
    _, _, rnd = str(sid or "").partition("_r")
    return int(rnd) if rnd.isdigit() else None


def lanes(checklist):
    """The team lanes from a build's steps, or [] when there are no steps (an older kit without ids)."""
    steps = [s for s in checklist or [] if isinstance(s, dict) and s.get("id")]
    if not steps:
        return []
    cur = next((s for s in steps if not s.get("done")), None)
    out = []
    for who, icon, title in LANES:
        mine = [s for s in steps if _who(s["id"]) == who]
        if not mine:
            continue
        done = sum(1 for s in mine if s.get("done"))
        working = cur is not None and _who(cur["id"]) == who
        state = "done" if done == len(mine) else "working" if working else "waiting"
        text = ""
        if who == "editor":
            fixes = sorted({_round(s["id"]) for s in mine if _round(s["id"])})
            build_done = all(s.get("done") for s in mine if s["id"].split("_r")[0] in EDITOR_BUILD or s["id"] == "editor_r0")
            if working:
                rnd = _round(cur["id"])
                text = (f"Fix round {rnd}: " if rnd else "Building the whole video: ") + _doing(cur)
            elif state == "done":
                text = "Whole video built" + (f", {len(fixes)} fix round{'s' if len(fixes) != 1 else ''} done" if fixes else "")
            elif build_done:
                text = "Whole video built · waiting for the strategist's list"
            else:
                text = "Starts the build"
        elif who == "strategist":
            of, n_done = _planned(mine), done
            if working:            # the step's own label is exact ("Strategist review 1 of 2"), also when steps finished out of order
                text = str(cur.get("label") or f"Review {n_done + 1} of {of}") + (" · the whole video" if _round(cur["id"]) == 0 else " · the fixes")
            elif state == "done":
                text = f"{n_done} review{'s' if n_done != 1 else ''} done"
            else:
                text = f"{n_done} of {of} reviews done · next once the editor is done" if n_done else f"Reviews after the whole video ({of} by default)"
        elif who == "qa":
            text = "Checking everything" if working else "Passed" if state == "done" else "After the last review"
        else:
            text = _doing(cur).capitalize() if working else "Ready for you" if state == "done" else "Previews, then yours"
        out.append({"who": who, "icon": icon, "title": title, "state": state, "text": text, "done": done, "of": len(mine)})
    return out
