"""
vst-readme agent — reads all documentation in a plugin folder.
Cheap/fast model is fine — this is doc reading and structured extraction.
Only needs vst-installer MCP tools (no screen control).
"""

from pathlib import Path
from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset, StdioServerParameters

from ..models import readme_model

_INSTRUCTION = (Path(__file__).parent.parent.parent / "agents" / "vst-readme.md").read_text()
_MCP_SERVER = Path(__file__).parent.parent.parent / "mcp-server" / "server.py"


def create_readme_agent() -> LlmAgent:
    return LlmAgent(
        name="vst-readme",
        model=readme_model(),
        instruction=_INSTRUCTION,
        description=(
            "Reads every documentation file in a VST plugin folder and returns a "
            "structured install plan. Supports .txt, .md, .pdf, .docx, .html, .rtf, .nfo. "
            "Detects installer type, license manager, required runtimes, and special "
            "copy steps. Always returns the complete unabridged text of all docs."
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
