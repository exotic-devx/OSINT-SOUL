"""Official Marketplace catalog of 10 additional real OSINT tools."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .config import TOOLS_DIR

MARKETPLACE_ROOT = TOOLS_DIR / "marketplace"
MARKETPLACE_ROOT.mkdir(parents=True, exist_ok=True)

MARKETPLACE_CATEGORIES = [
    "All Categories",
    "Username Intelligence",
    "Email Intelligence",
    "Phone Intelligence",
    "Domain Intelligence",
    "Network Intelligence",
    "Website Analysis",
    "Metadata Analysis",
]


@dataclass(frozen=True)
class MarketplaceToolSpec:
    tool_id: str
    name: str
    category: str
    description: str
    developer: str
    repo_url: str
    icon_name: str
    install_kind: str  # "pypi_venv" | "github_release_zip" | "github_release_targz" | "github_source_venv" | "github_source_ruby"
    executable_name: str
    source_id: str  # PyPI package name OR GitHub "owner/repo"
    asset_patterns: tuple[str, ...] = ()  # Substrings matching Windows x64 archive asset
    verify_args: tuple[str, ...] = ("--help",)
    templates: tuple[tuple[str, str], ...] = ()  # (label, arg_template)
    license_name: str = "Open Source"
    notes: str = ""
    fallback_download_url: str = ""
    expected_size_hint: str = ""

    @property
    def install_dir(self) -> Path:
        return MARKETPLACE_ROOT / self.tool_id


MARKETPLACE_CATALOG: list[MarketplaceToolSpec] = [
    MarketplaceToolSpec(
        tool_id="maigret",
        name="Maigret",
        category="Username Intelligence",
        description="Advanced username OSINT across 3,000+ public websites with profile metadata parsing and HTML/PDF report support.",
        developer="soxoj",
        repo_url="https://github.com/soxoj/maigret",
        icon_name="user",
        install_kind="pypi_venv",
        executable_name="maigret.exe",
        source_id="maigret",
        verify_args=("--version",),
        templates=(
            ("Search username (top 50 sites)", "{target} --top-sites 50 --no-progressbar"),
            ("Search username (HTML report)", "{target} --top-sites 100 --html"),
            ("Show help", "--help"),
        ),
        license_name="MIT License",
        expected_size_hint="~25 MB (Python env)",
    ),
    MarketplaceToolSpec(
        tool_id="theharvester",
        name="theHarvester",
        category="Email Intelligence",
        description="Public email, subdomain, host, and infrastructure intelligence gathering from open search engines and certificates.",
        developer="laramies",
        repo_url="https://github.com/laramies/theHarvester",
        icon_name="mail",
        install_kind="pypi_venv",
        executable_name="theHarvester.exe",
        source_id="theHarvester",
        verify_args=("-h",),
        templates=(
            ("Passive domain scan (crt.sh)", "-d example.com -b crtsh"),
            ("DNS / Certspotter lookup", "-d example.com -b certspotter,crtsh"),
            ("Show help", "-h"),
        ),
        license_name="GPL-2.0 License",
        expected_size_hint="~35 MB (Python env)",
    ),
    MarketplaceToolSpec(
        tool_id="spiderfoot",
        name="SpiderFoot",
        category="Network Intelligence",
        description="Automated OSINT collection and correlation engine covering domains, IPs, emails, usernames, and public threat feeds.",
        developer="smicallef",
        repo_url="https://github.com/smicallef/spiderfoot",
        icon_name="modules",
        install_kind="github_source_venv",
        executable_name="sf.py",
        source_id="smicallef/spiderfoot",
        verify_args=("-h",),
        templates=(
            ("Scan domain (all passive)", "-s example.com -t DOMAIN_NAME,INTERNET_NAME -q"),
            ("Start local Web UI (127.0.0.1:5001)", "-l 127.0.0.1:5001"),
            ("List modules", "-M"),
        ),
        license_name="MIT License",
        expected_size_hint="~45 MB (Python env)",
    ),
    MarketplaceToolSpec(
        tool_id="amass",
        name="Amass",
        category="Domain Intelligence",
        description="OWASP attack surface mapping and passive asset discovery using open data sources and certificate transparency.",
        developer="owasp-amass",
        repo_url="https://github.com/owasp-amass/amass",
        icon_name="auto_detect",
        install_kind="github_release_zip",
        executable_name="amass.exe",
        source_id="owasp-amass/amass",
        asset_patterns=("windows_amd64.zip", "windows_x86_64.zip", "windows-amd64.zip"),
        verify_args=("-version",),
        templates=(
            ("Passive subdomain enum", "enum -passive -d example.com"),
            ("Intel ASN/domain lookup", "intel -d example.com"),
            ("Show version", "-version"),
        ),
        license_name="Apache-2.0 License",
        expected_size_hint="~25-40 MB",
    ),
    MarketplaceToolSpec(
        tool_id="subfinder",
        name="Subfinder",
        category="Domain Intelligence",
        description="Fast passive subdomain discovery tool using curated public APIs and certificate sources.",
        developer="projectdiscovery",
        repo_url="https://github.com/projectdiscovery/subfinder",
        icon_name="search",
        install_kind="github_release_zip",
        executable_name="subfinder.exe",
        source_id="projectdiscovery/subfinder",
        asset_patterns=("windows_amd64.zip", "windows_x86_64.zip"),
        verify_args=("-version",),
        templates=(
            ("Passive subdomains", "-d example.com -silent"),
            ("Verbose discovery", "-d example.com -v"),
            ("Show version", "-version"),
        ),
        license_name="MIT License",
        expected_size_hint="~12 MB",
    ),
    MarketplaceToolSpec(
        tool_id="findomain",
        name="Findomain",
        category="Domain Intelligence",
        description="Cross-platform high-speed domain and subdomain enumerator powered by certificate transparency logs.",
        developer="Findomain",
        repo_url="https://github.com/Findomain/Findomain",
        icon_name="search",
        install_kind="github_release_zip",
        executable_name="findomain.exe",
        source_id="Findomain/Findomain",
        asset_patterns=("windows.zip", "windows-x86_64.zip", "win64.zip"),
        verify_args=("--version",),
        templates=(
            ("Find subdomains", "-t example.com"),
            ("Quiet output", "-t example.com -q"),
            ("Show version", "--version"),
        ),
        license_name="GPL-3.0 License",
        expected_size_hint="~6 MB",
    ),
    MarketplaceToolSpec(
        tool_id="dnsx",
        name="dnsx",
        category="Network Intelligence",
        description="Fast and multi-purpose DNS toolkit for querying A, AAAA, MX, NS, TXT, and CNAME records safely.",
        developer="projectdiscovery",
        repo_url="https://github.com/projectdiscovery/dnsx",
        icon_name="shield",
        install_kind="github_release_zip",
        executable_name="dnsx.exe",
        source_id="projectdiscovery/dnsx",
        asset_patterns=("windows_amd64.zip", "windows_x86_64.zip"),
        verify_args=("-version",),
        templates=(
            ("Query A & CNAME records", "-d example.com -a -cname -resp"),
            ("Query MX & TXT records", "-d example.com -mx -txt -resp"),
            ("Show version", "-version"),
        ),
        license_name="MIT License",
        expected_size_hint="~10 MB",
    ),
    MarketplaceToolSpec(
        tool_id="httpx",
        name="httpx",
        category="Website Analysis",
        description="ProjectDiscovery HTTP toolkit for probing web servers, status codes, titles, and public TLS metadata.",
        developer="projectdiscovery",
        repo_url="https://github.com/projectdiscovery/httpx",
        icon_name="external_link",
        install_kind="github_release_zip",
        executable_name="httpx.exe",
        source_id="projectdiscovery/httpx",
        asset_patterns=("windows_amd64.zip", "windows_x86_64.zip"),
        verify_args=("-version",),
        templates=(
            ("Probe single host", "-u https://example.com -title -status-code -tech-detect"),
            ("Inspect headers & IP", "-u https://example.com -ip -server -status-code"),
            ("Show version", "-version"),
        ),
        license_name="MIT License",
        expected_size_hint="~16 MB",
    ),
    MarketplaceToolSpec(
        tool_id="whatweb",
        name="WhatWeb",
        category="Website Analysis",
        description="Website technology fingerprinting scanner identifying CMS, frameworks, web servers, and public scripts.",
        developer="urbanadventurer",
        repo_url="https://github.com/urbanadventurer/WhatWeb",
        icon_name="results",
        install_kind="github_source_ruby",
        executable_name="whatweb",
        source_id="urbanadventurer/WhatWeb",
        verify_args=("--version",),
        templates=(
            ("Standard scan", "https://example.com"),
            ("Verbose technology report", "-v https://example.com"),
            ("Show version", "--version"),
        ),
        license_name="GPL-2.0 License",
        notes="Requires Ruby installed on Windows to execute whatweb directly.",
        expected_size_hint="~4 MB (source archive)",
    ),
    MarketplaceToolSpec(
        tool_id="exiftool",
        name="ExifTool",
        category="Metadata Analysis",
        description="Industry-standard metadata reader for images, PDFs, Office files, audio, and video assets.",
        developer="Phil Harvey / exiftool",
        repo_url="https://github.com/exiftool/exiftool",
        icon_name="folder",
        install_kind="github_release_zip",
        executable_name="exiftool.exe",
        source_id="oliverbetz/ExifTool_for_Windows",
        asset_patterns=("windows", "exiftool", ".zip"),
        verify_args=("-ver",),
        templates=(
            ("Extract all metadata", "C:\\path\\to\\file.jpg"),
            ("Export metadata as JSON", "-j C:\\path\\to\\file.jpg"),
            ("Show version", "-ver"),
        ),
        license_name="Artistic-1.0 / GPL-1.0+",
        notes="Uses the official Windows packaging maintained by Oliver Betz (GitHub Releases).",
        expected_size_hint="~8 MB",
    ),
]


def get_marketplace_spec(tool_id: str) -> MarketplaceToolSpec | None:
    tid = (tool_id or "").strip().lower()
    for spec in MARKETPLACE_CATALOG:
        if spec.tool_id == tid:
            return spec
    return None
