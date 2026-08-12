"""
vst-discover agent — scans the system for existing VST paths.
Uses a cheap/fast model since this is mostly filesystem + registry reading.
Only needs the vst-installer MCP tools (no screen control needed).
"""

from pathlib import Path
from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset, StdioServerParameters

from ..models import discover_model

_INSTRUCTION = (Path(__file__).parent.parent.parent / "agents" / "vst-discover.md").read_text()

_MCP_SERVER = Path(__file__).parent.parent.parent / "mcp-server" / "server.py"


def create_discover_agent() -> LlmAgent:
    return LlmAgent(
        name="vst-discover",
        model=discover_model(),
        instruction=_INSTRUCTION,
        description=(
            "Scans this Windows computer for all existing VST plugin directories. "
            "Checks standard paths, Windows Registry, and Ableton Live preferences. "
            "Saves results to a path profile for other agents to use. "
            "Call this at the start of any install session if no profile exists."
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
