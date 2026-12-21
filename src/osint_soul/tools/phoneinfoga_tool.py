"""PhoneInfoga CLI adapter plus clearly labeled offline phonenumbers metadata."""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable
from typing import Any

from ..config import DEFAULT_MAX_SCAN_SECONDS, DEFAULT_PHONEINFOGA_TIMEOUT
from ..models import (
    ResultStatus,
    ScanOutcome,
    ScanProgressEvent,
    ScanStatus,
    SearchResult,
    ToolId,
)
from .base import BaseToolRunner, strip_ansi

_URL_RE = re.compile(r"(https?://\S+)")
_KV_RE = re.compile(r"^([A-Za-z][A-Za-z0-9 _\-/]{1,36}):\s+(.+)$")


def collect_local_phone_metadata(raw_number: str) -> list[SearchResult]:
    """Extract genuine offline structural metadata using Google's phonenumbers library.

    Clearly labeled as 'phonenumbers (local)' — never presented as PhoneInfoga output.
    """
    try:
        import phonenumbers  # type: ignore[import-untyped]
        from phonenumbers import carrier, geocoder, timezone  # type: ignore[import-untyped]
    except Exception:
        return []

    candidate = raw_number.strip()
    if not candidate.startswith("+"):
        digits = re.sub(r"\D", "", candidate)
        candidate = f"+{digits}" if digits else candidate

    try:
        parsed = phonenumbers.parse(candidate, None)
    except Exception as exc:
        return [
            SearchResult(
                platform="Number Parsing",
                status=ResultStatus.ERROR.value,
                source_tool="phonenumbers (local)",
                details=f"Could not parse '{raw_number}': {exc}. Include country code (e.g. +14155552671).",
                category="phone",
                confidence="error",
            )
        ]

    is_valid = phonenumbers.is_valid_number(parsed)
    is_possible = phonenumbers.is_possible_number(parsed)
    e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    intl = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
    region = phonenumbers.region_code_for_number(parsed) or "Unknown"
    location = geocoder.description_for_number(parsed, "en") or "Unknown"
    carrier_name = carrier.name_for_number(parsed, "en") or "Unavailable"
    tz_list = timezone.time_zones_for_number(parsed)
    tz_text = ", ".join(tz_list) if tz_list else "Unknown"

    num_type = phonenumbers.number_type(parsed)
    type_map = {
        phonenumbers.PhoneNumberType.MOBILE: "Mobile",
        phonenumbers.PhoneNumberType.FIXED_LINE: "Fixed line",
        phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE: "Fixed line or mobile",
        phonenumbers.PhoneNumberType.TOLL_FREE: "Toll-free",
        phonenumbers.PhoneNumberType.PREMIUM_RATE: "Premium rate",
        phonenumbers.PhoneNumberType.SHARED_COST: "Shared cost",
        phonenumbers.PhoneNumberType.VOIP: "VoIP",
        phonenumbers.PhoneNumberType.PERSONAL_NUMBER: "Personal number",
        phonenumbers.PhoneNumberType.PAGER: "Pager",
        phonenumbers.PhoneNumberType.UAN: "UAN",
        phonenumbers.PhoneNumberType.VOICEMAIL: "Voicemail",
    }
    type_label = type_map.get(num_type, "Unknown")

    return [
        SearchResult(
            platform="E.164 Format",
            status=ResultStatus.INFO.value,
            source_tool="phonenumbers (local)",
            details=f"{e164}  (International: {intl})",
            category="phone",
            confidence="info",
        ),
        SearchResult(
            platform="Validation",
            status=ResultStatus.INFO.value,
            source_tool="phonenumbers (local)",
            details=f"Valid: {'Yes' if is_valid else 'No'} • Possible: {'Yes' if is_possible else 'No'} • Type: {type_label}",
            category="phone",
            confidence="info",
        ),
        SearchResult(
            platform="Country & Region",
            status=ResultStatus.INFO.value,
            source_tool="phonenumbers (local)",
            details=f"Code: +{parsed.country_code} • Region: {region} • Area: {location}",
            category="phone",
            confidence="info",
        ),
        SearchResult(
            platform="Carrier (Offline DB)",
            status=ResultStatus.INFO.value,
            source_tool="phonenumbers (local)",
            details=carrier_name,
            category="phone",
            confidence="info",
        ),
        SearchResult(
            platform="Time Zone(s)",
            status=ResultStatus.INFO.value,
            source_tool="phonenumbers (local)",
            details=tz_text,
            category="phone",
            confidence="info",
        ),
    ]


def parse_phoneinfoga_output(lines: list[str]) -> list[SearchResult]:
    """Parse real PhoneInfoga CLI stdout lines (supports both JSON and text output)."""
    joined = "\n".join(strip_ansi(ln) for ln in lines).strip()
    if not joined:
        return []

    # Try JSON payload first if present
    if joined.startswith("{") and joined.endswith("}"):
        try:
            payload = json.loads(joined)
            return _results_from_json(payload)
        except json.JSONDecodeError:
            pass

    results: list[SearchResult] = []
    current_scanner = "PhoneInfoga"
    for raw in lines:
        clean = strip_ansi(raw).strip()
        if not clean:
            continue
        if clean.lower().startswith("results for "):
            current_scanner = clean[12:].strip().title()
            continue
        if clean.startswith("---") or clean.startswith("==="):
            continue

        url_match = _URL_RE.search(clean)
        if url_match:
            url = url_match.group(1).rstrip(").,")
            label = clean.replace(url_match.group(1), "").strip(" :-•|") or current_scanner
            results.append(
                SearchResult(
                    platform=label[:80],
                    status=ResultStatus.FOUND.value,
                    source_tool="PhoneInfoga",
                    url=url,
                    details=f"Scanner: {current_scanner}",
                    category="phone",
                    confidence="verified",
                    raw_data=clean,
                )
            )
            continue

        kv_match = _KV_RE.match(clean)
        if kv_match:
            key, val = kv_match.group(1).strip(), kv_match.group(2).strip()
            results.append(
                SearchResult(
                    platform=key,
                    status=ResultStatus.INFO.value,
                    source_tool="PhoneInfoga",
                    details=val,
                    category="phone",
                    confidence="info",
                    raw_data=clean,
                )
            )
    return results


def _results_from_json(payload: Any, prefix: str = "") -> list[SearchResult]:
    results: list[SearchResult] = []
    if isinstance(payload, dict):
        for k, v in payload.items():
            label = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, (dict, list)):
                results.extend(_results_from_json(v, label))
            elif v not in (None, "", []):
                val_str = str(v)
                is_url = val_str.startswith("http://") or val_str.startswith("https://")
                results.append(
                    SearchResult(
                        platform=label,
                        status=ResultStatus.FOUND.value if is_url else ResultStatus.INFO.value,
                        source_tool="PhoneInfoga",
                        url=val_str if is_url else "",
                        details="" if is_url else val_str,
                        category="phone",
                        confidence="verified" if is_url else "info",
                        raw_data=f"{label}: {val_str}",
                    )
                )
    elif isinstance(payload, list):
        for idx, item in enumerate(payload):
            results.extend(_results_from_json(item, f"{prefix}[{idx}]"))
    return results


class PhoneInfogaTool(BaseToolRunner):
    tool_id = ToolId.PHONEINFOGA
    display_name = "PhoneInfoga"

    def run(
        self,
        target: str,
        executable_path: str,
        settings: dict[str, Any],
        cancel_event: threading.Event,
        on_result: Callable[[SearchResult], None],
        on_progress: Callable[[ScanProgressEvent], None],
    ) -> ScanOutcome:
        number = target.strip()
        enable_local = bool(settings.get("phone_enable_local_metadata", True))
        timeout_sec = max(10, int(settings.get("phoneinfoga_timeout", DEFAULT_PHONEINFOGA_TIMEOUT)))
        max_seconds = max(30, min(timeout_sec * 4, int(settings.get("max_scan_seconds", DEFAULT_MAX_SCAN_SECONDS))))

        results: list[SearchResult] = []

        # If PhoneInfoga binary is missing, never fake PhoneInfoga output.
        if not executable_path:
            if enable_local:
                on_progress(
                    ScanProgressEvent(
                        message="PhoneInfoga not installed — running offline phonenumbers metadata...",
                        checked_count=0,
                        found_count=0,
                        percent=50,
                    )
                )
                local_rows = collect_local_phone_metadata(number)
                for row in local_rows:
                    results.append(row)
                    on_result(row)
                return ScanOutcome(
                    status=ScanStatus.PARTIAL,
                    results=results,
                    summary=(
                        "PhoneInfoga binary is not installed. Showing offline structural metadata "
                        "from Google's phonenumbers library only (not PhoneInfoga scan results)."
                    ),
                    error_message=(
                        "PhoneInfoga is not installed. Install phoneinfoga.exe and set its path in Settings "
                        "to enable full PhoneInfoga intelligence scans."
                    ),
                )
            return ScanOutcome(
                status=ScanStatus.FAILED,
                results=[],
                summary="PhoneInfoga is not installed.",
                error_message=(
                    "PhoneInfoga executable not found. Download phoneinfoga.exe from "
                    "https://github.com/sundowndev/phoneinfoga/releases and configure it in Settings."
                ),
            )

        # Optionally emit offline metadata first for instant context
        if enable_local:
            for row in collect_local_phone_metadata(number):
                results.append(row)
                on_result(row)

        on_progress(
            ScanProgressEvent(
                message=f"Running PhoneInfoga scan for '{number}'...",
                checked_count=len(results),
                found_count=0,
                percent=None,
            )
        )

        cmd = [executable_path, "scan", "-n", number]
        collected_lines: list[str] = []

        def _handle_line(line: str) -> None:
            collected_lines.append(line)
            on_progress(
                ScanProgressEvent(
                    message=f"PhoneInfoga: {line[:100]}",
                    checked_count=len(collected_lines),
                    found_count=0,
                    percent=None,
                )
            )

        rc, cancelled, timed_out, tail = self._stream_command(
            cmd,
            cwd=None,
            cancel_event=cancel_event,
            max_seconds=max_seconds,
            on_line=_handle_line,
        )

        if cancelled:
            return ScanOutcome(
                status=ScanStatus.CANCELLED,
                results=results,
                summary="PhoneInfoga scan cancelled.",
                command_display=" ".join(cmd),
            )

        parsed_rows = parse_phoneinfoga_output(collected_lines)
        found_count = 0
        for row in parsed_rows:
            results.append(row)
            if row.status == ResultStatus.FOUND.value:
                found_count += 1
            on_result(row)

        if timed_out:
            return ScanOutcome(
                status=ScanStatus.PARTIAL,
                results=results,
                summary=f"PhoneInfoga reached time limit ({max_seconds}s).",
                error_message=f"PhoneInfoga timed out after {max_seconds} seconds.",
                command_display=" ".join(cmd),
            )

        if rc != 0 and not parsed_rows:
            err = tail[-1] if tail else f"PhoneInfoga exited with code {rc}."
            return ScanOutcome(
                status=ScanStatus.PARTIAL if results else ScanStatus.FAILED,
                results=results,
                summary="PhoneInfoga returned an error.",
                error_message=err,
                command_display=" ".join(cmd),
            )

        return ScanOutcome(
            status=ScanStatus.COMPLETED,
            results=results,
            summary=(
                f"PhoneInfoga completed for '{number}': "
                f"{len(parsed_rows)} PhoneInfoga entries ({found_count} links)."
            ),
            command_display=" ".join(cmd),
        )
