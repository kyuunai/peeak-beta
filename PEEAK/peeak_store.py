r"""One safe way to change a JSON file peeak. keeps (root-cause fix, 2026-12-04).

Each module had its own jload / jsave, and every jload returned the default ({} or an empty list) on ANY error. On Windows a
file being swapped in by another writer's os.replace can't be opened for a moment (a sharing violation), and a file cut short
by a crash doesn't parse; both came back as "empty", and the read-change-save that followed saved the emptiness over the real
file: the AI jobs (credits spent on them), the job history, the Frame.io reads, the settings, the notifications feed.
The engine's own record got a strict reader on 2026-11-24 (peeak_engine._state); this is that rule for every file:

- read(p, default): for showing things. A busy file is read again for up to ~2 s; a missing or broken one gives default.
- edit(p, default): for changing things. One writer at a time (a lock per file in this process, and a "<file>.lock" between
  processes); the read is strict: missing = default, busy = read again, still busy = Busy is raised, broken = the broken file
  is kept aside as "<file>.broken-<time>" and the newest good backup ("<file>.bak") is used, else default; never "empty"
  because a read failed. The change is saved through a temp file, flushed to disk, and swapped in.
- save(p, obj): the swap alone, for a file that only one writer ever writes whole.
"""
import contextlib, copy, json, os, shutil, threading, time

_LOCKS = globals().get("_LOCKS", {})        # {path: RLock}, kept across a reload (_fresh)
_GUARD = globals().get("_GUARD", threading.Lock())
_HELD = globals().get("_HELD", threading.local())   # the files this thread holds the between-processes lock of
BUSY_S = 2.0
LOCK_WAIT_S = 10.0


class Busy(OSError):
    """The file stayed locked by another program for the whole wait: nothing was read, nothing is saved."""


def _key(p):
    return os.path.normcase(os.path.abspath(p))


def _plock(p):
    with _GUARD:
        return _LOCKS.setdefault(_key(p), threading.RLock())


def _parse(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def read(p, default=None):
    """For display: the file's content, or default when it's missing or broken. A busy file is read again for ~2 s."""
    end = time.time() + BUSY_S
    while True:
        try:
            return _parse(p)
        except FileNotFoundError:
            return copy.deepcopy(default)
        except ValueError:
            return copy.deepcopy(default)
        except OSError:
            if time.time() > end:
                return copy.deepcopy(default)
            time.sleep(0.05)


def _strict(p, default, kind):
    if not os.path.exists(p):
        return copy.deepcopy(default)
    end = time.time() + BUSY_S
    while True:
        try:
            d = _parse(p)
            if kind is None or isinstance(d, kind):
                return d
        except FileNotFoundError:
            return copy.deepcopy(default)
        except ValueError:
            pass
        except OSError:
            if time.time() > end:
                raise Busy(f"{p} stayed locked by another program: left as it is")
            time.sleep(0.05)
            continue
        break
    # broken: keep it for a look, and go on from the last good copy
    stamp = time.strftime("%Y%m%d-%H%M%S")
    try:
        shutil.copyfile(p, f"{p}.broken-{stamp}")
    except OSError:
        pass
    try:
        d = _parse(p + ".bak")
        if kind is None or isinstance(d, kind):
            return d
    except (OSError, ValueError):
        pass
    return copy.deepcopy(default)


def load_strict(p, default=None, kind=dict):
    """The strict read edit() does, for a caller that holds its own lock: missing = default, busy = Busy, broken = the backup."""
    return _strict(p, {} if default is None else default, kind)


def save(p, obj, backup=False):
    """Through a temp file of this writer's own, flushed to disk, swapped in (retried while a reader holds the old one).
    backup=True also keeps the previous good file as "<file>.bak" (what a broken file comes back from)."""
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    tmp = f"{p}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        if backup and os.path.isfile(p):
            try:
                _parse(p)                    # only a file that reads is worth keeping as the backup
                shutil.copyfile(p, p + ".bak.tmp")
                os.replace(p + ".bak.tmp", p + ".bak")
            except (OSError, ValueError):
                pass
        for i in range(40):
            try:
                os.replace(tmp, p)
                break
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


@contextlib.contextmanager
def _between_processes(p):
    """A lock file beside p, held with msvcrt.locking while the change is made (other peeak. processes: autofix_watch, a
    second copy's tools). If it can't be had within LOCK_WAIT_S the change goes ahead under the in-process lock alone (a
    stuck lock must never stop peeak. saving)."""
    try:
        import msvcrt
    except ImportError:                      # not Windows (tests on other systems): the in-process lock is all there is
        yield
        return
    held = getattr(_HELD, "s", None)
    if held is None:
        held = _HELD.s = set()
    if _key(p) in held:                      # this thread has it already (an edit() inside locked()): no second lock
        yield
        return
    lf = None
    try:
        os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
        lf = open(p + ".lock", "a+b")
    except OSError:
        yield
        return
    got, end = False, time.time() + LOCK_WAIT_S
    try:
        while True:
            try:
                lf.seek(0)
                msvcrt.locking(lf.fileno(), msvcrt.LK_NBLCK, 1)
                got = True
                break
            except OSError:
                if time.time() > end:
                    break
                time.sleep(0.05)
        if got:
            held.add(_key(p))
        yield
    finally:
        held.discard(_key(p))
        if got:
            try:
                lf.seek(0)
                msvcrt.locking(lf.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
        lf.close()


@contextlib.contextmanager
def edit(p, default=None, kind=dict, backup=True):
    """with edit(path, {}) as d: change d in place; it's saved when the block ends without an error (an error saves nothing).
    One writer at a time, in this process and between processes."""
    with _plock(p), _between_processes(p):
        d = _strict(p, {} if default is None else default, kind)
        yield d
        save(p, d, backup=backup)


@contextlib.contextmanager
def locked(p):
    """Both of p's locks (this process's and the one between processes), for a caller that reads with load_strict and saves
    with its own code. edit() of the same file inside it is fine."""
    with _plock(p), _between_processes(p):
        yield
