r"""peeak.'s file watcher: Windows tells peeak. the moment a file changes (ReadDirectoryChangesW, standard library only), so
the pot moves when a build step's file lands, with no polling interval and no time-based fill (user, 2026-11-23, via
BETA-01: "let peeak. track it automatically, no delays, no waiting time or guessing when it finishes").

watch(roots, on_change): one thread per root folder, recursive. on_change(root, [relative paths]) is called for every batch
Windows reports. A root that isn't there (CapCut not installed, the drive offline) is tried again every 30 s; that's only
for finding the folder, never for progress. Read-only: it opens the folders for change notifications and nothing else.
"""
import ctypes
import ctypes.wintypes as wt
import os
import threading
import time

FILE_LIST_DIRECTORY = 0x0001
SHARE_ALL = 0x1 | 0x2 | 0x4
OPEN_EXISTING = 3
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
NOTIFY = 0x1 | 0x2 | 0x8 | 0x10        # file name, dir name, size, last write
INVALID = wt.HANDLE(-1).value

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateFileW.restype = wt.HANDLE
_k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE]
_k32.ReadDirectoryChangesW.restype = wt.BOOL
_k32.ReadDirectoryChangesW.argtypes = [wt.HANDLE, wt.LPVOID, wt.DWORD, wt.BOOL, wt.DWORD, ctypes.POINTER(wt.DWORD), wt.LPVOID, wt.LPVOID]
_k32.CloseHandle.argtypes = [wt.HANDLE]

_THREADS = {}


def _names(buf, n):
    out, off = [], 0
    while off < n:
        nxt = int.from_bytes(buf[off:off + 4], "little")
        ln = int.from_bytes(buf[off + 8:off + 12], "little")
        out.append(bytes(buf[off + 12:off + 12 + ln]).decode("utf-16-le", "replace"))
        if not nxt:
            break
        off += nxt
    return out


def _run(root, on_change, recursive=True):
    buf = ctypes.create_string_buffer(64 * 1024)
    got = wt.DWORD()
    while True:
        if not os.path.isdir(root):
            time.sleep(30)
            continue
        h = _k32.CreateFileW(root, FILE_LIST_DIRECTORY, SHARE_ALL, None, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, None)
        if not h or h == INVALID:
            time.sleep(30)
            continue
        try:
            while True:
                ok = _k32.ReadDirectoryChangesW(h, buf, len(buf), bool(recursive), NOTIFY, ctypes.byref(got), None, None)
                if not ok:
                    break                       # the folder went away (or an error): open it again
                names = _names(buf.raw, got.value) if got.value else []
                try:
                    on_change(root, names)      # an empty list = too many changes at once: treat as "something changed"
                except Exception:
                    pass
        finally:
            _k32.CloseHandle(h)
        time.sleep(1)


def watch(roots, on_change, flat=()):
    """Start watching each root (once per root per process); roots in flat are watched without their subfolders."""
    for r in roots:
        if r and r not in _THREADS:
            t = threading.Thread(target=_run, args=(r, on_change, r not in flat), name=f"peeak-watch:{os.path.basename(r)}", daemon=True)
            _THREADS[r] = t
            t.start()
    return list(_THREADS)
