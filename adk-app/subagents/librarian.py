"""
vst-librarian agent — manages the installed plugin library over time.
Uses a balanced model for metadata analysis and organizing decisions.
Only needs vst-installer MCP tools (library management is file-based, no UI).
"""

from pathlib import Path
from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset, StdioServerParameters

from ..models import librarian_model

_INSTRUCTION = (Path(__file__).parent.parent.parent / "agents" / "vst-librarian.md").read_text()
_MCP_SERVER = Path(__file__).parent.parent.parent / "mcp-server" / "server.py"


def create_librarian_agent() -> LlmAgent:
    return LlmAgent(
        name="vst-librarian",
        model=librarian_model(),
        instruction=_INSTRUCTION,
        description=(
            "Manages the installed VST plugin library. Can: list all plugins with "
            "metadata (vendor, version, category), organize them into subfolders by "
            "vendor/category/format, find duplicates installed in multiple locations, "
            "run health checks against the install log, create zip backups of VST "
            "directories, and uninstall plugins by name. Always shows a dry-run "
            "preview before making any changes."
        ),
        tools=[
            MCPToolset(
                connection_params=StdioServerParameters(
                    command="python",
                    args=[str(_MCP_SERVER)],
                )
            )
        ],
    )
