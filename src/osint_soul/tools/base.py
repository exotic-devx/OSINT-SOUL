"""Shared subprocess runner and cancellation primitives for CLI OSINT tools."""

from __future__ import annotations

import os
import queue
import re
import subprocess
import sys
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any

from ..models import ScanOutcome, ScanProgressEvent, SearchResult, ToolId

_ANSI_RE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")
_WIN_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def strip_ansi(text: str) -> str:
    """Remove ANSI color/control escape sequences from CLI output."""
    return _ANSI_RE.sub("", text).replace("\r", "")


def terminate_process_tree(proc: subprocess.Popen[str]) -> None:
    """Terminate a subprocess and its children gracefully, then force if needed."""
    if proc.poll() is not None:
        return
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                creationflags=_WIN_NO_WINDOW,
                timeout=5,
            )
        else:
            proc.terminate()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    try:
        proc.wait(timeout=3)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


class BaseToolRunner(ABC):
    """Abstract base for external CLI OSINT adapters."""

    tool_id: ToolId
    display_name: str

    @abstractmethod
    def run(
        self,
        target: str,
        executable_path: str,
        settings: dict[str, Any],
        cancel_event: threading.Event,
        on_result: Callable[[SearchResult], None],
        on_progress: Callable[[ScanProgressEvent], None],
    ) -> ScanOutcome:
        """Execute a scan against `target` and emit live results."""

    @staticmethod
    def _stream_command(
        cmd: list[str],
        *,
        cwd: str | None,
        cancel_event: threading.Event,
        max_seconds: int,
        on_line: Callable[[str], None],
    ) -> tuple[int, bool, bool, list[str]]:
        """Run a CLI command safely with live line streaming and instant cancellation.

        Returns (return_code, was_cancelled, timed_out, tail_lines).
        """
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["NO_COLOR"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"

        kwargs: dict[str, Any] = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "stdin": subprocess.DEVNULL,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
            "cwd": cwd,
            "env": env,
        }
        if sys.platform == "win32":
            kwargs["creationflags"] = _WIN_NO_WINDOW

        proc = subprocess.Popen(cmd, **kwargs)
        line_queue: queue.Queue[str | None] = queue.Queue()
        tail_lines: list[str] = []

        def _reader() -> None:
            assert proc.stdout is not None
            try:
                for raw_line in proc.stdout:
                    line_queue.put(raw_line)
            finally:
                line_queue.put(None)

        reader_thread = threading.Thread(target=_reader, daemon=True)
        reader_thread.start()

        start_time = time.monotonic()
        cancelled = False
        timed_out = False
        stream_done = False

        try:
            while not stream_done:
                if cancel_event.is_set():
                    cancelled = True
                    terminate_process_tree(proc)
                    break
                if max_seconds > 0 and (time.monotonic() - start_time) > max_seconds:
                    timed_out = True
                    terminate_process_tree(proc)
                    break
                try:
                    item = line_queue.get(timeout=0.15)
                except queue.Empty:
                    if proc.poll() is not None and not reader_thread.is_alive():
                        break
                    continue
                if item is None:
                    stream_done = True
                    break
                clean = strip_ansi(item).strip()
                if not clean:
                    continue
                tail_lines.append(clean)
                if len(tail_lines) > 40:
                    tail_lines.pop(0)
                on_line(clean)
        finally:
            if proc.poll() is None:
                terminate_process_tree(proc)
            reader_thread.join(timeout=2)

        return_code = proc.returncode if proc.returncode is not None else -1
        return return_code, cancelled, timed_out, tail_lines
