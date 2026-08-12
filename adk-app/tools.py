"""
MCP toolset factories for the VST installer agents.

Two MCP servers are used:
  1. vst-installer  — custom VST tools (discover, scan, copy, verify, log, etc.)
  2. windows-mcp    — OS control (Screenshot, Click, Type, PowerShell, FileSystem, etc.)

Each agent gets both toolsets so it can do whatever the task requires.
MCP connections are stdio — ADK spawns the server process automatically.
"""

from pathlib import Path
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset, StdioServerParameters

# Resolve paths relative to this file
_HERE = Path(__file__).parent
_MCP_SERVER = _HERE.parent / "mcp-server" / "server.py"


def vst_mcp_toolset() -> MCPToolset:
    """
    Connect to the custom vst-installer MCP server.
    Tools: discover_vst_environment, get_vst_paths, scan_folder, read_readme,
           copy_vst_files, verify_install, check_vc_runtimes,
           install_missing_vc_runtimes, log_install, get_install_log,
           check_disk_space, preflight_check, deep_scan_system,
           read_vst3_metadata, read_dll_metadata, get_plugin_inventory,
           organize_plugins, zip_folder, find_duplicate_plugins,
           library_health_check, uninstall_plugin
    """
    return MCPToolset(
        connection_params=StdioServerParameters(
            command="python",
            args=[str(_MCP_SERVER)],
        )
    )


def windows_mcp_toolset() -> MCPToolset:
    """
    Connect to Windows-MCP (CursorTouch) for full OS/screen control.
    Tools: Screenshot, Snapshot, App, Click, Type, Scroll, Move, Shortcut,
           MultiSelect, MultiEdit, PowerShell, Process, Registry,
           FileSystem, Scrape, Clipboard, Notification
    Installed via: uvx windows-mcp
    """
    return MCPToolset(
        connection_params=StdioServerParameters(
            command="uvx",
            args=["windows-mcp"],
        )
    )


def all_toolsets() -> list[MCPToolset]:
    """Both MCP servers — given to agents that need full access."""
    return [vst_mcp_toolset(), windows_mcp_toolset()]
