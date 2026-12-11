r"""One job key for all of peeak. (root-cause fix, 2026-12-04): a job is its batch AND its code, matched exactly.

Jobs were matched in about 30 places, with 6 different code patterns, by the code alone and often by a substring or a prefix:
"CR-05" was found inside "CR-050", "Batch 4" was a prefix of "Batch 44", and CR-036 of Batch 44 and of Batch 48 (codes repeat
across batches) read each other's Frame.io comments, previews and job folders. The worst of it: one job's Frame.io comments
became sent auto-fix notes in the other job's project.

key(text) reads a Notion title, a preview / CapCut project name or a job folder name: "Batch 46_CR-059 Creator G v3",
"Batch 44_CR-108_USA_AI ...", "Oct26_C-54 _<creator>_...", "Batch 44_CR-036" -> ("batch46", "CR-059"), ("oct26", "C-54") ...
- the code: letters, a dash and digits, not part of a longer word or number (CR-05 is never CR-050), upper case
- the batch: "Batch <n>" or a month batch "Oct26" right before the "_" that leads to the code, lower case, no spaces
same(a, b): the same job. Codes must be equal; when both sides name a batch, the batches must be equal too. When one side
has no batch (an older record, a bare code), only the code can be compared: callers that may meet two batches of one code
use pick(), which refuses to choose between them instead of guessing.
"""
import re

CODE_RX = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{1,3}-\d{1,5})(?![\d])")
BATCH_RX = re.compile(r"(?<![A-Za-z0-9])(Batch\s*\d+|[A-Z][a-z]{2}\d{2})\s*_\s*(?=[A-Za-z]{1,3}-\d)", re.I)


def code(text):
    m = CODE_RX.search(str(text or ""))
    return m.group(1).upper() if m else None


def batch(text):
    """The batch written right before the code ("Batch 46_CR-059" -> "batch46"), or None."""
    m = BATCH_RX.search(str(text or ""))
    return re.sub(r"\s+", "", m.group(1)).lower() if m else None


def key(text):
    return batch(text), code(text)


def label(text):
    """A string key for dicts: "batch46|CR-059", or "|CR-059" without a batch, or "" without a code."""
    b, c = key(text)
    return f"{b or ''}|{c}" if c else ""


def same(a, b):
    """a and b (titles, project or folder names) are the same job: equal codes, and equal batches when both have one."""
    (ba, ca), (bb, cb) = key(a), key(b)
    if not ca or ca != cb:
        return False
    return not (ba and bb) or ba == bb


def same_code(a, b):
    """Exact code equality (never a prefix or a substring), for records that only ever had a code."""
    ca, cb = code(a), code(b)
    return bool(ca) and ca == cb


def pick(names, job_code, title=None):
    """The names (project versions, folders) in names that are this job: the same code, and the title's batch when the title
    has one (names that carry no batch only when no name has that batch). Without a batch to go by, only when at most one
    batch has that code: two batches of one code give [], never a guess."""
    c = code(job_code) or code(title)
    if not c:
        return []
    hits = [n for n in names if code(n) == c]
    b = batch(title)
    if b:
        return [n for n in hits if batch(n) == b] or [n for n in hits if batch(n) is None]
    return hits if len({batch(n) for n in hits} - {None}) <= 1 else []


# ---------- stores keyed by job (2026-12-04, the second pass) ----------
# peeak.'s own records (the job record's sources, the memory, preps, posted, standing answers) were keyed by the bare code, so
# Batch 44's CR-036 and Batch 48's shared one entry. They are keyed by label() now. Entries saved before that are still read:
# an old key is a bare code ("CR-036"), which counts as "no batch" (an older record), never as another batch's.

def label_of(title=None, job_code=None):
    """label() of a title, with the job's code as a fallback: "batch44|CR-036", "|CR-036" (no batch known), or "". A title
    naming another code than job_code says nothing about this job's batch."""
    c = code(job_code) or code(title)
    if not c:
        return ""
    b = batch(title) if code(title) == c else None
    return f"{b or ''}|{c}"


def split(k):
    """A store key: "batch44|CR-036" -> ("batch44", "CR-036"); an old bare code "CR-036" -> (None, "CR-036"); a name
    ("Batch 44_CR-036 ...") -> its key()."""
    k = str(k or "")
    if "|" in k:
        b, c = k.split("|", 1)
        return (b or None), code(c)
    return key(k)


def match(k, title=None, job_code=None):
    """Store key k is this job's: the same code, and the same batch when both have one."""
    kb, kc = split(k)
    b, c = split(label_of(title, job_code))
    return bool(c) and kc == c and (not (kb and b) or kb == b)


def find_key(keys, title=None, job_code=None):
    """Which of keys (a store's keys) is this job's: its own batch's first, else one with no batch (saved before batches were
    kept). Without a batch to go by, only when at most one batch has the code: two batches give None, never a guess."""
    b, c = split(label_of(title, job_code))
    if not c:
        return None
    hits = [k for k in keys if split(k)[1] == c]
    if b:
        return next((k for k in hits if split(k)[0] == b), None) or next((k for k in hits if split(k)[0] is None), None)
    if len({split(k)[0] for k in hits} - {None}) > 1:
        return None
    return next((k for k in hits if split(k)[0]), None) or (hits[0] if hits else None)


def find(d, title=None, job_code=None, default=None):
    """d's entry for this job (d keyed by label(), or by a bare code from before), see find_key; default when none."""
    k = find_key(list((d or {}).keys()), title, job_code)
    return d[k] if k is not None else default
