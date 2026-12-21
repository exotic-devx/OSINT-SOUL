"""Secure automatic tool installer, updater, checksum verifier, and manifest manager."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .config import (
    CONFIG_DIR,
    GITHUB_PHONEINFOGA_LATEST_URL,
    HOLEHE_TOOL_DIR,
    INSTALLER_LOG_PATH,
    LOGS_DIR,
    PHONEINFOGA_TOOL_DIR,
    PYPI_HOLEHE_JSON_URL,
    PYPI_SHERLOCK_JSON_URL,
    SHERLOCK_TOOL_DIR,
    TOOLS_MANIFEST_PATH,
)
from .marketplace_catalog import MARKETPLACE_CATALOG, MarketplaceToolSpec, get_marketplace_spec
from .models import InstallProgressEvent, InstallResult, ToolId, utc_now_iso
from .tool_locator import (
    _extract_holehe_version,
    _probe_version,
    compare_versions,
    fetch_latest_version,
    get_portable_executable,
    get_portable_tool_dir,
)

_WIN_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_USER_AGENT = "OSINT-SOUL/2.0 (+https://github.com)"

# Global lock to prevent simultaneous / duplicate installation processes
_INSTALL_LOCK = threading.Lock()
_MANIFEST_LOCK = threading.RLock()


def _get_logger() -> logging.Logger:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("osint_soul.installer")
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        fh = logging.FileHandler(INSTALLER_LOG_PATH, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(fh)
    return logger


logger = _get_logger()


# ── Manifest persistence ─────────────────────────────────────────────────────
def load_manifest() -> dict[str, dict[str, Any]]:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with _MANIFEST_LOCK:
        if not TOOLS_MANIFEST_PATH.is_file():
            return {}
        try:
            data = json.loads(TOOLS_MANIFEST_PATH.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}


def save_manifest_entry(tool_key: str, entry: dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with _MANIFEST_LOCK:
        manifest = load_manifest()
        manifest[tool_key] = entry
        TOOLS_MANIFEST_PATH.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )


def remove_manifest_entry(tool_key: str) -> None:
    with _MANIFEST_LOCK:
        manifest = load_manifest()
        if tool_key in manifest:
            del manifest[tool_key]
            TOOLS_MANIFEST_PATH.write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
            )


# ── HTTPS Download, Checksum & Safe Extraction ───────────────────────────────
def _assert_https(url: str) -> None:
    if not (url or "").lower().startswith("https://"):
        raise ValueError(f"Refusing non-HTTPS download URL: {url}")


def _http_get_json(url: str, timeout: int = 15, retries: int = 2) -> dict[str, Any]:
    _assert_https(url)
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"HTTP {resp.status} from {url}")
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"Failed to query {url}: {last_exc}")


def download_file_https(
    url: str,
    dest_path: Path,
    *,
    timeout: int = 30,
    retries: int = 3,
    cancel_event: threading.Event | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> Path:
    """Download a file over HTTPS with retry, cancellation, and byte progress."""
    _assert_https(url)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.with_suffix(dest_path.suffix + ".part")

    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        if cancel_event and cancel_event.is_set():
            raise RuntimeError("Download cancelled by user.")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"HTTP {resp.status} while downloading {url}")
                total = int(resp.headers.get("Content-Length") or 0)
                done = 0
                with tmp_path.open("wb") as fh:
                    while True:
                        if cancel_event and cancel_event.is_set():
                            raise RuntimeError("Download cancelled by user.")
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        fh.write(chunk)
                        done += len(chunk)
                        if on_progress:
                            on_progress(done, total)
            tmp_path.replace(dest_path)
            return dest_path
        except Exception as exc:
            last_exc = exc
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            if cancel_event and cancel_event.is_set():
                raise
            logger.warning("Download attempt %d failed for %s: %s", attempt + 1, url, exc)
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))

    raise RuntimeError(f"Failed to download {url}: {last_exc}")


def compute_sha256(file_path: Path) -> str:
    """Calculate lowercase hexadecimal SHA-256 hash of a file."""
    h = hashlib.sha256()
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(131072)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def parse_checksums_text(text: str, target_filename: str) -> str:
    """Find expected SHA-256 digest for `target_filename` inside a checksums file."""
    target_low = target_filename.lower()
    for line in text.splitlines():
        clean = line.strip()
        if not clean or clean.startswith("#"):
            continue
        parts = clean.replace("*", " ").split()
        if len(parts) >= 2:
            digest = parts[0].strip().lower()
            name = Path(parts[-1].strip()).name.lower()
            if name == target_low and len(digest) == 64 and all(c in "0123456789abcdef" for c in digest):
                return digest
    return ""


def verify_sha256(file_path: Path, expected_digest: str) -> bool:
    """Verify file SHA-256 digest matches expected value."""
    expected = (expected_digest or "").strip().lower()
    if not expected:
        return True
    actual = compute_sha256(file_path)
    return actual == expected


def safe_extract_archive(archive_path: Path, target_dir: Path) -> list[Path]:
    """Safely extract .zip or .tar.gz / .tgz preventing path traversal (zip-slip)."""
    target_dir.mkdir(parents=True, exist_ok=True)
    target_root = target_dir.resolve()
    extracted: list[Path] = []
    name_low = archive_path.name.lower()

    if name_low.endswith(".zip"):
        with zipfile.ZipFile(archive_path, "r") as zf:
            for member in zf.infolist():
                dest = (target_root / member.filename).resolve()
                try:
                    dest.relative_to(target_root)
                except ValueError as exc:
                    raise RuntimeError(f"Blocked unsafe zip path: {member.filename}") from exc
            zf.extractall(target_root)
            extracted = [target_root / m.filename for m in zf.infolist()]
        return extracted

    if name_low.endswith((".tar.gz", ".tgz")):
        with tarfile.open(archive_path, "r:gz") as tf:
            for member in tf.getmembers():
                dest = (target_root / member.name).resolve()
                try:
                    dest.relative_to(target_root)
                except ValueError as exc:
                    raise RuntimeError(f"Blocked unsafe tar path: {member.name}") from exc
            tf.extractall(target_root, filter="data")
            extracted = [target_root / m.name for m in tf.getmembers()]
        return extracted

    raise RuntimeError(f"Unsupported archive format: {archive_path.name}")


def _find_python_for_venv() -> str:
    """Find a real Python 3 interpreter (works both in source mode and PyInstaller EXE)."""
    if not getattr(sys, "frozen", False):
        return sys.executable
    for candidate in ("python", "python3", "py"):
        found = shutil.which(candidate)
        if found:
            return found
    # Common Windows Python locations
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        progs = Path(local) / "Programs" / "Python"
        if progs.is_dir():
            for py_exe in sorted(progs.glob("Python3*/python.exe"), reverse=True):
                if py_exe.is_file():
                    return str(py_exe)
    return ""


def _run_silent(cmd: list[str], cwd: Path | None = None, timeout: int = 300) -> tuple[int, str]:
    kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
        "cwd": str(cwd) if cwd else None,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = _WIN_NO_WINDOW
    proc = subprocess.run(cmd, **kwargs)
    output = f"{proc.stdout}\n{proc.stderr}".strip()
    return proc.returncode, output


def _select_release_asset(
    assets: list[dict[str, Any]], patterns: tuple[str, ...]
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Select the best Windows x64 archive asset and matching checksums asset."""
    selected: dict[str, Any] | None = None
    checksum_asset: dict[str, Any] | None = None

    for asset in assets:
        name = str(asset.get("name", "")).lower()
        if "checksum" in name or name.endswith((".sha256", ".sha256sum", ".sha256.txt")):
            if checksum_asset is None:
                checksum_asset = asset
            continue

    for pat in patterns:
        pat_low = pat.lower()
        for asset in assets:
            name = str(asset.get("name", "")).lower()
            if pat_low in name and name.endswith((".zip", ".tar.gz", ".tgz", ".exe")):
                selected = asset
                break
        if selected is not None:
            break

    # Fallback: match any windows + (amd64 | x86_64 | 64bit) archive
    if selected is None:
        for asset in assets:
            name = str(asset.get("name", "")).lower()
            if (
                "windows" in name
                and any(arch in name for arch in ("x86_64", "amd64", "win64", "64bit"))
                and name.endswith((".zip", ".tar.gz", ".tgz"))
            ):
                selected = asset
                break

    return selected, checksum_asset


def _find_extracted_file(root: Path, filename: str) -> Path | None:
    target_low = filename.lower()
    for p in root.rglob("*"):
        if p.is_file() and p.name.lower() == target_low:
            return p
    return None


def _emit(
    callback: Callable[[InstallProgressEvent], None] | None,
    tool_id: ToolId | None,
    stage: str,
    message: str,
    percent: int | None = None,
    bytes_done: int = 0,
    bytes_total: int = 0,
) -> None:
    if callback:
        callback(
            InstallProgressEvent(
                tool_id=tool_id,
                stage=stage,
                message=message,
                percent=percent,
                bytes_done=bytes_done,
                bytes_total=bytes_total,
            )
        )


# ── Core tool installers (Sherlock, Holehe, PhoneInfoga) ─────────────────────
def _install_python_tool_venv(
    *,
    tool_key: str,
    package_name: str,
    exe_name: str,
    install_dir: Path,
    verify_fn: Callable[[str], tuple[bool, str]],
    action: str,
    tool_id: ToolId | None = None,
    on_progress: Callable[[InstallProgressEvent], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> InstallResult:
    python_host = _find_python_for_venv()
    if not python_host:
        return InstallResult(
            tool_id=tool_id or ToolId.SHERLOCK,
            success=False,
            action=action,
            message="Python 3 runtime not found on this machine.",
            error_detail="Install Python 3.11+ from python.org to create isolated tool environments.",
        )

    venv_dir = install_dir / "venv"
    if action == "reinstall" and venv_dir.exists():
        shutil.rmtree(venv_dir, ignore_errors=True)

    install_dir.mkdir(parents=True, exist_ok=True)
    venv_python = venv_dir / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    venv_exe = venv_dir / ("Scripts" if sys.platform == "win32" else "bin") / exe_name

    if not venv_python.is_file():
        _emit(on_progress, tool_id, "installing", f"Creating isolated environment for {package_name}...", 20)
        rc, out = _run_silent([python_host, "-m", "venv", str(venv_dir)], timeout=120)
        if rc != 0 or not venv_python.is_file():
            logger.error("venv creation failed for %s: %s", package_name, out)
            return InstallResult(
                tool_id=tool_id or ToolId.SHERLOCK,
                success=False,
                action=action,
                message=f"Failed to create isolated Python environment for {package_name}.",
                error_detail=out[-400:],
            )

    if cancel_event and cancel_event.is_set():
        return InstallResult(
            tool_id=tool_id or ToolId.SHERLOCK,
            success=False,
            action=action,
            message="Installation cancelled.",
        )

    _emit(on_progress, tool_id, "installing", f"Installing {package_name} from official PyPI (HTTPS)...", 50)
    pip_cmd = [str(venv_python), "-m", "pip", "install", "--no-input", "--upgrade", package_name]
    if action == "reinstall":
        pip_cmd.insert(5, "--force-reinstall")
    rc, out = _run_silent(pip_cmd, timeout=360)
    if rc != 0:
        logger.error("pip install failed for %s: %s", package_name, out)
        return InstallResult(
            tool_id=tool_id or ToolId.SHERLOCK,
            success=False,
            action=action,
            message=f"Failed to install {package_name}.",
            error_detail=out[-500:],
        )

    if not venv_exe.is_file():
        return InstallResult(
            tool_id=tool_id or ToolId.SHERLOCK,
            success=False,
            action=action,
            message=f"{package_name} installed but executable '{exe_name}' was not found.",
            error_detail=f"Expected at: {venv_exe}",
        )

    _emit(on_progress, tool_id, "verifying", f"Verifying {package_name} executable...", 85)
    ok, ver = verify_fn(str(venv_exe))
    if not ok:
        logger.error("Verification failed for %s at %s: %s", package_name, venv_exe, ver)
        return InstallResult(
            tool_id=tool_id or ToolId.SHERLOCK,
            success=False,
            action=action,
            message=f"{package_name} failed verification check.",
            error_detail=ver,
        )

    save_manifest_entry(
        tool_key,
        {
            "tool_id": tool_key,
            "version": ver,
            "executable_path": str(venv_exe.resolve()),
            "install_dir": str(install_dir.resolve()),
            "source": f"pypi:{package_name}",
            "installed_at": utc_now_iso(),
            "verified": True,
        },
    )
    _emit(on_progress, tool_id, "ready", f"{package_name} ready ({ver}).", 100)
    logger.info("Successfully %s %s (%s) at %s", action, package_name, ver, venv_exe)
    return InstallResult(
        tool_id=tool_id or ToolId.SHERLOCK,
        success=True,
        action=action,
        installed_version=ver,
        executable_path=str(venv_exe.resolve()),
        install_dir=str(install_dir.resolve()),
        message=f"{package_name} ready ({ver}).",
    )


def install_phoneinfoga(
    *,
    action: str = "install",
    on_progress: Callable[[InstallProgressEvent], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> InstallResult:
    """Download, verify checksum, extract, and test official PhoneInfoga Windows x64 binary."""
    _emit(on_progress, ToolId.PHONEINFOGA, "checking", "Checking latest official PhoneInfoga release...", 8)
    try:
        release = _http_get_json(GITHUB_PHONEINFOGA_LATEST_URL, timeout=15, retries=2)
    except Exception as exc:
        logger.error("PhoneInfoga release query failed: %s", exc)
        return InstallResult(
            tool_id=ToolId.PHONEINFOGA,
            success=False,
            action=action,
            message="Could not contact official PhoneInfoga GitHub Releases.",
            error_detail=str(exc),
        )

    tag = str(release.get("tag_name", "")).strip()
    assets = release.get("assets", []) or []
    selected, checksum_asset = _select_release_asset(
        assets,
        ("windows_x86_64.tar.gz", "windows_x86_64.zip", "windows_amd64.tar.gz", "windows_amd64.zip"),
    )
    if selected is None:
        return InstallResult(
            tool_id=ToolId.PHONEINFOGA,
            success=False,
            action=action,
            message=f"No Windows x64 release archive found for PhoneInfoga {tag}.",
            error_detail="Available assets did not match Windows x86_64 pattern.",
        )

    dl_url = str(selected.get("browser_download_url", ""))
    asset_name = str(selected.get("name", "phoneinfoga_windows.tar.gz"))
    PHONEINFOGA_TOOL_DIR.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="osint_soul_phoneinfoga_") as td:
        tmp_dir = Path(td)
        archive_path = tmp_dir / asset_name

        def _prog(done: int, total: int) -> None:
            pct = int(15 + (done / total) * 55) if total > 0 else None
            mb_done = done / (1024 * 1024)
            msg = (
                f"Downloading PhoneInfoga {tag} ({mb_done:.1f} / {total / (1024 * 1024):.1f} MB)..."
                if total > 0
                else f"Downloading PhoneInfoga {tag} ({mb_done:.1f} MB)..."
            )
            _emit(on_progress, ToolId.PHONEINFOGA, "downloading", msg, pct, done, total)

        try:
            download_file_https(dl_url, archive_path, cancel_event=cancel_event, on_progress=_prog)
        except Exception as exc:
            logger.error("PhoneInfoga download failed: %s", exc)
            return InstallResult(
                tool_id=ToolId.PHONEINFOGA,
                success=False,
                action=action,
                message="PhoneInfoga download failed.",
                error_detail=str(exc),
            )

        # Verify checksum if official checksum asset is published
        expected_hash = ""
        if checksum_asset is not None:
            _emit(on_progress, ToolId.PHONEINFOGA, "verifying", "Verifying SHA-256 release checksum...", 74)
            cs_url = str(checksum_asset.get("browser_download_url", ""))
            cs_path = tmp_dir / str(checksum_asset.get("name", "checksums.txt"))
            try:
                download_file_https(cs_url, cs_path, timeout=20, retries=2, cancel_event=cancel_event)
                cs_text = cs_path.read_text(encoding="utf-8", errors="replace")
                expected_hash = parse_checksums_text(cs_text, asset_name)
            except Exception as exc:
                logger.warning("Could not fetch checksums for PhoneInfoga: %s", exc)

        if expected_hash and not verify_sha256(archive_path, expected_hash):
            logger.error("SHA-256 mismatch for %s!", asset_name)
            return InstallResult(
                tool_id=ToolId.PHONEINFOGA,
                success=False,
                action=action,
                message="PhoneInfoga checksum verification failed (file rejected).",
                error_detail=f"Downloaded archive {asset_name} did not match official SHA-256 hash.",
            )

        _emit(on_progress, ToolId.PHONEINFOGA, "extracting", "Extracting PhoneInfoga executable...", 82)
        extract_dir = tmp_dir / "extracted"
        try:
            safe_extract_archive(archive_path, extract_dir)
        except Exception as exc:
            logger.error("PhoneInfoga extraction failed: %s", exc)
            return InstallResult(
                tool_id=ToolId.PHONEINFOGA,
                success=False,
                action=action,
                message="Failed to extract PhoneInfoga archive.",
                error_detail=str(exc),
            )

        exe_src = _find_extracted_file(extract_dir, "phoneinfoga.exe")
        if exe_src is None:
            return InstallResult(
                tool_id=ToolId.PHONEINFOGA,
                success=False,
                action=action,
                message="phoneinfoga.exe not found inside official release archive.",
                error_detail=f"Archive contents did not include phoneinfoga.exe ({asset_name}).",
            )

        dest_exe = PHONEINFOGA_TOOL_DIR / "phoneinfoga.exe"
        if action in ("reinstall", "update", "repair") and dest_exe.exists():
            try:
                dest_exe.unlink()
            except OSError:
                pass
        shutil.copy2(exe_src, dest_exe)

    _emit(on_progress, ToolId.PHONEINFOGA, "verifying", "Testing PhoneInfoga executable...", 92)
    ok, ver = _probe_version(str(dest_exe), ["version"], timeout=10)
    if not ok:
        logger.error("PhoneInfoga verification failed: %s", ver)
        return InstallResult(
            tool_id=ToolId.PHONEINFOGA,
            success=False,
            action=action,
            message="PhoneInfoga executable failed verification test.",
            error_detail=ver,
        )

    final_ver = ver or tag
    save_manifest_entry(
        ToolId.PHONEINFOGA.value,
        {
            "tool_id": ToolId.PHONEINFOGA.value,
            "version": final_ver,
            "release_tag": tag,
            "executable_path": str(dest_exe.resolve()),
            "install_dir": str(PHONEINFOGA_TOOL_DIR.resolve()),
            "source": "github:sundowndev/phoneinfoga",
            "sha256_verified": bool(expected_hash),
            "installed_at": utc_now_iso(),
            "verified": True,
        },
    )
    _emit(on_progress, ToolId.PHONEINFOGA, "ready", f"PhoneInfoga ready ({final_ver}).", 100)
    logger.info("Successfully %s PhoneInfoga %s at %s", action, final_ver, dest_exe)
    return InstallResult(
        tool_id=ToolId.PHONEINFOGA,
        success=True,
        action=action,
        installed_version=final_ver,
        executable_path=str(dest_exe.resolve()),
        install_dir=str(PHONEINFOGA_TOOL_DIR.resolve()),
        message=f"PhoneInfoga ready ({final_ver}).",
    )


def install_core_tool(
    tool_id: ToolId,
    *,
    action: str = "install",
    on_progress: Callable[[InstallProgressEvent], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> InstallResult:
    """Install, update, repair, or reinstall a core OSINT tool."""
    if not _INSTALL_LOCK.acquire(blocking=False):
        return InstallResult(
            tool_id=tool_id,
            success=False,
            action=action,
            message="Another installation is already running. Please wait for it to finish.",
        )
    try:
        if tool_id == ToolId.PHONEINFOGA:
            return install_phoneinfoga(
                action=action, on_progress=on_progress, cancel_event=cancel_event
            )
        if tool_id == ToolId.SHERLOCK:
            return _install_python_tool_venv(
                tool_key=ToolId.SHERLOCK.value,
                package_name="sherlock-project",
                exe_name="sherlock.exe" if sys.platform == "win32" else "sherlock",
                install_dir=SHERLOCK_TOOL_DIR,
                verify_fn=lambda exe: _probe_version(exe, ["--version"], timeout=10),
                action=action,
                tool_id=ToolId.SHERLOCK,
                on_progress=on_progress,
                cancel_event=cancel_event,
            )
        return _install_python_tool_venv(
            tool_key=ToolId.HOLEHE.value,
            package_name="holehe",
            exe_name="holehe.exe" if sys.platform == "win32" else "holehe",
            install_dir=HOLEHE_TOOL_DIR,
            verify_fn=_extract_holehe_version,
            action=action,
            tool_id=ToolId.HOLEHE,
            on_progress=on_progress,
            cancel_event=cancel_event,
        )
    finally:
        _INSTALL_LOCK.release()


# ── Marketplace installer & discovery ────────────────────────────────────────
def detect_marketplace_tool(spec: MarketplaceToolSpec) -> dict[str, Any]:
    """Return real installation status dictionary for a Marketplace tool."""
    manifest = load_manifest()
    entry = manifest.get(spec.tool_id, {})
    exe_path = ""
    if spec.install_kind == "pypi_venv":
        candidate = spec.install_dir / "venv" / ("Scripts" if sys.platform == "win32" else "bin") / spec.executable_name
        if candidate.is_file():
            exe_path = str(candidate.resolve())
    elif spec.install_kind == "github_source_venv":
        script = _find_extracted_file(spec.install_dir, spec.executable_name) if spec.install_dir.is_dir() else None
        if script and script.is_file():
            exe_path = str(script.resolve())
    else:
        if spec.install_dir.is_dir():
            found = _find_extracted_file(spec.install_dir, spec.executable_name)
            if found and found.is_file():
                exe_path = str(found.resolve())

    # Fallback: check system PATH for standalone binary tools if not inside portable dir
    source_type = "portable" if exe_path else ""
    if not exe_path and spec.executable_name.endswith(".exe"):
        sys_found = shutil.which(spec.executable_name.replace(".exe", ""))
        if sys_found:
            exe_path = str(Path(sys_found).resolve())
            source_type = "system"

    installed = bool(exe_path)
    return {
        "tool_id": spec.tool_id,
        "installed": installed,
        "executable_path": exe_path,
        "version": str(entry.get("version", "Installed" if installed else "")),
        "install_dir": str(spec.install_dir.resolve()),
        "source_type": source_type,
        "verified": bool(entry.get("verified", False)) if source_type == "portable" else installed,
        "latest_version": str(entry.get("latest_version", "")),
        "update_status": compare_versions(str(entry.get("version", "")), str(entry.get("latest_version", "")))
        if installed
        else "not_installed",
    }


def list_installed_marketplace_tools() -> list[tuple[MarketplaceToolSpec, dict[str, Any]]]:
    """Return every Marketplace tool that is currently installed and runnable."""
    installed: list[tuple[MarketplaceToolSpec, dict[str, Any]]] = []
    for spec in MARKETPLACE_CATALOG:
        info = detect_marketplace_tool(spec)
        if info["installed"]:
            installed.append((spec, info))
    return installed


def install_marketplace_tool(
    tool_id: str,
    *,
    action: str = "install",
    on_progress: Callable[[str, str, int | None], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> tuple[bool, str, str]:
    """Download, install, verify and register a Marketplace tool.

    Returns (success, message, executable_path).
    """
    spec = get_marketplace_spec(tool_id)
    if spec is None:
        return False, f"Unknown Marketplace tool: {tool_id}", ""
    if not _INSTALL_LOCK.acquire(blocking=False):
        return False, "Another installation is already running.", ""

    def _p(stage: str, msg: str, pct: int | None = None) -> None:
        if on_progress:
            on_progress(stage, msg, pct)

    try:
        spec.install_dir.mkdir(parents=True, exist_ok=True)
        if spec.install_kind == "pypi_venv":
            res = _install_python_tool_venv(
                tool_key=spec.tool_id,
                package_name=spec.source_id,
                exe_name=spec.executable_name,
                install_dir=spec.install_dir,
                verify_fn=lambda exe: _probe_version(exe, list(spec.verify_args), timeout=15),
                action=action,
                tool_id=None,
                on_progress=lambda evt: _p(evt.stage, evt.message, evt.percent),
                cancel_event=cancel_event,
            )
            return res.success, (res.message if res.success else f"{res.message} {res.error_detail}".strip()), res.executable_path

        if spec.install_kind == "github_source_venv":
            _p("checking", f"Fetching latest official {spec.name} release...", 10)
            rel = _http_get_json(f"https://api.github.com/repos/{spec.source_id}/releases/latest")
            tag = str(rel.get("tag_name", "latest"))
            zip_url = str(rel.get("zipball_url", ""))
            if not zip_url.startswith("https://"):
                return False, f"Official release archive URL unavailable for {spec.name}.", ""
            with tempfile.TemporaryDirectory(prefix=f"osint_soul_{spec.tool_id}_") as td:
                zp = Path(td) / f"{spec.tool_id}.zip"
                download_file_https(
                    zip_url,
                    zp,
                    cancel_event=cancel_event,
                    on_progress=lambda d, t: _p(
                        "downloading",
                        f"Downloading {spec.name} {tag} ({d / (1024 * 1024):.1f} MB)...",
                        int(15 + (d / t) * 35) if t > 0 else None,
                    ),
                )
                _p("extracting", f"Extracting {spec.name}...", 55)
                if spec.install_dir.exists() and action in ("reinstall", "update"):
                    shutil.rmtree(spec.install_dir, ignore_errors=True)
                    spec.install_dir.mkdir(parents=True, exist_ok=True)
                safe_extract_archive(zp, spec.install_dir)
            entry_script = _find_extracted_file(spec.install_dir, spec.executable_name)
            if entry_script is None:
                return False, f"{spec.executable_name} not found in {spec.name} archive.", ""
            req_file = entry_script.parent / "requirements.txt"
            py_host = _find_python_for_venv()
            if not py_host:
                return False, "Python 3 runtime required for SpiderFoot environment.", ""
            venv_dir = spec.install_dir / "venv"
            venv_py = venv_dir / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
            if not venv_py.is_file():
                _p("installing", f"Creating isolated environment for {spec.name}...", 65)
                rc, out = _run_silent([py_host, "-m", "venv", str(venv_dir)], timeout=120)
                if rc != 0:
                    return False, f"Failed to create venv for {spec.name}: {out[-200:]}", ""
            if req_file.is_file():
                _p("installing", f"Installing {spec.name} dependencies...", 78)
                rc, out = _run_silent([str(venv_py), "-m", "pip", "install", "--no-input", "-r", str(req_file)], timeout=420)
                if rc != 0:
                    logger.error("%s deps failed: %s", spec.name, out)
                    return False, f"Failed to install {spec.name} dependencies.", ""
            _p("verifying", f"Verifying {spec.name}...", 92)
            ok, ver = _probe_version(str(venv_py), [str(entry_script), *spec.verify_args], timeout=15)
            save_manifest_entry(
                spec.tool_id,
                {
                    "tool_id": spec.tool_id,
                    "version": tag,
                    "executable_path": str(entry_script.resolve()),
                    "python_path": str(venv_py.resolve()),
                    "install_dir": str(spec.install_dir.resolve()),
                    "source": f"github:{spec.source_id}",
                    "installed_at": utc_now_iso(),
                    "verified": ok,
                },
            )
            return True, f"{spec.name} ready ({tag}).", str(entry_script.resolve())

        if spec.install_kind == "github_source_ruby":
            _p("checking", f"Fetching latest official {spec.name} source...", 15)
            rel = _http_get_json(f"https://api.github.com/repos/{spec.source_id}/releases/latest")
            tag = str(rel.get("tag_name", "latest"))
            zip_url = str(rel.get("zipball_url", ""))
            with tempfile.TemporaryDirectory(prefix=f"osint_soul_{spec.tool_id}_") as td:
                zp = Path(td) / f"{spec.tool_id}.zip"
                download_file_https(zip_url, zp, cancel_event=cancel_event)
                safe_extract_archive(zp, spec.install_dir)
            entry = _find_extracted_file(spec.install_dir, spec.executable_name)
            if entry is None:
                return False, f"{spec.executable_name} not found inside {spec.name} archive.", ""
            ruby_ok = shutil.which("ruby") is not None
            save_manifest_entry(
                spec.tool_id,
                {
                    "tool_id": spec.tool_id,
                    "version": tag,
                    "executable_path": str(entry.resolve()),
                    "install_dir": str(spec.install_dir.resolve()),
                    "source": f"github:{spec.source_id}",
                    "installed_at": utc_now_iso(),
                    "verified": ruby_ok,
                },
            )
            note = "" if ruby_ok else " (Install Ruby to execute WhatWeb on Windows.)"
            return True, f"{spec.name} {tag} downloaded{note}", str(entry.resolve())

        # Standalone Windows x64 GitHub release archive (Amass, Subfinder, Findomain, dnsx, httpx, ExifTool)
        _p("checking", f"Checking latest official {spec.name} release...", 10)
        rel = _http_get_json(f"https://api.github.com/repos/{spec.source_id}/releases/latest")
        tag = str(rel.get("tag_name", "latest"))
        assets = rel.get("assets", []) or []
        selected, checksum_asset = _select_release_asset(assets, spec.asset_patterns)
        if selected is None:
            return False, f"No compatible Windows x64 archive found for {spec.name} {tag}.", ""

        asset_name = str(selected.get("name", f"{spec.tool_id}.zip"))
        dl_url = str(selected.get("browser_download_url", ""))
        with tempfile.TemporaryDirectory(prefix=f"osint_soul_{spec.tool_id}_") as td:
            tmp_dir = Path(td)
            archive_path = tmp_dir / asset_name
            download_file_https(
                dl_url,
                archive_path,
                cancel_event=cancel_event,
                on_progress=lambda d, t: _p(
                    "downloading",
                    f"Downloading {spec.name} {tag} ({d / (1024 * 1024):.1f} MB)...",
                    int(15 + (d / t) * 55) if t > 0 else None,
                ),
            )
            expected_hash = ""
            if checksum_asset is not None:
                _p("verifying", f"Verifying SHA-256 checksum for {spec.name}...", 74)
                try:
                    cs_path = tmp_dir / str(checksum_asset.get("name", "checksums.txt"))
                    download_file_https(str(checksum_asset.get("browser_download_url", "")), cs_path, timeout=20, retries=2)
                    expected_hash = parse_checksums_text(cs_path.read_text(encoding="utf-8", errors="replace"), asset_name)
                except Exception as exc:
                    logger.warning("Checksum fetch skipped for %s: %s", spec.name, exc)
            if expected_hash and not verify_sha256(archive_path, expected_hash):
                return False, f"SHA-256 verification failed for {spec.name} (file rejected).", ""

            _p("extracting", f"Extracting {spec.name}...", 82)
            extract_dir = tmp_dir / "extracted"
            safe_extract_archive(archive_path, extract_dir)
            found_exe = _find_extracted_file(extract_dir, spec.executable_name)
            if found_exe is None:
                # Special case: exiftool(-k).exe inside Windows archive
                if spec.tool_id == "exiftool":
                    for candidate in extract_dir.rglob("exiftool*.exe"):
                        if candidate.is_file():
                            found_exe = candidate
                            break
            if found_exe is None:
                return False, f"{spec.executable_name} not found inside {asset_name}.", ""

            # Copy full extracted folder so sibling DLLs / exiftool_files stay intact
            if spec.install_dir.exists() and action in ("reinstall", "update", "repair"):
                shutil.rmtree(spec.install_dir, ignore_errors=True)
            spec.install_dir.mkdir(parents=True, exist_ok=True)
            for item in extract_dir.iterdir():
                dest = spec.install_dir / item.name
                if item.is_dir():
                    if dest.exists():
                        shutil.rmtree(dest, ignore_errors=True)
                    shutil.copytree(item, dest)
                else:
                    shutil.copy2(item, dest)

            final_exe = _find_extracted_file(spec.install_dir, found_exe.name)
            if final_exe is None:
                return False, f"Failed to locate copied executable for {spec.name}.", ""
            # Normalize exiftool(-k).exe -> exiftool.exe for clean CLI invocation
            if spec.tool_id == "exiftool" and final_exe.name.lower() != "exiftool.exe":
                normalized = final_exe.parent / "exiftool.exe"
                shutil.copy2(final_exe, normalized)
                final_exe = normalized

        _p("verifying", f"Verifying {spec.name} executable...", 92)
        ok, ver = _probe_version(str(final_exe), list(spec.verify_args), timeout=10)
        final_ver = tag or ver
        save_manifest_entry(
            spec.tool_id,
            {
                "tool_id": spec.tool_id,
                "version": final_ver,
                "executable_path": str(final_exe.resolve()),
                "install_dir": str(spec.install_dir.resolve()),
                "source": f"github:{spec.source_id}",
                "sha256_verified": bool(expected_hash),
                "installed_at": utc_now_iso(),
                "verified": ok,
            },
        )
        _p("ready", f"{spec.name} ready ({final_ver}).", 100)
        return True, f"{spec.name} ready ({final_ver}).", str(final_exe.resolve())
    except Exception as exc:
        logger.error("Marketplace install failed for %s: %s", tool_id, exc)
        return False, f"{spec.name} install failed: {exc}", ""
    finally:
        _INSTALL_LOCK.release()


def uninstall_marketplace_tool(tool_id: str) -> tuple[bool, str]:
    """Remove a Marketplace tool cleanly from OSINT-SOUL/tools/marketplace/<id>."""
    spec = get_marketplace_spec(tool_id)
    if spec is None:
        return False, f"Unknown tool: {tool_id}"
    try:
        if spec.install_dir.exists():
            shutil.rmtree(spec.install_dir)
        remove_manifest_entry(spec.tool_id)
        logger.info("Uninstalled Marketplace tool %s", spec.tool_id)
        return True, f"{spec.name} uninstalled."
    except Exception as exc:
        logger.error("Failed to uninstall %s: %s", spec.tool_id, exc)
        return False, f"Failed to uninstall {spec.name}: {exc}"


def fetch_marketplace_latest_version(spec: MarketplaceToolSpec, timeout: int = 8) -> str:
    """Query official GitHub or PyPI endpoint for latest Marketplace tool version."""
    try:
        if spec.install_kind == "pypi_venv":
            url = f"https://pypi.org/pypi/{spec.source_id}/json"
            data = _http_get_json(url, timeout=timeout, retries=1)
            return str(data.get("info", {}).get("version", "")).strip()
        url = f"https://api.github.com/repos/{spec.source_id}/releases/latest"
        data = _http_get_json(url, timeout=timeout, retries=1)
        return str(data.get("tag_name", "")).strip().lstrip("vV")
    except Exception:
        return ""
