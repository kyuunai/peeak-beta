"""PreToolUse guard for the lead's AI rules (team Slack, 2026-11-27).

1. Seedance on Revana = 480p ONLY. Revana's default resolution is 720p, so a missing resolution is refused too, and
   so is draft_id (it re-renders the shot at 1080p).
2. Higgsfield is only for the Topaz upscale: a new `higgsfield generate create <model>` is refused unless the
   model is a Topaz one. Jobs already running there can still be waited on and downloaded.

Wired in C:\\Users\\the editor\\.claude\\settings.json (hooks -> PreToolUse), so it covers every session and peeak. worker.
Prints a deny decision, or nothing to let the call through. `--selftest` runs the checks below.
"""
import json
import re
import shlex
import sys

WHY = "the lead's rule, 2026-11-27"
# the Higgsfield CLI as the command being run: at the start or after ; & | or a newline, maybe after PowerShell's & or npx,
# maybe with a path (a quoted one may hold spaces). The same words inside an echo, a grep or a note never match.
_N, _E = r"(?:@higgsfield/cli|higgsfield|higgs|hf)", r"(?:\.(?:cmd|exe|ps1))?"   # the name must end its path (a quoted one too)
HF_CMD = re.compile(r"(?:^|[;&|\n])\s*(?:&\s*)?(?:npx\s+(?:-\S+\s+)*)?"
                    rf"""(?:"(?:[^"\n]*[\\/])?{_N}{_E}"|'(?:[^'\n]*[\\/])?{_N}{_E}'|(?:[^\s"';&|]*[\\/])?{_N}{_E})"""
                    r"\s+(?P<rest>[^;&|\n]*)", re.I)
VALUE_FLAGS = {"--prompt", "-p", "--image", "--images", "--video", "--videos", "--audio", "--duration", "--resolution",
               "--aspect", "--aspect-ratio", "--ratio", "--seed", "--workspace", "--preset", "--style", "--negative-prompt",
               "--quality", "--count", "--output", "-o", "--out", "--file"}   # flags whose next word is their value


def hf_model(rest):
    """The model a `higgsfield [flags] generate create <model>` call makes; "" for a create with no model (--help);
    None when the call isn't a generate create."""
    try:
        toks = shlex.split(rest)
    except ValueError:
        toks = rest.split()
    low = [t.lower() for t in toks]
    i = 0
    while i < len(low) and low[i].startswith("-"):                    # global flags before the command (--json)
        i += 1 if "=" in low[i] or low[i] not in VALUE_FLAGS else 2
    if low[i:i + 2] != ["generate", "create"]:
        return None
    i += 2
    while i < len(low):
        if low[i].startswith("-"):
            i += 1 if "=" in low[i] or low[i] not in VALUE_FLAGS else 2
            continue
        return low[i]
    return ""


def verdict(tool, inp):
    """The reason to refuse this call, or None."""
    # Revana by name (headless runs, the plugin) or, in the desktop app, which names it by an account's connector id, by
    # its required idempotency_key: every real Revana generate_video call carries one, so no id is kept here (2026-11-27)
    if tool.endswith("__generate_video") and (re.search(r"revana", tool, re.I) or "idempotency_key" in inp):
        model = str(inp.get("model") or "seedance-2.5").lower()   # Revana's default model is seedance-2.5
        if model.startswith("seedance"):
            if inp.get("draft_id"):
                return f"draft_id re-renders the Seedance shot at 1080p. Seedance = 480p ONLY ({WHY})."
            res = str(inp.get("resolution") or "").lower()
            if res != "480p":
                got = res or "none, and Revana defaults to 720p"
                return (f"Seedance = 480p ONLY ({WHY}): set resolution \"480p\" (got {got}). "
                        "Then upscale the clip on Higgsfield with Topaz before it goes into the edit.")
    if tool in ("Bash", "PowerShell"):
        for m in HF_CMD.finditer(str(inp.get("command") or "")):
            model = hf_model(m.group("rest"))
            if model and not model.startswith("topaz"):
                return (f"Higgsfield is only for the Topaz upscale now ({WHY}): make {model} on Revana instead. "
                        "A job already running on Higgsfield can still be waited on and used.")
    return None


def _selftest():
    rv = "mcp__claude_ai_Revana__generate_video"
    assert verdict(rv, {"prompt": "x", "idempotency_key": "k" * 8})                      # default seedance, default 720p
    assert verdict(rv, {"model": "seedance-2.5", "resolution": "720p"})
    assert verdict(rv, {"model": "seedance-2.5", "resolution": "1080p"})
    assert verdict(rv, {"draft_id": "abc", "resolution": "1080p"})
    assert verdict(rv, {"model": "seedance-2.5-flash"})
    assert verdict(rv, {"model": "seedance-2.5", "resolution": "480p"}) is None
    assert verdict(rv, {"model": "seedance-2.5", "resolution": "480P", "mode": "extend"}) is None
    assert verdict(rv, {"model": "kling-4.0", "resolution": "1080p"}) is None             # Kling isn't capped
    assert verdict("mcp__plugin_revana_revana__generate_video", {"resolution": "720p"})   # the plugin's name too
    dv, k8 = "mcp__desktop_app_connector__generate_video", {"idempotency_key": "k" * 8}   # the app names it by an account id
    assert verdict(dv, dict(k8, model="seedance-2.5", resolution="720p"))
    assert verdict(dv, dict(k8, prompt="x"))                                            # default seedance, default 720p
    assert verdict(dv, dict(k8, model="seedance-2.5", resolution="480p")) is None
    assert verdict(dv, dict(k8, model="kling-4.0", resolution="720p")) is None
    assert verdict("mcp__claude_ai_Revana__get_quote", {"resolution": "1080p"}) is None   # quotes are free
    assert verdict("Bash", {"command": "higgsfield generate create kling4_0 --prompt hi"})
    assert verdict("Bash", {"command": '"$APPDATA/npm/higgsfield.cmd" --json generate create seedance_2_5 --prompt x'})
    assert verdict("PowerShell", {"command": '& "C:\\Users\\the editor\\AppData\\Roaming\\npm\\higgsfield.cmd" generate create nano_banana_pro'})
    assert verdict("Bash", {"command": "hf generate create gpt_image_2"})
    assert verdict("Bash", {"command": "higgsfield generate create topaz_video --video up_1"}) is None
    assert verdict("Bash", {"command": "higgsfield generate create topaz_hyperion_2_5 --video up_1"}) is None
    assert verdict("Bash", {"command": "higgsfield generate wait job_1 && higgsfield generate list"}) is None
    assert verdict("Bash", {"command": "higgsfield generate cost kling4_0 --duration 5"}) is None
    assert verdict("Bash", {"command": "higgsfield generate create --help"}) is None
    assert verdict("Bash", {"command": "git status"}) is None
    # review 2026-11-27: mentions in text pass, flag-first Topaz passes, .ps1 / npx / spaced paths / chained calls are caught
    assert verdict("Bash", {"command": "echo 'higgsfield generate create kling4_0'"}) is None
    assert verdict("Bash", {"command": "git log --grep='hf generate create x'"}) is None
    assert verdict("Bash", {"command": 'grep -rn "higgsfield generate create kling4_0" pack | head'}) is None
    assert verdict("Bash", {"command": "higgsfield generate create --video up_1 topaz_video"}) is None
    assert verdict("Bash", {"command": "higgsfield generate create --duration 5 topaz_video"}) is None
    assert verdict("PowerShell", {"command": "higgsfield.ps1 generate create kling4_0"})
    assert verdict("Bash", {"command": "cd /tmp && higgsfield generate create kling4_0"})
    assert verdict("Bash", {"command": 'higgsfield generate create kling4_0 --prompt "topaz look"'})
    assert verdict("Bash", {"command": "npx -y @higgsfield/cli generate create kling4_0"})
    assert verdict("PowerShell", {"command": '& "C:\\Program Files\\hf cli\\higgsfield.cmd" generate create kling4_0'})
    fv = "mcp__friends_app_connector__generate_video"     # another PC's app names Revana by its own id (not id-shaped here: the share scrubs those)
    assert verdict(fv, {"model": "seedance-2.5", "resolution": "720p", "idempotency_key": "k" * 8})
    assert verdict(fv, {"model": "seedance-2.5", "resolution": "480p", "idempotency_key": "k" * 8}) is None
    assert verdict(fv, {"prompt": "x"}) is None                                         # not Revana: no idempotency_key
    print("ai_rules_guard selftest: ok")


def main():
    if "--selftest" in sys.argv:
        return _selftest()
    try:
        d = json.load(sys.stdin)
    except ValueError:
        return
    why = verdict(str(d.get("tool_name") or ""), d.get("tool_input") or {})
    if why:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                 "permissionDecision": "deny", "permissionDecisionReason": why}}))


if __name__ == "__main__":
    main()
