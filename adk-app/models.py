"""
Model configuration for each VST installer agent.
Each agent gets the model best suited to its task:
  - Orchestrator: best reasoning, coordinates everything
  - Installer/Activate: vision model, reads screenshots
  - Readme/Discover/Verify: fast cheap model, simple tasks
  - Librarian: balanced model for metadata analysis
"""

import os
from dotenv import load_dotenv
from google.adk.models.lite_llm import LiteLlm

load_dotenv()

OPENROUTER_BASE = "https://openrouter.ai/api/v1"
_key = os.environ.get("OPENROUTER_API_KEY", "")

if not _key:
    raise EnvironmentError(
        "OPENROUTER_API_KEY is not set. Copy .env.example to .env and add your key."
    )


def _model(env_var: str, default: str) -> LiteLlm:
    slug = os.environ.get(env_var, default)
    return LiteLlm(
        model=slug,
        api_key=_key,
        api_base=OPENROUTER_BASE,
    )


# Per-agent model assignments — change any via env vars in .env

def orchestrator_model() -> LiteLlm:
    """Master coordinator. Needs the best reasoning for multi-step workflow decisions."""
    return _model("ORCHESTRATOR_MODEL", "openrouter/anthropic/claude-opus-4-5")


def discover_model() -> LiteLlm:
    """Scans registry, filesystem, Ableton prefs. Fast and cheap is fine."""
    return _model("DISCOVER_MODEL", "openrouter/anthropic/claude-3-5-haiku")


def readme_model() -> LiteLlm:
    """Reads and parses documentation files. Cheap + fast."""
    return _model("README_MODEL", "openrouter/anthropic/claude-3-5-haiku")


def installer_model() -> LiteLlm:
    """Controls the screen. Reads installer wizard UIs via screenshots.
    Gemini Flash has excellent vision and is fast for real-time screen reading."""
    return _model("INSTALLER_MODEL", "openrouter/google/gemini-2.0-flash")


def activate_model() -> LiteLlm:
    """Navigates license manager UIs (iLok, Native Access, etc.) via screenshots."""
    return _model("ACTIVATE_MODEL", "openrouter/google/gemini-2.0-flash")


def verify_model() -> LiteLlm:
    """Checks files exist on disk. Simple task — fast cheap model."""
    return _model("VERIFY_MODEL", "openrouter/anthropic/claude-3-5-haiku")


def librarian_model() -> LiteLlm:
    """Reads plugin metadata, organizes library, finds duplicates. Needs
    moderate reasoning for metadata analysis and organizing decisions."""
    return _model("LIBRARIAN_MODEL", "openrouter/anthropic/claude-sonnet-4-5")
