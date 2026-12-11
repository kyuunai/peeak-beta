# AI jobs: how peeak.'s AI runs make an AI ad

peeak. gives this file to its AI runs on a PC that doesn't have the author's own AI folder. The AI ad brain comes first on anything creative: `MANLY AI AD BRAIN - shared copy.txt` in the kit folder (lanes, hooks, story structures, ending block, QC gate). This file sets the order of the work and where it's saved.

## Generator: Revana
- Make every AI image and video on Revana (the claude.ai Revana connector). Quote with `get_quote` (free) first. In peeak.'s runs the user has already approved the quote and set a credit cap: never go over it.
- **Seedance 2.5 = 480p ONLY.** Pass `resolution: "480p"` on every Seedance call (Revana's default is 720p). Never use `draft_id`. Upscale each Seedance clip on Higgsfield with Topaz (`topaz_video` on the Higgsfield CLI) before it goes into the edit.
- Higgsfield is only for the Topaz upscale. Start nothing else there.
- Models: Kling 4.0 (`kling-4.0`) for AI video, Seedance 2.5 (`seedance-2.5`) only for lip-sync.
- Not sure about a setting? Stop and ask (needs_you). Don't guess.

## AI job order
References first, then the whole video, so everything stays consistent to the end. Never generate a scene before its references exist.
1. **Take the job order:** read the brief and the script in full (Concept Name, hooks, every scene, the offer).
2. **Analyse the script.**
   - Every character, with age, look and wardrobe for each story state (e.g. before and after).
   - Every location, with its light, time of day and where each fixed object stands.
   - Every prop and product shot.
   - The scene list: who is in each scene, the location, the blocking and the camera angle.
   - Write it all down as `<job>\CONSISTENCY_LOCK.md` (the AI ad brain's A7.3): the look-lock sentence, the references and their links.
3. **Make the references.**
   - One character sheet per character (and per story state): front, three-quarter and side views, plain background, neutral light.
   - One empty set plate per location, with no people.
   - The product comes from a real bottle photo or library shot, never invented.
   - Save each approved image in `<job>\REFS\`. Upload it with Revana's `upload_file` so later scenes can use it as a reference picture, and record every link in the lock.
4. **Check gate.** Show every reference with the credit quote for the whole video, and wait for the go. This is the only stop between the references and the end.
5. **Make the whole video, scene by scene, with the references.**
   - Each scene starts as a still made from its references (character plus set, with the exact description from the lock), checked against the lock.
   - That still is the clip's start frame.
   - Check every clip against the lock: a clip that drifts (face, outfit, light, props, side, made-up bottle, rotated frame, cut-off line) is redone before moving on.
   - Keep going to the last scene without stopping, unless something needs the user's decision or the credits would pass the cap.
6. **Assemble, caption, QC and export** with the AI ad brain's finishing rules, then save as below.
- Standing rules on every AI job: the teen is always clothed; no "lemon myrtle" or "tea tree" on screen; no competitor branding; every "free" is "FREE"; the real product only.

## Saving AI videos
Save every AI job in the `AI videos` folder peeak. names in the run's instructions (in the kit folder unless set otherwise):
`AI videos\<MON> WORKS <YEAR>\<Batch + CR>\`
- The month comes from today's date (e.g. `DEC WORKS 2026`); make the folder when it's missing.
- The job folder is the first two parts of the Notion Concept Name (e.g. `Batch 45_CR-023`): the full name is too long for a Windows folder.
- Every file is named with the full Concept Name, copied character for character from Notion:
  - `CLIPS\<Concept Name>_S01.mp4`, `_S02`… for the scene clips (scene numbers from the brief).
  - `FULL\<Concept Name>_H1.mp4`, `_H2`…: each complete video, hook + body.
  - `BODY\<Concept Name>_body.mp4`: the body alone.
  - `HOOKS\<Concept Name>_H1.mp4`, `_H2`…: each hook alone.
- Never put v2, final, copy or dates in a name. Never overwrite a delivered export.
