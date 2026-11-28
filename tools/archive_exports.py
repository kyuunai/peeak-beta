r"""Copy a job's current FULL and BODY exports into <job>\_edit\exports_<tag> before a re-export.

usage: archive_exports.py <job folder> <export folder> <tag>
Uses the \\?\ prefix, so long titles can't stop the copy. Stops if a copy doesn't match in size.
"""
import os, shutil, sys

JOB, OUT, TAG = sys.argv[1:4]
L = lambda p: "\\\\?\\" + os.path.abspath(p)
dst = os.path.join(JOB, "_edit", "exports_" + TAG)
for sub in ("FULL", "BODY"):
    os.makedirs(L(os.path.join(dst, sub)), exist_ok=True)
    for f in os.listdir(L(os.path.join(OUT, sub))):
        a, b = L(os.path.join(OUT, sub, f)), L(os.path.join(dst, sub, f))
        shutil.copy2(a, b)
        if os.path.getsize(a) != os.path.getsize(b):
            sys.exit("copy size differs: " + f)
        print("archived", sub, f[-12:], round(os.path.getsize(b) / 1e6, 1), "MB")
