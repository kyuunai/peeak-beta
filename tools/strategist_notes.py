"""strategist_notes.py - the Frame.io strategist notes database (BETA 0.05 PR-REVISION-04, since 2026-11-21).

Every comment that strategists and reviewers left on Frame.io, on every editor's jobs (not only ours), kept in one SQLite
database and grouped by person, so a revision round can anticipate what that strategist usually asks for.

  jobs      load the Notion board rows (STRATEGISTS\\raw\\notion_jobs_part*.txt + saved Notion SQL results) into the jobs table
  resolve   turn each f.io short link into its share id (one plain HTTP request per link, no sign-in, no cookies)
  queue     print the sweep queue for tools\\frameio_sweep.js: unread shares (default) | --all | --weekly (every share: never
            read first, then recent or live jobs, then the oldest check) | --failed | --since DAYS | --jobs A,B; --codes = f.io codes
  ingest    read sweep exports (the javascript tool's persisted result files) into the database
  report    re-tag every comment and rebuild STRATEGISTS.md + profiles.json (and peeak.'s copy PEEAK\\strategists.json)
  profile   one strategist's or commenter's profile, for a revision round:  profile "a strategist"   or   profile --job "Batch 46_CR-059"
            or  profile --concept "<full Notion name>" (a bare code like CR-052 is in several batches: it is refused when
            more than one job has it; a new job not in the notes yet takes the strategist from its Notion name's last part)
  notes     every note one strategist's jobs got, as a pre-hand-over checklist: the job's own notes, the most similar jobs'
            notes in full, then the rest by theme:  notes "a strategist" --concept "<full Notion name>" --out "<job>\\_analysis\\
            strategist_notes_a strategist.md" (--concept: a new job may not be in the notes yet, and codes repeat across batches)
  stats     counts

Files: Desktop\\BETA-01\\STRATEGISTS\\strategist_notes.db (the database), STRATEGISTS.md, profiles.json, raw\\ (inputs, exports).
Read-only on Frame.io and Notion. People are kept by name only (no emails).
"""
import argparse, glob, json, os, re, sqlite3, sys, time, urllib.request, urllib.error
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta

ROOT = os.path.join(os.path.expanduser("~"), "Desktop", "BETA-01", "STRATEGISTS")
RAW = os.path.join(ROOT, "raw")
DB = os.path.join(ROOT, "strategist_notes.db")
PEOPLE = os.path.join(RAW, "notion_people.json")
AI_RX = re.compile(r"(?<![A-Za-z0-9])AI(?![A-Za-z0-9])")
AI_FORMATS = {"AI Animation", "AI Song Animation", "AI-UGC", "AI-Scene"}
try:  # the brain's L1 setting (PR-REVISION-04); 10 if the brain can't be read
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from brain_settings import S as _S
    SHARE_MIN = int(_S("notes.ask_share_pct", 10))
except Exception:
    SHARE_MIN = 10

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(job TEXT PRIMARY KEY, board TEXT, code TEXT, concept TEXT, link TEXT, share_id TEXT,
  editor_id TEXT, editor TEXT, strategist_ids TEXT, strategists TEXT, stage TEXT, format TEXT, created TEXT, notion_url TEXT,
  is_ai INTEGER DEFAULT 0, last_scan TEXT, scan_note TEXT);
CREATE TABLE IF NOT EXISTS assets(version_id TEXT PRIMARY KEY, stack_id TEXT, job TEXT, share_id TEXT, name TEXT,
  version_number INTEGER, comment_count INTEGER, hook TEXT, seen_at TEXT);
CREATE TABLE IF NOT EXISTS comments(id TEXT PRIMARY KEY, job TEXT, share_id TEXT, version_id TEXT, stack_id TEXT,
  asset_name TEXT, version_number INTEGER, hook TEXT, number INTEGER, author TEXT, author_fio_id TEXT, text TEXT,
  tc_s REAL, dur_s REAL, posted_at TEXT, edited_at TEXT, done INTEGER, parent_id TEXT, drawing INTEGER, attachments INTEGER,
  editor TEXT, strategists TEXT, first_seen TEXT, last_seen TEXT, themes TEXT);
CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, kind TEXT, shares INTEGER, comments INTEGER,
  new_comments INTEGER, note TEXT);
CREATE INDEX IF NOT EXISTS ix_c_author ON comments(author);
CREATE INDEX IF NOT EXISTS ix_c_job ON comments(job);
"""


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def db():
    os.makedirs(RAW, exist_ok=True)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def people():
    try:
        d = json.load(open(PEOPLE, encoding="utf-8"))
        return {**d.get("from_concept_names", {}), **d["people"]}
    except Exception:
        return {}


def full_ids(prefixes, ppl):
    """'384d872b' or '15bd872b-594c-81ab' -> the one full Notion user id that starts with it (else the prefix itself)."""
    out = []
    for p in [x.strip() for x in (prefixes or "").split(",") if x.strip()]:
        hits = [k for k in ppl if k.startswith(p)]
        out.append(hits[0] if len(hits) == 1 else p)
    return out


def ids_from_cell(cell):
    if not cell or cell == "None":
        return []
    try:
        return [u.replace("user://", "") for u in json.loads(cell)]
    except Exception:
        return re.findall(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", cell)


def job_key(board, concept, fallback):
    if concept:
        m = re.match(r"\s*(Batch\s*\d+)\s*_\s*(CR-\d+)", concept)
        if m:
            return f"{m.group(1).replace('  ', ' ')}_{m.group(2)}"
        m = re.match(r"\s*([A-Z][a-z]{2}\d{2})_\s*(C-\d+)", concept)
        if m:
            return f"{m.group(1)}_{m.group(2)}"
    return fallback


# ---------------------------------------------------------------- jobs
def cmd_jobs(a):
    ppl = people()
    rows = []
    for f in sorted(glob.glob(os.path.join(RAW, "notion_jobs_part*.txt"))):
        for line in open(f, encoding="utf-8"):
            if not line.strip() or line.startswith("#"):
                continue
            board, job, link, ed, st, stage, fmt = (line.rstrip("\n").split("|") + [""] * 7)[:7]
            rows.append(dict(board=board, job=job, link=link, editor_ids=full_ids(ed, ppl), strategist_ids=full_ids(st, ppl),
                             stage=stage, format=fmt, concept="", created="", notion_url=""))
    for f in a.sql or []:
        d = json.load(open(f, encoding="utf-8"))
        for r in d.get("results", []):
            concept = (r.get("Concept Name") or "").replace("\n", " ")
            board = "CR" if "Strategist" in r or "Status " in r else "C"
            rows.append(dict(board=board, job=job_key(board, concept, r.get("Creative Code") or r.get("url")), link=r.get("Frame Link") or "",
                             editor_ids=ids_from_cell(r.get("Editor")), strategist_ids=ids_from_cell(r.get("Strategist")),
                             stage=r.get("Stage") or "", format=r.get("Ad Format") or "", concept=concept,
                             created=(r.get("createdTime") or "")[:16], notion_url=r.get("url") or ""))
    # names for people who left the workspace: the Concept Name ends with _<Editor>_<Strategist>
    guess_ed, guess_st = defaultdict(Counter), defaultdict(Counter)
    for r in rows:
        parts = [p.strip() for p in r["concept"].split("_")]
        if r["board"] == "CR" and len(parts) > 3:
            for i in r["strategist_ids"][:1]:
                guess_st[i][parts[-1]] += 1
            for i in r["editor_ids"][:1]:
                guess_ed[i][parts[-2]] += 1
    def name(i, guess):
        if i in ppl:
            return ppl[i]
        g = guess.get(i)
        if not g:  # a prefix from the part files: use the full id's guess
            g = next((v for k, v in guess.items() if k.startswith(i)), None)
        return g.most_common(1)[0][0] if g else i[:8]
    con = db()
    n = 0
    for r in rows:
        if not r["link"] or not re.search(r"f\.io/|frame\.io/", r["link"]):
            continue
        eds = [name(i, guess_ed) for i in r["editor_ids"]]
        sts = [name(i, guess_st) for i in r["strategist_ids"]]
        is_ai = 1 if (AI_RX.search(r["concept"] or r["job"]) or r["format"] in AI_FORMATS) else 0
        old = con.execute("SELECT share_id, last_scan, scan_note, concept, created, notion_url FROM jobs WHERE job=?", (r["job"],)).fetchone()
        con.execute("""INSERT OR REPLACE INTO jobs(job, board, code, concept, link, share_id, editor_id, editor, strategist_ids, strategists,
                       stage, format, created, notion_url, is_ai, last_scan, scan_note) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (r["job"], r["board"], r["job"].split("_")[-1], r["concept"] or (old["concept"] if old else ""), r["link"],
                     old["share_id"] if old and old["share_id"] and not a.relink else None,
                     ",".join(r["editor_ids"]), ", ".join(eds), ",".join(r["strategist_ids"]), ", ".join(sts), r["stage"], r["format"],
                     r["created"] or (old["created"] if old else ""), r["notion_url"] or (old["notion_url"] if old else ""), is_ai,
                     old["last_scan"] if old else None, old["scan_note"] if old else None))
        n += 1
    con.commit()
    print(f"jobs: {n} rows with a Frame.io link ({con.execute('SELECT COUNT(*) FROM jobs').fetchone()[0]} in the table)")


# ---------------------------------------------------------------- resolve
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kw):
        return None


def resolve_one(link):
    m = re.search(r"next\.frame\.io/share/([0-9a-f-]{36})", link)
    if m:
        return m.group(1), "share link"
    if "next.frame.io/project/" in link:
        return None, "project link (needs a Frame.io sign-in)"
    if "f.io/" not in link:
        return None, "not a share link"
    op = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(link, headers={"User-Agent": "Mozilla/5.0 (link check)"})
    for attempt in range(3):
        try:
            op.open(req, timeout=15)
            return None, "no redirect"
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location") or ""
            m = re.search(r"/share/([0-9a-f-]{36})", loc)
            if m:
                return m.group(1), loc
            if e.code in (404, 410):
                return None, f"HTTP {e.code} (link gone)"
            if e.code in (301, 302, 303, 307, 308):
                return None, "redirects elsewhere: " + loc[:80]
            time.sleep(2)
        except Exception as e:
            time.sleep(2)
            err = str(e)
    return None, "unreachable"


def cmd_resolve(a):
    con = db()
    todo = con.execute("SELECT job, link FROM jobs WHERE share_id IS NULL" + ("" if a.all else " AND (scan_note IS NULL OR scan_note NOT LIKE 'link:%')")).fetchall()
    print(f"resolving {len(todo)} links ...", flush=True)
    with ThreadPoolExecutor(max_workers=6) as ex:
        res = list(ex.map(lambda r: (r["job"], resolve_one(r["link"])), todo))
    ok = 0
    for job, (sid, note) in res:
        if sid:
            con.execute("UPDATE jobs SET share_id=? WHERE job=?", (sid, job))
            ok += 1
        else:
            con.execute("UPDATE jobs SET scan_note=? WHERE job=?", ("link: " + note, job))
    con.commit()
    print(f"share ids: {ok} new; not resolvable: {len(todo) - ok}")
    for job, (sid, note) in res:
        if not sid:
            print("  ", job, "-", note)


# ---------------------------------------------------------------- queue
def cmd_queue(a):
    con = db()
    q = "SELECT job, share_id, link FROM jobs WHERE share_id IS NOT NULL"
    args = []
    if a.jobs:
        names = [x.strip() for x in a.jobs.split(",")]
        q += " AND job IN (%s)" % ",".join("?" * len(names)); args += names
    elif a.failed:
        q += " AND (scan_note LIKE 'ERR%' OR scan_note LIKE 'partial%')"
    elif a.since:
        cut = (datetime.now() - timedelta(days=a.since)).strftime("%Y-%m-%d")
        q += " AND (created >= ? OR stage NOT IN ('Uploaded','Cancelled') OR last_scan IS NULL)"; args.append(cut)
    elif a.weekly:  # every share not read in the last 3 days, plus live and new jobs: never read first, then live or new, then the oldest check
        q += (" AND (last_scan IS NULL OR last_scan < '%s' OR created >= '%s' OR stage NOT IN ('Uploaded','Cancelled'))"
              % ((datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d %H:%M"), (datetime.now() - timedelta(days=14)).strftime("%Y-%m-%d")))
    elif not a.all:
        q += " AND last_scan IS NULL"
    if a.weekly:
        cut = (datetime.now() - timedelta(days=14)).strftime("%Y-%m-%d")
        q += (" ORDER BY (last_scan IS NOT NULL), (created >= '%s' OR stage NOT IN ('Uploaded','Cancelled')) DESC, last_scan, created DESC" % cut)
    else:
        q += " ORDER BY created DESC, job"
    rows = con.execute(q, args).fetchall()
    seen, out = set(), []
    for r in rows:
        if r["share_id"] in seen:
            continue
        seen.add(r["share_id"])
        m = re.match(r"https?://f\.io/([A-Za-z0-9_-]+)$", (r["link"] or "").strip())
        # --codes: the short f.io code (8 characters, the frame follows the redirect), so the queue is short to pass in by hand
        out.append(m.group(1) if (a.codes and m) else {"s": r["share_id"], "j": r["job"]})
    if a.limit:
        out = out[: a.limit]
    print(json.dumps(out, separators=(",", ":")))
    print(f"// {len(out)} shares", file=sys.stderr)


# ---------------------------------------------------------------- ingest
def read_export(path):
    raw = open(path, encoding="utf-8").read()
    try:
        outer = json.loads(raw)
    except Exception:
        outer = raw
    if isinstance(outer, list) and outer and isinstance(outer[0], dict) and "text" in outer[0]:
        outer = outer[0]["text"]
    for _ in range(3):  # the tool result is a JSON string holding the page's JSON string, then "(captured at origin ...)"
        if isinstance(outer, str):
            s = outer.strip()
            try:
                outer = json.JSONDecoder().raw_decode(s)[0]
            except Exception:
                break
    if not isinstance(outer, dict) or "part" not in outer:
        sys.exit(f"{path}: not a sweep export")
    return outer


def hook_of(name):
    n = name or ""
    m = re.search(r"(?i)(?:^|[_\s-])h(?:ook)?\s*(\d)(?:\b|\.|_)", n)
    if m:
        return "H" + m.group(1)
    if re.search(r"(?i)body", n):
        return "BODY"
    return ""


def cmd_ingest(a):
    con = db()
    stamp = now()
    total_new = total = shares = 0
    for path in a.files:
        exp = read_export(path)
        for r in exp["part"]:
            shares += 1
            job = r.get("j")
            jr = con.execute("SELECT editor, strategists FROM jobs WHERE job=?", (job,)).fetchone()
            if not jr:  # queued by f.io code: find the job by its share id, else by the code in its link
                hit = con.execute("SELECT job FROM jobs WHERE share_id=? OR link LIKE ?", (r.get("s"), "%/" + (r.get("code") or job or "?"))).fetchone()
                if hit:
                    job = hit["job"]
                    jr = con.execute("SELECT editor, strategists FROM jobs WHERE job=?", (job,)).fetchone()
            editor, strats = (jr["editor"], jr["strategists"]) if jr else ("", "")
            vinfo = {}
            partial = 0
            for it in r.get("items", []):
                if it.get("err"):
                    partial += 1
                    continue
                for v in it.get("versions", []):
                    vinfo[v["id"]] = (it.get("stack"), v.get("name") or it.get("name"), v.get("vn"))
                    con.execute("""INSERT OR REPLACE INTO assets(version_id, stack_id, job, share_id, name, version_number, comment_count, hook, seen_at)
                                   VALUES(?,?,?,?,?,?,?,?,?)""", (v["id"], it.get("stack"), job, r["s"], v.get("name"), v.get("vn"), v.get("cc"),
                                                                  hook_of(v.get("name") or it.get("name")), stamp))
                    got = (it.get("read") or {}).get(v["id"])
                    if v.get("cc") and (got is None or got < v["cc"]):
                        partial += 0 if got and got >= 1 else 1
            for c in r.get("comments", []):
                total += 1
                stack, aname, vn = vinfo.get(c.get("a"), (None, "", None))
                ts = c.get("ts")
                du = c.get("du")
                row = con.execute("SELECT id FROM comments WHERE id=?", (c["id"],)).fetchone()
                vals = dict(job=job, share_id=r["s"], version_id=c.get("a"), stack_id=stack, asset_name=aname, version_number=vn,
                            hook=hook_of(aname), number=c.get("n"), author=(c.get("o") or "").strip(), author_fio_id=c.get("oid"),
                            text=c.get("t") or "", tc_s=(ts / 1e6) if isinstance(ts, (int, float)) else None,
                            dur_s=(du / 1e6 if isinstance(du, (int, float)) and du > 1000 else du), posted_at=c.get("at"),
                            edited_at=c.get("ed"), done=1 if c.get("done") else 0, parent_id=c.get("p"),
                            drawing=1 if c.get("dr") else 0, attachments=c.get("att") or 0, editor=editor, strategists=strats)
                if row:
                    sets = ", ".join(f"{k}=?" for k in vals) + ", last_seen=?"
                    con.execute(f"UPDATE comments SET {sets} WHERE id=?", list(vals.values()) + [stamp, c["id"]])
                else:
                    cols = list(vals) + ["id", "first_seen", "last_seen"]
                    con.execute(f"INSERT INTO comments({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                                list(vals.values()) + [c["id"], stamp, stamp])
                    total_new += 1
            note = ("ERR " + r["err"]) if r.get("err") else (f"partial ({partial} unread)" if partial else "ok")
            note += f" | {len(r.get('items', []))} items, {len(r.get('comments', []))} comments"
            con.execute("UPDATE jobs SET last_scan=?, scan_note=? WHERE job=?", ((r.get("at") or "")[:16].replace("T", " ") or stamp, note, job))
    con.execute("INSERT INTO runs(at, kind, shares, comments, new_comments, note) VALUES(?,?,?,?,?,?)",
                (stamp, a.kind, shares, total, total_new, ", ".join(os.path.basename(p) for p in a.files)[:300]))
    con.commit()
    print(f"ingested {shares} shares, {total} comments ({total_new} new)")


# ---------------------------------------------------------------- stats
def cmd_stats(a):
    con = db()
    q = lambda s: con.execute(s).fetchone()[0]
    print("jobs", q("SELECT COUNT(*) FROM jobs"), "| with share id", q("SELECT COUNT(*) FROM jobs WHERE share_id IS NOT NULL"),
          "| scanned", q("SELECT COUNT(*) FROM jobs WHERE last_scan IS NOT NULL"), "| errors", q("SELECT COUNT(*) FROM jobs WHERE scan_note LIKE 'ERR%'"))
    print("comments", q("SELECT COUNT(*) FROM comments"), "| replies", q("SELECT COUNT(*) FROM comments WHERE parent_id IS NOT NULL"),
          "| jobs with comments", q("SELECT COUNT(DISTINCT job) FROM comments"))
    for r in con.execute("SELECT author, COUNT(*) n, COUNT(DISTINCT job) j FROM comments GROUP BY author ORDER BY n DESC LIMIT 30"):
        print(f"  {r['author'] or '?':28} {r['n']:5} comments on {r['j']} jobs")


# ---------------------------------------------------------------- themes and profiles
# Themes were set from the first 207 real notes (2026-11-21). A note can carry several. "other" = none matched.
Q = "[\"“‘']"   # an opening quote mark
THEMES = [
    ("caption_sync", "Captions in sync with the voice",
     r"caption[s]?\b.{0,40}\b(sync|late|early|timing|behind|ahead|delay|off|remain|stay|disappear|too soon)|\b(sync|late|early)\b.{0,30}\bcaption"
     r"|late caption|caption.{0,25}to the (voice|vo|audio)|(have|put) the caption here|captions? should (remain|stay)|didn.?t finish (speaking|saying)"
     r"|no caption|without (a )?caption|caption (to be )?lost|cut them at the same time|mistim"),
    ("caption_text", "Caption words, spelling, capitals, punctuation",
     r"spell|typo|misspel|comma|period|full stop|punctuation|capital|lower ?case|upper ?case|all caps|grammar|verbatim|wrong word|odour|oestrogen"
     r"|instead of " + Q + r"|should (say|be|read) " + Q + r"|^\s*" + Q + r"[^\"”’']{1,40}[\"”’']\s*(not\b.*)?$|number(ed)? captions?"
     r"|caption.{0,30}\b(say|says|said|word|words|wrong|missing|should be|instead|inconsistent)|numbers?\b.{0,25}\b(not|instead)|word of numbers|question m"),
    ("caption_style", "Caption look and place (font, size, background, position, length)",
     r"\bfont|\bbold|caption style|caption.{0,30}(style|look|size|bigger|smaller|colou?r|position|higher|lower|placement|stroke|outline|below|above|same spot|spot|background|shadow|normal|shorter|longer|length)"
     r"|keep (the )?(text|captions?)|text .{0,25}(shadow|background)|white background|black text|place this caption|normal caption|regular .?system|\bstroke\b|\boutline\b"
     r"|hard to read|split it into|\d ?liner|lines? (more )?cent|safe margin|caption is weird|what is this caption"),
    ("av_sync", "Lip sync: picture matches the voice",
     r"\blips?\b|lip ?sync|audio and (the )?visual|(audio|voice|\bvo\b).{0,25}(doesn.?t|does not|don.?t|not) (match|sync)|out of sync|not in sync|desync|\bmouth"),
    ("cuts", "Cuts and pacing (start on the first word, clipped words, pauses, faster)",
     r"cut (too )?(early|late|short|off|faster|quicker)|weird cut|clipped|cuts? off|jump ?cut|\bpause|dead air|\bgap\b|silence|breath|\btrim|tighten|too long"
     r"|speed (it )?up|pacing|\bdrag|stutter|said .{1,25} instead|sounds like " + Q + r"|start(s)? (immediately|right|earlier|later|sooner|when)|starts? talking"
     r"|\bfaster|quicker|too slow|too quick|comes too|\bcut (here|it here|to the next|the)\b|cuts? here|another cut|small cut|right away|frame 0|too short|transition|start here|cut ehre|\bso long\b|jarring|different angle"),
    ("broll_add", "Add B-roll / show it on screen (clips, images, charts)",
     r"add (a |an |some |more )?(b-?roll|broll|clip|shot|visual|footage|photo|image|picture|chart)|more (b-?roll|broll|visuals|manly)|need(s)? (a |some |more )?(b-?roll|broll|visual)"
     r"|\bshow(ing|s)?\b|put (a|some|the) (b-?roll|broll|clip|shot|image|chart|photo)|cover (this|that|it)|\binsert"
     r"|\bhave (a|an|another|some|the) .{0,40}(clip|shot|image|photo|picture|video|broll|b-roll|chart)|\b(clip|image|photo|picture|chart|graph|diagram|video|footage|visual|b-?roll|broll)s? of\b|start the b-?roll|as soon as"
     r"|should be (some|a|an) .{0,30}(clip|image|photo|shot|visual)|\bhere maybe\b|\bchart\b|\bgraph\b|diagram|would have an? (image|photo|clip|video)"),
    ("visual_fit", "Visuals fit and look real (right person, nothing fake, wrong or repeated)",
     r"(b-?roll|broll|clip|footage|shot|image|photo|visual)s?.{0,40}(wrong|doesn.?t|does not|not match|fit|another|different|irrelevant|random|makes no sense|fake|bad|realistic)"
     r"|can.?t use|another (mom|mum|kid|son|boy|person|girl|creator)|stock (footage|video)|by (him|her)self|same (kid|son|boy|person)|too old|too young"
     r"|looks? (so |too |a bit )?(fake|bad|weird|off|wrong|generic|robotic|cheap)|too fake|realistic|real photo|ai generated"
     r"|(change|replace|swap) (the |this |that )?(clip|image|photo|video|shot|it|ti)\b|better (photo|image|clip|shot|broll)|repeat(ed|ing)? (visual|clip|broll|b-roll|shot)|same clip|exact same|use (one|the same|a different)|should be the (kid|boy|girl|mom|mum|dad|son|guy|man|woman)"
     r"|different b-?rol|don.?t use (this|that)|instead (of )?(a )?photo|clip instead|unclear|\ba-?roll here|used before|boring|boroing"
     r"|(change|replace|swap) (the |this |that )?b-?roll|use (iphone|real|ugc|phone)|there is a b-?roll|so use it|too aesthetic|more normal|variety"
     r"|too different|different (ages|scents|kids)|blonde|brunette|consisten"),
    ("product", "Product shots (bottle, pack, logo)",
     r"\bbottle|\bproduct\b|body ?wash|deodorant|\bdeo\b|packag|\blogo\b|\blabel\b|pack ?shot|manly (bottle|product|body|video|box)|\bkit\b|show(ing)? (the )?manly"),
    ("hook", "Hook (first seconds, hook text, hook box)",
     r"\bhook|first (2|3|two|three|few) sec|opening|\bintro\b|thumbnail|first frame"),
    ("text_graphics", "On-screen text, boxes, emoji, overlays, animations",
     r"text box|hook text|\bemoji|\bpills?\b|graphic|sticker|\barrow|\bcircle\b|highlight|\btitle\b|banner|lower third|pop[- ]?up|\bsquare|\bbox(es)?\b|on.?screen text|over ?lay|animation|shadow|less text|too much text"),
    ("audio", "Audio (levels, music, noise, SFX)",
     r"volume|too loud|\bloud|quiet|\bmusic|\bsong\b|\bsfx\b|sound effect|background noise|\bnoise|echo|\bmute|\baudio (level|quality|part)|\blevels?\b|\bpeaking|-?\d+ ?db\b|\bdb\b|lufs|loudness|volme|stabili[sz]e"),
    ("voice", "Voice and pronunciation (VO, AI voice, accent, local words)",
     r"pronoun|pornoun|proun|pro\w{0,4}nunc|accent|mispronoun|sounds? (wrong|off|weird|incorrect|robotic|american|british)|google translate|said the same way|\bshould say\b"
     r"|\bsays?\b.{0,25}(wrong|incorrect)|voice (sounds|changes|is too)|voice ?over|\bvo\b(?!.{0,15}(sync|match))|tone of voice|australian ad|\bamerican\b"),
    ("framing", "Framing, position and size (crop, zoom, too high or low, full screen, 4:5)",
     r"\bcrop|\bzoom|framing|reframe|4:5|4x5|safe (zone|area)|(head|face|forehead|chin).{0,15}(cut|out of)|too (big|small|high|low)|\bscale\b|resize|black bars|aspect ratio"
     r"|cent(er|re)d?\b|bring (it|the|this|those|them|that)?.{0,20}\b(down|up)\b|move (it|the|this|those|them|that)?.{0,20}\b(up|down|left|right|higher|lower)\b"
     r"|full ?screen|split ?screen|(top|bottom) half|\bposition|looks? small|\bbigger\b|in frame|feed dimension"),
    ("visual_quality", "Picture quality (brightness, blur, black frames, glitches)",
     r"\bblur|pixel|low quality|bad quality|resolution|grain|colou?r (grade|grading|correct)|bright|\bdark\b|darker|hard to see|lighting|exposure|glitch|frozen|freez"
     r"|black s\w*een|black frame|flicker|watermark|stretched|distort|black video|bla\w{0,2}k frames?|\bstatic\b|quality is"),
    ("scene_direction", "Scene action and logic (what people do, realism, background, continuity)",
     r"\blogic\b|make(s)? (no )?sense|\bnatural\b|realistic|generic|idealistic|in the background|people (in|walking|doing)|action going on"
     r"|\b(he|she|they|kid|kids|boy|girl|mom|mum)\b (should|needs? to|has to)\b|needs? to (storm|move|walk|look|throw)|reaction|payoff|continuity|same (door|room|scene|place)"
     r"|should be (empty|getting|putting|walking)|walks? (past|off|away)|storm off|\bi would have\b|\bhalf\b.{0,25}\bhalf\b"
     r"|replaced with|should be replaced|should have a\b|should be (smelling|happy|sad|holding|wearing|doing)|already walking|why is the"),
    ("ai_look", "AI generation look (characters, faces, style)",
     r"\bai\b|generat|character|vampire|grinch|cartoon|animation (style|look|quality)|uncanny|morph|deform|extra (finger|arm|leg|hand)|face (changes|looks)|looks? like (a|an|the) (?!real)"),
    ("compliance", "Compliance (claims, offers, competitors, nudity, swearing)",
     r"\bclaim|complian|competitor|\bfda\b|approved by|\boffer\b|\bprice|discount|% off|free gift|guarantee|legal|\bcure|medical|kills? (the )?bacteria|chemical|toxin"
     r"|can.?t say|not allowed|won.?t allow|brand name|shirtless|\bnud|flagged|bleep|censor|swear|curse|profan|underage"),
    ("script", "Script and order (missing or repeated lines, what comes first)",
     r"\bscript|\bline\b|sentence|missing|\border\b|reorder|\bswap|move (this|that|it) (to|before|after)|duplicate|twice|\bbrief\b|skip(ped)?\b|left out|other take|wrong take"
     r"|start off with|should start with|\b2 " + Q + r"|repeated word"),
    ("remove", "Take something out (a clip, image or element)",
     r"\bremove|\bdelete|take (it |this |that |these |those )?out|get rid|no need for|don.?t need|without the|lose the|drop (the|this|that)"),
    ("cta_end", "CTA and ending",
     r"\bcta\b|call to action|end card|\bending\b|\boutro|last (shot|frame|scene|clip|part)|shop now|till the (end|last)"),
    ("naming_delivery", "File names, versions, export",
     r"naming|file ?name|convention|\bexport|\brender|\bupload|\bversion|_h\d|\b1080|\bformat\b|delivery|re-?upload"),
    ("qa_general", "Overall QA (rewatch, errors, 'same here', fix it)",
     r"rewatch|re-watch|editing error|\berrors?\b|mistake|go through|double check|check (the|your|it|everything|all)|careful|attention|sloppy|quality control|\bqa\b"
     r"|fix (them|it all|everything|pls|please)\b|^\s*fix (this|it)\W*$|too many|something.{0,10}wrong|wrong here|same (here|as|issue|thing)|\bagain\b"),
    ("reference", "Follow the reference, the winners or the brief",
     r"reference|like (the|this|that) (ref|example|winner|original)|same (as the|style)|match the (style|ref|reference|winner)|inspo|look like this|nothing like"
     r"|https?://|parker|winning|winner|like the .{1,40} (clips|ads|video)|(something|looks?|be|make it|style|exactly|just) like this\b|like this\s*(\(|:|$)"),
    ("look_feel", "Overall look and feel (less goofy, cluttered or confusing; smooth)",
     r"less (goofy|magical|cartoony|busy|cheesy)|goofy|magical|unappealing|confusing|better job|too much going on|cheesy|cringe|jagg?ered|smooth(ly)?|visually|\bugl|explain"),
    ("repeat", "Same fix again (\"here too\")",
     r"^\s*(here|this|same|and here|also here)( too| as well| again| also)?\W*$|^\s*same (here|as above|thing|issue)\b"),
    ("brief_change", "The strategist's own brief changes (not an editing ask)",
     r"i.?m gonna change|will change this|updated br(ie|ei)f|new br(ie|ei)f|change the br(ie|ei)f|\bbreif\b"),
    ("praise", "Approval / praise",
     r"looks? (good|great|amazing)|\bgreat\b|\bnice\b|\blove (it|this)|perfect|approved|good job|well done|awesome|amazing|this is good|keep it\b|let.?s test|okay let|\bwin\b"),
]
NOT_ASKS = ("other", "praise", "ack", "repeat", "brief_change")  # tagged, but never shown as one of a strategist's asks
THEME_LABEL = {t[0]: t[1] for t in THEMES}
THEME_LABEL.update({"other": "Other", "ack": "Acknowledgement / reply"})
# more ways the same asks are written, from notes 700-1400 of the first sweep (2026-11-21)
EXTRA = {
    "hook": r"text ?hook|[\U0001F300-\U0001FAFF☀-➿]|stop the scroll",
    "caption_text": r"\*\s*$|^\s*[A-Z0-9][A-Z0-9 ']{1,40}\W*$",
    "caption_sync": r"captions? (are )?overlapping|caption to be gone|cut of the caption|doubled? ?up caption",
    "caption_style": r"caption, use|improve the caption|^\s*captions?\W*$|exact setting",
    "qa_general": r"apply (the |also the )?(revisions?|changes)|throughout the variations|other variations?|\blazy\b",
    "script": r"\bvariation\b",
    "cuts": r"abrupt|jarred|why does it cut|cut (this part|immediately|to the action)|go immediately|extra second",
    "visual_fit": r"instead of this (image|clip|photo)|do another clip|cinematic|this is a kid|toddler|teenager|used already|same b-?roll|b-?rolls only|no ugc|one mom|do not use|low definition",
    "scene_direction": r"out of nowhere|change[sd]? outfits?|looking at\b|why is (he|she)|look like (he|she)|needs to be open|upside down|around the (boy|kid|son)",
    "product": r"old spice|\bdove\b|\baxe\b|nivea|nivia|\bbrands?\b|\bpump\b",
    "framing": r"move (the )?text|blocking|scaling",
    "voice": r"robotic|can we say",
    "broll_add": r"\bphoto\b|from outside|manly b-?roll|compilation|\btimer\b",
    "ai_look": r"pixar|stinky air|green .{0,10}air",
    "praise": r"\bloved\b|\blit\b",
}
# and from notes 1400-2700 (2026-11-21)
EXTRA2 = {
    "broll_add": r"\bb-?rolls?\b|\bvisuals?\b|visuali[sz]e|showcase|screenshot|comparison of|clip related|add one more clip|put a (kid|boy|girl|mom|screenshot)|make it the (boy|kid|girl)|\bsmelling\b|showering",
    "text_graphics": r"\bstud(y|ies)\b|add the text|\btext:",
    "caption_text": r"\b(one|two|three|four|five|six|seven|eight|nine|ten) as \d|text is wrong",
    "caption_style": r"\bsplit\b|subtitle",
    "caption_sync": r"with the caption",
    "cuts": r"cutting|one more second|too+ slow|not complete",
    "visual_fit": r"exact clip|used this|different (teen|kid|boy|girl|mom|mum)|clips from this|switch this|any other (kids|mums|moms)|clip is weird|selfie|not image|first b-?roll|first impression",
    "scene_direction": r"why did (she|he)|shouldn.?t be|where is the|she hugs|more captivating|look evil|something like",
    "framing": r"centrali[sz]e|middle of the screen|safe ?zone|upwards|downwards",
    "visual_quality": r"blackness|weird quality",
    "voice": r"sounds (very )?(much )?off",
    "repeat": r"^\s*(and )?this( clip)?( too)?\W*(fix it)?\W*$",
    "look_feel": r"^\s*bad\W*$|does.?n?.?t do anything",
    "praise": r"edited well|well edited",
}
_RX = ([(tid, re.compile(rx, re.I | re.S)) for tid, _, rx in THEMES]
       + [(tid, re.compile(rx, re.S | (0 if tid == "caption_text" else re.I))) for tid, rx in EXTRA.items()]
       + [(tid, re.compile(rx, re.I | re.S)) for tid, rx in EXTRA2.items()])
ACK = re.compile(r"^\s*(done|fixed|noted|ok(ay)?|got it|will do|on it|updated|changed|sure|yes|thanks?|thank you|ty)\b[\s.!]*$", re.I)
CHECKS = {  # what to pre-check before a hand-over, per theme (BETA 0.05 cards and tools)
    "caption_sync": "every caption break on the first sound of its word, none early or late, and the caption stays until the words end (R-CAP-02; sync_check.py, caption_rules.py)",
    "caption_text": "captions word for word with the voice: spelling (the ad's country: odour / oestrogen for Australia), capitals (I, I'm, brand names), numbers written one way, no commas or full stops (caption_rules.py)",
    "caption_style": "caption look and place exactly as the reference / brief (background, colour, shadow, spot, length); never restyle captions unless the strategist asked",
    "av_sync": "lip sync on every clip: trim only, never swap or reorder takes (sync_check.py)",
    "cuts": "first frame on the first word, heads on the first sound, tails on the last consonant, pauses of 0.15 s or more cut, no clipped or repeated words, no slow stretches",
    "broll_add": "B-roll on every product, claim and story beat: show what is being said (clip, image or chart), on the word",
    "visual_fit": "every visual fits the story and looks real: same person, age and role as the script, nothing fake-looking, AI-made or repeated (broll_recent.py)",
    "product": "a held Manly bottle / product shot on the product line, right pack and colour",
    "hook": "hook box, hook text and the first 3 seconds exactly as the brief and the reference",
    "text_graphics": "text boxes, emoji, overlays and pills styled like the reference, kept on screen as long as the line, inside 4:5; no extra animations",
    "audio": "voice level steady, no clipping or noise; music and SFX only as the brief says",
    "voice": "voice and pronunciation: brand and ingredient words said right, one accent all through, the ad's country's words",
    "framing": "every face and subject inside 4:5 (y 285-1635), images not too high or small, sensible zoom, no head cut off",
    "visual_quality": "bright enough to see, no blur, frozen or black frames, no glitches (qc_project.py)",
    "scene_direction": "each scene makes sense: people act naturally, background life, the story's logic holds from scene to scene",
    "ai_look": "AI characters and scenes look right and consistent (faces, style, realism)",
    "compliance": "claims, offers, competitor names, nudity and swear words flagged in the hand-over (L5)",
    "script": "script order kept and every line present, nothing said twice",
    "remove": "nothing extra on screen that the script doesn't need",
    "cta_end": "CTA and ending as the brief; overlays held to the end",
    "naming_delivery": "upload name = Notion name + _H<n>",
    "qa_general": "rewatch the whole ad start to end before hand-over: zero editing errors",
    "reference": "side by side with the reference ad and the winners before hand-over",
    "look_feel": "overall look: nothing goofy, cluttered or confusing, smooth transitions, no black video",
}


def classify(text):
    t = (text or "").strip()
    if not t or ACK.match(t):
        return ["ack"]
    t = re.sub(r"\S*_\S*_\S*", " ", t)  # a pasted file or Notion name (Batch 46_CR-061 _USA_..._Body Wash_...) is not an ask
    hits = list(dict.fromkeys(tid for tid, rx in _RX if rx.search(t)))
    if "praise" in hits and len(hits) > 1:
        hits.remove("praise")
    if "visual_fit" in hits and re.search(r"caption", t, re.I) and not re.search(r"b-?roll|broll|clip|footage|shot|image|photo|visual", t, re.I):
        hits.remove("visual_fit")  # "the captions look weird" is about captions, not the visuals
    return hits or ["other"]


def tc_str(sec):
    if sec is None:
        return ""
    sec = float(sec)
    return f"{int(sec // 60)}:{sec % 60:04.1f}"


def short(t, n=150):
    t = re.sub(r"\s+", " ", t or "").strip()
    return t if len(t) <= n else t[: n - 1].rstrip() + "..."


ALIAS = {"cjm": "a team member"}   # a strategist is a team member's own Frame.io login (the lead's kit 2026-11-25; user took it 2026-11-27)


def _who(name):
    n = (name or "").strip()
    return ALIAS.get(n.lower(), n)


def groups_of(r):
    """The strategist(s) a comment is filed under: the job's Notion strategist. Creator Program jobs (no strategist
    column) go under the person who wrote the comment."""
    sts = [_who(x) for x in (r["strategists"] or "").split(",") if x.strip()]
    if sts:
        return [(s, "strategist") for s in sts]
    return [(_who(r["author"]) or "?", "reviewer (Creator Program)")]


STANDARDS = os.path.join(ROOT, "standards")


def standards_line(name):
    """the lead's curated standards file for this strategist (STRATEGISTS\\standards, from his kit 2026-11-26): what they
    want that differs from the default, dated. a team member.md part A is the Final QA list for every ad, whoever the strategist."""
    want = re.sub(r"[^a-z]", "", _who(name).lower())
    hit = next((f for f in sorted(os.listdir(STANDARDS)) if not f.startswith(("_", "README")) and re.sub(r"[^a-z]", "", f[:-3].lower()) == want), None) \
        if os.path.isdir(STANDARDS) else None
    cal = os.path.join(STANDARDS, "a team member.md")
    out = f"Curated standards for {_who(name)}: read {os.path.join(STANDARDS, hit)} (overrides, adds, top notes, conflicts)." if hit \
        else f"No curated standards file for {_who(name)} in {STANDARDS}."
    return out + (f" Every ad also passes part A of {cal} (Final QA)." if os.path.isfile(cal) else "")


def _theme_list(counter, examples, n):
    out = []
    for t, c in counter.most_common():
        seen, pick = set(), []
        for e in sorted(examples[t], key=lambda e: e["at"], reverse=True):  # newest first, one per job
            if e["job"] in seen:
                continue
            seen.add(e["job"]); pick.append(e)
            if len(pick) == 3:
                break
        out.append(dict(id=t, label=THEME_LABEL.get(t, t), count=c, share=round(100.0 * c / max(n, 1)), examples=pick))
    return out


def _precheck(themes):
    pre = []
    for t in themes:
        if t["id"] in CHECKS and (len(pre) < 3 or (t["share"] >= SHARE_MIN and len(pre) < 6)):
            pre.append(dict(theme=t["id"], check=CHECKS[t["id"]], share=t["share"]))
    return pre


def build_profiles(con, min_comments=1):
    rows = con.execute("""SELECT c.*, j.board, j.is_ai, j.format FROM comments c
                          LEFT JOIN jobs j ON j.job = c.job ORDER BY c.posted_at""").fetchall()
    as_strategist = Counter()
    for j in con.execute("SELECT strategists FROM jobs"):
        for s in [x.strip() for x in (j["strategists"] or "").split(",") if x.strip()]:
            as_strategist[s] += 1
    P = {}
    for r in rows:
        th = classify(r["text"])
        scope = "ai" if r["is_ai"] else "clip"
        for name, kind in groups_of(r):
            p = P.setdefault(name, dict(name=name, kind=kind, acks=0, authors=Counter(), first=None, last=None, recent=[],
                                        jobs={"all": set(), "clip": set(), "ai": set()}, n={"all": 0, "clip": 0, "ai": 0},
                                        th={"all": Counter(), "clip": Counter(), "ai": Counter()},
                                        ex={"all": defaultdict(list), "clip": defaultdict(list), "ai": defaultdict(list)}))
            p["authors"][r["author"] or "?"] += 1
            if th == ["ack"]:
                p["acks"] += 1
                continue
            at = (r["posted_at"] or "")[:10]
            if at:
                p["first"] = min(p["first"] or at, at)
                p["last"] = max(p["last"] or at, at)
            ex = dict(text=short(r["text"], 180), job=r["job"], hook=r["hook"] or "", v=r["version_number"], tc=tc_str(r["tc_s"]),
                      at=at, by=r["author"] or "", ai=bool(r["is_ai"]))
            for sc in ("all", scope):
                p["n"][sc] += 1
                p["jobs"][sc].add(r["job"])
                for t in th:
                    p["th"][sc][t] += 1
                    p["ex"][sc][t].append(ex)
            p["recent"].append(ex)
    out = []
    for name, p in P.items():
        if p["n"]["all"] < min_comments:
            continue
        themes = _theme_list(p["th"]["all"], p["ex"]["all"], p["n"]["all"])
        clip = _theme_list(p["th"]["clip"], p["ex"]["clip"], p["n"]["clip"])
        ai = _theme_list(p["th"]["ai"], p["ex"]["ai"], p["n"]["ai"])
        out.append(dict(name=name, kind=p["kind"], comments=p["n"]["all"], acks=p["acks"], jobs_with_notes=len(p["jobs"]["all"]),
                        jobs_as_strategist=as_strategist.get(name, 0), ai_jobs_with_notes=len(p["jobs"]["ai"]),
                        first=p["first"], last=p["last"], themes=themes,
                        clip=dict(comments=p["n"]["clip"], jobs=len(p["jobs"]["clip"]), themes=clip, precheck=_precheck(clip)),
                        ai=dict(comments=p["n"]["ai"], jobs=len(p["jobs"]["ai"]), themes=ai, precheck=_precheck(ai)),
                        precheck=_precheck(clip if p["n"]["clip"] >= 5 else themes),
                        posted_by=p["authors"].most_common(), recent=sorted(p["recent"], key=lambda e: e["at"], reverse=True)[:8]))
    out.sort(key=lambda x: (x["kind"] != "strategist", -x["comments"]))
    return out


def where_of(e):
    return " ".join(x for x in (e["job"], e["hook"], ("v%s" % e["v"]) if e["v"] else "", ("at " + e["tc"]) if e["tc"] else "", e["at"]) if x)


def profile_text(p, examples=2, scope=None):
    head = "%s (%s): %d notes on %d jobs" % (p["name"], p["kind"], p["comments"], p["jobs_with_notes"])
    if p["jobs_as_strategist"]:
        head += ", strategist on %d jobs" % p["jobs_as_strategist"]
    if p["first"]:
        head += ", %s to %s" % (p["first"], p["last"])
    L = [head]
    order = [scope] if scope in ("clip", "ai") else []
    order += [s for s in ("clip", "ai") if s not in order]
    for sc in order:
        part = p[sc]
        if not part["comments"]:
            continue
        L.append("  On %s jobs (%d notes on %d jobs), usually asks for:" % ("clip" if sc == "clip" else "AI", part["comments"], part["jobs"]))
        for t in [t for t in part["themes"] if t["id"] not in NOT_ASKS][:8]:
            L.append("   - %s: %d%% (%d)" % (t["label"], t["share"], t["count"]))
            for e in t["examples"][:examples]:
                L.append('       "%s"  [%s]' % (e["text"], where_of(e)))
        if part["precheck"]:
            L.append("  Pre-check before hand-over (%s jobs):" % ("clip" if sc == "clip" else "AI"))
            for c in part["precheck"]:
                L.append("   - " + c["check"])
        if scope in ("clip", "ai"):
            break  # the job's own kind only
    L.append("  Posted on Frame.io by: " + ", ".join("%s %d" % (a, n) for a, n in p["posted_by"][:5]))
    return "\n".join(L)


BRAIN = os.path.join(os.path.expanduser("~"), "Desktop", "BETA-01", "BETA 0.05.txt")
B_START = "[strategist notes: start - rebuilt by tools\\strategist_notes.py report --brain; do not edit by hand]"
B_END = "[strategist notes: end]"


def brain_block(profiles, stats):
    L = [B_START,
         "L6.1 STRATEGIST NOTES (snapshot %s: %d Frame.io notes on %d jobs, every editor's shares; live data: STRATEGISTS\\STRATEGISTS.md and "
         "tools\\strategist_notes.py profile; card PR-REVISION-04). Clip-job asks first, then AI-job asks." % (now(), stats["comments"], stats["jobs"])]
    for p in profiles:
        if p["comments"] < 3:
            continue
        who = ("strategist on %d jobs" % p["jobs_as_strategist"]) if p["kind"] == "strategist" else "Creator Program reviewer"
        L.append("- %s (%s; %d notes on %d jobs)" % (p["name"], who, p["comments"], p["jobs_with_notes"]))
        for sc, label in (("clip", "clips"), ("ai", "AI")):
            part = p[sc]
            if part["comments"] < 2:
                continue
            top = [t for t in part["themes"] if t["id"] not in NOT_ASKS][:5]
            L.append("    %s (%d): %s." % (label, part["comments"], "; ".join("%s %d%%" % (t["label"].split(" (")[0].lower(), t["share"]) for t in top)))
            if top and top[0]["examples"]:
                e = top[0]["examples"][0]
                L.append('      e.g. "%s" (%s %s)' % (short(e["text"], 100), e["job"], e["hook"]))
    L.append(B_END)
    return L


def write_brain(block):
    if not os.path.isfile(BRAIN):
        return "brain not found"
    lines = open(BRAIN, encoding="utf-8").read().split("\n")
    if B_START in lines and B_END in lines:
        s = lines.index(B_START); e = lines.index(B_END, s)
        lines[s:e + 1] = block
    else:  # first time: at the end of L6, before the L7 bar
        try:
            l6 = next(i for i, l in enumerate(lines) if l.startswith("L6  REFERENCE"))
            l7 = next(i for i in range(l6, len(lines)) if lines[i].startswith("L7  LOGS"))
        except StopIteration:
            return "L6 not found"
        ins = l7 - 1
        while ins > l6 and (lines[ins - 1].startswith("=") or not lines[ins - 1].strip()):
            ins -= 1
        lines[ins:ins] = [""] + block
    open(BRAIN, "w", encoding="utf-8", newline="\n").write("\n".join(lines))
    return "brain L6.1 rebuilt"


def _md_themes(M, themes):
    for t in [t for t in themes if t["id"] == "other" or t["id"] not in NOT_ASKS]:
        M.append("- **%s**: %d%% of notes (%d)" % (t["label"], t["share"], t["count"]))
        for e in t["examples"]:
            M.append('  - "%s" (%s)' % (e["text"], where_of(e)))


def cmd_report(a):
    con = db()
    for r in con.execute("SELECT id, text FROM comments").fetchall():
        con.execute("UPDATE comments SET themes=? WHERE id=?", (",".join(classify(r["text"])), r["id"]))
    con.commit()
    profiles = build_profiles(con)
    q = lambda s: con.execute(s).fetchone()[0]
    stats = dict(comments=q("SELECT COUNT(*) FROM comments"), jobs=q("SELECT COUNT(DISTINCT job) FROM comments"),
                 shares_scanned=q("SELECT COUNT(*) FROM jobs WHERE last_scan IS NOT NULL"), shares=q("SELECT COUNT(*) FROM jobs WHERE share_id IS NOT NULL"),
                 first=q("SELECT MIN(substr(posted_at,1,10)) FROM comments"), last=q("SELECT MAX(substr(posted_at,1,10)) FROM comments"),
                 last_sweep=q("SELECT MAX(at) FROM runs"), unscanned=q("SELECT COUNT(*) FROM jobs WHERE share_id IS NOT NULL AND last_scan IS NULL"),
                 errors=q("SELECT COUNT(*) FROM jobs WHERE scan_note LIKE 'ERR%'"))
    commenters = defaultdict(list)  # who wrote on each job, most first (peeak. finds C-code reviewers by it, 2026-11-21)
    for r in con.execute("SELECT job, author, COUNT(*) n FROM comments GROUP BY job, author ORDER BY job, n DESC"):
        commenters[r["job"]].append([r["author"] or "?", r["n"]])
    jobmap = {r["job"]: dict(strategists=r["strategists"], editor=r["editor"], ai=bool(r["is_ai"]), commenters=commenters.get(r["job"], []))
              for r in con.execute("SELECT job, strategists, editor, is_ai FROM jobs")}
    data = dict(about="Frame.io strategist notes (BETA 0.05 PR-REVISION-04). Built by tools\\strategist_notes.py report; read-only for apps.",
                built=now(), stats=stats, themes=THEME_LABEL, not_asks=list(NOT_ASKS), checks=CHECKS, profiles=profiles, jobs=jobmap)
    # written to a temporary name first, then swapped in, so a reader never sees half a file
    for path, kw in ((os.path.join(ROOT, "profiles.json"), dict(indent=1)),
                     (os.path.join(os.path.expanduser("~"), "Desktop", "BETA-01", "PEEAK", "strategists.json"), {})):
        if not os.path.isdir(os.path.dirname(path)):
            continue
        tmp = path + ".tmp"
        json.dump(data, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, **kw)
        os.replace(tmp, path)
    M = ["# STRATEGIST NOTES (Frame.io)", "",
         "Built %s from %d comments on %d jobs (%s to %s); %d of %d Frame.io shares read, every editor's jobs on both Notion boards."
         % (now(), stats["comments"], stats["jobs"], stats["first"], stats["last"], stats["shares_scanned"], stats["shares"]), "",
         "How to use it: before a build hand-over or a revision round, find the job's strategist (Notion \"Strategist\", or the last part of the",
         "Concept Name) and pre-check that strategist's usual asks below (clip jobs and AI jobs are listed apart). Card: BETA 0.05 PR-REVISION-04.",
         "Most notes are posted from the shared \"Manly Editors\" Frame.io account, so each note is filed under the job's strategist.",
         "Creator Program jobs (C codes) have no strategist on the board, so their notes are filed under whoever wrote them.", ""]
    for p in profiles:
        M += ["## %s  (%s)" % (p["name"], p["kind"]), ""]
        line = "%d notes on %d jobs" % (p["comments"], p["jobs_with_notes"])
        if p["jobs_as_strategist"]:
            line += "; strategist on %d jobs in Notion" % p["jobs_as_strategist"]
        if p["first"]:
            line += "; %s to %s" % (p["first"], p["last"])
        M += [line, ""]
        for sc, label in (("clip", "clip jobs"), ("ai", "AI jobs")):
            part = p[sc]
            if not part["comments"]:
                continue
            M += ["### On %s: %d notes on %d jobs" % (label, part["comments"], part["jobs"]), "", "Usually asks for:"]
            _md_themes(M, part["themes"])
            if part["precheck"]:
                M += ["", "Pre-check before hand-over:"] + ["- " + c["check"] for c in part["precheck"]]
            M.append("")
        M += ["Posted on Frame.io by: " + ", ".join("%s (%d)" % (a2, n) for a2, n in p["posted_by"]), ""]
    open(os.path.join(ROOT, "STRATEGISTS.md"), "w", encoding="utf-8").write("\n".join(M) + "\n")
    msg = ("; " + write_brain(brain_block(profiles, stats))) if a.brain else ""
    print("report: %d people, %d comments; STRATEGISTS.md, profiles.json, PEEAK\\strategists.json%s" % (len(profiles), stats["comments"], msg))


def find_job(con, key, concept=None):
    """The one job a --job key means. Codes repeat across batches (CR-052 is in Batch 37, 39, 40, 41, 43, 44 ...), so a
    bare code never takes the first hit: the full Notion name (--concept) or "Batch NN_CODE" decides, else the code must
    match exactly one job. Returns (row or None, why)."""
    if concept:
        m = re.match(r"\s*(Batch \d+_[A-Za-z]+-\d+)", concept)
        if m:
            key = m.group(1)
    key = (key or "").strip()
    if not key:
        return None, "no job given"
    r = con.execute("SELECT * FROM jobs WHERE job=?", (key,)).fetchone()
    if r:
        return r, ""
    m = re.match(r"(?i)\s*Batch\s*(\d+)\s*_\s*([A-Za-z]+-\d+)", key)
    if m:
        r = con.execute("SELECT * FROM jobs WHERE job=?", (f"Batch {int(m.group(1))}_{m.group(2).upper()}",)).fetchone()
        return (r, "") if r else (None, f"{key} isn't in the notes yet (a new job)")
    if re.fullmatch(r"(?i)[A-Za-z]+-\d+", key):
        rows = [r for r in con.execute("SELECT * FROM jobs WHERE job LIKE ?", ("%_" + key.upper(),)).fetchall()
                if re.search(r"_" + re.escape(key.upper()) + r"$", r["job"] or "", re.I)]
        if len(rows) == 1:
            return rows[0], ""
        if rows:
            return None, (f"{key} is in {len(rows)} batches ({', '.join(sorted(r['job'] for r in rows))}): give \"Batch NN_{key.upper()}\" "
                          "or the full Notion name with --concept")
        return None, f"no job {key} in the notes yet"
    rows = con.execute("SELECT * FROM jobs WHERE concept LIKE ?", ("%" + key + "%",)).fetchall()
    if len(rows) == 1:
        return rows[0], ""
    return None, (f"{len(rows)} jobs match {key!r}: give \"Batch NN_CODE\" or --concept" if rows else f"no job like {key!r}")


def strategist_from_concept(concept, profiles):
    """Content Pipeline names end with the strategist ("..._the editor_a strategist"); taken only when a profile has that name."""
    last = (concept or "").strip().rstrip("_").split("_")[-1].strip()
    return last if last and any(p["name"].lower() == last.lower() for p in profiles) else ""


def cmd_profile(a):
    con = db()
    profiles = build_profiles(con)
    names, scope = [], None
    if a.job or a.concept:
        r, why = find_job(con, a.job, a.concept)
        if r:
            names = [x.strip() for x in (r["strategists"] or "").split(",") if x.strip()]
            scope = "ai" if r["is_ai"] else "clip"
            print("%s (%s job): strategist %s" % (r["job"], "AI" if r["is_ai"] else "clip", ", ".join(names) or "(none on the board: Creator Program job)"))
            if not names:
                names = [p["name"] for p in profiles if p["kind"] != "strategist"][:3]
        else:
            st = strategist_from_concept(a.concept, profiles)
            if st:
                names = [st]
                scope = "ai" if (AI_RX.search(a.concept) or any(f in a.concept for f in AI_FORMATS)) else "clip"
                print("%s (new job, from its Notion name): strategist %s" % (a.job or a.concept[:40], st))
            elif not a.name:
                sys.exit(why + ("" if a.concept or "--concept" in why else "; or give the full Notion name with --concept"))
    if a.name:
        names.append(a.name)
    if a.ai:
        scope = "ai"
    elif a.clips:
        scope = "clip"
    shown = 0
    names = [_who(n) for n in names]
    for n in names:                                      # first, so peeak.'s 6000-character clip of this output keeps it
        print(standards_line(n))
    for n in names:
        for p in profiles:
            if p["name"].lower() == n.lower() or (len(n) > 2 and n.lower() in p["name"].lower()):
                print(profile_text(p, examples=a.examples, scope=scope)); print(); shown += 1
                break
    if not shown:
        print("no notes yet for", ", ".join(names) or "?")


_GENERIC = {"batch", "ugc", "usa", "australia", "aus", "the", "this", "and", "for", "with", "ron", "v1", "v2", "v3"}


def _concept_tokens(text, drop=()):
    toks = {w for w in re.split(r"[^a-z0-9]+", (text or "").lower()) if len(w) > 2 and not any(ch.isdigit() for ch in w)}
    return toks - _GENERIC - {d.lower() for d in drop}


def cmd_notes(a):
    """Every note filed under one strategist, as a pre-hand-over checklist (PR-REVISION-04, user 2026-11-21: "do what needs
    to be done to make it acceptable to the strategist for lesser revisions"): the job's own notes, then the most similar
    jobs' notes in full, then every other note by theme. Same-text notes on several hooks are shown once."""
    con = db()
    name, scope, me = a.name, ("ai" if a.ai else "clip" if a.clips else None), None
    if a.job or a.concept:
        r, why = find_job(con, a.job, a.concept)
        if r:
            me = dict(job=r["job"], concept=r["concept"] or r["job"], strategists=r["strategists"], is_ai=r["is_ai"])
        elif not a.concept:
            sys.exit(why + ": give its full Notion name with --concept")
    if a.concept:  # the job's full Notion name: a new job may not be in the jobs table yet, and codes repeat across batches
        m = re.match(r"\s*(Batch \d+_[A-Za-z]+-\d+)", a.concept)
        me = dict(job=m.group(1) if m else a.concept.strip(), concept=a.concept, strategists=(me or {}).get("strategists", ""),
                  is_ai=bool(AI_RX.search(a.concept) or any(f in a.concept for f in AI_FORMATS)))
    if me:
        scope = scope or ("ai" if me["is_ai"] else "clip")
        if not name:
            sts = [x.strip() for x in (me["strategists"] or "").split(",") if x.strip()]
            if not sts and a.concept:                # a new job: its Notion name ends with the strategist ("..._the editor_a strategist")
                st = strategist_from_concept(a.concept, build_profiles(con))
                sts = [st] if st else []
            if not sts:
                sys.exit("no strategist on the board for %s: give the name" % me["job"])
            name = sts[0]
    if not name:
        sys.exit("give a strategist's name, --job or --concept")
    rows = con.execute("""SELECT c.*, j.is_ai, j.concept FROM comments c LEFT JOIN jobs j ON j.job = c.job
                          ORDER BY c.posted_at DESC""").fetchall()
    nl = name.lower()
    notes = []
    for r in rows:
        if not any(n.lower() == nl or (len(nl) > 2 and nl in n.lower()) for n, _ in groups_of(r)):
            continue
        if (scope == "clip" and r["is_ai"]) or (scope == "ai" and not r["is_ai"]):
            continue
        th = classify(r["text"])
        if th == ["ack"]:
            continue
        notes.append(dict(job=r["job"], concept=r["concept"] or r["job"], hook=r["hook"] or "", v=r["version_number"],
                          tc=tc_str(r["tc_s"]), at=(r["posted_at"] or "")[:10], text=short(r["text"], 400),
                          drawing=bool(r["drawing"]), themes=th, key=re.sub(r"[^a-z0-9]+", " ", (r["text"] or "").lower()).strip()))
    if not notes:
        sys.exit("no notes yet for " + name)
    drop = [name] + ([me["job"].split("_")[0]] if me else [])
    target = _concept_tokens((me["concept"] or me["job"]) if me else "", drop)
    by_job = defaultdict(list)
    for n in notes:
        by_job[n["job"]].append(n)
    def sim(job):
        t = _concept_tokens(by_job[job][0]["concept"], drop)
        return len(t & target) / max(len(t | target), 1)
    own = [j for j in by_job if me and (j == me["job"] or j.startswith(me["job"] + "_") or j.startswith(me["job"] + " "))]
    similar = sorted((j for j in by_job if j not in own), key=lambda j: (-sim(j), -len(by_job[j])))[: a.similar] if target else []
    def line(n):
        where = " ".join(x for x in (n["hook"], ("v%s" % n["v"]) if n["v"] else "", ("at " + n["tc"]) if n["tc"] else "", n["at"]) if x)
        return "- \"%s\"%s  [%s]" % (n["text"], " (with a drawing)" if n["drawing"] else "", where)
    M = ["# %s's notes as a checklist (%s jobs)" % (name, scope or "all"), "",
         "From tools\\strategist_notes.py notes on %s: %d notes on %d jobs. Same-text notes on several hooks are shown once."
         % (now(), len(notes), len(by_job)), ""]
    if me:
        M += ["Job: %s" % (me["concept"] or me["job"]), ""]
    seen = set()
    def block(title, items):
        out = []
        for n in sorted(items, key=lambda n: (n["at"], n["hook"], n["tc"])):
            if n["key"] in seen:
                continue
            seen.add(n["key"]); out.append(line(n))
        if out:
            M.extend(["## " + title, ""] + out + [""])
    for j in own:
        block("This job's own notes (revision rounds)", by_job[j])
    for j in similar:
        block("Similar job: %s (match %.0f%%)" % (by_job[j][0]["concept"], 100 * sim(j)), by_job[j])
    themes = defaultdict(list)
    for n in notes:
        if n["key"] in seen:
            continue
        for t in n["themes"]:
            if t not in NOT_ASKS:
                themes[t].append(n)
    for t, items in sorted(themes.items(), key=lambda kv: -len(kv[1])):
        out, keys = [], set()
        for n in items:  # newest first
            if n["key"] in keys or n["key"] in seen:
                continue
            keys.add(n["key"]); out.append(line(n) + "  " + n["job"].split("_")[0] + "_" + (n["job"].split("_") + [""])[1])
            if len(out) >= a.per_theme:
                break
        if out:
            M.extend(["## Other jobs: %s (%d notes)" % (THEME_LABEL.get(t, t), len(items)), ""] + out + [""])
    text = "\n".join(M) + "\n"
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text)
        print("notes: %s, %d notes on %d jobs (%d similar shown in full) -> %s" % (name, len(notes), len(by_job), len(similar), a.out))
    else:
        sys.stdout.write(text)


def register_report(sp):
    s = sp.add_parser("notes"); s.add_argument("name", nargs="?"); s.add_argument("--job"); s.add_argument("--concept"); s.add_argument("--out")
    s.add_argument("--similar", type=int, default=6); s.add_argument("--per-theme", dest="per_theme", type=int, default=25)
    s.add_argument("--clips", action="store_true"); s.add_argument("--ai", action="store_true")
    s.set_defaults(f=cmd_notes)
    s = sp.add_parser("report"); s.add_argument("--brain", action="store_true", help="also rebuild L6.1 in BETA 0.05"); s.set_defaults(f=cmd_report)
    s = sp.add_parser("profile"); s.add_argument("name", nargs="?"); s.add_argument("--job"); s.add_argument("--concept")
    s.add_argument("--examples", type=int, default=2)
    s.add_argument("--clips", action="store_true"); s.add_argument("--ai", action="store_true")
    s.set_defaults(f=cmd_profile)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("jobs"); s.add_argument("--sql", nargs="*"); s.add_argument("--relink", action="store_true"); s.set_defaults(f=cmd_jobs)
    s = sp.add_parser("resolve"); s.add_argument("--all", action="store_true"); s.set_defaults(f=cmd_resolve)
    s = sp.add_parser("queue"); s.add_argument("--all", action="store_true"); s.add_argument("--failed", action="store_true")
    s.add_argument("--since", type=int); s.add_argument("--jobs"); s.add_argument("--limit", type=int); s.add_argument("--codes", action="store_true"); s.add_argument("--weekly", action="store_true")
    s.set_defaults(f=cmd_queue)
    s = sp.add_parser("ingest"); s.add_argument("files", nargs="+"); s.add_argument("--kind", default="sweep"); s.set_defaults(f=cmd_ingest)
    s = sp.add_parser("stats"); s.set_defaults(f=cmd_stats)
    extra = globals().get("register_report")
    if extra:
        extra(sp)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
