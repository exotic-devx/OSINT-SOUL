"""Background QThread workers for OSINT scans, diagnostics, installation, and terminal execution."""

from __future__ import annotations

import os
import queue
import shlex
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal

from .database import Database
from .installer import (
    fetch_marketplace_latest_version,
    install_core_tool,
    install_marketplace_tool,
    load_manifest,
    save_manifest_entry,
)
from .marketplace_catalog import MARKETPLACE_CATALOG
from .models import (
    InstallProgressEvent,
    InstallResult,
    ResultStatus,
    ScanOutcome,
    ScanProgressEvent,
    ScanRecord,
    ScanStatus,
    SearchResult,
    ToolAvailability,
    ToolId,
    utc_now_iso,
)
from .tool_locator import detect_all_tools, detect_tool
from .tools import HoleheTool, PhoneInfogaTool, SherlockTool
from .tools.base import strip_ansi, terminate_process_tree

_WIN_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_RUNNERS = {
    ToolId.SHERLOCK: SherlockTool(),
    ToolId.HOLEHE: HoleheTool(),
    ToolId.PHONEINFOGA: PhoneInfogaTool(),
}


class ScanWorker(QObject):
    """Runs a single OSINT scan off the UI thread with streaming results and cancellation."""

    scan_started = Signal(int, str, str)  # scan_id, module, target
    result_found = Signal(object)  # SearchResult
    progress_updated = Signal(object)  # ScanProgressEvent
    scan_finished = Signal(int, object, list)  # scan_id, ScanOutcome, all_results

    def __init__(
        self,
        *,
        db: Database,
        target: str,
        raw_query: str,
        input_type: str,
        tool_id: ToolId,
        settings: dict[str, Any],
    ) -> None:
        super().__init__()
        self.db = db
        self.target = target
        self.raw_query = raw_query
        self.input_type = input_type
        self.tool_id = tool_id
        self.settings = dict(settings)
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        started_at = utc_now_iso()
        t0 = time.monotonic()
        record = ScanRecord(
            query=self.raw_query,
            normalized_query=self.target,
            input_type=self.input_type,
            module=self.tool_id.value,
            status=ScanStatus.RUNNING.value,
            started_at=started_at,
        )
        scan_id = self.db.create_scan(record)
        self.scan_started.emit(scan_id, self.tool_id.value, self.target)

        collected: list[SearchResult] = []

        def _on_result(res: SearchResult) -> None:
            res.scan_id = scan_id
            collected.append(res)
            self.result_found.emit(res)

        def _on_progress(evt: ScanProgressEvent) -> None:
            self.progress_updated.emit(evt)

        try:
            tool_info = detect_tool(self.tool_id, self.settings, probe=False)
            if self.tool_id != ToolId.PHONEINFOGA and not tool_info.executable_path:
                outcome = ScanOutcome(
                    status=ScanStatus.FAILED,
                    results=[],
                    summary=f"{tool_info.display_name} is not installed.",
                    error_message=(
                        f"{tool_info.status_message} Install hint: {tool_info.install_hint}"
                    ),
                )
            else:
                runner = _RUNNERS[self.tool_id]
                outcome = runner.run(
                    target=self.target,
                    executable_path=tool_info.executable_path,
                    settings=self.settings,
                    cancel_event=self._cancel_event,
                    on_result=_on_result,
                    on_progress=_on_progress,
                )
        except Exception as exc:
            outcome = ScanOutcome(
                status=ScanStatus.FAILED,
                results=collected,
                summary=f"Unexpected error during {self.tool_id.value} scan.",
                error_message=str(exc),
            )

        duration = time.monotonic() - t0
        all_results = outcome.results if outcome.results else collected
        found_count = sum(1 for r in all_results if r.status == ResultStatus.FOUND.value)

        try:
            self.db.add_results(scan_id, all_results)
            self.db.update_scan_completion(
                scan_id,
                status=outcome.status.value,
                finished_at=utc_now_iso(),
                duration_seconds=duration,
                total_results=len(all_results),
                found_count=found_count,
                summary=outcome.summary,
                error_message=outcome.error_message,
            )
        except Exception as db_exc:
            outcome.error_message = (
                f"{outcome.error_message}\nDatabase save error: {db_exc}".strip()
            )

        self.scan_finished.emit(scan_id, outcome, all_results)


class ToolCheckWorker(QObject):
    """Probes installed OSINT CLI tools in the background so UI stays responsive."""

    tools_detected = Signal(dict)  # dict[ToolId, ToolInfo]

    def __init__(self, settings: dict[str, Any], probe: bool = True, check_latest: bool = False) -> None:
        super().__init__()
        self.settings = dict(settings)
        self.probe = probe
        self.check_latest = check_latest

    def run(self) -> None:
        infos = detect_all_tools(self.settings, probe=self.probe, check_latest=self.check_latest)
        self.tools_detected.emit(infos)


class CoreInstallWorker(QObject):
    """Installs, updates, repairs, or reinstalls one or more core OSINT tools."""

    progress = Signal(object)  # InstallProgressEvent
    tool_done = Signal(object)  # InstallResult
    all_done = Signal(list)  # list[InstallResult]

    def __init__(self, tool_ids: list[ToolId], action: str = "install") -> None:
        super().__init__()
        self.tool_ids = list(tool_ids)
        self.action = action
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        results: list[InstallResult] = []
        for tid in self.tool_ids:
            if self._cancel_event.is_set():
                break
            res = install_core_tool(
                tid,
                action=self.action,
                on_progress=self.progress.emit,
                cancel_event=self._cancel_event,
            )
            results.append(res)
            self.tool_done.emit(res)
        self.all_done.emit(results)


class MarketplaceInstallWorker(QObject):
    """Downloads and installs/updates a Marketplace tool in the background."""

    progress = Signal(str, str, str, int)  # tool_id, stage, message, percent (-1 = indeterminate)
    finished = Signal(str, bool, str, str)  # tool_id, success, message, executable_path

    def __init__(self, tool_id: str, action: str = "install") -> None:
        super().__init__()
        self.tool_id = tool_id
        self.action = action
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        def _on_prog(stage: str, message: str, pct: int | None) -> None:
            self.progress.emit(self.tool_id, stage, message, -1 if pct is None else pct)

        ok, msg, exe = install_marketplace_tool(
            self.tool_id,
            action=self.action,
            on_progress=_on_prog,
            cancel_event=self._cancel_event,
        )
        self.finished.emit(self.tool_id, ok, msg, exe)


class StartupVerificationWorker(QObject):
    """Checks Python dependencies, core tools, and optionally installs missing core tools."""

    task_changed = Signal(str, int)  # message, percent
    tool_status = Signal(str, str, str)  # key, status ("checking"|"ready"|"installing"|"error"|"missing"), detail
    finished = Signal(bool, dict, list)  # all_ok, tool_infos, errors

    def __init__(self, settings: dict[str, Any], auto_install: bool = True) -> None:
        super().__init__()
        self.settings = dict(settings)
        self.auto_install = auto_install
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        errors: list[str] = []
        self.task_changed.emit("Checking Python runtime and core dependencies...", 10)
        for mod_name in ("PySide6", "reportlab", "phonenumbers", "PIL"):
            try:
                __import__(mod_name)
            except Exception as exc:
                errors.append(f"Missing Python dependency: {mod_name} ({exc})")

        core_ids = [ToolId.SHERLOCK, ToolId.HOLEHE, ToolId.PHONEINFOGA]
        tool_infos: dict[ToolId, Any] = {}

        step_pct = {
            ToolId.SHERLOCK: 25,
            ToolId.HOLEHE: 50,
            ToolId.PHONEINFOGA: 72,
        }

        for tid in core_ids:
            if self._cancel_event.is_set():
                break
            self.tool_status.emit(tid.value, "checking", "Checking...")
            self.task_changed.emit(f"Verifying {tid.value.title()}...", step_pct[tid])
            info = detect_tool(tid, self.settings, probe=True, check_latest=False)
            if info.availability == ToolAvailability.READY:
                tool_infos[tid] = info
                self.tool_status.emit(tid.value, "ready", info.version or "Ready")
                continue

            if not self.auto_install:
                tool_infos[tid] = info
                self.tool_status.emit(tid.value, "missing", "Not installed")
                continue

            # Automatically download & install missing/broken core tool
            self.tool_status.emit(tid.value, "installing", "Downloading...")

            def _prog(evt: InstallProgressEvent, _tid: ToolId = tid) -> None:
                self.tool_status.emit(_tid.value, "installing", evt.message[:52])
                if evt.percent is not None:
                    base = step_pct[_tid]
                    self.task_changed.emit(evt.message, min(92, base + int(evt.percent * 0.2)))

            res = install_core_tool(
                tid,
                action="repair" if info.availability == ToolAvailability.ERROR else "install",
                on_progress=_prog,
                cancel_event=self._cancel_event,
            )
            if res.success:
                updated = detect_tool(tid, self.settings, probe=True, check_latest=False)
                tool_infos[tid] = updated
                self.tool_status.emit(tid.value, "ready", res.installed_version or "Ready")
            else:
                tool_infos[tid] = info
                msg = res.error_detail or res.message
                errors.append(f"{tid.value.title()}: {msg}")
                self.tool_status.emit(tid.value, "error", res.message[:52])

        self.task_changed.emit("Finalizing workspace...", 96)
        # Quick non-blocking local scan of Marketplace tools (no downloads!)
        for spec in MARKETPLACE_CATALOG:
            if spec.install_dir.is_dir():
                break

        self.task_changed.emit("Ready" if not errors else "Completed with warnings", 100)
        self.finished.emit(len(errors) == 0, tool_infos, errors)


class MarketplaceVersionCheckWorker(QObject):
    """Checks latest published versions for installed Marketplace tools in background."""

    versions_ready = Signal(dict)  # dict[tool_id, latest_version]

    def run(self) -> None:
        manifest = load_manifest()
        found: dict[str, str] = {}
        for spec in MARKETPLACE_CATALOG:
            ver = fetch_marketplace_latest_version(spec, timeout=6)
            if ver:
                found[spec.tool_id] = ver
                if spec.tool_id in manifest:
                    entry = dict(manifest[spec.tool_id])
                    entry["latest_version"] = ver
                    save_manifest_entry(spec.tool_id, entry)
        self.versions_ready.emit(found)


class TerminalProcessWorker(QObject):
    """Executes an installed OSINT tool with safe argument splitting and live streaming."""

    output_line = Signal(str)
    process_finished = Signal(int, bool)  # exit_code, cancelled

    def __init__(self, executable_path: str, raw_args: str, python_path: str = "", cwd: str = "") -> None:
        super().__init__()
        self.executable_path = executable_path
        self.raw_args = raw_args
        self.python_path = python_path
        self.cwd = cwd
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        try:
            args = shlex.split(self.raw_args, posix=(sys.platform != "win32")) if self.raw_args.strip() else []
            if sys.platform == "win32":
                # shlex.split(posix=False) retains surrounding quotes on tokens; strip matching quotes
                args = [
                    tok[1:-1] if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ('"', "'") else tok
                    for tok in args
                ]
        except ValueError as exc:
            self.output_line.emit(f"[ERROR] Invalid arguments: {exc}")
            self.process_finished.emit(2, False)
            return

        if self.executable_path.lower().endswith(".py") and self.python_path:
            cmd = [self.python_path, self.executable_path, *args]
        else:
            cmd = [self.executable_path, *args]

        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["NO_COLOR"] = "1"

        kwargs: dict[str, Any] = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "stdin": subprocess.DEVNULL,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
            "env": env,
        }
        if self.cwd and Path(self.cwd).is_dir():
            kwargs["cwd"] = self.cwd
        if sys.platform == "win32":
            kwargs["creationflags"] = _WIN_NO_WINDOW

        try:
            proc = subprocess.Popen(cmd, **kwargs)
        except OSError as exc:
            self.output_line.emit(f"[ERROR] Could not launch process: {exc}")
            self.process_finished.emit(-1, False)
            return

        line_q: queue.Queue[str | None] = queue.Queue()

        def _reader() -> None:
            assert proc.stdout is not None
            try:
                for raw in proc.stdout:
                    line_q.put(raw)
            finally:
                line_q.put(None)

        t = threading.Thread(target=_reader, daemon=True)
        t.start()

        cancelled = False
        try:
            while True:
                if self._cancel_event.is_set():
                    cancelled = True
                    terminate_process_tree(proc)
                    break
                try:
                    item = line_q.get(timeout=0.12)
                except queue.Empty:
                    if proc.poll() is not None and not t.is_alive():
                        break
                    continue
                if item is None:
                    break
                clean = strip_ansi(item).rstrip("\n")
                if clean:
                    self.output_line.emit(clean)
        finally:
            if proc.poll() is None:
                terminate_process_tree(proc)
            t.join(timeout=2)

        code = proc.returncode if proc.returncode is not None else -1
        self.process_finished.emit(code, cancelled)
