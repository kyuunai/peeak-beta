r"""peeak.'s media bin (roadmap 2c, 2026-11-27): one search box over every B-roll source, with filters. A clip goes into the
pinned note's text (the page) or onto the timeline (Add here: review_server.libadd_job). Built on the lead's Review Room
Library (rr_library.py: the ranked word search, the synonym table, the who / shot / beat / real-AI / length filters, hover-play
and tags), made ours (user 2026-11-27: "whatever makes it better lets make it ours").

Sources (src):
  pics    Pics.io's B-ROLL collection, newest upload first: tools\broll_suggest.py picsio_rows() (tools\picsio_get.py --list,
          search only; AI, bar-soap, pump-bottle and old-pack clips and same-file twins are left out there), kept in
          cache\picsio_broll_rows.json and read again in the background after an hour. A card's picture is the Drive file's
          own thumbnail; hover-play is the first 8 s of Pics.io's own small preview video (both Drive ids come from that list),
          made with ffmpeg into cache\media_thumbs and cache\media_prev. Only ids from the list are fetched, and never with
          the Pics.io key (it stays with picsio_get.py, CO-ACCESS-01).
  lib     the B-roll library on PHAT BOI: MANLY CONTENTS\_LIBRARY_INDEX.csv (tagged, with good-ad use), the folder from
          ~\.claude\manly-config.json library_dir, found by its drive label when the letter changes (peeak_paths); a
          library with no _LIBRARY_INDEX.csv is listed by its file and folder names, like a folder.
  folder  peeak.'s Setup > B-roll folders other than the library: a folder's own _LIBRARY_INDEX.csv when it has one, else its
          files by file and folder names (peeak_media's index of that folder).
Our rules over the lead's:
  - never listed: clips in STANDARDS\library blocklist.json / rejected.json (broll_suggest.banned(), R-BROLL-04), other
    creators' raw takes (CREATOR RAW) and clips the index rates poor;
  - greyed and listed after the fresh ones: clips the last jobs used (tools\broll_recent.py through
    broll_suggest.recent_avoid(), R-BROLL-03; Pics.io clips by asset id);
  - AI clips are left out of clip jobs (CO-AI-01); only an AI job lists them, with the Real / AI filter.
Read-only on every source.
"""
import csv, math, os, re, sys, threading, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), "tools")
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import peeak_media as PM          # noqa: E402
import peeak_paths as PP          # noqa: E402

PICS_CACHE = os.path.join(PM.CACHE, "picsio_broll_rows.json")
PICS_TTL, PICS_RETRY, RECENT_TTL = 3600, 300, 600
DRIVE_THUMB = "https://drive.google.com/thumbnail?id={}&sz=w320"
DRIVE_FILE = "https://drive.usercontent.google.com/download?id={}&export=download&confirm=t"   # link-shared, as picsio_get.py
DRIVE_ID, PICS_ID = re.compile(r"[\w-]{10,120}"), re.compile(r"[0-9a-f]{24}")
ST = globals().get("ST") or {"pics": None, "pics_at": 0.0, "pics_busy": False, "pics_state": "not read yet",
                             "recent": None, "recent_at": 0.0, "recent_busy": False, "csv": {}, "built": None, "sig": None}

# words an editor types -> words the tags use (the lead's table)
SYN = {"boy": "son teen", "son": "boy teen", "teen": "boy son", "kid": "boy son teen kids", "mom": "mum mother", "mum": "mom mother",
       "mother": "mum mom", "dad": "father husband man", "husband": "dad man", "grandma": "grandmother granny nan",
       "bo": "odour smell stink sweat", "odor": "odour smell", "stink": "smell odour", "smelly": "smell odour",
       "sweat": "sweaty sweating", "shower": "bathroom", "wash": "bodywash", "bodywash": "wash bottle",
       "deo": "deodorant", "gift": "gifting present box", "present": "gift", "box": "pack", "green": "new",
       "happy": "smile smiling laugh", "sad": "upset", "gross": "disgusted", "disgust": "disgusted",
       "acne": "pimples spots skin", "armpit": "pit underarm", "pits": "armpit underarm", "science": "mechanism cgi",
       "ingredients": "ingredient natural", "chemicals": "chemical toxic villain", "competitor": "brandx"}
STOP = {"a", "an", "the", "of", "in", "on", "with", "and", "or", "to", "at", "his", "her", "their", "is", "for", "after", "before", "from", "into"}
WHO = (("son", ("boy", "son", "teen", "kid")), ("mum", ("mum", "mom", "mother", "woman")),
       ("grandma", ("grandma", "grandmother", "granny", "elderly")), ("dad", ("man", "dad", "husband", "father")),
       ("hands", ("hand",)), ("none", ("none",)), ("cgi", ("cgi", "3d")))
POOR = ("poor", "bad", "reject")
PUBLIC = ("ref", "src", "name", "folder", "dur", "people", "action", "setting", "objects", "emotion", "shot", "beats", "keywords",
          "quality", "note", "source", "ai", "uses", "editors", "lines", "uploaded", "lid", "who", "noteline", "page")


def _stem(w):
    for suf in ("ing", "ies", "es", "ed", "s"):
        if len(w) > 4 and w.endswith(suf):
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def _words(s):
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", (s or "").lower())]


def _who(people):
    """son / mum / grandma / dad / hands / none / cgi, by whole words (the lead's substrings made "person" a son)."""
    toks = set(re.findall(r"[a-z0-9]+", (people or "").lower()))
    tags = [k for k, ws in WHO if any(w in toks or w + "s" in toks for w in ws)]
    return tags or (["none"] if not toks else ["other"])


def _num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _tool(name):
    """A BETA-01 tool module (tools\\broll_suggest.py), loaded again when its file changes."""
    import importlib
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    m = importlib.import_module(name)
    try:
        mt = os.path.getmtime(m.__file__)
        if getattr(m, "_mt", mt) != mt:
            m = importlib.reload(m)
        m._mt = mt
    except OSError:
        pass
    return m


# ---------- the sources ----------
def _pics_read():
    try:
        bs = _tool("broll_suggest")
        rows, state = bs.picsio_rows(None)
        if rows:
            ST["pics"] = rows
            PM.jsave(PICS_CACHE, {"at": time.time(), "state": state, "rows": rows})
        ST["pics_state"] = state if rows else state + (" (the last list is shown)" if ST["pics"] else "")
        tool = getattr(bs, "PICSIO_GET", None)
        no_tool = bool(tool) and not os.path.isfile(tool)      # a kit without picsio_get.py: looked at again in an hour, not 5 min
        ST["pics_at"] = time.time() if rows or no_tool else time.time() - PICS_TTL + PICS_RETRY    # a failed read is tried again in 5 min
    except Exception as e:
        ST["pics_state"], ST["pics_at"] = f"not reachable: {e.__class__.__name__}", time.time() - PICS_TTL + PICS_RETRY
    finally:
        ST["pics_busy"] = False


def pics_rows():
    """Pics.io's B-ROLL rows (newest first): the kept list at once, read again in the background when it's an hour old."""
    if ST["pics"] is None:
        c = PM.jload(PICS_CACHE, None) or {}
        ST["pics"] = c.get("rows") or []
        ST["pics_at"], ST["pics_state"] = float(c.get("at") or 0), c.get("state") or "reading the list…"
    if time.time() - ST["pics_at"] > PICS_TTL and not ST["pics_busy"]:
        ST["pics_busy"] = True
        threading.Thread(target=_pics_read, daemon=True).start()
    return ST["pics"]


def _recent_read():
    try:
        ids, names, pics, line = _tool("broll_suggest").recent_avoid()
        ST["recent"] = {"ids": set(ids), "pics": set(pics), "line": line}
    except Exception:
        ST["recent"] = ST["recent"] or {"ids": set(), "pics": set(), "line": ""}
    finally:
        ST["recent_at"], ST["recent_busy"] = time.time(), False


def recent():
    """What the last jobs used (broll_recent.py's AVOID line): library IDs, Pics.io asset ids and the whole line, lower case.
    Names are found in the line itself: a file name can have spaces, so the space-separated list can't be split."""
    if (ST["recent"] is None or time.time() - ST["recent_at"] > RECENT_TTL) and not ST["recent_busy"]:
        ST["recent_busy"] = True
        threading.Thread(target=_recent_read, daemon=True).start()
    return ST["recent"] or {"ids": set(), "pics": set(), "line": ""}


def _csv(root):
    """A folder's _LIBRARY_INDEX.csv rows (the same list object until the file changes), or None without one."""
    f = os.path.join(root, "_LIBRARY_INDEX.csv")
    try:
        mt = os.path.getmtime(f)
    except OSError:
        return None
    c = ST["csv"].get(f)
    if not c or c[0] != mt:
        with open(f, encoding="utf-8-sig", newline="") as fh:
            c = (mt, list(csv.DictReader(fh)))
        ST["csv"][f] = c
    return c[1]


def _row(src, ref, name, folder, line, **kw):
    r = {k: v for k, v in kw.items() if v not in (None, "")}
    r.update(ref=ref, src=src, name=name, folder=folder, noteline=line, dur=round(_num(kw.get("dur")), 2))
    r["who"] = _who(r.get("people"))
    r["ai"] = str(r.get("source") or "").lower().startswith("ai")
    fields = {3: f"{r.get('keywords', '')} {r.get('action', '')}",
              2: " ".join(str(r.get(k, "")) for k in ("people", "setting", "objects", "emotion", "beats")),
              1: f"{name} {folder} {r.get('shot', '')} {r.get('note', '')} {r.get('source', '')}"}
    r["_w"] = {wt: set(_words(t)) for wt, t in fields.items()}
    r["_s"] = {wt: " " + " ".join(ws) for wt, ws in r["_w"].items()}      # " word word": a prefix is " " + it, found in C
    return r


def _tagged(src, ref, line, x):
    """A row of a _LIBRARY_INDEX.csv, or None for the ones never listed (other creators' raw takes, poor quality)."""
    p = (x.get("path") or "").replace("/", os.sep)
    if not p or "CREATOR RAW" in p.upper() or (x.get("quality") or "").lower() in POOR:
        return None
    name = os.path.basename(p)
    m = PM.LIB_ID.search(name)
    try:
        uses = int(x.get("good_ad_uses") or 0)
    except ValueError:
        uses = 0
    return _row(src, ref(p), name, os.path.dirname(p), line(p), dur=x.get("dur"), people=x.get("people"), action=x.get("action"),
                setting=x.get("setting"), objects=x.get("objects"), emotion=x.get("emotion"), shot=x.get("shot"),
                beats=x.get("beats"), keywords=x.get("keywords"), quality=x.get("quality"), note=x.get("note"),
                source=x.get("source"), uses=uses, editors=x.get("good_ad_editors"), lines=x.get("good_ad_lines"),
                lid=m.group(1) if m else "", orig=os.path.basename((x.get("original_path") or "").replace("\\", "/")))


def _named(src, ref, rel, line):
    """A clip known by its file and folder names only (a folder with no _LIBRARY_INDEX.csv), or None for other creators' raw
    takes."""
    if "CREATOR RAW" in rel.upper():
        return None
    text = re.sub(r"[_\-.]+", " ", os.path.splitext(rel)[0].replace(os.sep, " "))
    name = os.path.basename(rel)
    m = PM.LIB_ID.search(name)
    return _row(src, ref, name, os.path.dirname(rel), line, keywords=text, people=text.lower(),
                source="ai" if re.search(r"\bai\b", text, re.I) else "folder", lid=m.group(1) if m else "")


def _rows():
    """Every clip the bin can list, from every source (banned and recent are applied per search), built again only when
    a source changes."""
    lib = PM.library_root()
    pics, lrows = pics_rows(), (_csv(lib) if lib else None)
    # friends' bug report, 2026-12-01: a library with no _LIBRARY_INDEX.csv added no clips at all; its files by name instead
    lidx = PM.index_of(lib).get("index") if lib and lrows is None else None
    others = [(n, r) for n, r in enumerate(PM.roots()) if not lib or os.path.normcase(r) != os.path.normcase(lib)]
    per = [(n, r, _csv(r)) for n, r in others]
    per = [(n, r, c, None if c is not None else PM.index_of(r).get("index")) for n, r, c in per]
    sig = (lib, id(lrows), id(lidx), id(pics), tuple((n, r, id(c), id(i)) for n, r, c, i in per))
    if ST["sig"] == sig and ST["built"] is not None:
        return ST["built"]
    rows = []
    for x in pics:
        pid = str(x.get("pid") or "")
        if PICS_ID.fullmatch(pid):
            rows.append(_row("pics", "picsio:" + pid, x.get("name") or pid, "Pics.io · B-ROLL", f"PICS:{pid} ({x.get('name') or 'Pics.io'})",
                             dur=x.get("dur"), keywords=x.get("keywords"), action=x.get("action"), people=x.get("people"),
                             source="pics.io", uploaded=x.get("uploaded"), pid=pid, storage=x.get("storage"),
                             preview=x.get("preview"), page="https://pics.io/preview/" + pid))
    for x in lrows or []:
        r = _tagged("lib", lambda p: "manly:" + p, lambda p: "LIB:" + p, x)
        if r:
            rows.append(r)
    for rel, size, mt in (lidx or {}).get("files") or []:
        r = _named("lib", "manly:" + rel, rel, "LIB:" + rel)
        if r:
            rows.append(r)
    for n, root, c, idx in per:
        if c is not None:
            for x in c:
                r = _tagged("folder", lambda p, n=n: f"lib:{n}|{p}", lambda p, root=root: os.path.join(root, p), x)
                if r:
                    rows.append(r)
            continue
        for rel, size, mt in (idx or {}).get("files") or []:
            r = _named("folder", f"lib:{n}|{rel}", rel, os.path.join(root, rel))
            if r:
                rows.append(r)
    ST["built"], ST["sig"], ST["byref"] = rows, sig, {r["ref"]: r for r in rows}
    return rows


# ---------- the search ----------
def banned(r, ban):
    return r["name"].lower() in ban or bool(r.get("orig")) and r["orig"].lower() in ban


def is_recent(r, rec):
    if r["src"] == "pics":
        return r["pid"] in rec["pics"] or len(r["name"]) >= 6 and r["name"].lower() in rec["line"]
    if r.get("lid"):
        return r["lid"] in rec["ids"]
    return len(r["name"]) >= 6 and r["name"].lower() in rec["line"]


def _fits(d, k):
    """The length filter: under 3 s, 3 to 10 s, over 10 s. A still or an unknown length fits none."""
    return bool(d) and (d < 3 if k == "short" else 3 <= d <= 10 if k == "mid" else d > 10 if k == "long" else True)


def match(r, raw):
    """How well the words match (keywords and action 3, people / setting / objects / emotion / beats 2, the rest 1; a word
    of 4+ letters also matches as a prefix), or None when too few do: every word of one or two, 60 % of more."""
    hit, score = 0, 0.0
    for w in raw:
        s = _stem(w)
        alts = {s} | {_stem(a) for a in (SYN.get(w) or SYN.get(s) or "").split()}
        for wt in (3, 2, 1):
            ws, joined = r["_w"][wt], r["_s"][wt]
            if any(a in ws or len(a) >= 4 and " " + a in joined for a in alts):
                hit, score = hit + 1, score + wt
                break
    if hit < (len(raw) if len(raw) <= 2 else math.ceil(len(raw) * 0.6)):
        return None
    return score + hit * 2


def _upload_n(s):
    return int(re.sub(r"\D", "", s or "")[:12] or 0)


def search(q="", f=None, offset=0, limit=60, ai_job=False, main="picsio"):
    """{"ok", "total", "rows", "counts", "hidden", ...}: the best matches first, fresh clips before the ones the last jobs
    used; with no words, the main source first (Setup: B-roll mainly from), Pics.io by newest upload."""
    f, rows = f or {}, _rows()
    bs = _tool("broll_suggest")
    ban, rec = bs.banned(), recent()
    raw = [w for w in re.findall(r"[a-z0-9]+", (q or "").lower()) if w not in STOP]
    srcs = {s for s in (f.get("src") or "").split(",") if s}
    counts, hidden, out = {"pics": 0, "lib": 0, "folder": 0}, {"banned": 0, "ai": 0}, []
    for r in rows:
        if banned(r, ban):
            hidden["banned"] += 1
            continue
        if r["ai"] and not ai_job:               # CO-AI-01: a clip job never gets an AI clip
            hidden["ai"] += 1
            continue
        counts[r["src"]] += 1
        if (srcs and r["src"] not in srcs or f.get("who") and f["who"] not in r["who"]
                or f.get("shot") and f["shot"].lower() not in (r.get("shot") or "").lower()
                or f.get("beat") and f["beat"].lower() not in (r.get("beats") or "").lower()
                or f.get("ai") == "hide" and r["ai"] or f.get("ai") == "only" and not r["ai"]
                or f.get("len") and not _fits(r["dur"], f["len"])):
            continue
        score = match(r, raw) if raw else 0.0
        if score is None:
            continue
        bonus = math.log1p(r.get("uses") or 0) * 1.5 + {"good": 1, "ok": 0.3}.get(r.get("quality"), 0)
        used = is_recent(r, rec)
        main_src = (r["src"] == "pics") == (main != "folder")
        out.append(((used, -(score + bonus) if raw else 0, not main_src, -_upload_n(r.get("uploaded")), -bonus), r, used))
    out.sort(key=lambda t: t[0])
    page = []
    for _, r, used in out[offset:offset + limit]:
        d = {k: r[k] for k in PUBLIC if k in r}
        q_ = urllib.parse.quote(r["ref"], safe="")
        d.update(recent=used, kind="image" if os.path.splitext(r["name"])[1].lower() in PM.IMAGE else "video",
                 thumb="/api/library/thumb?ref=" + q_, preview="/api/library/preview?ref=" + q_)
        page.append(d)
    lib = PM.library_root()
    state = [None if lib else "the B-roll library isn't reachable: " + PP.library_missing(),
             (getattr(bs, "BAN_NOTE", None) or {}).get("note")]          # the reviewers' banned lists unreadable: say so
    return {"ok": True, "total": len(out), "rows": page, "counts": counts, "hidden": hidden, "used": sum(1 for t in out if t[2]),
            "pics": {"state": ST["pics_state"], "busy": ST["pics_busy"]}, "lib": lib,
            "lib_state": "; ".join(s for s in state if s) or None,
            "recent_known": ST["recent"] is not None, "ai_job": ai_job, "main": main}


def find(ref):
    _rows()
    return (ST.get("byref") or {}).get(ref)


def refused(r, ai_job):
    """Why this clip can't go into this job, or None (the bin doesn't list such clips, but the page can be older)."""
    if banned(r, _tool("broll_suggest").banned()):
        return "That clip is banned (STANDARDS\\library blocklist / rejected)"
    if r["ai"] and not ai_job:
        return "AI clips stay out of clip jobs (CO-AI-01)"
    return None


# ---------- pictures and hover-play ----------
def _pics_ids(ref):
    """(asset id, storage id, preview id) of a Pics.io row in the list, or None: no other id is ever fetched."""
    pid = ref[7:] if ref.startswith("picsio:") else ""
    r = find(ref) if PICS_ID.fullmatch(pid) else None
    sid = (r or {}).get("storage") or ""
    return (pid, sid, r.get("preview") or sid) if r and DRIVE_ID.fullmatch(sid) else None


def thumb(ref):
    if not str(ref).startswith("picsio:"):
        return PM.thumb(ref)
    ids = _pics_ids(ref)
    if not ids:
        return None
    out = os.path.join(PM.THUMBS, f"pics_{ids[0]}.jpg")
    if os.path.isfile(out):
        return out
    os.makedirs(PM.THUMBS, exist_ok=True)
    try:
        with urllib.request.urlopen(urllib.request.Request(DRIVE_THUMB.format(ids[1]), headers={"User-Agent": "peeak"}), timeout=20) as resp:
            b = resp.read(3_000_000)
        if b[:3] == b"\xff\xd8\xff" or b[:4] == b"\x89PNG":    # a picture, not a sign-in page
            with open(out + ".part", "wb") as fh:
                fh.write(b)
            os.replace(out + ".part", out)
            return out
    except Exception:
        pass
    ok = PM._ff(["-ss", "1", "-i", DRIVE_FILE.format(ids[2]), "-frames:v", "1", "-vf", "scale=240:-2", "-q:v", "5"], out)
    return out if ok else None


def preview(ref):
    if not str(ref).startswith("picsio:"):
        return PM.preview(ref)
    ids = _pics_ids(ref)
    if not ids:
        return None
    out = os.path.join(PM.PROXIES, f"pics_{ids[0]}.mp4")
    if os.path.isfile(out):
        return out
    os.makedirs(PM.PROXIES, exist_ok=True)
    ok = PM._ff(["-t", "8", "-i", DRIVE_FILE.format(ids[2]), "-vf", "scale=-2:360", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
                 "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart"], out, timeout=180)
    return out if ok else None


# ---------- Add here ----------
def add_targets(idx, tl, n, every=True):
    """Where Add here puts a clip: (targets, skipped, B-roll track). The clip covers A-roll clip n of tl (1-based, as the
    player counts); with every, also in each timeline showing that same moment (the same file and source in / out within
    half a frame, exactly once: how quick_fix.py finds it there) whose B-roll track is free over it."""
    tls = idx.get("timelines") or {}

    def items(t, track=None):
        return sorted((x for x in (tls.get(t) or {}).get("items") or [] if track is None or x.get("track_name") == track), key=lambda x: x["a"])

    mine = items(tl, "A-ROLL")
    if not 1 <= n <= len(mine):
        return [], [], None
    c = mine[n - 1]
    track = next((x["track_name"] for x in items(tl) if re.sub(r"[^A-Z]", "", str(x.get("track_name") or "").upper()) == "BROLL"), "B-ROLL")
    targets, skipped = [tl], []
    for t in (idx.get("order") or list(tls)) if every else []:
        if t == tl or t not in tls:
            continue
        half = 0.5 / _num(tls[t].get("fps") or 30)
        hits = [x for x in items(t, "A-ROLL") if x.get("label") == c.get("label") and abs(_num(x.get("src")) - _num(c.get("src"))) <= half
                and abs(_num(x.get("src_end")) - _num(c.get("src_end"))) <= half]
        if len(hits) != 1:
            continue
        a, b = hits[0]["a"], hits[0]["b"]
        if any(x["a"] < b and x["b"] > a for x in items(t, track)):
            skipped.append(t)                # a B-roll is there already: quick_fix would stop the whole add
        else:
            targets.append(t)
    return targets, skipped, track
