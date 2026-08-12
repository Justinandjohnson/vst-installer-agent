# VST Installer Agent — Google ADK Setup

This is the Google ADK version of the VST installer. It runs the same agent logic
as the Claude Code version but routes each agent through OpenRouter, so you can
pick the best model per task (vision model for screen control, cheap model for
doc reading, smart model for orchestration).

The original Claude Code files (`agents/`, `skills/`, `mcp-server/`) are unchanged
and still work. This ADK app is purely additive.

---

## Prerequisites (Windows only)

1. **Python 3.11+**
   ```
   winget install Python.Python.3.11
   ```

2. **uv** (fast Python package manager)
   ```
   winget install astral-sh.uv
   ```

3. **windows-mcp** (screen control MCP server)
   ```
   uvx windows-mcp
   ```
   Run this once to confirm it works before using the agent.

4. **7-Zip** (for archive extraction)
   ```
   winget install 7zip.7zip
   ```

---

## Install the ADK app

From the `vst-installer-agent/` root:

```powershell
# Install the MCP server dependencies
cd mcp-server
pip install -e .
cd ..

# Install the ADK app
cd adk-app
pip install -e .
```

---

## Configure your API key

The `.env` file in `adk-app/` already contains the OpenRouter API key.

### (Optional) Change which model each agent uses

Add any of these to `adk-app/.env` to override defaults:

```env
ORCHESTRATOR_MODEL=openrouter/anthropic/claude-opus-4-5
INSTALLER_MODEL=openrouter/google/gemini-2.0-flash      # vision — reads screen
ACTIVATE_MODEL=openrouter/google/gemini-2.0-flash       # vision — license UIs
README_MODEL=openrouter/anthropic/claude-3-5-haiku      # cheap + fast
DISCOVER_MODEL=openrouter/anthropic/claude-3-5-haiku
VERIFY_MODEL=openrouter/anthropic/claude-3-5-haiku
LIBRARIAN_MODEL=openrouter/anthropic/claude-sonnet-4-5
```

All OpenRouter model slugs: https://openrouter.ai/models

---

## Run (MUST be as Administrator)

Right-click your terminal → **Run as Administrator**, then:

```powershell
cd vst-installer-agent

# Terminal chat
adk run adk-app

# Browser UI (recommended)
adk web
# Open http://localhost:8000 in your browser
```

> **Why Administrator?** VST plugins install to `C:\Program Files\`, which
> requires admin rights. Running as Administrator means UAC prompts won't
> interrupt the install process.

---

## Example prompts

```
install C:\Downloads\Serum2

install C:\Downloads\Omnisphere license_key=XXXX-XXXX-XXXX-XXXX

install native_access plugin_name="Kontakt 8"

install ilok plugin_name="Soundtoys Bundle" activation_code=XXXX-XXXX

install spitfire plugin_name="LABS Soft Piano"

batch install C:\Downloads\NewPlugins

show my plugin inventory

organize plugins by vendor

backup my vst library to D:\Backups

find duplicate plugins

health check

uninstall Serum
```

---

## How it works

```
You
 └─▶ vst-orchestrator  (claude-opus — coordinates the full workflow)
       ├─▶ vst-discover   (claude-haiku — scans registry + Ableton prefs)
       ├─▶ vst-readme     (claude-haiku — reads plugin documentation)
       ├─▶ vst-installer  (gemini-flash — controls screen, runs installers)
       ├─▶ vst-activate   (gemini-flash — handles iLok, Native Access, etc.)
       ├─▶ vst-verify     (claude-haiku — confirms files landed on disk)
       └─▶ vst-librarian  (claude-sonnet — manages library over time)
```

Each agent uses the model best suited to its task. Gemini Flash handles
everything that requires reading screenshots. Claude Haiku handles fast
cheap tasks. Claude Opus coordinates the whole flow.

All models are called via OpenRouter — one API key, any model.

---

## Troubleshooting

**"OPENROUTER_API_KEY is not set"**
→ Make sure `.env` exists in `adk-app/` with your key.

**"Access denied" errors during install**
→ Relaunch your terminal as Administrator.

**windows-mcp not found**
→ Run `uvx windows-mcp` to install it, then try again.

**Model not available**
→ Check https://openrouter.ai/models for current slugs and update `.env`.
