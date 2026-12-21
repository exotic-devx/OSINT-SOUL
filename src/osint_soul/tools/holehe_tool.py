"""Holehe CLI adapter with real CSV + stdout parsing and root-cause timeout fix.

Root cause of previous empty Holehe results inside OSINT SOUL:
1. Holehe v1.61 defines `-T / --timeout` in argparse WITHOUT `type=int`.
   Passing `-T 10` makes `args.timeout` a string `"10"`, causing `httpx` to raise
   `TypeError: unsupported operand type(s) for +: 'float' and 'str'` on every
   request. `launch_module` catches all exceptions and marks sites `rateLimit=True`,
   so `--only-used` hid 119/121 sites and returned zero results.
2. Defaulting `-NP` (`--no-password-recovery`) to True skipped Adobe, Mail.ru,
   Odnoklassniki, and Samsung modules that work when run directly in terminal.
"""

from __future__ import annotations

import csv
import re
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..config import DEFAULT_MAX_SCAN_SECONDS, MAX_RESULT_ROWS_PER_SCAN
from ..models import (
    ResultStatus,
    ScanOutcome,
    ScanProgressEvent,
    ScanStatus,
    SearchResult,
    ToolId,
)
from .base import BaseToolRunner, strip_ansi

# Matches Holehe v1.61 stdout lines like:
#   "[+] twitter.com"
#   "[+] example.com recovery@mail.com / +123456"
#   "[-] github.com"
#   "[x] instagram.com"
_HOLEHE_LINE_RE = re.compile(r"^\[([+\-x!])\]\s+(\S+)(.*)$")

# Legend / non-site tokens
_IGNORE_TOKENS = {
    "email",
    "used",
    "not",
    "rate",
    "limited",
    "error",
    "twitter",
    "github",
    "websites",
    "checked",
}

_CHECKED_SUMMARY_RE = re.compile(r"(\d+)\s+websites\s+checked\s+in\s+([\d.]+)\s+seconds", re.IGNORECASE)


def _normalize_domain_url(domain: str) -> str:
    clean = (domain or "").strip().rstrip(",;:")
    if clean.startswith("http://") or clean.startswith("https://"):
        return clean
    if "." in clean and " " not in clean:
        return f"https://{clean}"
    return ""


def parse_holehe_line(line: str) -> SearchResult | None:
    """Parse a single stdout line produced by Holehe CLI."""
    clean = strip_ansi(line).strip()
    if not clean:
        return None
    low = clean.lower()
    # Skip legend line: "[+] Email used, [-] Email not used, [x] Rate limit"
    if "email used" in low or "email not used" in low or ("rate limit" in low and "," in clean):
        return None
    if "websites checked" in low or ("seconds" in low and low.startswith("[")):
        return None
    if low.startswith("twitter :") or low.startswith("github :") or low.startswith("for btc donations"):
        return None
    if low.startswith("all results have been exported"):
        return None

    m = _HOLEHE_LINE_RE.match(clean)
    if not m:
        return None
    symbol, target_token, extra = m.group(1), m.group(2).strip(), m.group(3).strip()
    if "." not in target_token and target_token.lower() in _IGNORE_TOKENS:
        return None
    if target_token.lower() in {"twitter:", "note:", "please"}:
        return None

    extra_clean = extra.lstrip(" -/:|").strip()
    url = _normalize_domain_url(target_token)

    if symbol == "+":
        return SearchResult(
            platform=target_token,
            status=ResultStatus.FOUND.value,
            source_tool="Holehe",
            url=url,
            details=extra_clean or "Email registered on service",
            category="email",
            confidence="verified",
            raw_data=clean,
        )
    if symbol == "-":
        return SearchResult(
            platform=target_token,
            status=ResultStatus.NOT_FOUND.value,
            source_tool="Holehe",
            url=url,
            details=extra_clean or "Email not registered",
            category="email",
            confidence="verified",
            raw_data=clean,
        )
    return SearchResult(
        platform=target_token,
        status=ResultStatus.RATE_LIMITED.value if symbol == "x" else ResultStatus.ERROR.value,
        source_tool="Holehe",
        url=url,
        details=extra_clean or "Rate limited or unavailable",
        category="email",
        confidence="limited",
        raw_data=clean,
    )


def parse_holehe_csv(csv_path: Path) -> list[SearchResult]:
    """Parse Holehe's authoritative `-C` CSV export."""
    results: list[SearchResult] = []
    if not csv_path.is_file():
        return results
    with csv_path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            name = (row.get("name") or "").strip()
            domain = (row.get("domain") or name).strip()
            exists = str(row.get("exists") or "").strip().lower()
            rate_limit = str(row.get("rateLimit") or "").strip().lower()
            email_recovery = (row.get("emailrecovery") or "").strip()
            phone_number = (row.get("phoneNumber") or "").strip()
            others = (row.get("others") or "").strip()
            if not name and not domain:
                continue

            details: list[str] = []
            if email_recovery and email_recovery.lower() != "none":
                details.append(f"Recovery email: {email_recovery}")
            if phone_number and phone_number.lower() != "none":
                details.append(f"Recovery phone: {phone_number}")
            if others and others.lower() != "none":
                details.append(others[:160])

            if exists == "true":
                status = ResultStatus.FOUND.value
                confidence = "verified"
                detail_str = " • ".join(details) or "Email registered on service"
            elif rate_limit == "true":
                status = ResultStatus.RATE_LIMITED.value
                confidence = "limited"
                detail_str = "Rate limited or unavailable"
            elif exists == "false":
                status = ResultStatus.NOT_FOUND.value
                confidence = "verified"
                detail_str = "Email not registered"
            else:
                status = ResultStatus.ERROR.value
                confidence = "error"
                detail_str = "Unexpected response from module"

            results.append(
                SearchResult(
                    platform=domain or name,
                    status=status,
                    source_tool="Holehe",
                    url=_normalize_domain_url(domain or name),
                    details=detail_str,
                    category="email",
                    confidence=confidence,
                    raw_data=str(dict(row)),
                )
            )
    return results


class HoleheTool(BaseToolRunner):
    tool_id = ToolId.HOLEHE
    display_name = "Holehe"

    def run(
        self,
        target: str,
        executable_path: str,
        settings: dict[str, Any],
        cancel_event: threading.Event,
        on_result: Callable[[SearchResult], None],
        on_progress: Callable[[ScanProgressEvent], None],
    ) -> ScanOutcome:
        email = target.strip().lower()
        max_seconds = max(30, int(settings.get("max_scan_seconds", DEFAULT_MAX_SCAN_SECONDS)))
        only_used = bool(settings.get("holehe_only_used", True))
        no_recovery = bool(settings.get("holehe_no_password_recovery", False))

        # IMPORTANT: Do NOT pass `-T <value>` to holehe v1.61 because its argparse
        # stores timeout as a string, breaking httpx timeout calculations on every site.
        # Use `-C` to obtain structured CSV output alongside live stdout parsing.
        cmd = [
            executable_path,
            email,
            "--no-color",
            "--no-clear",
            "-C",
        ]
        if only_used:
            cmd.append("--only-used")
        if no_recovery:
            cmd.append("-NP")

        stream_results: list[SearchResult] = []
        seen_keys: set[str] = set()
        raw_lines: list[str] = []
        found_count = 0
        checked_count = 0
        websites_checked = 0

        on_progress(
            ScanProgressEvent(
                message=f"Starting Holehe scan for '{email}'...",
                checked_count=0,
                found_count=0,
                percent=None,
            )
        )

        def _handle_line(line: str) -> None:
            nonlocal found_count, checked_count, websites_checked
            raw_lines.append(line)
            if len(raw_lines) > 500:
                raw_lines.pop(0)

            summary_match = _CHECKED_SUMMARY_RE.search(line)
            if summary_match:
                websites_checked = int(summary_match.group(1))
                on_progress(
                    ScanProgressEvent(
                        message=f"Holehe checked {websites_checked} websites...",
                        checked_count=websites_checked,
                        found_count=found_count,
                        percent=100,
                    )
                )
                return

            parsed = parse_holehe_line(line)
            if parsed is not None:
                checked_count += 1
                key = f"{parsed.platform.lower()}|{parsed.status}"
                if key not in seen_keys and len(stream_results) < MAX_RESULT_ROWS_PER_SCAN:
                    seen_keys.add(key)
                    stream_results.append(parsed)
                    if parsed.status == ResultStatus.FOUND.value:
                        found_count += 1
                    on_result(parsed)
                on_progress(
                    ScanProgressEvent(
                        message=f"Holehe: {parsed.platform} ({found_count} found)",
                        checked_count=checked_count,
                        found_count=found_count,
                        percent=None,
                    )
                )

        csv_results: list[SearchResult] = []
        with tempfile.TemporaryDirectory(prefix="osint_soul_holehe_") as tmp_dir:
            rc, cancelled, timed_out, tail = self._stream_command(
                cmd,
                cwd=tmp_dir,
                cancel_event=cancel_event,
                max_seconds=max_seconds,
                on_line=_handle_line,
            )
            if not cancelled:
                csv_files = sorted(Path(tmp_dir).glob("holehe_*_results.csv"))
                if csv_files:
                    try:
                        csv_results = parse_holehe_csv(csv_files[-1])
                    except OSError:
                        csv_results = []

        if cancelled:
            return ScanOutcome(
                status=ScanStatus.CANCELLED,
                results=stream_results,
                summary=f"Holehe scan cancelled. Kept {found_count} registered service(s).",
                command_display=" ".join(cmd),
            )

        if timed_out:
            return ScanOutcome(
                status=ScanStatus.PARTIAL if stream_results else ScanStatus.FAILED,
                results=stream_results,
                summary=f"Holehe reached time limit ({max_seconds}s). Found {found_count} service(s).",
                error_message=f"Scan timed out after {max_seconds} seconds.",
                command_display=" ".join(cmd),
            )

        # Prefer authoritative CSV results when available
        final_results: list[SearchResult] = []
        if csv_results:
            if only_used:
                # Always keep found entries; include rate-limited/errors if no found entries
                # so users can see diagnostics instead of falsely assuming "no accounts exist".
                used_rows = [r for r in csv_results if r.status == ResultStatus.FOUND.value]
                if used_rows:
                    final_results = used_rows
                else:
                    final_results = [
                        r for r in csv_results if r.status != ResultStatus.NOT_FOUND.value
                    ]
            else:
                final_results = csv_results

            # Emit any found rows not already streamed from stdout
            streamed_platforms = {
                (r.platform.lower(), r.status) for r in stream_results
            }
            for row in final_results:
                if (row.platform.lower(), row.status) not in streamed_platforms:
                    on_result(row)
        else:
            final_results = stream_results

        found_total = sum(1 for r in final_results if r.status == ResultStatus.FOUND.value)
        not_found_total = sum(1 for r in csv_results if r.status == ResultStatus.NOT_FOUND.value)
        limited_total = sum(1 for r in csv_results if r.status == ResultStatus.RATE_LIMITED.value)
        error_total = sum(1 for r in csv_results if r.status == ResultStatus.ERROR.value)
        total_checked = websites_checked or len(csv_results) or checked_count

        # Never treat completely empty output as proof no accounts exist
        if rc != 0 and not found_total:
            diag = " | ".join(tail[-3:]) if tail else f"Holehe exited with status code {rc}."
            return ScanOutcome(
                status=ScanStatus.FAILED,
                results=final_results,
                summary="Holehe scan failed.",
                error_message=diag,
                command_display=" ".join(cmd),
            )

        if not csv_results and not stream_results and websites_checked == 0:
            diag = " | ".join(tail[-3:]) if tail else "Holehe produced no parseable output."
            return ScanOutcome(
                status=ScanStatus.FAILED,
                results=[],
                summary="Holehe returned empty output (cannot confirm account status).",
                error_message=diag,
                command_display=" ".join(cmd),
            )

        # Build accurate, transparent summary
        if found_total:
            parts = [f"{found_total} registered service(s) found"]
            if total_checked:
                parts.append(f"{total_checked} checked")
            if limited_total:
                parts.append(f"{limited_total} rate-limited/unavailable")
            summary = f"Holehe completed for '{email}': " + ", ".join(parts) + "."
            status = ScanStatus.COMPLETED
            error_msg = ""
        elif total_checked and limited_total >= max(1, int(total_checked * 0.85)) and not_found_total < 5:
            summary = (
                f"Holehe scan inconclusive for '{email}': "
                f"{limited_total}/{total_checked} sites were rate-limited or unavailable."
            )
            status = ScanStatus.PARTIAL
            error_msg = (
                "Most websites returned rate-limit or connection errors. "
                "Try again later or verify network connectivity."
            )
        else:
            parts = ["no registered accounts found"]
            if total_checked:
                parts.append(f"{total_checked} checked")
            if limited_total:
                parts.append(f"{limited_total} rate-limited")
            if error_total:
                parts.append(f"{error_total} errors")
            summary = f"Holehe completed for '{email}': " + ", ".join(parts) + "."
            status = ScanStatus.COMPLETED
            error_msg = ""

        return ScanOutcome(
            status=status,
            results=final_results,
            summary=summary,
            error_message=error_msg,
            command_display=" ".join(cmd),
        )
