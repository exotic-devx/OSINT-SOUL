"""Unit tests for JSON, HTML, and PDF report exporters."""

from __future__ import annotations

import json
from pathlib import Path

from osint_soul.exporters import export_html, export_json, export_pdf
from osint_soul.models import ResultStatus, ScanRecord, SearchResult


def _sample_data() -> tuple[ScanRecord, list[SearchResult]]:
    scan = ScanRecord(
        id=1,
        query="octocat",
        normalized_query="octocat",
        input_type="username",
        module="sherlock",
        status="completed",
        duration_seconds=2.5,
        total_results=2,
        found_count=1,
        summary="Sherlock completed for 'octocat': 1 public profile(s) found.",
    )
    results = [
        SearchResult(
            platform="GitHub",
            status=ResultStatus.FOUND.value,
            source_tool="Sherlock",
            url="https://github.com/octocat",
            details="Public profile URL matched",
        ),
        SearchResult(
            platform="Example <Tag>",
            status=ResultStatus.INFO.value,
            source_tool="Sherlock",
            details="HTML escape check & verification",
        ),
    ]
    return scan, results


def test_export_json(tmp_path: Path):
    scan, results = _sample_data()
    out = export_json(tmp_path / "report.json", scan, results)
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["application"] == "OSINT SOUL"
    assert len(data["results"]) == 2
    assert data["scan"]["normalized_query"] == "octocat"


def test_export_html_escapes_content(tmp_path: Path):
    scan, results = _sample_data()
    out = export_html(tmp_path / "report.html", scan, results)
    content = out.read_text(encoding="utf-8")
    assert "OSINT SOUL" in content
    assert "https://github.com/octocat" in content
    assert "<Tag>" not in content
    assert "&lt;Tag&gt;" in content


def test_export_pdf_creates_valid_pdf(tmp_path: Path):
    scan, results = _sample_data()
    out = export_pdf(tmp_path / "report.pdf", scan, results)
    raw = out.read_bytes()
    assert raw.startswith(b"%PDF")
    assert len(raw) > 1000
