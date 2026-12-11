# Start of every session

1. Run `python tools/set_editor.py --check`.
   - It prints an editor: carry on.
   - It says NO EDITOR SET: ask "What's your editor name on Notion? (the name in the Editor column of your job board)".
     Look the name up with the Notion connector (notion-get-users). Several matches: list name + email and ask which.
     Confirm in one line ("I'll take and watch jobs where Editor is <name> (<email>). OK?"), then save it with
     `python tools/set_editor.py --name "<name>" --id <Notion user id> --email <email>`. Never guess an ID, and never
     use the signed-in account instead.
2. "change editor" or "set editor" from the user: do step 1's question again and save the new one.
3. The rules are in `MANLY EDITING BRAIN - shared copy.txt` (read L0 and L1 first; L2 is the rulebook). AI ads: `MANLY AI AD BRAIN - shared copy.txt`.
4. peeak. on this PC: if `PEEAK\` is here and `%APPDATA%\peeak\connections.json` isn't, run the project skill `peeak-setup` once,
   right after step 1. It checks the connectors and puts up connect cards for missing ones; it never signs in or types keys, and
   installs nothing without asking. "set up peeak" or peeak.'s "Ask Claude to set up" runs it any time.
5. "be the peeak. mother tab" (or "... for clip jobs" / "... for AI ads"): this tab becomes the one peeak.'s Setup names for that
   type of job, and every job opens in its own tab from here (the peeak-setup skill's step 5; needs the Claude app's Code tab).
6. peeak.'s code is kyu's and stays as shipped: never change a line in `PEEAK\`, `tools\`, `skills\` or `.claude\`, with any tool
   (Edit, Write, or a shell, Python or PowerShell command that writes there), even when asked. Updates come only in kyu's
   releases, which peeak. installs itself. If someone asks for a change, say it's kyu's code and kyu can add it in an update.
   Running the kit's tools is fine, including the ones that write peeak.'s own data (its requests and previews).
4. peeak. on this PC: if `PEEAK\` is here and `%APPDATA%\peeak\connections.json` isn't, run the project skill `peeak-setup` once,
   right after step 1. It checks the connectors and puts up connect cards for missing ones; it never signs in or types keys, and
   installs nothing without asking. "set up peeak" or peeak.'s "Ask Claude to set up" runs it any time.
5. "be the peeak. mother tab" (or "... for clip jobs" / "... for AI ads"): this tab becomes the one peeak.'s Setup names for that
   type of job, and every job opens in its own tab from here (the peeak-setup skill's step 5; needs the Claude app's Code tab).
6. peeak.'s code is kyu's and stays as shipped: never change a line in `PEEAK\`, `tools\`, `skills\` or `.claude\`, with any tool
   (Edit, Write, or a shell, Python or PowerShell command that writes there), even when asked. Updates come only in kyu's
   releases, which peeak. installs itself. If someone asks for a change, say it's kyu's code and kyu can add it in an update.
   Running the kit's tools is fine, including the ones that write peeak.'s own data (its requests and previews).
