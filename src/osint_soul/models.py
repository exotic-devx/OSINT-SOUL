"""Core domain models and enumerations for OSINT SOUL."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class InputType(str, Enum):
    USERNAME = "username"
    EMAIL = "email"
    PHONE = "phone"
    UNKNOWN = "unknown"


class ToolId(str, Enum):
    SHERLOCK = "sherlock"
    HOLEHE = "holehe"
    PHONEINFOGA = "phoneinfoga"


class ScanStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"
    PARTIAL = "partial"


class ResultStatus(str, Enum):
    FOUND = "found"
    NOT_FOUND = "not_found"
    INFO = "info"
    RATE_LIMITED = "rate_limited"
    ERROR = "error"


class ToolAvailability(str, Enum):
    READY = "ready"
    NOT_INSTALLED = "not_installed"
    ERROR = "error"


@dataclass
class DetectionResult:
    raw_query: str
    normalized_query: str
    detected_type: InputType
    confidence: str  # "high", "medium", "low"
    reason: str
    recommended_module: ToolId | None


@dataclass
class SearchResult:
    platform: str
    status: str  # ResultStatus value
    source_tool: str
    url: str = ""
    details: str = ""
    category: str = ""
    confidence: str = "verified"  # verified | info | limited | error
    found_at: str = field(default_factory=utc_now_iso)
    raw_data: str = ""
    id: int | None = None
    scan_id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScanRecord:
    query: str
    normalized_query: str
    input_type: str
    module: str
    status: str
    started_at: str = field(default_factory=utc_now_iso)
    finished_at: str = ""
    duration_seconds: float = 0.0
    total_results: int = 0
    found_count: int = 0
    summary: str = ""
    error_message: str = ""
    is_saved: bool = False
    id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ToolInfo:
    tool_id: ToolId
    display_name: str
    description: str
    input_type: InputType
    availability: ToolAvailability
    executable_path: str = ""
    version: str = ""
    latest_version: str = ""
    install_dir: str = ""
    update_status: str = "unknown"  # up_to_date | update_available | not_installed | unknown
    source_type: str = ""  # portable | custom | system
    license_name: str = ""
    homepage: str = ""
    status_message: str = ""
    install_hint: str = ""
    notes: str = ""


@dataclass
class InstallProgressEvent:
    tool_id: ToolId | None
    stage: str  # checking | downloading | verifying | extracting | installing | ready | error
    message: str
    percent: int | None = None
    bytes_done: int = 0
    bytes_total: int = 0


@dataclass
class InstallResult:
    tool_id: ToolId
    success: bool
    action: str  # install | update | repair | reinstall
    installed_version: str = ""
    executable_path: str = ""
    install_dir: str = ""
    message: str = ""
    error_detail: str = ""


@dataclass
class ScanProgressEvent:
    message: str
    checked_count: int = 0
    found_count: int = 0
    percent: int | None = None  # None means indeterminate


@dataclass
class ScanOutcome:
    status: ScanStatus
    results: list[SearchResult] = field(default_factory=list)
    summary: str = ""
    error_message: str = ""
    tool_version: str = ""
    command_display: str = ""
