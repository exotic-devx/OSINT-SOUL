"""Application paths, portable directory layout, defaults, and constants."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from . import __app_name__, __tagline__, __version__

APP_NAME = __app_name__
APP_VERSION = __version__
APP_TAGLINE = __tagline__


def get_bundle_root() -> Path:
    """Return the root directory for bundled read-only resources."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    # src/osint_soul/config.py -> project root
    return Path(__file__).resolve().parents[2]


def get_app_data_dir() -> Path:
    """Return the persistent writable root directory for OSINT-SOUL."""
    override = os.environ.get("OSINT_SOUL_HOME", "").strip()
    if override:
        root = Path(override).expanduser().resolve()
    elif sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        root = Path(base) / "OSINT-SOUL" if base else Path.home() / ".osint-soul"
    else:
        xdg = os.environ.get("XDG_DATA_HOME")
        root = Path(xdg) / "osint-soul" if xdg else Path.home() / ".local" / "share" / "osint-soul"
    root.mkdir(parents=True, exist_ok=True)
    return root


BUNDLE_ROOT = get_bundle_root()
ASSETS_DIR = BUNDLE_ROOT / "assets"
ICONS_DIR = ASSETS_DIR / "icons"
APP_ICON_PATH = ASSETS_DIR / "app_icon.ico"


def _resolve_logo_path() -> Path:
    """Locate the official user logo (logo_osint.jpg or logo_osint.png)."""
    candidates = [
        ASSETS_DIR / "logo_osint.png",
        ASSETS_DIR / "logo_osint.jpg",
        BUNDLE_ROOT / "logo_osint.png",
        BUNDLE_ROOT / "logo_osint.jpg",
    ]
    for path in candidates:
        if path.is_file():
            return path
    return ASSETS_DIR / "logo_osint.jpg"


APP_LOGO_PATH = _resolve_logo_path()

APP_DATA_DIR = get_app_data_dir()

# Portable directory architecture inside OSINT-SOUL/
TOOLS_DIR = APP_DATA_DIR / "tools"
SHERLOCK_TOOL_DIR = TOOLS_DIR / "sherlock"
HOLEHE_TOOL_DIR = TOOLS_DIR / "holehe"
PHONEINFOGA_TOOL_DIR = TOOLS_DIR / "phoneinfoga"
RUNTIME_TOOL_DIR = TOOLS_DIR / "runtime"

DATA_DIR = APP_DATA_DIR / "data"
LOGS_DIR = APP_DATA_DIR / "logs"
CONFIG_DIR = APP_DATA_DIR / "config"

for _d in (
    TOOLS_DIR,
    SHERLOCK_TOOL_DIR,
    HOLEHE_TOOL_DIR,
    PHONEINFOGA_TOOL_DIR,
    RUNTIME_TOOL_DIR,
    DATA_DIR,
    LOGS_DIR,
    CONFIG_DIR,
):
    _d.mkdir(parents=True, exist_ok=True)

# Preserve existing v1.0.0 database if present in APP_DATA_DIR root
_LEGACY_DB_PATH = APP_DATA_DIR / "osint_soul.db"
DEFAULT_DB_PATH = DATA_DIR / "osint_soul.db"
if _LEGACY_DB_PATH.is_file() and not DEFAULT_DB_PATH.exists():
    try:
        shutil.copy2(_LEGACY_DB_PATH, DEFAULT_DB_PATH)
    except OSError:
        DEFAULT_DB_PATH = _LEGACY_DB_PATH

DEFAULT_EXPORTS_DIR = DATA_DIR / "exports"
DEFAULT_EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
INSTALLER_LOG_PATH = LOGS_DIR / "installer.log"
TOOLS_MANIFEST_PATH = CONFIG_DIR / "tools_manifest.json"

# Official HTTPS sources (never use unverified mirrors)
PYPI_SHERLOCK_JSON_URL = "https://pypi.org/pypi/sherlock-project/json"
PYPI_HOLEHE_JSON_URL = "https://pypi.org/pypi/holehe/json"
GITHUB_PHONEINFOGA_LATEST_URL = "https://api.github.com/repos/sundowndev/phoneinfoga/releases/latest"
GITHUB_UV_LATEST_URL = "https://api.github.com/repos/astral-sh/uv/releases/latest"

# Tool defaults (public sources only, conservative timeouts for 8 GB RAM laptops)
DEFAULT_SHERLOCK_TIMEOUT = 15
DEFAULT_HOLEHE_TIMEOUT = 10
DEFAULT_PHONEINFOGA_TIMEOUT = 30
DEFAULT_MAX_SCAN_SECONDS = 240
MAX_RESULT_ROWS_PER_SCAN = 2000

DEFAULT_SETTINGS = {
    "sherlock_path": "",
    "holehe_path": "",
    "phoneinfoga_path": "",
    "sherlock_timeout": DEFAULT_SHERLOCK_TIMEOUT,
    "holehe_timeout": DEFAULT_HOLEHE_TIMEOUT,
    "phoneinfoga_timeout": DEFAULT_PHONEINFOGA_TIMEOUT,
    "max_scan_seconds": DEFAULT_MAX_SCAN_SECONDS,
    "sherlock_local_data": False,
    "sherlock_include_nsfw": False,
    "holehe_only_used": True,
    "holehe_no_password_recovery": False,
    "phone_enable_local_metadata": True,
    "proxy_url": "",
    "export_directory": str(DEFAULT_EXPORTS_DIR),
    "auto_open_export": False,
    "compact_table": False,
    "auto_install_on_startup": True,
}

THIRD_PARTY_LICENSES = [
    {
        "name": "Sherlock",
        "license": "MIT License",
        "url": "https://github.com/sherlock-project/sherlock",
        "purpose": "Username enumeration across public social networks",
    },
    {
        "name": "Holehe",
        "license": "GPL-3.0 License",
        "url": "https://github.com/megadose/holehe",
        "purpose": "Public email account registration discovery",
    },
    {
        "name": "PhoneInfoga",
        "license": "GPL-3.0 License",
        "url": "https://github.com/sundowndev/phoneinfoga",
        "purpose": "Public phone number intelligence scanning",
    },
    {
        "name": "PySide6 (Qt for Python)",
        "license": "LGPL-3.0 License",
        "url": "https://doc.qt.io/qtforpython-6/",
        "purpose": "Cross-platform desktop GUI framework",
    },
    {
        "name": "phonenumbers",
        "license": "Apache-2.0 License",
        "url": "https://github.com/daviddrysdale/python-phonenumbers",
        "purpose": "Offline international phone number parsing and validation",
    },
    {
        "name": "ReportLab",
        "license": "BSD License",
        "url": "https://www.reportlab.com/",
        "purpose": "Local PDF report generation",
    },
]
