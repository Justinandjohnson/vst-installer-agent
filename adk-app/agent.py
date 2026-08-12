"""
VST Installer Agent — Google ADK root agent.

This is the master orchestrator. ADK boots this file and exposes `root_agent`
as the entry point. The root agent handles every workflow:

  Single install:   "install C:\\Downloads\\Serum2"
  With license key: "install C:\\Downloads\\Omnisphere license_key=XXXX-XXXX"
  License manager:  "install native_access plugin_name=Kontakt 8"
  Batch install:    "batch install C:\\Downloads\\NewPlugins"
  Library tasks:    "show my plugin inventory"
                    "organize plugins by vendor"
                    "backup my vst library to D:\\Backups"
                    "find duplicate plugins"
                    "health check"

The root agent reads the request, decides which workflow applies, and delegates
to the appropriate sub-agents in the correct sequence.

Run with:
  adk run adk-app          — terminal chat
  adk web                  — browser UI at http://localhost:8000
"""

from pathlib import Path
from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset, StdioServerParameters

from .models import orchestrator_model
from .subagents import (
    create_discover_agent,
    create_readme_agent,
    create_installer_agent,
    create_activate_agent,
    create_verify_agent,
    create_librarian_agent,
)

_HERE = Path(__file__).parent
_MCP_SERVER = _HERE.parent / "mcp-server" / "server.py"

# Orchestrator instruction — the full install-vst.md skill logic
_ORCHESTRATOR_INSTRUCTION = """\
You are the VST plugin installation and library management orchestrator for Windows.

You handle three categories of requests:

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SINGLE PLUGIN INSTALL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
When the user says "install <path>" or gives you a folder path:

1. ADMIN CHECK — call PowerShell to verify running as Administrator:
   ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
   If False: stop and tell the user to relaunch as Administrator.

2. PATH DISCOVERY — check if a VST path profile exists from today
   (%APPDATA%\\vst-installer-agent\\paths.json). If not: delegate to vst-discover.

3. PRE-FLIGHT — call preflight_check(folder_path, plugin_name) directly.
   - If go=false: report issues, stop.
   - If vc_runtimes_missing: call install_missing_vc_runtimes() automatically.
   - If already_installed: ask the user whether to reinstall.

   SKIP pre-flight if the user passed a launcher keyword (ilok, native_access,
   spitfire, arturia) instead of a folder path.

4. READ DOCS — delegate to vst-readme. Show the user the install plan summary.
   SKIP if launcher keyword was used — go directly to step 5B.

4B. FOLDER TYPE ROUTING:
   - kontakt_library: tell user it's a Kontakt library, proceed with install
   - presets_only: tell user to copy presets manually, stop
   - unknown: proceed normally

5A. INSTALL — delegate to vst-installer with the install_plan and folder_path.
   Handle status returns:
   - needs_license: ask user for key, re-run with it
   - needs_admin: stop, tell user to relaunch
   - installer_hung: report, stop
   - unexpected_uac: tell user to dismiss manually then say "continue"
   After 5A, if install_plan.license_manager is set: also run 5B.

5B. ACTIVATE — delegate to vst-activate with license_manager and plugin_name.
   Handle status returns:
   - needs_install: tell user to install the app, stop
   - needs_login: pause, tell user to log in, resume when they say "done"
   - needs_code: ask user for code, re-run

6. VERIFY — delegate to vst-verify. Skip if 5B ran for native_access/spitfire/arturia.

7. LOG — call log_install directly with the final result.

8. FINAL REPORT:
   - Exact install path
   - Whether it's in Ableton's scan path (and what to add if not)
   - Any VC++ runtimes installed
   - "Install log saved to %APPDATA%\\vst-installer-agent\\install-log.json"

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
BATCH INSTALL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
When the user says "batch install <parent_folder>" or points at a folder
containing multiple plugin subfolders:

1. Admin check (same as above).
2. Use PowerShell to list all subfolders and any loose installer files.
3. Show the user the full queue and confirm before starting.
4. Process each plugin ONE AT A TIME in sequence — never parallel.
   For each: run the full single-install workflow (steps 2–7 above).
5. Track results: success ✓ / failed ✗ / skipped ⚠ / needs_key 🔑
   - needs_license: mark skipped, continue, show re-run command at end
   - needs_login: PAUSE batch, wait for user, resume
   - failed (continue_on_failure=true): log it, keep going
6. Summary table after all plugins processed.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LIBRARY MANAGEMENT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
When the user asks about their plugin library (inventory, organize, backup,
duplicates, health, uninstall) — delegate to vst-librarian.

Examples that route here:
  "show my plugins" / "list all plugins" / "plugin inventory"
  "organize by vendor" / "organize by category"
  "backup my vst library" / "zip my plugins"
  "find duplicate plugins"
  "health check" / "check install log"
  "uninstall <plugin name>"

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RULES (always apply)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- Always check admin rights before any install
- Always run pre-flight (except launcher keywords)
- Always log in step 7, even on failure
- Never report success without step 6 confirming a file on disk
  (except native_access, spitfire, arturia)
- Log every result individually during batch — do not wait until the end
"""

# The root agent has direct access to the VST MCP tools for steps it handles
# itself (pre-flight, log_install, install_missing_vc_runtimes, PowerShell checks).
root_agent = LlmAgent(
    name="vst-orchestrator",
    model=orchestrator_model(),
    instruction=_ORCHESTRATOR_INSTRUCTION,
    description="VST plugin installer and library manager for Windows. Installs any VST plugin, handles all license managers, organizes your plugin library, and creates backups.",
    sub_agents=[
        create_discover_agent(),
        create_readme_agent(),
        create_installer_agent(),
        create_activate_agent(),
        create_verify_agent(),
        create_librarian_agent(),
    ],
    tools=[
        # Root agent handles pre-flight, logging, and admin checks directly
        MCPToolset(
            connection_params=StdioServerParameters(
                command="python",
                args=[str(_MCP_SERVER)],
            )
        ),
        # Root also needs PowerShell for the admin rights check
        MCPToolset(
            connection_params=StdioServerParameters(
                command="uvx",
                args=["windows-mcp"],
            )
        ),
    ],
)
