"""Discovery, version parsing, and update probing for third-party OSINT CLI tools."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .config import (
    BUNDLE_ROOT,
    GITHUB_PHONEINFOGA_LATEST_URL,
    HOLEHE_TOOL_DIR,
    PHONEINFOGA_TOOL_DIR,
    PYPI_HOLEHE_JSON_URL,
    PYPI_SHERLOCK_JSON_URL,
    SHERLOCK_TOOL_DIR,
)
from .models import InputType, ToolAvailability, ToolId, ToolInfo

_WIN_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_VERSION_NUM_RE = re.compile(r"(\d+(?:\.\d+)+)")


def parse_version_tuple(raw: str) -> tuple[int, ...]:
    """Extract numeric version tuple e.g. 'Sherlock v0.16.2' -> (0, 16, 2)."""
    match = _VERSION_NUM_RE.search(raw or "")
    if not match:
        return ()
    return tuple(int(part) for part in match.group(1).split("."))


def extract_version_string(raw: str) -> str:
    """Return normalized version digits (e.g. '0.16.2') or raw fallback."""
    match = _VERSION_NUM_RE.search(raw or "")
    return match.group(1) if match else (raw or "").strip()


def compare_versions(installed: str, latest: str) -> str:
    """Return 'up_to_date', 'update_available', or 'unknown'."""
    inst_t = parse_version_tuple(installed)
    lat_t = parse_version_tuple(latest)
    if not inst_t or not lat_t:
        return "unknown"
    # Pad shorter tuple with zeros for fair comparison (e.g. 1.61 vs 1.61.0)
    max_len = max(len(inst_t), len(lat_t))
    inst_p = inst_t + (0,) * (max_len - len(inst_t))
    lat_p = lat_t + (0,) * (max_len - len(lat_t))
    return "update_available" if lat_p > inst_p else "up_to_date"


def get_portable_tool_dir(tool_id: ToolId) -> Path:
    if tool_id == ToolId.SHERLOCK:
        return SHERLOCK_TOOL_DIR
    if tool_id == ToolId.HOLEHE:
        return HOLEHE_TOOL_DIR
    return PHONEINFOGA_TOOL_DIR


def get_portable_executable(tool_id: ToolId) -> Path | None:
    """Return expected executable inside OSINT SOUL's portable tools directory if present."""
    if tool_id == ToolId.SHERLOCK:
        candidates = [
            SHERLOCK_TOOL_DIR / "venv" / "Scripts" / "sherlock.exe",
            SHERLOCK_TOOL_DIR / "venv" / "bin" / "sherlock",
            SHERLOCK_TOOL_DIR / "sherlock.exe",
        ]
    elif tool_id == ToolId.HOLEHE:
        candidates = [
            HOLEHE_TOOL_DIR / "venv" / "Scripts" / "holehe.exe",
            HOLEHE_TOOL_DIR / "venv" / "bin" / "holehe",
            HOLEHE_TOOL_DIR / "holehe.exe",
        ]
    else:
        candidates = [
            PHONEINFOGA_TOOL_DIR / "phoneinfoga.exe",
            PHONEINFOGA_TOOL_DIR / "phoneinfoga",
        ]
    for path in candidates:
        if path.is_file():
            return path.resolve()
    return None


def _candidate_dirs() -> list[Path]:
    """Common binary locations on Windows/macOS/Linux."""
    home = Path.home()
    dirs = [
        PHONEINFOGA_TOOL_DIR,
        SHERLOCK_TOOL_DIR / "venv" / "Scripts",
        HOLEHE_TOOL_DIR / "venv" / "Scripts",
        BUNDLE_ROOT / "bin",
        BUNDLE_ROOT / "tools",
        home / ".local" / "bin",
        Path(sys.executable).resolve().parent,
        Path(sys.executable).resolve().parent / "Scripts",
    ]
    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            dirs.append(Path(local_app) / "Programs")
            dirs.append(Path(local_app) / "Microsoft" / "WinGet" / "Links")
        user_profile = os.environ.get("USERPROFILE")
        if user_profile:
            dirs.append(Path(user_profile) / "scoop" / "shims")
            dirs.append(Path(user_profile) / "go" / "bin")
        dirs.append(Path("C:/ProgramData/chocolatey/bin"))
        dirs.append(Path("C:/tools"))

    seen: set[str] = set()
    unique: list[Path] = []
    for d in dirs:
        key = str(d).lower()
        if key not in seen:
            seen.add(key)
            unique.append(d)
    return unique


def find_executable(binary_name: str, custom_path: str = "", tool_id: ToolId | None = None) -> tuple[str, str]:
    """Resolve an executable and classify source_type ('portable', 'custom', 'system', or '')."""
    # 1. Explicit custom path configured by user/installer
    if custom_path and custom_path.strip():
        candidate = Path(custom_path.strip().strip('"'))
        if candidate.is_file():
            resolved = candidate.resolve()
            if tool_id is not None:
                p_dir = get_portable_tool_dir(tool_id).resolve()
                try:
                    resolved.relative_to(p_dir)
                    return str(resolved), "portable"
                except ValueError:
                    pass
            return str(resolved), "custom"
        return "", ""

    # 2. Portable OSINT-SOUL/tools/<tool>/ first
    if tool_id is not None:
        portable = get_portable_executable(tool_id)
        if portable is not None:
            return str(portable), "portable"

    # 3. Standard PATH lookup
    found = shutil.which(binary_name)
    if found:
        return str(Path(found).resolve()), "system"

    # 4. Known directories (e.g. ~/.local/bin from pipx even in bundled exe)
    names = [f"{binary_name}.exe", binary_name] if sys.platform == "win32" else [binary_name]
    for directory in _candidate_dirs():
        if not directory.is_dir():
            continue
        for name in names:
            path = directory / name
            if path.is_file():
                return str(path.resolve()), "system"
    return "", ""


def _probe_version(exe_path: str, args: list[str], timeout: int = 8) -> tuple[bool, str]:
    """Run a lightweight version/help probe without spawning a console window."""
    try:
        kwargs: dict[str, Any] = {
            "capture_output": True,
            "text": True,
            "timeout": timeout,
            "encoding": "utf-8",
            "errors": "replace",
        }
        if sys.platform == "win32":
            kwargs["creationflags"] = _WIN_NO_WINDOW
        proc = subprocess.run([exe_path, *args], **kwargs)
        combined = f"{proc.stdout}\n{proc.stderr}".strip()
        first_lines = [line.strip() for line in combined.splitlines() if line.strip()]
        version_text = first_lines[0][:120] if first_lines else ""
        if proc.returncode == 0 or version_text:
            return True, version_text or "Installed"
        return False, f"Exited with code {proc.returncode}"
    except subprocess.TimeoutExpired:
        return True, "Installed (version probe timed out)"
    except OSError as exc:
        return False, str(exc)


def _extract_holehe_version(exe_path: str) -> tuple[bool, str]:
    """Holehe has no --version flag; inspect --help header for 'holehe vX.XX'."""
    try:
        kwargs: dict[str, Any] = {
            "capture_output": True,
            "text": True,
            "timeout": 10,
            "encoding": "utf-8",
            "errors": "replace",
        }
        if sys.platform == "win32":
            kwargs["creationflags"] = _WIN_NO_WINDOW
        proc = subprocess.run([exe_path, "--help"], **kwargs)
        combined = f"{proc.stdout}\n{proc.stderr}"
        for line in combined.splitlines():
            clean = line.strip()
            if clean.lower().startswith("holehe v"):
                return True, clean
        if proc.returncode == 0:
            return True, "Holehe (installed)"
        return False, f"Exited with code {proc.returncode}"
    except subprocess.TimeoutExpired:
        return True, "Installed (probe timed out)"
    except OSError as exc:
        return False, str(exc)


def fetch_latest_version(tool_id: ToolId, timeout: int = 8) -> str:
    """Query official HTTPS endpoint for the latest published version of a tool."""
    if tool_id == ToolId.SHERLOCK:
        url = PYPI_SHERLOCK_JSON_URL
    elif tool_id == ToolId.HOLEHE:
        url = PYPI_HOLEHE_JSON_URL
    else:
        url = GITHUB_PHONEINFOGA_LATEST_URL

    if not url.startswith("https://"):
        return ""

    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "OSINT-SOUL/1.0 (+https://github.com)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return ""
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return ""

    if tool_id in (ToolId.SHERLOCK, ToolId.HOLEHE):
        return str(payload.get("info", {}).get("version", "")).strip()
    tag = str(payload.get("tag_name", "")).strip()
    return tag.lstrip("vV")


def detect_tool(
    tool_id: ToolId,
    settings: dict[str, Any] | None = None,
    probe: bool = True,
    check_latest: bool = False,
) -> ToolInfo:
    """Inspect availability, path, version, and optional latest update for a tool."""
    cfg = settings or {}

    if tool_id == ToolId.SHERLOCK:
        custom = str(cfg.get("sherlock_path", "") or "")
        exe, source_type = find_executable("sherlock", custom, tool_id=ToolId.SHERLOCK)
        base = ToolInfo(
            tool_id=ToolId.SHERLOCK,
            display_name="Sherlock",
            description="Username enumeration across public social networks.",
            input_type=InputType.USERNAME,
            availability=ToolAvailability.NOT_INSTALLED,
            install_dir=str(SHERLOCK_TOOL_DIR),
            update_status="not_installed",
            license_name="MIT License",
            homepage="https://github.com/sherlock-project/sherlock",
            install_hint="Click Install in Tool Manager (or pipx install sherlock-project).",
        )
        if not exe:
            base.status_message = (
                f"Configured path not found: {custom}" if custom else "Sherlock executable not found."
            )
            if check_latest:
                base.latest_version = fetch_latest_version(ToolId.SHERLOCK)
            return base
        base.executable_path = exe
        base.source_type = source_type
        base.install_dir = str(Path(exe).resolve().parent.parent if source_type == "portable" else Path(exe).resolve().parent)
        if probe:
            ok, ver = _probe_version(exe, ["--version"], timeout=10)
            base.availability = ToolAvailability.READY if ok else ToolAvailability.ERROR
            base.version = ver if ok else ""
            base.status_message = "Ready" if ok else ver
        else:
            base.availability = ToolAvailability.READY
            base.status_message = "Detected"

    elif tool_id == ToolId.HOLEHE:
        custom = str(cfg.get("holehe_path", "") or "")
        exe, source_type = find_executable("holehe", custom, tool_id=ToolId.HOLEHE)
        base = ToolInfo(
            tool_id=ToolId.HOLEHE,
            display_name="Holehe",
            description="Email account registration discovery using public endpoints.",
            input_type=InputType.EMAIL,
            availability=ToolAvailability.NOT_INSTALLED,
            install_dir=str(HOLEHE_TOOL_DIR),
            update_status="not_installed",
            license_name="GPL-3.0 License",
            homepage="https://github.com/megadose/holehe",
            install_hint="Click Install in Tool Manager (or pipx install holehe).",
        )
        if not exe:
            base.status_message = (
                f"Configured path not found: {custom}" if custom else "Holehe executable not found."
            )
            if check_latest:
                base.latest_version = fetch_latest_version(ToolId.HOLEHE)
            return base
        base.executable_path = exe
        base.source_type = source_type
        base.install_dir = str(Path(exe).resolve().parent.parent if source_type == "portable" else Path(exe).resolve().parent)
        if probe:
            ok, ver = _extract_holehe_version(exe)
            base.availability = ToolAvailability.READY if ok else ToolAvailability.ERROR
            base.version = ver if ok else ""
            base.status_message = "Ready" if ok else ver
        else:
            base.availability = ToolAvailability.READY
            base.status_message = "Detected"

    else:
        custom = str(cfg.get("phoneinfoga_path", "") or "")
        exe, source_type = find_executable("phoneinfoga", custom, tool_id=ToolId.PHONEINFOGA)
        base = ToolInfo(
            tool_id=ToolId.PHONEINFOGA,
            display_name="PhoneInfoga",
            description="Public phone number OSINT scanner (official Windows x64 binary).",
            input_type=InputType.PHONE,
            availability=ToolAvailability.NOT_INSTALLED,
            install_dir=str(PHONEINFOGA_TOOL_DIR),
            update_status="not_installed",
            license_name="GPL-3.0 License",
            homepage="https://github.com/sundowndev/phoneinfoga",
            install_hint="Click Install in Tool Manager to download the official Windows x64 release.",
            notes=(
                "When PhoneInfoga is unavailable, OSINT SOUL can still display offline "
                "structural validation (E.164, region, carrier, timezone) via Google's phonenumbers library, "
                "clearly labeled as Local Metadata."
            ),
        )
        if not exe:
            base.status_message = (
                f"Configured path not found: {custom}"
                if custom
                else "PhoneInfoga binary not installed."
            )
            if check_latest:
                base.latest_version = fetch_latest_version(ToolId.PHONEINFOGA)
            return base
        base.executable_path = exe
        base.source_type = source_type
        base.install_dir = str(Path(exe).resolve().parent)
        if probe:
            ok, ver = _probe_version(exe, ["version"], timeout=8)
            base.availability = ToolAvailability.READY if ok else ToolAvailability.ERROR
            base.version = ver if ok else ""
            base.status_message = "Ready" if ok else ver
        else:
            base.availability = ToolAvailability.READY
            base.status_message = "Detected"

    if check_latest:
        latest = fetch_latest_version(tool_id)
        base.latest_version = latest
        base.update_status = compare_versions(base.version, latest)
    elif base.availability == ToolAvailability.READY:
        base.update_status = "unknown"

    return base


def detect_all_tools(
    settings: dict[str, Any] | None = None,
    probe: bool = True,
    check_latest: bool = False,
) -> dict[ToolId, ToolInfo]:
    """Return status info for every supported OSINT module."""
    return {
        ToolId.SHERLOCK: detect_tool(ToolId.SHERLOCK, settings, probe=probe, check_latest=check_latest),
        ToolId.HOLEHE: detect_tool(ToolId.HOLEHE, settings, probe=probe, check_latest=check_latest),
        ToolId.PHONEINFOGA: detect_tool(ToolId.PHONEINFOGA, settings, probe=probe, check_latest=check_latest),
    }
