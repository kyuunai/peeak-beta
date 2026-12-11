# ⚠️ Start here: set up peeak. before you use it

**You need this to use peeak.** peeak. only works when all four steps below are done on your laptop. Skip one and your jobs never reach Claude, or Claude can't reach your Notion, Drive or Revana. It takes about 20 minutes, once per laptop.

> If peeak. shows a ✗ in Setup, or a job sits on "waiting", come back here: one of these steps isn't done.

## The four steps (do them in order)

1. **Install peeak.**
   - Open [Releases → latest](../../releases/latest), download `peeak-1.0.28-beta-setup.exe` (or the newest one there) and run it. Windows may say "unknown publisher": More info ▸ Run anyway.
   - Tick **Get the programs the tools need** (Python 3.12, FFmpeg, GitHub CLI) and **Install Claude Code**.
   - Install **CapCut** yourself.
2. **Connect Claude: type `set up peeak`.**
   - Start Menu ▸ peeak. ▸ **Claude Code in the kit folder**, say yes to trusting the folder, then type **set up peeak**.
   - Claude checks Notion, Google Drive, Pics.io and Claude in Chrome, plus Revana and Higgsfield if you make AI ads. It asks your Notion editor name and where your B-roll lives.
   - Anything missing gets a **connect card**: click it and sign in yourself. Claude never types passwords or keys, and it asks before installing anything.
3. **Log in to peeak.**
   - Open peeak. and pick your editor name. Your Notion jobs show up, oldest first.
4. **Make your two mother tabs.** This is what sends jobs to Claude.
   - In peeak. ▸ Setup, find **Claude for clip jobs** and **Claude for AI ads**. Keep the names "Clip jobs" and "AI ads", or type the name of any tab you have in Claude. The same name in both means one tab does both.
   - In the **Claude app** (its **Code** tab), open a tab with that name in the kit folder, or start a new one there.
   - Type **be the peeak. mother tab for clip jobs** in one, and **be the peeak. mother tab for AI ads** in the other.
   - Each Setup row turns **✓ Listening**. Keep these two tabs open while you work.
   - Say yes when Claude offers the **keep-alive**: a mother tab stops listening when your laptop sleeps or the Claude app restarts, and the keep-alive starts it again by itself (it checks every 10 minutes while Claude is open, and right when you open it).

```mermaid
flowchart TD
  A["1. Install peeak."] --> B["2. Type set up peeak in Claude"]
  B --> C["3. Log in to peeak."]
  C --> D["4. Two mother tabs, both listening"]
  D --> E(["Ready: every job opens in its own tab"])
  classDef you fill:#E1F5EE,stroke:#0F6E56,color:#04342C
  class A,B,C,D you
```

## How the pieces fit

- **peeak.** is where you click: your job list, the video player, Setup and Control. Its **engine** is a background team of Claude workers (no window) that builds clip jobs, fixes notes and makes AI ads.
- **Mother tabs** ("Clip jobs", "AI ads") only listen. When peeak. needs Claude, the request goes to the tab you named, and that tab puts up one card per job. It never does the job itself.
- **Job tabs**: one Claude tab per job, named by its code (for example CR-051), sitting inside its mother tab. That's where you, or Claude, work on that job by hand.

```mermaid
flowchart LR
  P["peeak.<br/>dashboard and engine"] --> M1
  P --> M2
  subgraph CA["Claude app"]
    M1["Clip jobs<br/>mother tab"] --> J1["CR-051<br/>its own job tab"]
    M2["AI ads<br/>mother tab"] --> J2["CR-108<br/>its own job tab"]
  end
  P -.-> S[("Notion, Drive, Frame.io, Revana")]
  CA -.-> S
```

## A clip job, every day

Teal is you, purple is peeak. or Claude.

```mermaid
flowchart TD
  a["You: press Start in peeak."] --> b["peeak. builds it<br/>editor, strategist, final QA"]
  b --> c["A card in your Clip jobs tab<br/>one click opens its own tab"]
  c --> d["You: review it, pin notes"]
  d --> e["peeak. fixes your notes<br/>same project, new preview"]
  classDef you fill:#E1F5EE,stroke:#0F6E56,color:#04342C
  classDef app fill:#EEEDFE,stroke:#534AB7,color:#26215C
  class a,d you
  class b,c,e app
```

- The pot in peeak.'s corner shows each job's progress and time left, and peeak. pings you when it's ready.
- Up to 2 clip jobs build at once (Setup ▸ Jobs, 1 to 10).
- When it's right, **Approve & post** opens your Frame.io project and you drag the files in. peeak. never posts by itself.

## An AI ad

```mermaid
flowchart TD
  q["You: Get a quote<br/>free, priced on Revana"] --> ap["Approve the cost<br/>you, or auto-approve"]
  ap --> r["References made<br/>characters and sets"]
  r --> g["You: check them, then Go on"]
  g --> v["The video is made<br/>Revana, Topaz upscale, captions"]
  classDef you fill:#E1F5EE,stroke:#0F6E56,color:#04342C
  classDef app fill:#EEEDFE,stroke:#534AB7,color:#26215C
  class q,ap,g you
  class r,v app
```

- Turn on **Setup ▸ AI jobs ▸ Run AI jobs in peeak.** to get the 🤖 Get a quote button.
- If the ad needs character voices, the quote lists every one: make them in ElevenLabs and put them in the job's VO folder.
- The finished video lands in the job's FULL folder. If a run stops (a missing voice, the balance), fix it and press **Go on again** in Control.
- **Start in its own tab** does the same steps inside the job's Claude tab, from your "AI ads" tab.

## What keeps it safe

- Every AI job stops at its own credit cap. **Approve AI quotes by themselves** (off until you turn it on) uses the quote's own cap and pings you the amount.
- Seedance only at 480p, and Higgsfield only for the Topaz upscale: a check blocks anything else.
- Clip jobs and AI jobs each have an "at once" limit in Setup (2 and 1 to start).
- peeak. never writes to Notion and never posts to Frame.io by itself.

## Updates

peeak. looks for a newer beta when it starts (🎨 Customization ▸ Updates ▸ Check now) and installs it the next time it opens. No GitHub account is needed: the kit's releases are public.

**peeak.'s code stays as kyu ships it.** Claude in your kit won't change it, and if a file of it is changed anyway, peeak. puts it back the next time it starts. Changes come only in kyu's updates, and peeak. only installs updates kyu published. If you want something changed, ask kyu.

## If something's off

| You see | Do this |
|---|---|
| peeak. opens on an empty player and nothing responds | Your install is from before 1.0.21: download the newest installer from [Releases → latest](../../releases/latest) and run it. Your notes and settings stay. |
| Setup says "Claude has no tab called …" | Put the name of one of your Claude tabs in the box, or start a tab in the kit folder and type the mother-tab phrase. |
| Setup says "… is the one listening" | The names don't match: fix the name in Setup, or type the phrase in the tab you named. |
| A job stays "waiting for Claude" | That type's mother tab isn't listening: type the phrase in it again. |
| An AI job's card says it stopped | Fix what it says, then press **Go on again** in Control. |
| peeak. shows an older version | Go to its home screen with nothing open: it reloads itself within 15 seconds. |

---

# ⚠️ Start here: set up peeak. before you use it

**You need this to use peeak.** peeak. only works when all four steps below are done on your laptop. Skip one and your jobs never reach Claude, or Claude can't reach your Notion, Drive or Revana. It takes about 20 minutes, once per laptop.

> If peeak. shows a ✗ in Setup, or a job sits on "waiting", come back here: one of these steps isn't done.

## The four steps (do them in order)

1. **Install peeak.**
   - Open [Releases → latest](../../releases/latest), download `peeak-1.0.28-beta-setup.exe` (or the newest one there) and run it. Windows may say "unknown publisher": More info ▸ Run anyway.
   - Tick **Get the programs the tools need** (Python 3.12, FFmpeg, GitHub CLI) and **Install Claude Code**.
   - Install **CapCut** yourself.
2. **Connect Claude: type `set up peeak`.**
   - Start Menu ▸ peeak. ▸ **Claude Code in the kit folder**, say yes to trusting the folder, then type **set up peeak**.
   - Claude checks Notion, Google Drive, Pics.io and Claude in Chrome, plus Revana and Higgsfield if you make AI ads. It asks your Notion editor name and where your B-roll lives.
   - Anything missing gets a **connect card**: click it and sign in yourself. Claude never types passwords or keys, and it asks before installing anything.
3. **Log in to peeak.**
   - Open peeak. and pick your editor name. Your Notion jobs show up, oldest first.
4. **Make your two mother tabs.** This is what sends jobs to Claude.
   - In peeak. ▸ Setup, find **Claude for clip jobs** and **Claude for AI ads**. Keep the names "Clip jobs" and "AI ads", or type the name of any tab you have in Claude. The same name in both means one tab does both.
   - In the **Claude app** (its **Code** tab), open a tab with that name in the kit folder, or start a new one there.
   - Type **be the peeak. mother tab for clip jobs** in one, and **be the peeak. mother tab for AI ads** in the other.
   - Each Setup row turns **✓ Listening**. Keep these two tabs open while you work.
   - Say yes when Claude offers the **keep-alive**: a mother tab stops listening when your laptop sleeps or the Claude app restarts, and the keep-alive starts it again by itself (it checks every 10 minutes while Claude is open, and right when you open it).

```mermaid
flowchart TD
  A["1. Install peeak."] --> B["2. Type set up peeak in Claude"]
  B --> C["3. Log in to peeak."]
  C --> D["4. Two mother tabs, both listening"]
  D --> E(["Ready: every job opens in its own tab"])
  classDef you fill:#E1F5EE,stroke:#0F6E56,color:#04342C
  class A,B,C,D you
```

## How the pieces fit

- **peeak.** is where you click: your job list, the video player, Setup and Control. Its **engine** is a background team of Claude workers (no window) that builds clip jobs, fixes notes and makes AI ads.
- **Mother tabs** ("Clip jobs", "AI ads") only listen. When peeak. needs Claude, the request goes to the tab you named, and that tab puts up one card per job. It never does the job itself.
- **Job tabs**: one Claude tab per job, named by its code (for example CR-051), sitting inside its mother tab. That's where you, or Claude, work on that job by hand.

```mermaid
flowchart LR
  P["peeak.<br/>dashboard and engine"] --> M1
  P --> M2
  subgraph CA["Claude app"]
    M1["Clip jobs<br/>mother tab"] --> J1["CR-051<br/>its own job tab"]
    M2["AI ads<br/>mother tab"] --> J2["CR-108<br/>its own job tab"]
  end
  P -.-> S[("Notion, Drive, Frame.io, Revana")]
  CA -.-> S
```

## A clip job, every day

Teal is you, purple is peeak. or Claude.

```mermaid
flowchart TD
  a["You: press Start in peeak."] --> b["peeak. builds it<br/>editor, strategist, final QA"]
  b --> c["A card in your Clip jobs tab<br/>one click opens its own tab"]
  c --> d["You: review it, pin notes"]
  d --> e["peeak. fixes your notes<br/>same project, new preview"]
  classDef you fill:#E1F5EE,stroke:#0F6E56,color:#04342C
  classDef app fill:#EEEDFE,stroke:#534AB7,color:#26215C
  class a,d you
  class b,c,e app
```

- The pot in peeak.'s corner shows each job's progress and time left, and peeak. pings you when it's ready.
- Up to 2 clip jobs build at once (Setup ▸ Jobs, 1 to 10).
- When it's right, **Approve & post** opens your Frame.io project and you drag the files in. peeak. never posts by itself.

## An AI ad

```mermaid
flowchart TD
  q["You: Get a quote<br/>free, priced on Revana"] --> ap["Approve the cost<br/>you, or auto-approve"]
  ap --> r["References made<br/>characters and sets"]
  r --> g["You: check them, then Go on"]
  g --> v["The video is made<br/>Revana, Topaz upscale, captions"]
  classDef you fill:#E1F5EE,stroke:#0F6E56,color:#04342C
  classDef app fill:#EEEDFE,stroke:#534AB7,color:#26215C
  class q,ap,g you
  class r,v app
```

- Turn on **Setup ▸ AI jobs ▸ Run AI jobs in peeak.** to get the 🤖 Get a quote button.
- If the ad needs character voices, the quote lists every one: make them in ElevenLabs and put them in the job's VO folder.
- The finished video lands in the job's FULL folder. If a run stops (a missing voice, the balance), fix it and press **Go on again** in Control.
- **Start in its own tab** does the same steps inside the job's Claude tab, from your "AI ads" tab.

## What keeps it safe

- Every AI job stops at its own credit cap. **Approve AI quotes by themselves** (off until you turn it on) uses the quote's own cap and pings you the amount.
- Seedance only at 480p, and Higgsfield only for the Topaz upscale: a check blocks anything else.
- Clip jobs and AI jobs each have an "at once" limit in Setup (2 and 1 to start).
- peeak. never writes to Notion and never posts to Frame.io by itself.

## Updates

peeak. looks for a newer beta when it starts (🎨 Customization ▸ Updates ▸ Check now) and installs it the next time it opens. No GitHub account is needed: the kit's releases are public.

**peeak.'s code stays as kyu ships it.** Claude in your kit won't change it, and if a file of it is changed anyway, peeak. puts it back the next time it starts. Changes come only in kyu's updates, and peeak. only installs updates kyu published. If you want something changed, ask kyu.

## If something's off

| You see | Do this |
|---|---|
| peeak. opens on an empty player and nothing responds | Your install is from before 1.0.21: download the newest installer from [Releases → latest](../../releases/latest) and run it. Your notes and settings stay. |
| Setup says "Claude has no tab called …" | Put the name of one of your Claude tabs in the box, or start a tab in the kit folder and type the mother-tab phrase. |
| Setup says "… is the one listening" | The names don't match: fix the name in Setup, or type the phrase in the tab you named. |
| A job stays "waiting for Claude" | That type's mother tab isn't listening: type the phrase in it again. |
| An AI job's card says it stopped | Fix what it says, then press **Go on again** in Control. |
| peeak. shows an older version | Go to its home screen with nothing open: it reloads itself within 15 seconds. |

---

# Manly editing brain (shared copy)

A clean copy of a Manly video-ad editing setup, made 2026-11-17 for sharing. Nothing here is linked to the live setup: changes made here never reach it.

## Quick start
1. Open **[Releases → latest](../../releases/latest)** (right side of this page) and download `peeak-beta.zip` (everything), or just the brain files on their own. The green **Code → Download ZIP** button above gives the same files.
2. Give the brain file to Claude (claude.ai, the desktop app or Claude Code) and say: "This is your editing brain. Read L0 and L1 first, L2 is the rulebook, then help me edit this job."
3. Your editor is set by a question, not by editing the file: on the first session Claude asks "What's your editor name on Notion?", finds you in Notion, confirms and saves it (`tools/set_editor.py`). Say "change editor" to switch later. Boards and folders: the top section of the brain file says what to point at your own setup.
4. Want the tools too? Open Claude Code in the unzipped folder and see *Running the tools* below.

| Path | What it is |
|---|---|
| `MANLY EDITING BRAIN - shared copy.txt` | The rules, in one file. Start with its top section. |
| `MANLY AI AD BRAIN - shared copy.txt` | The AI ad rules: lanes, hook library, story structure, ending block, QC gate and the winner library (top 15 AI ads, by rank and theme). Use it for AI-generated ads. |
| `tools/` | The editing scripts the rules name (cutting, captions, rendering, QC, CapCut project building). |
| `skills/manly-ad-standards/scripts/` | The CapCut project writer and templates the build tools use. |

Taken out: links to private boards and review pages, account and page IDs, emails, people's names (shown by role, creators as Creator A-F), job notes, and per-job scripts.

## Running the tools
- Python 3.12, FFmpeg, faster-whisper (medium model), av 15.1.0 (not newer), numpy, opencv-python-headless and pypdf.
- Paths: the scripts expect jobs under `Desktop/MANLY WORKS`, and the CapCut writer under `~/.claude/skills/manly-ad-standards/scripts`. Where a path shows `<user>`, put your own user folder. Folder settings are read from `~/.claude/manly-config.json` (`work_dir`, `library_dir`, `library_drive_label`, `capcut_drafts_dir`).
- New clip jobs use `tools/render_job.py` with a `job.json` in the job folder (see the note at the top of that script).

## peeak. beta: the installer (BETA 0.05 kit + peeak. 1.0.28)
**Easiest way in:** open **[Releases → latest](../../releases/latest)** and download `peeak-1.0.28-beta-setup.exe`, then run it.
- It installs this whole kit (the brain, the AI ad brain, the tools, the studio agents, the skills and peeak.) into a folder
  you choose, `Desktop\BETA-01` by default, with a Start Menu entry, an optional desktop shortcut and an uninstaller
  (Windows Settings ▸ Apps). It needs no admin rights. Windows may warn about an unknown publisher: More info ▸ Run anyway.
- **peeak.** is the review app: it shows Claude's CapCut builds as previews, you pin notes on frames, and Claude fixes them.
  It opens without Python; its previews and Claude's tools need Python 3.12, FFmpeg and a few packages. Tick
  "Get the programs the tools need" in the installer (or run it later from the Start Menu). Install CapCut yourself.
- **Claude Code:** tick "Install Claude Code" (or Start Menu ▸ peeak. ▸ Install Claude Code). It runs Anthropic's own installer
  script from claude.ai (no admin rights; Windows 10 1809 or later) and falls back to winget. Signing in happens in your
  browser the first time, and Claude Code needs a paid Claude plan (Pro, Max, Team or Enterprise) or a Console account.
  The Claude desktop app's Code tab works too: choose the kit folder, Local.
- Then open Start Menu ▸ peeak. ▸ **Claude Code in the kit folder**, say yes to trusting the folder, and type **"set up peeak"**:
  Claude checks the connectors (Notion, Google Drive, Pics.io, Higgsfield, Claude in Chrome), your editor name and your
  media folders. It never signs in or types keys for you, and it asks before running tools.
- This is a **beta**: it works, but expect rough edges. Your notes, previews and settings stay when you install a newer beta over it.

| Path | What it is |
|---|---|
| `PEEAK/` | peeak. (the review app). `PEEAK/app/peeak.exe` is added by the installer. |
| `.claude/agents/` | The studio agents: the editor, the strategist and the quality checker. |
| `.claude/skills/peeak-setup/` | The setup Claude runs on "set up peeak". |

Also taken out of peeak.: the job previews, notes, job list, logs, the strategists' Frame.io notes, and the boards' Notion ids
(`PEEAK/peeak_jobs.py` BOARDS, only needed when peeak. reads Notion with its own key).

made by kyu · powered by Claude

## peeak. beta: the installer (BETA 0.05 kit + peeak. 1.0.28)
**Easiest way in:** open **[Releases → latest](../../releases/latest)** and download `peeak-1.0.28-beta-setup.exe`, then run it.
- It installs this whole kit (the brain, the AI ad brain, the tools, the studio agents, the skills and peeak.) into a folder
  you choose, `Desktop\BETA-01` by default, with a Start Menu entry, an optional desktop shortcut and an uninstaller
  (Windows Settings ▸ Apps). It needs no admin rights. Windows may warn about an unknown publisher: More info ▸ Run anyway.
- **peeak.** is the review app: it shows Claude's CapCut builds as previews, you pin notes on frames, and Claude fixes them.
  It opens without Python; its previews and Claude's tools need Python 3.12, FFmpeg and a few packages. Tick
  "Get the programs the tools need" in the installer (or run it later from the Start Menu). Install CapCut yourself.
- **Claude Code:** tick "Install Claude Code" (or Start Menu ▸ peeak. ▸ Install Claude Code). It runs Anthropic's own installer
  script from claude.ai (no admin rights; Windows 10 1809 or later) and falls back to winget. Signing in happens in your
  browser the first time, and Claude Code needs a paid Claude plan (Pro, Max, Team or Enterprise) or a Console account.
  The Claude desktop app's Code tab works too: choose the kit folder, Local.
- Then open Start Menu ▸ peeak. ▸ **Claude Code in the kit folder**, say yes to trusting the folder, and type **"set up peeak"**:
  Claude checks the connectors (Notion, Google Drive, Pics.io, Higgsfield, Claude in Chrome), your editor name and your
  media folders. It never signs in or types keys for you, and it asks before running tools.
- This is a **beta**: it works, but expect rough edges. Your notes, previews and settings stay when you install a newer beta over it.

| Path | What it is |
|---|---|
| `PEEAK/` | peeak. (the review app). `PEEAK/app/peeak.exe` is added by the installer. |
| `.claude/agents/` | The studio agents: the editor, the strategist and the quality checker. |
| `.claude/skills/peeak-setup/` | The setup Claude runs on "set up peeak". |

Also taken out of peeak.: the job previews, notes, job list, logs, the strategists' Frame.io notes, and the boards' Notion ids
(`PEEAK/peeak_jobs.py` BOARDS, only needed when peeak. reads Notion with its own key).

made by kyu · powered by Claude
