"""
vst-installer agent — executes the full plugin installation on Windows.
Uses a VISION model (Gemini Flash) because it reads installer wizard UIs
via Screenshot + Snapshot after every single action.
Gets BOTH MCP servers: vst-installer tools + windows-mcp for screen control.
"""

from pathlib import Path
from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset, StdioServerParameters

from ..models import installer_model

_INSTRUCTION = (Path(__file__).parent.parent.parent / "agents" / "vst-installer.md").read_text()
_MCP_SERVER = Path(__file__).parent.parent.parent / "mcp-server" / "server.py"


def create_installer_agent() -> LlmAgent:
    return LlmAgent(
        name="vst-installer",
        model=installer_model(),  # Gemini Flash — strong vision for screenshot reading
        instruction=_INSTRUCTION,
        description=(
            "Executes VST plugin installation on Windows. Follows README instructions "
            "literally. Handles .exe/.msi wizards, .zip/.rar/.7z archives, manual "
            "file copies, and Kontakt sample libraries. Uses Screenshot + Snapshot "
            "after every action to read installer UI and respond correctly. "
            "Never clicks Skip, Trial, Cancel, Buy, or Upgrade."
        ),
        tools=[
            # vst-installer MCP: copy_vst_files, verify_install, preflight_check, etc.
            MCPToolset(
                connection_params=StdioServerParameters(
                    command="python",
                    args=[str(_MCP_SERVER)],
                )
            ),
            # windows-mcp: Screenshot, Click, Type, PowerShell, FileSystem, etc.
            MCPToolset(
                connection_params=StdioServerParameters(
                    command="uvx",
                    args=["windows-mcp"],
                )
            ),
        ],
    )
