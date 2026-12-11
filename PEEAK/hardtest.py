"""peeak. hard test (2026-11-23). Run it while peeak. is paused (Setup ▸ Pause): python -X utf8 hardtest.py. Safe: peeak. stays paused; nothing is exported, built, posted, sent or written to Notion.
Writes only into a throwaway preview project (removed at the end) and a flood folder (removed at the end).
Sections: 1 every GET, 2 hostile GETs, 3 bad POSTs, 4 cross-site calls, 5 load, 6 event flood, 7 notes round trip."""
import json, os, shutil, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

PEEAK = os.path.dirname(os.path.abspath(__file__))
PREV = os.path.join(PEEAK, "previews")
BASE = "http://127.0.0.1:8765"
REAL = "Batch 42_CR-051 a strategist v1"          # a project that stays in the list (In Review); was CR-052 until it was archived
TEST = "ZZ Hardtest_CR-997 v1"
FLOOD = "ZZ Flood_CR-998 v1"
FAIL, LOG = [], []


def req(path, body=None, method=None, headers=None, timeout=60, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    r = urllib.request.Request(BASE + path, data=data, method=method or ("POST" if data is not None else "GET"), headers=headers or {})
    if data is not None and "Content-Type" not in (headers or {}):
        r.add_header("Content-Type", "application/json")
    t = time.time()
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            b = resp.read()
            return resp.status, b, (time.time() - t) * 1000
    except urllib.error.HTTPError as e:
        return e.code, e.read(), (time.time() - t) * 1000
    except Exception as e:
        return 0, str(e).encode(), (time.time() - t) * 1000


def check(name, ok, detail=""):
    LOG.append(("PASS" if ok else "FAIL", name, detail))
    if not ok:
        FAIL.append(name)


def alive():
    s, _, _ = req("/api/jobs", timeout=10)
    return s == 200


# ---------- setup: the throwaway project ----------
src, dst = os.path.join(PREV, REAL), os.path.join(PREV, TEST)
shutil.rmtree(dst, ignore_errors=True)
os.makedirs(dst)
idx = json.load(open(os.path.join(src, "index.json"), encoding="utf-8"))
idx["project"] = TEST
json.dump(idx, open(os.path.join(dst, "index.json"), "w", encoding="utf-8"))
for f in ("H1.mp4",):
    os.link(os.path.join(src, f), os.path.join(dst, f))          # a hard link: no copy, the same file
json.dump([], open(os.path.join(dst, "notes.json"), "w", encoding="utf-8"))
P, T = quote(TEST), "H1"

# ---------- 1. every GET with good input ----------
gets = ["/api/cooking", "/api/engine", "/api/jobs", "/api/jobs/list", "/api/projects", "/api/notifications", "/api/requests",
        "/api/history", "/api/standing", "/api/settings", "/api/changelog", "/api/batch/candidates", "/api/tally", "/api/setup",
        "/api/strategists", "/api/telegram", "/api/worker", "/api/build", "/api/editor", "/api/debug", "/api/update", "/api/autosetup",
        "/api/frameio/autofix", "/api/capcut", "/api/library", "/api/control", "/api/lessons", "/api/ai", "/api/memory", "/api/memory?code=CR-052", f"/api/ask?name={P}", "/api/job?code=CR-051", "/api/jobs/comments?code=CR-052",
        f"/api/project?name={P}", f"/api/markers?name={P}", f"/api/references?name={P}", f"/api/words?name={P}&timeline={T}",
        f"/api/wave?name={P}&timeline={T}", f"/api/sprite?name={P}&timeline={T}", f"/api/compare?a={quote(REAL)}&b={P}&timeline={T}",
        f"/api/warnfix/list?name={quote(REAL)}", f"/api/export/plan?name={quote(REAL)}&timeline={T}", "/", "/app.css", "/app.js", "/favicon.ico"]
slow = []
for g in gets:
    s, b, ms = req(g)
    check(f"GET {g.split('?')[0]}", s == 200, f"{s} {b[:120]!r}")
    if ms > 1500:
        slow.append(f"{g.split('?')[0]} {ms:.0f} ms")
s, b, _ = req(f"/media/{P}/H1.mp4", headers={"Range": "bytes=0-1023"})
check("video byte range", s == 206 and len(b) == 1024, f"{s} {len(b)}")
s, b, _ = req(f"/media/{quote(REAL + '/prev', safe='')}/H1.mp4", headers={"Range": "bytes=0-1023"})
check("before/after: the previous render's video", s == 206 and len(b) == 1024, f"{s} {b[:80]!r}")
s, b, _ = req(f"/api/project?name={quote(REAL + '/prev', safe='')}")
check("before/after: the previous render's project", s == 200, f"{s} {b[:80]!r}")

# ---------- 2. hostile GETs: never a file from outside previews, never a server error ----------
evil = ["..", "../..", "..\\..\\peeak_app.py", "../../review_server.py", "C:\\Windows\\win.ini", "\\\\?\\C:\\Windows\\win.ini",
        "%2e%2e%2f%2e%2e%2freview_server.py", "", ".", "x" * 3000, "Batch 42_CR-052 a strategist v1/../../review_server.py", "nul", "con"]
for e in evil:
    for g in (f"/api/project?name={quote(e)}", f"/api/markers?name={quote(e)}", f"/api/wave?name={quote(e)}&timeline=H1",
              f"/media/{quote(e)}/H1.mp4", f"/media/{P}/{quote('../../' + REAL + '/H1.mp4')}", f"/sprite/{quote(e)}/sprite_H1.jpg",
              f"/ref/{quote(e)}/1", f"/api/ask?name={quote(e)}", f"/api/media/thumb?ref={quote(e)}", f"/api/media/preview?ref={quote(e)}"):
        s, b, _ = req(g, timeout=20)
        leaked = b"import " in b or b"[fonts]" in b.lower() or b"def " in b
        check(f"hostile GET {g[:60]}", s in (400, 403, 404) and not leaked, f"{s} {b[:80]!r}")
for g in ("/api/wave?name=" + P, "/api/compare?a=" + P, "/api/project", f"/api/sprite?name={P}&timeline=NOPE", f"/api/words?name={P}&timeline=NOPE"):
    s, b, _ = req(g)
    check(f"missing/bad param {g[:50]}", s in (400, 404), f"{s} {b[:100]!r}")
for e in ("../../x", "con", "CR-1/../../a", "x" * 3000, "%00"):
    s, b, _ = req(f"/api/memory?code={quote(e)}")
    check(f"hostile memory code {e[:20]!r}", s == 400 and b"Traceback" not in b, f"{s} {b[:80]!r}")
check("still alive after hostile GETs", alive())

# ---------- 3. bad POSTs (only routes where bad input is refused before any action) ----------
bads = [("/api/notes", b"{not json"), ("/api/notes", b""), ("/api/notes", json.dumps({"project": "nope"}).encode()),
        ("/api/notes", json.dumps({"project": TEST}).encode()), ("/api/notes", json.dumps({"project": TEST, "timeline": "NOPE", "frame": 1, "text": "x"}).encode()),
        ("/api/notes", json.dumps({"project": TEST, "timeline": "H1", "frame": "abc", "text": "x"}).encode()),
        ("/api/notes/update", json.dumps({"project": TEST, "id": "nope", "status": "done"}).encode()),
        ("/api/export", json.dumps({"project": "../../x", "timeline": "H1"}).encode()), ("/api/post", json.dumps({"project": "nope"}).encode()),
        ("/api/warnfix", json.dumps({"project": "nope"}).encode()), ("/api/batch", json.dumps({"items": [{"project": "../../review_server.py"}]}).encode()),
        ("/api/engine/answer", b"[]"), ("/api/decide", json.dumps({"project": TEST}).encode()), ("/api/nope", b"{}"),
        ("/api/notes", b"[" * 100000),
        ("/api/lessons/delete", json.dumps({"id": "../../x"}).encode()), ("/api/lessons/delete", json.dumps({}).encode()),
        ("/api/lessons/delete", b"[1]"),
        ("/api/ask", json.dumps({"project": "../../x", "timeline": "H1", "text": "hi"}).encode()),
        ("/api/ask", json.dumps({"project": TEST, "timeline": "NOPE", "text": "hi"}).encode()),
        ("/api/ask", json.dumps({"project": TEST, "timeline": "H1", "frame": "abc", "text": "hi"}).encode()),
        ("/api/ask", json.dumps({"project": TEST, "timeline": "H1", "frame": 1, "text": ""}).encode()),
        ("/api/ask", json.dumps({"project": TEST, "timeline": "H1", "frame": 1, "text": "x", "mode": "rm -rf"}).encode()),
        ("/api/ask/clear", json.dumps({"project": "con"}).encode()),
        ("/api/edit/preview", json.dumps({"project": "../../x", "timeline": "H1", "ops": []}).encode()),
        ("/api/edit/preview", json.dumps({"project": TEST, "timeline": "NOPE", "ops": [{"track": "CAPTIONS", "index": 1, "frame": 1, "edge": "start", "n": 1}]}).encode()),
        ("/api/edit/preview", json.dumps({"project": TEST, "timeline": "H1", "ops": [{"track": "A-ROLL", "index": 1, "frame": 1, "edge": "start", "n": 1}]}).encode()),
        ("/api/edit/preview", json.dumps({"project": TEST, "timeline": "H1", "ops": [{"track": "CAPTIONS", "index": 1, "frame": 1, "edge": "start", "n": 99}]}).encode()),
        ("/api/edit", json.dumps({"project": TEST, "timeline": "H1", "ops": []}).encode()),
        ("/api/edit", json.dumps({"project": TEST, "timeline": "H1", "ops": [{"track": "../../x", "index": 1, "frame": 1, "edge": "start", "n": 1}]}).encode())]
for path, raw in bads:
    s, b, _ = req(path, raw=raw, timeout=20)
    check(f"bad POST {path} {raw[:30]!r}", s in (400, 404, 409, 413, 422), f"{s} {b[:100]!r}")
s, b, _ = req("/api/notes", raw=b"x" * (5 << 20), timeout=30)
check("5 MB body refused", s == 413, f"{s}")
s, b, _ = req("/api/lessons/delete", {"id": "0123abcd"})
check("lessons: deleting an unknown lesson is a quiet no", s == 200 and json.loads(b).get("ok") is False, f"{s} {b[:80]!r}")
s, b, _ = req("/api/jobs/cancel", {"code": "CR-000"})
check("Start queue: cancelling a job that isn't queued", s in (200, 400, 404) and b"Traceback" not in b, f"{s} {b[:80]!r}")
c = json.loads(req("/api/control")[1])
check("control: no export / post / batch items while exports are hidden",
      not [i for k in ("needs", "ready") for i in c[k] if str(i.get("id", "")).split("|")[0] in ("post", "batch")], "")
check("control: paused shows first with Resume", bool(c["needs"]) and c["needs"][0]["id"] == "paused", str(c["needs"][:1])[:120])
css = req("/app.css")[1].decode("utf-8", "replace")
check("export buttons hidden by the page", "#exportbtn,#postbtn,#hbatchbtn,#hbatch,#batch{display:none !important}" in css, "")
check("still alive after bad POSTs", alive())

# ---------- 4. cross-site calls: a website open in a browser must not be able to command peeak. ----------
s, b, _ = req("/api/engine/nudge", {"why": "test"}, headers={"Origin": "https://evil.example", "Content-Type": "text/plain"})
check("cross-site POST (Origin evil) refused", s == 403, f"{s} {b[:80]!r}")
s, b, _ = req("/api/engine/nudge", {"why": "test"}, headers={"Sec-Fetch-Site": "cross-site", "Content-Type": "text/plain"})
check("cross-site POST (Sec-Fetch-Site) refused", s == 403, f"{s}")
s, b, _ = req("/api/lessons/delete", {"id": "0123abcd"}, headers={"Origin": "https://evil.example", "Content-Type": "text/plain"})
check("cross-site lesson delete refused", s == 403, f"{s}")
s, b, _ = req("/api/jobs/request", {"kind": "start_job", "code": "CR-001"}, headers={"Origin": "https://evil.example", "Content-Type": "text/plain"})
check("cross-site Start job refused", s == 403, f"{s}")
s, b, _ = req("/api/ask", {"project": TEST, "timeline": "H1", "frame": 1, "text": "x", "mode": "do"}, headers={"Origin": "https://evil.example", "Content-Type": "text/plain"})
check("cross-site Ask peeak. (Do it) refused", s == 403, f"{s}")
s, b, _ = req("/api/edit", {"project": TEST, "timeline": "H1", "ops": [{"track": "CAPTIONS", "index": 1, "frame": 1, "edge": "start", "n": 1}]},
              headers={"Origin": "https://evil.example", "Content-Type": "text/plain"})
check("cross-site edit (Apply to V1) refused", s == 403, f"{s}")
s, b, _ = req("/api/worker", headers={"Sec-Fetch-Site": "cross-site"})
check("cross-site GET refused", s == 403, f"{s}")
s, b, _ = req("/api/jobs", headers={"Host": "evil.example:8765"})
check("other Host name refused (DNS rebinding)", s == 403, f"{s}")
s, b, _ = req("/api/engine/nudge", {"why": "test"}, headers={"Origin": "http://127.0.0.1:8765"})
check("same-origin POST allowed", s == 200, f"{s} {b[:80]!r}")
s, b, _ = req("/api/jobs", headers={"Sec-Fetch-Site": "same-origin"})
check("same-origin GET allowed", s == 200, f"{s}")

# ---------- 5. load: 800 GETs from 40 threads ----------
mix = ["/api/cooking", "/api/control", "/api/lessons", "/api/jobs/list", "/api/projects", "/api/engine", f"/api/project?name={P}", "/api/notifications", "/api/jobs", "/app.js"]
times, codes = [], []
def one(i):
    s, b, ms = req(mix[i % len(mix)], timeout=60)
    return s, ms
t0 = time.time()
with ThreadPoolExecutor(40) as ex:
    for s, ms in ex.map(one, range(800)):
        codes.append(s)
        times.append(ms)
wall = time.time() - t0
bad = [c for c in codes if c != 200]
times.sort()
check("load: 800 GETs, 40 at once, no errors", not bad, f"{len(bad)} errors {sorted(set(bad))}")
LOG.append(("INFO", "load", f"{800 / wall:.0f} req/s; p50 {times[400]:.0f} ms, p95 {times[760]:.0f} ms, max {times[-1]:.0f} ms"))
# 30 long-polls waiting at once, then still answering
v = json.loads(req("/api/cooking/wait?v=-1")[1])["v"]
res = []
def wait_one(_):
    s, b, ms = req(f"/api/cooking/wait?v={v}", timeout=40)
    return s
ths = ThreadPoolExecutor(30)
futs = [ths.submit(wait_one, i) for i in range(30)]
time.sleep(1)
s, _, ms = req("/api/jobs", timeout=10)
check("server answers while 30 long-polls wait", s == 200 and ms < 2000, f"{s} {ms:.0f} ms")

# ---------- 6. event flood: 1500 files land at once in a preview folder ----------
fd = os.path.join(PREV, FLOOD)
shutil.rmtree(fd, ignore_errors=True)
os.makedirs(fd)
v0 = json.loads(req("/api/cooking/wait?v=-1")[1])["v"]
t0 = time.time()
for i in range(1500):
    open(os.path.join(fd, f"f{i}.tmp"), "w").write("x")
for i in range(1500):
    os.remove(os.path.join(fd, f"f{i}.tmp"))
time.sleep(2)
v1 = json.loads(req("/api/cooking/wait?v=-1")[1])["v"]
woke = [f.result(timeout=40) for f in futs]
check("the 30 long-polls all woke on the flood", all(w == 200 for w in woke), f"{woke.count(200)}/30")
LOG.append(("INFO", "flood", f"3000 file events in {time.time() - t0 - 2:.1f} s -> {v1 - v0} pushes (gathered)"))
check("flood gathered into a few pushes", 0 < v1 - v0 <= 20, f"{v1 - v0} pushes")
s, _, ms = req("/api/cooking", timeout=10)
check("pot still answers after the flood", s == 200, f"{s} {ms:.0f} ms")
shutil.rmtree(fd, ignore_errors=True)
ths.shutdown(wait=False)

# ---------- 7. notes round trip on the throwaway project ----------
s, b, _ = req("/api/notes", {"project": TEST, "timeline": "H1", "frame": 30, "end_frame": 60, "text": "hard test note: please ignore",
                             "drawing": [{"type": "box", "points": [[0.1, 0.1], [0.5, 0.5]]}, {"type": "evil", "points": [[0, 0], [1, 1]]}],
                             "clip": {"track": 1, "a": 10, "b": 40, "label": "x" * 1000}})
n = json.loads(b) if s == 200 else {}
check("add a note", s == 200 and n.get("tc") and len(n.get("drawing", [])) == 1 and "label" not in (n.get("clip") or {}), f"{s} {b[:120]!r}")
s, b, _ = req("/api/notes/update", {"project": TEST, "id": n.get("id"), "status": "done", "reply": "ok", "progress": {"step": 2, "of": 5, "text": "t"}})
check("update a note", s == 200, f"{s}")
notes = json.load(open(os.path.join(dst, "notes.json"), encoding="utf-8"))
check("note saved with its update", len(notes) == 1 and notes[0]["status"] == "done" and notes[0]["progress"]["step"] == 2, json.dumps(notes)[:150])
# 40 notes added at once from 8 threads: none lost (the notes lock)
def add(i):
    return req("/api/notes", {"project": TEST, "timeline": "H1", "frame": i, "text": f"parallel {i}"})[0]
with ThreadPoolExecutor(8) as ex:
    rs = list(ex.map(add, range(40)))
notes = json.load(open(os.path.join(dst, "notes.json"), encoding="utf-8"))
check("40 parallel notes, none lost", rs.count(200) == 40 and len(notes) == 41, f"{rs.count(200)} ok, {len(notes)} saved")
s, b, _ = req("/api/notes/update", {"project": TEST, "id": n.get("id"), "delete": True})
check("delete a note", s == 200 and len(json.load(open(os.path.join(dst, "notes.json"), encoding="utf-8"))) == 40)
s, b, _ = req(f"/api/project?name={P}")
check("project lists its notes", s == 200 and len(json.loads(b)["notes"]) == 40)

# ---------- cleanup + verdict ----------
check("still alive at the end", alive())
shutil.rmtree(dst, ignore_errors=True)
check("throwaway project removed", not os.path.exists(dst) and not os.path.exists(fd))
for st, name, d in LOG:
    if st != "PASS":
        print(f"{st}  {name}" + (f"  ({d})" if d else ""))
print(f"\n{sum(1 for s, _, _ in LOG if s == 'PASS')} passed, {len(FAIL)} failed" + (f"; slow: {', '.join(slow)}" if slow else ""))
