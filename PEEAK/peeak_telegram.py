r"""Phone pings through Telegram (user, 2026-11-22: "yes i want notifications also on my phone", "telegram sounds good").

The user makes a bot with @BotFather, pastes its token into peeak.'s Setup, and sends the bot one message. peeak. then
finds that chat and sends every notification that pings on the PC (the chime ones) to the phone as one short line:
title and a short text, never files, keys or links to private files.

Config: %APPDATA%\peeak\telegram.json {"token", "chat_id", "name", "on"} (per PC, never shipped, never sent to the page).
"""
import json, os, threading, time, urllib.error, urllib.parse, urllib.request

APPDATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak")
CONF = os.path.join(APPDATA, "telegram.json")


def jload(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def jsave(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.{os.getpid()}.{os.urandom(4).hex()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def _curl(url, params, timeout):
    """Windows' own curl.exe (it checks certificates with Windows itself). On this PC something between the PC and the
    internet (an antivirus web shield, most likely) signs HTTPS with its own certificate: Windows trusts it, Python's
    ssl doesn't (2026-11-22: "certificate verify failed ... self-signed certificate in certificate chain")."""
    import subprocess
    argv = ["curl.exe", "-sS", "--max-time", str(int(timeout)), url]
    for k, v in (params or {}).items():
        argv += ["--data-urlencode", f"{k}={v}"]
    r = subprocess.run(argv, capture_output=True, timeout=timeout + 10, creationflags=0x08000000)
    out = (r.stdout or b"").decode("utf-8", "replace")
    if not out.strip():
        raise RuntimeError(((r.stderr or b"").decode("utf-8", "replace").strip() or f"curl ended with {r.returncode}")[:200])
    return json.loads(out)


def _call(token, method, params=None, timeout=20):
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = urllib.parse.urlencode(params).encode() if params else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=timeout) as r:
            d = json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read())
        except Exception:
            d = {"ok": False, "description": f"HTTP {e.code}"}
    except urllib.error.URLError as e:
        if "CERTIFICATE_VERIFY_FAILED" not in str(e):
            raise RuntimeError(f"can't reach Telegram: {e.reason}")
        d = _curl(url, params, timeout)
    if not d.get("ok"):
        raise RuntimeError(d.get("description") or "Telegram said no")
    return d.get("result")


def status():
    c = jload(CONF, {}) or {}
    return {"set": bool(c.get("token")), "bot": c.get("name"), "chat": bool(c.get("chat_id")), "on": bool(c.get("on", True)),
            "checked": c.get("checked")}


def set_token(token):
    """Check the token with Telegram (getMe) and keep it. An empty token forgets it."""
    token = (token or "").strip()
    if not token:
        try:
            os.remove(CONF)
        except OSError:
            pass
        return {"ok": True, "telegram": status()}
    me = _call(token, "getMe")
    jsave(CONF, {"token": token, "name": "@" + (me.get("username") or "bot"), "chat_id": None, "on": True,
                 "checked": time.strftime("%Y-%m-%d %H:%M:%S")})
    find_chat()
    return {"ok": True, "telegram": status()}


def find_chat():
    """The private chat of whoever messaged the bot most recently (the user's "hi")."""
    c = jload(CONF, {}) or {}
    if not c.get("token"):
        return None
    ups = _call(c["token"], "getUpdates", {"timeout": 0}) or []
    chats = [((u.get("message") or {}).get("chat") or {}) for u in ups]
    chats = [ch for ch in chats if ch.get("type") == "private"]
    if chats:
        c["chat_id"] = chats[-1].get("id")
        jsave(CONF, c)
    return c.get("chat_id")


def set_on(on):
    c = jload(CONF, {}) or {}
    c["on"] = bool(on)
    jsave(CONF, c)
    return status()


def send(text, wait=False):
    """One line to the phone (in the background unless wait). Quietly does nothing when Telegram isn't set up."""
    c = jload(CONF, {}) or {}
    if not c.get("token") or not c.get("on", True):
        return False

    def go():
        try:
            chat = c.get("chat_id") or find_chat()
            if chat:
                _call(c["token"], "sendMessage", {"chat_id": chat, "text": text[:1000], "disable_web_page_preview": "true"})
        except Exception:
            pass
    if wait:
        go()
    else:
        threading.Thread(target=go, daemon=True).start()
    return True


def test():
    c = jload(CONF, {}) or {}
    if not c.get("token"):
        return {"ok": False, "error": "no bot token yet"}
    chat = c.get("chat_id") or find_chat()
    if not chat:
        return {"ok": False, "error": "send your bot one message in Telegram first (e.g. \"hi\"), then try again"}
    _call(c["token"], "sendMessage", {"chat_id": chat, "text": "peeak. is connected: you'll get your pings here."})
    return {"ok": True, "telegram": status()}


# ---------- answering from the phone (user, 2026-11-23: "instead of notifying me on my phone that claude needs me, i just
# send my answer through telegram then peeak. views it and maybe sends it to you ... or just give me options like you usually
# do ... when im far away from my laptop") ----------
# A "needs you" from a background fix or build goes out with a button per option. A tap, or a reply in your own words
# (reply to that message; with only one question waiting, any message), goes to that fix or build, which runs again with it.
# Only the saved chat is listened to. %APPDATA%\peeak\telegram_q.json keeps the open questions and the update offset.
QFILE = os.path.join(APPDATA, "telegram_q.json")
_QLOCK = globals().get("_QLOCK") or threading.Lock()
_DELIVERING = globals().get("_DELIVERING") or set()     # questions whose answer is on its way (a double tap sends one)


def _deliver_once(c, qid, q, answer):
    with _QLOCK:
        if qid in _DELIVERING:
            return
        _DELIVERING.add(qid)
    try:
        threading.Thread(target=_deliver, args=(c, qid, q, answer), daemon=True).start()
    except BaseException:                                # no thread, no delivery: the question can be answered again
        with _QLOCK:
            _DELIVERING.discard(qid)
        raise
LISTEN_NAME = "peeak-telegram-listen"


def _q():
    d = jload(QFILE, {}) or {}
    d.setdefault("offset", 0); d.setdefault("qs", {})
    return d


def _qsave(d):
    cut = time.time() - 14 * 86400                       # forget questions after two weeks
    d["qs"] = {k: v for k, v in d["qs"].items() if v.get("t", 0) > cut}
    jsave(QFILE, d)


def _kb(rows):
    return json.dumps({"inline_keyboard": rows})


def ask(kind, key, code, question, options=None):
    """Send a "needs you" with answer buttons. Returns the question id, or None when Telegram isn't set up."""
    c = jload(CONF, {}) or {}
    if not c.get("token") or not c.get("on", True):
        return None
    chat = c.get("chat_id") or find_chat()
    if not chat:
        return None
    import hashlib
    qid = hashlib.sha1(f"{kind}|{key}|{time.time()}".encode()).hexdigest()[:8]
    opts = [str(o).strip()[:120] for o in (options or []) if str(o).strip()][:4]
    text = (f"❓ {code or 'peeak.'} needs you\n\n{str(question)[:1500]}\n\n"
            + ("Tap an answer, or reply to this message in your own words." if opts else "Reply to this message with your answer."))
    rows = [[{"text": o[:60], "callback_data": f"a|{qid}|{i}"}] for i, o in enumerate(opts)]
    params = {"chat_id": chat, "text": text, "disable_web_page_preview": "true"}
    if rows:
        params["reply_markup"] = _kb(rows)
    try:
        m = _call(c["token"], "sendMessage", params)
    except Exception:
        return None
    with _QLOCK:
        d = _q()
        d["qs"][qid] = {"kind": kind, "key": key, "code": code, "question": str(question)[:1500], "options": opts,
                        "msg": m.get("message_id"), "t": time.time(), "open": True}
        _qsave(d)
    return qid


def answered_elsewhere(kind, key, text):
    """The question was answered in peeak. itself: say so under the Telegram message and take its buttons away."""
    c = jload(CONF, {}) or {}
    with _QLOCK:
        d = _q()
        hit = [(qid, q) for qid, q in d["qs"].items() if q.get("open") and q.get("kind") == kind and q.get("key") == key]
        for qid, q in hit:
            q["open"] = False
        _qsave(d)
    for qid, q in hit:
        try:
            _call(c["token"], "editMessageText", {"chat_id": c.get("chat_id"), "message_id": q["msg"],
                                                  "text": f"✅ {q.get('code') or ''} answered in peeak.: {str(text)[:300]}\n\n{q['question'][:800]}"})
        except Exception:
            pass


def _reply(c, text, reply_to=None, rows=None):
    p = {"chat_id": c["chat_id"], "text": text[:1500], "disable_web_page_preview": "true"}
    if reply_to:
        p["reply_to_message_id"] = reply_to
    if rows:
        p["reply_markup"] = _kb(rows)
    try:
        return _call(c["token"], "sendMessage", p)
    except Exception:
        return None


def _deliver(c, qid, q, answer):
    """Hand the answer to the engine (or the Setup test), then tell the phone what happened."""
    import importlib, sys
    recorded = False
    try:
        if q.get("kind") == "test":
            res = {"ok": True}
        else:
            eng = sys.modules.get("peeak_engine") or importlib.import_module("peeak_engine")
            res = eng.answer(q["kind"], q["key"], answer, src="telegram")
        with _QLOCK:
            d = _q()
            if qid in d["qs"]:
                d["qs"][qid].update(open=False, answer=answer)
            _qsave(d)
        recorded = True
    finally:
        if not recorded:                                 # it failed on the way: not "on its way" forever, a new tap tries again
            with _QLOCK:
                _DELIVERING.discard(qid)
    try:
        _call(c["token"], "editMessageText", {"chat_id": c["chat_id"], "message_id": q["msg"],
                                              "text": f"{'✅' if res.get('ok') else '⚠'} {q.get('code') or ''}: {q['question'][:900]}\n\nYour answer: {answer[:300]}"})
    except Exception:
        pass
    if not res.get("ok"):
        return _reply(c, f"Couldn't use that: {res.get('error') or 'the question was already answered'}.")
    if q.get("kind") == "test":
        return _reply(c, f"Got it: \"{answer[:200]}\". That was only a test, so nothing runs. Real questions work the same way. 👍")
    _reply(c, f"Got it 👍 {q.get('code') or 'It'} runs again with your answer. I'll ping you when it's done.",
           rows=[[{"text": "📌 Always answer this way", "callback_data": f"s|{qid}"}]])


def _handle(c, u):
    cq = u.get("callback_query")
    if cq:
        if str(((cq.get("message") or {}).get("chat") or {}).get("id")) != str(c["chat_id"]):
            return
        data = str(cq.get("data") or "").split("|")
        d = _q()
        q = d["qs"].get(data[1]) if len(data) > 1 else None
        note = "Got it"
        if not q:
            note = "That question is gone"
        elif data[0] == "a":
            if not q.get("open"):
                note = "Already answered"
            else:
                try:
                    ans = q["options"][int(data[2])]
                except (IndexError, ValueError):
                    ans = None
                if ans:
                    _deliver_once(c, data[1], q, ans)
        elif data[0] == "s" and q.get("answer"):
            try:
                import importlib, sys
                S = sys.modules.get("peeak_standing") or importlib.import_module("peeak_standing")
                r = S.add(q["question"][:300], q["answer"], "all", None, source=f"your answer on Telegram ({q.get('code') or ''})")
                note = f"Saved as {r['answer']['id']}" if r.get("ok") else "Couldn't save it"
                if r.get("ok"):
                    _call(c["token"], "editMessageText", {"chat_id": c["chat_id"], "message_id": cq["message"]["message_id"],
                                                          "text": f"📌 Saved as standing answer {r['answer']['id']}: peeak. answers this way from now on (edit it in Standing answers)."})
            except Exception:
                note = "Couldn't save it"
        try:
            _call(c["token"], "answerCallbackQuery", {"callback_query_id": cq["id"], "text": note})
        except Exception:
            pass
        return
    m = u.get("message") or {}
    if str((m.get("chat") or {}).get("id")) != str(c["chat_id"]) or not m.get("text"):
        return
    text = m["text"].strip()
    d = _q()
    open_qs = {k: v for k, v in d["qs"].items() if v.get("open")}
    if text.lower() in ("/start", "/help", "help", "/status", "status"):
        return _reply(c, (f"{len(open_qs)} question{'s' if len(open_qs) != 1 else ''} waiting for you." if open_qs else "Nothing is waiting for you right now 👍")
                      + "\nWhen peeak. needs you, the question comes here: tap an answer or reply to it in your own words.")
    rt = (m.get("reply_to_message") or {}).get("message_id")
    qid = next((k for k, v in open_qs.items() if v.get("msg") == rt), None) if rt else None
    if not qid and not rt and len(open_qs) == 1:
        qid = next(iter(open_qs))
    if qid:
        _deliver_once(c, qid, open_qs[qid], text)
    elif open_qs:
        _reply(c, "Which question is that for? Reply to the question's message (swipe it left) so I know.", reply_to=m.get("message_id"))
    else:
        _reply(c, "Nothing is waiting for you right now 👍 I'll send a question here when peeak. needs you.", reply_to=m.get("message_id"))


def _paused():
    """peeak. paused (Setup ▸ Pause peeak., peeak_engine.paused()): the listener rests, so no answer queues work."""
    try:
        p = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak", "engine.json")
        return bool((jload(p, {}) or {}).get("paused"))
    except Exception:
        return False


def _listen():
    while True:
        c = jload(CONF, {}) or {}
        if not c.get("token") or not c.get("chat_id") or not c.get("on", True) or _paused():
            time.sleep(20)
            continue
        try:
            d = _q()
            ups = _call(c["token"], "getUpdates", {"offset": d["offset"], "timeout": 25,
                                                   "allowed_updates": json.dumps(["message", "callback_query"])}, timeout=35) or []
            for u in ups:
                with _QLOCK:
                    d = _q(); d["offset"] = max(d["offset"], u["update_id"] + 1); _qsave(d)
                try:
                    _handle(c, u)
                except Exception:
                    pass
        except Exception:
            time.sleep(10)


def ensure_listener():
    """Start the phone listener once per peeak. run (a module reload doesn't start a second one)."""
    if any(t.name == LISTEN_NAME and t.is_alive() for t in threading.enumerate()):
        return False
    threading.Thread(target=_listen, name=LISTEN_NAME, daemon=True).start()
    return True


def ask_test():
    """Setup's "Try answering from your phone": a sample question with two buttons; nothing runs."""
    qid = ask("test", "test", "Test", "This is a test question from peeak. Which pot style do you like best?",
              ["The pot", "RPM gauge", "Hammer & anvil"])
    return {"ok": bool(qid), "error": None if qid else "Telegram isn't set up (or your chat isn't found yet)"}
