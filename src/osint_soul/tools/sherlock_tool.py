"""Sherlock CLI adapter and real output parser."""

from __future__ import annotations

import csv
import re
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..config import DEFAULT_MAX_SCAN_SECONDS, DEFAULT_SHERLOCK_TIMEOUT, MAX_RESULT_ROWS_PER_SCAN
from ..models import (
    ResultStatus,
    ScanOutcome,
    ScanProgressEvent,
    ScanStatus,
    SearchResult,
    ToolId,
)
from .base import BaseToolRunner, strip_ansi

# Matches: "[+] GitHub: https://github.com/octocat"
_FOUND_RE = re.compile(r"^\[\+\]\s+([^:]+):\s+(https?://\S+)")
# Matches: "[-] GitHub: Not Found!"
_NOT_FOUND_RE = re.compile(r"^\[-\]\s+([^:]+):\s*(.+)$")


def parse_sherlock_line(line: str) -> SearchResult | None:
    """Parse a single stdout line produced by Sherlock CLI."""
    clean = strip_ansi(line).strip()
    if not clean:
        return None

    m_found = _FOUND_RE.match(clean)
    if m_found:
        platform = m_found.group(1).strip()
        url = m_found.group(2).strip()
        return SearchResult(
            platform=platform,
            status=ResultStatus.FOUND.value,
            source_tool="Sherlock",
            url=url,
            details="Public profile URL matched",
            category="social",
            confidence="verified",
            raw_data=clean,
        )

    m_not = _NOT_FOUND_RE.match(clean)
    if m_not:
        platform = m_not.group(1).strip()
        detail = m_not.group(2).strip()
        is_error = "error" in detail.lower() or "blocked" in detail.lower()
        return SearchResult(
            platform=platform,
            status=ResultStatus.ERROR.value if is_error else ResultStatus.NOT_FOUND.value,
            source_tool="Sherlock",
            url="",
            details=detail,
            category="social",
            confidence="error" if is_error else "verified",
            raw_data=clean,
        )
    return None


def parse_sherlock_csv(csv_path: Path) -> list[SearchResult]:
    """Parse optional Sherlock CSV export for extra response metadata."""
    results: list[SearchResult] = []
    if not csv_path.is_file():
        return results
    with csv_path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            name = (row.get("name") or "").strip()
            exists = (row.get("exists") or "").strip().lower()
            url_user = (row.get("url_user") or "").strip()
            http_status = (row.get("http_status") or "").strip()
            response_time = (row.get("response_time_s") or "").strip()
            if not name:
                continue
            detail_parts = []
            if http_status:
                detail_parts.append(f"HTTP {http_status}")
            if response_time:
                detail_parts.append(f"{response_time}s")
            detail = " • ".join(detail_parts) or exists
            if exists == "claimed":
                status = ResultStatus.FOUND.value
                confidence = "verified"
            elif exists == "available":
                status = ResultStatus.NOT_FOUND.value
                confidence = "verified"
            else:
                status = ResultStatus.ERROR.value
                confidence = "error"
            results.append(
                SearchResult(
                    platform=name,
                    status=status,
                    source_tool="Sherlock",
                    url=url_user if status == ResultStatus.FOUND.value else "",
                    details=detail,
                    category="social",
                    confidence=confidence,
                    raw_data=str(dict(row)),
                )
            )
    return results


class SherlockTool(BaseToolRunner):
    tool_id = ToolId.SHERLOCK
    display_name = "Sherlock"

    def run(
        self,
        target: str,
        executable_path: str,
        settings: dict[str, Any],
        cancel_event: threading.Event,
        on_result: Callable[[SearchResult], None],
        on_progress: Callable[[ScanProgressEvent], None],
    ) -> ScanOutcome:
        username = target.strip().lstrip("@")
        timeout_sec = max(5, int(settings.get("sherlock_timeout", DEFAULT_SHERLOCK_TIMEOUT)))
        max_seconds = max(30, int(settings.get("max_scan_seconds", DEFAULT_MAX_SCAN_SECONDS)))
        use_local = bool(settings.get("sherlock_local_data", False))
        include_nsfw = bool(settings.get("sherlock_include_nsfw", False))
        proxy = str(settings.get("proxy_url", "") or "").strip()

        results: list[SearchResult] = []
        seen_keys: set[tuple[str, str]] = set()
        found_count = 0
        checked_count = 0

        with tempfile.TemporaryDirectory(prefix="osint_soul_sherlock_") as tmp_dir:
            out_txt = Path(tmp_dir) / "sherlock_out.txt"
            cmd = [
                executable_path,
                username,
                "--print-found",
                "--no-color",
                "--timeout",
                str(timeout_sec),
                "--output",
                str(out_txt),
            ]
            if use_local:
                cmd.append("--local")
            if include_nsfw:
                cmd.append("--nsfw")
            if proxy:
                cmd.extend(["--proxy", proxy])

            on_progress(
                ScanProgressEvent(
                    message=f"Starting Sherlock scan for '{username}'...",
                    checked_count=0,
                    found_count=0,
                    percent=None,
                )
            )

            def _handle_line(line: str) -> None:
                nonlocal found_count, checked_count
                parsed = parse_sherlock_line(line)
                if parsed is not None:
                    checked_count += 1
                    key = (parsed.platform.lower(), parsed.url.lower())
                    if key not in seen_keys and len(results) < MAX_RESULT_ROWS_PER_SCAN:
                        seen_keys.add(key)
                        results.append(parsed)
                        if parsed.status == ResultStatus.FOUND.value:
                            found_count += 1
                        on_result(parsed)
                    on_progress(
                        ScanProgressEvent(
                            message=f"Sherlock: {parsed.platform} ({found_count} found)",
                            checked_count=checked_count,
                            found_count=found_count,
                            percent=None,
                        )
                    )
                elif "checking username" in line.lower() or "search completed" in line.lower():
                    on_progress(
                        ScanProgressEvent(
                            message=line[:120],
                            checked_count=checked_count,
                            found_count=found_count,
                            percent=None,
                        )
                    )

            rc, cancelled, timed_out, tail = self._stream_command(
                cmd,
                cwd=tmp_dir,
                cancel_event=cancel_event,
                max_seconds=max_seconds,
                on_line=_handle_line,
            )

        if cancelled:
            return ScanOutcome(
                status=ScanStatus.CANCELLED,
                results=results,
                summary=f"Sherlock scan cancelled. Kept {found_count} found profile(s).",
                command_display=" ".join(cmd[:6]) + " ...",
            )

        if timed_out:
            return ScanOutcome(
                status=ScanStatus.PARTIAL if results else ScanStatus.FAILED,
                results=results,
                summary=f"Sherlock reached time limit ({max_seconds}s). Found {found_count} profile(s).",
                error_message=f"Scan timed out after {max_seconds} seconds.",
                command_display=" ".join(cmd[:6]) + " ...",
            )

        if rc != 0 and not results:
            err = tail[-1] if tail else f"Sherlock exited with status code {rc}."
            return ScanOutcome(
                status=ScanStatus.FAILED,
                results=results,
                summary="Sherlock scan failed.",
                error_message=err,
                command_display=" ".join(cmd[:6]) + " ...",
            )

        summary = (
            f"Sherlock completed for '{username}': {found_count} public profile(s) found."
            if found_count
            else f"Sherlock completed for '{username}': no matching public profiles found."
        )
        return ScanOutcome(
            status=ScanStatus.COMPLETED,
            results=results,
            summary=summary,
            command_display=" ".join(cmd[:6]) + " ...",
        )
