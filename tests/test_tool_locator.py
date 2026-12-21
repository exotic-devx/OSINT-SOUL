"""Unit tests for third-party tool discovery."""

from __future__ import annotations

from pathlib import Path

from osint_soul.models import ToolAvailability, ToolId
from osint_soul.tool_locator import detect_tool, find_executable


def test_find_executable_custom_missing_path():
    path, source = find_executable("sherlock", r"Z:\does\not\exist\sherlock.exe")
    assert path == ""
    assert source == ""


def test_find_executable_custom_existing_file(tmp_path: Path):
    fake_bin = tmp_path / "tool.exe"
    fake_bin.write_bytes(b"")
    path, source = find_executable("tool", str(fake_bin))
    assert path == str(fake_bin.resolve())
    assert source == "custom"


def test_detect_tool_missing_custom_reports_not_installed():
    info = detect_tool(
        ToolId.PHONEINFOGA,
        {"phoneinfoga_path": r"Z:\missing\phoneinfoga.exe"},
        probe=False,
    )
    assert info.availability == ToolAvailability.NOT_INSTALLED
    assert "not found" in info.status_message.lower()
