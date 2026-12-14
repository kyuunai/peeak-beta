# peeak. changelog

The version is in `VERSION`; the start screen and `/api/build` show it. Newest first. The 🍃 in peeak.'s bottom-left corner shows the short version (`changelog.json`: new, adjusted, fixed).

## 1.0.30 (2026-12-14)

- **The progress pot follows the right batch** (user: "the pot in Peak reads the old CR105 project ... while the new one isn't being read"): with two jobs of the same code (CR-105 in Batch 44 and Batch 46), the pot showed the old batch's steps. A build started from a chat now passes the batch named in its "Job started" ping (`peeak_cooking.chat_builds`), and without a batch the newest folder of the code wins over an old prepped one (`peeak_cooking.job_folder`). The quality step no longer counts the gate's `qc_report.md` as its report (`tools\build_progress.py`).
- Tests: `tests\test_pot_batch.py`; `tests\test_tab_finished.py` (a stopped build finished by hand is ready to review, not "Needs you"); the AI claim test waits up to 15 s on a busy PC.

## 1.0.29 (2026-12-14)

- **Ready for friends** (user: "simpler setup ... Notion without admin keys ... B-roll empty ... remove Frame.io posting ... live Control ... Notion's new Strategist Review / Lead Editor Review"):
  - **Setup in 5 steps:** Claude, **Connect Notion** (Notion's own sign-in, signed in as you: no admin, no key), "Who are you on Notion?", where B-roll comes from (Pics.io recommended, or a folder), phone pings. Finding you and your job boards now reads Notion directly (`peeak_notion_mcp`, read tools only), with Claude as the fallback. The Frame.io step is gone. A 1.0.28 wizard in progress keeps its place.
  - **B-roll starts empty on a new PC:** no Z: library and no drive scan. **Setup ▸ B-roll** holds the source (Pics.io or a folder), your folders (each with Remove) and the Pics.io key (saved to the Desktop file the tools read; it is never shown again).
  - **Frame.io posting is out:** no more Approve & post; Batch export no longer opens Frame.io. Reading Frame.io comments for revisions stays.
  - **Control clears itself:** a stopped build or fix leaves Control once Notion moves the job on (or it leaves your boards), a request a Claude tab took and went quiet on says so after 6 h and leaves after a day, and Control refreshes the moment the job list or a ping changes.
  - **Notion's review statuses:** Home has **Lead Editor Review** and **Strategist Review** tabs (the old "In Review" counts as Strategist Review); Pending counts as being worked on.
  - **Setup ▸ Checks:** **Express** (one quality check, no strategist rounds) or **Thorough** (strategist reviews, then a frame-by-frame anomaly check, re-checked after fixes; the default). The old "Checks per round" setting was never passed to peeak.'s own builds: this one is. Balanced / Fastest from before count as Express.
  - **Cleaner player:** a round play button, the frame steps as one pair, the time over the length, speeds as 1× etc.; the guide words show only while the pointer is on the picture; the routine "Jobs running" banner and the 🍃 stay off the player (warnings still show) and the cooking pill no longer covers the track bar.
- Tests: `tests\test_friend_pc.py` (NotionMcp, Broll, ControlFresh, Statuses, Checks, Player).

## 1.0.28 (2026-12-11)

- **peeak. works on a friend's PC without the author's folders** (user: "everytime my friends install peeak, it looks for those folder even though my friends dont have those"):
  - **Job folders:** the first start makes `Desktop\MANLY WORKS\GDRIVE CLIPS` and `FINAL EDITS` and saves them (`peeak_paths.ensure_work`). Setup has a new **Job folders** row to move them (e.g. to D:); the tools (export, revision finder) follow it (`peeak_paths.exports_root`).
  - **Job list:** peeak.'s own Claude finds your Notion job boards (read-only) after you sign in: in the auto setup, by itself on the first job read, or with **Setup ▸ Find my job boards**. No more "type set up peeak in a Claude tab". Only views Notion really answered are saved, and only under the name Notion gives them (`peeak_engine.find_views`, `pick_views`).
  - **Mother tabs are optional:** jobs build in peeak. either way; Get started no longer counts them as missing.
  - **AI jobs:** the AI run's instructions ship in the kit (`PEEAK\AI_JOBS.md`), instead of pointing at a folder only the author has.
- Tests: `tests\test_friend_pc.py`.

### Also in 1.0.28 (2026-12-05)

- **Jobs finished in their own Claude tab stayed "Not started"** (CR-056, an AI ad from the AI ads mother tab): `peeak_record.decide()` only moved a Notion-"new" job on for a Start request or an engine build, and never looked at its "ready". Now a tab claim (`job_tab.py claim`) puts it under Working on, and a "ready" from the last 14 days (HANDOVER.json, a "Job ready" ping with `--job`, or `/api/ai/finished`) makes it Ready to review, with the ping's own preview project; all by batch and code. `peeak_ai.finished()` no longer answers "no such AI job" for a job peeak. never quoted: it makes the record from the job's folder in AI videos (`/api/ai/finished` takes an optional `title` for its batch). Tests: `tests\test_tab_finished.py`.
- **The root of it: Claude tabs talked to the wrong peeak.** Every tool used the PEEAK folder it sits in, so a tab working in BETA-01 or OPTIMUM PRIDE sent its "Job started" ping, tab claim and requests to `Desktop\BETA-01\PEEAK` while the installed `Desktop\peeak\PEEAK` was the one running (CR-102's "Job started" waited unread there from 23:59). Now `peeak_where.py` answers "which peeak.?" for all of them: `PEEAK_HOME`, the open peeak. (`/api/build` "home"), the folder the last peeak. to start saved in settings ("home", written at every start), then the tool's own. `notify.py`, `tools\job_tab.py`, `tools\build_progress.py`, `tools\peeak_jobs_file.py` and OPTIMUM PRIDE's `tools\ai_notes_watch.py` use it; the server sets `PEEAK_HOME` for everything it runs.
- **A tab's "Job started · <code>" ping now puts the job under Working on** (from the last 3 days), not only once it's done: the pot already read that ping, the tabs didn't. Tests: `tests\test_tab_started.py`.
- **Previews can live on PHAT BOI** (user: "let peeak be able to acces the phat boi drive instead of copying everything into the laptop"): a `previews\<project>` folder that is a junction or symlink may now point outside `previews\` (`safe_project()` + `_is_link()` in review_server.py); any other path outside it is still refused, and `/media/` only serves files directly in that folder. CR-108's 5 hooks (about 540 MB) play from `D:\LAPTOP STORAGE\peeak previews`.

## 1.0.27 (2026-12-04)

- **Root-cause audit** (no band-aids):
  - **Setup kept on the server:** the checklist, the step and what was typed survive a restart, an update and bringing peeak. forward; "not you?" really clears the editor; a single Notion match is asked about.
  - **Jobs by their exact batch and code** everywhere (folders, previews, Frame.io comments, the home page): "CR-05" never matches "CR-050", and two batches with one code are never guessed between.
  - **No more state wiped by a busy file:** one strict read-change-save with a lock between processes (`peeak_store.py`), for AI jobs, history, settings, Frame.io reads, notifications and `jobs.json`; a broken file is set aside and its backup used.
  - **Runs stop with everything they started** (Windows job objects, `peeak_proc.py`), also when peeak. crashes; CapCut stays open. One download per file; the Frame.io page at most once per 10 minutes; ffmpeg steps have timeouts.
  - **Test copies can't take over the real one:** `build_beta.py --scratch <name>` gives a copy its own install, data, app ID, port and title.
- **Restart came back on its own** only when Python was found: inside peeak.exe, "Python" fell back to peeak.exe itself. Restart now starts peeak. directly and the new copy waits for the old one; no Python is "Python not found (looked in: ...)", never peeak.exe (which also brought peeak. to the front about once a minute). Every start logs the tools' Python; every tray click and the quit question's answer are logged.
- **Empty player:** with no previews yet, the player no longer deletes its own Tools menu (every click showed an error).
- **Mother-tab keep-alive** (`tools\mother_check.py`) checks the peeak. that is open, not only the copy next to it.
- **Pre-job audit** (all routes probed, 4 code reviews, every finding checked before fixing):
  - **AI runs that ended with peeak.** are settled (quote: free, again; video: failed, counted as spending up to its cap) instead of staying "generating"; an approve while its quote still runs waits; a launch that fails leaves the quote waiting.
  - **More busy-file overwrites closed:** Ask peeak.'s chat, review decisions, Frame.io auto-fix, standing answers, lessons, job memory, the Notion sign-in, request retries and update.json; history keeps a .bak.
  - **Notion:** a board that fails to read keeps its jobs (its rounds and posted marks are no longer deleted); key-mode rows get Frame Link, Ad Format and Uploaded Date; a busy file no longer counts as a Notion failure; one MCP session at a time.
  - **Frame.io reader** frees its slot after reading a waiting round (it was held 20 min). Batch export no longer gets a false "close CapCut" ping.
  - **Timeouts and leftovers:** shortlist, stock, media, downloads (one overall deadline), Telegram answers, ping-after-save, temp files.
  - **App:** a server file that compiles but can't load leaves the running server alone; the fallback server uses the tools' Python; the tray's Restart can't run twice at once.
  - **Page:** the empty-player state clears when previews arrive, player keys are off behind the menu, other batches' versions no longer show in Compare, failed clicks show why.
  - **Dead code removed** (unused functions, constants and a 60-second poll that did nothing).
  - **The uninstaller deleted the CapCut project writer** in `~/.claude/skills/manly-ad-standards` (the "Put the CapCut project writer" task's files): it is never uninstalled now (`uninsneveruninstall`). Reinstall by installing over, not uninstall-then-install: an uninstaller from an older version still has those files on its list.
  - **Claude couldn't be found in a normal (non-test) run:** a missing test-profile variable raised an error (`/api/worker` answered 404 and runs couldn't find `claude.exe`).

## 1.0.26 (2026-12-04)

- **One Notion view left the job list empty** (kyu's PC on 1.0.25: Notion refused Content Pipeline ▸ Editing at 100 rows a page, "more than 1000 distinct mention targets", so no jobs came in at all and the top bar showed Notion ✗). Now:
  - A page Notion refuses for too many mentions is asked for again with 25, then 10 rows. That view keeps the smaller pages, and its next pages follow as usual.
  - A view Notion still refuses no longer stops the others: their jobs come in, the refused view's jobs stay as they were last read (so a revision round in it isn't dropped), and Notion ✗ in the top bar names the view and Notion's reason.
  - `tools\notion_views.py --save` (what "set up peeak" saves the views with) tries again for 2 seconds when peeak. has the settings file open, instead of failing with PermissionError.

## 1.0.25 (2026-12-04)

- **First-run setup kept going back to its first page** (a fresh install on kyu's laptop, the same thing friends hit when they couldn't log in). Bringing peeak. forward during setup, by clicking its icon again (the natural way back after signing in to Claude in the browser), the tray's Open peeak. or the logo, redrew the welcome from its first page and threw away "Let Claude handle it" with whatever was already filled in. Now:
  - The setup screen stays exactly where it was.
  - If it has to be drawn again, what was already done (signed in, you found on Notion) shows as done instead of being asked again.

## 1.0.24 (2026-12-04)

- **The friends' bug reports (2026-12-01, two PCs), all fixed:**
  - **Notion jobs:** each PC reads its own Notion job views, found once by "set up peeak" through that PC's own Notion connector and saved in `~\.claude\manly-config.json` (never shipped). A refused or failing Notion read stops instead of starting Claude runs over and over, then tries again after 1, 5, 15 and 60 minutes; Setup shows when. No Notion reads while Claude's usage limit is on.
  - **Claude runs:** peeak. starts Claude directly (claude.exe, or node with cli.js), never through a `claude.cmd` shim that cut a multi-line prompt to its first line and dropped every flag after it.
  - **Quitting:** closing peeak. while Claude runs are going asks first. "No" keeps peeak. open; "Yes" stops them with everything they started. A forced restart stops them too, and an update waits for them.
  - **Folders on another PC:** the job folders come from Setup's work folder, also one month folder down (`<work>\NOV WORK\Batch 44_CR-036`). Every Claude run is told this PC's job folder. The B-roll library, the emoji folder and the library index come from this PC's library folder, never the author's `Z:\`. The AI folder falls back to the kit's own `AI videos`.
  - **Same code, two batches** (CR-036 in Batch 44 and 48): both jobs show and keep their own titles, and starting one no longer answers for the other.
  - **Finished jobs aren't rebuilt:** a job in Final QA, Ready for Upload, Uploaded, Delivered or Done is never taken as new, and a job with a preview or CapCut draft already made is skipped.
  - **Requests:** two mother tabs can't take the same request.
  - **Setup:** the Python check runs in the background (Setup opens at once). Media folders, the brain, Frame.io's reader and the library say what's missing, by name. The disk-space check looks at the drive the footage goes to.
  - **Smaller fixes:** a Notion id is refused as the editor name; "CR-05" no longer matches CR-050 to CR-059; QA "NOT RUN" is reported as not run; CapCut's running check no longer flickers; notifications and settings save safely when two writers meet, and a failed save leaves no temp file; a broken update download ends as an error to retry, never stuck on "downloading"; the start-up shortcut opens the installed peeak.exe; `check.py` works in an installed kit; the Frame.io reader (`frameio_read.js`) ships with the kit.
  - **peeak. leaves the Claude app's package:** started from inside Claude, it starts itself again outside, so its settings land in the real `%APPDATA%\peeak`.
- **Manly Review** (the lead's pre-check of finished ads, 2026-12-04): Setup ▸ Background ▸ Manly Review link. When it's set, Approve & post says to run the files through Manly Review and fix every Required note before Frame.io, with a link on the done card. The link is per PC and never shipped.
- **AI jobs:** they start one at a time by themselves; auto-approve never takes a quote with open points; AI runs can write in the AI videos folder; an AI job finished in its own Claude tab hands its videos to peeak. (CR-108).
- **Frame.io:** a stuck read can't stop the other shares' reads.
- Known limits: claims are still kept by code (two same-code jobs share one); a crash's leftover runs aren't found at start; with two same-code jobs both in revision, the comments drop-down can show one job's share for both.

## 1.0.23 (2026-11-28)

- **The kit's releases are public** (user, 2026-11-28: "just keep the main one private and the sharing one public", then "Yes, new public repo"). New installers come from the public repo <github account>/peeak-beta, so anyone with the link can download them, with no GitHub account and no invite. Before, friends who weren't invited saw an empty page.
  - peeak. checks for and downloads its updates there without signing in to GitHub. It still only takes kyu's releases, and the download still has to match GitHub's checksum. The GitHub CLI is only a fallback now.
  - The new repo starts from today's clean copy. The old share repo stays private, because its older commits still named people.
- **The installer no longer carries the head editor's own Claude setup** (EXTRAS): it holds his skills, rules and memory, which don't belong in a public release.
- START HERE: updates need no GitHub sign-in.

## 1.0.22 (2026-11-28)

- **One maker per AI job** (CR-108, from the CR-108 tab: peeak.'s video run and the job's own Claude tab each made the whole job at the same time, about $45 of Revana credits twice, and peeak.'s cap only counted its own half). Three fixes:
  - **peeak.'s paid AI runs hold the job:** while the references or the video are being made, the job carries peeak.'s claim (`PEEAK\engine\claims\<code>.json`), the same one job tabs already wait for. It's released when the run ends, or once a run left by a closed peeak. can't be going any more.
  - **peeak. waits for the job's tab:** Approve and Go on don't start while the job's own tab is making it, and say why. That covers a tab running it from Start in its own tab, and a tab that claimed it for paid work by hand: `tools\job_tab.py claim <code>`, which job tabs now do before they generate or upscale anything paid, and again when they resume.
  - **The Topaz price in the quote:** the upscale is priced by the seconds (about 0.3 Higgsfield credits a second). CR-108's quote said 30 when it needed about 80, so its video run stopped at the Topaz limit.

## 1.0.21 (2026-11-28)

- **A fresh install opened on an empty player and nothing worked** (friends, 2026-11-28, again after uninstalling and installing). The installer's copy of peeak. has people's names and private links taken out, and that step broke the page's code: it cut off the closing quote after an example Frame.io link in Setup, so the page's code never ran. Every installer up to 1.0.20 had it. Fixed:
  - The page loads on a fresh install and opens on the home screen.
  - **Updates reach installed copies again.** The same step had blanked the repo the updater looks in, so an installed peeak. never found a new version. Anyone on 1.0.20 or older has to download and run this installer by hand once. After that, updates come by themselves.
  - The media library's Drive thumbnails and the Frame.io sweep tool work in the installed copy too (the same step had broken them).
  - The build now stops if any shipped .py or .js file doesn't parse, checked the way the page runs them (as one script).

## 1.0.20 (2026-11-28)

- **The player's Frame.io tab after a new Frame.io version** (CR-051, from the Clip jobs tab: new comments went into the wrong round and some were hidden). Once a newer version is uploaded, peeak.'s reader names the older file "<file> [Vn]" and the current file has no mark. Four fixes:
  - **Rounds:** the current file's comments count as one round newer than its file's highest "[Vn]", so they land in the latest round (they showed as round 1). The engine's comment count for a waiting revision counts the current files too, not the newest "[Vn]".
  - **Hidden comments:** a new version numbers its comments from #1 again. A choice made for an older #1, through a note with other words, no longer hides the new #1.
  - **No second fix round on old comments:** an older comment under its new "[Vn]" name (or with its file name in other letter case) is still the comment its note was made from. The Frame.io tab shows it as decided, and the auto-fix and the engine don't make a second note for it. On CR-051 every older comment had a second note, and two whole rounds ran on comments already fixed.
  - **No doubles:** after a whole read of a share, a file name Frame.io no longer shows is dropped, so the same comments don't show twice. A read cut short drops nothing.

## 1.0.19 (2026-11-28)

- **Mother tabs start listening again by themselves** (user, 2026-11-28: "make sure that when i open claude and peeak. they automatically start running the moment both of those are open"): a watcher is a background command, so it ends when the laptop sleeps or the Claude app restarts (both of this laptop's had been down for about 7 hours). The new keep-alive is a scheduled task in the Claude app that runs every 10 minutes while Claude is open, and right when it opens. It runs `tools\mother_check.py` and messages any mother tab that stopped, found by its name, to start its watcher again. `set up peeak` offers it. A second watcher for the same tab now stops itself (`MOTHER_ALREADY_LISTENING`), so a repeated nudge never makes two.

## 1.0.18 (2026-11-28)

- **Setup ▸ Get started lists your mother tabs** (user, 2026-11-28: "Yes, start that"): a new step, "Your Claude mother tabs", is done when your clip jobs tab is listening, and your AI ads tab too when AI jobs are on. Until then it says which tab isn't listening and what to type, and its Set up button jumps to the two name boxes. Found on the first day: both mother tabs had stopped listening for about 7 hours after the laptop slept, with nothing on screen to say so.

## 1.0.17 (2026-11-28)

- **peeak. puts its code back** (user, 2026-11-28: "Yes, build it"): the installer records a fingerprint and a clean copy of every shipped code file (`PEEAK\app\_shipped.json`, `_shipped.zip`). At every start, an installed peeak. checks them and puts back any file that was changed, deleted or marked read-only, then pings you. It runs inside `peeak.exe`, before anything loads from the kit folder. Source runs (kyu's own copy) are never touched.
- **Updates only from the repo's owner**: the updater now installs only the highest-version release that the repo's owner published, with an installer the owner uploaded. A collaborator's push, release, Latest mark or swapped installer never reaches anyone's peeak. (A personal GitHub repo can't give collaborators read-only access.)

## 1.0.16 (2026-11-28)

- **peeak.'s code stays as shipped on a friend's laptop** (user, 2026-11-28: "make sure that my friends cannot change any lines of code for peeak."): the kit carries a deny-only `.claude/settings.json`, so Claude Code there refuses to edit or write peeak.'s code (`PEEAK` code files, `tools`, `skills`, `.claude`), and its CLAUDE.md (step 6) says the same for shell commands: changes come only in kyu's updates. peeak.'s own data (requests, previews) stays writable. Claude still asks before running tools there (no allow rules).
- The **Start here** guide now opens the share repo's README and ships in the kit as `START HERE.md`.

## 1.0.15 (2026-11-28)

- **A stopped AI video run can go on again** (found on CR-108, 2026-11-28, by its own tab; the user: "Yes, send both"): when the video run stops (a missing voice, the balance), its card in Control offers **Go on again** once you've fixed what it says. It runs within what's left of the job's cap, and clips and upscales already made are kept, so nothing is paid twice. Before, only Open folder was offered, though the stop said "re-run".
- **Fixed**: an AI quote kept only the first 12 voices to make in ElevenLabs (CR-108 needed 19), so the video run stopped again for the ones left out. The card now lists every voice.

## 1.0.14 (2026-11-28)

- **Approve AI quotes by themselves** (Setup ▸ AI jobs, off by default; user, 2026-11-28: "automatically approve any and all ai jobs disregarding the cost ... just tell the amount so at least we have a basis"): each new AI quote is approved as soon as it's ready, with no click, at its own suggested cap (the quote, its redo allowance and 10%, the same cap Control offers), so a run still stops there. peeak. pings the amount ("3,645 Revana credits quoted (about $36.45), capped at 4,010"). Quotes from before the switch went on stay manual, and the references check still waits for you. One approval per engine beat, within Setup's AI jobs at once.

## 1.0.13 (2026-11-28)

- **Setup ▸ AI jobs has a number, like the clip jobs** (user, 2026-11-27: "set the default to 1 job and can be changed from 1 to 10 depending on the user"): "Run up to [1] AI jobs at once", 1-10. It replaces the fixed one-at-a-time in `peeak_ai.py`: a quote, the references or the video of another AI job starts only while fewer than that many run (left-behind paid runs count too). Each job still spends only within its own cap, and the same job never runs twice.
- **Fixed**: in the "jobs cooking" corner, each pot's time left ("~3h18") sat on top of the pot or the hammer. It now shows under the job code and its share.

## 1.0.12 (2026-11-27)

- **Job tabs stay inside their mother tab** (user, 2026-11-27: "Yes, keep them nested"): a job's own tab now sits under the mother tab that opened it in Claude's sidebar ("Clip jobs ▸ CR-051", "AI ads ▸ CR-108"). Nothing moves it into a WORK group, so a job tab never has to ask to detach (the first live job, CR-108, had to). A mother tab must be a top-level tab: `be the peeak. mother tab` checks, and asks before detaching one that was started from another session.
- An AI job's tab opens in the kit folder (a card can't choose a folder); its brief names the AI work folder by full path.

## 1.0.11 (2026-11-27)

- **Every job in its own Claude tab, from mother tabs you name** (user, 2026-11-27: "make sure all jobs get their own claude work tabs instead of being run inside beta - 01 and OPTIMUM PRIDE tabs because my friends dont even have those tabs", then "me and my friends can put whatever tab name we want as long as its existing in claude, peeak. will check if claude has that tab then start making jobs for them in that tab"):
  - Setup has two rows with a name box each: **Claude for clip jobs** and **Claude for AI ads** ("Clip jobs" and "AI ads" until you change them; the same name twice means one tab does both). Each row says whether Claude has a tab of that name (peeak. reads the Claude app's own tab list, read-only) and whether it is listening.
  - In that tab (in the kit folder), type **be the peeak. mother tab** (or "... for clip jobs" / "... for AI ads"). Claude checks the tab's own name against Setup, then starts listening (`autofix_watch.py --mother clip|ai|all --tab "<name>"`).
  - Every request carries the mother tab's name, and only that tab takes it, so no job lands in a tab you didn't pick. Nothing needs a BETA-01 or OPTIMUM PRIDE tab any more.
  - Each job opens in its own tab from its mother tab: a card you click once, filed under WORK. That includes jobs peeak.'s engine builds in the background (and AI ads it prices): their tab is for anything by hand, and it never builds while the engine has the job.
  - The old built-in names (BETA-01, OPTIMUM PRIDE) become the new defaults once; a name you type stays as typed.
- **Fixed**: a second AI Start while the first AI ad's card waited for its click answered "already on its way" for the wrong job.

## 1.0.10 (2026-11-27)

- **AI jobs on Revana** (the lead, team Slack, 2026-11-27: "From today, use Revana for all AI generation"; the user: "apply everything to peeak. so that i can start making the AI clips"). `peeak_ai.py`: the free quote reads Revana's prices (`get_balance`, `get_quote`, `list_models`) and the Topaz price (`higgsfield generate cost`), with generating, uploading and buying credits denied; the paid runs get the Revana server and the Topaz-only Higgsfield commands, never `buy_credits` or Nemesis. The prompts follow AI BETA 0.01's GENERATOR and A13: Kling 4.0 for video, Seedance 2.5 only for lip-sync and always at 480p, then the Topaz upscale on Higgsfield, which has its own quote line and limit (`topaz_credits`, `topaz_spent`). Settings `ai_gen_prefix` (Revana) and `ai_mcp_prefix` (Higgsfield's balance). A priced quote that comes back with open points (CR-102's first live quote: hooks as four Suno jobs, the length) is now "quoted" with the points shown in Control: Approve means yes to the plan as quoted, and the reference run is told so; an unpriced one still fails. `peeak_control.py`, `tests/test_ai.py`.
- **The Lead Editor's 10 in the gate** (BETA 0.05 card PR-QC-02, tools\qc_project.py): FAIL on B-roll over 2 s, B-roll sound, a clipping VO, dead air before the first VO, a caption off the one position (higher only while a picture pop-up shows), US spelling in an AU ad (a WARN in USA,Australia ads), no hook text on a hook's first frame, CapCut stickers and sticker or text animations, emoji not from the iOS library, a library product shot before the VO says Manly, and an export whose last frame is black; WARN on hook shots over 2.5 s.
- **AI rules guard** (tools\ai_rules_guard.py, a PreToolUse hook in Claude's settings): refuses Seedance above 480p (a missing resolution and draft_id too) and any Higgsfield generation that isn't Topaz. The peeak-setup skill adds it on a friend's PC.
- **Setup**: Revana in the connections (`peeak_setup.py`, the friend auto-setup check, the skill); Higgsfield is the Topaz upscale only.
- **Fixed**: the gate found no Notion name on "Batch" jobs, so AU spelling and the export name check were skipped; a still B-roll no longer FAILs as "sound on"; the hooks-vs-body caption check allows the same rounding as inside a timeline.
- **Fix rounds fix the Lead Editor's 10** (user, 2026-11-27: "At next round"): a fast fix round reads BETA 0.05 card PR-QC-02 and fixes every gate FAIL from it anywhere in the project, even off the notes (a B-roll over 2 s, a missing hook text, a non-iOS emoji), with one reply line each. The gate (BETA-01 `tools\qc_project.py`) now FAILs those rules, so CR-053, CR-007, CR-013, CR-051 and CR-019 get them fixed at their next round. `peeak_engine.py` (`FAST_TEXT`).

## 1.0.9 (2026-11-27, the new laptop)

- **No ghost notifications** (user, 2026-11-27: "if something is actually done, like the entirety of it then thats the time peeak. should notify its done"). While the engine is on a job, peeak.'s early "Fix ready" and Claude's in-run "Job ready", "Prepped" and "Revision ready" lines are dropped; the engine's own end line, after the render and QA, is the one ping. Hand-run rounds say "Fix ready" once, when no note is still working. The "previews rendered, still in QA" line is gone, and the next round on the same video rings again after 3 minutes (was muted 15). `peeak_notify.py` (`_busy`, `det_notes`, `tick`), `review_server.py` (`engine_busy`), `tests/test_no_ghost.py`.

- **Background runs skip Everything Claude Code**: every headless run starts with the `ecc` plugin switched off (`peeak_worker.WORKER_SETTINGS`), so builds, fixes and notes rounds don't carry its ~50k tokens. The user's own sessions keep it.

- **Screens fixed from an Impeccable audit** (14/20 to 17/20; detector findings 31 to 1): filled accent buttons and counts get a darker fill where their text is white (default, pastel and violet palettes, custom accents through `accentFill`); the bell badge reads in every palette, mono included; at half screen the notes tabs wrap and the pill and banners keep clear of the notes panel; nothing under 12px; no side stripes, coloured glows or overshooting easing; icon-only buttons have aria-labels; the timeline slider is 24px tall. `web/app.css`, `web/index.html`, `web/js/00-core.js`, `web/js/06-jobs.js`, `.impeccable/config.json`.

- **Frame.io readers stay out of sight**: the off-screen reader windows never take focus, a taskbar button or an Alt-Tab entry, close with the app, and a restart in the middle of a read no longer leaves peeak. closed. `peeak_app.py`, `tests/test_app_restart.py`.

- **Friends' installer: an optional extra**: `EXTRAS\claude-portable-setup-main.zip`, the head editor's whole Claude setup, rides in the installer and the release (never the share's git history). A friend runs its `install.bat` only if they want it. `packaging/build_beta.py` also scrubs this laptop's user folder.

- **History tab in the player** (user, 2026-11-27: "show the history of the revisions sent by the user based on earliest and latest ... so that we can trace back what we wanted to change"). It lists every note on the job across every version, live and archived, earliest first. Each card shows when, which version ("old" for archived ones), the timeline and timecode, the note, its status and Claude's reply. Filters: Yours (default; no Frame.io or review markers) or All, and Earliest first or Latest first. A note on the open version jumps to its frame. GET `/api/notes/history?project=` (`review_server.notes_history`: only the job's own batch, heavy fields left out); `web/js/06-jobs.js` `drawNoteHistory` (the start screen already has a `drawHistory`), `04-player.js` tab and filters, `index.html`. CR-019: 29 of yours, 79 in all, v1 to v8.

- **New renders reload by themselves** (user, 2026-11-27: "auto refreshes itself" instead of notifying). A fixed preview reloads on the same frame while the video is paused and you're not typing a note, or the moment you pause a playing video; until then the ⟳ button shows. View ▸ New renders switches it off (`UI.autoRender`, on by default). `web/js/06-jobs.js` (`reloadRender`, `uiBusy`, the pause listener, `drawAutoRender`), `web/index.html`. Checked in the player: paused, playing then paused, typing, switched off.

- **⚡ Auto-send works again** (user, 2026-11-27, "Yes, fix Auto-send"): on a project with Auto-send on, `peeak_engine.auto_send()` sends the notes nobody has answered yet once no new one has come for review.autofix_debounce_s. It's the same as pressing Send to Claude, and the engine's notes round takes them. The old chat watcher (`autofix_watch.py`) used to do this and doesn't run on the new laptop. A note answered with a question stays open. The player says "Claude is listening" while the engine beats (`autofix_state`).

- **the lead's kit merged into BETA 0.05** (user, 2026-11-27): a clip job never gets an AI picture. `AI_PICTURE_TEXT` now says search every real source, else leave the note open and flag it; standing answer S7 was rewritten through `/api/standing/update`. The full hook set goes with every upload: ENGINE_RESULT `"upload"` is `"all"`, and `batch_candidates()` always offers every hook (the per-revision hook subset is gone).

- **Switch the Claude account** (Setup ▸ Get started ▸ Claude account, plus a Switch button on the sign-in row of "Ready on this PC?"). `peeak_worker.auth()` shows "Signed in as <email> (<plan>)" from `claude auth status --json`; `switch_account()` logs out and opens the usual sign-in window, and refuses while a worker runs. `_follow_account()` clears a usage pause noted on the old account when the PC's login changes. POST `/api/worker/switch`. The field names were checked against the real output on 2026-11-26.
- The engine's B-roll text puts Pics.io before free stock (R-BROLL-04): newest uploads first for product and teen-boy shots.
- **B-roll mainly from** (Setup ▸ The engine ▸ Jobs; the user, 2026-11-26: "make sure that there is a choice inside peeak. for the user where the b-rolls will be mainly taken from, either from pics.io or a drive that they use", "but let pics.io be the default option"). engine.json `broll_source`: `picsio` (default) | `folder` (`peeak_engine.DEFAULTS` and `settings()`, `web/js/06-jobs.js`, CONTRACTS.md; `tools\job_limits.py` reads it).
  - `tools\broll_suggest.py` ranks two sources with the same scorer: Pics.io's B-ROLL collection (`tools\picsio_get.py --list`, search only, cached an hour in `<job>\_analysis\prep\picsio_broll.json`; BAR SOAP, AI, pump-bottle, old-pack and old-website clips and same-file twins left out) and the media folders (Setup ▸ Media folders, else MANLY CONTENTS). The main source gets about two thirds of each line's slots, Pics.io newest upload first; the fallback keeps at least a third.
  - `peeak_shortlist.py`: Pics.io rows read their 3 frames straight from the Drive file over HTTP (12 at a time, cached per clip, nothing downloaded), show the asset id, upload date and name, and carry a `get` command (`tools\picsio_get.py <id> "<job>\B-roll\pics"`); the sheet is as wide as its longest ID line; the answer says the Pics.io state. `stock_text()` tells the workers the chosen order. CR-055: 53 s for 3 lines the first time, 15 s after.
  - R-BROLL-03 for Pics.io: a download into a job is recorded in `<job>\_edit\picsio.json`; `tools\broll_recent.py` lists it as `PICS:<id>` and the shortlist skips those ids and the names already used.
  - The brain (BETA 0.05 R-BROLL-04, L1 `broll.source`, PR-REVISION-05) and the BETA-01 tools were changed with the user's go; `tests\test_shortlist_pics.py` (6 tests).
- `tools\picsio_get.py` saves a Pics.io clip named without an extension ("Dog Smells Manly") as `.mov` (`.mp4` for MP4), so CapCut takes it as it is (CR-051's copy step).
- `Desktop\pics.io stuff` (the Media tab's Get it folder) is now a junction to `D:\LAPTOP STORAGE\pics.io stuff` on PHAT BOI.
- `packaging/get_programs.ps1`: every `winget install` names `--source winget`, so a new PC's msstore source can't stop it.
- `web/ping.wav` was missing after the move; rebuilt with `icon/make_ping.py`.

Roadmap Phase 1 (speed and trust):
- **One ping per piece of news** (`peeak_notify._add`, `SAME_NEWS_S`): Claude's line and the engine's for the same job and kind within 3 min ("Job ready" + "is built", "Claude needs you" + "needs you", "Prepped" twice) are listed, but ring once. A fix round already pinged once.
- **1.1 Fix round times** in Control (`peeak_engine.notes_times`, `/api/control` `speed`): the last 10 notes rounds with minutes and note count, and the usual time. `notes_eta` took the 12 *slowest* rounds; it now takes the newest.
- **1.3 Downloads**: `POST /api/download/batch` fetches a job's files 3 at a time (`downloads_at_once` setting); a dropped connection resumes from its bytes (`curl -C -`, up to 5 times). The build and prep workers are told to send every big file in one call.
- **1.4 Morning check**: the self-diagnosis runs by itself at the first beat from 03:00 each day (`review_server.nightly_check`); Control shows its medium and high findings as a card.
- **1.5 Faster previews**: proxies decode on the GPU (`-hwaccel auto`), software as the fallback. A 626 MB take: 6.4 s to 2.9 s for 30 s, the same 900 frames bit for bit.
- 1.2 (`quick_fix --swap/--add/--remove`) was already in (ac5f848).

Roadmap Phase 2 (editing inside peeak.):
- **2c Media bin** (2026-11-27, from the lead's Review Room Library, made ours: "whatever makes it better lets make it ours"). The Media tab's Library is one search box over every B-roll source (`peeak_library.py`, GET `/api/library`):
  - Sources: Pics.io's B-ROLL collection (`tools\broll_suggest.py picsio_rows()`, kept in `cache\picsio_broll_rows.json`, read again after an hour in the background), the PHAT BOI library (`MANLY CONTENTS\_LIBRARY_INDEX.csv`, found through manly-config `library_dir` and the drive label) and the Setup media folders (their own `_LIBRARY_INDEX.csv`, else file and folder names). With no words, the main source first (Setup: B-roll mainly from), Pics.io newest upload first.
  - the lead's ranked word search and synonym table (keywords and action count most; every word of one or two, 60 % of more; 4+ letters match as a prefix), plus a little for winning-ad use and good quality. Filters: source, who (by whole words: his substrings made "person" a son), shot, beat, Real / AI (AI jobs only), length (under 3 s, 3–10 s, over 10 s). 3,635 clips build in 0.5 s once; a search takes 5–40 ms.
  - Our rules over his: clips in `STANDARDS\library` blocklist / rejected never show (`broll_suggest.banned()`); clips the last jobs used (`broll_suggest.recent_avoid()`, `tools\broll_recent.py`; Pics.io by asset id) are greyed and listed last; AI clips stay out of clip jobs (CO-AI-01, `peeak_engine.is_ai_code`); CREATOR RAW and poor clips stay out, as in `broll_suggest`.
  - Cards are 4:5 with source, length, "used lately" and winner badges. Hover plays the first 8 s; click shows the tags. Library and folder clips through `peeak_media` (new `manly:<path>` reference, so the library works whether or not Setup lists it); Pics.io clips by the Drive file's own thumbnail and Pics.io's own small preview video (`tools\picsio_get.py --list` now gives `duration` and `preview`). Only ids from that list are fetched, never with the Pics.io key (`/api/library/thumb`, `/api/library/preview`).
  - **Attach to note** appends `Use this B-roll here: LIB:… / PICS:<id> (<name>) / <path>` to the picked open note (POST `/api/notes/update`), else puts it in the note box at the playhead.
  - **Add here** (POST `/api/library/add`, `libadd_plan` + `libadd_job`, an `edit` job, so one V1 writer at a time): the clip covers the A-roll clip at the playhead on B-ROLL (`quick_fix.py --add "TL:B-ROLL:start=@A-ROLL:n:end=@A-ROLL:n=<file>" --write` on the project folder in `index.json`), in every timeline showing that moment whose B-ROLL is free there (`peeak_library.add_targets`, matched as `quick_fix` matches it); then the gate (`qc_project.py`) and the changed timelines' previews run at the same time. A Pics.io clip is fetched into `<job>\B-roll\pics` on PHAT BOI first (`picsio_get.py`, so `broll_recent.py` counts it). Refused while CapCut is open or the engine holds the job.
  - The old name-only Media library search (`/api/media/library`, `peeak_media.library()`) is gone: it showed banned and AI clips.
  - `tests\test_library.py` (7 tests): synonyms and word counts, banned / recent / AI, the filters, main source first, who by whole words, where Add here goes.

## 1.0.8 (2026-11-22, testing, not released)

The engine (`ENGINE_PLAN.md` Phases 1-2): peeak. runs on its own, with no Claude tab.
- `peeak_engine.py` (the loop in `review_server.engine_loop`):
  - Notion through peeak.'s background Claude (`peeak_worker.py`: headless `claude -p`, view mode only, read-only tools);
  - Frame.io share reads in peeak.'s own window (`peeak_app.frameio_read`, `frameio_read.js`, kept in `cache\frameio_reads.json`);
  - the "In Revision" + 7 quiet minutes round and its PR-ENGINE-01 worker (V1 in place);
  - claims in `engine\claims`;
  - the build queue (PR-ENGINE-02, off until tested);
  - Job history (`%APPDATA%\peeak\history.json`);
  - keep-awake.
- ✓ Approve & post (Manual upload) with the Status reminder; Telegram pings (`peeak_telegram.py`); the download service (`peeak_download.py`, `/api/download`); Setup: Sign in to Claude, Frame.io project link, Telegram; the Job history tab; the 🍃 changelog; always opens on the menu screen.

## 1.0.7 (2026-11-21)

The preview's zooms now match CapCut ("fix the preview zoom").
- **CapCut times a clip's keyframes in source time** (the take's own clock, from the clip's source start), not from where the clip starts on the timeline. The preview counted from the clip's start, so it showed step zooms CapCut never makes.
  - On CR-007 v2, CapCut held 1.25 and 1.38 for whole clips where the preview stepped up partway; the export check flagged 0:03 and 1:22.
  - `review_render.py` `kf_time()` now reads keyframes the way CapCut does. CR-007 v2 H1's export matches its preview (worst difference 0.020, down from 0.132).
- Frames that change are redrawn by themselves at the next render (their fingerprints change). All current previews were re-rendered.
- The other half is in Claude's tools: they write zoom keyframes timed from the clip's start, so planned step zooms don't happen in CapCut exports. Reported to the brain session with the evidence and the fix.

## 1.0.6 (2026-11-21)

peeak. updates itself ("when an update comes, peeak. will notify the user and will tell an update is available, and let peeak. auto update itself").
- **It checks GitHub** for a newer beta in the kit's private releases: at start, then every 6 hours. It signs in with the friend's own GitHub account through GitHub CLI (the user's pick, "Sign in with GitHub"); no token is typed into peeak. A new version pings once ("peeak. 1.0.7 is available").
- **Auto-update (on by default):** the new installer downloads by itself and is checked against GitHub's size and sha256. It installs the next time peeak. starts, or at once with **Restart and update**. The installer runs silently over the same kit folder, closes peeak., and opens it again (about 15 s). Notes, previews and settings stay. A version whose install didn't take isn't tried again by itself.
- **🎨 Customization ▸ Updates:** this copy's version, the newest, What's new, Check now, Download, Restart and update, and the auto-update switch. Without GitHub CLI or a sign-in it offers "Get GitHub CLI" and "Sign in to GitHub" (a window where the friend signs in in their browser). If GitHub doesn't show the repo, it says to ask kyu for an invite.
- Only installed copies update themselves. The source copy (Desktop\BETA-01\PEEAK) shows the state and installs nothing.
- The installer: closes a running peeak. on update, opens it again after a self-update, and doesn't re-run the optional programs or Claude Code steps on silent updates. "Get the programs the tools need" now also installs GitHub CLI. The peeak-setup skill covers the GitHub sign-in.
- Friends on 1.0.5 install 1.0.6 by hand once; from 1.0.6 on, updates come by themselves.

## 1.0.5 (2026-11-21)

Export fixes ("we need to fix the issue with the exporting in peeak. because it errors, a lot").
- **The export is checked against peeak.'s preview.** CapCut can show an older copy of a project; that happened with CR-007 v2's H2 and H3. An older copy has the same length, so the length check passed it. Now every filed export is compared with this version's preview (2 frames a second, about 20-30 s). The Export done page says "matches peeak.'s preview" or shows the moments that differ, your export and the preview side by side. Zooms and effects the preview doesn't draw can show up there too, so it never blocks filing; you judge.
- **A warning when CapCut opened the project before Claude's latest changes** (its `.locked` is older than the tools' last write): go back to CapCut's home page and open it again before exporting.
- **Stop waiting** button while peeak. waits for your CapCut export.
- **Waiting that ends without an export is "Export stopped"** (⏸, nothing filed), not a red "didn't finish" error.
- `tools\capcut_export.py`: `--previews <dir>`, `--stop-file <path>`, `--compare <video> <preview>`. Results carry `match`, `warnings`, `stopped` and `timed_out`.
- **The beta installer can set up Claude Code** (the user, through the brain session: "Yes, add it"):
  - An "Install Claude Code" box (off by default) runs `packaging\install_claude_code.ps1`. It uses Anthropic's own installer script from claude.ai, needs no admin rights, falls back to winget, and skips the install when `claude` is already there.
  - New Start Menu entries: "Claude Code in the kit folder" (PowerShell in the kit folder, running `claude`) and "Install Claude Code".
  - The notes say a paid Claude plan is needed, that sign-in happens in the browser, to trust the folder, and to type "set up peeak". No `.claude\settings.json` ships, so Claude asks before running tools.

## 1.0.4 (2026-11-21)

The first beta for friends: an installer with the whole editing kit ("make it as an installer instead of an exe").
- **peeak-1.0.4-beta-setup.exe** (made by `packaging\build_beta.py`, Inno Setup): a setup wizard that installs the clean BETA 0.05 kit with peeak. inside, into a folder you choose (Desktop\BETA-01 by default). It adds Start Menu and desktop shortcuts and an uninstaller, and needs no admin rights. It refuses a folder that already holds a live `MANLY EDITING BRAIN - shared copy.txt`.
  - In the kit: the brain and the AI ad brain (shared copies), the tools, the CapCut writer, the studio agents, the peeak-setup skill and peeak. itself, frozen as `PEEAK\app\peeak.exe` (no Python needed to open it).
  - Optional: "Get the programs the tools need" (`packaging\get_programs.ps1`) installs Python 3.12, FFmpeg and the Python packages with winget.
  - Taken out: people's names (strategists and creators too), private links, IDs, emails, keys, the boards' Notion ids, and all job data (previews, notes, job list, logs, strategist notes). The build stops on any leak.
- peeak.exe finds its folder from where it's installed (`<kit>\PEEAK\app\`). Setup's check knows the installed exe. Key-mode Refresh says when a board has no Notion id instead of failing.
- Count fix in the pot: a round the quality checker sends back counts as the editor, the gate and the quality checker again (not "round 4 of up to 3").

## 1.0.3 (2026-11-21)

The cooking pot, and the first customization options ("THIS IS SO PEAK").
- **The cooking pot:** while Claude works on something, a pot boils in the bottom-right corner:
  - a light boil to 50%, a rattling lid to 75%, boiling over to 100%; then it settles when the job is done, alongside the notification's ping (the pot makes no sound of its own);
  - the design is the user's pick from five tried on their own page (`lab\pot.html`): the badge ring, which fills with the progress in the stage's colour, with the line pot inside;
  - it follows real work: Claude fixing your notes (by step), the export and the warning fixes, and jobs Claude builds (from the start screen or the chat). Click it to open that version.
  - the percentage is always the exact share of finished steps: for builds, the studio's steps (the editor, the gate, the strategist each round, then the quality checker), and a round the quality checker sends back counts as the editor, the gate and the quality checker again. With nothing countable, the ring spins and no number shows.
- **Several jobs at once:** each job gets its own pot, either on **one card** (the pots side by side on one stove) or as **a card per job**. Three show at a time, then +N. A finished one leaves after a few seconds.
- **🎨 Customization** on the start screen: the colour palettes (with a hover preview), Calm style, show or hide the pot, and one card or a card per job. Its "Try it" runs three sample jobs, and so does debug mode's "Sample: 3 jobs cooking".
- **Under the hood:** `/api/cooking` (`peeak_cooking.py`, reloaded when it changes).

## 1.0.2 (2026-11-21)

What each strategist usually asks, right in peeak. (the user's "memory log" of every strategist, learned from every editor's Frame.io notes), and the notifications.
- **Strategist tab** in the player, beside Frame.io:
  - a card for each of the job's strategists, with their top asks and their share, a "Before you upload, check" list with tick boxes (kept per version), and one or two quotes in their own words;
  - a C-code job (no strategist) gets its Creator Program reviewers.
- **🎯 Strategists** on the start screen, under Points:
  - everyone, with every ask as a bar (a click shows their words), the pre-check list, and their latest notes with job, hook, version, timecode and who posted them;
  - when the notes were built and how many Frame.io shares were read, plus a search box.
- **Where it comes from:** `strategists.json`, written by `tools\strategist_notes.py` (BETA 0.05 PR-REVISION-04). peeak. only reads it, and again whenever it changes.
- **Notifications** (moved here from 1.0.1; built 2026-11-21):
  - one feed for the whole job: fixes, jobs and revisions done, new jobs, new Frame.io comments, ready for upload, exports, the weekly quota, Claude needing you, and requests stuck;
  - the important ones ping, once per fix round (peeak.'s "Fix ready" and Claude's "Revision ready" for the same version ping once);
  - a job's move between tabs counts once it has held for 3 minutes, so the job list's two-step rewrite no longer fakes moves;
  - 🔔 in the player lists them with a badge, and News on the start screen shows the latest with its red dot;
  - Claude's sessions send their own steps with `notify.py`.
- **Export is assisted** (CapCut 9.8 can't be driven):
  - you export in CapCut with any name and folder, and peeak. finds the video, checks it and files it under the confirm box's name;
  - the strip shows what to do in CapCut, big;
  - the done page lists other timelines filed on the way.
- **Previews:** when a render can't copy any frames from an earlier one, the log now says why.

## 1.0.1 (2026-11-20)

The first version as a desktop app. Made by kyu, powered by Claude (the credit is on the start screen, in ☰ Tools and in the tray).
- **App:** its own window (pywebview / WebView2) with the server inside it, one instance, a tray icon (Open, auto-fix status, Palette, Restart server, Quit), and `port.json` for Claude's tools. Closing the window keeps it in the tray. Settings live in `%APPDATA%\peeak`.
- **Look:**
  - seven palettes (Default dark, Monochrome, Light, High contrast, Charcoal, Pastel, Custom) with a live-preview picker;
  - Calm style;
  - ☰ Tools under the logo;
  - a fold arrow for the notes panel and a taller video;
  - ambient sound (Lofi playlist, Lofi + rain, Music, Rain, Brook), made live in the app.
- **Start screen:** login (Notion editor name + id) and animated job tabs (New, Working on, In Review, Revisions, Ready for upload, Uploaded). Start job and Refresh go to Claude. Notion is read through Claude or with a Notion key.
- **Media tab** in the player: the B-roll library with thumbnails and previews, Pics.io (searched by Claude, fetched with the key), and AI clips (OPTIMUM PRIDE tab). "Use at <time>" adds it to a note.
- **Export:**
  - a calm confirm with a naming switch (Notion name + _H1 by default, or the CapCut name + _h1);
  - an Export done page;
  - a fix for `capcut_export.py`'s crash on its first look at CapCut.
- **Setup** on the start screen: choose the Media tab's folders (any number, any drive), plus a "Ready on this PC?" check of Python, ffmpeg, CapCut, the brain, keys and Claude. On a PC where BETA-01 isn't on the Desktop, the first run asks for peeak.'s folder.
- **News and Points tabs** on the start screen:
  - one click folds them open, the next folds them away, and peeak. remembers which are open;
  - 📰 News has the nudges, with a red dot when something new comes in;
  - 🪙 Points has the weekly tally, with the score and a mini bar showing even when folded.
- **Weekly tally:**
  - a "This week" card with points against the 15-point quota: 3 for a clip/UGC job, 5 for an AI ad, counted once at its first Frame.io upload;
  - weeks start Sunday;
  - what scored, the last 6 weeks, and a nudge for how many more points are needed;
  - the rules can be changed in `tally_rules.json`.
- **Greeting and nudges:**
  - the greeting changes every hour (morning, afternoon, evening and night lines, Monday and Friday specials);
  - up to four nudges under it, each a click away: new Frame.io comments, notes not sent yet, the next job, revisions, jobs in review, uploads waiting, this week's wins, Claude not listening, or a little push for the time of day.
- **Claude sets it up:**
  - the `peeak-setup` skill and `peeak_setup.py` detect peeak. on any PC, check the connectors and put up connect cards for what's missing, then do the editor, media folders, programs and watchers;
  - Setup lists the connections, with an "Ask Claude to set up" button.
- **Frame.io in the player:**
  - a Frame.io tab beside Notes, with the reviewer's comments, their version, and Add to my notes / Dismiss;
  - each comment is a blue line on the timeline, and a range comment a blue span.
- **⚡ Frame.io auto-fix** (off until switched on):
  - new comments go straight to Claude as sent notes: study the comment, fix it in the next version, QA, and reply;
  - comments that were already there stay the editor's to decide.
- **The ping:** a soft chime and a quiet Windows pop-up when Claude finishes a fix, a request is done, an export or the warning fixes finish, or a Frame.io comment goes to the auto-fix. It works from the tray too; the tray and 🔔 switch it.
- **Icon:** a new one, two eyes peeking over a ledge with peeak.'s red in one pupil (`icon\`). The window now shows it instead of Python's.
- **Under the hood:** tools run with the real Python, never the app. The server has `serve()`, `/api/app/focus`, `/api/export/file`, the start screen and Media endpoints, and the version in `/api/build`. `autofix_watch.py` hands over requests (`PEEAKREQ`) and reads `port.json`.
