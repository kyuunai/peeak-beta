r"""peeak.'s own editing (the editor engine, stage 2, 2026-11-24; user: "can we build the video editor thing or engine inside Peak
right now?"). In the player you pick a clip and nudge it frame by frame; peeak. turns the nudges into tools\quick_fix.py fixes
(BETA 0.05 PR-STUDIO-04, the fast lane): a dry run shows exactly what would change, then Apply writes them into the CapCut
project V1 in place (quick_fix's own snapshot, lock, read-back check and undo on any surprise) and re-renders the previews.
No AI, no CapCut window: CapCut stays for the final export.

ops are what the page sends: [{"track": "A-ROLL" | "B-ROLL" | "CAPTIONS" | "HOOK" | "EMOJI" ..., "index": n (1-based, as the
player numbers clips on that track), "frame": a frame inside the clip (its moment, for every-timeline edits), "edge": "head" |
"tail" (A-ROLL: a trim with ripple; N > 0 takes N frames off, N < 0 gives them back) or "start" | "end" | "both" (any other
track: the edge moves N frames later, N < 0 earlier), "n": frames}].

Every-timeline mode (the default, like notes' "every timeline with this moment"): the fix names this timeline first, then the
others, and picks the clip by its moment (f<frame>), so a body edit lands in BODY and in every hook timeline's copy of the body.
"""
import re

TRACK_RX = re.compile(r"^[A-Z][A-Z0-9 _-]{0,30}$")
TRIM_EDGES, MOVE_EDGES = ("head", "tail"), ("start", "end", "both")
MAX_F = 6                   # studio.fast_lane_max_f: bigger changes are a note for the editor (or Ask peeak.)


def merge(ops):
    """The page's nudges, merged per clip and edge (three +1s are one +3), zeros dropped; bad ones raise ValueError."""
    out, order = {}, []
    for o in ops or []:
        if not isinstance(o, dict):
            raise ValueError("each edit is an object")
        track = str(o.get("track") or "").upper()
        edge = str(o.get("edge") or "")
        if not TRACK_RX.match(track):
            raise ValueError(f"not a track: {track[:30]!r}")
        if track == "A-ROLL" and edge not in TRIM_EDGES:
            raise ValueError("A-roll clips are trimmed at their head or tail (trim only, never moved)")
        if track != "A-ROLL" and edge not in MOVE_EDGES:
            raise ValueError(f"{track} clips move by their start, end or both")
        try:
            index, frame, n = int(o.get("index")), int(o.get("frame")), int(o.get("n"))
        except (TypeError, ValueError):
            raise ValueError("index, frame and n are whole numbers")
        if index < 1 or frame < 0:
            raise ValueError("index starts at 1, frames at 0")
        k = (track, index, edge)
        if k not in out:
            out[k] = {"track": track, "index": index, "frame": frame, "edge": edge, "n": 0}
            order.append(k)
        out[k]["n"] += n
    res = [out[k] for k in order if out[k]["n"]]
    for o in res:
        if abs(o["n"]) > MAX_F:
            raise ValueError(f"{o['track']} {o['index']} {o['edge']}: {o['n']:+d} frames is over the fast lane's {MAX_F}: "
                             "for a bigger change add a note or ask peeak.")
    return res


def fix_args(ops, timeline, timelines=(), every=True):
    """quick_fix.py arguments for merged ops. every=True names this timeline first and the others after it, with the clip
    picked by its moment, so the same moment changes everywhere it appears."""
    names = [timeline] + [t for t in timelines if t != timeline] if every else [timeline]
    tl = ",".join(names)
    args = []
    for o in ops:
        sel = f"f{o['frame']}" if every and len(names) > 1 else str(o["index"])
        kind = "--trim" if o["track"] == "A-ROLL" else "--move"
        args += [kind, f"{tl}:{o['track']}:{sel}:{o['edge']}={o['n']}"]
    return args


def describe(o):
    """One plain line for the list of pending edits."""
    n, e = o["n"], o["edge"]
    if o["track"] == "A-ROLL":
        what = f"{abs(n)} frame{'s' if abs(n) != 1 else ''} {'off' if n > 0 else 'back on'} the {e}"
    else:
        what = f"{'whole clip' if e == 'both' else e} {abs(n)} frame{'s' if abs(n) != 1 else ''} {'later' if n > 0 else 'earlier'}"
    return f"{o['track']} {o['index']}: {what}"
