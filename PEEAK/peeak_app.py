r"""peeak. desktop app (1.0.1, 2026-11-20; the user: "so that we can start building it into an actual software").

A thin shell around the review player: a real window (pywebview, Edge WebView2), the server inside the app, a tray icon.
The player itself is not in the shell: web\index.html, review_server.py, review_render.py and BETA-01\tools load from
the peeak. folder on disk every start, so most updates need no rebuild (restart the app, or "Player updated · reload").

What it does at start
1. One instance: a second launch brings the open window forward (POST /api/app/focus) and quits.
2. The port: settings "port" (8765). An old peeak. server already there (the old desktop shortcut's pythonw) is stopped
   and replaced; anything else on that port: a free port is picked. The port goes in PEEAK\port.json
   {port, pid, version, started, url} for Claude's tools (auto-fix, "Open peeak.") and is removed when the app quits.
3. The server: review_server.py imported from disk and run on a thread (serve()), so it stops with the app. If it can't
   be imported here (a module the exe doesn't carry), it runs as a child process with the real Python instead, tied
   to the app by a Windows job object so it can't outlive it either.
4. The window: title "peeak.", the taskbar icon, its last size and place (and maximised or not).
5. The tray icon: Open, the auto-fix status, Palette, Restart server, Open the data folder, Quit (Quit stops the server).

Settings (window, palette, close to tray, port, the peeak. folder) live in %APPDATA%\peeak\settings.json; the notes,
previews, auto-fix and debug files stay in the peeak. folder (Desktop\BETA-01\PEEAK) where Claude's tools read them.

usage: peeak.exe [--debug] [--devtools] [--check]        (or: .venv\Scripts\pythonw.exe peeak_app.py ...)
  --debug     open with the player's debug mode on;  --devtools  the WebView2 developer tools;  --check  print, open nothing
"""
import ctypes, hashlib, importlib, json, os, shutil, socket, stat, subprocess, sys, threading, time, traceback, urllib.request, zipfile
from ctypes import wintypes

FROZEN = getattr(sys, "frozen", False)
SHELL_DIR = os.path.dirname(sys.executable if FROZEN else os.path.abspath(__file__))
# which peeak. this is (peeak_profile.py): the real one, or a test / scratch copy with its own AppData, user folder, name and
# port. Applied before anything reads %APPDATA% or ~, here and in every module and process started from here.
import peeak_profile as PROF
try:
    PROFILE = PROF.apply(PROF.resolve(SHELL_DIR if FROZEN else None))
    _PROFILE_ERR = None
except Exception as _e:                               # never fall back to the real data on a broken marker
    PROFILE, _PROFILE_ERR = None, str(_e)
APP_ID = PROF.app_id()
TITLE = PROF.title()
CONF_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak")
CONF_FILE = os.path.join(CONF_DIR, "settings.json")
ARGS = sys.argv[1:]
PAL_BG = {"default": "#0f1115", "mono": "#0e0e0e", "light": "#eef0f4", "contrast": "#000000", "charcoal": "#121212",
          "pastel": "#f4f1f9", "violet": "#09080d", "lofi": "#26222f", "teal": "#0a1315", "sunset": "#181110", "paper": "#f3f0e9"}
PALETTES = [("default", "Default dark"), ("mono", "Monochrome"), ("light", "Light"), ("contrast", "High contrast"),
            ("charcoal", "Charcoal"), ("pastel", "Pastel"), ("violet", "Black & violet"), ("lofi", "Lofi"),
            ("teal", "Midnight teal"), ("sunset", "Sunset"), ("paper", "Paper"), ("custom", "Custom")]
user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32


# ---------- settings and small files ----------
def jload(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def jsave(p, obj):
    """Through a .tmp file; the swap is tried again for 2 s (Windows refuses it while another process reads the file). A save
    that fails takes its .tmp away with it."""
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.{os.getpid()}.{os.urandom(4).hex()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
        for i in range(40):
            try:
                return os.replace(tmp, p)
            except PermissionError:
                if i == 39:
                    raise
                time.sleep(0.05)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


CONF = jload(CONF_FILE, {}) or {}
CONF_LOCK = threading.Lock()


def save_conf():
    with CONF_LOCK:
        try:
            jsave(CONF_FILE, CONF)
        except Exception:
            log("settings not saved: " + traceback.format_exc(limit=1))


def find_home():
    """The peeak. folder (review_server.py, web\\, previews\\): env PEEAK_HOME, the settings, the script's own folder,
    else Desktop\\BETA-01\\PEEAK."""
    # installed by the beta installer (2026-11-21), peeak.exe sits in <kit>\PEEAK\app\, so its folder's parent is home
    # the copy that was started is the copy that runs: an installed peeak.exe its own kit, a source run its own folder. The
    # settings' "home" only when neither has review_server.py (2026-12-04: a source copy started elsewhere served the
    # folder another copy had saved in the shared settings)
    for c in (os.environ.get("PEEAK_HOME"), os.path.dirname(SHELL_DIR) if FROZEN else SHELL_DIR, CONF.get("home"),
              os.path.join(os.path.expanduser("~"), "Desktop", "BETA-01", "PEEAK")):
        if c and os.path.isfile(os.path.join(c, "review_server.py")):
            return os.path.abspath(c)
    return None


HOME = find_home()
LOG_FILE = os.path.join(HOME or CONF_DIR, "app.log")
_SWAP = threading.Lock()                              # one server reload at a time


def _rotated(path, limit=2 << 20):
    """The path, with an old copy moved aside first when it's over the limit (a file held open can't rotate later)."""
    try:
        if os.path.exists(path) and os.path.getsize(path) > limit:
            os.replace(path, path + ".old")
    except OSError:
        pass
    return path


def log(msg):
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > (2 << 20):
            os.replace(LOG_FILE, LOG_FILE + ".old")
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{os.getpid()}] {msg}\n")
    except Exception:
        pass
    if "--check" in ARGS:
        print(msg)


def repair_shipped():
    """Installed copies only (user 2026-11-28: "make sure that my friends cannot change any lines of code for peeak."): at
    every start, peeak.'s shipped code (the installer's _shipped.json fingerprints, beside peeak.exe) is compared with the kit
    on disk, and every file that was changed or removed is put back from _shipped.zip. Returns the files put back.
    shortcut: someone who also rewrites _shipped.json and _shipped.zip gets past it; signing them would close that."""
    man, zp = os.path.join(SHELL_DIR, "_shipped.json"), os.path.join(SHELL_DIR, "_shipped.zip")
    if not (FROZEN and HOME and os.path.isfile(man) and os.path.isfile(zp)):
        return []
    kit, back = os.path.dirname(HOME), []
    with zipfile.ZipFile(zp) as z:
        for rel, sha in (jload(man, {}) or {}).items():
            p = os.path.join(kit, *rel.split("/"))
            try:
                with open(p, "rb") as f:
                    if hashlib.sha256(f.read()).hexdigest() == sha:
                        continue
            except OSError:
                pass                                   # removed: put back too
            try:
                os.makedirs(os.path.dirname(p), exist_ok=True)
                if os.path.exists(p):
                    os.chmod(p, stat.S_IREAD | stat.S_IWRITE)   # a read-only flag doesn't keep a changed file
                with z.open(rel) as src, open(p + ".peeak-new", "wb") as dst:
                    shutil.copyfileobj(src, dst)
                os.replace(p + ".peeak-new", p)
                back.append(rel)
            except Exception as e:
                log(f"self-repair couldn't put back {rel}: {e}")
    return back


REAL_APPID_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{6E2C1F8A-5B7D-4C1E-9A3B-7D0F2E4C8B11}_is1"


def uninstall_entry_problem():
    """The installed real peeak.: is its uninstall entry (Apps ▸ Installed apps) there and about this kit? None when it is;
    else what's wrong. 2026-12-04: the entry of the installed copy on the Desktop was gone although its own installer log
    says it wrote it at 17:18:08; nothing in peeak., the tools or the kit's scripts deletes registry keys, so peeak. now looks
    at every start and says so, with the time, instead of it going unnoticed. Test profiles have their own entry."""
    if not (FROZEN and HOME and not PROFILE):
        return None
    import winreg
    kit = os.path.normcase(os.path.abspath(os.path.dirname(HOME)))
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REAL_APPID_KEY) as k:
            loc = winreg.QueryValueEx(k, "Inno Setup: App Path")[0]
    except FileNotFoundError:
        return "its uninstall entry is missing (Windows' Installed apps can't remove it; running the installer again puts it back)"
    except OSError as e:
        return f"its uninstall entry can't be read ({e})"
    if os.path.normcase(os.path.abspath(loc)) != kit:
        return f"its uninstall entry belongs to another copy ({loc}), not this one ({os.path.dirname(HOME)})"
    return None


def version():
    try:
        with open(os.path.join(HOME, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return "?"


def box(msg, error=True):
    user32.MessageBoxW(None, msg, TITLE, 0x10 if error else 0x40)


def browse_folder(title):
    """Windows' own folder picker, before the window exists (the first run on a PC where peeak.'s folder is elsewhere)."""
    class BROWSEINFO(ctypes.Structure):
        _fields_ = [("hwndOwner", wintypes.HWND), ("pidlRoot", ctypes.c_void_p), ("pszDisplayName", wintypes.LPWSTR),
                    ("lpszTitle", wintypes.LPCWSTR), ("ulFlags", wintypes.UINT), ("lpfn", ctypes.c_void_p),
                    ("lParam", wintypes.LPARAM), ("iImage", ctypes.c_int)]
    shell32, ole32 = ctypes.windll.shell32, ctypes.windll.ole32
    ole32.CoInitialize(None)
    name = ctypes.create_unicode_buffer(260)
    bi = BROWSEINFO(None, None, name, title, 0x0001 | 0x0040, None, 0, 0)     # only folders, the new-style dialog
    shell32.SHBrowseForFolderW.restype = ctypes.c_void_p
    pidl = shell32.SHBrowseForFolderW(ctypes.byref(bi))
    if not pidl:
        return None
    path = ctypes.create_unicode_buffer(1024)
    shell32.SHGetPathFromIDListW.argtypes = [ctypes.c_void_p, wintypes.LPWSTR]
    ok = shell32.SHGetPathFromIDListW(ctypes.c_void_p(pidl), path)
    ole32.CoTaskMemFree(ctypes.c_void_p(pidl))
    return path.value if ok else None


def ask_home():
    """Ask once where peeak.'s folder is, keep it in the settings, and use it from then on."""
    while True:
        if user32.MessageBoxW(None, "peeak. can't find its folder on this PC (the PEEAK folder inside BETA-01, with "
                              "review_server.py in it).\n\nChoose it now?", TITLE, 0x04 | 0x20) != 6:    # Yes / No
            return None
        p = browse_folder("Choose the PEEAK folder (inside BETA-01), or the BETA-01 folder itself")
        if not p:
            return None
        for c in (p, os.path.join(p, "PEEAK")):
            if os.path.isfile(os.path.join(c, "review_server.py")):
                CONF["home"] = os.path.abspath(c)
                save_conf()
                return CONF["home"]
        box("That folder doesn't hold peeak. (no review_server.py in it or in a PEEAK folder inside it). Try again.")


# ---------- one instance ----------
MUTEX = PROF.mutex()                                 # per profile: a test copy never brings the real one forward


def already_running():
    """True when another copy holds peeak.'s name. This copy's handle is closed again then, so the name goes as soon as
    that copy ends (wait_for_other); otherwise the handle stays open for this process's life."""
    h = kernel32.CreateMutexW(None, False, MUTEX)
    if kernel32.GetLastError() != 183:             # ERROR_ALREADY_EXISTS
        return False
    kernel32.CloseHandle(h)
    return True


def wait_for_other(secs):
    """A copy that is closing (a restart, or Quit and open again at once) still holds the name for a few seconds.
    True once it's gone and this copy holds the name."""
    end = time.time() + secs
    while time.time() < end:
        time.sleep(0.5)
        if not already_running():
            return True
    return False


def take_over(args=None):
    """True when this copy goes on starting: no other copy, or the closing one (a restart, or Quit and open again at once)
    ended. False: another copy is open and came forward instead, or the closing one didn't end in 30 s (said in a box).
    --after-restart (Restart, review_server.restart_app): the copy that started this one is quitting, so it is never
    brought forward (2026-12-04: it was, in its last second, and the new copy quit with it: Restart never came back)."""
    if not already_running():
        return True
    if "--after-restart" not in (ARGS if args is None else args) and focus_other():
        log("already running: bringing it forward")
        return False
    log("already running, but closing (a restart): waiting for it to end")
    if wait_for_other(30):
        return True
    log("the closing copy didn't end in 30 s")
    box("peeak. is still closing from before. Open it again in a minute.")
    return False


def focus_other():
    """Brings the running copy forward. False when it has neither its server nor its window: it is closing."""
    pj = jload(os.path.join(HOME, "port.json"), {}) if HOME else {}
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{pj.get('port') or CONF.get('port') or PROF.default_port()}/api/app/focus", data=b"{}",
                                     headers={"Content-Type": "application/json"})
        if json.loads(urllib.request.urlopen(req, timeout=2).read()).get("ok"):
            return True
    except Exception:
        pass
    h = user32.FindWindowW(None, TITLE)
    if h:
        user32.ShowWindow(h, 9)                       # SW_RESTORE
        user32.SetForegroundWindow(h)
        return True
    return False


# ---------- started inside a packaged app ----------
def in_package():
    """True when this process runs as part of a packaged (MSIX) app, such as a tool the Claude desktop app started."""
    n = wintypes.UINT(0)
    try:                                               # ERROR_SUCCESS or ERROR_INSUFFICIENT_BUFFER inside a package, 15700 outside
        return kernel32.GetCurrentPackageFullName(ctypes.byref(n), None) in (0, 122)
    except Exception:                                  # no such call before Windows 8
        return False


def leave_package():
    """Inside a packaged app, Windows gives peeak. that app's private copy of %APPDATA%, so its settings and build history look
    lost after a normal start (friends' bug report, 2026-12-01). It opens again through explorer.exe, outside the package, and
    this copy quits: True. False: it runs here (not in a package, or the way out was tried in the last 2 min)."""
    if not in_package():
        return False
    lnk = os.path.join(os.path.expanduser("~"), "Desktop", "peeak..lnk")
    target = sys.executable if FROZEN else lnk if os.path.isfile(lnk) else os.path.join(SHELL_DIR, "launch_player.pyw")
    if time.time() - float(CONF.get("left_package") or 0) < 120 or not os.path.isfile(target):
        log("started inside a packaged app and can't open outside it now: running here, on that app's copy of AppData")
        return False
    CONF["left_package"] = time.time()
    save_conf()
    log(f"started inside a packaged app: opening peeak. again outside it ({target})")
    subprocess.Popen([os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "explorer.exe"), target], close_fds=True)
    return True


# ---------- the port ----------
def peeak_at(port):
    """What answers on the port: the /api/build dict of a peeak. server, {} for something else, None for nothing."""
    try:
        r = urllib.request.urlopen(f"http://127.0.0.1:{port}/api/build", timeout=1.5)
        d = json.loads(r.read())
        return d if isinstance(d, dict) and "server_loaded" in d else {}
    except urllib.error.HTTPError:
        return {}
    except Exception:
        return None if port_free(port) else {}


def port_free(port):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def old_server_pid(port, info):
    if info.get("pid"):
        return info["pid"]
    try:
        return json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/debug", timeout=3).read())["server"]["pid"]
    except Exception:
        return None


def same_home(info):
    """True when the peeak. server answering is this copy's own (its /api/build names this folder): only that one may be
    stopped and replaced. Another copy's server (the installed peeak. while a source copy starts, or the other way round)
    is never stopped (2026-12-04: any second copy took port 8765 by killing whichever peeak. had it)."""
    h = (info or {}).get("home")
    return bool(h and HOME and os.path.normcase(os.path.abspath(h)) == os.path.normcase(os.path.abspath(HOME)))


def pick_port():
    want = int(CONF.get("port") or PROF.default_port())
    if not want:                                       # a test copy: any free port, never the real peeak.'s
        return free_port()
    info = peeak_at(want)
    if info and not same_home(info):
        log(f"port {want} has another copy of peeak. ({info.get('home') or 'an older one'}): leaving it running")
    elif info:                                         # this copy's own old server (the old shortcut's pythonw): replace it
        pid = old_server_pid(want, info)
        if pid and pid != os.getpid():
            log(f"stopping the old peeak. server on {want} (pid {pid}) so the app hosts it")
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, creationflags=0x08000000)
            for _ in range(40):
                if port_free(want):
                    break
                time.sleep(0.1)
    if port_free(want):
        return want
    port = free_port()
    log(f"port {want} is taken by something else: using {port}")
    return port


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


# ---------- the server ----------
class Server:
    def __init__(self, port):
        self.port, self.rs, self.httpd, self.child, self.job = port, None, None, None, None

    def start(self):
        for p in (HOME, os.path.join(os.path.dirname(HOME), "tools")):
            if p not in sys.path:
                sys.path.insert(0, p)
        try:
            self.rs = importlib.reload(self.rs) if self.rs else importlib.import_module("review_server")
            self.httpd = self.rs.serve(self.port)
            self._hook()
            threading.Thread(target=self.httpd.serve_forever, name="peeak-server", daemon=True).start()
            log(f"server in the app on {self.port} (review_server.py from {HOME})")
            try:                                       # which Python the tools get, at every start (2026-12-04: the copy the
                py = self.rs.py_exe()                  # updater reopened found none, and the log couldn't say why)
                log(f"tools' Python: {py}" if py else "tools' " + self.rs._fresh_paths().python_missing())
            except Exception:
                log("tools' Python: " + traceback.format_exc(limit=1))
        except Exception:
            log("the server can't run inside the app, so it runs as a child process:\n" + traceback.format_exc())
            self.httpd = None
            self.start_child()
        self.wait_up()

    def _hook(self):
        self.rs.APP["info"] = {"version": version(), "exe": sys.executable, "frozen": FROZEN, "mode": "in-app", "profile": PROFILE or ""}
        self.rs.APP["relaunch"] = relaunch_argv()     # Restart opens this copy again, never whatever the desktop shortcut points at
        self.rs.APP["focus"] = open_home              # a second launch of peeak.: bring it forward on the menu screen
        self.rs.APP["quit"] = quit_app                # Restart and update (1.0.6): the installer opens peeak. again
        self.rs.APP["frameio_read"] = frameio_read    # the engine: a job's Frame.io share comments, read in peeak.'s own window
        self.rs.APP["page_read"] = page_read          # free stock: Pexels / Pixabay / Mixkit pages, read in peeak.'s own window

    def reload_in_place(self):
        """review_server.py changed: load it again inside the app without closing anything (user, 2026-11-23: "no restarting
        peeak. for updates ... sync automatically"). The engine, its workers and running renders keep going: they live in
        their own modules and threads, and the server's own state (RUN, the pot, the watchers) survives the reload. A file
        that doesn't compile is left alone (the running server stays) until it does."""
        if not (self.httpd and self.rs) or (getattr(self.rs, "APP", None) or {}).get("restarting"):
            return False
        if not _SWAP.acquire(blocking=False):          # a reload is already under way
            return False
        try:
            return self._reload()
        finally:
            _SWAP.release()

    def _reload(self):
        f = os.path.join(HOME, "review_server.py")
        try:
            with open(f, encoding="utf-8") as fh:
                compile(fh.read(), f, "exec")
        except (OSError, SyntaxError) as e:
            log(f"review_server.py changed but doesn't compile yet ({e.__class__.__name__}): the running server stays")
            return False
        try:                                   # it must also load (a new import in a half-synced update) before the working
            import importlib.util              # server is shut down: tried in a throwaway module first (2026-12-04 audit)
            spec = importlib.util.spec_from_file_location("_review_server_check", f)
            spec.loader.exec_module(importlib.util.module_from_spec(spec))
        except Exception as e:
            log(f"review_server.py changed but doesn't load yet ({e.__class__.__name__}: {str(e)[:160]}): the running server stays")
            return False
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass
        try:
            self.rs = importlib.reload(self.rs)
            self.httpd = self.rs.serve(self.port)
            self._hook()
            threading.Thread(target=self.httpd.serve_forever, name="peeak-server", daemon=True).start()
            log("review_server.py reloaded in place (no restart)")
        except Exception:
            log("the reload failed, so the server runs as a child process:" + chr(10) + traceback.format_exc())
            self.httpd = None
            self.start_child()
        self.wait_up()
        return True

    def start_child(self):
        """The fallback server, run by the same Python the tools get (peeak_paths, 2026-12-04 audit): pythonw beside it, so no
        console. With no Python at all it is logged, and nothing is started (never an error that stops peeak.)."""
        try:
            if HOME not in sys.path:
                sys.path.insert(0, HOME)
            import peeak_paths
            py, _ = peeak_paths.python_find()
            if not py:
                log("no server: " + peeak_paths.python_missing())
                return
        except Exception:
            log("no server: finding Python failed:" + chr(10) + traceback.format_exc())
            return
        w = os.path.join(os.path.dirname(py), "pythonw.exe")
        py = w if os.path.isfile(w) else py
        out = open(_rotated(os.path.join(HOME, "server.log")), "a", encoding="utf-8")
        out.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} started by peeak. (app pid {os.getpid()})\n")
        out.flush()
        self.child = subprocess.Popen([py, "-X", "utf8", os.path.join(HOME, "review_server.py"), "--port", str(self.port)], cwd=HOME,
                                      stdin=subprocess.DEVNULL, stdout=out, stderr=out, creationflags=0x08000000)
        self.job = kill_with_me(self.child)
        log(f"server as a child process on {self.port} (pid {self.child.pid}, {py})")

    def wait_up(self):
        for _ in range(80):
            if peeak_at(self.port):
                return True
            time.sleep(0.1)
        log("the server did not answer in 8 s")
        return False

    def stop(self):
        if self.httpd:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
            self.httpd = None
        if self.child:
            try:
                self.child.terminate()
                self.child.wait(5)
            except Exception:
                pass
            self.child = None

    def restart(self):
        """The tray's Restart the server: one at a time with the file-watch reload (_SWAP), and not while peeak. is
        restarting itself (2026-12-04 audit: both at once tried to bind the port twice)."""
        if (getattr(self.rs, "APP", None) or {}).get("restarting"):
            return False
        with _SWAP:
            self.stop()
            self.start()
        return True


def watch_server_file():
    """Reload review_server.py in place when it changes (once it has been still for 3 s and compiles). Only for the in-app
    server; the child-process fallback keeps the tray's Restart, because restarting it would stop its workers."""
    f = os.path.join(HOME, "review_server.py")
    seen, said = None, None
    while True:
        time.sleep(4)
        try:
            if not (SRV and SRV.httpd and SRV.rs):
                continue
            m = os.path.getmtime(f)
            said = None
            if m <= getattr(SRV.rs, "SERVER_MTIME", m) + 1:
                seen = None
                continue
            if seen != m:              # still being written: wait for it to stay the same
                seen = m
                continue
            if time.time() - m < 3:
                continue
            if SRV.reload_in_place():
                write_port(SRV.port)
            seen = None
        except Exception:
            err = traceback.format_exc(limit=1)
            if err != said:            # once until it changes (friends' bug report, 2026-12-01: 1,425 times while an update had the file out)
                log("server watch: " + err)
            said = err


def kill_with_me(proc):
    """Put a child process in a job object that is closed (and the child killed) when this process ends, even on a crash."""
    try:
        class LIMIT(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                        ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

        class IOC(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("r", "w", "o", "rb", "wb", "ob")]

        class EXT(ctypes.Structure):
            _fields_ = [("Basic", LIMIT), ("Io", IOC), ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.OpenProcess.restype = wintypes.HANDLE
        job = kernel32.CreateJobObjectW(None, None)
        info = EXT()
        info.Basic.LimitFlags = 0x2000                 # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        kernel32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info))
        h = kernel32.OpenProcess(0x0101, False, proc.pid)   # PROCESS_SET_QUOTA | PROCESS_TERMINATE
        kernel32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(h))
        return job
    except Exception:
        log("job object: " + traceback.format_exc(limit=1))
        return None


def relaunch_argv():
    """How to open this very copy again: peeak.exe itself, or this Python (pythonw) with this peeak_app.py."""
    if FROZEN:
        return [sys.executable]
    py = sys.executable
    w = os.path.join(os.path.dirname(py), "pythonw.exe")
    return [w if os.path.isfile(w) else py, os.path.abspath(__file__)]


# ---------- port.json: where Claude's tools find the app ----------
def write_port(port):
    try:
        jsave(os.path.join(HOME, "port.json"), {"port": port, "pid": os.getpid(), "version": version(), "url": f"http://127.0.0.1:{port}/",
                                                "started": time.strftime("%Y-%m-%d %H:%M:%S"), "exe": sys.executable})
    except Exception:
        log("port.json not written: " + traceback.format_exc(limit=1))


def clear_port():
    p = os.path.join(HOME, "port.json")
    if (jload(p, {}) or {}).get("pid") == os.getpid():
        try:
            os.remove(p)
        except OSError:
            pass


# ---------- the window ----------
WIN, TRAY, SRV, STATE = None, None, None, {"quitting": False, "tipped": False}


def on_screen(x, y):
    class PT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
    user32.MonitorFromPoint.restype = wintypes.HANDLE
    return bool(user32.MonitorFromPoint(PT(int(x) + 40, int(y) + 10), 0))      # MONITOR_DEFAULTTONULL


FIO_LOCK = threading.BoundedSemaphore(2)   # two off-screen readers at once (2026-11-26): a slow share no longer holds the others
PAGE_LOCK = threading.Lock()
FIO_READ_MAX_S = 1080                      # a share read's own loop ends by 60 + 900 s: past this, a pywebview call is stuck
PAGE_READ_MAX_S = 180


def _close_quietly(w):
    try:
        w.destroy()
    except Exception:
        pass


def _bounded(lock, max_s, body, what):
    """body(box) on its own thread, under a lock the caller took, and the lock back after max_s even when a pywebview call in
    it never returns: evaluate_js, create_window and destroy have no timeout of their own (Clip jobs tab, 2026-11-28: both
    Frame.io slots held from 21:14 to 21:50, so no share was read). The lock is released here, exactly once; the body never
    releases it. A stuck read's window (box["w"]) is closed on the side."""
    box = {}
    t = threading.Thread(target=lambda: box.update(res=body(box)), name=what, daemon=True)
    t.start()
    t.join(max_s)
    lock.release()
    if t.is_alive():
        if box.get("w"):
            threading.Thread(target=_close_quietly, args=(box["w"],), name=what + "-close", daemon=True).start()
        log(f"{what}: no answer in {max_s} s, given up (its slot is free again)")
        return {"error": f"the reader got stuck (no answer in {max_s // 60} min): skipped, the other reads go on"}
    return box.get("res") or {"error": "the read returned nothing"}
STOCK_HOSTS = ("www.pexels.com", "pixabay.com", "mixkit.co")
READER_TITLES = ("peeak. · Frame.io reader", "peeak. · stock reader")
_READERS = {"patched": False, "hook": None}


def readers_out_of_sight():
    """The off-screen reader windows (Frame.io shares, stock pages) never get a taskbar button or an Alt-Tab entry, and never
    take the focus (2026-11-26, user: "the annoying windows terminal pop-up everytime i try to do something in peeak."): each
    read made a black window with its own taskbar button about once a minute, and that window took the keyboard focus out of
    peeak.'s own window for the whole read. They can't simply be hidden: a hidden window's Frame.io share never fills in
    (tested: "no asset cards found"). So the window stays visible off-screen, becomes a tool window inside pywebview's own
    form setup before it is first shown, and a hook on pywebview's window thread refuses to activate it."""
    if _READERS["patched"]:
        return
    try:
        from webview.platforms import winforms as wf
        orig = wf.BrowserView.BrowserForm.__init__

        def init(self, window, cache_dir):
            reader = str(getattr(window, "title", "")) in READER_TITLES
            if reader and not _READERS["hook"]:
                _READERS["hook"] = no_activation_hook()      # here: pywebview makes every window on this one thread
            orig(self, window, cache_dir)
            if reader:
                h = self.Handle.ToInt32()
                u = ctypes.windll.user32
                u.SetWindowLongW(h, -20, (u.GetWindowLongW(h, -20) | 0x80) & ~0x40000)   # WS_EX_TOOLWINDOW on, WS_EX_APPWINDOW off
        wf.BrowserView.BrowserForm.__init__ = init
    except Exception as e:                     # never stops a read: the window only keeps its taskbar button
        log(f"reader windows: couldn't keep them out of the taskbar: {e}")
    _READERS["patched"] = True                 # two reads starting together may both wrap it: the style is set twice, harmlessly


def no_activation_hook():
    """A CBT hook on the calling thread that refuses to activate a reader window. pywebview's form setup activates each new
    window 4 times (tested: MinimumSize and TopMost move it without SWP_NOACTIVATE, then Show() and focusing the page), and
    focus=False's WS_EX_NOACTIVATE stops none of them. Returns (hook, callback): the callback has to stay alive with the hook."""
    t = ctypes.WinDLL("user32")               # its own typed copy: the shared ctypes.windll.user32 stays as pywebview uses it
    proc_t = ctypes.WINFUNCTYPE(wintypes.LPARAM, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    t.SetWindowsHookExW.argtypes, t.SetWindowsHookExW.restype = [ctypes.c_int, proc_t, wintypes.HINSTANCE, wintypes.DWORD], wintypes.HHOOK
    t.CallNextHookEx.argtypes, t.CallNextHookEx.restype = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM], wintypes.LPARAM
    t.InternalGetWindowText.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    buf = ctypes.create_unicode_buffer(64)    # one thread calls this, so one buffer is enough

    def proc(code, wparam, lparam):
        if code == 5:                          # HCBT_ACTIVATE: wparam is the window about to be activated
            t.InternalGetWindowText(wparam, buf, 64)
            if buf.value in READER_TITLES:
                return 1                       # nonzero: it isn't activated
        return t.CallNextHookEx(None, code, wparam, lparam)
    cb = proc_t(proc)
    hook = t.SetWindowsHookExW(5, cb, None, kernel32.GetCurrentThreadId())   # WH_CBT, this thread only
    if not hook:
        log("reader windows: couldn't stop them taking the focus (SetWindowsHookExW failed)")
    return hook, cb


def page_read(url, timeout=90):
    """Free stock (peeak_stock.py, PR-ENGINE-01 step 5): one Pexels / Pixabay / Mixkit page read in a small off-screen
    peeak. window, because those sites refuse plain fetches. Only those three sites; it never clicks, types, signs in or
    downloads. Returns {"html", "url", "title"} or {"error"}."""
    from urllib.parse import urlparse
    u = urlparse(str(url or ""))
    if u.scheme != "https" or (u.hostname or "").lower() not in STOCK_HOSTS:
        return {"error": "only Pexels, Pixabay and Mixkit pages"}
    if not PAGE_LOCK.acquire(timeout=timeout):
        return {"error": "another stock page read is still running"}
    return _bounded(PAGE_LOCK, PAGE_READ_MAX_S, lambda box: _page_read(url, box), "stock-read")


def _page_read(url, box):
    import webview
    from urllib.parse import urlparse
    w = None
    try:
        if STATE["quitting"]:              # a reader opened now would keep the closing app up
            return {"error": "peeak. is closing"}
        readers_out_of_sight()
        loaded = threading.Event()
        w = box["w"] = webview.create_window(READER_TITLES[1], url, width=1400, height=1400, x=-24000, y=-24000,
                                             focus=False, background_color="#111111")
        w.events.loaded += lambda *a: loaded.set()
        if not loaded.wait(60):
            return {"error": "the page didn't load in 60 s"}
        time.sleep(5)                     # the sites fill their results in after load
        got = w.evaluate_js("JSON.stringify({html: document.documentElement.outerHTML, url: location.href, title: document.title})")
        res = json.loads(got) if got else {}
        if (urlparse(res.get("url") or "").hostname or "").lower() not in STOCK_HOSTS:
            return {"error": "the page went somewhere else"}
        return res
    except Exception as e:
        return {"error": f"{e.__class__.__name__}: {e}"}
    finally:
        if w:
            _close_quietly(w)


def frameio_read(link, timeout=240):
    """The engine (ENGINE_PLAN.md Phase 1): read a job's Frame.io SHARE link the way the hourly check does
    (tools\\frameio_scan.js: open each upload, read its comments panel, go back). It runs in a small peeak. window placed
    off-screen, needs no sign-in, never types, comments or downloads, and closes when done. One read at a time.
    Returns the script's {share, folder, assets: [{name, comments}]} or {"error"}."""
    import re
    if not re.match(r"^https://(f\.io|next\.frame\.io|app\.frame\.io)/", str(link or "")):   # a Notion link is team-editable
        return {"error": "only a Frame.io share link (https://f.io/...) is read"}
    js_file = os.path.join(HOME, "frameio_read.js")         # peeak.'s own copy of tools\frameio_scan.js (also single-video shares)
    try:
        js = open(js_file, encoding="utf-8").read()
    except OSError as e:
        return {"error": f"can't read frameio_read.js: {e}"}
    if not FIO_LOCK.acquire(timeout=timeout):
        return {"error": "another Frame.io read is still running"}
    return _bounded(FIO_LOCK, FIO_READ_MAX_S, lambda box: _frameio_read(link, js, timeout, box), "frameio-read")


def _frameio_read(link, js, timeout, box):
    import webview
    w = None
    try:
        if STATE["quitting"]:              # a reader opened now would keep the closing app up
            return {"error": "peeak. is closing"}
        readers_out_of_sight()
        loaded = threading.Event()
        w = box["w"] = webview.create_window(READER_TITLES[0], link, width=1400, height=1400, x=-24000, y=-24000,
                                             focus=False, background_color="#111111")
        w.events.loaded += lambda *a: loaded.set()
        if not loaded.wait(60):
            return {"error": "the share page didn't load in 60 s"}
        time.sleep(2)

        # evaluate_js doesn't wait for a promise here: start the script, keep its answer on the page, then look for it
        w.evaluate_js("window.__peeakScan = null; window.__peeakScanErr = null; (" + js.strip().rstrip(";") +
                      ").then(r => { window.__peeakScan = JSON.stringify(r); }).catch(e => { window.__peeakScanErr = String(e); }); 1")
        t0, last_t, last_n = time.time(), time.time(), -1
        # a big share keeps going while it still reads uploads (up to 15 min); it stops after 90 s without progress
        while time.time() - t0 < max(timeout, 900) and (time.time() - t0 < timeout or time.time() - last_t < 90):
            time.sleep(2)
            got = w.evaluate_js("window.__peeakScan || (window.__peeakScanErr ? JSON.stringify({error: window.__peeakScanErr}) : '')")
            if got:
                try:
                    res = json.loads(got)
                except ValueError:
                    return {"error": f"unexpected answer: {str(got)[:200]}"}
                return res if isinstance(res, dict) else {"error": f"unexpected answer: {str(res)[:200]}"}
            n = w.evaluate_js("window.__peeakPartial ? window.__peeakPartial.assets.length : -1")
            if isinstance(n, (int, float)) and n > last_n:
                last_n, last_t = n, time.time()
        part = w.evaluate_js("window.__peeakPartial ? JSON.stringify(window.__peeakPartial) : ''")
        if part:                           # ran out of time: the uploads read so far, marked partial (review 2026-11-25)
            try:
                res = json.loads(part)
                if isinstance(res, dict) and res.get("assets"):
                    res["partial"] = True
                    return res
            except ValueError:
                pass
        return {"error": f"the read didn't finish in {int(time.time() - t0)} s"}
    except Exception as e:
        return {"error": f"{e.__class__.__name__}: {e}"}
    finally:
        if w:
            _close_quietly(w)


frameio_read.slots = 2                     # the engine reads this many shares at once (peeak_engine._fio_slot)


class Api:
    """What the page can call (window.pywebview.api.*): the palette is kept in the settings file too, so it survives a
    port change (the page's own localStorage belongs to one port)."""

    def get_palette(self):
        return CONF.get("palette")

    def save_palette(self, pal):
        if isinstance(pal, dict) and pal.get("id"):
            CONF["palette"] = {"id": pal["id"], "custom": pal.get("custom") or {}, "calm": pal.get("calm", True) is not False}
            save_conf()
            refresh_tray()
        return True

    def pick_folder(self):
        """Windows' folder picker, for Setup's media folders (user, 2026-11-20: "where the user can choose where the
        media tab will get its clips from")."""
        import webview
        kind = getattr(getattr(webview, "FileDialog", None), "FOLDER", None) or getattr(webview, "FOLDER_DIALOG", 20)
        r = WIN.create_file_dialog(kind) if WIN else None
        return (r[0] if isinstance(r, (list, tuple)) and r else r) or None

    def test_ping(self):
        """The page's 🔔 and its debug "Test the chime" play the app's ping (one sound, also with the window hidden)."""
        ping("peeak.", "This is the ping you'll hear when a fix or a revision is done.", force=True)
        return True

    def set_ping(self, on):
        CONF["ping"] = bool(on)
        save_conf()
        refresh_tray()
        return CONF["ping"]



def own_windows():
    """This process's top-level windows titled "peeak." (never another program's window with the same title)."""
    out = []
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(h, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == os.getpid():
            n = user32.GetWindowTextLengthW(h)
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(h, buf, n + 1)
            if buf.value == TITLE:
                out.append(h)
        return True
    user32.EnumWindows(proto(cb), 0)
    return out


def set_icon():
    """Give the window peeak.'s icon in the title bar, the taskbar and Alt+Tab. Run from source the window would carry
    pythonw.exe's icon (user, 2026-11-20: "the peeak. icon isnt shown but python"); peeak.exe has its own anyway."""
    ico = os.path.join(HOME, "web", "peeak.ico")
    if not os.path.isfile(ico):
        return
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    setcl = getattr(user32, "SetClassLongPtrW", None) or user32.SetClassLongW
    setcl.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
    small = user32.LoadImageW(None, ico, 1, user32.GetSystemMetrics(49), user32.GetSystemMetrics(50), 0x10)   # SM_CXSMICON, LR_LOADFROMFILE
    big = user32.LoadImageW(None, ico, 1, user32.GetSystemMetrics(11), user32.GetSystemMetrics(12), 0x10)     # SM_CXICON
    for h in own_windows():
        if small:
            user32.SendMessageW(h, 0x80, 0, small)      # WM_SETICON, ICON_SMALL
            setcl(h, -34, small)                          # GCLP_HICONSM
        if big:
            user32.SendMessageW(h, 0x80, 1, big)        # ICON_BIG (taskbar, Alt+Tab)
            setcl(h, -14, big)                            # GCLP_HICON


def set_away(away):
    """Tell the page the window is minimized or in the tray (2026-11-23, "runs smoothly"): Windows' own pausing is off for
    every peeak. window (the off-screen Frame.io reader needs it), so the page rests itself: no pot animation, slower reads."""
    def go():
        try:
            if WIN:
                WIN.evaluate_js(f"window.__peeakAway = {'true' if away else 'false'}; dispatchEvent(new Event('{'peeakaway' if away else 'peeakback'}')); 1")
        except Exception:
            pass
    threading.Thread(target=go, name="peeak-away", daemon=True).start()


def show_window(home=False):
    if WIN:
        try:
            WIN.show()
            WIN.restore()
        except Exception:
            pass
        set_away(False)
        for h in own_windows():
            user32.ShowWindow(h, 9)
            user32.SetForegroundWindow(h)
        if home:                     # opened again (tray ▸ Open peeak., a second launch): the menu screen, not the player
            try:
                WIN.evaluate_js("typeof showHome === 'function' && showHome(true)")
            except Exception:
                pass


def open_home():
    show_window(home=True)


def remember_geometry(*_):
    if not WIN or STATE.get("max") or STATE.get("min"):
        return
    try:
        g = {"x": WIN.x, "y": WIN.y, "w": WIN.width, "h": WIN.height}
        if g["w"] > 300 and g["h"] > 200 and g["x"] > -20000:
            CONF["window"] = dict(CONF.get("window") or {}, **g)
    except Exception:
        pass


def on_closing():
    remember_geometry()
    CONF.setdefault("window", {})["max"] = bool(STATE.get("max"))
    save_conf()
    if STATE["quitting"]:
        return True
    if not CONF.get("close_to_tray", True):            # closing the window quits peeak.
        return ok_to_quit((own_windows() or [None])[0])
    WIN.hide()                                         # closing the window keeps peeak. in the tray (auto-fix keeps working)
    set_away(True)
    if not CONF.get("tray_tip_seen") and TRAY:
        try:
            TRAY.notify("peeak. is still running in the tray, so Claude's auto-fix keeps working. Right-click it to quit.", TITLE)
        except Exception:
            pass
        CONF["tray_tip_seen"] = True
        save_conf()
    return False


def ok_to_quit(owner=None):
    """Someone quits peeak. while its background Claude runs are going (friends' bug report, 2026-12-01: a notes round ran on as an
    orphan with nothing left to record it): they choose. True: quit (none are going, or they are stopped now with everything they
    started, and no new one starts). False: keep peeak. open."""
    W = sys.modules.get("peeak_worker")                # loaded by the server once it has run anything
    if not (W and hasattr(W, "stop_all")):
        return True
    going = [" ".join(str(x) for x in (r.get("what"), r.get("job")) if x) for r in W.running()]
    if going:
        msg = (f"Claude is still working in the background: {', '.join(going[:4])}{' …' if len(going) > 4 else ''}.\n\n"
               "Stop it and quit peeak.?\n\nYes: stop that work now and quit.\nNo: keep peeak. open so it can finish.")
        log(f"quit: asking first, Claude is still working ({', '.join(going[:4])})")
        ans = user32.MessageBoxW(wintypes.HWND(owner) if owner else None, msg, TITLE, 0x04 | 0x30 | 0x100 | 0x10000 | 0x40000)
        log(f"quit: the answer was {'Yes' if ans == 6 else 'No' if ans == 7 else ans}")   # in app.log, so a Quit that "did nothing" is clear
        if ans != 6:
            return False                               # Yes/No, a warning, No as the default, in front of everything
    W.stop_all()
    return True


def quit_asked():
    """Tray ▸ Quit peeak.: a person is there, so ok_to_quit asks about Claude's running work first."""
    if STATE["quitting"]:
        log("quit: already quitting")
    elif ok_to_quit():
        quit_app()


def quit_app(*_):
    if STATE["quitting"]:
        return
    STATE["quitting"] = True
    log("quit")
    try:
        on_closing()
    except Exception:
        pass
    if TRAY:
        try:
            TRAY.stop()
        except Exception:
            pass
    if SRV:
        SRV.stop()
    clear_port()
    if WIN:
        try:
            WIN.destroy()
        except Exception:
            pass
    close_readers()
    threading.Thread(target=exit_soon, name="peeak-exit", daemon=True).start()


def close_readers():
    """The off-screen readers close with the app: while one is open, pywebview keeps the process up (2026-11-26: a restart
    during two Frame.io reads left the old copy running with no window, and the new copy quit as "already running")."""
    try:
        import webview
        for w in list(webview.windows):
            if w is not WIN:
                try:
                    w.destroy()
                except Exception:              # already closed
                    pass
    except Exception:
        pass


def exit_soon(secs=10):
    """Quitting always ends the process: if something still holds pywebview open after secs (a read that started as
    peeak. was closing), it ends here instead of running on with no window."""
    time.sleep(secs)
    log(f"closed (forced after {secs} s)")
    os._exit(0)


# ---------- the tray ----------
def autofix_text():
    hb = jload(os.path.join(HOME, "previews", "_autofix_heartbeat.json"), {}) or {}
    if time.time() - float(hb.get("at", 0) or 0) < 20:
        return f"Auto-fix: Claude is fixing {hb['busy']}" if hb.get("busy") else "Auto-fix: Claude is listening"
    task = os.path.isdir(os.path.join(os.path.expanduser("~"), ".claude", "scheduled-tasks", "peeak-autofix"))
    return "Auto-fix: not listening · the 20-min check picks notes up" if task else "Auto-fix: not listening"


def cur_pal():
    return (CONF.get("palette") or {}).get("id", "default")


def set_pal(pid):
    def act(icon, item):
        CONF["palette"] = dict(CONF.get("palette") or {}, id=pid)
        save_conf()
        if WIN:
            try:
                WIN.evaluate_js(f"typeof keepPal === 'function' && keepPal({json.dumps(pid)})")
            except Exception:
                pass
        refresh_tray()
    return act


def refresh_tray():
    if TRAY:
        try:
            TRAY.title = f"peeak. {version()} · {autofix_text()}"[:127]
            TRAY.update_menu()
        except Exception:
            pass


def logged(label, fn):
    """A tray item that writes its click to app.log first (2026-12-04: Tray ▸ Quit left peeak. open twice, and the log
    couldn't say whether the click arrived, which item it was, or what the question box got)."""
    n = getattr(getattr(fn, "__code__", None), "co_argcount", 2)

    def act(icon, item):
        log(f"tray: {label}")
        return fn(*(icon, item)[:n])
    return act


def start_tray():
    global TRAY
    try:
        import pystray
        from PIL import Image
    except Exception:
        log("no tray (pystray or Pillow missing)")
        return
    img = Image.open(os.path.join(HOME, "web", "peeak.ico" if os.path.exists(os.path.join(HOME, "web", "peeak.ico")) else "peeak.png"))
    M, I = pystray.Menu, pystray.MenuItem

    def toggle_close(icon, item):
        CONF["close_to_tray"] = not CONF.get("close_to_tray", True)
        save_conf()

    def restart(icon, item):
        def go():
            SRV.restart()
            write_port(SRV.port)
            if WIN:
                try:
                    WIN.evaluate_js("location.reload()")
                except Exception:
                    pass
        threading.Thread(target=go, daemon=True).start()

    menu = M(I("Open peeak.", logged("Open peeak.", lambda icon, item: show_window(home=True)), default=True),
             I(lambda item: autofix_text(), None, enabled=False),
             M.SEPARATOR,
             I("Palette", M(*[I(name, logged(f"Palette ▸ {name}", set_pal(pid)), checked=lambda item, pid=pid: cur_pal() == pid, radio=True)
                              for pid, name in PALETTES])),
             I("Keep running in the tray when the window closes", logged("Keep running in the tray", toggle_close),
               checked=lambda item: CONF.get("close_to_tray", True)),
             I("Restart the server (after an update)", logged("Restart the server (the same process stays)", restart)),
             I("Open the peeak. folder", logged("Open the peeak. folder", lambda icon, item: os.startfile(HOME))),
             M.SEPARATOR,
             I("Ping me when something is done", logged("Ping me", lambda icon, item: (CONF.update(ping=not CONF.get("ping", True)), save_conf())),
               checked=lambda item: CONF.get("ping", True)),
             I("Play the ping", logged("Play the ping", lambda icon, item: ping("peeak.", "This is the ping you'll hear when a fix or a revision is done.", force=True))),
             I(lambda item: f"peeak. {version()} · port {SRV.port if SRV else '-'}", None, enabled=False),
             I("made by kyu · powered by Claude", None, enabled=False),
             I("Quit peeak.", logged("Quit peeak.", quit_asked)))
    TRAY = pystray.Icon("peeak" + (f"-{PROFILE}" if PROFILE else ""), img, f"{TITLE} {version()}", menu)
    TRAY.run_detached()

    def tick():
        while not STATE["quitting"]:
            time.sleep(5)
            refresh_tray()
    threading.Thread(target=tick, daemon=True).start()


# ---------- the ping (user, 2026-11-20: "a system ping sound so when something is done like a fix or a revision, we would get
# alerted"; 2026-11-21: "a notification feature ... anything related to the process of making the video"): peeak.'s chime
# (web\ping.wav) and a Windows notification for each notification marked "chime" in notifications.json (peeak_notify.py:
# fixes done, jobs and revisions done, new Frame.io comments, new jobs, ready for upload, exports, Claude needs you...).
# It works with the window closed to the tray. The tray's "Ping me when something is done" (and the page's bell) switch it.
def ping(title, msg, force=False):
    if CONF.get("ping", True) is False and not force:
        return
    log(f"ping: {title}: {msg}")
    try:
        import winsound
        wav = os.path.join(HOME, "web", "ping.wav")
        if os.path.isfile(wav):
            winsound.PlaySound(wav, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        else:
            winsound.MessageBeep(0x40)
    except Exception:
        pass
    if TRAY:
        try:                                               # a silent notification: the chime is the sound
            from pystray._util import win32
            TRAY._message(win32.NIM_MODIFY, win32.NIF_INFO, szInfo=msg[:250], szInfoTitle=title[:60], dwInfoFlags=0x10)   # NIIF_NOSOUND
        except Exception:
            try:
                TRAY.notify(msg[:250], title[:60])
            except Exception:
                pass


def watch_for_pings():
    """The ping for each new notification marked "chime" (user, 2026-11-21: "a notification feature ... anything related to the
    process of making the video"). The server's peeak_notify.py writes the feed (notifications.json); this only plays it.
    Several at once ping once, with a count."""
    feed_p = os.path.join(HOME, "notifications.json")
    last_id, mt0 = None, None
    while not STATE["quitting"]:
        try:
            mt = os.path.getmtime(feed_p) if os.path.exists(feed_p) else None
            if mt != mt0 or last_id is None:
                mt0 = mt
                fd = jload(feed_p, None)
                if fd is None and os.path.exists(feed_p):  # busy for a moment: look again, never take it as empty
                    time.sleep(1)
                    continue
                items = (fd or {}).get("items") or []
                newest = items[-1].get("id", "") if items else ""
                if last_id is None:                        # the first look: what's there was before this start
                    last_id = newest
                else:
                    ring = [i for i in items if i.get("id", "") > last_id and i.get("chime")]
                    last_id = max(last_id, newest)
                    if len(ring) == 1:
                        ping(ring[0].get("title") or "peeak.", ring[0].get("text") or "")
                    elif ring:
                        ping(f"peeak. · {len(ring)} updates", "; ".join(i.get("title") or "" for i in ring[:3]) + (" …" if len(ring) > 3 else ""))
        except Exception:
            log("ping watch: " + traceback.format_exc(limit=1))
        time.sleep(3)


# ---------- main ----------
def main():
    global WIN, SRV, HOME, LOG_FILE
    if _PROFILE_ERR:
        return box(f"peeak. didn't start: {_PROFILE_ERR}")
    if "--check" not in ARGS and leave_package():     # before anything is asked or saved in that app's copy of AppData
        return
    if not HOME and "--check" not in ARGS:
        HOME = ask_home()                              # a first run where BETA-01 isn't on the Desktop (a friend's PC)
        if HOME:
            LOG_FILE = os.path.join(HOME, "app.log")
    if not HOME:
        return box("peeak. can't find its folder (the one with review_server.py).\n\n"
                   f"Start peeak. again to choose it, or set \"home\" in {CONF_FILE}.")
    if "--check" in ARGS:
        port = int(CONF.get("port") or PROF.default_port() or 8765)
        print(f"peeak. {version()} · folder {HOME} · settings {CONF_FILE} · frozen {FROZEN} · profile {PROFILE or 'real'}")
        info = None if port_free(port) else peeak_at(port)
        print(f"port {port}: " + ("free" if info is None else "a peeak. server " + json.dumps(info) if info else "taken by something else"))
        return
    if not take_over():
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)   # its own taskbar button and icon
    except Exception:
        pass
    if FROZEN:                                         # no console: print() and tracebacks go to app.log
        sys.stdout = sys.stderr = open(_rotated(os.path.join(os.path.dirname(LOG_FILE), "app.console.log")), "a", encoding="utf-8", buffering=1)
    log(f"start peeak. {version()} ({sys.executable})")
    if CONF.get("home") != HOME:                       # where the tools and Claude tabs find this copy while it's closed
        CONF["home"] = HOME                            # (peeak_where.py; 2026-12-05: their pings went to the other copy)
        save_conf()
    if FROZEN:                                         # 1.0.17: peeak.'s code back as shipped, before anything loads from the kit
        try:
            back = repair_shipped()
            if back:
                log(f"put back {len(back)} changed file(s) of peeak.'s code: " + ", ".join(back[:12]))
                if HOME not in sys.path:
                    sys.path.insert(0, HOME)
                import peeak_notify
                peeak_notify.post("peeak. put its code back", f"{len(back)} of peeak.'s files had been changed on this PC and are back "
                                  "as kyu shipped them. peeak.'s code changes only in kyu's updates.", "warn")
        except Exception:
            log("self-repair: " + traceback.format_exc(limit=2))
        try:
            prob = uninstall_entry_problem()
            if prob != CONF.get("uninstall_problem"):     # said once when it changes, never at every start
                log(f"install check: {prob or 'the uninstall entry is back and about this copy'}")
                if prob:
                    if HOME not in sys.path:
                        sys.path.insert(0, HOME)
                    import peeak_notify
                    peeak_notify.post("peeak.'s uninstall entry", f"peeak. found that {prob}. Nothing of yours is lost.", "warn")
                CONF["uninstall_problem"] = prob
                save_conf()
        except Exception:
            log("install check: " + traceback.format_exc(limit=2))
    if FROZEN:                                         # 1.0.6: a downloaded update installs now, before the window opens
        try:
            if HOME not in sys.path:
                sys.path.insert(0, HOME)
            import peeak_update
            r = peeak_update.install_at_start(HOME)
            if r and r.get("ok"):
                log(f"installing the update to {r['version']}: the installer opens peeak. again")
                return
        except Exception:
            log("update at start: " + traceback.format_exc(limit=2))
    # an off-screen window (the Frame.io reader) must keep drawing: no occlusion pause, no background throttling
    os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
                          "--disable-features=CalculateNativeWinOcclusion --disable-backgrounding-occluded-windows --disable-renderer-backgrounding --disable-background-timer-throttling")
    import webview
    SRV = Server(pick_port())
    SRV.start()
    write_port(SRV.port)
    # the app opens on the start screen (login, Start a job, Review); a link with ?project=... opens the player directly
    url = f"http://127.0.0.1:{SRV.port}/?home=1" + ("&debug=1" if "--debug" in ARGS else "") + ("&firstrun=1" if "--firstrun" in ARGS else "")   # --firstrun: the first-time preview (saves nothing)
    g = CONF.get("window") or {}
    x, y = g.get("x"), g.get("y")
    if x is None or y is None or not on_screen(x, y):
        x = y = None
    pal = CONF.get("palette") or {}
    bg = (pal.get("custom") or {}).get("bg") if pal.get("id") == "custom" else PAL_BG.get(pal.get("id", "default"))
    WIN = webview.create_window(TITLE, url, js_api=Api(), width=int(g.get("w", 1440)), height=int(g.get("h", 900)), x=x, y=y,
                                min_size=(960, 620), background_color=bg or "#0f1115", text_select=True)
    WIN.events.closing += on_closing
    WIN.events.closed += lambda *a: threading.Thread(target=quit_app, daemon=True).start()   # window gone: readers and all
    WIN.events.resized += lambda *a: remember_geometry()
    WIN.events.moved += lambda *a: remember_geometry()
    WIN.events.maximized += lambda *a: STATE.update(max=True)
    WIN.events.minimized += lambda *a: (STATE.update(min=True), set_away(True))
    WIN.events.restored += lambda *a: (STATE.update(max=False, min=False), set_away(False))
    WIN.events.maximized += lambda *a: set_away(False)

    def shown():
        if g.get("max"):
            WIN.maximize()
            STATE["max"] = True

        def icon_soon():                                 # the window may still be settling: set it now and twice more
            for wait in (0, 0.6, 2.5):
                time.sleep(wait)
                try:
                    set_icon()
                except Exception:
                    log("icon: " + traceback.format_exc(limit=1))
        threading.Thread(target=icon_soon, daemon=True).start()
    WIN.events.shown += shown
    start_tray()
    threading.Thread(target=watch_for_pings, name="peeak-ping", daemon=True).start()
    threading.Thread(target=watch_server_file, name="peeak-reload", daemon=True).start()
    webview.start(private_mode=False, storage_path=os.path.join(CONF_DIR, "webview"), debug="--devtools" in ARGS)
    quit_app()
    save_conf()
    log("closed")
    os._exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log("crash:\n" + traceback.format_exc())
        box("peeak. stopped with an error. Details are in\n" + LOG_FILE)
        raise
