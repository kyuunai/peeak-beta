r"""peeak.'s updates (user, 2026-11-21: "let it sync with github so that when an update comes, peeak. will notify the user and
will tell an update is available, and let peeak. auto update itself").

The beta installers are releases of the public repo <github account>/peeak-beta (asset peeak-<version>-beta-setup.exe; public since
2026-11-28, user: "just keep the main one private and the sharing one public"), so peeak. reads them with no GitHub sign-in.
A signed-in GitHub CLI (gh) is only the fallback (a private repo). No token is ever typed into or kept by peeak.

- check(): GitHub's releases list for the repo, at most every 6 h (or on Check now). A newer version is "available".
- download(): the installer into %LOCALAPPDATA%\peeak\updates, checked against the asset's size and sha256.
- install(): only in an installed copy (<kit>\PEEAK\app\peeak.exe, frozen): runs the installer silently over the same kit
  folder with /RELAUNCH=1 (it closes peeak., installs, and opens it again) and quits peeak. Notes, previews and settings stay.
- Auto-update (on unless switched off): a new version downloads by itself and installs the next time peeak. starts, or at
  once with "Restart and update". A version whose install didn't take is not tried again by itself.
- The source copy (Desktop\BETA-01\PEEAK run with Python, the publisher's) never installs anything: it only shows the state.
State: %APPDATA%\peeak\update.json. Tests: PEEAK_UPDATE_TEST_DIR = a folder with release.json (the API's shape, each asset with
a "path") stands in for GitHub.
"""
import hashlib, json, os, re, shutil, subprocess, sys, threading, time, urllib.request

REPO = "kyuunai/peeak-beta"   # shared copy: keep (the updater looks here: the public repo of the kit's releases)
API = "https://api.github.com"
UA = {"User-Agent": "peeak-updater", "Accept": "application/vnd.github+json"}   # GitHub turns away requests with no User-Agent
ASSET_RE = re.compile(r"^peeak-(\d+(?:\.\d+)+)-beta-setup\.exe$", re.I)
OWNER = REPO.split("/")[0].lower()   # only releases (and installers) the repo's owner made are ever installed
CHECK_EVERY_S = 6 * 3600
CONF_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak")
STATE_FILE = os.path.join(CONF_DIR, "update.json")
DL_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or CONF_DIR, "peeak", "updates")
NOWIN = 0x08000000
TEST_DIR = os.environ.get("PEEAK_UPDATE_TEST_DIR")
_DL = globals().get("_DL") or threading.Lock()   # one download at a time (the Download button and the update loop shared one .part)


def vt(s):
    return tuple(int(x) for x in re.findall(r"\d+", str(s or "0"))[:4]) or (0,)


def now_s():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def load():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save(st):
    """The whole state, as given (one writer's own copy). This module changes the file through _change() instead."""
    import peeak_store
    with peeak_store.locked(STATE_FILE):
        peeak_store.save(STATE_FILE, st)
    return st


def _change(**kw):
    """update.json read again just before the save, under its lock (peeak_store.edit), with kw set (a value None: that key
    goes). A download or a check takes minutes; saving the copy loaded before it put back what changed meanwhile (Auto-update
    switched off came back on)."""
    import peeak_store
    with peeak_store.edit(STATE_FILE, {}) as st:
        for k, v in kw.items():
            if v is None:
                st.pop(k, None)
            else:
                st[k] = v
    return st


def current(home):
    try:
        with open(os.path.join(home, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return "0"


def test_copy():
    """A test / scratch copy (peeak_profile.py): it never updates itself. The real release's installer carries the real AppId,
    so running it over a test copy would move the real install's uninstall entry and shortcuts onto the test folder."""
    return bool(os.environ.get("PEEAK_PROFILE", "").strip())


def installed_copy(home):
    """True in an installed copy of the real peeak.: frozen, running <home>\\app\\peeak.exe, not a test profile."""
    exe = os.path.join(home, "app", "peeak.exe")
    return bool(getattr(sys, "frozen", False)) and os.path.isfile(exe) and not test_copy() and \
        os.path.normcase(os.path.abspath(sys.executable)) == os.path.normcase(os.path.abspath(exe))


def find_gh():
    w = shutil.which("gh")
    if w:
        return w
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        if base:
            p = os.path.join(base, "GitHub CLI", "gh.exe")
            if os.path.isfile(p):
                return p
    return None


def gh(args, timeout=60):
    g = find_gh()
    env = dict(os.environ, GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1", NO_COLOR="1")
    r = subprocess.run([g] + args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                       creationflags=NOWIN, env=env)
    return r.returncode, r.stdout, r.stderr


def _owners(rels):
    """The highest-version published release the repo's owner made whose installer the owner uploaded, or None (user
    2026-11-28: friends can't change peeak.'s code: a collaborator can push, publish a release, mark it Latest or swap a
    release's installer, and peeak. never takes any of those). By version, not list order: GitHub lists releases by name,
    so 1.0.9 comes before 1.0.16."""
    best = None
    for r in rels if isinstance(rels, list) else [rels]:
        if not isinstance(r, dict) or r.get("draft") or r.get("prerelease") or str((r.get("author") or {}).get("login") or "").lower() != OWNER:
            continue
        mine = [a for a in r.get("assets") or [] if ASSET_RE.match(a.get("name") or "")
                and str((a.get("uploader") or {}).get("login") or "").lower() == OWNER]
        if mine and (best is None or vt(ASSET_RE.match(mine[0]["name"]).group(1)) > vt(ASSET_RE.match(best["assets"][0]["name"]).group(1))):
            best = dict(r, assets=mine)
    return best


def _public_releases():
    """The repo's releases with no sign-in (a public repo; GitHub allows 60 such reads an hour per PC, peeak. makes one at
    most every 6 h), or None when GitHub can't be reached or doesn't show them (a private repo)."""
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{API}/repos/{REPO}/releases?per_page=100", headers=UA), timeout=30) as r:
            rels = json.loads(r.read().decode("utf-8"))
        return rels if isinstance(rels, list) else None
    except Exception:
        return None


def _fetch(url, dest):
    """A public release's file, straight from GitHub (it sends the download on to its file store)."""
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]}), timeout=120) as r, \
            open(dest + ".part", "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    os.replace(dest + ".part", dest)


def _release():
    """(release dict, None) or (None, (state, message))."""
    if TEST_DIR:
        try:
            with open(os.path.join(TEST_DIR, "release.json"), encoding="utf-8") as f:
                return _owners(json.load(f)), None
        except Exception as e:
            return None, ("error", f"test release: {e}")
    rels = _public_releases()
    if rels is not None:
        return _owners(rels), None
    if not find_gh() or gh(["auth", "status", "--hostname", "github.com"], 30)[0] != 0:
        return None, ("error", "couldn't read the kit's releases from GitHub: check the internet connection, then Check now")
    code, out, err = gh(["api", f"repos/{REPO}/releases?per_page=100"])
    if code != 0:
        if "Not Found" in (out + err) or "404" in (out + err):
            c2, who, _ = gh(["api", "user", "--jq", ".login"], 30)
            return None, ("no_access", f"the GitHub account {who.strip() or '(unknown)'} can't see the kit's repo: ask kyu for an invite")
        return None, ("error", (err or out).strip()[:300] or f"gh exited {code}")
    try:
        return _owners(json.loads(out)), None
    except ValueError:
        return None, ("error", "GitHub's answer wasn't readable")


def check(home, force=False):
    st = load()
    if not force and time.time() - float(st.get("checked_at") or 0) < CHECK_EVERY_S and st.get("state") in ("current", "available", "ready"):
        return status(home, st)                       # sign-in and errors are looked at again each round (every 30 min)
    checked = {"checked_at": time.time(), "checked": now_s()}
    rel, bad = _release()
    if bad or not rel:
        return status(home, _change(**checked, state=bad[0] if bad else "error",
                                    message=bad[1] if bad else "no release from the kit's owner has a peeak installer"))
    asset = next((a for a in rel.get("assets") or [] if ASSET_RE.match(a.get("name") or "")), None)
    if not asset:
        return status(home, _change(**checked, state="error", message=f"the latest release ({rel.get('tag_name')}) has no peeak installer"))
    ver = ASSET_RE.match(asset["name"]).group(1)
    latest = {"version": ver, "tag": rel.get("tag_name"), "title": rel.get("name"), "url": rel.get("html_url"),
              "published": rel.get("published_at"), "notes": (rel.get("body") or "")[:6000],
              "asset": {k: asset.get(k) for k in ("name", "size", "digest", "path", "browser_download_url")}}
    newer = vt(ver) > vt(current(home))
    import peeak_store
    with peeak_store.edit(STATE_FILE, {}) as st:          # read again now: the release read took a while
        st.update(checked, latest=latest)
        rd = st.get("ready") or {}
        st["state"] = ("ready" if rd.get("version") == ver and os.path.isfile(rd.get("path") or "") else "available") if newer else "current"
        if not newer:
            st.pop("ready", None)
        st["message"] = ""
    return status(home, st)


def _sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def download(home):
    """The newer installer into DL_DIR, checked. One at a time: a second ask while one runs (the Download button and the
    update loop) gets the state with "already downloading" and starts nothing."""
    if not _DL.acquire(blocking=False):
        return status(home, dict(load(), state="downloading", message="already downloading the update"))
    try:
        return _download(home)
    finally:
        _DL.release()


def _download(home):
    st = load()
    lt = st.get("latest") or {}
    a = lt.get("asset") or {}
    if not a.get("name") or vt(lt.get("version")) <= vt(current(home)):
        return status(home, st)
    os.makedirs(DL_DIR, exist_ok=True)
    dest = os.path.join(DL_DIR, a["name"])
    if not (os.path.isfile(dest) and os.path.getsize(dest) == a.get("size")):
        _change(state="downloading", message=f"downloading {a['name']}")
        try:
            if TEST_DIR or a.get("path"):
                shutil.copyfile(a["path"], dest)
            else:
                try:                                      # the public repo: no sign-in
                    _fetch(a["browser_download_url"], dest)
                except Exception:                         # a private repo: the signed-in GitHub CLI
                    if not find_gh():
                        raise
                    code, out, err = gh(["release", "download", lt["tag"], "-R", REPO, "-p", a["name"], "-D", DL_DIR, "--clobber"], 1800)
                    if code != 0:
                        raise RuntimeError((err or out).strip()[:300] or f"gh exited {code}")
        except Exception as e:
            return status(home, _change(state="error", message=f"the download failed: {e}"))
    dg = str(a.get("digest") or "")        # no checksum from GitHub: never installed silently on its size alone
    try:
        bad = ("the download is incomplete (its size is wrong): it will be tried again" if a.get("size") and os.path.getsize(dest) != a["size"]
               else "GitHub gave no checksum for this update: not installed (install it by hand)" if not dg.startswith("sha256:")
               else "the download doesn't match GitHub's checksum: not installed" if _sha256(dest) != dg[7:] else None)
    except OSError as e:                    # an antivirus holds the file or took it (friends' bug report, 2026-12-01: stuck on "downloading")
        bad = f"the download couldn't be checked ({e.__class__.__name__}): it will be tried again"
    if bad:
        _drop(dest)
        return status(home, _change(state="error", message=bad))
    return status(home, _change(state="ready", message="", ready={"version": lt["version"], "path": dest, "at": now_s()}))


def _drop(p):
    """A bad download goes; one an antivirus still holds is left for a later try (the error is saved either way)."""
    try:
        os.remove(p)
    except OSError:
        pass


def install(home, quit_cb=None):
    """Run the downloaded installer silently over this kit and quit peeak.; the installer opens it again."""
    st = load()
    rd = st.get("ready") or {}
    if test_copy():
        return {"ok": False, "error": "a test copy never updates itself (it would take over the real install): build a new scratch installer"}
    if not installed_copy(home):
        return {"ok": False, "error": "this copy runs from source: only installed copies update themselves"}
    if not rd.get("path") or not os.path.isfile(rd["path"]) or vt(rd.get("version")) <= vt(current(home)):
        return {"ok": False, "error": "no newer update is downloaded"}
    kit = os.path.dirname(os.path.abspath(home))
    logf = os.path.join(DL_DIR, f"install_{rd['version']}.log")
    _change(attempt={"version": rd["version"], "from": current(home), "at": time.time(), "log": logf}, state="installing")
    subprocess.Popen([rd["path"], "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/DIR={kit}", "/RELAUNCH=1", f"/LOG={logf}"],
                     close_fds=True, creationflags=0x00000008 | 0x00000200)          # detached, its own process group
    if quit_cb:
        quit_cb()
    return {"ok": True, "version": rd["version"]}


def after_start(home):
    """At start: did the last install take? Returns ("updated", version), ("failed", version, log) or None."""
    st = load()
    at = st.get("attempt")
    if not at:
        return None
    if vt(current(home)) >= vt(at.get("version")):
        _change(attempt=None, ready=None, state="current", message="", updated={"version": at["version"], "from": at.get("from"), "at": now_s()})
        return ("updated", at["version"])
    import peeak_store
    with peeak_store.edit(STATE_FILE, {}) as st:
        st.pop("attempt", None)
        st.setdefault("failed", {})[at["version"]] = now_s()
        st.update(state="error", message=f"the update to {at['version']} didn't install (log: {at.get('log')})")
    return ("failed", at["version"], at.get("log"))


def install_at_start(home):
    """An installed copy, auto-update on, a newer update downloaded and not failed before: install it now (before the window)."""
    st = load()
    at = st.get("attempt") or {}
    if at.get("version") and vt(current(home)) < vt(at["version"]):
        return None                        # the last start ran its installer and it didn't take: never again at every start
                                           # (after_start, in the server's update loop, records it as failed and says so)
    rd = st.get("ready") or {}
    if st.get("auto", True) and installed_copy(home) and rd.get("version") and vt(rd["version"]) > vt(current(home)) \
            and rd["version"] not in (st.get("failed") or {}) and os.path.isfile(rd.get("path") or ""):
        return install(home)
    return None


def set_auto(on):
    return _change(auto=bool(on))


def status(home, st=None):
    st = dict(st if st is not None else load())
    st.update(current=current(home), installed=installed_copy(home), repo=REPO, gh=bool(find_gh()) or bool(TEST_DIR),
              auto=st.get("auto", True))
    lt = st.get("latest") or {}
    st["available"] = bool(lt.get("version")) and vt(lt["version"]) > vt(st["current"])
    return st


def open_console(cmd):
    """A visible console for the user's own steps (installing GitHub CLI, signing in): they answer GitHub there."""
    subprocess.Popen(["powershell.exe", "-NoExit", "-NoProfile", "-Command", cmd], creationflags=0x00000010)


def get_gh():
    open_console("winget install --id GitHub.cli -e --accept-package-agreements --accept-source-agreements; "
                 "Write-Host ''; Write-Host 'Done: close this window, then press Sign in to GitHub in peeak.' -ForegroundColor Green")
    return {"ok": True}


def sign_in():
    g = find_gh()
    if not g:
        return {"ok": False, "error": "GitHub CLI isn't installed yet"}
    open_console(f"& '{g}' auth login --hostname github.com --web --git-protocol https; "
                 "Write-Host ''; Write-Host 'Done: close this window, then press Check now in peeak.' -ForegroundColor Green")
    return {"ok": True}
