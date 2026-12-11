r"""peeak.'s pre-restart check (2026-11-23, the foundation pass): run it before every restart and every release.

    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" -X utf8 check.py          (from PEEAK\)
    ... check.py --no-server                                                          (skip the endpoint check)

1. syntax of every peeak. Python file, and pyflakes (peeak.'s .venv has it, else this Python's): undefined names, broken
   imports, leftovers
2. the tests in tests\ (engine settings and night window, pot steps, Ready to review, render pixels and reuse, page rules);
   an installed kit has no tests\, so this part is skipped there
3. when peeak. is running: every read-only endpoint answers without a server error, and how long each one takes
Prints PASS or FAIL per part and exits 1 on any failure. Read-only: it changes nothing.
"""
import ast, glob, importlib.util, json, os, subprocess, sys, time, unittest, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
VENV_PY = os.path.join(HERE, ".venv", "Scripts", "python.exe")
GETS = ["/api/cooking", "/api/engine", "/api/jobs", "/api/jobs/list", "/api/projects", "/api/notifications", "/api/requests",
        "/api/history", "/api/standing", "/api/settings", "/api/changelog", "/api/batch/candidates", "/api/tally", "/api/setup",
        "/api/strategists", "/api/telegram", "/api/worker", "/api/build", "/api/editor", "/api/debug"]


def part(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"\n      {detail}" if detail and not ok else f"  ({detail})" if detail else ""))
    return ok


def syntax():
    bad = []
    files = sorted(glob.glob(os.path.join(HERE, "*.py")) + glob.glob(os.path.join(HERE, "tests", "*.py")))
    for f in files:
        try:
            ast.parse(open(f, encoding="utf-8").read(), f)
        except SyntaxError as e:
            bad.append(f"{os.path.basename(f)}:{e.lineno}: {e.msg}")
    ok = part("syntax", not bad, "; ".join(bad) or f"{len(files)} files")
    py = VENV_PY if os.path.exists(VENV_PY) else sys.executable if importlib.util.find_spec("pyflakes") else None
    if py:
        r = subprocess.run([py, "-m", "pyflakes"] + [os.path.basename(f) for f in glob.glob(os.path.join(HERE, "*.py"))],
                           cwd=HERE, capture_output=True, text=True)
        out = (r.stdout + r.stderr).strip()
        ok &= part("pyflakes", r.returncode == 0, out[-1500:] or "clean")
    else:
        part("pyflakes", True, "skipped: no .venv here and no pyflakes in this Python: pip install pyflakes adds it")
    return ok


def tests():
    if not os.path.isdir(os.path.join(HERE, "tests")):    # installed kits don't ship them (friends' bug report, 2026-12-01: it crashed here)
        return part("tests", True, "skipped: no tests folder here, as in every installed kit")
    suite = unittest.defaultTestLoader.discover(os.path.join(HERE, "tests"), top_level_dir=HERE)
    res = unittest.TextTestRunner(verbosity=0, stream=open(os.devnull, "w")).run(suite)
    probs = [f"{t.id()}: {str(e).strip().splitlines()[-1]}" for t, e in res.failures + res.errors]
    return part("tests", res.wasSuccessful(), "\n      ".join(probs) if probs else f"{res.testsRun} tests")


def server():
    try:
        port = int((json.load(open(os.path.join(HERE, "port.json"))) or {}).get("port") or 8765)
    except Exception:
        port = 8765
    base = f"http://127.0.0.1:{port}"
    try:
        b = json.loads(urllib.request.urlopen(base + "/api/build", timeout=5).read())
    except Exception:
        return part("endpoints", True, "skipped: peeak. isn't running")
    there = (b or {}).get("home")              # never check another copy's server (the installed peeak. while this is the source)
    if not there or os.path.normcase(os.path.abspath(there)) != os.path.normcase(HERE):
        return part("endpoints", True, f"skipped: the peeak. on port {port} is another copy ({there or 'an older one'})")
    bad, slow = [], []
    for u in GETS:
        t = time.time()
        try:
            urllib.request.urlopen(base + u, timeout=60).read()
        except urllib.error.HTTPError as e:
            if e.code >= 500:
                bad.append(f"{u} {e.code}")
        except Exception as e:
            bad.append(f"{u} {e.__class__.__name__}")
        ms = (time.time() - t) * 1000
        if ms > 1500:
            slow.append(f"{u} {ms:.0f} ms")
    ok = part("endpoints", not bad, "; ".join(bad) or f"{len(GETS)} answered" + (f"; slow: {', '.join(slow)}" if slow else ""))
    return ok


def main():
    sys.path.insert(0, HERE)
    os.chdir(HERE)
    ok = syntax()
    ok &= tests()
    if "--no-server" not in sys.argv:
        ok &= server()
    print("ALL PASS" if ok else "SOMETHING FAILED: fix it before restarting peeak.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
