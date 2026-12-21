# OSINT SOUL

**Unified Open Source Intelligence Platform** — a lightweight, portable Windows desktop application built with Python, PySide6, and SQLite.

OSINT SOUL unifies core OSINT engines (**Sherlock**, **Holehe**, **PhoneInfoga**) with an automatic HTTPS installer, a startup verification screen, a **10-tool OSINT Marketplace**, a centralized **Modules** manager, and an **Integrated Terminal** — all styled in a modern dark liquid-glass interface using your official logo (`logo_osint.jpg`).

---

## Key Features

- **Unified Search with Automatic Input Detection** — Detects usernames (**Sherlock**), email addresses (**Holehe**), and international phone numbers (**PhoneInfoga**) automatically, with manual override pills.
- **Fixed Holehe Integration** — Root cause resolved: Holehe v1.61 defines `-T/--timeout` without `type=int`, causing `httpx` to fail with `TypeError` on 119/121 sites when `-T` was passed. OSINT SOUL now invokes Holehe cleanly without `-T`, defaults `-NP` to `False`, parses Holehe's structured `-C` CSV alongside live stdout, and reports accurate diagnostics if output is empty or rate-limited.
- **Automatic Installer & PhoneInfoga Direct Integration** — Downloads missing core tools from official GitHub Releases / PyPI over HTTPS with retry, SHA-256 checksum verification (when published), zip-slip-safe extraction, and executable testing before marking any tool ready.
- **Startup Verification Screen** — Displays the OSINT SOUL logo, progress bar, per-tool status pills, and error details. Automatically checks/installs missing core tools without blocking indefinitely (Retry / Continue with Available Tools).
- **OSINT Marketplace (10 Additional Real Tools)** — Replaces *Saved Results* in the sidebar (SQLite history and bookmarks remain preserved!). Includes:
  1. **Maigret** — `https://github.com/soxoj/maigret` (Username Intelligence)
  2. **theHarvester** — `https://github.com/laramies/theHarvester` (Email Intelligence)
  3. **SpiderFoot** — `https://github.com/smicallef/spiderfoot` (Network Intelligence)
  4. **Amass** — `https://github.com/owasp-amass/amass` (Domain Intelligence)
  5. **Subfinder** — `https://github.com/projectdiscovery/subfinder` (Domain Intelligence)
  6. **Findomain** — `https://github.com/Findomain/Findomain` (Domain Intelligence)
  7. **dnsx** — `https://github.com/projectdiscovery/dnsx` (Network Intelligence)
  8. **httpx** — `https://github.com/projectdiscovery/httpx` (Website Analysis)
  9. **WhatWeb** — `https://github.com/urbanadventurer/WhatWeb` (Website Analysis; requires Ruby on Windows to execute)
  10. **ExifTool** — `https://github.com/exiftool/exiftool` via official Windows package `oliverbetz/ExifTool_for_Windows` (Metadata Analysis)
- **Modules Hub & Integrated Terminal** — Installed Marketplace tools automatically appear inside **Modules** without restarting. Launch any core or Marketplace tool in the integrated streaming terminal with predefined command templates, safe argument splitting (no `shell=True`), Stop, Clear, Copy, and exit-code badges.
- **Internal Tool Manager in Settings** — Shows status, installed/latest versions, install directories, update status, **Install All Core Tools**, **Update Marketplace**, Repair, and Uninstall actions.
- **JSON, HTML & PDF Report Export** — Standalone dark HTML reports, structured JSON, and vector PDF reports via ReportLab.

---

## Portable Installation Architecture

All downloaded tools, databases, logs, and manifests are stored persistently under `%LOCALAPPDATA%\OSINT-SOUL\` (or custom `OSINT_SOUL_HOME`), never modifying Windows `PATH` globally:

```text
OSINT-SOUL/
├── tools/
│   ├── sherlock/          # Isolated Python venv
│   ├── holehe/            # Isolated Python venv
│   ├── phoneinfoga/       # Official Windows x64 phoneinfoga.exe
│   └── marketplace/       # Independent Marketplace tool installs
│       ├── maigret/
│       ├── theharvester/
│       ├── spiderfoot/
│       ├── amass/
│       ├── subfinder/
│       ├── findomain/
│       ├── dnsx/
│       ├── httpx/
│       ├── whatweb/
│       └── exiftool/
├── data/
│   ├── osint_soul.db      # Local SQLite database (auto-migrated from legacy root DB)
│   └── exports/           # Default report output folder
├── logs/
│   └── installer.log      # Installation & verification logs
└── config/
    └── tools_manifest.json
```

---

## Running from Source

```powershell
# Launch with startup verification screen
.\.venv\Scripts\python.exe main.py

# Or launch directly skipping startup verification
.\.venv\Scripts\python.exe main.py --skip-startup
```

Or double-click `run.bat`.

---

## Running Tests

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\pytest.exe -v
```

---

## Building `OSINT-SOUL.exe`

```powershell
.\build_exe.ps1
```

Or double-click `build_exe.bat`.  
The standalone executable is created at `dist\OSINT-SOUL.exe` and automatically includes `assets\logo_osint.jpg`, `assets\app_icon.ico`, the automatic installer, Marketplace, Modules manager, and integrated terminal. External OSINT tools are downloaded into `%LOCALAPPDATA%\OSINT-SOUL\tools\` on demand rather than bloating the EXE.

---

## Troubleshooting

- **Download or GitHub API limit:** Check `%LOCALAPPDATA%\OSINT-SOUL\logs\installer.log`. Retry later or click **Continue with Available Tools** on the startup screen.
- **WhatWeb on Windows:** WhatWeb is a Ruby tool; the archive downloads cleanly, and installing Ruby makes it executable.
- **Holehe returns rate limits:** Public sites may temporarily throttle requests. OSINT SOUL now reports rate-limited counts transparently rather than showing fake zero-match results.
- **Custom paths:** You can always point to an existing executable in **Settings → External Tool Executables**.

---

## Responsible Use & Licenses

Use OSINT SOUL exclusively for authorized research and publicly accessible information. Never bypass authentication, access controls, CAPTCHAs, or rate limits. Third-party tools retain their respective open-source licenses (MIT, GPL-2.0, GPL-3.0, Apache-2.0, LGPL-3.0, BSD).
