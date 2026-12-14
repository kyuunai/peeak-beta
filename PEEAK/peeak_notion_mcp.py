r"""peeak. reads Notion itself, through Notion's own MCP server (mcp.notion.com), signed in as the editor (2026-11-26, the
user: "a fix that doesn't involve api keys for notion, since im not an admin"). The same access and the same query tool the
Claude Notion connector uses, without a Claude run in between: a read takes a second or two, costs no Claude usage and keeps
going when Claude's usage limit is hit. Read-only: peeak. only ever calls READ_TOOLS (the job rows; since 2026-12-14 also the
editor's name and the job boards' views, so a friend with no admin and no Claude Notion connector still gets set up).

Sign-in is standard OAuth 2.1 with PKCE: peeak. registers itself as a public client, opens Notion's consent page in the
browser, and Notion sends the browser back to /api/notion/mcp/callback on this PC. The tokens are kept in
%APPDATA%\peeak\notion_mcp.json (a secret: never logged, never exported, never sent to the page) and renewed by themselves.
"""
import base64, hashlib, json, os, secrets, threading, time, urllib.error, urllib.parse, urllib.request

APPDATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "peeak")
STORE = os.path.join(APPDATA, "notion_mcp.json")
BASE = "https://mcp.notion.com"
MCP_URL = BASE + "/mcp"
PROTOCOL = "2025-06-18"
TOOL = "notion-query-data-sources"
READ_TOOLS = (TOOL, "notion-get-users", "notion-search", "notion-fetch")   # call() refuses every other tool
_LOCK = globals().get("_LOCK") or threading.RLock()
_PENDING = globals().get("_PENDING") or {}           # state -> {verifier, redirect, at}: sign-ins started in this run
_SESSION = globals().get("_SESSION") or {"id": None}


class NotConnected(RuntimeError):
    pass


def _load():
    """For showing (status()): {} when the file can't be read. Never for a read-change-save: that's _load_strict."""
    try:
        with open(STORE, encoding="utf-8") as f:
            return json.load(f) or {}
    except (OSError, ValueError):
        return {}


def _load_strict():
    """For a read-change-save under _LOCK: missing = {}, busy = peeak_store.Busy (so nothing is saved), broken = kept aside and
    its backup used. A failed read never comes back as {} to be saved over client_id and the tokens (review 2026-12-04)."""
    import peeak_store
    return peeak_store.load_strict(STORE, {})


def _save(d):
    os.makedirs(APPDATA, exist_ok=True)
    tmp = f"{STORE}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(tmp, STORE)


def _http(url, data=None, headers=None, form=False, timeout=30):
    """POST (data given) or GET; returns (status, headers, body text). HTTP errors come back as their status, not raised."""
    body = None
    h = dict(headers or {})
    if data is not None:
        body = (urllib.parse.urlencode(data) if form else json.dumps(data)).encode("utf-8")
        h.setdefault("Content-Type", "application/x-www-form-urlencoded" if form else "application/json")
    req = urllib.request.Request(url, data=body, headers=h, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.headers, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read().decode("utf-8", "replace")


def status():
    """For Setup and Control: connected or not, and since when; failing: the last call failed, since when and why (signed in
    isn't the same as reading: friends' bug reports, 2026-12-01). Never the tokens."""
    d = _load()
    err = d.get("last_error")
    return {"connected": bool(d.get("refresh_token") or d.get("access_token")), "since": d.get("connected_at"),
            "last_read": d.get("last_read"), "last_error": err, "failing_since": d.get("failing_since") if err else None}


def start(redirect):
    """Step 1: register peeak. (once per redirect address) and return Notion's consent page to open in the browser."""
    with _LOCK:
        d = _load_strict()
        client_id = d.get("client_id") if d.get("redirect") == redirect else (d.get("next") or {}).get("client_id") \
            if (d.get("next") or {}).get("redirect") == redirect else None
        if not client_id:
            st, _, txt = _http(BASE + "/register", {"client_name": "peeak.", "redirect_uris": [redirect],
                                                    "grant_types": ["authorization_code", "refresh_token"],
                                                    "response_types": ["code"], "token_endpoint_auth_method": "none"})
            if st not in (200, 201):
                raise RuntimeError(f"Notion refused to register peeak. ({st}): {txt[:200]}")
            client_id = json.loads(txt)["client_id"]
            # the new registration waits beside the old one: its tokens only replace the old ones when the sign-in finishes
            # (friends' bug reports, 2026-12-01: a Connect on another port dropped the working sign-in first)
            d["next"] = {"client_id": client_id, "redirect": redirect}
            _save(d)
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        state = secrets.token_urlsafe(24)
        for k in [k for k, v in _PENDING.items() if time.time() - v["at"] > 900]:
            _PENDING.pop(k, None)
        _PENDING[state] = {"verifier": verifier, "redirect": redirect, "at": time.time(), "client_id": client_id}
        q = {"response_type": "code", "client_id": client_id, "redirect_uri": redirect, "code_challenge": challenge,
             "code_challenge_method": "S256", "state": state, "scope": "default", "resource": MCP_URL}
        return BASE + "/authorize?" + urllib.parse.urlencode(q)


def finish(code, state):
    """Step 2, Notion's redirect: only a sign-in this peeak. started (its state) is accepted."""
    p = _PENDING.pop(state or "", None)
    if not p or time.time() - p["at"] > 900:
        raise RuntimeError("this sign-in link is old or wasn't started here: press Connect Notion again")
    with _LOCK:
        d = _load_strict()
        cid = p.get("client_id") or d.get("client_id")
        st, _, txt = _http(BASE + "/token", {"grant_type": "authorization_code", "code": code, "redirect_uri": p["redirect"],
                                             "client_id": cid, "code_verifier": p["verifier"], "resource": MCP_URL}, form=True)
        if st != 200:
            raise RuntimeError(f"Notion didn't give peeak. its sign-in ({st}): {txt[:200]}")
        d = {k: v for k, v in d.items() if k not in ("next", "access_token", "refresh_token", "expires_at")}
        d.update(client_id=cid, redirect=p["redirect"])
        _keep(d, json.loads(txt))
        d.update(connected_at=time.strftime("%Y-%m-%d %H:%M:%S"), last_error=None, failing_since=None)
        _save(d)
        _SESSION["id"] = None


def _keep(d, tok):
    d["access_token"] = tok["access_token"]
    if tok.get("refresh_token"):
        d["refresh_token"] = tok["refresh_token"]
    d["expires_at"] = time.time() + float(tok.get("expires_in") or 3600) - 60


def disconnect():
    with _LOCK:
        d = _load_strict()
        _save({k: v for k, v in d.items() if k in ("client_id", "redirect")})
        _SESSION["id"] = None


def _token(force=False):
    with _LOCK:
        d = _load_strict()
        if not d.get("access_token") and not d.get("refresh_token"):
            raise NotConnected("Notion isn't connected for peeak. (Setup ▸ Connect Notion)")
        if force or not d.get("access_token") or time.time() >= float(d.get("expires_at") or 0):
            if not d.get("refresh_token"):
                raise NotConnected("Notion's sign-in ran out: Setup ▸ Connect Notion again")
            st, _, txt = _http(BASE + "/token", {"grant_type": "refresh_token", "refresh_token": d["refresh_token"],
                                                 "client_id": d.get("client_id"), "resource": MCP_URL}, form=True)
            if st != 200:
                if st in (400, 401):       # the refresh token was revoked or expired: only a new sign-in helps
                    d.pop("access_token", None); d.pop("refresh_token", None); d["last_error"] = f"sign-in ended ({st})"; _save(d)
                    raise NotConnected("Notion's sign-in ended: Setup ▸ Connect Notion again")
                raise RuntimeError(f"Notion's token server answered {st}")
            _keep(d, json.loads(txt))
            _save(d)
            _SESSION["id"] = None
        return d["access_token"]


def _rpc_body(text):
    """An MCP answer arrives as JSON or as a server-sent event stream: the last JSON-RPC message with a result or error."""
    text = text.strip()
    if text.startswith("{"):
        return json.loads(text)
    msg = None
    for line in text.splitlines():
        if line.startswith("data:"):
            try:
                m = json.loads(line[5:].strip())
            except ValueError:
                continue
            if "result" in m or "error" in m:
                msg = m
    if msg is None:
        raise RuntimeError("Notion's MCP server sent no answer")
    return msg


def _post(payload, tok):
    h = {"Authorization": f"Bearer {tok}", "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": PROTOCOL}
    if _SESSION["id"]:
        h["Mcp-Session-Id"] = _SESSION["id"]
    return _http(MCP_URL, payload, headers=h, timeout=60)


def _session(tok):
    if _SESSION["id"]:
        return
    st, hd, txt = _post({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                         "params": {"protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": {"name": "peeak.", "version": "1"}}}, tok)
    if st != 200:
        raise RuntimeError(f"Notion's MCP server refused to start ({st}): {txt[:600]}" if st != 401 else "unauthorized")
    _SESSION["id"] = hd.get("Mcp-Session-Id") or ""
    _post({"jsonrpc": "2.0", "method": "notifications/initialized"}, tok)


def call(name, arguments):
    """One tool call; the text the tool answered (what the Claude connector hands Claude). A dropped session or an expired
    token is fixed once, then the call is tried again. A failure is kept for Setup (last_error, failing_since). Only READ_TOOLS:
    peeak. never changes anything in Notion."""
    if name not in READ_TOOLS:
        raise ValueError(f"peeak. only reads Notion: {name} isn't one of its read tools")
    try:
        return _call(name, arguments)
    except Exception as e:
        _note(last_error=f"{time.strftime('%Y-%m-%d %H:%M:%S')} {e}"[:800], failing_since=time.strftime("%Y-%m-%d %H:%M:%S"))
        raise


def _note(**kw):
    """Keep a call's outcome in the store (failing_since only when not failing already). A store that can't be read now
    (busy) is left as it is: only a strict read is ever saved back."""
    import peeak_store
    with _LOCK:
        try:
            d = _load_strict()
        except peeak_store.Busy:
            return
        if kw.get("failing_since") and d.get("failing_since"):
            kw["failing_since"] = d["failing_since"]
        d.update(kw)
        _save(d)


def _call(name, arguments):
    for attempt in range(2):
        tok = _token(force=attempt > 0)
        try:
            with _LOCK:                    # one initialize at a time: parallel query_view calls share the one session
                _session(tok)
        except RuntimeError as e:
            if str(e) == "unauthorized" and attempt == 0:
                continue
            raise
        st, _, txt = _post({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": name, "arguments": arguments}}, tok)
        if st in (401, 404) and attempt == 0:   # 401: the token; 404: the server forgot the session
            _SESSION["id"] = None
            continue
        if st != 200:
            raise RuntimeError(f"Notion's MCP server answered {st}: {txt[:600]}")
        m = _rpc_body(txt)
        if m.get("error"):
            raise RuntimeError(f"Notion: {str(m['error'].get('message') or m['error'])[:600]}")
        res = m.get("result") or {}
        out = "".join(c.get("text", "") for c in res.get("content") or [] if isinstance(c, dict))
        if res.get("isError"):
            raise RuntimeError(f"Notion: {out[:600]}")
        _note(last_read=time.strftime("%Y-%m-%d %H:%M:%S"), last_error=None, failing_since=None)
        return out
    raise RuntimeError("Notion's MCP server kept refusing peeak.'s sign-in")


PAGE_SIZES = (100, 25, 10)                           # rows asked for per page, largest first
_PAGE = globals().get("_PAGE") or {}                 # view -> the page size Notion last took for it


def query_view(view_url, cursor=None):
    """A saved board view, one page of up to 100 rows: the same input peeak. gave the Claude connector. Notion refuses a page
    whose rows mention over 1000 people and pages (2026-12-04, 1.0.25: Content Pipeline ▸ Editing at 100 rows, fine at 25),
    so that page is asked for again with 25, then 10 rows; the view keeps the size that worked, and next_cursor goes on from there.
    shortcut: a view keeps its smaller pages until peeak. restarts, even after its rows thin out."""
    sizes = PAGE_SIZES[PAGE_SIZES.index(_PAGE.get(view_url, PAGE_SIZES[0])):]
    for size in sizes:
        data = {"mode": "view", "view_url": view_url, "page_size": size}
        if cursor:
            data["start_cursor"] = cursor
        try:
            out = call(TOOL, {"data": data})
        except RuntimeError as e:
            if "mention targets" not in str(e) or size == sizes[-1]:
                raise
            continue
        _PAGE[view_url] = size
        return out
