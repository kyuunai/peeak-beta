---
name: peeak-setup
description: Set up peeak. (the review app in PEEAK\) and everything Claude needs around it on this PC, the way connectors are set up. That covers the Notion, Google Drive, Pics.io and Higgsfield connectors, Claude in Chrome for Frame.io and big Drive files, the editor, the media folders, Python/ffmpeg/CapCut, and the mother tabs (the Claude tabs peeak.'s Setup names for clip jobs and AI ads). Use it when the user says "set up peeak", "connect everything" or "check my setup", or types "be the peeak. mother tab" (or "... for clip jobs" / "... for AI ads") in a tab. Also use it when a PEEAKREQ "setup" request comes in from peeak.'s Setup button, and once at the start of a session in this folder when PEEAK\ exists but %APPDATA%\peeak\connections.json doesn't (a new PC, or a friend's laptop).
---

# peeak. setup (user, 2026-11-20: "claude can automatically detect peeak. on their laptops so that it can easily set it up like the connectors for everything")

peeak. is the editor's review app. It lives in `PEEAK\` beside this brain, made by kyu, powered by Claude. This skill gets a PC ready for it and records what's connected, so peeak.'s Setup panel can show it. Work through the steps in order. Say what you find in plain words, and ask before installing anything or changing a setting.

## 1. Detect and read the state
- peeak. is here if `PEEAK\peeak_app.py` exists, or `%LOCALAPPDATA%\Programs\peeak\peeak.exe`. If neither exists, say so and stop.
- Run `"%LOCALAPPDATA%\Programs\Python\Python312\python.exe" -X utf8 PEEAK\peeak_setup.py --json`, or any Python 3.12 if that path is missing. It reports:
  - the app (running, port, version);
  - the saved editor;
  - the checks (Python with OpenCV/numpy/Pillow, ffmpeg, CapCut, the brain and tools, media folders, the Pics.io key, the watchers);
  - the connections recorded last time, and a `todo` list.
- No Python at all yet: that is the first thing to fix (step 4).

## 2. Connections (like connectors)
Check each one yourself. Only you can see your own tools.

| key | service | how to tell it's connected |
|---|---|---|
| `notion` | Notion | Notion tools (notion-search, notion-fetch, notion-query-data-sources…) are among your tools |
| `google_drive` | Google Drive | Google Drive tools (search_files, list_recent_files…) are available |
| `picsio` | Pics.io | picsio_search_assets / picsio_get_asset are available |
| `revana` | Revana | Revana's tools (get_balance, get_quote, generate_video…) are available. Since 2026-11-27 it makes every AI image and video (the Lead Editor's rule). Only needed for AI ads, so "not needed" if they don't make AI ads |
| `higgsfield` | Higgsfield | Higgsfield's tools (balance, models_list…) are available and the `higgsfield` CLI answers `higgsfield account --help` while signed in. Only for the Topaz upscale of AI clips, so "not needed" if they don't make AI ads |
| `chrome` | Claude in Chrome | the claude-in-chrome tools answer; list_connected_browsers shows a browser |
| `frameio` | Frame.io | read through Chrome from f.io share links: "connected" when `chrome` is connected, else "missing" |

- For anything missing:
  - Use the connector registry tools (`list_connectors`, then `suggest_connectors`) to put up the connect card for that service, so the user connects it with their own account.
  - For Claude in Chrome, point them to the Chrome extension, and to "Preferred browser" in the Claude app's settings.
  - Never sign in, type passwords or keys, or approve OAuth for them.
- Then record what you found, for peeak.'s Setup panel:
  `python PEEAK\peeak_setup.py --save-connections "{\"notion\":\"connected\",\"google_drive\":\"connected\",\"picsio\":\"missing\",\"revana\":\"not needed\",\"higgsfield\":\"not needed\",\"chrome\":\"connected\",\"frameio\":\"connected\"}"`
  Each value is connected, missing or "not needed".
- When they make AI ads, the team's AI rules guard goes in too (the Lead Editor's rule: Seedance on Revana at 480p only, Higgsfield for the Topaz upscale only). Ask first, then add it to `~/.claude/settings.json` under hooks > PreToolUse, keeping every hook already there: matcher `Bash|PowerShell|mcp__.*__generate_video`, command `"<python.exe>" -I "<BETA-01>\tools\ai_rules_guard.py"` (forward slashes are fine). Check it with `python tools\ai_rules_guard.py --selftest`.

## 3. The editor and peeak.'s own settings
- **Editor:** if `peeak_setup.py` shows none, do CLAUDE.md's first-run step:
  - ask "What's your editor name on Notion?";
  - look it up with notion-get-users and confirm in one line;
  - save it with `tools\set_editor.py --name … --id … --email …`.
  - Never guess an id, and never use the signed-in account.
  - peeak.'s login then offers that editor.
- **Notion job views** (friends' bug reports, 2026-12-01: the installed kit ships without the boards' links, so peeak. never got the job list):
  - run `python -I -X utf8 tools\notion_views.py --check`. OWN or SAVED: nothing to do.
  - NEEDED: with the Notion connector, `notion-search` for "Content Pipeline" and "Creator Program Pipeline". `notion-fetch` each board's job database (the Content Pipeline page holds it as "All Concepts"); its `<views>` list names every view with its `view://` link.
  - Take the views named exactly: Content Pipeline "Ready for Editing", "Editing", "Final QA"; Creator Program Pipeline "Ready for Editing", "Editing". Never guess a link: a view you can't find, say which and leave it out.
  - Save them: `python -I -X utf8 tools\notion_views.py --save "[{\"board\":\"Content Pipeline\",\"view\":\"Editing\",\"url\":\"view://...\"}, ...]"` (it keeps the rest of manly-config.json).
  - Then peeak. ▸ Refresh reads the job list. If a view is refused, peeak.'s Setup (Check Notion every …) says which, and it tries again later by itself.
- **Media folders** (where the Media tab finds B-roll):
  - ask where their B-roll clips are;
  - with peeak. running, save them with `POST http://127.0.0.1:<port.json port>/api/media/folders {"folders": ["D:\\B-roll", …]}`, or have them use peeak. ▸ Setup ▸ Choose a folder.
  - With none chosen, peeak. uses `library_dir` from `%USERPROFILE%\.claude\manly-config.json`.
- **Keys** stay the user's to paste, never yours to type:
  - the optional Notion key goes in peeak. ▸ Notion;
  - the Pics.io key goes in `Desktop\PICS API.txt` (only needed for "Get it"; without it you fetch Pics.io clips with the connector).

## 4. Programs (ask first, one line each)
- Python 3.12: from python.org, or `winget install Python.Python.3.12`. Then `python -m pip install opencv-python numpy pillow`.
- ffmpeg: `winget install Gyan.FFmpeg`.
- CapCut: the user installs it from capcut.com.
- WebView2: built into Windows 10/11. peeak. won't open without it: `winget install Microsoft.EdgeWebView2Runtime`.
- Updates: from 1.0.23 the installed peeak. updates itself from the kit's public GitHub releases (<github account>/peeak-beta), with no GitHub sign-in. On 1.0.20 or older, the user runs the newest installer from that repo's Releases by hand once.
- peeak. itself: the beta installer (peeak-<version>-beta-setup.exe) when there is one, else `PEEAK\.venv\Scripts\pythonw.exe PEEAK\peeak_app.py` after `python -m venv PEEAK\.venv` and `PEEAK\.venv\Scripts\pip install pywebview pystray pillow numpy`.

## 5. Mother tabs (so peeak.'s buttons reach Claude, and every job gets its own tab)
User, 2026-11-27: "me and my friends can put whatever tab name we want as long as its existing in claude, peeak. will check if claude has that tab then start making jobs for them in that tab, those tabs will work as the mother tabs for each type of job, either clip or ai" (BETA 0.05 PR-SESSION-02).
- peeak.'s Setup has two rows with a name box each: **Claude for clip jobs** and **Claude for AI ads** (peeak.'s `clip_tab` and `ai_tab`; "Clip jobs" and "AI ads" until the user changes them; the same name in both means one tab does both). The row says whether Claude has a tab of that name and whether it is listening.
- A mother tab never builds a job itself. It opens every job of its type in that job's own tab, a card the user clicks once, and that tab sits under the mother tab in the sidebar (BETA 0.05 PR-BUILD-04 step 6, Job tabs; user 2026-11-27: "Yes, keep them nested", so no WORK group and no detaching). Nothing needs a tab called BETA-01 or OPTIMUM PRIDE.
- Mother tabs and job tabs live in the Claude desktop app (its Code tab): the cards need its `start_session` tool. In a terminal (no such tool), say so and point the user to the Claude app, a new session in the kit folder.
- When the user types "be the peeak. mother tab" in a tab (or this skill runs in a tab Setup names):
  1. Read the names: `GET http://127.0.0.1:<port>/api/engine` gives `settings.clip_tab` and `settings.ai_tab` (the port is in `PEEAK\port.json`, else 8765). peeak. isn't running: say so and stop.
  2. Read this tab's own title: `mcp__ccd_session_mgmt__get_session` with `"self"` (load it with ToolSearch if it is deferred). No such tool (the CLI): ask the user what this tab is called. If it shows a `parentSessionId` and `"detached": false`, this tab sits under another session, and its job tabs would land there too: ask the user, then `mcp__ccd_session_mgmt__detach_session` on `"self"` (it can't be undone).
  3. The role: the user's words first ("for clip jobs" = clip, "for AI ads" = ai); else the Setup name this title matches, case aside (both names = all). Neither matches: ask one question, then do what they pick:
     - rename this tab to the Setup name (`mcp__ccd_session_mgmt__set_session_title` on `"self"`), or
     - put this tab's title into peeak.'s Setup: `POST /api/engine/settings {"settings": {"clip_tab": "<title>"}}` (or `ai_tab`).
  4. Start the watcher in the background (run_in_background, never a sleep loop): `python -X utf8 PEEAK\autofix_watch.py --mother <clip|ai|all> --tab "<this tab's title>"`. It takes only the requests addressed to that name, and its heartbeat is what Setup shows as "Listening".
  5. Say it in one line: "This tab is your “<name>” mother tab: every clip job (or AI ad) opens in its own tab from here, as a card you click once."
- When the watcher prints `PEEAKREQ {json}`:
  - `start_job`, `start_ai_job`, `job_tab`, `ai_clip`: BETA 0.05 PR-BUILD-04 step 6 (Job tabs): propose the job's card, then `tools\job_tab.py card "<request file>" --task <task_id>`. An AI job's tab works on AI BETA 0.01. It opens in the kit folder (a card can't set a folder), so its brief names Desktop\OPTIMUM PRIDE by full path when that folder exists.
  - `refresh_jobs`, `picsio_search`: as BETA 0.05 PR-BUILD-04 step 6 says.
  - `setup`: run this skill; set that request file's `"status"` to "done" (or "failed"), with a one-line `"reply"` such as "Notion, Drive and Chrome connected; Pics.io still missing".
  - Then start the watcher again, with the same arguments.
- If the watcher prints `MOTHER_ALREADY_LISTENING`, this tab already has a watcher running: leave it, don't start another.
- **Keep them listening** (user, 2026-11-28: "make sure that when i open claude and peeak. they automatically start running the moment both of those are open"). A watcher is a background command, so it ends when the laptop sleeps or the Claude app restarts, and nothing says so. Once both mother tabs listen, offer to set up the keep-alive: a scheduled task that checks them every 10 minutes while Claude is open, and right when it opens (each check is a short Claude run). On a yes: `mcp__scheduled-tasks__create_scheduled_task` with taskId `peeak-mother-keepalive`, title "peeak. mother tabs keep-alive", cronExpression `*/10 * * * *`, notifyOnCompletion false, and this prompt, with this PC's Python 3.12 path for `<python>` and the kit folder for `<kit>`:
  ```
  peeak. mother tabs keep-alive. Do exactly these steps and nothing else: no edits, no other tools, no other messages.
  1. Run this command and read its output:
     "<python>" -I -X utf8 "<kit>\tools\mother_check.py"
  2. No output means every mother tab is listening: go to step 4.
  3. For each output line of the form "RESTART <tab name> | <command>":
     a. Find the Claude session whose title is exactly <tab name>, with mcp__ccd_session_mgmt__list_sessions (load it with ToolSearch if it's deferred).
     b. If you find it, send it this message with mcp__ccd_session_mgmt__send_message (load it with ToolSearch if it's deferred; not SendMessage, which can't reach other sessions from a scheduled run):
        "Keep-alive: your peeak. mother-tab watcher isn't running (peeak. has no heartbeat from it). Start it again in the background from the kit folder (<kit>), exactly: <command>. If it prints MOTHER_ALREADY_LISTENING, another copy is already running: leave it. Then carry on as before."
     c. If no session has that title, skip it: peeak.'s Setup shows that tab as missing.
  4. Tidy the sidebar: with mcp__ccd_session_mgmt__list_sessions, archive every session titled exactly "peeak. mother tabs keep-alive" whose isRunning is false (mcp__ccd_session_mgmt__archive_session, load it with ToolSearch if it's deferred). Never any other session.
  5. End with one line: the tabs you messaged, or "all listening".
  ```
  Each run is its own Claude session, so step 4 keeps one in the sidebar instead of one every 10 minutes (friends' bug reports, 2026-12-01: 122 in a day).
- Notes on a job: peeak.'s engine handles them. A tab still running `autofix_watch.py` without `--mother` takes notes only, never a job request (those are addressed to the mother tabs).

## 6. Finish
Run `peeak_setup.py` once more and tell the user, in a few lines, what's ready and what's left. peeak.'s Setup tile shows the same, and its "Ask Claude to set up" button brings them back here.
