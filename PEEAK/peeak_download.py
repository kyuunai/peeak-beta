r"""peeak.'s download service (Phase 2, PEEAK\ENGINE_PLAN.md: no Claude tab, so no Claude in Chrome either).

Big Google Drive files (over 10 MB, which the Drive connector refuses) come down the way BETA 0.05 PR-INTAKE-03 step 3
does it: the drive.usercontent download link opened in the user's own signed-in browser saves the file to Downloads
with no clicks. peeak. opens that link in the default browser, watches Downloads for the file at its expected size,
and moves it where the job needs it. A headless build asks for it with POST /api/download and waits for the answer.

Safety (it opens URLs in the user's signed-in browser, so it is the last line of defence; PR-ENGINE-02 step 1):
- only a Drive file id (letters, digits, - and _, 20 or more);
- the destination must sit inside a job's own work folder, <work root>\<batch>_<code> (peeak_paths.work_root(): on this PC
  Desktop\MANLY WORKS\GDRIVE CLIPS; a friend's work_dir can hold the jobs one month folder down);
- and that job must be claimed by peeak.'s engine (PEEAK\engine\claims\<code>.json): only a build peeak. started asks.
Nothing else is opened, read or moved.
"""
import glob, os, re, shutil, threading, time, webbrowser

HOME = os.path.expanduser("~")
DOWNLOADS = os.path.join(HOME, "Downloads")
import peeak_paths as _paths
WORK = _paths.work_root()
CLAIMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine", "claims")
_LOCK = globals().get("_LOCK") or threading.Lock()
ACTIVE = globals().get("ACTIVE") or {}                       # file_id -> {"name", "started", "state"}
_ONE = globals().get("_ONE") or {}                           # file_id -> its lock: one download of a file at a time
_DONE = globals().get("_DONE") or {}                         # file_id -> (when, the result) of its last download that worked


JOBS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs.json")


def _board_job(code, batch):
    """Is <batch>_<code> a real job on the Notion boards (peeak.'s job list)? A tab's own "next job" build isn't claimed by
    peeak.'s engine, but its job is on the boards (2026-11-25, the BETA-01 tab: its builds download into
    GDRIVE CLIPS\\<batch>_<code>\\raw)."""
    try:
        import json
        with open(JOBS_FILE, encoding="utf-8-sig") as f:
            jobs = (json.load(f) or {}).get("jobs") or []
    except (OSError, ValueError):
        return False
    b = re.sub(r"\s+", "", batch).lower()
    return any(str(j.get("code") or "").upper() == code and re.sub(r"\s+", "", str(j.get("title") or "")).lower().startswith(b + "_")
               for j in jobs)


def _allowed(dest, extra=None):
    """dest inside <work root>\\<batch>_<code>\\... (or <work root>\\<month folder>\\<batch>_<code>\\...), and <code> claimed (by
    peeak.'s engine or a tab) or a real job on the Notion boards for that batch. Returns the code or None."""
    d = os.path.normcase(os.path.abspath(dest))
    for root in dict.fromkeys((WORK, _paths.work_root())):     # the root now too: a changed work_dir needs no restart
        w = os.path.normcase(os.path.abspath(root))
        if not d.startswith(w + os.sep):
            continue
        # friends' bug report, 2026-12-01: work_dir with no GDRIVE CLIPS keeps its jobs in month folders (NOV WORK\<job>)
        m = next((m for m in (re.search(r"^(.*?)_((?:cr|c)-\d+)$", p, re.I) for p in d[len(w) + 1:].split(os.sep)[:2]) if m), None)
        if not m:
            continue
        code = m.group(2).upper()
        if os.path.isfile(os.path.join(CLAIMS, f"{code}.json")) or _board_job(code, m.group(1)):
            return code
    return None


def _candidates(name, t0, roots=None):
    """Files in Downloads (and the Downloads folder set in Setup) that are this download: the name, or Chrome's
    "name (1).ext" for a second copy, made after t0. Files only."""
    stem, ext = os.path.splitext(name)
    out = []
    for d in [DOWNLOADS] + [r for r in (roots or []) if r and os.path.isabs(r) and os.path.isdir(r)]:
        pats = [os.path.join(d, glob.escape(name)), os.path.join(d, glob.escape(stem) + " (*)" + glob.escape(ext))]
        for f in [f for p in pats for f in glob.glob(p) if os.path.isfile(f)]:
            try:
                if os.path.getmtime(f) >= t0 - 2 or os.path.getctime(f) >= t0 - 2:
                    out.append(f)
            except OSError:
                pass
    return sorted(out, key=os.path.getmtime)


CHROME = [os.path.join(os.environ.get(v, ""), "Google", "Chrome", "Application", "chrome.exe")
          for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]


def _open(url, profile=None):
    """Open the download in Chrome's profile that holds the Google account the job files are shared with (setting
    chrome_profile, default "Default"): the default browser opens the profile used LAST, which can be another Google
    account, and then Drive asks to sign in (2026-11-25, the user: "auto download ... without having to ask")."""
    exe = next((c for c in CHROME if os.path.isfile(c)), None)
    if exe and profile:
        import subprocess
        subprocess.Popen([exe, f"--profile-directory={profile}", url], creationflags=0x08000000)
    else:
        webbrowser.open(url)


def _curl(args, timeout):
    import subprocess
    return subprocess.run(["curl.exe", "-sS", "-L", "--max-redirs", "5", "--proto", "=https", "--proto-redir", "=https",
                           "--max-time", str(int(timeout))] + args, capture_output=True, timeout=timeout + 30, creationflags=0x08000000)


DROPPED = {18, 28, 52, 55, 56, 92}   # curl: partial file, timed out, empty reply, send/receive failed, HTTP/2 stream error
RESUMES = 5
AT_ONCE = 3                          # roadmap 1.3: files fetched side by side by download_many()


def _direct(file_id, target, size=None, timeout=1800):
    """A Drive file shared "anyone with the link" (the job footage is), fetched straight into the job folder: no browser, no
    tab, no click (the user, 2026-11-25: "auto download the gdrive files ... without having to ask"). A big file first gets
    Google's "can't scan this file for viruses" page; its form carries a one-time uuid, which is sent back the way the
    page's own "Download anyway" button does. Returns (path, None) or (None, why) so the browser route can take over."""
    import html as _html
    from urllib.parse import urlencode
    part = target + ".part"
    url = f"https://drive.usercontent.google.com/download?id={file_id}&export=download"
    end = time.time() + timeout                        # timeout is for the whole fetch, all its tries and resumes together

    def left():
        s = end - time.time()
        if s < 1:
            raise TimeoutError(f"the download took over {int(timeout) // 60} min")
        return s
    try:
        for _ in range(2):
            r = _curl(["-o", part, "-D", "-", url], left())
            for _try in range(RESUMES):                # roadmap 1.3 (2026-11-26): a dropped connection carries on from the bytes
                if r.returncode not in DROPPED or not os.path.isfile(part):      # it has, never from zero
                    break
                r = _curl(["-C", "-", "-o", part, url], left())
            if r.returncode != 0:
                return None, f"curl {r.returncode}: {r.stderr.decode('utf-8', 'replace')[:120]}"
            head = r.stdout.decode("utf-8", "replace").lower()
            if "content-type: text/html" not in head:
                break                                  # the file itself
            page = open(part, encoding="utf-8", errors="replace").read()
            form = re.search(r'<form[^>]+action="([^"]+)"[^>]*>(.*?)</form>', page, re.S | re.I)
            if not form:                               # a sign-in or "you need access" page: not shared by link
                return None, "the file isn't shared with a link (it needs a sign-in)"
            fields = dict(re.findall(r'<input[^>]+name="([^"]+)"[^>]+value="([^"]*)"', form.group(2)))
            url = _html.unescape(form.group(1)) + "?" + urlencode(fields)
        else:
            return None, "Google kept answering with a page instead of the file"
        got = os.path.getsize(part)
        if size is not None and got != int(size):
            return None, f"the download is {got} bytes, not {size}"
        if got < 1024:
            return None, "the download is empty"
        os.replace(part, target)
        return target, None
    except Exception as e:
        return None, f"{e.__class__.__name__}: {e}"[:200]
    finally:
        if os.path.exists(part):
            try:
                os.remove(part)
            except OSError:
                pass


def download(file_id, name, size=None, dest=None, timeout=1800, extra_roots=None, profile="Default"):
    """Open the Drive download in the browser, wait for it in Downloads, move it to dest (a folder or a full path).
    Returns {"ok", "path", "secs"} or {"ok": False, "error"}.
    One download of a file at a time (2026-12-04): a second ask for a file already on its way (a retry, the same file twice in
    one list) opened a second browser tab and a second copy in Downloads; it now waits for the first and gets its result."""
    with _LOCK:
        one = _ONE.setdefault(str(file_id), threading.Lock())
    with one:
        prev = _DONE.get(str(file_id))
        if prev and time.time() - prev[0] < 600 and os.path.isfile(prev[1].get("path") or "") and (
                not dest or os.path.normcase(os.path.dirname(prev[1]["path"])) == os.path.normcase(
                    os.path.dirname(dest) if os.path.splitext(dest)[1] else dest)):
            return dict(prev[1], secs=0, via="already there")
        res = _download(file_id, name, size, dest, timeout, extra_roots, profile)
        if res.get("ok"):
            _DONE[str(file_id)] = (time.time(), res)
        return res


def _download(file_id, name, size=None, dest=None, timeout=1800, extra_roots=None, profile="Default"):
    if not re.match(r"^[A-Za-z0-9_\-]{20,}$", str(file_id or "")):
        return {"ok": False, "error": "that isn't a Google Drive file id"}
    name = os.path.basename(str(name or "")).strip()
    if not name or name in (".", "..") or ":" in name or name.startswith("."):
        return {"ok": False, "error": "the file's name is needed (it's how peeak. finds it in Downloads)"}
    if not dest or not _allowed(dest if not os.path.splitext(dest)[1] else os.path.dirname(dest)):
        return {"ok": False, "error": f"the destination must be inside a job's folder ({_paths.work_root()}\\<batch>_<code>) of a job on the Notion boards or a claimed one"}
    try:
        size = int(size) if size not in (None, "") else None
    except (TypeError, ValueError):
        size = None
    t0 = time.time()
    ACTIVE[file_id] = {"name": name, "started": t0, "state": "direct"}
    target = dest if os.path.splitext(dest)[1] else os.path.join(dest, name)
    if _allowed(os.path.dirname(target)):
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if os.path.isfile(target) and size is not None and os.path.getsize(target) == size:
            ACTIVE.pop(file_id, None)
            return {"ok": True, "path": target, "secs": 0, "size": size, "via": "already there"}
        path, why = _direct(file_id, target, size, timeout)     # first: straight from Drive, no browser at all
        if path:
            ACTIVE.pop(file_id, None)
            return {"ok": True, "path": path, "secs": round(time.time() - t0, 1), "size": os.path.getsize(path), "via": "direct"}
        ACTIVE[file_id]["direct_error"] = why                    # not shared by link: the signed-in browser instead
    ACTIVE[file_id]["state"] = "opening"
    try:
        with _LOCK:              # one browser open at a time keeps the "which file is this" simple
            # confirm=t: a big video skips Google's "can't scan this file for viruses - download anyway?" page
            _open(f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t", profile)
            time.sleep(2)
        ACTIVE[file_id]["state"] = "downloading"
        last, steady, got = -1, 0, None
        while time.time() - t0 < timeout:
            time.sleep(2)
            for f in _candidates(name, t0, extra_roots):
                if f.endswith(".crdownload"):
                    continue
                try:
                    s = os.path.getsize(f)
                except OSError:
                    continue
                if size is not None and s == size:
                    got = f
                    break
                if size is None:
                    steady = steady + 1 if s == last and s > 0 else 0
                    last = s
                    if steady >= 3:
                        got = f
                        break
            if got:
                break
        if not got:
            return {"ok": False, "error": f"{name} didn't arrive in Downloads in {timeout // 60} min (a \"Verify it's you\" page in the browser? sign in there, then try again)"}
        out = got
        if dest:
            target = dest if os.path.splitext(dest)[1] else os.path.join(dest, name)
            if not _allowed(os.path.dirname(target)):          # checked again on the final path, right before the move
                return {"ok": False, "error": "the destination must be inside a job's folder of a job on the boards or a claimed one"}
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if os.path.exists(target) and size is not None and os.path.getsize(target) == size:
                os.remove(got)      # it was already there, the same size: keep the one in place
                out = target
            else:
                out = shutil.move(got, target)
        return {"ok": True, "path": out, "secs": round(time.time() - t0, 1), "size": os.path.getsize(out)}
    except Exception as e:
        return {"ok": False, "error": f"{e.__class__.__name__}: {e}"[:300]}
    finally:
        ACTIVE.pop(file_id, None)


def download_many(files, timeout=1800, extra_roots=None, profile="Default", at_once=AT_ONCE):
    """Roadmap 1.3 (2026-11-26): a job's files, AT_ONCE side by side (one at a time took a 10-take job past 10 minutes).
    files = [{"file_id", "name", "size", "dest"}]. Returns {"ok": every file came, "results": [download() per file, in order]}."""
    from concurrent.futures import ThreadPoolExecutor
    files = [f for f in (files or []) if isinstance(f, dict)][:200]
    with ThreadPoolExecutor(max(1, min(int(at_once or 1), 6))) as ex:
        res = list(ex.map(lambda f: dict(download(f.get("file_id"), f.get("name"), f.get("size"), f.get("dest"), timeout,
                                                  extra_roots, profile), name=f.get("name")), files))
    return {"ok": bool(res) and all(r.get("ok") for r in res), "results": res}
