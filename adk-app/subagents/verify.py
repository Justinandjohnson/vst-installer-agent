"""
vst-verify agent — confirms a plugin actually landed on disk after install.
Cheap/fast model is fine — this is just file existence checking.
Only needs vst-installer MCP tools (no screen control needed).
"""

from pathlib import Path
from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset, StdioServerParameters

from ..models import verify_model

_INSTRUCTION = (Path(__file__).parent.parent.parent / "agents" / "vst-verify.md").read_text()
_MCP_SERVER = Path(__file__).parent.parent.parent / "mcp-server" / "server.py"


def create_verify_agent() -> LlmAgent:
    return LlmAgent(
        name="vst-verify",
        model=verify_model(),
        instruction=_INSTRUCTION,
        description=(
            "Verifies a VST plugin was successfully installed by searching all known "
            "VST paths for the plugin file. Reports exact locations found and whether "
            "they are within Ableton Live's scan path. Returns success/warning/failed "
            "with actionable next steps if the plugin is not found."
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
