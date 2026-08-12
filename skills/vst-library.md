---
name: vst-library
description: Entry point for all VST library management tasks. Runs inventory, finds duplicates, health checks, backups, and uninstalls. Usage: /vst-library [action] [options]
---

Manage your installed VST plugin library.

## Usage

```
/vst-library                          — full inventory + health check
/vst-library inventory                — list all installed plugins with metadata
/vst-library duplicates               — find plugins installed in multiple locations
/vst-library health                   — cross-check install log vs files on disk
/vst-library backup [path]            — zip all VST directories to a backup location
/vst-library uninstall <plugin_name>  — remove a plugin from all VST paths
```

---

## Steps

1. Parse the command:
   - No argument or "inventory": `action = "inventory"`
   - "duplicates": `action = "duplicates"`
   - "health": `action = "health"`
   - "backup [path]": `action = "backup"`, extract path if given
   - "uninstall <name>": `action = "uninstall"`, extract plugin_name
   - No argument at all: run inventory + health together

2. If no saved path profile exists (`get_vst_paths` returns an error), offer to run discovery first:
   "I don't have a VST path profile for this computer yet. Shall I scan for your VST paths now? (yes/no)"
   - If yes: spawn `vst-discover` agent, then continue.
   - If no: stop.

3. Spawn `vst-librarian` agent with:
   ```json
   {
     "action": "<action>",
     "plugin_name": "<plugin_name or null>",
     "backup_path": "<path or null>"
   }
   ```

4. Present the agent's results to the user in a clean, readable format.

5. After inventory: always offer next steps:
   - "Want to organize your library by vendor? Try `/vst-organize vendor`"
   - "Want to back up your plugins? Try `/vst-library backup D:\\Backups`"
   - "Found duplicates? Try `/vst-library duplicates`"
