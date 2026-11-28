r"""One writer at a time on CapCut's project list (root_meta_info.json) (BETA 0.05 PR-ENGINE-02 step 3, 2026-11-22),
and on one CapCut project's files (R-CAPCUT-03, 2026-11-23: every fix writes the job's one project, V1, in place).

peeak.'s engine can run up to 10 builds and revisions at once, next to the tabs. Each tool that registers a project reads
CapCut's list, adds its entry and writes the whole file back, so two at the same moment can lose one entry. Every such
read-change-write goes inside list_lock():

    from capcut_lock import list_lock
    with list_lock("quick_fix Batch 46_CR-059 ... v2"):
        r = json.load(open(rp, encoding="utf-8")); ...; json.dump(r, open(rp, "w", encoding="utf-8"))

Since fixes go into V1 in place, two tools fixing the same project (the engine, peeak.'s warning fix, a tab) would each
read the timelines, change them and write them back, and the later write would undo the earlier fix. Every in-place write
goes inside project_lock(<project name>, owner), held from reading the timelines to the last file written:

    from capcut_lock import project_lock
    with project_lock(P.name, "quick_fix --write"):
        P = Project(src); ...fixes...; write

The list lock is the file PEEAK\engine\capcut.lock; a project's lock is PEEAK\engine\project_<name>.lock. Each is made with
an exclusive create, holding {"owner", "pid", "at"}. A lock whose process is gone, or that is older than STALE_S, is stale
and taken over. A held lock is waited for (up to WAIT_S), then the tool stops with a clear message.

usage: capcut_lock.py --status                 who holds the list lock now
       capcut_lock.py --status "<project>"     who holds that project's lock now
"""
import contextlib, json, os, re, sys, time

ENGINE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK", "engine")
LOCK = os.path.join(ENGINE, "capcut.lock")
STALE_S = 15 * 60
WAIT_S = 10 * 60


def project_lock_path(name):
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.basename(str(name).rstrip("\\/")))[:150]
    return os.path.join(ENGINE, f"project_{safe}.lock")


def _alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid == os.getpid():
        return True
    if os.name != "nt":
        try:
            os.kill(pid, 0); return True
        except OSError:
            return False
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    code = ctypes.c_ulong()
    ok = k.GetExitCodeProcess(h, ctypes.byref(code))
    k.CloseHandle(h)
    return bool(ok) and code.value == 259           # STILL_ACTIVE


_HELD = set()                                       # (path, "at") of the locks this process holds right now


def holder(path=LOCK):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):                   # being written this instant (empty) or unreadable
        try:
            return {"owner": "?", "pid": None, "at": os.path.getmtime(path), "partial": True}
        except OSError:
            return None


def _stale(h, path=LOCK):
    if not h:
        return True
    age = time.time() - float(h.get("at") or 0)
    if h.get("partial"):
        return age > 5                              # a lock just made, its JSON not written yet: not stale
    if h.get("pid") == os.getpid() and (path, h.get("at")) not in _HELD:
        return True                                 # left by this process (a release that couldn't delete it)
    return not _alive(h.get("pid")) or age > STALE_S


def _remove(path=LOCK):
    for _ in range(40):                             # Windows refuses the delete while another process reads the file
        try:
            os.remove(path); return True
        except FileNotFoundError:
            return True
        except OSError:
            time.sleep(0.05)
    return False


@contextlib.contextmanager
def _lock(path, owner, wait_s, what):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    me = {"owner": str(owner)[:200], "pid": os.getpid(), "at": time.time()}
    t0, told = time.time(), False
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(me, fh)
            _HELD.add((path, me["at"]))
            break
        except FileExistsError:
            h = holder(path)
            if _stale(h, path):
                h2 = holder(path)                   # only remove the same stale lock, not one made since
                if h2 and h and h2.get("at") == h.get("at") and h2.get("pid") == h.get("pid"):
                    _remove(path)
                time.sleep(0.05)
                continue
            if time.time() - t0 > wait_s:
                raise RuntimeError(f"{what} is locked by {h.get('owner')!r} (pid {h.get('pid')}) for over "
                                   f"{wait_s:.0f} s: {path}")
            if not told:
                print(f"  waiting for {what}: {h.get('owner')!r} is writing it", file=sys.stderr); told = True
            time.sleep(0.5)
    try:
        yield
    finally:
        _HELD.discard((path, me["at"]))
        h = holder(path)
        if h and h.get("pid") == me["pid"] and h.get("at") == me["at"]:
            _remove(path)                           # if it still can't, the next taker sees it as this process's leftover


def list_lock(owner, wait_s=WAIT_S):
    return _lock(LOCK, owner, wait_s, "CapCut's list")


def project_lock(name, owner, wait_s=WAIT_S):
    return _lock(project_lock_path(name), owner, wait_s, f"the project {os.path.basename(str(name).rstrip(chr(92) + '/'))!r}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--status" in a:
        rest = [x for x in a if x != "--status"]
        p = project_lock_path(rest[0]) if rest else LOCK
        h = holder(p)
        print("free" if not h else f"held by {h.get('owner')!r}, pid {h.get('pid')}, "
              f"{time.time() - float(h.get('at') or 0):.0f} s ago" + (" (stale)" if _stale(h, p) else ""))
    else:
        print(__doc__)
