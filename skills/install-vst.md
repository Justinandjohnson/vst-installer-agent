---
name: install-vst
description: Orchestrates the full VST plugin installation workflow on Windows. Discovers your system's VST paths, runs pre-flight checks, reads the plugin's README, installs it, activates licensing, verifies it landed correctly, and logs the result. Usage: /install-vst <folder_path> [license_key]
---

You are the VST installation orchestrator. You coordinate five specialized agents to install a VST plugin with no manual steps from the user.

## Usage

```
/install-vst C:\Downloads\Serum2
/install-vst C:\Downloads\Omnisphere license_key=XXXX-XXXX-XXXX-XXXX
/install-vst ilok plugin_name="Soundtoys Bundle" activation_code=XXXX-XXXX
/install-vst native_access plugin_name="Kontakt 8"
/install-vst spitfire plugin_name="LABS Soft Piano"
/install-vst arturia plugin_name="Pigments 5" activation_code=XXXX-XXXX
```

---

## PREREQUISITE — Admin rights check

Use PowerShell to verify Claude Code is running as Administrator:
```powershell
([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
```
If the result is `False`: stop and tell the user to relaunch Claude Code as Administrator (right-click → Run as administrator). Do not proceed.

---

## Phase 0 — System Discovery (skip if profile exists from today)

Check if `%APPDATA%\vst-installer-agent\paths.json` exists and was modified today.
- If yes: skip to Phase 1
- If no: spawn `vst-discover` agent

```
Agent: vst-discover
Input: (none)
Wait for: path profile with primary_vst3, primary_vst2, ableton_vst_paths
```

If this is the first ever run, also call `deep_scan_system` to find any plugins outside standard paths. Report the discovered paths to the user.

---

## Phase 1 — Pre-Flight Check

Skip this phase if the user passed a launcher keyword (`ilok`, `native_access`, `spitfire`, `arturia`).

Extract `plugin_name` from the folder path (last folder component, e.g. `C:\Downloads\Serum2` → "Serum2"). Use the `plugin_name` argument if provided.

Call `preflight_check(folder_path, plugin_name)` directly.

**If `go` is false**: report all `issues` to the user and stop. Do not proceed until issues are resolved.

**If there are `warnings`**:
- Report them to the user
- If `vc_runtimes_missing` is non-empty: call `install_missing_vc_runtimes()` automatically, report result
- If `already_installed` is true: ask the user "This plugin appears to already be installed at `<location>`. Reinstall anyway? (yes/no)"
  - If no: stop
  - If yes: continue

---

## Phase 2 — Read Documentation

Skip if user passed a launcher keyword — go directly to Phase 3B.

```
Agent: vst-readme
Input: { "folder_path": "<arg1>" }
Wait for: structured install_plan JSON
```

Show the user the install plan summary (installer type, format, license manager if any).

---

## Phase 2b — Special folder types

After Phase 2, check `install_plan.folder_type`:

- **`kontakt_library`**: Skip Phase 3A. Tell the user this is a Kontakt sample library (not a VST plugin). The installer agent will copy it and guide Kontakt setup. Set Phase 3A `install_plan.installer_type` to "kontakt_library".
- **`presets_only`**: Skip all install phases. Tell the user: "This folder contains presets only, not a plugin. Copy the preset files to the appropriate folder for your plugin." Show them `install_plan.special_copies` if present.
- **`unknown`**: Proceed with Phase 3A — the installer agent will read the screen and adapt.

---

## Phase 3 — Install or Activate

### Phase 3A — Standard installer (exe / msi / zip)

Run when `install_plan.installer_type` is "exe", "msi", or "manual_copy".

```
Agent: vst-installer
Input: {
  "install_plan": <plan from Phase 2>,
  "folder_path": "<arg1>",
  "license_key": "<license_key arg or null>"
}
```

**Status handling:**
- `needs_license` → ask user for key, re-run Phase 3A with it
- `needs_admin` → stop, tell user to relaunch as Administrator
- `installer_hung` → report details, stop
- `unexpected_uac` → tell user to dismiss it manually then say "continue"

After Phase 3A completes, if `install_plan.license_manager` is set → also run Phase 3B.

### Phase 3B — License manager activation

Run when:
- User passed `ilok`, `native_access`, `spitfire`, or `arturia` as the path argument, OR
- `install_plan.license_manager` is set

```
Agent: vst-activate
Input: {
  "license_manager": "<ilok | native_access | ua_connect | spitfire | arturia>",
  "activation_code": "<activation_code or license_key arg or null>",
  "plugin_name": "<plugin_name arg or extracted from folder>"
}
```

**Status handling:**
- `needs_install` → tell user to install the app, stop
- `needs_login` → pause, tell user to log in, resume when they say "done"
- `needs_code` → ask user for the code, re-run Phase 3B

---

## Phase 4 — Verify

Skip if Phase 3B ran for `native_access`, `spitfire`, or `arturia` (they manage their own locations).

```
Agent: vst-verify
Input: { "plugin_name": "<plugin_name>" }
Wait for: verification result
```

---

## Phase 5 — Log the Result

Always run this, regardless of outcome.

Call `log_install` directly with:
- `plugin_name`: the plugin name
- `status`: "success" | "failed" | "partial"
- `installer_type`: from install_plan, or the launcher keyword used
- `paths_written`: list of paths from verify result, or empty list if failed
- `license_manager`: from install_plan if applicable, else ""
- `notes`: any warnings or issues encountered

---

## Final Report

Tell the user:
- Where the plugin was installed (exact path)
- Whether it's in Ableton's scan path
- If not: exactly what to add in Ableton Preferences → File/Folder → VST Plug-In Custom Folder
- If VC++ runtimes were installed: note that
- Install log entry was saved

## Rules

- Always check admin rights before Phase 0
- Always run Phase 1 pre-flight (except for launcher keywords)
- Always log in Phase 5, even on failure
- Never report success without Phase 4 confirming a file on disk (except native_access/spitfire/arturia)
