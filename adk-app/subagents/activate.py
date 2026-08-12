"""
vst-activate agent — handles license manager activation.
Uses a VISION model because it navigates iLok, Native Access, Spitfire,
and Arturia UIs by reading screenshots.
Gets both MCP servers for screen control + VST path lookups.
"""

from pathlib import Path
from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset, StdioServerParameters

from ..models import activate_model

_INSTRUCTION = (Path(__file__).parent.parent.parent / "agents" / "vst-activate.md").read_text()
_MCP_SERVER = Path(__file__).parent.parent.parent / "mcp-server" / "server.py"


def create_activate_agent() -> LlmAgent:
    return LlmAgent(
        name="vst-activate",
        model=activate_model(),  # Gemini Flash — vision for license manager UIs
        instruction=_INSTRUCTION,
        description=(
            "Activates VST plugin licenses through external license managers. "
            "Supports: iLok License Manager (PACE), Native Access (Native Instruments), "
            "UA Connect (Universal Audio), Spitfire Audio App, and Arturia Software Center. "
            "Finds each app dynamically via PowerShell search — never assumes install path. "
            "Pauses and asks for credentials or activation codes when needed."
        ),
        tools=[
            MCPToolset(
                connection_params=StdioServerParameters(
                    command="python",
                    args=[str(_MCP_SERVER)],
                )
            ),
            MCPToolset(
                connection_params=StdioServerParameters(
                    command="uvx",
                    args=["windows-mcp"],
                )
            ),
        ],
    )
