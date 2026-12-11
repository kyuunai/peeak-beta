r"""Start a run (Claude, a tool) so that it and everything it starts can always be stopped (root-cause fix, 2026-12-04).

Runs were started with a bare Popen and stopped with "taskkill /PID <run> /T". That has three holes:
- taskkill /T finds the children through the parent: once the run itself has ended, its children (a render, a Bash command,
  ffmpeg) can't be found any more. They ran on, writing the project beside the next run.
- those children hold the run's output pipe, so "for line in p.stdout" waited on them after the run had ended: the worker
  hung until they ended, and the timeout's kill couldn't find them either (above).
- when peeak. itself crashed or was ended from Task Manager, every run it had started went on with nobody watching.

Now every run is started in a Windows job object of its own, suspended until it is in the job, so nothing it starts can slip
out before it's caught:
- kill(p) ends the whole job: the run and every process it started, at any depth, alive parent or not.
- reap(p, grace): once the run ends, what it left running gets `grace` seconds, then the job is ended (the pipe closes).
- the job is "kill on close": if peeak. dies, Windows ends the runs with it.
- breakaway is allowed: a program meant to outlive the run (CapCut, opened by tools\capcut_export.py with
  CREATE_BREAKAWAY_FROM_JOB) leaves the job and stays open.
Where a job can't be made (not Windows, or a parent job that forbids it), the run starts as before and kill() falls back
to taskkill /T.
"""
import ctypes, subprocess, sys, threading, time

NOWIN = 0x08000000                    # CREATE_NO_WINDOW: no console window for the run
CREATE_SUSPENDED = 0x00000004
_JOBS = globals().get("_JOBS", {})    # {pid: job handle}, kept across a reload (_fresh)
_LOCK = globals().get("_LOCK", threading.Lock())

if sys.platform == "win32":
    from ctypes import wintypes as W

    class _BASIC(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", W.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t),
                    ("ActiveProcessLimit", W.DWORD), ("Affinity", ctypes.c_size_t), ("PriorityClass", W.DWORD),
                    ("SchedulingClass", W.DWORD)]

    class _IO(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ("r", "w", "o", "rb", "wb", "ob")]

    class _EXT(ctypes.Structure):
        _fields_ = [("Basic", _BASIC), ("Io", _IO), ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _nt = ctypes.WinDLL("ntdll")
    _k32.CreateJobObjectW.restype = W.HANDLE
    _k32.CreateJobObjectW.argtypes = (ctypes.c_void_p, W.LPCWSTR)
    _k32.SetInformationJobObject.argtypes = (W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD)
    _k32.AssignProcessToJobObject.argtypes = (W.HANDLE, W.HANDLE)
    _k32.TerminateJobObject.argtypes = (W.HANDLE, W.UINT)
    _k32.CloseHandle.argtypes = (W.HANDLE,)
    _nt.NtResumeProcess.argtypes = (W.HANDLE,)
    KILL_ON_JOB_CLOSE, BREAKAWAY_OK = 0x2000, 0x800


def _new_job():
    if sys.platform != "win32":
        return None
    h = _k32.CreateJobObjectW(None, None)
    if not h:
        return None
    info = _EXT()
    info.Basic.LimitFlags = KILL_ON_JOB_CLOSE | BREAKAWAY_OK
    if not _k32.SetInformationJobObject(h, 9, ctypes.byref(info), ctypes.sizeof(info)):    # 9: extended limits
        _k32.CloseHandle(h)
        return None
    return h


def popen(argv, creationflags=0, **kw):
    """subprocess.Popen in a job of its own (no console window unless creationflags says otherwise)."""
    job = _new_job()
    flags = (creationflags or NOWIN) | (CREATE_SUSPENDED if job else 0)
    try:
        p = subprocess.Popen(argv, creationflags=flags, **kw)
    except Exception:
        if job:
            _k32.CloseHandle(job)
        raise
    if job:
        handle = int(p._handle)
        if _k32.AssignProcessToJobObject(job, handle):
            with _LOCK:
                _JOBS[p.pid] = job
        else:                                 # a parent job that forbids it: the run goes on outside one
            _k32.CloseHandle(job)
        _nt.NtResumeProcess(handle)
    return p


def in_job(p):
    with _LOCK:
        return p.pid in _JOBS


def kill(p):
    """Stop the run and everything it started. Without a job (see popen): taskkill /T while the run is alive, then p.kill()."""
    with _LOCK:
        job = _JOBS.get(p.pid)
    if job:
        _k32.TerminateJobObject(job, 1)
    else:
        try:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, timeout=30, creationflags=NOWIN)
        except Exception:
            pass
    try:
        p.kill()
    except Exception:
        pass


def close(p):
    """The run is over: whatever is still in its job ends now (kill on close), and the job's handle is let go."""
    with _LOCK:
        job = _JOBS.pop(p.pid, None)
    if job:
        _k32.TerminateJobObject(job, 0)
        _k32.CloseHandle(job)


def reap(p, grace=15.0):
    """In the background: once the run itself has ended, what it left running gets grace seconds, then the job ends (its
    output pipe closes with it, so a read loop on it ends). Returns the thread."""
    def watch():
        p.wait()
        end = time.time() + grace
        while time.time() < end and in_job(p):
            time.sleep(0.25)
        close(p)
    t = threading.Thread(target=watch, daemon=True, name=f"reap-{p.pid}")
    t.start()
    return t
