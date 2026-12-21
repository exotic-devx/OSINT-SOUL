<p align="center">
  <img src="assets/logo_osint.jpg" alt="OSINT SOUL logo" width="180">
</p>

<h1 align="center">OSINT SOUL</h1>

<p align="center">
  <strong>A unified desktop workspace for open-source intelligence.</strong><br>
  Search public information, manage OSINT tools, inspect results and export reports from one Windows application.
</p>

<p align="center">
  <a href="https://github.com/exotic-devx/OSINT-SOUL">Repository</a>
  ·
  <a href="https://github.com/exotic-devx/OSINT-SOUL/issues">Report a bug</a>
  ·
  <a href="#responsible-use">Responsible use</a>
</p>

---

## Screenshots

<p align="center">
  <img src="test.png" alt="OSINT SOUL application screenshot" width="900">
</p>

## Overview

**OSINT SOUL** is a Python desktop application built with **PySide6** and **SQLite**. It brings several established open-source intelligence tools into one interface, with automatic input detection, tool installation and management, a live terminal, scan history and report export.

The application is designed around a lightweight core: external OSINT engines are installed separately when needed instead of being bundled into the application executable. On Windows, application data and downloaded tools are kept in the user's local application-data directory.

> **Project status:** Active development. Features and third-party integrations may change. Not every external tool or data source is guaranteed to be available at all times.

## Features

### Unified search

Enter a value in the main search field and OSINT SOUL attempts to identify its type automatically:

| Input type | Core engine | Purpose |
| --- | --- | --- |
| Username | [Sherlock](https://github.com/sherlock-project/sherlock) | Search for public profiles using the same username across supported websites. |
| Email address | [Holehe](https://github.com/megadose/holehe) | Check supported services for public account-registration signals associated with an email. |
| Phone number | [PhoneInfoga](https://github.com/sundowndev/phoneinfoga) | Collect publicly available phone-number intelligence and metadata. |

You can also select the input type manually when automatic detection is not appropriate.

### Core tool setup

- Startup verification checks the availability of the core engines.
- Missing tools can be installed from their official distribution sources over HTTPS.
- Downloads are retried when appropriate; SHA-256 checksums are verified when the publisher provides them.
- Archive extraction includes path-safety checks.
- Installation status and diagnostics are shown in the startup interface.
- You can retry setup or continue with the tools that are already available.

### OSINT Marketplace

The Marketplace provides optional integrations for ten additional tools. Install only the tools you need.

| Tool | Main area | Official project |
| --- | --- | --- |
| Maigret | Username intelligence | [soxoj/maigret](https://github.com/soxoj/maigret) |
| theHarvester | Email and domain intelligence | [laramies/theHarvester](https://github.com/laramies/theHarvester) |
| SpiderFoot | OSINT automation and correlation | [smicallef/spiderfoot](https://github.com/smicallef/spiderfoot) |
| Amass | Domain and attack-surface mapping | [owasp-amass/amass](https://github.com/owasp-amass/amass) |
| Subfinder | Passive subdomain discovery | [projectdiscovery/subfinder](https://github.com/projectdiscovery/subfinder) |
| Findomain | Domain and subdomain discovery | [Findomain/Findomain](https://github.com/Findomain/Findomain) |
| dnsx | DNS queries and record inspection | [projectdiscovery/dnsx](https://github.com/projectdiscovery/dnsx) |
| httpx | HTTP service inspection | [projectdiscovery/httpx](https://github.com/projectdiscovery/httpx) |
| WhatWeb | Website technology identification | [urbanadventurer/WhatWeb](https://github.com/urbanadventurer/WhatWeb) |
| ExifTool | File metadata inspection | [exiftool/exiftool](https://github.com/exiftool/exiftool) |

**Important:** Marketplace tools are independent third-party projects. Their availability, command-line options, rate limits, API requirements and licensing are controlled by their respective maintainers. WhatWeb requires Ruby on Windows to run. Some data providers used by external tools may require their own API keys.

### Modules and integrated terminal

- Installed Marketplace tools appear in the Modules area.
- Launch supported tools using the available command templates.
- View live standard output and error output.
- Stop a running process, clear the terminal or copy its contents.
- Review process exit status and tool diagnostics.

### History, settings and reports

- Local SQLite database for application history and saved information.
- Settings for tool locations and scan behaviour.
- Tool manager for checking installation status and managing supported tools.
- Export supported results as **JSON**, **HTML** or **PDF**.
- Choose an export directory in the application settings.

### Interface

A dark interface built with PySide6, custom styling, application icons and the OSINT SOUL logo.

---

## Requirements

For the Windows desktop application:

- Windows 10 or Windows 11.
- Python installed and available from PowerShell (`py` or `python`) when running from source.
- Internet connection for downloading external tools and querying online sources.
- Additional runtimes may be required by individual Marketplace tools. For example, WhatWeb requires Ruby.

The project has been built and tested in a Python 3.12 environment. Other Python versions may work, but are not guaranteed.

## Installation

### Option 1 — Download the application

If a Windows executable is published in the repository's [Releases](https://github.com/exotic-devx/OSINT-SOUL/releases), download it from there and run it.

The executable contains the desktop application, not every external OSINT engine. On first launch, the startup verification process may need an internet connection to install missing tools.

If no release is available, use the source installation below.

### Option 2 — Run from source

1. Install Python and Git.
2. Clone the repository:

   ```powershell
   git clone https://github.com/exotic-devx/OSINT-SOUL.git
   cd OSINT-SOUL
   ```

3. Create and activate a virtual environment:

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   If PowerShell blocks activation, you can call the environment's Python executable directly in the commands below.

4. Upgrade pip and install the application dependencies:

   ```powershell
   python -m pip install --upgrade pip
   python -m pip install -r requirements.txt
   ```

5. Start OSINT SOUL:

   ```powershell
   python main.py
   ```

   Or double-click `run.bat`.

### Startup options

By default, the application opens the startup verification screen and checks the core tools.

To open the main interface without running that startup verification:

```powershell
python main.py --skip-startup
```

Use this option only when you understand that missing or unconfigured tools may not be ready to run.

---

## Build the Windows executable

The repository includes a PowerShell build script and a batch launcher. From the project directory, run:

```powershell
.\build_exe.ps1
```

Or double-click `build_exe.bat`.

The build script creates the virtual environment and installs the development dependencies if needed, then runs PyInstaller using `osint_soul.spec`.

The executable is generated at:

```text
dist\OSINT-SOUL.exe
```

The external OSINT engines are downloaded separately at runtime; they are not all embedded in the executable.

---

## Run the tests

Install the development dependencies:

```powershell
python -m pip install -r requirements-dev.txt
```

Then run:

```powershell
$env:PYTHONPATH = "src"
python -m pytest -v
```

---

## Project structure

```text
OSINT-SOUL/
├── assets/
│   ├── icons/                 # SVG interface icons
│   ├── app_icon.ico           # Windows application icon
│   └── logo_osint.jpg         # Application logo
├── scripts/
│   └── generate_icon.py       # Icon generation helper
├── src/
│   └── osint_soul/
│       ├── tools/             # Core tool integrations
│       ├── ui/                # Main window, theme and widgets
│       │   └── views/         # Search, results, modules, settings...
│       ├── config.py          # Paths and application settings
│       ├── database.py        # SQLite storage
│       ├── detector.py        # Input-type detection
│       ├── exporters.py       # JSON, HTML and PDF export
│       ├── installer.py       # External tool installation
│       ├── marketplace_catalog.py
│       ├── tool_locator.py
│       └── workers.py         # Background tasks
├── tests/                     # Automated tests
├── main.py                    # Application entry point
├── requirements.txt           # Runtime dependencies
├── requirements-dev.txt       # Development and build dependencies
├── run.bat                    # Windows launcher
├── build_exe.ps1              # PyInstaller build script
├── build_exe.bat              # Build launcher
└── osint_soul.spec            # PyInstaller configuration
```

## Data storage

On Windows, OSINT SOUL stores writable application data under:

```text
%LOCALAPPDATA%\OSINT-SOUL\
```

The directory is organised into:

```text
OSINT-SOUL/
├── tools/       # Downloaded core and Marketplace tools
├── data/        # SQLite database and exported reports
├── logs/        # Installer and diagnostic logs
└── config/      # Tool manifest and configuration data
```

You can override the application-data location by setting the `OSINT_SOUL_HOME` environment variable before launching the application.

Example:

```powershell
$env:OSINT_SOUL_HOME = "D:\OSINT-SOUL-Data"
python main.py
```

The application does not need to add its downloaded tools to the global Windows `PATH`.

---

## Troubleshooting

| Problem | What to try |
| --- | --- |
| A core tool is missing | Open the startup verification screen and retry installation. |
| A download fails | Check your internet connection, retry later and inspect the installer log. |
| GitHub or a provider applies rate limits | Wait before retrying. Rate limits are imposed by external services and cannot be bypassed by OSINT SOUL. |
| A Marketplace tool does not launch | Check that it is installed, review its requirements and inspect the integrated terminal output. |
| WhatWeb does not run | Install Ruby for Windows and make sure it is available to the process. |
| The app cannot find a custom executable | Open Settings and check the configured executable path. |
| The application behaves unexpectedly | Review the logs under `%LOCALAPPDATA%\OSINT-SOUL\logs\`. |

For a reproducible bug report, include your Windows version, Python version (if running from source), the affected tool and the relevant error output. Remove personal data, tokens and API keys before sharing logs.

## Responsible use

OSINT SOUL is intended for **lawful, ethical and authorized research using publicly accessible information**.

- Only investigate accounts, domains, phone numbers, email addresses and systems when you have a legitimate reason and the required authorization.
- Do not use the application to stalk, harass, dox, threaten or discriminate against people.
- Do not attempt to bypass authentication, access controls, CAPTCHAs, paywalls or rate limits.
- Respect privacy laws, website terms of service, robots policies and the rate limits of external services.
- Treat results as leads, not proof. Automated matches can be incomplete, outdated or incorrect.

You are responsible for how you use this software and for complying with applicable laws.

## Third-party software and licenses

OSINT SOUL integrates independent open-source projects. Each project retains its own license, copyright and terms. Review the license and documentation of a tool before using or redistributing it. Installing a tool through the Marketplace does not make it part of OSINT SOUL or change its license.

The application uses, among other dependencies, PySide6, ReportLab, phonenumbers and Pillow. Refer to the relevant project pages for their current licensing terms.

## Contributing

Contributions, bug reports and suggestions are welcome.

1. Fork the repository.
2. Create a feature branch.
3. Make and test your changes.
4. Open a pull request with a clear description of the change.

For bugs, use the [GitHub Issues](https://github.com/exotic-devx/OSINT-SOUL/issues) page.

---

<p align="center">
  <strong>OSINT SOUL</strong><br>
  <sub>One workspace. Multiple intelligence tools. Responsible research.</sub>
</p>
