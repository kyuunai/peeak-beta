# peeak.

*made by kyu · powered by Claude* (the credit on the start screen, in ☰ Tools and in the tray)

A Frame.io-style review page for CapCut projects, run on this PC only. It was called Review Player until 2026-11-20, when the user renamed it "so that we can start building it into an actual software". The folder is `Desktop\BETA-01\PEEAK`; the desktop and Start menu shortcut is *peeak.*; the app window and its icon say peeak. Asked for on 2026-11-19: "show me the projects for viewing, then just like frame.io i can tell you what timestamps need changing".

## Working on peeak. (the foundation, 2026-11-23)

- **Version history:** this folder is a git repository (local only; the GitHub sync and the PHAT BOI backup skip `.git`).
  The start is tagged `v1.0.8-baseline`; tag each release. Runtime data, footage, previews and builds are in `.gitignore`.
- **Before every restart or release:** `"%LOCALAPPDATA%\Programs\Python\Python312\python.exe" -X utf8 check.py`:
  syntax + pyflakes, the tests in `tests\`, and (when peeak. runs) every read-only endpoint. Fix anything that fails first.
- **The hard test:** `hardtest.py` (run while peeak. is paused): every endpoint, hostile names and bodies, cross-site
  calls, 800 parallel calls, a 3,000-file event flood and a notes round trip on a throwaway project it removes after.
- **Security:** the server refuses calls from other sites and other host names (`H._foreign`), and `safe_project` only
  accepts names that ARE folders in `previews\` (plus `<project>/prev`).
- **Control** (`peeak_control.py`, `/api/control`, `js\12-control.js`): the one place for what needs you / what's ready /
  what's working. Anything new that asks for the user's attention goes in there, not in a new banner or card.
- **The speed work (2026-11-23, night):** Start job goes to peeak.'s own queue (`peeak_engine.queue_build`, 2 at once by
  default); every prompt names the strategist's notes and the lessons file first; `peeak_team.py` turns a build's step ids
  into the editor / strategist / final QA lanes of the peeak. works panel; `peeak_learn.py` learns lessons from every fixed
  revision. Exports are hidden for now (`peeak_control.EXPORTS`).
- **Updates without restarting:** the app reloads `review_server.py` in place when it changes (it must compile first), and
  the page refreshes itself on the menu. Module state that must survive a reload is written `X = globals().get("X", ...)`;
  keep that form for any new runtime dict, lock or event. Every subprocess gets `creationflags=NOWIN` (no console flashes).
- **Memory and the AI editor (2026-11-23, late):** `peeak_memory.py` is every job's persistent memory (digest in every prompt,
  Claude's `peeak-journal.md`); `peeak_editor_ai.py` is Ask peeak. in the player (`js\13-ask.js`). Tests never touch the
  real memory or lessons: `tests\__init__.py` points both at a throwaway folder; keep it that way for any new store.
- **AI jobs** (`peeak_ai.py`): free quote → the user's cap → references gate → video, in `Desktop\OPTIMUM PRIDE` by its
  CLAUDE.md. Off by default; never while paused; up to Setup ▸ AI jobs' number at once (1-10, default 1). A quote is approved in Control, or by itself with Setup ▸ AI jobs ▸ Approve AI quotes by themselves (`peeak_engine.ai_auto_tick`: quotes made after the switch went on, at the quote's suggested cap, with a ping of the amount). **Cache cleanup** (`peeak_cache.py`): daily, unused N days.
- **One record per job:** `peeak_record.py` is the only place that decides a job's tab and phase (new, building,
  ready_to_review, in_review, in_revision, fixing, fixed, ready_for_upload, uploaded) and needs_you; `/api/job?code=` shows it.
  The tabs, the Review highlight and the cooking pot all read it (`attach()` for the list, `cooking_view()` for the pot).
  A job worked in its own Claude tab with no Start request (a mother tab sent it) still moves on (2026-12-05, CR-056): its
  tab claim puts it under Working on, a "ready" from the last 14 days (HANDOVER.json, a "Job ready" ping, `/api/ai/finished`)
  makes it Ready to review while Notion still says Not started. CONTRACTS.md ▸ Job tabs has the signals.
- **The agreements with the BETA-01 tools:** `CONTRACTS.md` (each shared file and call has one owner).
- **The page:** `web\index.html` (layout), `web\app.css` (styles), and the code in 12 modules, `web\js\NN-<area>.js`
  (00-core, 01-sound, 02-notifications, 03-preview-demo, 04-player, 05-frameio, 06-jobs, 07-transport-keys, 08-debug,
  09-home, 10-cooking, 11-customize-media). Edit the modules; the server joins them in name order into one script at
  `/app.js`, so the page runs exactly as one file (the code calls functions from later modules while it loads, which
  separate script files would break). A new module gets a number that puts it where it belongs in that order.
- **Rules learned the hard way** (the tests check them): no endless CSS animation; no `contain: strict` on the pot; write to
  the page only when a value changes; peeak. pauses itself when minimized (Windows' own pausing is off for the Frame.io reader).

## How a review round works

1. **Claude renders previews** of a CapCut project, one video per timeline (H1–H4, BODY):
   `python review_render.py "Batch 46_CR-059 Creator G v3"`
   The videos go to `previews\<project>\` as `<timeline>.mp4`, plus `index.json` (every item on every track, frame by frame).
2. **You open the player.** The peeak. app opens on the start screen; Review (or a job's Review button) goes to the player. Without the app: run `python review_server.py` and open http://127.0.0.1:8765, or Claude's browser pane (launch entry `peeak`).
3. **You pause on a moment and type a note.** It's pinned to that exact frame, like a Frame.io comment.
   - "Every timeline with this moment" is ticked by default: a body note then applies to every hook.
   - I and O set a range.
   - Notes are saved to `previews\<project>\notes.json`. Each note includes what was on every track at that frame: the caption, the A-roll clip and its source time, the voice clip, any B-roll.
4. **Claude reads `notes.json`, fixes the CapCut project** (trim only, every timeline), runs the sync and join checks, re-renders the changed timelines, writes a reply on each note and marks it done.
5. **The page shows "New render ready".** Click it to reload at the same frame and check the fix.

## Upgrade (2026-11-19): the five new tools

1. **Review markers.** A REVIEW lane above the tracks shows everything the studio found on this version. The Review tab in the sidebar lists them, and clicking one jumps to its frame.
   - ▲ machine check: `tools\qc_project.py`, red FAIL and amber WARN.
   - ◆ strategist: red MUST and amber SHOULD.
   - ● Frame.io comments: blue.
   - **Send to editor** turns a marker into an open note, with an optional word from you. **Dismiss** keeps your reason. **Undo** takes either back.
   - Decisions are saved in `previews\<project>\decisions.json`.
2. **Version compare.** Pick another version of the same job under *Compare*, then choose *side by side* or *wipe* (drag the white line).
   - The two play locked to the same spoken moment, matched on the A-roll source, so trims don't throw them out of step.
   - A CHANGES lane marks what differs: caption text or timing, B-roll, hook text, emoji, footage that's new or was cut.
   - Looks, such as fonts and strokes, are seen by eye in the compare, not in the lane.
3. **Guides** (G cycles them). The 4:5 frame with the area outside dimmed, the hook-box limit and the widest caption line, all read from the brain's L1 settings, plus approximate TikTok, Reels or Facebook button areas.
4. **Words and VO lanes.** The spoken words sit under the captions, and the voice waveform shows the clip joins as yellow ticks. Scroll on the lanes to zoom in until the words read (F or *Fit* zooms back out). "On screen" also lists the current words and the VO level.
5. **Draw on the frame.** Press D or ✎ Draw, pick pen, arrow or box and a colour, then mark the frame and write the note. The marks are saved with the note as fractions of the 1080×1920 frame, and they show again when you click the note.

## Upgrade (2026-11-19, evening): pick a clip, the reference side by side, auto-fix

1. **Pick a clip, like in CapCut.** The tracks under the video are drawn as CapCut lanes (video, text, audio), with names inside the clips and the waveform inside the audio clips.
   - Click any clip (A-roll, B-roll, caption, hook text, voice) to pick it: it gets a white frame, the playhead jumps to its start, and the clips tied to it (the voice under an A-roll clip, the captions over it) get a dashed outline.
   - Clips with a problem have a coloured frame and a count in the corner: red for FAIL / MUST, orange for your open notes, amber for warnings and SHOULDs, blue for Frame.io comments. The *Issues on clips* menu shows problems and notes, adds the warnings, or turns the frames off.
   - The **Picked clip** panel shows its file or text, in and out, length, the source time, volume and speed, the linked clips and its issues, with *Play clip*, *Loop*, *In* / *Out* and *Note on this clip*.
   - A note written while a clip is picked saves that clip (track, number, frames, source, CapCut segment id), so the fix lands on the right clip.
   - ↑ / ↓ step to the previous / next clip on the same track, Esc unpicks. *Compact tracks* (on by itself on short screens) fits more lanes.
2. **The reference ad side by side.** Under *Compare*, the *Reference ad* group lists the job's reference video, and it plays beside the cut.
   - Where it comes from: a file named INSPO or reference in the job folder, a `REFERENCE` folder in the job, or `PEEAK\references\<job code>`. If the reference is only a link, the panel shows the links from the brief and the folder to drop the file into.
   - Its buttons sit in the play controls under the videos, so nothing covers the reference picture.
   - 🔗 *Ref linked*: the reference plays and pauses with the cut, kept within about a frame (it speeds up or slows down a touch to catch up instead of jumping). *Align ref here* lines the reference's current moment up with the cut's current moment. Scrubbing the reference sets it free (⛓ *Ref free*); click it to link again from where both stand.
   - 🔈 *Hear ref* switches the sound to the reference; *ref 0:12.3* is where the reference is.
3. **Auto-fix.** Write a note and press Enter: Claude starts on it by itself, no need to ask.
   - The note's pill shows where it is: *open* → *queued* → *Claude is on it* → *done* (with Claude's reply). *Waiting: close CapCut* means CapCut was open; it carries on once CapCut closes.
   - Claude waits about 20 seconds after your last note (L1 `review.autofix_debounce_s`), so notes typed one after another go in the same round.
   - The ⚡ *Auto-fix* switch in the header turns it on or off for this version. It is on for each job's newest version. "Claude is listening" shows while the watcher (`autofix_watch.py`) runs.
   - If a note can't be saved, the page says so and keeps your text in the box; press Enter again.

## Interface upgrade (2026-11-19, night): all 8 ideas, plus its own app

0. **Its own app.** Double-click **peeak.** on the desktop (also in the Start menu). It starts the player's server if it isn't running and opens the player in its own window, with no tabs and no address bar. The server keeps running after you close the window, so Claude's auto-fix keeps working. `launch_player.pyw --check` shows what it would do.
1. **Slimmer layout, bigger picture.** One toolbar row. The timelines (H1, H2 … BODY) sit in a rail beside the video, with their open notes (orange) and must-fixes (red). At 1280×800 the picture went from 242×431 to 271×481.
   - Drag the small bar between the video and the tracks to trade picture size for track height. Double-click it to reset. It's remembered.
   - **Focus mode** (⤢ or `\`) hides the side panel. Press N there and the note box floats over the video; Esc closes it.
2. **CapCut-style tracks.** Video clips show little pictures of the shot, text clips are orange, audio teal, B-roll purple. Red is only for problems.
   - In the A-ROLL track, where a B-roll covers the talking head, the strip shows the clip's own picture from a moment nearby.
   - Hover anywhere on the tracks for a preview of that frame, its timecode and the clip or caption there. The playhead doesn't move.
3. **Before / after.** On a done note, ⇆ *Before / after* opens the same moment side by side: the version that has the fix (`fixed_in`), or the previous render of this version, or the next version.
   - review_render.py keeps the render it replaces in `previews\<project>\prev`, so a fix made in place can be compared too. Compare also lists it as *Previous render*.
4. **Notes as comment cards.** Each note shows a picture of its frame, timecode, timeline, the clip, its status and Claude's reply as a thread. Filter by timeline. *Edit* and *Delete* work right in the card, with no pop-up.
5. **Editor keys.** J / K / L play backward, stop and play forward (again for 2× and 4×). Home / End jump to the ends. R loops the I–O range, else the picked clip, else the timeline (⟲ *Loop* button too). The zoom slider under the tracks zooms them. `?` opens a sheet with every key.
6. **Auto-fix progress.** A strip at the top of the side panel shows where Claude is ("Step 2 of 5: Fixing in CapCut (v6)"), then "✓ 2 notes fixed in v6" with *Before / after* and *Open v6*. 🔔 plays a soft chime when a fix is ready (click it to turn the chime off). The dot on ⚡ *Auto-fix* is green while Claude listens and blue while it works.
7. **Cleaner reference pane.** The reference has a slim scrub bar of its own instead of the browser's video controls. Dragging it sets the reference free, like before.
8. **Text size.** *Aa* cycles 100 %, 115 % and 130 % for every label, the side panel and the tracks. Muted text is brighter than before.

## Debug mode (2026-11-19, late)

Asked for with "add a debug mode, then after viewing I'll send you my upgrades". Click **🐞** at the right end of the toolbar, or press the backtick key (`` ` ``). It stays on in that window until you switch it off. `launch_player.pyw --debug` opens the window with it on. Nothing in debug mode changes a project or a note.

- **Readout on the video**, in the band above the 4:5 frame:
  - the frame, the timecode and the time in seconds;
  - how much video is loaded and how many frames were dropped;
  - how long the last seek took and how long the tracks take to draw;
  - when comparing, how far the second video is from where it should be (in frames, or seconds for the reference).
  - *readout on the video* in the panel hides it.
- **Debug panel** at the top of the side panel:
  - *At this frame*: every item on every track at this frame, with its number, frames, source time, volume and the start of its CapCut segment id.
  - *Player*: what the page has loaded and its state (compare, loop, range, zoom, picked clip, window size, memory).
  - *Auto-fix and server*:
    - the server's uptime, requests and errors;
    - whether the server needs a restart;
    - the brain's mode;
    - whether Claude's watcher is listening, and auto-fix for this version;
    - notes by status, the job and CapCut folders, the previous render.
  - *Files of this version*: everything in its preview folder.
  - *Log*: everything the page did, newest first: server calls, video events (loading, buffering, slow seeks, errors), clicks, keys and choices (not what you type), notes changing status, new renders, page errors. Filters: Problems, Server calls, Video, Clicks and keys, Changes. It runs all the time, so it already holds what led up to a problem when you switch debug mode on.
  - *Server requests and errors*: the server's own list, with the traceback of each error.
  - *Try it*: plays the chime, and shows the auto-fix strip as "Claude working", "fix ready" or "not listening", with sample notes that exist only on the page.
- **🎯 Name parts**: point at any part of the screen to see its name (for the tracks, also the lane), and click to add the name to your report, so an upgrade can say exactly where. Esc stops.
- **Save for Claude** writes your words, the parts you named, what was on screen and the log to `debug\reports\<date>_<time>_<job code>.json`. Then tell Claude "check my debug reports". **Copy report** puts the same thing on the clipboard as text for the chat. Ctrl+Enter in the box saves.
- **On the tracks**: each clip shows its number and frames in yellow, the ruler gets a tick on every frame once you zoom in that far, and the hover preview adds the frames, source, volume, speed and segment id.
- **Player updated · click to reload**: when the player itself is changed (an upgrade), an open window says so; the reload comes back on the same frame. It and *New render ready* now float under the toolbar instead of pushing it onto two lines.
- A copy of the player as it was before debug mode is in `ARCHIVE\REVIEW PLAYER stable 2026-11-19 2247`.

## peeak. (2026-11-20): the rename and the next asks

- **Timeline:** scroll on the tracks to move along them, and Ctrl+scroll to zoom at the mouse.
  - The slider under the tracks moves along the timeline once you've zoomed in. − / + (or the - and = keys) zoom around the playhead, and Fit (F) shows it all.
  - This came from the user's 23:28 debug report: "make the slider move the time line and add the ctrl + mouse scroll".
- **▣ Overlay** (top bar) turns three overlays on and off, in or out of debug mode, and remembers them:
  - the frame / time / data readout on the video (H toggles it);
  - clip numbers and frames on the tracks;
  - a tick on every frame of the ruler.
- **🧲 Snap:** dragging or clicking on the tracks makes the playhead jump to the nearest clip start or end within 7 px. It uses the row under the mouse, or the video rows on the ruler.
  - The playhead turns yellow and says "A-ROLL 8 start".
  - S turns snapping off, and Alt drags freely.
- **Send to Claude** (improvement 5): notes wait until you press it, so a batch goes in one round and nothing changes mid-round.
  - ⚡ Auto-send (off by default) brings back "go by themselves after the last note".
  - A note's status shows "sent to Claude" until Claude takes it.
- **No chat open** (improvement 8): the scheduled task *peeak-autofix* checks every 20 minutes while the Claude app runs.
  - It picks up sent notes only when no session's watcher is listening.
- **Fixed strip** (improvement 7): it now stays until you press OK or open the new version. It used to vanish after 20 minutes.
- **The strategist's list** is found beside the gate report or in a folder above it.
- **⤓ Export** (play controls) exports only the timeline on screen, through `tools\capcut_export.py`. It runs as a background job, and the strip on the right follows it.
  - Since 2026-11-21 it is an **assisted export**, the user's choice: CapCut 9.8 shows no buttons or project cards to the tool, so it can't press them. You export in CapCut yourself, with any name and folder. The tool finds the video by its length (in the job's folders, Videos, Desktop, Downloads and Documents), checks it, and files it under the confirm box's name. It waits up to 30 minutes.
  - The strip shows the tool's "IN CAPCUT" steps big. The done page lists any other timeline that turned up and was filed too.
  - The confirm box offers the upload naming first (name.files: the Notion name + `_H1`, FULL for v1 and `REVISION\v<N>` after, as the Frame.io reviewer asked on CR-059 v4). The second choice is the CapCut name + `_h1` in FULL, the way CR-019 v2 was exported on the morning of 2026-11-20.
  - Hands off CapCut while it runs.
  - The file is checked with ffprobe before it's moved into place.
- **⚡ Auto-fix for machine warnings** (Review tab): a gate warning that `tools\warn_fix.py` can fix shows the fix and a button, and "⚡ Fix all" takes every fixable one.
  - It makes the next version, checks it (the gate and a before / after check) and renders its previews.
  - CapCut must be closed.
- **Hook boxes now match CapCut's height:** 139 px for two lines and 196 px for three on CR-059 v5. They had drawn 127 px.
  - Box height is background_height × px × 1.07 (was 0.6); the line gap is line_spacing × px × 0.706.
  - Older previews are drawn fresh once, since the fingerprint version went to 2.

## Faster re-renders (2026-11-20)

The user picked "Top 3 first" from the speed-up list. Re-render only what changed:
- Every frame gets a fingerprint of what is drawn on it: each layer's material, its position at that moment, and the source frame of a video. The fingerprints are kept beside the render in `frames_<timeline>.npz`.
- Before drawing, the renderer looks for the newest earlier render of the same timeline: this project's own, then the previous versions' (v3 → v2 → v1), then `--base`. Any frame whose fingerprint is in it gets copied instead of drawn. This works even after a trim, when everything after the cut moves earlier.
- A timeline with nothing changed is linked, not rendered. Same picture with new sound copies the video and mixes the sound.
- A copied frame is re-encoded. After `review.reuse_generations` copies in a row it is drawn fresh again, so the picture never softens.
- Renders from before 2026-11-20 (no `frames_*.npz`) are used when the timeline file they were drawn from is unchanged. That includes `draft_info.json` after CapCut only opened the project.
- Timelines render at the same time (`review.parallel`), one process each.
- Frames go to the encoder as yuv420p. ffmpeg's own colour conversion had held the Intel encoder to about 60 fps.
- Measured on CR-019 v2 (an emoji fix on three hooks): 16 min down to 2 min 15 s, with 1,019 of 24,799 frames drawn. A trim test drew nothing, and a re-run with nothing changed takes 2 s.
- `--full` draws everything again.
- The drawing itself didn't change: `text_layout()` now holds the text maths that `render_text()` draws with and that `tools\quick_fix.py` places hook emoji with. 2,054 text renders came out pixel-identical to the stable copy.

## peeak. 1.0.1: a desktop app (2026-11-20)

The user: "this is version 1.0.1 of peeak. and we will keep updating it". Built step by step with the user in a side session; the old Chrome `--app` window ("flimsy") is replaced.

**The app** (`peeak_app.py`; frozen it becomes `peeak.exe`): a thin shell that loads the player from this folder every start, so most updates need no rebuild.
- A real window: pywebview on the Edge WebView2 built into Windows, titled "peeak.", with its own taskbar button. It remembers its size, place and whether it was maximised.
- The server runs inside the app (`review_server.serve()` on a thread). Tools still run with the real Python 3.12 (`py_exe()`: env `PEEAK_PYTHON`, else the global Python 3.12), never with the app itself.
  - If the server can't run inside the app, it runs as a child process instead. A Windows job object ties that child to the app, so no stray servers are left behind.
- One instance: a second launch brings the open window forward (`POST /api/app/focus`) and quits.
- The port is 8765 (settings "port"). An old peeak. server there, such as the old shortcut's pythonw, is stopped and replaced; anything else on it gets a free port. `port.json` {port, pid, version, url, started, exe} is where Claude's tools find the app, and it is removed on Quit.
- The tray icon offers: Open, the auto-fix status, Palette, keep running in the tray when the window closes (on, the user's choice), Restart the server (after an update), Open the peeak. folder, the version, and Quit (which stops the server).
- App settings live in `%APPDATA%\peeak\settings.json`: window, palette, Calm style, close to tray. The WebView's own storage is in `%APPDATA%\peeak\webview`.
- `VERSION` (1.0.1 then; 1.0.2 since 2026-11-21) is shown on the start screen and in `/api/build`. `CHANGELOG.md` has one block per release.
- Run it from source: `.venv\Scripts\pythonw.exe peeak_app.py` (`--debug`, `--devtools`, `--check`). The `.venv` holds pywebview, pystray, Pillow, numpy and pyinstaller only.

**Look**
- Palettes: ◐ in ☰ Tools, or P. Hover or ↑ ↓ to preview live, click or Enter to keep, Esc to go back.
  - Default dark, Monochrome (greys only; status by lightness and shape), Light, High contrast, Charcoal (CapCut-like), Pastel, and Custom (accent + background pickers).
  - Every UI colour is a token on `:root`; the meaning colours (FAIL/MUST red, notes orange, WARN amber, Frame.io blue, snap/joins yellow, fixed green) stay apart in every palette. The video, the guides over it and the drawing colours are never recoloured.
- Calm style (☰ Tools, on by default; not with High contrast):
  - ghost buttons with one height and one rounding;
  - softer contrast and muted track colours;
  - a spaced side panel, with On screen folded to one line (click its heading).
- ☰ Tools under the logo holds Draw, Overlay ▸, Palette ▸, Text size, Hide the notes panel, All keys, Debug mode, Calm style and Ambient sound. T opens it, and a dot on it shows when one of them is on.
- The › arrow on the side panel's edge (or \) folds the notes panel away. The tracks start a little shorter, so the video is taller.
- Ambient sound: the 🌧/🎧 button by the bell turns it on and off; ☰ Tools ▸ Ambient sound picks one.
  - The choices: Lofi (a 20-track, about 1-hour playlist that loops, ⏭ skips), Lofi + rain, Music, Rain, Brook.
  - It's all made live with Web Audio: no audio files, nothing to license.
  - It fades out while the video plays.

**Start screen** (opens first in the app, `?home=1`; the peeak. logo comes back to it)
- The 2026-11-26 redesign (user: "fix the clutter ... more minimalistic"): a slim top bar holds the checks' health (Notion ✓ 18 s
  ago · Frame.io ✓ 1 min ago), a bell for News and the Review, Notion, Setup and Customize buttons (their boxes open under the
  greeting). The counts sit once, beside the greeting. On a window 1080 px or wider: Control on the left; your jobs, News, Points
  and Strategists on the right. Rows show short names ("UGC · a team member", from `hTitle`/`hShort` in `09-home.js`; the
  full name is the tooltip) on one line, and their buttons stay quiet until you point at the row. Six job tabs; Decided for
  you, Standing answers and Job history sit behind More. Line icons instead of emoji; a build's team lanes fold behind Details.
- Login: "Continue as" the saved editor (manly-config `editor`, else `defaults.json`), or another editor's Notion name + user id. It saves through `tools\set_editor.py`, so Claude's tools follow the same editor.
- Your jobs, in animated tabs: New (oldest first; Up next = the oldest clip job; AI formats are flagged as AI ads, which open from your AI ads tab), Working on, In Review, Revisions (Notion revision status, or Frame.io comments on the newest upload), Ready for upload, and Uploaded. Each job has links: Start, Review (its newest preview), Frame.io and Notion.
- Notion is read two ways (`peeak_jobs.py`):
  - **through Claude:** `jobs.json`, written by Claude's new-job watch, else `~\.claude\manly-job-watch.json`; ⟳ asks Claude for a fresh one;
  - **with a Notion key** the editor pastes in: live from both boards, read-only. The key is kept only in `%APPDATA%\peeak\notion.json`, is never sent to the page and never logged.
- Start and ⟳ leave a request in `requests\` for Claude (see below).

**Setup** (the ⚙ tile on the start screen; for a friend's laptop as much as this one)
- Media folders: where the player's Media tab finds B-roll. Add any number with Windows' folder picker (or paste a path). Each is indexed once, and the Media tab searches them all. With none chosen it uses the B-roll library from the brain's settings (`manly-config` library_dir, found by the drive label). Kept in `%APPDATA%\peeak\media.json`.
- Ready on this PC? checks Python 3.12 with OpenCV, numpy and Pillow; ffmpeg; CapCut; the brain and its tools; the media folders; the Pics.io key; and the two mother tabs: Claude for clip jobs and Claude for AI ads, each with a box for the Claude tab's name (any tab you have; the same name twice means one tab does both). Each row says whether Claude has a tab of that name (peeak. reads the Claude app's own tab list, read-only) and whether it listens. Each missing piece says how to get it, and the tile turns amber when something is needed.
- First run on a PC where BETA-01 isn't on the Desktop: peeak. asks for its folder with Windows' folder picker and remembers it (`%APPDATA%\peeak\settings.json` "home").
- Connections: Notion, Google Drive, Pics.io and Higgsfield (connectors), Claude in Chrome, and Frame.io (read through Chrome). They show as Claude last found them (`%APPDATA%\peeak\connections.json`). **Ask Claude to set up** sends a `setup` request to your clip jobs tab (Setup ▸ Claude for clip jobs).

**Claude sets peeak. up** (user, 2026-11-20: "like the connectors for everything")
- The project skill `BETA-01\.claude\skills\peeak-setup` makes Claude detect peeak. on any PC: a new laptop, a friend's.
- It runs `peeak_setup.py` (the checklist: app, editor, programs, folders, connections, what's left), checks its own connectors, and puts up connect cards for missing ones (never signing in for you).
- It saves the editor, asks where the media is, offers to install what's missing, starts the watchers, and records the connections.
- It runs on "set up peeak", "connect everything" or "check my setup", on the Setup button, and once on a PC that has never been checked.
- `python PEEAK\peeak_setup.py` prints the same checklist for anyone.

**Player additions**
- The 2026-11-26 redesign (user: "less cluttered, more straightforward"): the side panel's tabs sit right under the strips and
  the list scrolls on its own, filling the panel; one box at the bottom writes a note or asks peeak. (the Note / Ask peeak.
  switch, remembered; N, Media's "Use at" and a clip's "Note on this clip" switch it to Note). The header's Compare, Guides and
  ambient sound sit in one View menu (it reads "Comparing" while a comparison is on). The Frame.io tab shows the comments in
  rounds, one per version they were left on, the first round on top and the latest last, by hook then time inside; a round
  with nothing left to decide folds; the auto-fix switch is one line (its details in its tooltip).
- Export: the confirm box shows the file name and folder, with a CapCut name / Notion name switch.
  - The default is the Notion name + _H1 (name.files; the user's choice).
  - The Export done page shows the file, project, timeline, folder and checks, with Open folder / Play / Copy path. A failed export shows what happened and where the log is.
  - `tools\capcut_export.py` had a crash on its first look at CapCut's window, now fixed. It still needs a live retry.
- Media tab (beside Notes and Review). "Use at <time>" puts a `LIB:` / `PICS:` / AI-file line in the note box at that frame, so the fix uses it.
  - Library: the media bin (`peeak_library.py`, roadmap 2c): one search over Pics.io's B-ROLL, the PHAT BOI library (`MANLY CONTENTS\_LIBRARY_INDEX.csv`) and the media folders, ranked by the tags with a synonym table, filtered by source, who, shot, beat, length (and Real / AI in AI jobs). Hover plays 8 s, a click shows the tags. Banned clips never show, what the last jobs used is greyed and last, AI clips stay out of clip jobs. **Attach to note** adds the clip to the picked note (else the note box); **Add here** puts it on B-ROLL over the A-roll clip at the playhead in V1 in place, then the gate and the previews.
  - Pics.io: searched by Claude's connector (a `picsio_search` request). "Get it" downloads with `tools\picsio_get.py` (the key on this PC).
  - AI clip: an `ai_clip` request for your AI ads tab in Claude, which quotes the Revana credits and waits for your OK there first.
- Frame.io tab (beside Notes, Review and Media): the reviewer's comments on this job's uploads, read from the Frame.io check (`~\.claude\manly-frameio-watch.json`), with no need to open Frame.io. Each comment has its time (or range), the version it was left on, and **＋ Add to my notes** / Dismiss. On the timeline each comment is a blue line, and a range comment ("00:01:28 - 00:01:31") a blue span (☰ Tools ▸ Overlay ▸ Frame.io turns them off).
- **⚡ Auto-fix new comments** (the switch at the top of the Frame.io tab; user, 2026-11-20: "analyze, study, and understand the comment to the bit, then work on it then do a QA, then do a system ping when its done"):
  - Off by default, and it asks before turning on. Comments already there stay yours to decide; only comments that arrive after it's on go to Claude.
  - The server checks every 20 s, after each Frame.io check (8:15, 11:15, 14:15, 17:15, or Run now). A new comment becomes a note on the job's newest preview, pinned to its frame (or range), already "sent", with the text `[Frame.io auto-fix · <reviewer> on v<N>] <comment>` and the instructions to study it, fix it in the next version, run QA (strategist + quality checker) and reply. The Review decision is "send" with the reason "Frame.io auto-fix", so the card says "auto-fix: with Claude".
  - Claude's `autofix_watch.py` picks it up like any sent note. The switch, when it was turned on, and the last 12 comments it handed over are in `frameio_autofix.json`.
- ＋ Add to my notes makes exactly one note (it used to risk two).

**The ping** (user, 2026-11-20: "a system ping sound so when something is done like a fix or a revision, we would get alerted")
- A soft two-note chime (`web\ping.wav`, made by `icon\make_ping.py`) and a quiet Windows pop-up from the tray icon. It works with the window closed to the tray.
- It plays for every notification that pings (below). Several at once ping once, with a count.
- Turn it on or off with the tray's "Ping me when something is done" or **Sound** in the 🔔 list. The tray's "Play the ping" plays it once.

**Notifications** (user, 2026-11-21: "we no longer need to keep on looking back into these chats just to know if its done ... anything related to the process of making the video")
- 🔔 in the player opens the list: newest first, a red badge with how many are new, a dot on each new one. A line about a version opens it.
- News on the start screen shows the newest six under **Latest**. Anything new lights News's red dot and leads its header.
- They ping (chime + pop-up):
  - ✓ done: a fix is ready (Claude finished your notes, "in v3"); a job or revision is done (Claude says so); a Start job / setup / AI clip request is done; an export or the warning fixes finish; a job is ready for upload; the weekly quota is met;
  - ✦ new: a new Frame.io comment (saying whether the auto-fix took it); a new job on your board; a Notion status asking for a revision;
  - ✋ ask: Claude needs you in a tab;
  - ⚠ warn: something didn't go through, or a request waits because Claude isn't listening (after 5 min).
- A job moving between tabs is news once its new status has held for 3 minutes (2026-11-21). The job list is written in two steps (the watch file, then `jobs.json`), and at 08:09 that morning 13 jobs showed "Uploaded" for a minute in between, then "Ready for upload" again, which gave 24 lines for jobs that hadn't moved. A job missing from the list for a while keeps its last status. Moves made while peeak. was closed are still listed at the next start, without a ping.
- One fix round pings once (2026-11-21): peeak. sees your notes done ("Fix ready · CR-019 v4") and Claude also says "Revision ready · CR-019 v4". Whichever comes second, within 15 minutes for the same job and version, is listed without a ping. A new version is a new round.
- Listed without a ping: Claude took a request or started on your notes, a new version's previews were rendered (QA still to come), in review, uploaded, points added.
- peeak. sees most of it by itself: `peeak_notify.py` looks every 5 s at the notes, requests, exports, previews, the Frame.io check, the job list and the tally. What happened while peeak. was closed is listed at the next start, without pings.
- Claude's own steps come through `notify.py` (or `POST /api/notify`): `python PEEAK\notify.py "Revision ready · CR-019 v3" "2 notes fixed, QA passed." --level done --job CR-019 --project "<preview project>"`. Levels: done, ask, warn, new (ping), start, info (listed only). It works with peeak. closed too.

**Requests for Claude** (`requests\<time>_<kind>.json`, format in `peeak_jobs.py`):
- Kinds: `start_job`, `job_tab`, `refresh_jobs`, `picsio_search`, `setup` (clip) and `start_ai_job`, `ai_clip` and an AI job's `job_tab` (AI). Each request carries `mother` (the tab named in Setup for its type) and `role`; only a watcher started as `autofix_watch.py --mother clip|ai|all --tab "<that name>"` takes it (since 1.0.11; no BETA-01 or OPTIMUM PRIDE tab needed). A watcher without `--mother` takes notes only.
- Every job gets its own Claude tab: the mother tab proposes a card, the user clicks it once, and the job's tab opens under the mother tab in Claude's sidebar (never detached or moved into a group) (`tools\job_tab.py` keeps the request's `tab_state`). `job_tab`: the own tab of a job peeak.'s engine builds (or prices, for an AI ad), for work by hand; it never builds while the engine's claim is there.
- AI ads always go to the AI ads' mother tab (user, 2026-11-20: "always check if the job title has the word 'AI'"). A job with the word "AI" in its title, or an AI ad format, gets "Start in its own tab". The server also turns any start_job for such a job into start_ai_job.
- The watcher marks a request "taken", prints `PEEAKREQ {json}` and exits. The session then sets "done" or "failed" with a reply, and a `result` for searches and clips.

## peeak. 1.0.4: the beta installer (2026-11-21)
- `python packaging\build_beta.py` builds `PEEAK\dist\peeak-<version>-beta-setup.exe`. It rebuilds the share copy (tools\build_share.py), adds peeak., the agents and the setup skill, cleaned, then runs a leak check. It freezes peeak. with PyInstaller (PEEAK\.venv) and packs everything with Inno Setup (`packaging\peeak-beta.iss`). It never pushes or releases.
- Installed: `<kit>\PEEAK\app\peeak.exe` with the kit around it. The notes, previews and settings a friend makes stay when they install a newer beta over it, and also when they uninstall.
- Releases go to the public share repo <github account>/peeak-beta (since 2026-11-28; no GitHub sign-in or invite needed). The old
  <github account>/manly-editing-brain-share stays private (its history named people, its releases carried the head editor's setup).

## peeak. 1.0.3: the cooking pot and Customization (2026-11-21)

The user: "a little pop-up inside of peeak. ... in the bottom right like a pot in a stove, with an animation per percentage of when a job is about to be done". It was tried first on its own page (`lab\pot.html`), where the user picked a design from five and a layout for several jobs. Then: "make a settings in the menu ui called customization and add those and the color palette change option too ... these are the first few customization options we have".
- **The pot** shows in the bottom-right corner (over the player and the start screen) while something runs:
  - a light boil to 50%, a rattling lid to 75%, boiling over to 100%;
  - it settles when the job is done, with a ✓ (or a red ✗ if it didn't finish). The sound is the notification's ping; the pot makes none of its own.
  - The design is the badge ring with the line pot inside. The ring fills with the progress, blue, then amber, then red, then green.
  - Click it to open that version in the player. × hides it until a new job starts.
- **What it follows** (`/api/cooking`, from `peeak_cooking.py`, which the server reloads when it changes):
  - a fix round: notes queued or working, by the round's step (step n of 5);
  - the export and the warning fixes;
  - jobs Claude took from the start screen (Start job, AI ads and clips, setup);
  - builds Claude announces in the chat with its own "Job started · CR-007" ping (now required by BETA 0.05 PR-STUDIO-01 step 11).
  - A build runs until Claude's "Job ready" ping, not until its Start request turns "done" (which happens once the brief is written). Its ring counts the studio's steps (2026-11-21, the first job through everything, after the clock had shown 92% at about half way):
    - each round has the editor (`studio\rN\editor.md`), the machine check and previews (`qc_report.md`), then the strategist (`strategist\strategist.md`);
    - a list of changes adds another round, up to 3, so the bar can step back a little;
    - then the quality checker (`studio\qc_final\quality_checker.md`).
    - It shows as "Step 4 of 7 · the editor is fixing the strategist's notes (round 2 of up to 3)".
  - When Claude asks you something ("Claude needs you"), the pot says "Waiting for you in the job's Claude tab" and its ring holds still until work moves again.
  - The ring also holds, with "No progress for N min: is Claude still on it?", after 30 minutes with nothing new in the job's folder or its CapCut project and no render of its own running.
  - **Percentages are exact, never guessed** (the user, 2026-11-21: "make sure to be accurate with the percentages next time, that is a must"):
    - the number is the share of steps finished, so step 4 of 7 shows 43% (3 of 7 done), with no creeping between steps;
    - a fix round's five steps and the warning fixes' two stages count the same way;
    - work with no steps to go by (an export waiting for your export in CapCut, an AI clip, a setup check) shows no number: the pot simmers, the ring spins and the bar slides.
  - A finished entry stays 20 s, so the pot can settle.
- **Several jobs:** each job gets its own pot. Customization chooses **one card** (the pots side by side on one stove; click one to read its step, again to open it) or **a card per job** (stacked). Three show, then +N, and a finished job leaves after a few seconds.
- **🎨 Customization** (a tile on the start screen) holds the colour palettes (hover to preview, click to keep; the Custom pickers), Calm style, **Show the pot**, and **one card / a card per job**. "Try it" runs three sample jobs, which finish within a minute and leave nothing behind; so does debug mode's "Sample: 3 jobs cooking". The choices are kept with the app's settings (the palette in `%APPDATA%\peeak`, the pot in the page's own settings).

## peeak. 1.0.2: strategists (2026-11-21)

The user asked for a memory log of every strategist: what they usually ask to change on Frame.io, learned from every editor's jobs (not only ours), so a revision can see it coming. The BETA-01 session reads the Frame.io shares with `tools\strategist_notes.py` (BETA 0.05 card PR-REVISION-04, a full read and then every Saturday at 6 pm). Its `report` step writes `strategists.json` here after every sweep.
- **Strategist** tab in the player (beside Frame.io): a card for each of the job's strategists (from its Notion strategist field), with:
  - their top asks as bars, with their share of that strategist's notes. Themes the file marks as not asks (`not_asks`: other, praise, acknowledgements, "here too" repeats and their own brief changes) are left out of the top asks but keep their bars in the Strategists tab;
  - **Before you upload, check**: the pre-check list, with tick boxes kept per version on this PC;
  - one or two quotes in their own words, from an AI job when this is one;
  - "All of <name>'s notes ›".
- Several strategists on one job get a card each. A C-code job has no strategist (Creator Program). Its cards are for the reviewers who commented on it, most first, each with "N notes on this job" (the file's `commenters` per job, added 2026-11-21). If nobody has commented yet, it shows every Creator Program reviewer. A strategist whose notes haven't been read yet, or a job not in the file yet, gets a line saying so.
- **🎯 Strategists** on the start screen (under Points; one click folds it open):
  - every strategist, each with every ask as a bar (a click shows their words) and the pre-check list;
  - their latest notes, each with its job, hook, version, timecode, date and who posted it;
  - who posted their notes (most come from the shared Manly Editors account, and the tool files each note under the job's strategist on Notion);
  - when the file was built, how many shares were read, and a search box (a strategist, an ask, a job such as CR-045, or their words).
- Every bar is on one scale, so strategists compare: the biggest share anyone has is a full bar.
- peeak. only reads `strategists.json` (`/api/strategists`) and never changes it. It reads it again when it changes: opening the Strategists tab or ⟳ checks at once, and otherwise at most once a minute. While the tool is rewriting it, the last full copy stays on screen.

## Keys

| Key | Does |
|---|---|
| Space | Play / pause (clicking the video works too) |
| L / J | Play forward / backward; press again for 2× and 4× |
| K | Stop |
| ← → | One frame back / forward |
| Shift + ← → | One second |
| Home / End | Start / end of the timeline |
| ↑ / ↓ | Previous / next clip on the picked clip's track (picks the A-roll clip under the playhead first) |
| Esc | Unpick the clip, close the keys sheet or the floating note box |
| R | Loop the I–O range, else the picked clip, else the timeline |
| \ | Focus mode: hide the side panel |
| ? | All keys |
| I / O / X | Range in / range out / clear range |
| N | Write a note (Enter saves, Shift+Enter for a new line) |
| [ ] | Previous / next timeline |
| D | Draw on the frame (Ctrl+Z undoes a mark) |
| G | Cycle the guides |
| F | Fit the lanes to the whole timeline (scroll on the lanes to move along them, Ctrl+scroll to zoom) |
| = / − | Zoom the tracks in / out around the playhead |
| H | The frame / time readout on the video, on or off |
| S | Snap the playhead to clip edges, on or off (Alt drags freely) |
| ` | Debug mode: the readout, the debug panel, the log, reports for Claude |
| P | Colour palette: ↑ ↓ previews, Enter keeps, Esc goes back |
| T | The ☰ Tools menu |

Click or drag on the lanes under the video to scrub. Dots on the lanes are notes: orange is open, green is done.

## How close the preview is to CapCut

- **Timing is exact.** Every cut, caption and B-roll comes from the project's own frame numbers.
- **The look was calibrated** against the user's own CapCut export (CR-059 v2_h1, 2026-11-19):
  - picture and B-roll framing match
  - hook box, emoji, caption size, outline and position match within a pixel or two
  - the hook box's height was 11-13 px short until 2026-11-20 (the strategist's CR-019 v2 check); it now matches CapCut's within a pixel (CR-059 v5: 196 / 139 / 139 / 139 against CapCut's 196 / 140 / 139 / 138)
- **Not drawn:** CapCut effects, transitions, filters, masks, text animations and audio fades. Export from CapCut for the final pixel check.
- **Size:** previews are 540×960 at about 1.6 Mb/s, about 20 MB per timeline.

## Files

- `review_render.py`: CapCut project → preview MP4s + index.json. Read-only on the project and the media.
  - `--timeline H1,BODY` renders only those timelines.
  - `--frame 12.5` writes one PNG still.
  - `--full` draws every frame again, `--base "<project>"` adds another project's previews to copy frames from, `--jobs 1` renders one timeline at a time.
  - `previews\<project>\frames_<timeline>.npz`: the frame fingerprints of each render (moved to `prev\` with it).
- `review_server.py`: the local server. It listens on 127.0.0.1 only, serves the videos with byte ranges for seeking, and saves notes. It keeps a log of its last 400 requests and of its errors for debug mode (`/api/debug`); `--debug` also prints every request.
- `debug\reports\`: the reports saved from debug mode, newest last by name.
- `web\index.html`: the page.
- `launch_player.pyw`: what the desktop shortcut runs. It starts the server when needed (its output goes to `server.log`) and opens the player window. The icon is `web\review_player.ico`.
- `previews\<project>\sprite_<timeline>.jpg/.json`: the small frames for the track pictures, the hover preview and the note cards, made once per render. `prev\` holds the render before the newest one, for before / after.
- `autofix_watch.py`: the auto-fix watcher Claude keeps running while you review. It never edits a project: it marks your new notes queued and wakes Claude. `--once` shows what it would pick and changes nothing.
- `cache\`: all-intra proxies of the source media, for exact frame reads. Also the Media tab's library index, thumbnails (`media_thumbs`) and previews (`media_prev`). Safe to delete; it is all rebuilt when needed.
- `calib\`: the calibration stills (CapCut export vs preview).
- `peeak_app.py`: the desktop app (window, tray, one instance, the server's life, port.json). `app.log` is its log.
- `peeak_jobs.py`: the start screen's server side (editor, jobs, Notion key, requests). `peeak_media.py`: the Media tab's (library, thumbnails, previews, Pics.io "Get it"). The server loads both from disk and reloads them when they change.
- `VERSION`, `CHANGELOG.md`: the version (1.0.3) and what changed in each release.
- `peeak_cooking.py`: what's cooking for the pot in the corner (fix rounds, the export and warning fixes, requests Claude took), read by `/api/cooking`.
- `lab\`: try-outs peeak. doesn't load. `lab\pot.html` (2026-11-21) is the boiling-pot progress pop-up: light boil to 50%, a rattling lid to 75%, boiling over to 100%, then it settles with the ping.
  - Five flat designs in peeak.'s palette colours (Classic, Line, Peeking, Badge, Round) follow one simulated job side by side; "Try in the corner" shows one at its real size.
  - The user's pick (★, 2026-11-21: "the badge design for the background but the pot design is from b the line one") is the badge's ring with a neutral disc and the line pot inside. The ring fills with the progress in the stage's colour, then goes green. It is the corner's and the several-jobs default.
  - "Several jobs at once" gives each job its own pot, either on one stove or as a small card per job. Three show at a time, then "+N". A finished one pings and leaves after about 5 s. The user picked **one stove** (2026-11-21): one card with a badge per job, each ring showing that job's progress.
  - It stays on its own page until the user picks a design and says to bring it in.
- `strategists.json`: every strategist's usual Frame.io asks, written by `tools\strategist_notes.py report` (BETA 0.05 PR-REVISION-04); peeak. only reads it. It holds other editors' jobs and the reviewers' own words, so it stays out of any share.
- `defaults.json`: the editor the login offers when none is saved.
- `icon\`: the app icon, two eyes peeking over a ledge (the user's pick, 2026-11-20). `peeak_icon.svg` is the source, and `make_icon.py` writes `web\peeak.ico` (16–256 px), `web\peeak.png` and `web\peeak_96.png`. `preview.png` shows it at each size. The old "p." icons are in `backup\icons-before-2026-11-20`.
- `port.json`: the running app's port and pid (written by the app, removed on Quit). `jobs.json`: the job list Claude writes.
- `requests\`: the start screen's and Media tab's requests for Claude.
- `frameio_autofix.json`: the Frame.io auto-fix switch (on, since), the comments already seen, and a log of the ones handed to Claude. `web\ping.wav`: the ping.
- `peeak_notify.py`: the notifications (what peeak. sees, the feed). `notifications.json`: the feed, the last 300. `cache\notify_state.json`: what it saw last time. `notify\`: Claude's notifications waiting to be taken in. `notify.py`: how Claude (or any tool) sends one.
- `.venv\`: the app's own Python packages (not synced or backed up). `backup\`: copies of files from before the 2026-11-20 changes.
- `launch_player.pyw`: the old shortcut launcher (Chrome `--app` window). It's kept until the desktop shortcut points at the app.
