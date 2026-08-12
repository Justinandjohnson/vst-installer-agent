# VST Installer Agent — Windows Setup

## What you need on your Windows machine

### Step 1 — Install Claude Code for Windows
Download and install from: https://claude.ai/download
Sign in with your Anthropic account.

### Step 2 — Install Windows-MCP (gives agents screen control)
Open PowerShell as Administrator and run:
```powershell
pip install uv
uvx windows-mcp
```
Then in Claude Code: Settings → Extensions → add `windows-mcp`

Or install directly via the Claude Desktop Extensions directory.

### Step 3 — Install Python 3.11+
Download from https://python.org if not already installed.
Check: `python --version`

### Step 4 — Copy this project to your Windows machine
Copy the entire `vst-installer-agent/` folder to your Windows machine.
Suggested location: `C:\Users\YourName\vst-installer-agent\`

### Step 5 — Install the MCP server
```powershell
cd C:\Users\YourName\vst-installer-agent\mcp-server
pip install uv
uv pip install mcp
```

### Step 6 — Add the MCP server to Claude Code
In Claude Code on Windows: Settings → Developer → Edit Config
Add to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "vst-installer": {
      "command": "python",
      "args": ["C:\\Users\\YourName\\vst-installer-agent\\mcp-server\\server.py"]
    },
    "windows-mcp": {
      "command": "uvx",
      "args": ["windows-mcp"]
    }
  }
}
```

Restart Claude Code after saving.

### Step 7 — Install the agents and skill
Copy these files to your Claude Code config folder (`%APPDATA%\Claude\` or where Claude Code stores config):

- `agents/vst-discover.md` → `.claude/agents/vst-discover.md`
- `agents/vst-readme.md` → `.claude/agents/vst-readme.md`
- `agents/vst-installer.md` → `.claude/agents/vst-installer.md`
- `agents/vst-verify.md` → `.claude/agents/vst-verify.md`
- `skills/install-vst.md` → `.claude/skills/install-vst.md`

### Step 8 — Install 7-Zip (required for .rar and .7z archives)
```powershell
winget install --id 7zip.7zip -e
```
(The agent can also install this automatically if it finds it missing.)

### Step 9 — First run (system discovery)
**Always launch Claude Code as Administrator when installing VSTs:**
Right-click the Claude Code icon → "Run as administrator"

Then type:
```
/install-vst C:\path\to\any\vst\folder
```
The discover agent runs first, maps your system, and saves the path profile.
After that, every install uses your actual paths automatically.

---

## Why "Run as Administrator"?

VST installers write files to `C:\Program Files\` and registry keys — both require admin rights. Windows uses the "UAC secure desktop" to show elevation prompts, which is a completely separate screen that computer use tools cannot see or click. Running Claude Code as Administrator means all child processes inherit admin rights and these prompts never appear.

---

## Usage

```
/install-vst C:\Downloads\Serum2
/install-vst C:\Downloads\Omnisphere license_key=XXXX-XXXX-XXXX-XXXX
```

## Re-run discovery
If you install a new DAW or change your VST folder structure:
```
Ask Claude: "Re-discover my VST paths"
```
This clears and rebuilds the path profile.

## Supported installer types
- `.exe` — wizard-based installer (NSIS, Inno Setup, InstallShield)
- `.msi` — Windows Installer package
- `.zip` / `.rar` / `.7z` — archives with manual .dll or .vst3 copy

## What the agents know about your setup
- **DAW**: Ableton Live (reads your Preferences.cfg for configured scan paths)
- **Format priority**: VST3 first, then VST2 64-bit
- **License keys**: handled automatically; pauses and asks only if it fails
- **Paths**: discovered from your actual system on first run
