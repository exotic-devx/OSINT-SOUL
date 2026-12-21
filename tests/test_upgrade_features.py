"""Tests for Holehe regression fix, automatic installer, Marketplace catalog, and terminal execution."""

from __future__ import annotations

import hashlib
import tarfile
import threading
import zipfile
from pathlib import Path

import pytest

from osint_soul.installer import (
    compute_sha256,
    parse_checksums_text,
    safe_extract_archive,
    verify_sha256,
)
from osint_soul.marketplace_catalog import MARKETPLACE_CATALOG, MARKETPLACE_CATEGORIES, get_marketplace_spec
from osint_soul.models import ResultStatus
from osint_soul.tool_locator import compare_versions, parse_version_tuple
from osint_soul.tools.holehe_tool import HoleheTool, parse_holehe_csv, parse_holehe_line
from osint_soul.config import DEFAULT_SETTINGS
from osint_soul.workers import TerminalProcessWorker


def test_version_parsing_and_comparison():
    assert parse_version_tuple("Sherlock v0.16.2") == (0, 16, 2)
    assert parse_version_tuple("holehe v1.61") == (1, 61)
    assert compare_versions("v2.10.0", "2.11.0") == "update_available"
    assert compare_versions("1.61", "1.61.0") == "up_to_date"
    assert compare_versions("unknown", "1.0.0") == "unknown"


def test_checksum_parsing_and_verification(tmp_path: Path):
    sample = tmp_path / "phoneinfoga_Windows_x86_64.tar.gz"
    sample.write_bytes(b"osint-soul-test-binary")
    digest = compute_sha256(sample)
    assert len(digest) == 64

    cs_text = f"""
    # Official checksums
    {'0' * 64}  phoneinfoga_Linux_x86_64.tar.gz
    {digest}  phoneinfoga_Windows_x86_64.tar.gz
    """
    parsed = parse_checksums_text(cs_text, "phoneinfoga_Windows_x86_64.tar.gz")
    assert parsed == digest
    assert verify_sha256(sample, parsed) is True
    assert verify_sha256(sample, "f" * 64) is False


def test_safe_extract_zip_and_targz(tmp_path: Path):
    # Valid zip
    zip_path = tmp_path / "ok.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("bin/tool.exe", b"MZ")
    out_zip = tmp_path / "out_zip"
    safe_extract_archive(zip_path, out_zip)
    assert (out_zip / "bin" / "tool.exe").is_file()

    # Valid tar.gz
    tar_path = tmp_path / "ok.tar.gz"
    payload = tmp_path / "phoneinfoga.exe"
    payload.write_bytes(b"MZ")
    with tarfile.open(tar_path, "w:gz") as tf:
        tf.add(payload, arcname="phoneinfoga.exe")
    out_tar = tmp_path / "out_tar"
    safe_extract_archive(tar_path, out_tar)
    assert (out_tar / "phoneinfoga.exe").is_file()

    # Malicious zip-slip rejected
    evil_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../escape.txt", b"bad")
    with pytest.raises(RuntimeError, match="Blocked unsafe zip path"):
        safe_extract_archive(evil_zip, tmp_path / "out_evil")


def test_holehe_defaults_and_real_csv_regression(tmp_path: Path):
    # Root cause regression: -NP must default to False so password recovery sites run
    assert DEFAULT_SETTINGS["holehe_no_password_recovery"] is False

    # Authoritative CSV matching real Holehe v1.61 output
    csv_file = tmp_path / "holehe_1797873243_test@gmail.com_results.csv"
    csv_file.write_text(
        "name,domain,method,frequent_rate_limit,rateLimit,exists,emailrecovery,phoneNumber,others\n"
        "anydo,any.do,login,False,False,True,None,None,None\n"
        "github,github.com,register,False,False,False,None,None,None\n"
        "twitter,twitter.com,register,False,False,True,t***@gmail.com,None,None\n"
        "instagram,instagram.com,register,True,True,False,None,None,None\n",
        encoding="utf-8",
    )
    rows = parse_holehe_csv(csv_file)
    assert len(rows) == 4
    by_domain = {r.platform: r for r in rows}
    assert by_domain["any.do"].status == ResultStatus.FOUND.value
    assert by_domain["twitter.com"].status == ResultStatus.FOUND.value
    assert "t***@gmail.com" in by_domain["twitter.com"].details
    assert by_domain["github.com"].status == ResultStatus.NOT_FOUND.value
    assert by_domain["instagram.com"].status == ResultStatus.RATE_LIMITED.value

    # Stdout parser ignores donation/legend lines and parses real hits
    assert parse_holehe_line("Twitter : @palenath") is None
    assert parse_holehe_line("[+] Email used, [-] Email not used, [x] Rate limit") is None
    hit = parse_holehe_line("[+] flickr.com")
    assert hit is not None and hit.status == ResultStatus.FOUND.value


def test_holehe_command_omits_broken_T_flag(monkeypatch):
    captured: dict[str, list[str]] = {}

    def fake_stream(cmd, **kwargs):
        captured["cmd"] = list(cmd)
        return 0, False, False, []

    monkeypatch.setattr(HoleheTool, "_stream_command", staticmethod(fake_stream))
    tool = HoleheTool()
    outcome = tool.run(
        target="test@gmail.com",
        executable_path="holehe.exe",
        settings={"holehe_only_used": True, "holehe_no_password_recovery": False, "holehe_timeout": 10},
        cancel_event=threading.Event(),
        on_result=lambda _r: None,
        on_progress=lambda _p: None,
    )
    assert "-T" not in captured["cmd"]
    assert "--timeout" not in captured["cmd"]
    assert "-C" in captured["cmd"]
    assert "-NP" not in captured["cmd"]
    # Empty output must NEVER be falsely reported as completed "no accounts found"
    assert outcome.status.value == "failed"


def test_marketplace_catalog_completeness():
    assert len(MARKETPLACE_CATALOG) >= 10
    expected_ids = {
        "maigret",
        "theharvester",
        "spiderfoot",
        "amass",
        "subfinder",
        "findomain",
        "dnsx",
        "httpx",
        "whatweb",
        "exiftool",
    }
    actual_ids = {s.tool_id for s in MARKETPLACE_CATALOG}
    assert expected_ids.issubset(actual_ids)
    for spec in MARKETPLACE_CATALOG:
        assert spec.repo_url.startswith("https://github.com/")
        assert spec.category in MARKETPLACE_CATEGORIES
        assert len(spec.templates) >= 1
    assert get_marketplace_spec("subfinder") is not None


def test_terminal_worker_runs_real_command():
    import sys

    lines: list[str] = []
    done: list[tuple[int, bool]] = []
    worker = TerminalProcessWorker(sys.executable, '-c "print(12345)"')
    worker.output_line.connect(lines.append)
    worker.process_finished.connect(lambda code, cancelled: done.append((code, cancelled)))
    worker.run()
    assert done == [(0, False)]
    assert any("12345" in ln for ln in lines)
