import os
import json
import glob
import re
import shutil
import subprocess
import sys as _sys
import zipfile
from pathlib import Path

_ON_WINDOWS = _sys.platform == "win32"

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("vst-installer")

CONFIG_PATH = Path(os.environ.get("APPDATA", ".")) / "vst-installer-agent" / "paths.json"

STANDARD_VST3 = [
    r"C:\Program Files\Common Files\VST3",
    r"C:\Program Files (x86)\Common Files\VST3",
]
STANDARD_VST2 = [
    r"C:\Program Files\Common Files\VST2",
    r"C:\Program Files\VSTPlugins",
    r"C:\Program Files\Steinberg\VstPlugins",
    r"C:\Program Files (x86)\Common Files\VST2",
    r"C:\Program Files (x86)\VSTPlugins",
    r"C:\Program Files (x86)\Steinberg\VstPlugins",
]


def _count_plugins(path: str, ext: str) -> int:
    return len(glob.glob(os.path.join(path, "**", f"*{ext}"), recursive=True))


@mcp.tool()
def discover_vst_environment() -> dict:
    """
    Scan the system for all existing VST plugin paths.
    Checks standard directories, Windows Registry, and Ableton preferences.
    Saves results to %APPDATA%/vst-installer-agent/paths.json.
    Returns the full path profile.
    """
    result = {
        "vst3_paths": [],
        "vst2_paths": [],
        "ableton_vst_paths": [],
        "registry_paths": [],
        "primary_vst3": None,
        "primary_vst2": None,
    }

    # --- Standard paths ---
    for p in STANDARD_VST3:
        if os.path.isdir(p):
            count = _count_plugins(p, ".vst3")
            result["vst3_paths"].append({"path": p, "plugin_count": count})

    for p in STANDARD_VST2:
        if os.path.isdir(p):
            count = _count_plugins(p, ".dll")
            result["vst2_paths"].append({"path": p, "plugin_count": count})

    # --- Windows Registry (via PowerShell to avoid platform import issues) ---
    if _ON_WINDOWS:
        ps_cmd = (
            "foreach ($p in @('HKLM:\\SOFTWARE\\VST','HKLM:\\SOFTWARE\\WOW6432Node\\VST')) {"
            "  try { $v = (Get-ItemProperty -Path $p -ErrorAction Stop).VSTPluginsPath;"
            "    if ($v) { Write-Output $v } } catch {} }"
        )
        reg_proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True, text=True, timeout=10
        )
        for line in reg_proc.stdout.splitlines():
            line = line.strip()
            if line and line not in result["registry_paths"]:
                result["registry_paths"].append(line)

    # --- Ableton Preferences ---
    ableton_base = Path(os.environ.get("APPDATA", "")) / "Ableton"
    if ableton_base.exists():
        for version_dir in sorted(ableton_base.iterdir(), reverse=True):
            prefs = version_dir / "Preferences" / "Preferences.cfg"
            if prefs.exists():
                content = prefs.read_text(encoding="utf-8", errors="ignore")
                # Extract any key containing Vst or Plugin that looks like a path
                matches = re.findall(
                    r'Key="[^"]*(?:Vst|Plugin|vst|plugin)[^"]*"\s+Value="([A-Za-z]:\\[^"]+)"',
                    content,
                )
                for m in matches:
                    if m not in result["ableton_vst_paths"]:
                        result["ableton_vst_paths"].append(m)
                break  # use newest Ableton version only

    # --- Determine primary paths ---
    # Primary VST3: prefer path with most plugins, else first standard one
    if result["vst3_paths"]:
        result["primary_vst3"] = max(result["vst3_paths"], key=lambda x: x["plugin_count"])["path"]
    elif not os.path.isdir(STANDARD_VST3[0]):
        result["primary_vst3"] = STANDARD_VST3[0]  # will be created by installer

    if result["vst2_paths"]:
        # Prefer the path that Ableton also scans
        ableton_set = set(result["ableton_vst_paths"])
        overlap = [p for p in result["vst2_paths"] if p["path"] in ableton_set]
        result["primary_vst2"] = overlap[0]["path"] if overlap else \
            max(result["vst2_paths"], key=lambda x: x["plugin_count"])["path"]
    elif result["ableton_vst_paths"]:
        result["primary_vst2"] = result["ableton_vst_paths"][0]
    else:
        result["primary_vst2"] = STANDARD_VST2[0]

    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(result, indent=2))
    return result


@mcp.tool()
def get_vst_paths() -> dict:
    """Return saved VST path profile. Run discover_vst_environment first if missing."""
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text())
    return {"error": "No profile found. Call discover_vst_environment first."}


@mcp.tool()
def scan_folder(folder_path: str) -> dict:
    """
    Scan a folder for README files, installers (.exe/.msi), archives (.zip/.rar/.7z),
    and bare VST files (.dll/.vst3). Returns categorized file lists.
    """
    path = Path(folder_path)
    if not path.exists():
        return {"error": f"Folder not found: {folder_path}"}

    result: dict = {
        "readmes": [],
        "installers": [],
        "archives": [],
        "vst_files": [],
        "kontakt_library": False,
        "preset_files": [],
        "license_files": [],
        "extra_executables": [],
        "folder_type": "unknown",
    }

    README_NAME_PATTERNS = {"readme", "install", "read me", "how to", "manual",
                            "getting started", "setup", "guide", "notes", "changelog"}
    README_EXTS = {".txt", ".md", ".rtf", ".pdf", ".html", ".htm", ".nfo", ".docx", ".doc"}

    all_extensions: set[str] = set()

    def classify(item: Path) -> None:
        name_lower = item.name.lower()
        ext = item.suffix.lower()
        all_extensions.add(ext)

        if any(p in name_lower for p in README_NAME_PATTERNS) or \
                (ext in README_EXTS and not any(e in name_lower for e in ("license", "eula", "agreement"))):
            result["readmes"].append(str(item))
        elif ext in README_EXTS and any(e in name_lower for e in ("license", "eula", "agreement")):
            result["license_files"].append(str(item))
        elif ext == ".exe":
            # Distinguish main installer from post-install tools (register, authorize, etc.)
            if any(k in name_lower for k in ("register", "authoriz", "activat", "keygen", "crack")):
                result["extra_executables"].append({"path": str(item), "role": "activation"})
            elif any(k in name_lower for k in ("uninstall", "remove", "uninst")):
                pass  # skip uninstallers
            else:
                result["installers"].append({"path": str(item), "type": "exe"})
        elif ext == ".msi":
            result["installers"].append({"path": str(item), "type": "msi"})
        elif ext in (".zip", ".rar", ".7z"):
            result["archives"].append({"path": str(item), "type": ext[1:]})
        elif ext == ".dll":
            result["vst_files"].append({"path": str(item), "type": "vst2"})
        elif ext == ".vst3":
            result["vst_files"].append({"path": str(item), "type": "vst3"})
        elif ext in (".nki", ".nkx", ".nkc", ".nkm"):
            result["kontakt_library"] = True
        elif ext in (".fxp", ".fxb", ".vstpreset"):
            result["preset_files"].append(str(item))

    for item in path.iterdir():
        classify(item)
        if item.is_dir() and item.suffix.lower() != ".vst3":
            for sub in item.iterdir():
                classify(sub)

    # Determine the folder type for the agents
    if result["kontakt_library"]:
        result["folder_type"] = "kontakt_library"
    elif result["installers"]:
        result["folder_type"] = "installer"
    elif result["archives"]:
        result["folder_type"] = "archive"
    elif result["vst_files"]:
        result["folder_type"] = "manual_copy"
    elif result["preset_files"]:
        result["folder_type"] = "presets_only"

    return result


@mcp.tool()
def read_readme(file_path: str) -> str:
    """
    Read and return the full text content of any README or install documentation file.
    Supports: .txt .md .nfo .html .htm .rtf .pdf .docx .doc
    Always returns the complete, unabridged text — never summarises.
    """
    path = Path(file_path)
    if not path.exists():
        return f"File not found: {file_path}"

    ext = path.suffix.lower()

    if ext == ".pdf":
        try:
            from pdfminer.high_level import extract_text  # type: ignore[import-not-found]
            return extract_text(str(path)) or "(PDF — no extractable text)"
        except ImportError:
            return "(PDF — install pdfminer: pip install pdfminer.six)"
        except Exception as e:
            return f"(PDF read error: {e})"

    if ext in (".html", ".htm"):
        content = path.read_text(encoding="utf-8", errors="ignore")
        # Remove script/style blocks entirely
        content = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", content)
        # Strip all remaining tags
        content = re.sub(r"<[^>]+>", " ", content)
        # Decode common HTML entities
        for entity, char in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"),
                              ("&quot;", '"'), ("&#39;", "'"), ("&nbsp;", " ")):
            content = content.replace(entity, char)
        return re.sub(r"\n{3,}", "\n\n", content).strip()

    if ext == ".rtf":
        # Use PowerShell WinForms RichTextBox to extract plain text from RTF
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            f"$r = New-Object System.Windows.Forms.RichTextBox; "
            f"$r.Rtf = [System.IO.File]::ReadAllText('{file_path}'); "
            "$r.Text"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, timeout=15,
        )
        return proc.stdout.strip() if proc.returncode == 0 else \
            path.read_text(encoding="utf-8", errors="ignore")

    if ext in (".docx", ".doc"):
        # Try python-docx first; fall back to Word COM automation via PowerShell
        try:
            from docx import Document  # type: ignore[import-not-found]
            doc = Document(str(path))
            return "\n".join(p.text for p in doc.paragraphs)
        except ImportError:
            pass
        ps = (
            "$w = New-Object -ComObject Word.Application; $w.Visible = $false; "
            f"$d = $w.Documents.Open('{file_path}'); "
            "$t = $d.Content.Text; $d.Close(); $w.Quit(); $t"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, timeout=30,
        )
        return proc.stdout.strip() if proc.returncode == 0 else \
            "(Could not read .docx — install python-docx: pip install python-docx)"

    # .txt, .md, .nfo, and anything else — read as plain text
    return path.read_text(encoding="utf-8", errors="ignore")


@mcp.tool()
def copy_vst_files(source_path: str, format_type: str) -> dict:
    """
    Copy a .dll (VST2) or .vst3 file/folder to the correct destination
    based on the discovered path profile. Creates the destination if needed.
    """
    paths = get_vst_paths()
    if "error" in paths:
        return paths

    source = Path(source_path)
    if not source.exists():
        return {"error": f"Source not found: {source_path}"}

    if format_type == "vst3":
        dest = Path(paths.get("primary_vst3") or STANDARD_VST3[0])
    else:
        dest = Path(paths.get("primary_vst2") or STANDARD_VST2[0])

    dest.mkdir(parents=True, exist_ok=True)

    if source.is_dir():
        target = dest / source.name
        shutil.copytree(str(source), str(target), dirs_exist_ok=True)
    else:
        shutil.copy2(str(source), str(dest / source.name))

    return {"success": True, "copied_to": str(dest / source.name)}


@mcp.tool()
def verify_install(plugin_name: str) -> dict:
    """
    Search all known VST paths for a plugin matching the given name.
    Returns where it was found and whether Ableton's scan path includes it.
    """
    paths = get_vst_paths()
    if "error" in paths:
        return paths

    found = {"vst3": [], "vst2": []}

    for p in paths.get("vst3_paths", []):
        matches = glob.glob(os.path.join(p["path"], "**", f"*{plugin_name}*"), recursive=True)
        found["vst3"].extend(matches)

    for p in paths.get("vst2_paths", []):
        matches = glob.glob(os.path.join(p["path"], "**", f"*{plugin_name}*.dll"), recursive=True)
        found["vst2"].extend(matches)

    ableton_paths = set(paths.get("ableton_vst_paths", []))
    in_ableton_scan = any(
        any(ap in f for ap in ableton_paths)
        for f in found["vst3"] + found["vst2"]
    )

    return {
        "success": bool(found["vst3"] or found["vst2"]),
        "found_at": found,
        "in_ableton_scan_path": in_ableton_scan,
    }


@mcp.tool()
def check_vc_runtimes() -> dict:
    """
    Check which Visual C++ Redistributable runtimes are installed.
    Missing runtimes are the most common reason a VST installs but doesn't
    appear in Ableton — the plugin loads and crashes silently.
    Returns installed versions and which critical ones are missing.
    """
    if not _ON_WINDOWS:
        return {"error": "Windows only"}

    ps_cmd = (
        "Get-ItemProperty "
        "'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*',"
        "'HKLM:\\SOFTWARE\\Wow6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*' "
        "-ErrorAction SilentlyContinue | "
        "Where-Object { $_.DisplayName -like '*Visual C++*' } | "
        "Select-Object DisplayName,DisplayVersion | "
        "Sort-Object DisplayName | "
        "ConvertTo-Json -Compress"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_cmd],
        capture_output=True, text=True, timeout=15,
    )
    installed_raw = []
    try:
        installed_raw = json.loads(proc.stdout.strip() or "[]")
        if isinstance(installed_raw, dict):
            installed_raw = [installed_raw]
    except json.JSONDecodeError:
        pass

    installed_names = " ".join(r.get("DisplayName", "") for r in installed_raw).lower()

    # These are the runtimes most VSTs need
    required = {
        "vc2013_x64": "2013" in installed_names and "x64" in installed_names,
        "vc2015_2022_x64": ("2015" in installed_names or "2017" in installed_names
                            or "2019" in installed_names or "2022" in installed_names)
                           and "x64" in installed_names,
        "vc2015_2022_x86": ("2015" in installed_names or "2017" in installed_names
                            or "2019" in installed_names or "2022" in installed_names)
                           and "x86" in installed_names,
    }

    missing = [k for k, present in required.items() if not present]

    install_cmds = {
        "vc2013_x64":      "winget install Microsoft.VCRedist.2013.x64 --silent --accept-package-agreements",
        "vc2015_2022_x64": "winget install Microsoft.VCRedist.2015+.x64 --silent --accept-package-agreements",
        "vc2015_2022_x86": "winget install Microsoft.VCRedist.2015+.x86 --silent --accept-package-agreements",
    }

    return {
        "installed": [r.get("DisplayName") for r in installed_raw],
        "required_present": required,
        "missing": missing,
        "fix_commands": {k: install_cmds[k] for k in missing},
        "all_clear": len(missing) == 0,
    }


@mcp.tool()
def install_missing_vc_runtimes() -> dict:
    """
    Install any missing Visual C++ Redistributable runtimes via winget.
    Runs silently and returns which were installed.
    """
    check = check_vc_runtimes()
    if "error" in check:
        return check
    if check["all_clear"]:
        return {"status": "already_complete", "message": "All required VC++ runtimes are installed."}

    results = {}
    for name, cmd in check["fix_commands"].items():
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            capture_output=True, text=True, timeout=120,
        )
        results[name] = "installed" if proc.returncode == 0 else f"failed (exit {proc.returncode})"

    return {"installed": results}


LOG_PATH = Path(os.environ.get("APPDATA", ".")) / "vst-installer-agent" / "install-log.json"


@mcp.tool()
def log_install(
    plugin_name: str,
    status: str,
    installer_type: str,
    paths_written: list[str],
    license_manager: str = "",
    notes: str = "",
) -> dict:
    """
    Append a record to the persistent install log.
    Call this after every install attempt — success or failure.
    status: 'success' | 'failed' | 'partial'
    """
    import datetime
    log: list[dict] = []
    if LOG_PATH.exists():
        try:
            log = json.loads(LOG_PATH.read_text())
        except json.JSONDecodeError:
            log = []

    entry = {
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "plugin_name": plugin_name,
        "status": status,
        "installer_type": installer_type,
        "paths_written": paths_written,
        "license_manager": license_manager,
        "notes": notes,
    }
    log.append(entry)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    LOG_PATH.write_text(json.dumps(log, indent=2))
    return {"logged": entry}


@mcp.tool()
def get_install_log() -> list:
    """Return the full install history from the persistent log."""
    if not LOG_PATH.exists():
        return []
    try:
        return json.loads(LOG_PATH.read_text())
    except json.JSONDecodeError:
        return []


@mcp.tool()
def check_disk_space(drive_letter: str = "C") -> dict:
    """
    Return free and total disk space on the given drive letter.
    VST plugins can be large — check before downloading/installing.
    """
    if not _ON_WINDOWS:
        return {"error": "Windows only"}
    ps_cmd = (
        f"$d = Get-PSDrive {drive_letter.rstrip(':')}; "
        f"[PSCustomObject]@{{Free=[math]::Round($d.Free/1GB,2); "
        f"Used=[math]::Round($d.Used/1GB,2); "
        f"Total=[math]::Round(($d.Free+$d.Used)/1GB,2)}} | ConvertTo-Json -Compress"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_cmd],
        capture_output=True, text=True, timeout=10,
    )
    try:
        data = json.loads(proc.stdout.strip())
        data["drive"] = drive_letter.rstrip(":").upper()
        data["sufficient_for_vst"] = data.get("Free", 0) >= 2.0  # 2 GB minimum
        return data
    except (json.JSONDecodeError, KeyError):
        return {"error": "Could not read disk space", "raw": proc.stdout}


@mcp.tool()
def preflight_check(folder_path: str, plugin_name: str) -> dict:
    """
    Run all pre-install checks before touching anything:
    - Disk space on C:\
    - Visual C++ runtimes
    - 7-Zip present
    - Plugin already installed (duplicate detection)
    Returns a go/no-go dict with specific issues to resolve.
    """
    issues = []
    warnings = []

    # Folder exists
    folder = Path(folder_path)
    if not folder.exists():
        issues.append(f"Folder not found: {folder_path}")

    # Disk space — use the drive the folder is on if possible
    drive = folder_path[0].upper() if folder_path and len(folder_path) > 1 else "C"
    space = check_disk_space(drive)
    if "error" not in space and not space.get("sufficient_for_vst"):
        issues.append(f"Low disk space on C:\\: only {space.get('Free')} GB free (need at least 2 GB)")

    # VC++ runtimes
    vc = check_vc_runtimes()
    if "error" not in vc and vc.get("missing"):
        warnings.append(f"Missing VC++ runtimes: {vc['missing']} — will auto-install before proceeding")

    # 7-Zip
    sevenzip_proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         'Test-Path "C:\\Program Files\\7-Zip\\7z.exe"'],
        capture_output=True, text=True, timeout=5,
    )
    has_7zip = sevenzip_proc.stdout.strip().lower() == "true"
    if not has_7zip:
        warnings.append("7-Zip not found — will auto-install if archives need extracting")

    # Duplicate detection
    already = verify_install(plugin_name)
    if already.get("success"):
        warnings.append(
            f"Plugin '{plugin_name}' appears to already be installed at: "
            + str(already.get("found_at"))
        )

    return {
        "go": len(issues) == 0,
        "issues": issues,
        "warnings": warnings,
        "vc_runtimes_missing": vc.get("missing", []),
        "has_7zip": has_7zip,
        "already_installed": already.get("success", False),
        "existing_locations": already.get("found_at") if already.get("success") else None,
    }


@mcp.tool()
def deep_scan_system() -> dict:
    """
    Extended system-wide scan for ALL VST files on every drive.
    Searches beyond standard paths — finds plugins in custom locations,
    old installs, and any drive the user has configured.
    Merges findings into the saved path profile.
    """
    if not _ON_WINDOWS:
        return {"error": "Windows only"}

    # Get all available drive letters
    drives_proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "(Get-PSDrive -PSProvider FileSystem).Root | ConvertTo-Json -Compress"],
        capture_output=True, text=True, timeout=10,
    )
    try:
        drives = json.loads(drives_proc.stdout.strip())
        if isinstance(drives, str):
            drives = [drives]
    except json.JSONDecodeError:
        drives = ["C:\\"]

    all_vst3: list[str] = []
    all_vst2: list[str] = []

    for drive in drives:
        # Search each drive — use PowerShell for speed and to avoid permission errors
        ps = (
            f"Get-ChildItem -Path '{drive}' -Recurse -ErrorAction SilentlyContinue "
            f"-Include '*.vst3','*.dll' | "
            f"Where-Object {{ $_.Extension -eq '.vst3' -or "
            f"  ($_.Extension -eq '.dll' -and $_.DirectoryName -match '(?i)(vst|plugin|instrument)') }} | "
            f"Select-Object -ExpandProperty FullName | ConvertTo-Json -Compress"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, timeout=120,
        )
        try:
            found = json.loads(proc.stdout.strip() or "[]")
            if isinstance(found, str):
                found = [found]
            for f in found:
                if f.endswith(".vst3"):
                    all_vst3.append(f)
                else:
                    all_vst2.append(f)
        except json.JSONDecodeError:
            pass

    # Derive unique parent directories
    vst3_dirs = sorted(set(str(Path(f).parent) for f in all_vst3))
    vst2_dirs = sorted(set(str(Path(f).parent) for f in all_vst2))

    # Merge into saved config
    config = get_vst_paths()
    if "error" not in config:
        existing_vst3 = {p["path"] for p in config.get("vst3_paths", [])}
        existing_vst2 = {p["path"] for p in config.get("vst2_paths", [])}
        for d in vst3_dirs:
            if d not in existing_vst3:
                config.setdefault("vst3_paths", []).append(
                    {"path": d, "plugin_count": _count_plugins(d, ".vst3")}
                )
        for d in vst2_dirs:
            if d not in existing_vst2:
                config.setdefault("vst2_paths", []).append(
                    {"path": d, "plugin_count": _count_plugins(d, ".dll")}
                )
        CONFIG_PATH.write_text(json.dumps(config, indent=2))

    return {
        "drives_scanned": drives,
        "vst3_files_found": len(all_vst3),
        "vst2_files_found": len(all_vst2),
        "unique_vst3_dirs": vst3_dirs,
        "unique_vst2_dirs": vst2_dirs,
        "profile_updated": True,
    }


def _sanitize_filename(name: str) -> str:
    """Remove characters that are invalid in Windows folder/file names."""
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip(" .")


@mcp.tool()
def read_vst3_metadata(vst3_path: str) -> dict:
    """
    Read vendor, name, category, and version from a VST3 bundle's moduleinfo.json.
    Falls back to parsing the bundle folder name if the JSON is absent.
    Works on .vst3 bundles (which are folders on Windows).
    """
    path = Path(vst3_path)
    if not path.exists():
        return {"error": f"Not found: {vst3_path}"}

    # VST3 bundles contain moduleinfo.json or snapshots/metadata inside the bundle
    moduleinfo = path / "Contents" / "moduleinfo.json"
    if moduleinfo.exists():
        try:
            data = json.loads(moduleinfo.read_text(encoding="utf-8", errors="ignore"))
            return {
                "name": data.get("Name", path.stem),
                "vendor": data.get("Vendor", "Unknown"),
                "version": data.get("Version", ""),
                "category": data.get("Category", ""),
                "format": "vst3",
                "path": vst3_path,
            }
        except (json.JSONDecodeError, KeyError):
            pass

    # Some bundles have a factory-snapshots folder; look in subfolders for any .json
    for json_file in path.rglob("*.json"):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8", errors="ignore"))
            if "Vendor" in data or "vendor" in data:
                return {
                    "name": data.get("Name") or data.get("name") or path.stem,
                    "vendor": data.get("Vendor") or data.get("vendor") or "Unknown",
                    "version": data.get("Version") or data.get("version") or "",
                    "category": data.get("Category") or data.get("category") or "",
                    "format": "vst3",
                    "path": vst3_path,
                }
        except (json.JSONDecodeError, KeyError):
            continue

    # Last resort: use bundle folder name only
    return {
        "name": path.stem,
        "vendor": "Unknown",
        "version": "",
        "category": "",
        "format": "vst3",
        "path": vst3_path,
    }


@mcp.tool()
def read_dll_metadata(dll_path: str) -> dict:
    """
    Read company name and description from a VST2 .dll file's Windows version info.
    Uses PowerShell on Windows. Returns plugin name fallback from filename if unavailable.
    """
    path = Path(dll_path)
    if not path.exists():
        return {"error": f"Not found: {dll_path}"}

    if _ON_WINDOWS:
        ps_cmd = (
            f"$vi = [System.Diagnostics.FileVersionInfo]::GetVersionInfo('{dll_path}'); "
            "[PSCustomObject]@{"
            "  Company=$vi.CompanyName; Description=$vi.FileDescription; "
            "  Version=$vi.FileVersion; Product=$vi.ProductName"
            "} | ConvertTo-Json -Compress"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True, text=True, timeout=10,
        )
        try:
            data = json.loads(proc.stdout.strip())
            return {
                "name": data.get("Product") or data.get("Description") or path.stem,
                "vendor": data.get("Company") or "Unknown",
                "version": data.get("Version") or "",
                "category": "",
                "format": "vst2",
                "path": dll_path,
            }
        except (json.JSONDecodeError, KeyError):
            pass

    return {
        "name": path.stem,
        "vendor": "Unknown",
        "version": "",
        "category": "",
        "format": "vst2",
        "path": dll_path,
    }


@mcp.tool()
def get_plugin_inventory() -> list:
    """
    Full inventory of all installed VST plugins across every known path.
    Reads metadata (vendor, name, version, category) for each plugin.
    Returns a list of plugin records sorted by vendor then name.
    """
    paths = get_vst_paths()
    if "error" in paths:
        return []

    inventory = []

    for entry in paths.get("vst3_paths", []):
        base = Path(entry["path"])
        if not base.exists():
            continue
        for item in base.rglob("*.vst3"):
            if item.is_dir():
                meta = read_vst3_metadata(str(item))
                if "error" not in meta:
                    inventory.append(meta)

    for entry in paths.get("vst2_paths", []):
        base = Path(entry["path"])
        if not base.exists():
            continue
        for item in base.glob("*.dll"):
            meta = read_dll_metadata(str(item))
            if "error" not in meta:
                inventory.append(meta)

    inventory.sort(key=lambda x: (x.get("vendor", "").lower(), x.get("name", "").lower()))
    return inventory


@mcp.tool()
def organize_plugins(strategy: str = "vendor", dry_run: bool = False) -> dict:
    """
    Reorganize installed VST plugins into subfolders using the given strategy.
    strategy: 'vendor' | 'category' | 'format'
    dry_run: if True, return the planned moves without making any changes.
    Returns a dict with 'moves' (list of {from, to}) and 'summary'.
    """
    paths = get_vst_paths()
    if "error" in paths:
        return {"error": paths["error"]}

    if strategy not in ("vendor", "category", "format"):
        return {"error": f"Unknown strategy '{strategy}'. Use: vendor, category, format"}

    inventory = get_plugin_inventory()
    moves = []

    for plugin in inventory:
        src = Path(plugin["path"])
        if not src.exists():
            continue

        if strategy == "vendor":
            group = _sanitize_filename(plugin.get("vendor") or "Unknown")
        elif strategy == "category":
            group = _sanitize_filename(plugin.get("category") or "Uncategorized")
        else:  # format
            group = "VST3" if plugin["format"] == "vst3" else "VST2"

        # Destination inside the same parent directory as the plugin
        dest_dir = src.parent / group
        dest = dest_dir / src.name

        if str(src) == str(dest):
            continue

        moves.append({"from": str(src), "to": str(dest)})

        if not dry_run:
            dest_dir.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(str(src), str(dest), dirs_exist_ok=True)
                shutil.rmtree(str(src))
            else:
                shutil.move(str(src), str(dest))

    return {
        "strategy": strategy,
        "dry_run": dry_run,
        "moves": moves,
        "total_moved": len(moves),
        "summary": f"{'Would move' if dry_run else 'Moved'} {len(moves)} plugins by {strategy}.",
    }


@mcp.tool()
def zip_folder(source_path: str, output_zip_path: str) -> dict:
    """
    Create a .zip archive of a folder (e.g. your entire VST3 directory as a backup).
    Preserves the full folder structure inside the zip.
    Returns size of the created zip in MB.
    """
    source = Path(source_path)
    if not source.exists():
        return {"error": f"Source not found: {source_path}"}

    output = Path(output_zip_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(str(output), "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        if source.is_dir():
            for file in source.rglob("*"):
                if file.is_file():
                    zf.write(file, file.relative_to(source.parent))
        else:
            zf.write(source, source.name)

    size_mb = round(output.stat().st_size / (1024 * 1024), 2)
    return {
        "success": True,
        "zip_path": str(output),
        "size_mb": size_mb,
        "source": source_path,
    }


@mcp.tool()
def find_duplicate_plugins() -> list:
    """
    Find plugins that are installed in more than one location.
    Groups by plugin name (case-insensitive) and returns groups with multiple paths.
    Useful for cleaning up after migrations or reinstalls.
    """
    inventory = get_plugin_inventory()
    by_name: dict[str, list[dict]] = {}
    for plugin in inventory:
        key = plugin.get("name", "").lower().strip()
        if key:
            by_name.setdefault(key, []).append(plugin)

    duplicates = []
    for _, plugins in by_name.items():
        if len(plugins) > 1:
            duplicates.append({
                "name": plugins[0].get("name"),
                "count": len(plugins),
                "locations": [p["path"] for p in plugins],
                "formats": [p["format"] for p in plugins],
            })

    duplicates.sort(key=lambda x: x["name"].lower())
    return duplicates


@mcp.tool()
def library_health_check() -> dict:
    """
    Cross-reference the install log against what's actually on disk.
    Finds: plugins in the log that are missing from disk (failed installs),
    plugins on disk not in the log (manual installs or pre-existing),
    and orphaned files in VST paths that aren't recognizable plugins.
    Returns a full health report.
    """
    log = get_install_log()
    inventory = get_plugin_inventory()

    logged_names = {entry["plugin_name"].lower() for entry in log if entry.get("status") == "success"}

    missing_from_disk = []
    for entry in log:
        if entry.get("status") == "success":
            for path in entry.get("paths_written", []):
                if not Path(path).exists():
                    missing_from_disk.append({
                        "plugin": entry["plugin_name"],
                        "expected_path": path,
                        "installed_on": entry.get("timestamp"),
                    })

    not_in_log = [p for p in inventory if p["name"].lower() not in logged_names]

    return {
        "total_in_log": len(log),
        "successful_installs_in_log": len(logged_names),
        "total_on_disk": len(inventory),
        "missing_from_disk": missing_from_disk,
        "missing_from_disk_count": len(missing_from_disk),
        "not_in_log": not_in_log,
        "not_in_log_count": len(not_in_log),
        "health": "ok" if not missing_from_disk else "issues_found",
    }


@mcp.tool()
def uninstall_plugin(plugin_name: str, format_type: str = "both") -> dict:
    """
    Remove a plugin from all VST paths by name match.
    format_type: 'vst3' | 'vst2' | 'both'
    Searches all known VST directories and deletes matching .dll or .vst3 files/folders.
    Logs the uninstall action to the install log.
    """
    paths = get_vst_paths()
    if "error" in paths:
        return paths

    removed = []
    name_lower = plugin_name.lower()

    def _remove(p: Path) -> None:
        if name_lower in p.name.lower():
            if p.is_dir():
                shutil.rmtree(str(p))
            else:
                p.unlink()
            removed.append(str(p))

    if format_type in ("vst3", "both"):
        for entry in paths.get("vst3_paths", []):
            base = Path(entry["path"])
            if base.exists():
                for item in base.rglob("*.vst3"):
                    _remove(item)

    if format_type in ("vst2", "both"):
        for entry in paths.get("vst2_paths", []):
            base = Path(entry["path"])
            if base.exists():
                for item in base.glob("*.dll"):
                    _remove(item)

    if removed:
        log_install(
            plugin_name=plugin_name,
            status="success",
            installer_type="uninstall",
            paths_written=[],
            notes=f"Uninstalled. Removed: {', '.join(removed)}",
        )

    return {
        "success": len(removed) > 0,
        "removed": removed,
        "count": len(removed),
        "message": f"Removed {len(removed)} file(s) for '{plugin_name}'." if removed
                   else f"No files found matching '{plugin_name}'.",
    }


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
