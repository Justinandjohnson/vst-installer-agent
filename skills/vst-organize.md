---
name: vst-organize
description: Organize your installed VST plugins into subfolders by vendor, category, or format — then optionally zip the result as a backup. Usage: /vst-organize [vendor|category|format] [backup]
---

Reorganize your VST library into a clean folder structure, then optionally zip it.

## Usage

```
/vst-organize                    — organize by vendor (default), then offer backup
/vst-organize vendor             — group into subfolders by plugin vendor name
/vst-organize category           — group by plugin category (Synth, Effect, etc.)
/vst-organize format             — group into VST3/ and VST2/ subfolders
/vst-organize vendor backup      — organize by vendor, then zip everything
/vst-organize vendor backup D:\Backups  — organize, then zip to specific path
```

---

## Steps

1. Parse the command:
   - Extract strategy: "vendor" (default) | "category" | "format"
   - Check if "backup" keyword is present
   - Extract backup path if provided (defaults to Desktop if not)

2. Check for saved path profile. If missing, ask to run discovery first.

3. Spawn `vst-librarian` agent with:
   ```json
   {
     "action": "organize",
     "strategy": "<strategy>",
     "dry_run": true
   }
   ```

4. Present the plan to the user (the agent will show all planned moves).

5. Wait for user confirmation: "yes" or "no".
   - If no: stop.
   - If yes: re-spawn `vst-librarian` with `dry_run: false` to execute.

6. If "backup" was requested:
   - Determine backup destination (argument or ask user)
   - Spawn `vst-librarian` with `action: "backup"` and `backup_path`

7. Final report:
   - How many plugins were reorganized
   - New folder structure overview
   - Backup zip location and size (if backup was done)
   - Reminder: "Rescan your plugins in Ableton (Preferences → File/Folder → Rescan) to see the new structure."

---

## Notes

- Organization happens inside each VST path (VST3 plugins are grouped inside the VST3 folder, etc.)
- Ableton doesn't care about subfolder structure — it scans recursively, so plugins will still be found.
- VST3 bundles (.vst3 folders) are moved as complete units, never split.
- If vendor metadata is missing, the plugin is grouped under "Unknown".
