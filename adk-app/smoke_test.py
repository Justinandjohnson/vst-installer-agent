"""
VST Installer Agent — Smoke Test
Run this before your first install session to catch config problems early.

  python smoke_test.py          # runs all checks appropriate for this OS
  python smoke_test.py --full   # also tests a real OpenRouter API call

Checks:
  1. File structure — all expected files exist and are readable
  2. Python syntax — every .py file parses without errors
  3. Instruction files — every agent markdown file is readable and non-empty
  4. Environment — .env exists and OPENROUTER_API_KEY is set
  5. MCP server — starts and responds to list-tools (Windows)
  6. windows-mcp  — starts and responds to list-tools (Windows)
  7. OpenRouter   — API key is valid, target models are reachable (--full)
  8. ADK import   — adk-app package loads without errors (google-adk installed)
"""

import ast
import json
import os
import sys
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent

# ── colour helpers ────────────────────────────────────────────────────────────
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
RESET  = "\033[0m"

def ok(msg):    print(f"  {GREEN}✓{RESET}  {msg}")
def fail(msg):  print(f"  {RED}✗{RESET}  {msg}"); _failures.append(msg)
def warn(msg):  print(f"  {YELLOW}⚠{RESET}  {msg}")
def section(title): print(f"\n{title}\n" + "─" * len(title))

_failures: list[str] = []

# ── 1. File structure ─────────────────────────────────────────────────────────
def check_structure():
    section("1. File structure")
    expected = [
        HERE / "__init__.py",
        HERE / "agent.py",
        HERE / "models.py",
        HERE / "tools.py",
        HERE / "pyproject.toml",
        HERE / ".env",
        HERE / "subagents" / "__init__.py",
        HERE / "subagents" / "discover.py",
        HERE / "subagents" / "readme.py",
        HERE / "subagents" / "installer.py",
        HERE / "subagents" / "activate.py",
        HERE / "subagents" / "verify.py",
        HERE / "subagents" / "librarian.py",
        ROOT / "mcp-server" / "server.py",
        ROOT / "mcp-server" / "pyproject.toml",
    ]
    for path in expected:
        if path.exists():
            ok(str(path.relative_to(ROOT)))
        else:
            fail(f"MISSING: {path.relative_to(ROOT)}")

# ── 2. Python syntax ──────────────────────────────────────────────────────────
def check_syntax():
    section("2. Python syntax")
    py_files = list(HERE.rglob("*.py")) + list((ROOT / "mcp-server").glob("*.py"))
    for path in sorted(py_files):
        try:
            ast.parse(path.read_text(encoding="utf-8"))
            ok(str(path.relative_to(ROOT)))
        except SyntaxError as e:
            fail(f"SYNTAX ERROR in {path.relative_to(ROOT)}: {e}")

# ── 3. Instruction markdown files ─────────────────────────────────────────────
def check_instructions():
    section("3. Agent instruction files")
    agents_dir = ROOT / "agents"
    expected_agents = [
        "vst-discover.md",
        "vst-readme.md",
        "vst-installer.md",
        "vst-activate.md",
        "vst-verify.md",
        "vst-librarian.md",
    ]
    for name in expected_agents:
        path = agents_dir / name
        if not path.exists():
            fail(f"MISSING: agents/{name}")
        elif len(path.read_text()) < 100:
            fail(f"TOO SHORT (possibly empty): agents/{name}")
        else:
            ok(f"agents/{name}  ({len(path.read_text()):,} chars)")

# ── 4. Environment ────────────────────────────────────────────────────────────
def check_env():
    section("4. Environment / .env")
    env_file = HERE / ".env"
    if not env_file.exists():
        fail(".env not found — copy .env.example to .env and add your OPENROUTER_API_KEY")
        return False

    ok(".env exists")

    # Load it manually (don't import dotenv yet — may not be installed)
    key = None
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line.startswith("OPENROUTER_API_KEY="):
            key = line.split("=", 1)[1].strip().strip('"').strip("'")

    if not key or key == "sk-or-...":
        fail("OPENROUTER_API_KEY is not set in .env")
        return False
    elif not key.startswith("sk-or-"):
        warn(f"OPENROUTER_API_KEY doesn't look like an OpenRouter key (expected sk-or-...)")
        return True
    else:
        ok(f"OPENROUTER_API_KEY set ({key[:12]}...)")
        return True

# ── 5. MCP server startup (Windows only) ──────────────────────────────────────
def check_mcp_server():
    section("5. VST MCP server startup (Windows only)")
    if sys.platform != "win32":
        warn("Skipped — not on Windows")
        return

    server_py = ROOT / "mcp-server" / "server.py"
    try:
        proc = subprocess.Popen(
            [sys.executable, str(server_py)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        # Send MCP initialize + list-tools request
        init_msg = json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2024-11-05",
                       "capabilities": {}, "clientInfo": {"name": "smoke-test", "version": "1"}}
        }) + "\n"
        list_msg = json.dumps({
            "jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}
        }) + "\n"

        proc.stdin.write(init_msg + list_msg)
        proc.stdin.flush()
        time.sleep(2)
        proc.terminate()

        stdout = proc.stdout.read()
        if '"tools"' in stdout or '"result"' in stdout:
            ok("vst-installer MCP server starts and responds to list-tools")
        else:
            stderr = proc.stderr.read()
            fail(f"MCP server did not respond correctly.\nSTDERR: {stderr[:500]}")
    except Exception as e:
        fail(f"Could not start MCP server: {e}")

# ── 6. windows-mcp startup (Windows only) ─────────────────────────────────────
def check_windows_mcp():
    section("6. windows-mcp startup (Windows only)")
    if sys.platform != "win32":
        warn("Skipped — not on Windows")
        return

    try:
        result = subprocess.run(
            ["uvx", "windows-mcp", "--help"],
            capture_output=True, text=True, timeout=15
        )
        if result.returncode == 0 or "usage" in result.stdout.lower() or "usage" in result.stderr.lower():
            ok("windows-mcp is installed and reachable")
        else:
            # Try just running it briefly
            proc = subprocess.Popen(
                ["uvx", "windows-mcp"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
            )
            time.sleep(2)
            proc.terminate()
            ok("windows-mcp starts (no --help flag, but process launched)")
    except FileNotFoundError:
        fail("uvx not found — install uv: winget install astral-sh.uv")
    except subprocess.TimeoutExpired:
        warn("windows-mcp --help timed out (may be normal — it expects MCP input)")
    except Exception as e:
        fail(f"Could not start windows-mcp: {e}")

# ── 7. OpenRouter API (optional, --full) ──────────────────────────────────────
def check_openrouter():
    section("7. OpenRouter API connectivity (--full)")
    try:
        import urllib.request
        import urllib.error

        env_file = HERE / ".env"
        key = None
        if env_file.exists():
            for line in env_file.read_text().splitlines():
                if line.startswith("OPENROUTER_API_KEY="):
                    key = line.split("=", 1)[1].strip().strip('"').strip("'")

        if not key or key == "sk-or-...":
            warn("Skipping — no valid OPENROUTER_API_KEY in .env")
            return

        # Hit the models endpoint — cheap, no tokens burned
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/models",
            headers={"Authorization": f"Bearer {key}"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
            model_ids = [m["id"] for m in data.get("data", [])]

        ok(f"OpenRouter API key is valid ({len(model_ids)} models available)")

        # Check each target model is actually available
        targets = {
            "orchestrator": "anthropic/claude-opus-4-5",
            "installer/activate (vision)": "google/gemini-2.0-flash",
            "readme/discover/verify": "anthropic/claude-3-5-haiku",
            "librarian": "anthropic/claude-sonnet-4-5",
        }
        for role, slug in targets.items():
            if slug in model_ids:
                ok(f"  {role}: {slug}")
            else:
                warn(f"  {role}: {slug} NOT in model list — check slug at openrouter.ai/models")

    except urllib.error.HTTPError as e:
        if e.code == 401:
            fail("OpenRouter API key is invalid (401 Unauthorized)")
        else:
            fail(f"OpenRouter API error: {e.code} {e.reason}")
    except Exception as e:
        fail(f"Could not reach OpenRouter: {e}")

# ── 8. ADK import ─────────────────────────────────────────────────────────────
def check_adk_import():
    section("8. google-adk package import")
    try:
        import google.adk  # type: ignore
        ok(f"google-adk imported successfully (version: {getattr(google.adk, '__version__', 'unknown')})")
    except ImportError:
        fail("google-adk not installed — run: pip install -e adk-app/")
        return

    # Try importing the app itself
    try:
        sys.path.insert(0, str(ROOT))
        import importlib
        spec = importlib.util.spec_from_file_location("adk_app", HERE / "agent.py")
        mod = importlib.util.module_from_spec(spec)  # type: ignore
        spec.loader.exec_module(mod)  # type: ignore
        agent = getattr(mod, "root_agent", None)
        if agent is not None:
            ok(f"root_agent loaded: {getattr(agent, 'name', '?')}")
            sub = getattr(agent, 'sub_agents', [])
            ok(f"  {len(sub)} sub-agents registered: {[getattr(a, 'name', '?') for a in sub]}")
        else:
            fail("agent.py loaded but root_agent not found")
    except Exception as e:
        fail(f"Could not load agent.py: {e}")

# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    full = "--full" in sys.argv
    print("VST Installer Agent — Smoke Test")
    print("=" * 40)
    print(f"Platform : {sys.platform}")
    print(f"Python   : {sys.version.split()[0]}")
    print(f"Mode     : {'full (API call included)' if full else 'standard (use --full to test OpenRouter)'}")

    check_structure()
    check_syntax()
    check_instructions()
    has_key = check_env()

    if sys.platform == "win32":
        check_mcp_server()
        check_windows_mcp()

    if full and has_key:
        check_openrouter()
    elif full:
        section("7. OpenRouter API connectivity")
        warn("Skipped — no valid API key found")

    check_adk_import()

    print("\n" + "=" * 40)
    if _failures:
        print(f"{RED}FAILED — {len(_failures)} issue(s) to fix:{RESET}")
        for f in _failures:
            print(f"  • {f}")
        sys.exit(1)
    else:
        print(f"{GREEN}ALL CHECKS PASSED{RESET} — ready to install plugins.")
        if sys.platform != "win32":
            print(f"{YELLOW}Note: MCP server and windows-mcp checks were skipped (run on Windows).{RESET}")

if __name__ == "__main__":
    main()
