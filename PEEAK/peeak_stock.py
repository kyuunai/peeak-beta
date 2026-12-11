r"""peeak.'s free-stock service (BETA 0.05 PR-ENGINE-01 step 5 / PR-ENGINE-02 step 2, the user's "Yes, free stock only", 2026-11-23).

A headless revision or build whose note needs a clip none of the libraries has may get one from a FREE-licence site with no
sign-in. Only three sites, only their own pages and file servers:
    Pexels   pages www.pexels.com/video/...      files videos.pexels.com     Pexels License
    Pixabay  pages pixabay.com/videos/...        files cdn.pixabay.com       Pixabay Content License
    Mixkit   pages mixkit.co/free-stock-video/.. files assets.mixkit.co      Mixkit Stock Video Free License
Never Envato, paid stock, a sign-in, an account, a purchase, credits or an AI clip.

Pexels and Pixabay refuse plain fetches, so their pages are read in peeak.'s own off-screen window (peeak_app.page_read,
passed in as `reader`); files come straight from the file servers with curl.exe (Windows' own TLS, which this PC's antivirus
accepts). A clip is saved only inside a claimed job's folder, <job>\_edit\stock\, checked with ffprobe (a real video, the
size the server gave) and logged with its site, page and licence next to it and in stock_log.json.

Calls (review_server POST /api/stock/<call>):
    search   {site, query}           -> up to 12 clips {site, id, page, title, preview}; AI-labelled ones left out
    clip     {page}                  -> the clip's record: name, licence, files, best file, ai flag
    look     {page, code}            -> the small preview downloaded to <job>\_edit\stock\_look\ and 3 stills to look at
    download {page, code, file?}     -> the clip (best file, about 1080p) in <job>\_edit\stock\
"""
import glob, json, os, re, subprocess, threading, time, types
from urllib.parse import quote, unquote, urlparse

import peeak_paths as _paths
CLAIMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine", "claims")
NOWIN = 0x08000000
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
MAX_BYTES = 600 * 1024 * 1024
_LOCK = globals().get("_LOCK") or threading.Lock()

SITES = {
    "pexels": {"page_host": "www.pexels.com", "file_hosts": ("videos.pexels.com",),
               "search": "https://www.pexels.com/search/videos/{q}/",
               "clip": re.compile(r"^https://www\.pexels\.com/video/([a-z0-9\-%]+)-(\d+)/?$", re.I),
               "license": "Pexels License (free to use, no attribution needed)", "license_url": "https://www.pexels.com/license/",
               "license_mark": "pexels.com/license"},
    "pixabay": {"page_host": "pixabay.com", "file_hosts": ("cdn.pixabay.com",),
                "search": "https://pixabay.com/videos/search/{q}/",
                "clip": re.compile(r"^https://pixabay\.com/videos/([a-z0-9\-%]+)-(\d+)/?$", re.I),
                "license": "Pixabay Content License (free to use, no attribution needed)",
                "license_url": "https://pixabay.com/service/license-summary/", "license_mark": "license-summary"},
    "mixkit": {"page_host": "mixkit.co", "file_hosts": ("assets.mixkit.co",),
               "search": "https://mixkit.co/free-stock-video/discover/{q}/",
               "clip": re.compile(r"^https://mixkit\.co/free-stock-video/([a-z0-9\-]+)-(\d+)/?$", re.I),
               "license": "Mixkit Stock Video Free License", "license_url": "https://mixkit.co/license/#videoFree",
               "license_mark": "license/#videoFree"},
}
PAGE_HOSTS = {s["page_host"] for s in SITES.values()}
FILE_HOSTS = {h for s in SITES.values() for h in s["file_hosts"]}
AI_WORDS = re.compile(r"\b(ai[\s\-_]?generated|generated (with|by) ai|ai[\s\-_]?art|ai[\s\-_]?video|midjourney|stable diffusion|"
                      r"text[\s\-]to[\s\-]video|ki[\s\-]generiert|aigc)\b", re.I)


def _ffbin(name):
    import shutil
    return shutil.which(name) or next(iter(glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages",
                                                                   "Gyan.FFmpeg_*", "ffmpeg-*", "bin", name + ".exe"))), name)


FFPROBE, FFMPEG = _ffbin("ffprobe"), _ffbin("ffmpeg")


def _clip_id(page):
    page = str(page or "").strip()
    for k, s in SITES.items():
        m = s["clip"].match(page)
        if m:
            return k, m.group(2), m.group(1)
    return None, None, None


def _curl(args, timeout=60):
    try:
        return _curl_run(args, timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"the download took over {timeout} s")


def _curl_run(args, timeout):
    return subprocess.run(["curl.exe", "-sS", "-L", "--max-redirs", "3", "--max-time", str(int(timeout)), "--proto", "=https",
                           "--proto-redir", "=https", "-A", UA] + args, capture_output=True,
                          timeout=timeout + 15, creationflags=NOWIN)


def read_page(url, reader=None):
    """A page of one of the three sites as HTML. Pexels and Pixabay through peeak.'s own window, Mixkit straight."""
    host = (urlparse(url).hostname or "").lower()
    if urlparse(url).scheme != "https" or host not in PAGE_HOSTS:
        raise ValueError("only Pexels, Pixabay and Mixkit pages")
    if host != "mixkit.co":
        if not reader:
            raise RuntimeError("Pexels and Pixabay pages need peeak.'s own window (run peeak. as the app)")
        r = reader(url)
        if not isinstance(r, dict) or r.get("error"):
            raise RuntimeError((r or {}).get("error") or "the page didn't load")
        return r.get("html") or ""
    p = _curl(["--max-filesize", "8000000", url], 60)
    if p.returncode:
        raise RuntimeError(p.stderr.decode("utf-8", "replace")[:200] or f"curl exit {p.returncode}")
    return p.stdout.decode("utf-8", "replace")


def _ld_video(html):
    """The page's schema.org VideoObject (name, description, keywords, contentUrl, license), or {}."""
    for m in re.finditer(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            d = json.loads(m.group(1))
        except ValueError:
            continue
        for o in (d if isinstance(d, list) else [d]):
            if isinstance(o, dict) and o.get("@type") == "VideoObject":
                return o
    return {}


def _files(site, vid, html):
    """Every file of clip `vid` named on the page, with its size class: [{"url", "w", "h"}], biggest first."""
    html = html.replace("\\u002F", "/").replace("&amp;", "&")
    out = {}
    if site == "pexels":
        for u in re.findall(r"https://videos\.pexels\.com/video-files/%s/[^\"'\s\\?&]+?\.mp4" % vid, html):
            m = re.search(r"_(\d{3,4})_(\d{3,4})_\d+fps\.mp4$", u)
            out[u] = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    elif site == "pixabay":
        for u in re.findall(r"https://cdn\.pixabay\.com/video/\d{4}/\d\d/\d\d/%s(?:-\d+)?_(?:large|medium|small|tiny)\.mp4" % vid, html):
            q = re.search(r"_(large|medium|small|tiny)\.mp4$", u).group(1)
            out[u] = {"large": (1920, 1080), "medium": (1280, 720), "small": (960, 540), "tiny": (640, 360)}[q]
        for u in list(out):                       # the page names _large and _tiny: the other sizes sit beside them
            base = re.sub(r"_(large|medium|small|tiny)\.mp4$", "", u)
            for q, wh in (("medium", (1280, 720)), ("small", (960, 540))):
                out.setdefault(f"{base}_{q}.mp4", wh)
    elif site == "mixkit":
        for q, wh in (("2160", (3840, 2160)), ("1080", (1920, 1080)), ("720", (1280, 720)), ("360", (640, 360))):
            out[f"https://assets.mixkit.co/videos/{vid}/{vid}-{q}.mp4"] = wh
    return [{"url": u, "w": wh[0], "h": wh[1]} for u, wh in sorted(out.items(), key=lambda kv: -(kv[1][0] * kv[1][1]))]


def _head(url):
    """(ok, bytes) for a file on one of the three file servers."""
    if (urlparse(url).hostname or "").lower() not in FILE_HOSTS:
        return False, None
    p = _curl(["-I", url], 30)
    txt = p.stdout.decode("latin-1", "replace")
    codes = re.findall(r"^HTTP/[\d.]+ (\d+)", txt, re.M)
    lens = re.findall(r"^content-length:\s*(\d+)", txt, re.M | re.I)
    return (bool(codes) and codes[-1] == "200"), (int(lens[-1]) if lens else None)


def _pick(files, want="best"):
    """best: the smallest file whose short side is at least 1080 (else the biggest); preview: the smallest."""
    if not files:
        return None
    if want == "preview":
        return sorted(files, key=lambda f: f["w"] * f["h"] or 1e12)[0]
    ok = [f for f in files if min(f["w"], f["h"]) >= 1080]
    return sorted(ok, key=lambda f: f["w"] * f["h"])[0] if ok else files[0]


def _ai_flag(site, slug, ld, title):
    text = " ".join([unquote(slug or "").replace("-", " "), title or "", str(ld.get("name") or ""), str(ld.get("description") or ""),
                     str(ld.get("keywords") or "")])
    m = AI_WORDS.search(text) or (re.search(r"(^|-)ai(-|$)", slug or "", re.I) and re.search(r"generat", slug or "", re.I))
    return bool(m)


def search(site, query, reader=None):
    site = str(site or "").lower()
    if site not in SITES:
        return {"ok": False, "error": "site must be pexels, pixabay or mixkit"}
    q = re.sub(r"[^a-z0-9 ]+", " ", str(query or "").lower()).strip()
    if not q:
        return {"ok": False, "error": "say what to look for"}
    url = SITES[site]["search"].format(q=quote(q.replace(" ", "-") if site != "pexels" else q))
    try:
        html = read_page(url, reader)
    except Exception as e:
        return {"ok": False, "error": f"{e}"[:300]}
    h = html.replace("\\u002F", "/").replace("&amp;", "&")
    seen, out = set(), []
    base = "https://" + SITES[site]["page_host"]
    for m in re.finditer(r'href="((?:%s)?(/(?:video|videos|free-stock-video)/[a-z0-9\-%%]+-\d+/?))"' % re.escape(base), h, re.I):
        page = base + m.group(2)
        k, vid, slug = _clip_id(page)
        if k != site or vid in seen:
            continue
        seen.add(vid)
        if _ai_flag(site, slug, {}, ""):
            continue
        fl = _files(site, vid, h)
        prev = _pick([f for f in fl if site != "mixkit" or f["h"] == 360], "preview")
        out.append({"site": site, "id": vid, "page": page, "title": unquote(slug).replace("-", " "),
                    "preview": prev["url"] if prev and site != "mixkit" else (f"https://assets.mixkit.co/videos/{vid}/{vid}-360.mp4" if site == "mixkit" else None)})
        if len(out) >= 12:
            break
    return {"ok": True, "site": site, "query": q, "url": url, "clips": out,
            "note": "look before you use: /api/stock/look gives 3 stills; AI-labelled clips are left out"}


def clip(page, reader=None):
    site, vid, slug = _clip_id(page)
    if not site:
        return {"ok": False, "error": "not a Pexels, Pixabay or Mixkit clip page (e.g. https://www.pexels.com/video/<name>-<id>/)"}
    page = page.rstrip("/") + "/"
    try:
        html = read_page(page, reader)
    except Exception as e:
        return {"ok": False, "error": f"{e}"[:300]}
    ld = _ld_video(html)
    m = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
    title = m.group(1) if m else ""
    lic_ok = SITES[site]["license_mark"] in html.replace("\\u002F", "/")
    if site == "mixkit":
        lic_ok = lic_ok and '"isAccessibleForFree":true' in html.replace(" ", "")
    files = _files(site, vid, html)
    cu = str(ld.get("contentUrl") or "").replace("\\u002F", "/")
    if cu and (urlparse(cu).hostname or "").lower() in FILE_HOSTS and all(f["url"] != cu for f in files):
        files.insert(0, {"url": cu, "w": 0, "h": 0})
    ai = _ai_flag(site, slug, ld, title)
    return {"ok": True, "site": site, "id": vid, "page": page, "name": ld.get("name") or unquote(slug).replace("-", " "),
            "description": str(ld.get("description") or "")[:400], "ai": ai, "free_license": lic_ok,
            "license": SITES[site]["license"], "license_url": SITES[site]["license_url"], "files": files,
            "best": (_pick(files) or {}).get("url"), "preview": (_pick(files, "preview") or {}).get("url")}


def _job_dir(code):
    """The claimed job's folder, Desktop\\MANLY WORKS\\GDRIVE CLIPS\\<batch>_<code>, or None."""
    code = str(code or "").upper().strip()
    if not re.match(r"^(CR|C)-\d+$", code) or not os.path.isfile(os.path.join(CLAIMS, f"{code}.json")):
        return None
    hits = [d for d in _paths.job_dirs(code) if os.path.isdir(d)]      # month folders too (friends' bug report, 2026-12-01)
    return hits[0] if hits else None


def _probe(path):
    try:
        p = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_type,width,height:format=duration",
                            "-of", "json", path], capture_output=True, timeout=60, creationflags=NOWIN)
    except (OSError, subprocess.SubprocessError):        # ffprobe hung on it (or isn't there): not a video peeak. can use
        return None
    try:
        d = json.loads(p.stdout.decode("utf-8", "replace") or "{}")
    except ValueError:
        return None
    st = (d.get("streams") or [{}])[0]
    dur = float((d.get("format") or {}).get("duration") or 0)
    if st.get("codec_type") != "video" or dur < 0.5:
        return None
    return {"w": st.get("width"), "h": st.get("height"), "duration": round(dur, 2)}


def _fetch(url, target, timeout=900):
    """One file from the three file servers to target, checked: the server's size and a real video."""
    ok, size = _head(url)
    if not ok:
        return {"ok": False, "error": f"the file isn't there ({url})"}
    if size and size > MAX_BYTES:
        return {"ok": False, "error": f"too big ({size // 1048576} MB); pick a smaller file"}
    os.makedirs(os.path.dirname(target), exist_ok=True)
    part = target + ".part"
    try:
        p = _curl(["--fail", "--max-filesize", str(MAX_BYTES), "-o", part, url], timeout)
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:     # _curl's "took over N s": the half file goes
        p = types.SimpleNamespace(returncode=-1, stderr=str(e).encode("utf-8"))
    if p.returncode or not os.path.isfile(part):
        try:
            os.remove(part)
        except OSError:
            pass
        return {"ok": False, "error": (p.stderr.decode("utf-8", "replace") or f"curl exit {p.returncode}")[:200]}
    got = os.path.getsize(part)
    if size and got != size:
        os.remove(part)
        return {"ok": False, "error": f"the download stopped short ({got} of {size} bytes)"}
    info = _probe(part)
    if not info:
        os.remove(part)
        return {"ok": False, "error": "that file isn't a playable video"}
    os.replace(part, target)
    return {"ok": True, "path": target, "bytes": got, **info}


def _check(c):
    if not c.get("ok"):
        return c
    if c.get("ai"):
        return {"ok": False, "error": "that clip is labelled AI-generated: never use it (CO-AI-01)"}
    if not c.get("free_license"):
        return {"ok": False, "error": "the page doesn't show the site's free licence: skip this clip"}
    return None


def look(page, code, reader=None):
    """The small preview in <job>\\_edit\\stock\\_look\\ and three stills (10 %, 50 %, 90 %) to look at before choosing."""
    job = _job_dir(code)
    if not job:
        return {"ok": False, "error": "only for a job peeak.'s engine has claimed (PEEAK\\engine\\claims\\<code>.json)"}
    c = clip(page, reader)
    bad = _check(c)
    if bad:
        return bad
    url = c["preview"]
    folder = os.path.join(job, "_edit", "stock", "_look")
    name = f"{c['site']}_{c['id']}_preview.mp4"
    with _LOCK:
        r = _fetch(url, os.path.join(folder, name), 300)
    if not r.get("ok"):
        return r
    stills = []
    for i, frac in enumerate((0.1, 0.5, 0.9)):
        out = os.path.join(folder, f"{c['site']}_{c['id']}_{i + 1}.jpg")
        try:
            subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-ss", str(round(r["duration"] * frac, 2)), "-i", r["path"],
                            "-frames:v", "1", "-vf", "scale=480:-2", out], capture_output=True, timeout=60, creationflags=NOWIN)
        except (OSError, subprocess.SubprocessError):    # a still that hangs is left out
            continue
        if os.path.isfile(out):
            stills.append(out)
    return {"ok": True, "site": c["site"], "id": c["id"], "page": c["page"], "name": c["name"], "duration": r["duration"],
            "size": [r["w"], r["h"]], "stills": stills, "license": c["license"], "files": c["files"]}


def download(page, code, file=None, reader=None):
    """The clip itself in <job>\\_edit\\stock\\, logged with its site, page and licence. file: one of clip()'s files, else the best."""
    job = _job_dir(code)
    if not job:
        return {"ok": False, "error": "only for a job peeak.'s engine has claimed (PEEAK\\engine\\claims\\<code>.json)"}
    c = clip(page, reader)
    bad = _check(c)
    if bad:
        return bad
    urls = [f["url"] for f in c["files"]]
    url = file if file else c["best"]
    if not url or url not in urls:
        return {"ok": False, "error": "that file isn't one of this clip's files"}
    if (urlparse(url).hostname or "").lower() not in SITES[c["site"]]["file_hosts"]:
        return {"ok": False, "error": "files only from the clip's own site"}
    if not file and not _head(url)[0]:      # Mixkit and Pixabay don't list every size: the nearest one that's really there
        by = {f["url"]: f for f in c["files"]}
        want = by[url]["w"] * by[url]["h"]
        alts = sorted((u for u in urls if u != url), key=lambda u: (by[u]["w"] * by[u]["h"] < want, abs(by[u]["w"] * by[u]["h"] - want)))
        url = next((u for u in alts if _head(u)[0]), None)
        if not url:
            return {"ok": False, "error": "none of this clip's files can be fetched"}
    f = next(x for x in c["files"] if x["url"] == url)
    folder = os.path.join(job, "_edit", "stock")
    tag = f"{f['w']}x{f['h']}" if f["w"] else "file"
    target = os.path.join(folder, f"{c['site']}_{c['id']}_{tag}.mp4")
    if os.path.isfile(target) and _probe(target):
        r = {"ok": True, "path": target, "bytes": os.path.getsize(target), **_probe(target), "already": True}
    else:
        with _LOCK:
            r = _fetch(url, target)
    if not r.get("ok"):
        return r
    rec = {"site": c["site"], "id": c["id"], "page": c["page"], "file": url, "name": c["name"], "license": c["license"],
           "license_url": c["license_url"], "path": target, "size": [r.get("w"), r.get("h")], "duration": r.get("duration"),
           "bytes": r.get("bytes"), "at": time.strftime("%Y-%m-%d %H:%M:%S"), "code": str(code).upper()}
    try:
        json.dump(rec, open(os.path.splitext(target)[0] + ".json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        logp = os.path.join(folder, "stock_log.json")
        log = json.load(open(logp, encoding="utf-8")) if os.path.isfile(logp) else []
        log = [x for x in log if x.get("path") != target] + [rec]
        json.dump(log, open(logp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    except (OSError, ValueError):
        pass
    return {"ok": True, **rec,
            "decided": {"what": f"Downloaded free stock clip {c['site']} {c['id']} ({c['name']})",
                        "why": "no clip in the libraries fits this note", "from": f"{c['license']} · {c['page']}"}}
