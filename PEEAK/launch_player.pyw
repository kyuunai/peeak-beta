r"""peeak. launcher: the desktop shortcut "peeak." runs this (user, 2026-11-19: "can you make this as a separate
shortcut in the desktop? or like a separate software?"; renamed from Review Player on 2026-11-20: "rename the review
player to peeak. so that we can start building it into an actual software").

1. If nothing answers on 127.0.0.1:<review.port>, start review_server.py in the background (no console window;
   its output goes to PEEAK\server.log). A server the Claude app already started is used as it is.
2. Open the player in its own app window (Chrome, else Edge: no tabs, no address bar), else in the default browser.

usage: pythonw launch_player.pyw [--check] [--debug]
  --check: print what it would do, open nothing.
  --debug: open the window with debug mode on (the 🐞 readout and panel; it stays on in that window until switched off).
The server keeps running after the window closes, so Claude's auto-fix and the next launch find it.
"""
import os, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
try:
    from brain_settings import S
except Exception:
    def S(key, default=None):
        return default

PORT = int(S("review.port", 8765))
URL = f"http://127.0.0.1:{PORT}/"
LOG = os.path.join(HERE, "server.log")
CHECK = "--check" in sys.argv
BROWSERS = [os.path.join(os.environ.get(v, ""), *p) for v, p in [
    ("ProgramFiles", ("Google", "Chrome", "Application", "chrome.exe")),
    ("ProgramFiles(x86)", ("Google", "Chrome", "Application", "chrome.exe")),
    ("LOCALAPPDATA", ("Google", "Chrome", "Application", "chrome.exe")),
    ("ProgramFiles(x86)", ("Microsoft", "Edge", "Application", "msedge.exe")),
    ("ProgramFiles", ("Microsoft", "Edge", "Application", "msedge.exe"))]]


def say(msg, error=False):
    if CHECK or not sys.executable.lower().endswith("pythonw.exe"):
        print(msg)
    elif error:                                       # no console under pythonw: show a box
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, msg, "peeak.", 0x10)


def up():
    try:
        urllib.request.urlopen(URL + "api/projects", timeout=2).read()
        return True
    except Exception:
        return False


def start_server():
    exe = sys.executable
    if exe.lower().endswith("python.exe") and os.path.exists(exe[:-10] + "pythonw.exe"):
        exe = exe[:-10] + "pythonw.exe"               # no console window for the server either
    flags = 0x00000008 | 0x00000200 | 0x08000000      # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
    log = open(LOG, "a", encoding="utf-8")
    log.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} started by the desktop shortcut\n")
    log.flush()
    subprocess.Popen([exe, "-X", "utf8", os.path.join(HERE, "review_server.py"), "--port", str(PORT)], cwd=HERE,
                     stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=flags, close_fds=True)


APP = os.path.join(HERE, "peeak_app.py")
APP_EXE = os.path.join(HERE, ".venv", "Scripts", "pythonw.exe")
PEEAK_EXE = os.path.join(HERE, "app", "peeak.exe")     # installed kits have this and no .venv (friends' bug report, 2026-12-01)


def main():
    # 2026-11-24: this launcher started review_server.py on its own: no app window, so no Frame.io reader, and Frame.io
    # comments were never read. The real app (peeak_app.py, the same as the Windows start-up entry) is started instead;
    # it hosts the server and opens its own window (or shows the one already running).
    app = [PEEAK_EXE] if os.path.isfile(PEEAK_EXE) else [APP_EXE, APP] if os.path.isfile(APP) and os.path.isfile(APP_EXE) else None
    if app and "--server-only" not in sys.argv:
        if CHECK:
            return print(f"would start the app: {' '.join(app)}")
        subprocess.Popen(app, cwd=HERE, close_fds=True)
        return
    running = up()
    browser = next((b for b in BROWSERS if os.path.isfile(b)), None)
    page = URL + ("?debug=1" if "--debug" in sys.argv else "")
    if CHECK:
        print(f"server on {URL}: {'running' if running else 'not running, would start it'}")
        print(f"window: {browser + ' --app=' + page if browser else 'default browser: ' + page}")
        return
    if not running:
        start_server()
        for _ in range(60):
            time.sleep(0.25)
            if up():
                break
        else:
            return say(f"peeak.'s server didn't start.\nSee {LOG}", error=True)
    if browser:
        subprocess.Popen([browser, f"--app={page}", "--window-size=1440,900"], close_fds=True)
    else:
        os.startfile(page)


if __name__ == "__main__":
    main()
