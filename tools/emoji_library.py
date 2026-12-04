r"""The iOS (Apple) emoji set in the library, so no hook ever waits on a download (BETA 0.05 R-HOOK-03; user 2026-11-20,
improvement 6: "a full set of iOS emoji in the library").

usage: emoji_library.py --status                        what the library has, by codepoint, and what a group would add
       emoji_library.py --set faces|people|all [--dry-run]    fetch a whole group into the library (downloads: the user's go)
       emoji_library.py --get 😳 🙃 "grimacing face"      fetch these few (downloads: the user's go)

Library: <B-roll library>\09 POP-UPS & GRAPHICS\EMOJI, in the first library folder that has one (PEEAK\peeak_paths.py:
manly-config.json library_dir, Setup's media folders, then Z:\MANLY CONTENTS). Files are named <name>_<codepoints>.png
like the ones already there (flushed-face_1f633.png), 160x160 RGBA, re-saved with Pillow (Emojipedia's PNGs carry 4 stray
bytes after IEND that ffmpeg refuses; CR-019, 2026-11-19). render_job.py and quick_fix.py find an emoji by its codepoints,
ignoring FE0F.
Groups (from Unicode's list, skin-tone variants left out; a skin tone is fetched with --get when a hook needs it):
  faces   Smileys & Emotion: faces, hearts, hands over the face (about 170)
  people  People & Body: hands and gestures, people, body parts (about 400 without skin tones)
  all     every group (about 1,900)
Sources: the emoji list and names from Unicode's emoji-test.txt (https://unicode.org/Public/emoji/latest/emoji-test.txt,
cached as _emoji-test.txt in the library); the pictures from Emojipedia's Apple images,
https://em-content.zobj.net/source/apple/391/<name>_<codepoints>.png (iOS 17.4, the same source as CR-019's two, 2026-11-19).
An emoji that set doesn't have (newer than iOS 17.4) comes from Emojipedia's newest Apple set (453, checked 2026-11-20).
When Emojipedia names an emoji differently from Unicode (phoenix is phoenix-bird there), its page for the character itself
(emojipedia.org/<emoji>, which redirects to its name) gives the picture's name.
One request at a time with a pause between, a plain browser User-Agent, files already there skipped, resumable, nothing
deleted; rate limits and network hiccups wait and retry. Still not found: listed and skipped.
"""
import io, json, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request


def _lib():
    """(the library's emoji folder or None, every place looked) from PEEAK\\peeak_paths.py (friends' bug report, 2026-12-01:
    Z:\\ was written in here, the author's drive)."""
    sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PEEAK"))
    import peeak_paths
    return peeak_paths.library_file("09 POP-UPS & GRAPHICS", "EMOJI")


LIB, LOOKED = _lib()
LIST_URL = "https://unicode.org/Public/emoji/latest/emoji-test.txt"
PIC_URL = "https://em-content.zobj.net/source/apple/{set}/{slug}.png"
PAGE_URL = "https://emojipedia.org/{chars}"
APPLE_SET = 391      # iOS 17.4: every emoji it has comes from here, so the library keeps one look
APPLE_NEWER = 453    # Emojipedia's newest Apple set (2026-11-20): only for emoji newer than 391
KEYCAP = {"#": "number-sign", "*": "asterisk", "0": "digit-zero", "1": "digit-one", "2": "digit-two", "3": "digit-three",
          "4": "digit-four", "5": "digit-five", "6": "digit-six", "7": "digit-seven", "8": "digit-eight", "9": "digit-nine"}
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"}
GROUPS = {"faces": ["Smileys & Emotion"], "people": ["People & Body"], "all": None}
SKIN = {0x1F3FB, 0x1F3FC, 0x1F3FD, 0x1F3FE, 0x1F3FF}
PAUSE_S = 0.25


def cp_key(cps):
    """Codepoints without FE0F, as the library lookups compare them."""
    return "-".join(f"{c:x}" for c in cps if c != 0xFE0F)


def have():
    """{codepoint key: file name} for the PNGs in the library."""
    out = {}
    for f in os.listdir(LIB):
        m = re.match(r"^.+?_((?:[0-9a-f]{2,6})(?:-[0-9a-f]{2,6})*)\.png$", f, re.I)
        if m:
            out[cp_key(int(x, 16) for x in m.group(1).split("-"))] = f
    return out


def slug(name, cps):
    """Emojipedia's picture name: 'flag: U.S. Virgin Islands' -> flag-us-virgin-islands_1f1fb-1f1ee, 'keycap: #' -> keycap-number-sign_..."""
    m = re.match(r"^keycap: (.)$", name)
    if m and m.group(1) in KEYCAP:
        name = "keycap " + KEYCAP[m.group(1)]
    s = unicodedata.normalize("NFKD", name)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = s.replace("&", "and").replace("’", "").replace("'", "").replace(".", "")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return f"{s}_{'-'.join(f'{c:x}' for c in cps)}"


def get(url, tries=3):
    """The bytes at url, or None on a 404. Rate limits wait 30 s, network hiccups 3 s, then it tries again."""
    for k in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if k == tries - 1:
                raise
            time.sleep(30 if e.code in (429, 503) else 3)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if k == tries - 1:
                raise
            time.sleep(3)


def page_names(cps):
    """[(set, picture name)] of this emoji's Apple pictures on its Emojipedia page, newest set first. The character's own
    URL redirects to Emojipedia's name for it; pictures of other emoji on the page (related ones) are left out."""
    html = get(PAGE_URL.format(chars=urllib.parse.quote("".join(chr(c) for c in cps))))
    out = set()
    for st, nm in re.findall(rb"/apple/(\d{3})/([a-z0-9_-]+)\.png", html or b""):
        nm = nm.decode()
        m = re.search(r"_([0-9a-f]{2,6}(?:-[0-9a-f]{2,6})*)$", nm)
        if m and cp_key(int(x, 16) for x in m.group(1).split("-")) == cp_key(cps):
            out.add((int(st), nm))
    return sorted(out, reverse=True)


def emoji_list(fetch):
    """[(group, name, codepoints)] of every fully-qualified emoji, from the cached or freshly fetched emoji-test.txt."""
    cache = os.path.join(LIB, "_emoji-test.txt")
    if not os.path.isfile(cache):
        if not fetch:
            return None
        txt = urllib.request.urlopen(urllib.request.Request(LIST_URL, headers=UA), timeout=60).read().decode("utf-8")
        open(cache, "w", encoding="utf-8").write(txt)
    out, group = [], ""
    for line in open(cache, encoding="utf-8"):
        if line.startswith("# group:"):
            group = line.split(":", 1)[1].strip()
        m = re.match(r"^([0-9A-F ]+);\s*fully-qualified\s*#\s*\S+\s+E[\d.]+\s+(.+)$", line.strip())
        if m:
            cps = [int(x, 16) for x in m.group(1).split()]
            out.append((group, m.group(2).strip(), cps))
    return out


def fetch_one(name, cps):
    """Download one Apple emoji into the library. Returns (file name, Apple set, looked up on its page), or None when
    Emojipedia doesn't have it."""
    from PIL import Image
    sl = slug(name, cps)
    tried, data, looked = set(), None, False
    for st, nm in [(APPLE_SET, sl), (APPLE_NEWER, sl)]:
        tried.add((st, nm))
        data = get(PIC_URL.format(set=st, slug=nm))
        if data:
            break
    if not data:              # Emojipedia names it differently: its page has the picture names
        looked = True
        pg = page_names(cps)
        for nm in dict.fromkeys(n for _, n in pg):
            for st in [APPLE_SET] + [s for s, n in pg if n == nm and s != APPLE_SET][:1]:
                if (st, nm) in tried:
                    continue
                tried.add((st, nm))
                data = get(PIC_URL.format(set=st, slug=nm))
                if data:
                    break
            if data:
                break
    if not data:
        return None
    im = Image.open(io.BytesIO(data)).convert("RGBA")
    if im.size != (160, 160):
        im = im.resize((160, 160), Image.LANCZOS)
    out = os.path.join(LIB, nm + ".png")
    tmp = out + ".tmp.png"
    im.save(tmp, "PNG")           # a clean PNG: Emojipedia's own files carry bytes after IEND
    os.replace(tmp, out)
    return nm + ".png", st, looked


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if not LIB or not os.path.isdir(LIB):
        where = ("looked for " + " and ".join(LOOKED)) if LOOKED else "no library folder is set (library_dir in ~\\.claude\\manly-config.json)"
        print(f"STOP: the library's emoji folder isn't reachable: {where}")
        return 1
    lib = have()
    if argv[0] == "--status":
        lst = emoji_list(fetch=False)
        print(f"library: {len(lib)} emoji PNGs in {LIB}")
        if lst is None:
            print("the Unicode list isn't cached yet (it comes with the first --set or --get)")
            return 0
        for g, groups in GROUPS.items():
            want = [(n, c) for gr, n, c in lst if not (set(c) & SKIN) and (groups is None or gr in groups)]
            miss = [x for x in want if cp_key(x[1]) not in lib]
            print(f"  {g:7s} {len(want)} emoji, {len(want) - len(miss)} in the library, {len(miss)} to fetch")
        return 0
    lst = emoji_list(fetch="--dry-run" not in argv)
    if lst is None:
        print("dry run: the Unicode list isn't cached yet; the real run fetches it first (about 0.7 MB)")
        return 0
    if argv[0] == "--set":
        g = argv[1] if len(argv) > 1 else ""
        if g not in GROUPS:
            print(f"--set takes one of {', '.join(GROUPS)}")
            return 2
        want = [(n, c) for gr, n, c in lst if not (set(c) & SKIN) and (GROUPS[g] is None or gr in GROUPS[g])]
    elif argv[0] == "--get":
        want = []
        for a in argv[1:]:
            if a.startswith("--"):
                continue
            k = cp_key(ord(ch) for ch in a)
            hit = [(n, c) for gr, n, c in lst if cp_key(c) == k] or [(n, c) for gr, n, c in lst if n.lower() == a.lower()]
            if hit:
                want.append(hit[0])
            else:
                print(f"  ? {a!r} is not in Unicode's list")
    else:
        print(__doc__)
        return 2
    todo = [(n, c) for n, c in want if cp_key(c) not in lib]
    print(f"{len(want)} asked, {len(want) - len(todo)} already in the library, {len(todo)} to fetch (about {len(todo) * 23 / 1000:.1f} MB)")
    if "--dry-run" in argv:
        return 0
    got, missing, newer, renamed, t0 = 0, [], [], [], time.time()
    for i, (n, c) in enumerate(todo, 1):
        try:
            f = fetch_one(n, c)
        except Exception as e:
            missing.append(f"{n} ({e.__class__.__name__})")
            f = None
        if f:
            got += 1
            if f[1] != APPLE_SET:
                newer.append(n)
            if f[2]:
                renamed.append(f"{n} -> {f[0]}")
        elif not missing or not missing[-1].startswith(n):
            missing.append(n)
        if i % 50 == 0:
            print(f"  {i}/{len(todo)} ({got} saved, {len(missing)} not found, {time.time() - t0:.0f} s)", flush=True)
        time.sleep(PAUSE_S)
    print(f"saved {got} ({len(newer)} from the newer Apple set {APPLE_NEWER}, {len(renamed)} under Emojipedia's own name),"
          f" not found {len(missing)}; library now {len(have())} emoji, {time.time() - t0:.0f} s")
    if renamed:
        print("Emojipedia's own names:", "; ".join(renamed[:40]) + (" ..." if len(renamed) > 40 else ""))
    if missing:
        print("not found on Emojipedia:", "; ".join(missing[:60]) + (" ..." if len(missing) > 60 else ""))
    print("RESULT " + json.dumps({"ok": True, "saved": got, "newer": newer[:300], "renamed": renamed[:300],
                                  "missing": missing[:300], "library": len(have())}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
