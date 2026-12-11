r"""Export ONE timeline of a CapCut project from CapCut itself, into the job's export folder with the right name: the
tool behind peeak.'s Export button (user, 2026-11-20: "add an export button, that will automatically export the clip from
capcut into the designated file folder, then add _h1 if its the 1st hook, _h2 if its the second ... not export all the
clips in one go, but the current clip being worked on").

usage:
  capcut_export.py "<project>" --timeline H2 --dry-run     where it goes, the name, the path length, the steps; touches nothing
  capcut_export.py ["<project>" --timeline H2] --probe     read-only: what Windows UI Automation can see in CapCut right now
                                                           (windows, controls, ids), saved as JSON; CapCut must be running
  capcut_export.py "<project>" --timeline H2               the assisted export (default): you export in CapCut, this tool
                                                           finds the new video, checks it and files it (see below)
  capcut_export.py "<project>" --timeline H2 --drive       the on-screen driver (needs CapCut to show UI Automation, which
                                                           CapCut 9.8 doesn't: kept for a version that does)
options: --replace (an existing file may be replaced), --name-style files|project, --to-folder <dir>, --timeout <s>
         (assisted: how long to wait for your export, default 1800), --job <job folder>, --ids <json> (control names
         learned from a probe; default capcut_export_ids.json beside this file); assisted only: --watch <dir> (watch just
         that folder, for tests), --no-start (don't start CapCut), --previews <peeak. previews folder of the project>
         (check each filed video against <dir>\<timeline>.mp4: RESULT "match"), --stop-file <path> (stop waiting when it appears)
  capcut_export.py --compare <video> <preview>                 the preview check on its own (peeak. 1.0.5, 2026-11-21)

The assisted export (default since 2026-11-21: CapCut 9.8.0.4213, Qt 6.2.2, shows UI Automation only its main window,
so nothing inside it can be found or clicked):
1. CapCut not running: it is started. The log says what to do: open the project in CapCut, click the timeline's tab,
   press Export (CapCut's shortcut from its keymap, Ctrl+M here, or the Export button) and Export in its window. Any file
   name and folder are fine.
2. The tool watches where an export can land (the job's export folder, every job folder under FINAL EDITS, Videos,
   Videos\CapCut, Desktop, Downloads, Documents) for a new video, also one made up to 15 minutes before Export was
   pressed, and waits until it stops growing and ffprobe can read it.
3. Its length tells which timeline it is (each CapCut export matched its timeline within 0.033 s on CR-019 v3, and the
   hooks differ by 0.23 s or more). The ffprobe check (1080x1920, 30 fps, sound) must pass; then it is moved to the
   timeline's place under the right name. A video of another timeline of the same project is filed too, so the hooks
   can be exported in a row; a video that matches no timeline is left alone, and so is a failing one.
4. Done when the asked timeline is filed (RESULT ok), or after --timeout with nothing.

Where it goes (BETA 0.05 L1 and cards):
- the job's export folder (folder.export, found under Desktop\MANLY WORKS\FINAL EDITS, or the "Export folder" line in the
  job's _analysis\BRIEF.md); the job's one CapCut project, V1 (R-CAPCUT-03, 2026-11-23): FULL, or once a revision round
  has begun (REVISION\REVISION_R<n>.md there) and FULL already holds the file, REVISION\R<n> (the newest round,
  PR-REVISION-03 step 5); an older job's v<N> >= 2 project -> REVISION\v<N>
- name.files "<Notion name>_H<n>.mp4" (capital H, LOCKED in L1), BODY -> name.body "<Notion name>_body.mp4"; the full Notion
  name comes from BRIEF.md. --name-style project gives "<CapCut project name>_h<n>.mp4", the way the user named their own
  CapCut exports (CR-019 v2, CR-061 v1, CR-059 v5).
- the whole path must fit path.max_chars; an existing file is never replaced without --replace.

How the on-screen driver runs (--drive; CapCut has no command line for this, so the tool works CapCut's own window, the
way a person would):
1. CapCut not running: start it and wait for its home page. Another project open in the editor: stop (unsaved work is the
   user's), unless it is this project. An Export window already open: stop.
2. Home page: open the project by its card. 3. Click the timeline's tab (H1, H2 ... the tab names CapCut shows).
4. Open Export (the title-bar Export button, else CapCut's export shortcut from its keymap, Ctrl+M here).
5. Read where CapCut will write the file; check resolution and frame rate (export.video); click Export.
6. Wait until the file is complete (CapCut's done state, and the file stops growing), close the done message.
7. Check the file with ffprobe: 1080x1920, 30 fps, sound, and the timeline's own length (a wrong timeline shows here),
   then move it to the export folder under the right name. A file that fails the check stays where CapCut wrote it.
Prints one line "RESULT {...}" (ok, path, secs, error, timeline, checks). A log, and on a failure a screenshot and a
UI dump, go to <job>\_edit\export_log.

Read-only towards the CapCut project (only CapCut writes; this tool never edits a project file).
"""
import ctypes, ctypes.wintypes as W, datetime, glob, json, os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    from brain_settings import S
except Exception:
    def S(key, default=None):
        return default

LOCAL = os.environ.get("LOCALAPPDATA", "")
DRAFTS = os.path.join(LOCAL, "CapCut", "User Data", "Projects", "com.lveditor.draft")
CFG = os.path.expanduser(r"~\.claude\manly-config.json")
if os.path.exists(CFG):
    try:
        DRAFTS = json.load(open(CFG, encoding="utf-8-sig")).get("capcut_drafts_dir", DRAFTS)
    except Exception:
        pass
CAPCUT_DIR = os.path.join(LOCAL, "CapCut")
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK"))
import peeak_paths  # noqa: E402  (friends' bug report, 2026-12-01: the job root was the author's Desktop path)
WORKS = peeak_paths.work_root()
MANLY = os.path.dirname(WORKS) if os.path.basename(WORKS).upper() == "GDRIVE CLIPS" else WORKS
FINAL = os.path.join(MANLY, "FINAL EDITS")
FF = glob.glob(os.path.join(LOCAL, "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg_*", "ffmpeg-*", "bin"))
FFPROBE = os.path.join(FF[0], "ffprobe.exe") if FF else "ffprobe"
FFMPEG = os.path.join(FF[0], "ffmpeg.exe") if FF else "ffmpeg"
FPS = S("fps", 30)
MAX_PATH = int(S("path.max_chars", 259) or 259)
NAME_FILES = S("name.files", "<Notion name>_H<n>.mp4")
NAME_BODY = S("name.body", "<Notion name>_body.mp4")
EXPORT_VIDEO = str(S("export.video", "1080x1920_30fps_cfr"))
_m = re.match(r"(\d+)x(\d+)_(\d+)fps", EXPORT_VIDEO)
WANT_W, WANT_H, WANT_FPS = (int(_m.group(1)), int(_m.group(2)), int(_m.group(3))) if _m else (1080, 1920, 30)

# What to look for in CapCut's window. JianYing Pro 5/6 (CapCut's Chinese twin, the same code base) exposed these as UI
# Automation FullDescription values (pyJianYingDraft's controller used them); CapCut 9.8 is expected to match, and the
# first live --probe confirms or corrects them. A capcut_export_ids.json beside this file overrides any entry.
IDS = {
    "home_class": ["HomePage"],                 # the main window's UIA ClassName on the home page
    "edit_class": ["MainWindow"],               # ... in the editor
    "window_name": ["CapCut", "剪映专业版"],
    "draft_card": [["desc", "HomePageDraftTitle:{project}"], ["name", "{project}"]],
    "export_button": [["desc", "MainWindowTitleBarExportBtn"], ["name", "Export"], ["name", "导出"]],
    "export_window": [["name", "Export"], ["name", "导出"]],
    "export_path": [["desc", "ExportPath"]],
    "export_ok": [["desc", "ExportOkBtn"], ["name", "Export"], ["name", "导出"]],
    "export_done": [["desc", "ExportSucceedCloseBtn"], ["name", "Done"], ["name", "Close"], ["name", "关闭"]],
    "resolution": [["desc", "ExportSharpnessInput"]],
    "frame_rate": [["desc", "FrameRateInput"]],
    "timeline_tab": [["name", "{timeline}"]],
}

# ---------------------------------------------------------------- Windows: DPI, windows, input
u32 = ctypes.WinDLL("user32", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
try:
    u32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))      # per-monitor v2: UIA rectangles and the cursor agree
except Exception:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        u32.SetProcessDPIAware()


def capcut_pids():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    pids = set()
    for line in out.splitlines():
        parts = [p.strip().strip('"') for p in line.split('","')]
        if len(parts) > 1 and parts[0].lower().startswith("capcut") and parts[1].isdigit():
            pids.add(int(parts[1]))
    return pids


def capcut_windows():
    """Visible top-level windows of the CapCut processes: [{hwnd, pid, title, class, rect}]."""
    pids, wins = capcut_pids(), []
    if not pids:
        return wins
    Proc = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)

    def cb(h, _):
        pid = W.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value in pids and u32.IsWindowVisible(h):
            n = u32.GetWindowTextLengthW(h)
            b = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(h, b, n + 1)
            c = ctypes.create_unicode_buffer(256)
            u32.GetClassNameW(h, c, 256)
            r = W.RECT()
            u32.GetWindowRect(h, ctypes.byref(r))
            if r.right - r.left > 40 and r.bottom - r.top > 40:
                wins.append({"hwnd": h, "pid": pid.value, "title": b.value, "class": c.value,
                             "rect": [r.left, r.top, r.right, r.bottom], "minimized": bool(u32.IsIconic(h))})
        return True

    u32.EnumWindows(Proc(cb), 0)
    return wins


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("mouseData", W.DWORD), ("dwFlags", W.DWORD), ("time", W.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", W.WORD), ("wScan", W.WORD), ("dwFlags", W.DWORD), ("time", W.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTU(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", W.DWORD), ("u", _INPUTU)]


def _send(*inputs):
    arr = (INPUT * len(inputs))(*inputs)
    u32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def click_at(x, y):
    """A left click at screen pixel (x, y); the pointer goes back where it was."""
    old = W.POINT()
    u32.GetCursorPos(ctypes.byref(old))
    u32.SetCursorPos(int(x), int(y))
    time.sleep(0.05)
    down, up = INPUT(type=0), INPUT(type=0)
    down.u.mi = MOUSEINPUT(0, 0, 0, 0x0002, 0, 0)
    up.u.mi = MOUSEINPUT(0, 0, 0, 0x0004, 0, 0)
    _send(down, up)
    time.sleep(0.05)
    u32.SetCursorPos(old.x, old.y)


VK = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "enter": 0x0D, "esc": 0x1B}


def hotkey(combo):
    """'Ctrl+M' -> key presses."""
    keys = [k.strip().lower() for k in combo.split("+")]
    codes = [VK.get(k, ord(k.upper()) if len(k) == 1 else None) for k in keys]
    if None in codes:
        raise ValueError(f"can't type {combo}")
    seq = []
    for c in codes:
        i = INPUT(type=1)
        i.u.ki = KEYBDINPUT(c, 0, 0, 0, 0)
        seq.append(i)
    for c in reversed(codes):
        i = INPUT(type=1)
        i.u.ki = KEYBDINPUT(c, 0, 0x0002, 0, 0)
        seq.append(i)
    _send(*seq)


def activate(hwnd):
    """Bring a window to the front (needed before clicks and keys reach it)."""
    if u32.IsIconic(hwnd):
        u32.ShowWindow(hwnd, 9)
    fg = u32.GetForegroundWindow()
    me = k32.GetCurrentThreadId()
    other = u32.GetWindowThreadProcessId(fg, None) if fg else 0
    if other and other != me:
        u32.AttachThreadInput(me, other, True)
    u32.SetForegroundWindow(hwnd)
    u32.BringWindowToTop(hwnd)
    if other and other != me:
        u32.AttachThreadInput(me, other, False)
    time.sleep(0.4)
    return u32.GetForegroundWindow() == hwnd


def screenshot(rect, path):
    try:
        from PIL import ImageGrab
        ImageGrab.grab(bbox=tuple(rect), all_screens=True).save(path)
        return path
    except Exception as e:
        return f"(no screenshot: {e})"


# ---------------------------------------------------------------- UI Automation through COM (ctypes, nothing installed)
ole32, oleaut32 = ctypes.OleDLL("ole32"), ctypes.WinDLL("oleaut32")
oleaut32.SysAllocString.restype = ctypes.c_void_p
oleaut32.SysAllocString.argtypes = [ctypes.c_wchar_p]
oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]


class GUID(ctypes.Structure):
    _fields_ = [("Data1", W.DWORD), ("Data2", W.WORD), ("Data3", W.WORD), ("Data4", ctypes.c_ubyte * 8)]

    @classmethod
    def of(cls, s):
        g = cls()
        ole32.CLSIDFromString(ctypes.c_wchar_p(s), ctypes.byref(g))
        return g


class VARIANT(ctypes.Structure):
    class _V(ctypes.Union):
        _fields_ = [("llVal", ctypes.c_longlong), ("lVal", ctypes.c_long), ("bstrVal", ctypes.c_void_p), ("boolVal", ctypes.c_short),
                    ("dblVal", ctypes.c_double), ("parray", ctypes.c_void_p), ("_pad", ctypes.c_byte * 16)]
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort), ("v", _V)]


P = {"rect": 30001, "pid": 30002, "ctype": 30003, "name": 30005, "enabled": 30010, "aid": 30011, "cls": 30012, "help": 30013,
     "hwnd": 30020, "offscreen": 30022, "framework": 30024, "invoke": 30031, "selitem": 30036, "toggle": 30041, "value_ok": 30043,
     "value": 30045, "selected": 30079, "desc": 30159}
CTYPES = {50000: "Button", 50002: "CheckBox", 50003: "ComboBox", 50004: "Edit", 50005: "Hyperlink", 50006: "Image",
          50007: "ListItem", 50008: "List", 50009: "Menu", 50011: "MenuItem", 50012: "ProgressBar", 50013: "RadioButton",
          50014: "ScrollBar", 50015: "Slider", 50016: "Spinner", 50018: "Tab", 50019: "TabItem", 50020: "Text",
          50021: "ToolBar", 50022: "ToolTip", 50023: "Tree", 50024: "TreeItem", 50025: "Custom", 50026: "Group",
          50030: "Document", 50031: "SplitButton", 50032: "Window", 50033: "Pane", 50037: "TitleBar"}
IID_INVOKE = "{FB377FBE-8EA6-46D5-9C73-6499642D3059}"
IID_SELITEM = "{A8EFA66A-0FDA-421A-9194-38021F3578EA}"


def vcall(obj, idx, *args, argtypes=()):
    vtbl = ctypes.cast(ctypes.c_void_p(obj), ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(vtbl[idx])(ctypes.c_void_p(obj), *args)


def release(obj):
    if obj:
        vcall(obj, 2)


def _sa_doubles(psa):
    lb, ub, data = ctypes.c_long(), ctypes.c_long(), ctypes.c_void_p()
    oleaut32.SafeArrayGetLBound(ctypes.c_void_p(psa), 1, ctypes.byref(lb))
    oleaut32.SafeArrayGetUBound(ctypes.c_void_p(psa), 1, ctypes.byref(ub))
    n = ub.value - lb.value + 1
    if n <= 0:
        return []
    oleaut32.SafeArrayAccessData(ctypes.c_void_p(psa), ctypes.byref(data))
    vals = list((ctypes.c_double * n).from_address(data.value))
    oleaut32.SafeArrayUnaccessData(ctypes.c_void_p(psa))
    return vals


class UIA:
    def __init__(self):
        try:
            ole32.CoInitializeEx(None, 0)                       # multithreaded apartment
        except OSError:
            pass
        self.p = ctypes.c_void_p()
        ole32.CoCreateInstance(ctypes.byref(GUID.of("{FF48DBA4-60EF-4201-AA87-54103EEF594E}")), None, 1,
                               ctypes.byref(GUID.of("{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}")), ctypes.byref(self.p))
        w = ctypes.c_void_p()
        vcall(self.p.value, 16, ctypes.byref(w), argtypes=(ctypes.POINTER(ctypes.c_void_p),))   # RawViewWalker
        self.walker = w.value

    def from_hwnd(self, hwnd):
        out = ctypes.c_void_p()
        hr = vcall(self.p.value, 6, W.HWND(hwnd), ctypes.byref(out), argtypes=(W.HWND, ctypes.POINTER(ctypes.c_void_p)))
        return out.value if hr >= 0 else None

    def prop(self, el, key):
        v = VARIANT()
        hr = vcall(el, 10, ctypes.c_int(P[key]), ctypes.byref(v), argtypes=(ctypes.c_int, ctypes.POINTER(VARIANT)))
        if hr < 0:
            return None
        try:
            vt = v.vt
            if vt == 8:
                return ctypes.wstring_at(v.v.bstrVal) if v.v.bstrVal else ""
            if vt == 3:
                return v.v.lVal
            if vt == 11:
                return v.v.boolVal != 0
            if vt == 5:
                return v.v.dblVal
            if vt == 0x2005:
                return [round(x) for x in _sa_doubles(v.v.parray)]
            return None
        finally:
            oleaut32.VariantClear(ctypes.byref(v))

    def first_child(self, el):
        out = ctypes.c_void_p()
        hr = vcall(self.walker, 4, ctypes.c_void_p(el), ctypes.byref(out), argtypes=(ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)))
        return out.value if hr >= 0 and out.value else None

    def next_sibling(self, el):
        out = ctypes.c_void_p()
        hr = vcall(self.walker, 6, ctypes.c_void_p(el), ctypes.byref(out), argtypes=(ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)))
        return out.value if hr >= 0 and out.value else None

    def info(self, el):
        r = self.prop(el, "rect") or [0, 0, 0, 0]
        ct = self.prop(el, "ctype")
        return {"name": self.prop(el, "name") or "", "desc": self.prop(el, "desc") or "", "help": self.prop(el, "help") or "",
                "aid": self.prop(el, "aid") or "", "cls": self.prop(el, "cls") or "", "type": CTYPES.get(ct, ct),
                "rect": [r[0], r[1], r[0] + r[2], r[1] + r[3]] if len(r) == 4 else r, "offscreen": bool(self.prop(el, "offscreen"))}

    def walk(self, root, max_nodes=6000, max_depth=60, keep=None, fields=None):
        """Every element under root: [(info, depth, path)]; elements for which keep(info) is true are returned with their
        pointer (the caller releases them), all others are released as the walk goes. fields: read only these properties
        per element (a search reads one, which is many times faster than the full info)."""
        out, kept, count = [], [], [0]

        def rec(el, depth, path):
            if count[0] >= max_nodes:
                return
            count[0] += 1
            inf = {f: (self.prop(el, f) or "") for f in fields} if fields else self.info(el)
            out.append((inf, depth, path))
            hold = bool(keep and keep(inf))
            if hold:
                kept.append((el, inf))
            if depth < max_depth:
                ch, i = self.first_child(el), 0
                while ch and count[0] < max_nodes:
                    nxt = self.next_sibling(ch)
                    rec(ch, depth + 1, path + [i])
                    ch, i = nxt, i + 1
            if not hold and depth > 0:
                release(el)

        rec(root, 0, [])
        return out, kept

    def pattern(self, el, pid, iid):
        out = ctypes.c_void_p()
        hr = vcall(el, 14, ctypes.c_int(pid), ctypes.byref(GUID.of(iid)), ctypes.byref(out),
                   argtypes=(ctypes.c_int, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)))
        return out.value if hr >= 0 and out.value else None

    def invoke(self, el):
        p = self.pattern(el, 10000, IID_INVOKE)
        if not p:
            return False
        try:
            return vcall(p, 3) >= 0
        finally:
            release(p)

    def select(self, el):
        p = self.pattern(el, 10010, IID_SELITEM)
        if not p:
            return False
        try:
            return vcall(p, 3) >= 0
        finally:
            release(p)


# ---------------------------------------------------------------- the job: names and folders
def find_project(arg):
    if os.path.isdir(arg):
        return os.path.abspath(arg).rstrip("\\/")
    p = os.path.join(DRAFTS, arg)
    if os.path.isdir(p):
        return p
    raise SystemExit(f"project not found: {arg}")


def timelines(proj):
    """[(name, id, seconds)] in project order, from the file CapCut loads."""
    pj = json.load(open(os.path.join(proj, "Timelines", "project.json"), encoding="utf-8"))
    out = []
    for t in pj["timelines"]:
        if t.get("is_marked_delete"):
            continue
        for fn in ("draft_content.json", "draft_info.json"):
            f = os.path.join(proj, "Timelines", t["id"], fn)
            if os.path.isfile(f):
                d = json.load(open(f, encoding="utf-8"))
                out.append((t.get("name") or t["id"][:8], t["id"], d.get("duration", 0) / 1e6))
                break
    return out


def job_key(project_name):
    m = re.match(r"^(\S+ \d+_[A-Za-z]+-\d+|\S+_[A-Za-z]+-\d+)", project_name)
    return m.group(1) if m else None


def job_folder(project_name, given=None):
    if given:
        return given
    key = job_key(project_name)
    if not key or not os.path.isdir(WORKS):
        return None
    cands = [os.path.join(WORKS, d) for d in os.listdir(WORKS)] + peeak_paths.job_dirs()     # month folders too
    hits = list({os.path.normcase(p): p for p in cands if os.path.isdir(p)
                 and (os.path.basename(p) == key or os.path.basename(p).startswith(key + " "))}.values())
    hits.sort(key=lambda p: (os.path.basename(p) != key, -os.path.getmtime(p)))
    return hits[0] if hits else None


def brief_lines(job):
    f = os.path.join(job or "", "_analysis", "BRIEF.md")
    return open(f, encoding="utf-8").read().splitlines() if job and os.path.isfile(f) else []


def notion_name(job):
    for l in brief_lines(job):
        m = re.search(r"Full Notion name[^:]*:\s*(?:\*\*)?\s*`?(.+?)`?\s*$", l)
        if m and m.group(1).strip():
            return m.group(1).strip().strip("*").strip()
    return None


def export_root(project_name, job):
    """The job's folder.export: the brief's Export folder line, else the one found under FINAL EDITS, else a new one."""
    for l in brief_lines(job):
        m = re.search(r"Export folder:\s*(?:\*\*)?\s*`?(.+?)`?\s*(\(|$)", l)
        if m:
            p = m.group(1).strip().rstrip("\\/")
            p = re.sub(r"[\\/]FULL$", "", p)
            if not os.path.isabs(p):
                p = os.path.join(os.path.expanduser("~"), p)
            if os.path.isdir(p):
                return p, "brief"
    key = job_key(project_name)
    hits = []
    if key and os.path.isdir(FINAL):
        for month in os.listdir(FINAL):
            mp = os.path.join(FINAL, month)
            if not os.path.isdir(mp):
                continue
            if month == key or month.startswith(key + " "):
                hits.append(mp)
            for d in os.listdir(mp):
                if (d == key or d.startswith(key + " ")) and os.path.isdir(os.path.join(mp, d)):
                    hits.append(os.path.join(mp, d))
    if hits:
        hits.sort(key=lambda p: (os.path.basename(p) != key, -os.path.getmtime(p)))
        return hits[0], "found"
    now = datetime.date.today()
    return os.path.join(FINAL, f"{now.strftime('%b').upper()} WORKS {now.year}", key or project_name), "new"


def destination(project_name, tl_name, job, style="files", to_folder=None):
    m = re.search(r" v(\d+)$", project_name)
    ver = int(m.group(1)) if m else 1
    root, how = export_root(project_name, job)
    hm = re.fullmatch(r"[Hh](\d+)", tl_name)
    if style == "project":
        fname = f"{project_name}_h{hm.group(1)}.mp4" if hm else f"{project_name}_{tl_name.lower()}.mp4"
    else:
        nn = notion_name(job)
        if not nn:
            raise SystemExit(f"no full Notion name in {os.path.join(job or '?', '_analysis', 'BRIEF.md')}: add it, or use --name-style project")
        if hm:
            fname = NAME_FILES.replace("<Notion name>", nn).replace("<n>", hm.group(1))
        elif tl_name.upper() == "BODY":
            fname = NAME_BODY.replace("<Notion name>", nn)
        else:
            fname = f"{nn}_{tl_name}.mp4"
    if to_folder:
        folder = to_folder
    elif ver >= 2:                     # an older job's v2+ project (before 2026-11-23)
        folder = os.path.join(root, "REVISION", f"v{ver}")
    else:                              # V1: FULL first, then the newest revision round's folder
        rounds = []
        for f in glob.glob(os.path.join(root, "REVISION", "REVISION_R*.md")):
            m2 = re.search(r"REVISION_R(\d+)\.md$", f, re.I)
            if m2:
                rounds.append(int(m2.group(1)))
        folder = os.path.join(root, "FULL")
        if rounds and os.path.isfile(os.path.join(folder, fname)):
            folder = os.path.join(root, "REVISION", f"R{max(rounds)}")
    return {"version": ver, "root": root, "root_how": how, "folder": folder, "file": fname, "path": os.path.join(folder, fname)}


def long_path(p):
    p = os.path.abspath(p)
    return p if p.startswith("\\\\?\\") else "\\\\?\\" + p



def move_when_free(src, dst, timeout=180, log=None):
    """Move CapCut's finished export into place, waiting while CapCut (or a player) still holds it (2026-11-23: CR-052 H1's
    move hit WinError 32 and crashed, leaving a copy beside the original). Waits until the size stops changing, then retries
    the rename on PermissionError for up to `timeout` s; a cross-volume move copies first and keeps retrying the unlink of
    the source, so a held source never leaves the job half-filed. Raises the last error if the file stays held."""
    s, d = long_path(src), long_path(dst)
    t_end, last, last_size, warned = time.time() + timeout, None, -1, False
    while True:
        try:
            size = os.path.getsize(s)
        except OSError:
            size = -2
        if size == last_size and size >= 0:
            try:
                os.replace(s, d)                      # same volume: atomic rename
                return
            except OSError as e:
                if getattr(e, "winerror", None) == 17 or getattr(e, "errno", None) == 18:   # another drive
                    if not os.path.exists(d) or os.path.getsize(d) != size:
                        shutil.copy2(s, d)
                    try:
                        os.remove(s)
                        return
                    except PermissionError as e2:
                        last = e2
                else:
                    last = e
        last_size = size
        if time.time() > t_end:
            raise last or PermissionError(f"{src} is still in use")
        if log and not warned and last is not None:
            log(f"  {os.path.basename(src)} is still open in another program: waiting to move it")
            warned = True
        time.sleep(1.5)

def locked_project():
    """The project CapCut has open (CapCut puts a .locked file in it)."""
    if not os.path.isdir(DRAFTS):
        return None
    for d in os.listdir(DRAFTS):
        if os.path.exists(os.path.join(DRAFTS, d, ".locked")):
            return d
    return None


def export_hotkey():
    """CapCut's export shortcut from its keymap (Config\\Shortcut\\combined.json), else Ctrl+M (this PC's)."""
    f = os.path.join(CAPCUT_DIR, "User Data", "Config", "Shortcut", "combined.json")
    try:
        m = re.search(r'"exportVideo"\s*:\s*\[\s*"([^"]+)"', open(f, encoding="utf-8").read())
        return m.group(1) if m else "Ctrl+M"
    except Exception:
        return "Ctrl+M"


def start_capcut(exe):
    """Start CapCut on its own, outside the run that asked for it (2026-12-04): peeak. runs Claude and its tools in a job
    object that ends with the run (peeak_proc.py in PEEAK), and a CapCut started inside it closed when the run ended. It breaks
    away from the job; where a job doesn't allow that, Explorer starts it (Explorer's children are in no run's job)."""
    try:
        subprocess.Popen([exe], close_fds=True, creationflags=0x01000000 | 0x00000008)   # breakaway from job | detached
    except OSError:
        subprocess.Popen(["explorer.exe", exe], close_fds=True)


def capcut_exe():
    c = os.path.join(CAPCUT_DIR, "Apps", "CapCut.exe")
    if os.path.isfile(c):
        return c
    vers = sorted(glob.glob(os.path.join(CAPCUT_DIR, "Apps", "*", "CapCut.exe")))
    return vers[-1] if vers else None


def probe_media(path):
    r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,avg_frame_rate",
                        "-show_entries", "format=duration", "-of", "json", path], capture_output=True, text=True)
    try:
        j = json.loads(r.stdout or "{}")
    except Exception:
        return None
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in j.get("streams", []) if s.get("codec_type") == "audio"), None)
    if not v:
        return None
    def fr(x):
        try:
            n, d = x.split("/")
            return float(n) / float(d) if float(d) else 0
        except Exception:
            return 0
    return {"width": v.get("width"), "height": v.get("height"), "fps": round(fr(v.get("avg_frame_rate") or v.get("r_frame_rate") or "0/1"), 3),
            "codec": v.get("codec_name"), "audio": bool(a), "duration": round(float(j.get("format", {}).get("duration") or 0), 3)}


def check_file(path, tl_name, tls):
    """ffprobe against export.video and the timeline's own length. Returns (ok, checks, problems)."""
    m = probe_media(path)
    if not m:
        return False, None, ["ffprobe can't read the file"]
    want = dict((n, s) for n, _, s in tls)
    exp = want.get(tl_name)
    probs = []
    if (m["width"], m["height"]) != (WANT_W, WANT_H):
        probs.append(f"size {m['width']}x{m['height']}, not {WANT_W}x{WANT_H} (export.video)")
    if abs(m["fps"] - WANT_FPS) > 0.01:
        probs.append(f"{m['fps']} fps, not {WANT_FPS} (export.video)")
    if not m["audio"]:
        probs.append("no sound")
    if exp is not None and abs(m["duration"] - exp) > 2.0 / FPS + 0.05:
        near = min(want.items(), key=lambda kv: abs(kv[1] - m["duration"]))
        probs.append(f"{m['duration']:.3f} s long; {tl_name} is {exp:.3f} s" + (f" (it matches {near[0]}: the wrong timeline was exported)" if near[0] != tl_name and abs(near[1] - m["duration"]) <= 2.0 / FPS + 0.05 else ""))
    return not probs, dict(m, expected_s=exp), probs


# ---------------------------------------------------------------- CapCut, on screen
class CapCut:
    def __init__(self, ids, log):
        self.ids, self.log, self.uia = ids, log, UIA()

    def main_window(self):
        """(state, window, root element): state home | edit | export | other | None."""
        wins = capcut_windows()
        if not wins:
            return None, None, None
        best = None
        for w in sorted(wins, key=lambda w: -(w["rect"][2] - w["rect"][0]) * (w["rect"][3] - w["rect"][1])):
            el = self.uia.from_hwnd(w["hwnd"])
            if not el:
                continue
            cls, name = self.uia.prop(el, "cls") or "", self.uia.prop(el, "name") or ""
            w.update(uia_class=cls, uia_name=name)
            # export_window holds [kind, value] pairs like the other ids (a plain name also works); 2026-11-20 fix: it
            # was read as plain names, so the first look at CapCut's window failed with "'list' has no attribute 'lower'"
            names = [e[1] if isinstance(e, (list, tuple)) else e for e in self.ids["export_window"]]
            if name and any(str(n).lower() == name.lower() for n in names):
                return "export", w, el
            st = "home" if any(k.lower() in cls.lower() for k in self.ids["home_class"]) else \
                 "edit" if any(k.lower() in cls.lower() for k in self.ids["edit_class"]) else None
            if st and not best:
                best = (st, w, el)
                continue
            release(el)
        if best:
            return best
        w = max(wins, key=lambda w: (w["rect"][2] - w["rect"][0]) * (w["rect"][3] - w["rect"][1]))
        return "other", w, self.uia.from_hwnd(w["hwnd"])

    def find(self, root, key, fmt, want_visible=True, prefer=None, max_nodes=6000):
        """Elements under root matching IDS[key] (first rule that hits): [(ptr, info)]."""
        for kind, pat in self.ids[key]:
            val = pat.format(**fmt)
            _, kept = self.uia.walk(root, max_nodes=max_nodes, fields=(kind,), keep=lambda inf, k=kind, v=val: inf.get(k, "") == v)
            full = []
            for el, _ in kept:
                inf = self.uia.info(el)
                if not want_visible or (not inf["offscreen"] and inf["rect"][2] > inf["rect"][0]):
                    full.append((el, inf))
                else:
                    release(el)
            kept = full
            if kept:
                if prefer:
                    kept.sort(key=prefer)
                for el, inf in kept[1:]:
                    release(el)
                self.log(f"  found {key} by {kind} = {val!r}: {kept[0][1]['type']} at {kept[0][1]['rect']}")
                return kept[:1]
        return []

    def click(self, el, inf, hwnd):
        activate(hwnd)
        r = inf["rect"]
        if r[2] > r[0] and r[3] > r[1]:
            click_at((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
            return "mouse"
        return "invoke" if self.uia.invoke(el) else "none"

    def wait(self, test, timeout, every=0.5):
        t0 = time.time()
        while time.time() - t0 < timeout:
            v = test()
            if v:
                return v
            time.sleep(every)
        return None

    def find_on_home(self, key, fmt, timeout=60, every=2):
        """Wait for an element on the home page: CapCut shows its home window seconds before the page inside it is loaded
        and visible to UI Automation (2026-11-21, CR-019 v3: 18 s after launch UIA saw only the empty HomeWindow, and a
        single look reported the project missing). Re-reads the window each time. Returns ([(el, info)], window, root) or
        ([], window, root) after the timeout, or None when CapCut leaves the home page."""
        t0, last = time.time(), (None, None)
        while True:
            st, win, root = self.main_window()
            if st != "home":
                return None
            hit = self.find(root, key, fmt)
            if hit or time.time() - t0 >= timeout:
                if not hit:
                    self.log(f"  {key} not found on the home page after {time.time() - t0:.0f} s")
                return hit, win, root
            release(root)
            time.sleep(every)


def probe(project=None, timeline=None, out=None):
    """Read-only dump of what UI Automation sees in CapCut's windows."""
    wins = capcut_windows()
    if not wins:
        print("CapCut is not running: open it (and the project) and run --probe again. Nothing was started or changed.")
        return 1
    uia = UIA()
    dump, summary = {"made": time.strftime("%Y-%m-%d %H:%M:%S"), "windows": []}, []
    names = {"project": project or "", "timeline": timeline or ""}
    tl_names = [n for n, _, _ in timelines(find_project(project))] if project else []
    for w in wins:
        el = uia.from_hwnd(w["hwnd"])
        if not el:
            continue
        nodes, _ = uia.walk(el)
        dump["windows"].append({"window": w, "nodes": [{"depth": d, "path": p, **inf} for inf, d, p in nodes]})
        named = [inf for inf, _, _ in nodes if inf["name"] or inf["desc"] or inf["aid"]]
        summary.append(f"window {w['title']!r} class {w['class']!r} uia {nodes[0][0]['cls']!r} / {nodes[0][0]['name']!r}: "
                       f"{len(nodes)} elements, {len(named)} with a name, description or id")
        def hits(pred):
            return [i for i, _, _ in nodes if pred(i)]
        for label, pred in [
            ("Export button", lambda i: "export" in (i["name"] + i["desc"] + i["aid"]).lower() or "导出" in i["name"]),
            ("timeline tabs", lambda i: i["name"] in tl_names and i["name"]),
            ("project card", lambda i: bool(project) and (project in i["name"] or project in i["desc"])),
            ("HomePage ids", lambda i: i["desc"].startswith("HomePage")),
            ("descriptions", lambda i: bool(i["desc"]))]:
            h = hits(pred)
            summary.append(f"  {label}: {len(h)}" + "".join(f"\n    {i['type']} name={i['name']!r} desc={i['desc']!r} aid={i['aid']!r} rect={i['rect']}" for i in h[:12]))
        release(el)
    out = out or os.path.join(os.environ.get("TEMP", HERE), f"capcut_probe_{time.strftime('%Y%m%d_%H%M%S')}.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(dump, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n".join(summary))
    print("probe saved:", out)
    return 0


def export(project_dir, tl_name, args, logf):
    t0 = time.time()
    pname = os.path.basename(project_dir)
    log_lines = []

    def log(s):
        line = f"{time.strftime('%H:%M:%S')} {s}"
        log_lines.append(line)
        print(line, flush=True)
        if logf:
            with open(logf, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")

    tls = timelines(project_dir)
    if tl_name not in [n for n, _, _ in tls]:
        return {"ok": False, "error": f"no timeline {tl_name} (the project has {', '.join(n for n, _, _ in tls)})"}
    job = job_folder(pname, args.get("job"))
    dest = destination(pname, tl_name, job, args.get("style", "files"), args.get("to_folder"))
    res = {"ok": False, "path": None, "secs": 0, "error": None, "timeline": tl_name, "project": pname, "destination": dest["path"]}
    if len(dest["path"]) > MAX_PATH:
        res["error"] = f"the export path is {len(dest['path'])} characters, over path.max_chars ({MAX_PATH})"
        return res
    if os.path.exists(long_path(dest["path"])) and not args.get("replace"):
        res["error"] = f"{dest['path']} exists already: not replaced (use --replace, or rename it first)"
        return res
    ids = IDS
    cc = CapCut(ids, log)
    log(f"export {pname} / {tl_name} -> {dest['path']}")
    # 1. CapCut running, on this project
    st, win, root = cc.main_window()
    if st is None:
        exe = capcut_exe()
        if not exe:
            res["error"] = "CapCut is not running and CapCut.exe wasn't found"
            return res
        log(f"  starting CapCut: {exe}")
        start_capcut(exe)
        got = cc.wait(lambda: (lambda r: r if r[0] in ("home", "edit") else None)(cc.main_window()), 120, 2)
        if not got:
            res["error"] = "CapCut didn't show its home page within 2 minutes"
            return res
        st, win, root = got
        time.sleep(3)
    if st == "export":
        res["error"] = "an Export window is already open in CapCut: finish or close it, then press Export again"
        return res
    if st == "other":
        res["error"] = f"CapCut shows a window this tool doesn't know ({win['title']!r}): close it, then press Export again"
        return fail(res, cc, win, job, log)
    lk = locked_project()
    if st == "edit" and lk and lk != pname:
        res["error"] = f"CapCut has another project open ({lk}): save and close it (or open {pname}), then press Export again"
        return res
    if st == "home":
        log("  home page: waiting for the project's card")
        got = cc.find_on_home("draft_card", {"project": pname, "timeline": tl_name}, timeout=float(args.get("home_wait") or 60))
        if got is None:
            res["error"] = f"CapCut left its home page before {pname}'s card could be opened: open {pname} in CapCut, then press Export again"
            return fail(res, cc, cc.main_window()[1] or win, job, log)
        card, win, root = got
        if not card:
            res["error"] = (f"{pname} isn't on CapCut's home page after a minute (it may be further down the list: scroll to it or "
                            f"open it in CapCut), then press Export again")
            return fail(res, cc, win, job, log)
        log("  home page: opening the project")
        el, inf = card[0]
        how = cc.click(el, inf, win["hwnd"])
        release(el)
        log(f"  opened the card ({how})")
        got = cc.wait(lambda: (lambda r: r if r[0] == "edit" else None)(cc.main_window()), 120, 2)
        if not got or locked_project() not in (pname, None):
            res["error"] = f"CapCut didn't open {pname} in the editor"
            return fail(res, cc, win, job, log)
        st, win, root = got
        time.sleep(5)                                       # the timeline and preview finish loading
    # 2. the timeline
    activate(win["hwnd"])
    tab = cc.find(root, "timeline_tab", {"project": pname, "timeline": tl_name},
                  prefer=lambda kv: (kv[1]["type"] not in ("TabItem", "Button", "Text", "ListItem"), -kv[1]["rect"][1]))
    if not tab and len(tls) > 1:
        res["error"] = f"couldn't find the {tl_name} tab in CapCut's timeline: click it yourself, then press Export again"
        return fail(res, cc, win, job, log)
    if tab:
        el, inf = tab[0]
        how = cc.click(el, inf, win["hwnd"])
        sel = cc.uia.prop(el, "selected")
        release(el)
        log(f"  timeline tab {tl_name} clicked ({how}){'; selected' if sel else ''}")
        time.sleep(2)
    # 3. Export
    btn = cc.find(root, "export_button", {"project": pname, "timeline": tl_name}, prefer=lambda kv: kv[1]["rect"][1])
    if btn:
        el, inf = btn[0]
        log(f"  Export button ({cc.click(el, inf, win['hwnd'])})")
        release(el)
    else:
        hk = export_hotkey()
        activate(win["hwnd"])
        hotkey(hk)
        log(f"  no Export button found: pressed {hk}")
    got = cc.wait(lambda: (lambda r: r if r[0] == "export" else None)(cc.main_window()), 30, 1)
    ex_root, ex_win = (got[2], got[1]) if got else (root, win)    # the dialog may live inside the main window instead
    okb = cc.find(ex_root, "export_ok", {"project": pname, "timeline": tl_name}, prefer=lambda kv: -kv[1]["rect"][3])
    if not okb:
        res["error"] = "CapCut's export window didn't open (or its Export button wasn't found)"
        return fail(res, cc, ex_win, job, log)
    # 4. where CapCut will write, and its settings
    out_hint = None
    pth = cc.find(ex_root, "export_path", {"project": pname, "timeline": tl_name}, want_visible=False)
    if pth:
        el, inf = pth[0]
        nodes, _ = cc.uia.walk(el, max_nodes=40, max_depth=3)
        cands = [i["desc"] or i["name"] for i, _, _ in nodes if re.match(r"^[A-Za-z]:[\\/]", (i["desc"] or i["name"] or ""))]
        out_hint = cands[0] if cands else None
        release(el)
    log(f"  CapCut writes to: {out_hint or '(not readable: watching the likely folders)'}")
    for key in ("resolution", "frame_rate"):
        f = cc.find(ex_root, key, {"project": pname, "timeline": tl_name}, want_visible=False)
        if f:
            el, inf = f[0]
            log(f"  {key}: {inf['name'] or inf['desc']!r}")
            release(el)
    folders = []
    if out_hint:
        folders.append(out_hint if os.path.isdir(out_hint) else os.path.dirname(out_hint))
    folders += [dest["folder"], os.path.join(dest["root"], "FULL"), os.path.join(os.path.expanduser("~"), "Videos"),
                os.path.join(os.path.expanduser("~"), "Videos", "CapCut"), os.path.join(CAPCUT_DIR, "Videos"),
                os.path.join(os.path.expanduser("~"), "Desktop"), os.path.join(os.path.expanduser("~"), "Documents")]
    folders = [f for i, f in enumerate(folders) if f and os.path.isdir(f) and f not in folders[:i]]
    before = {f: {n: os.path.getmtime(os.path.join(f, n)) for n in os.listdir(f) if n.lower().endswith(".mp4")} for f in folders}
    started = time.time()
    el, inf = okb[0]
    log(f"  Export ({cc.click(el, inf, ex_win['hwnd'])})")
    release(el)
    # 5. wait for the file
    def new_file():
        for f in folders:
            for n in os.listdir(f):
                p = os.path.join(f, n)
                if n.lower().endswith(".mp4") and (n not in before[f] or os.path.getmtime(p) > before[f][n] + 1) and os.path.getmtime(p) >= started - 2:
                    return p
        return None
    timeout = float(args.get("timeout") or 1800)
    found, last, stable, done_seen, n = None, -1, 0, False, 0
    while time.time() - started < timeout:
        time.sleep(2)
        n += 1
        found = found or new_file()
        if n % 2 == 0 and not done_seen:            # CapCut's done message, looked for in the export window only
            d = cc.find(ex_root, "export_done", {"project": pname, "timeline": tl_name}, max_nodes=1500)
            if d:
                done_seen = True
                for e, _ in d:
                    release(e)
        if found:
            sz = os.path.getsize(found)
            stable = stable + 1 if sz == last and sz > 0 else 0
            last = sz
            if (done_seen and stable >= 1) or stable >= 5:
                break
    else:
        res["error"] = f"the export didn't finish within {int(timeout)} s" + (f" ({found} is still growing)" if found else " (no new file appeared)")
        st2, w2, r2 = cc.main_window()
        return fail(res, cc, w2 or win, job, log)
    log(f"  CapCut wrote {found} ({os.path.getsize(found) / 1e6:.0f} MB) in {time.time() - started:.0f} s")
    # close the done message
    d = cc.find(ex_root, "export_done", {"project": pname, "timeline": tl_name}, max_nodes=1500)
    if d:
        el, inf = d[0]
        log(f"  closed CapCut's done message ({cc.click(el, inf, ex_win['hwnd'])})")
        release(el)
    # 6. check, then move into place
    ok, checks, probs = check_file(found, tl_name, tls)
    res["checks"], res["exported_by_capcut"] = checks, found
    if not ok:
        res["error"] = "the export failed the check: " + "; ".join(probs) + f". It stays where CapCut wrote it: {found}"
        log("  " + res["error"])
        return res
    os.makedirs(long_path(dest["folder"]), exist_ok=True)
    if os.path.normcase(os.path.abspath(found)) != os.path.normcase(os.path.abspath(dest["path"])):
        if os.path.exists(long_path(dest["path"])):
            if not args.get("replace"):
                res["error"] = f"{dest['path']} appeared meanwhile: not replaced; the export is at {found}"
                return res
            move_when_free(found, dest["path"], log=log)
        else:
            move_when_free(found, dest["path"], log=log)
    res.update(ok=True, path=dest["path"], secs=round(time.time() - t0, 1))
    log(f"  done: {dest['path']} ({checks['width']}x{checks['height']}, {checks['fps']} fps, {checks['duration']} s, "
        f"{checks['codec']}{', sound' if checks['audio'] else ''})")
    return res


# ---------------------------------------------------------------- assisted export (the default since 2026-11-21)
# CapCut 9.8.0.4213 (Qt 6.2.2) shows Windows UI Automation only its main window, no children, so the on-screen driver
# above can't open a project, pick a tab or press Export (probes 2026-11-21, CR-019). The assisted export splits the
# job: the user exports in CapCut (any name, any folder), this tool finds the new video, checks it and files it.
VIDEO_EXT = (".mp4", ".mov")
ASSIST_GRACE_S = 900            # a video exported up to 15 minutes before Export was pressed is still taken


def watch_folders(dest_root):
    """[(folder, depth)] where a CapCut export can land: the job's export folder, every job folder under FINAL EDITS
    (CapCut reopens its last export folder, which may be another job's), and the usual user folders."""
    home = os.path.expanduser("~")
    out = [(dest_root, 4), (FINAL, 4)]
    for sub in ("Videos", os.path.join("Videos", "CapCut"), "Desktop", "Downloads", "Documents"):
        out.append((os.path.join(home, sub), 1))
    seen, uniq = set(), []
    for f, d in out:
        k = os.path.normcase(os.path.abspath(f))
        if os.path.isdir(f) and k not in seen:
            seen.add(k)
            uniq.append((f, d))
    return uniq


def recent_videos(folders, since):
    """{path: (size, mtime)} of videos changed since `since` (seconds) under the folders, each to its depth."""
    found = {}

    def scan(d, depth):
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            if depth > 0 and not e.name.startswith(("_", ".")):
                                scan(e.path, depth - 1)
                        elif e.name.lower().endswith(VIDEO_EXT):
                            st = e.stat()
                            if st.st_mtime >= since:
                                found[e.path] = (st.st_size, st.st_mtime)
                    except OSError:
                        pass
        except OSError:
            pass
    for f, depth in folders:
        scan(f, depth)
    return found


# ---------- the export against peeak.'s preview (2026-11-21: "fix the issue with the exporting in peeak.") ----------
# CR-007 v2: CapCut showed an older H2/H3 than the project files ("the project in capcut is not updated there for h2 and h3"),
# and an older version has the same length, so the length check can't see it. Both videos are decoded once at 2 fps to
# 36x64 grey and compared sample by sample. Calibrated 2026-11-21: exports that match their preview stayed under 0.035
# (CR-019 v3, CR-059 v5, CR-061 v1); an older version reached 0.13-0.28 where it changed. CapCut's zoom animations, which
# the preview doesn't draw, also reach 0.08-0.13, so a difference is shown to the user (side by side), never blocks filing.
CMP_W, CMP_H, CMP_RATE, CMP_FLAG = 36, 64, 2, 0.06


def _grey(path):
    import numpy as np
    r = subprocess.run([FFMPEG, "-v", "error", "-i", path, "-an", "-vf", f"fps={CMP_RATE},scale={CMP_W}:{CMP_H}:flags=area,format=gray",
                        "-f", "rawvideo", "-"], capture_output=True, creationflags=0x08000000)
    a = np.frombuffer(r.stdout, np.uint8)
    a = a[: len(a) // (CMP_W * CMP_H) * CMP_W * CMP_H].reshape(-1, CMP_H, CMP_W).astype(np.float32)
    if len(a):
        a = (a[:, :, :-2] + 2 * a[:, :, 1:-1] + a[:, :, 2:]) / 4            # a light blur: compression and scaling noise out
        a = (a[:, :-2, :] + 2 * a[:, 1:-1, :] + a[:, 2:, :]) / 4
    return a


def _tc(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def compare_preview(video, preview, outdir, tl_name, log=print):
    """{"ok", "checked", "worst", "moments": [{"t", "tc", "score", "image"}]} for an export against peeak.'s preview."""
    try:
        a, b = _grey(video), _grey(preview)
    except Exception as e:
        return {"ok": None, "error": f"compare failed: {e}"}
    n = min(len(a), len(b))
    if not n:
        return {"ok": None, "error": "compare failed: nothing decoded"}
    import numpy as np
    s = np.abs(a[:n] - b[:n]).mean(axis=(1, 2)) / 255
    runs, cur = [], None
    for i, x in enumerate(s):                     # neighbouring flagged samples are one moment, shown at its peak
        if x > CMP_FLAG:
            if cur and i - cur[1] <= 2:
                cur[1] = i
                if x > s[cur[2]]:
                    cur[2] = i
            else:
                cur = [i, i, i]
                runs.append(cur)
    runs.sort(key=lambda r: -float(s[r[2]]))
    moments = []
    for r0, r1, pk in runs[:4]:
        t = pk / CMP_RATE
        img = None
        if outdir:
            img = os.path.join(outdir, f"compare_{tl_name}_{time.strftime('%H%M%S')}_{int(t * 10):05d}.png")
            subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", video, "-ss", f"{t:.2f}", "-i", preview, "-frames:v", "1",
                            "-filter_complex", "[0:v]scale=360:640[a];[1:v]scale=360:640[b];[a][b]hstack=2", img],
                           capture_output=True, creationflags=0x08000000)
            img = img if os.path.isfile(img) else None
        moments.append({"t": round(t, 1), "tc": _tc(t), "from": round(r0 / CMP_RATE, 1), "to": round(r1 / CMP_RATE, 1),
                        "score": round(float(s[pk]), 3), "image": img})
    moments.sort(key=lambda m: m["t"])
    res = {"ok": not moments, "checked": int(n), "worst": round(float(s.max()), 3), "moments": moments}
    log(f"  against peeak.'s preview: {'the same picture' if not moments else 'different at ' + ', '.join(m['tc'] for m in moments)}"
        f" ({n} moments checked, worst {res['worst']:.3f})")
    return res


def stale_in_capcut(project_dir):
    """(opened, changed) when CapCut opened the project before a tool last wrote it (CapCut then shows the older copy),
    else None. CapCut puts .locked in a project it has open and never writes draft_info.json; the tools do."""
    lk = os.path.join(project_dir, ".locked")
    if not os.path.exists(lk):
        return None
    opened = os.path.getmtime(lk)
    infos = glob.glob(os.path.join(project_dir, "Timelines", "*", "draft_info.json")) + [os.path.join(project_dir, "draft_info.json")]
    changed = max((os.path.getmtime(f) for f in infos if os.path.exists(f)), default=0)
    return (opened, changed) if changed > opened + 2 else None


def assisted(project_dir, tl_name, args, logf):
    """Wait for the user's own CapCut export of this project, check it, and file it under the right name and folder.
    Videos of the project's other timelines that turn up meanwhile are filed too (export the hooks in a row)."""
    t0 = time.time()
    pname = os.path.basename(project_dir)

    def log(s):
        line = f"{time.strftime('%H:%M:%S')} {s}"
        print(line, flush=True)
        if logf:
            with open(logf, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")

    tls = timelines(project_dir)
    lengths = dict((n, s) for n, _, s in tls)
    job = job_folder(pname, args.get("job"))
    style = args.get("style", "files")
    dests = {n: destination(pname, n, job, style, args.get("to_folder")) for n in lengths}
    dest = dests[tl_name]
    res = {"ok": False, "path": None, "secs": 0, "error": None, "timeline": tl_name, "project": pname,
           "destination": dest["path"], "mode": "assisted", "also_filed": []}
    if len(dest["path"]) > MAX_PATH:
        res["error"] = f"the export path is {len(dest['path'])} characters, over path.max_chars ({MAX_PATH})"
        return res
    if os.path.exists(long_path(dest["path"])) and not args.get("replace"):
        res["error"] = f"{dest['path']} exists already: not replaced (tick replace, or rename it first)"
        return res
    if not capcut_pids() and not args.get("no_start"):
        exe = capcut_exe()
        if exe:
            log(f"starting CapCut: {exe}")
            start_capcut(exe)
    log(f"assisted export of {pname} / {tl_name} ({lengths[tl_name]:.2f} s) -> {dest['path']}")
    log(f"IN CAPCUT: open {pname}, click the {tl_name} tab, press Export ({export_hotkey()} or the Export button) and click "
        f"Export in CapCut's window. Any file name and folder are fine: peeak. finds the video, checks it and files it as "
        f"{dest['file']}.")
    res["warnings"] = []
    st = stale_in_capcut(project_dir)
    if st:
        w = (f"CapCut opened {pname} at {time.strftime('%H:%M', time.localtime(st[0]))}, before its latest changes "
             f"({time.strftime('%H:%M', time.localtime(st[1]))}): it may show the older copy. In CapCut, go back to the home page "
             f"and open the project again, then export")
        log("  WARNING " + w)
        log(f"IN CAPCUT: go back to CapCut's home page and open {pname} again (it was opened before its latest changes), click the "
            f"{tl_name} tab, press Export ({export_hotkey()}) and click Export. peeak. files it as {dest['file']}.")
        res["warnings"].append(w)
    timeout = float(args.get("timeout") or 1800)
    stop_file = args.get("stop_file")
    previews = args.get("previews")
    logdir = os.path.dirname(logf) if logf else None

    def check_against_preview(n, path):
        pv = os.path.join(previews, f"{n}.mp4") if previews else None
        if not pv or not os.path.isfile(pv):
            return None
        log(f"  checking {n} against peeak.'s preview")
        return compare_preview(path, pv, logdir, n, log)
    folders = [(args["watch"], 2)] if args.get("watch") else watch_folders(dest["root"])
    filed_paths = {os.path.normcase(d["path"]) for d in dests.values()}
    tol = 2.0 / FPS + 0.05
    sizes, seen, told = {}, set(), set()
    while time.time() - t0 < timeout:
        for p, (size, mt) in sorted(recent_videos(folders, t0 - ASSIST_GRACE_S).items(), key=lambda kv: kv[1][1]):
            key = os.path.normcase(p)
            if key in seen:
                continue
            if key in filed_paths and mt < t0:
                seen.add(key)                                       # filed before this export began
                continue
            if sizes.get(key) != size:                              # still growing: look again next round
                sizes[key] = size
                continue
            m = probe_media(p)
            if not m or not m["duration"]:
                continue                                            # not finished (no index yet)
            matches = [n for n, s in lengths.items() if abs(m["duration"] - s) <= tol]
            if not matches:
                seen.add(key)
                if abs(time.time() - mt) < 600:
                    log(f"  not this project's: {os.path.basename(p)} ({m['duration']:.2f} s matches no timeline)")
                continue
            n = tl_name if tl_name in matches else (matches[0] if len(matches) == 1 else None)
            seen.add(key)
            if n is None:
                log(f"  {os.path.basename(p)} ({m['duration']:.2f} s) could be {' or '.join(matches)}: left where it is; rename it by hand")
                continue
            ok, checks, probs = check_file(p, n, tls)
            if not ok:
                log(f"  {os.path.basename(p)} is {n} but fails the check: {'; '.join(probs)}. Left where CapCut wrote it: fix the "
                    f"Export settings (1080p, 30 fps) and export again")
                if n == tl_name:
                    res.update(error=f"the export of {tl_name} fails the check: {'; '.join(probs)}", checks=checks, path=p)
                    res["secs"] = round(time.time() - t0)
                    return res
                continue
            d = dests[n]
            target = d["path"]
            if os.path.normcase(os.path.abspath(p)) != os.path.normcase(os.path.abspath(target)):
                if os.path.exists(long_path(target)) and not (args.get("replace") and n == tl_name):
                    log(f"  {os.path.basename(p)} is {n}, but {target} exists already: left where it is")
                    if n == tl_name:
                        res.update(error=f"{target} exists already: not replaced", path=p)
                        return res
                    continue
                os.makedirs(long_path(d["folder"]), exist_ok=True)
                if os.path.exists(long_path(target)):
                    os.remove(long_path(target))                        # --replace, asked for this timeline
                move_when_free(p, target, log=log)
            log(f"  filed {n}: {os.path.basename(p)} ({m['duration']:.2f} s, {m['width']}x{m['height']}, {m['fps']:g} fps) -> {target}")
            match = check_against_preview(n, target)
            if n == tl_name:
                res.update(ok=True, path=target, checks=checks, source=p, match=match)
                res["secs"] = round(time.time() - t0)
                return res
            res["also_filed"].append({"timeline": n, "path": target, "match": match})
            filed_paths.add(os.path.normcase(target))
        mins = int((time.time() - t0) // 60)
        if mins and mins % 5 == 0 and mins not in told:
            told.add(mins)
            log(f"  still waiting for the {tl_name} export ({mins} min)")
        if stop_file and os.path.exists(stop_file):
            log("  stopped: you pressed Stop waiting")
            res.update(error=f"you stopped waiting: nothing was filed for {tl_name}", stopped=True, secs=round(time.time() - t0))
            return res
        time.sleep(3)
    waited = f"{timeout / 60:.0f} minutes" if timeout >= 60 else f"{timeout:.0f} s"
    res["error"] = f"no export of {tl_name} turned up in {waited}: nothing was filed. Press Export again when you're ready to export it in CapCut"
    res["timed_out"] = True
    res["secs"] = round(time.time() - t0)
    return res


def fail(res, cc, win, job, log):
    """On a failure: a screenshot and a UI dump of CapCut's window, beside the log, for the next fix."""
    try:
        logdir = os.path.join(job or os.environ.get("TEMP", HERE), "_edit", "export_log") if job else os.environ.get("TEMP", HERE)
        os.makedirs(logdir, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        if win:
            res["screenshot"] = screenshot(win["rect"], os.path.join(logdir, f"export_fail_{stamp}.png"))
            el = cc.uia.from_hwnd(win["hwnd"])
            if el:
                nodes, _ = cc.uia.walk(el, max_nodes=3000)
                p = os.path.join(logdir, f"export_fail_{stamp}_ui.json")
                json.dump([{"depth": d, **i} for i, d, _ in nodes], open(p, "w", encoding="utf-8"), ensure_ascii=False)
                res["ui_dump"] = p
                release(el)
        log("  " + (res.get("error") or "failed") + (f" (screenshot {res.get('screenshot')})" if res.get("screenshot") else ""))
    except Exception as e:
        res["error"] = (res.get("error") or "failed") + f" (and the failure notes couldn't be saved: {e})"
    return res


def main(argv):
    args, flags = {}, list(argv)
    def take(flag, has_value=True):
        if flag in flags:
            i = flags.index(flag)
            if not has_value:
                flags.pop(i)
                return True
            v = flags[i + 1]
            del flags[i:i + 2]
            return v
        return None
    if not flags or flags[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    tl = take("--timeline")
    do_probe, dry = take("--probe", False), take("--dry-run", False)
    args.update(replace=take("--replace", False), style=take("--name-style") or "files", to_folder=take("--to-folder"),
                timeout=take("--timeout"), job=take("--job"), drive=take("--drive", False), watch=take("--watch"),
                no_start=take("--no-start", False), stop_file=take("--stop-file"), previews=take("--previews"))
    if take("--compare", False):               # capcut_export.py --compare <video> <preview>: the preview check on its own
        print("RESULT " + json.dumps(compare_preview(flags[0], flags[1], None, "compare"), ensure_ascii=False))
        return 0
    ids_file = take("--ids") or os.path.join(HERE, "capcut_export_ids.json")
    if os.path.isfile(ids_file):
        IDS.update(json.load(open(ids_file, encoding="utf-8")))
    project = flags[0] if flags else None
    if do_probe:
        return probe(project, tl, os.path.join(job_folder(project, args["job"]) or os.environ.get("TEMP", HERE), "_edit", "export_log",
                                               f"capcut_probe_{time.strftime('%Y%m%d_%H%M%S')}.json") if project and job_folder(project, args["job"]) else None)
    if not project or not tl:
        print(__doc__)
        return 2
    pdir = find_project(project)
    pname = os.path.basename(pdir)
    tls = timelines(pdir)
    match = [n for n, _, _ in tls if n.upper() == tl.upper()]
    if not match:
        print(f"RESULT {json.dumps({'ok': False, 'error': f'no timeline {tl} in {pname} ({chr(44).join(n for n, _, _ in tls)})'})}")
        return 1
    tl = match[0]
    if dry:
        job = job_folder(pname, args["job"])
        dest = destination(pname, tl, job, args["style"], args["to_folder"])
        run = capcut_pids()
        lk = locked_project()
        print(f"project   {pname} (v{dest['version']}); timeline {tl}, {dict((n, s) for n, _, s in tls)[tl]:.3f} s")
        print(f"job       {job or '(not found)'}")
        print(f"folder    {dest['folder']}  (export folder {dest['root_how']}: {dest['root']})")
        print(f"file      {dest['file']}")
        print(f"path      {len(dest['path'])} of {MAX_PATH} characters" + ("  TOO LONG" if len(dest["path"]) > MAX_PATH else ""))
        print(f"exists    {'yes: needs --replace' if os.path.exists(long_path(dest['path'])) else 'no'}")
        print(f"CapCut    {'running' if run else 'not running (would start ' + str(capcut_exe()) + ')'}" + (f"; open project: {lk}" if lk else ""))
        if args["drive"]:
            print("steps     " + " -> ".join(([] if run else ["start CapCut"]) + ([] if lk == pname else ["open the project from the home page"] if not lk else [f"STOP: {lk} is open"]) +
                                             [f"click the {tl} tab", f"Export (button, else {export_hotkey()})", "read the output path and settings",
                                              "Export", "wait for the file", f"ffprobe ({WANT_W}x{WANT_H}, {WANT_FPS} fps, sound, the timeline's length)",
                                              "move it into place"]))
        else:
            print("steps     (assisted) " + " -> ".join(([] if run else ["start CapCut"]) +
                                         [f"you: open {pname} in CapCut, click the {tl} tab, press Export ({export_hotkey()}) and Export again in its window",
                                          "peeak. finds the new video (any name or folder)", f"ffprobe ({WANT_W}x{WANT_H}, {WANT_FPS} fps, sound, the length tells the timeline)",
                                          "moves it into place"]))
        print("RESULT " + json.dumps({"ok": True, "dry_run": True, "path": dest["path"], "error": None}, ensure_ascii=False))
        return 0
    job = job_folder(pname, args["job"])
    logdir = os.path.join(job, "_edit", "export_log") if job else None
    if logdir:
        os.makedirs(logdir, exist_ok=True)
    logf = os.path.join(logdir, f"export_{time.strftime('%Y%m%d_%H%M%S')}_{tl}.log") if logdir else None
    try:
        res = export(pdir, tl, args, logf) if args["drive"] else assisted(pdir, tl, args, logf)
    except Exception as e:
        res = {"ok": False, "error": f"{type(e).__name__}: {e}", "timeline": tl, "project": pname}
    res.setdefault("secs", 0)
    if logf:
        res["log"] = logf
    print("RESULT " + json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
