"""Unit tests for SQLite persistence layer."""

from __future__ import annotations

from pathlib import Path

from osint_soul.database import Database
from osint_soul.models import ResultStatus, ScanRecord, ScanStatus, SearchResult


def test_scan_crud_and_settings(tmp_path: Path):
    db = Database(tmp_path / "test.db")
    try:
        scan_id = db.create_scan(
            ScanRecord(
                query="octocat",
                normalized_query="octocat",
                input_type="username",
                module="sherlock",
                status=ScanStatus.RUNNING.value,
            )
        )
        assert scan_id > 0

        results = [
            SearchResult(
                platform="GitHub",
                status=ResultStatus.FOUND.value,
                source_tool="Sherlock",
                url="https://github.com/octocat",
                details="Public profile URL matched",
            ),
            SearchResult(
                platform="GitLab",
                status=ResultStatus.NOT_FOUND.value,
                source_tool="Sherlock",
                details="Not Found!",
            ),
        ]
        db.add_results(scan_id, results)
        db.update_scan_completion(
            scan_id,
            status=ScanStatus.COMPLETED.value,
            finished_at="2026-12-21T16:00:00+00:00",
            duration_seconds=3.45,
            total_results=2,
            found_count=1,
            summary="Done",
        )

        loaded = db.get_scan(scan_id)
        assert loaded is not None
        assert loaded.found_count == 1
        assert loaded.status == "completed"
        assert len(db.get_results_for_scan(scan_id)) == 2

        # Save / bookmark toggle
        db.set_scan_saved(scan_id, True)
        assert len(db.list_scans(saved_only=True)) == 1

        # Add unsaved scan and clear unsaved only
        unsaved_id = db.create_scan(
            ScanRecord(
                query="a@example.com",
                normalized_query="a@example.com",
                input_type="email",
                module="holehe",
                status=ScanStatus.COMPLETED.value,
            )
        )
        assert unsaved_id != scan_id
        removed = db.clear_history(keep_saved=True)
        assert removed == 1
        assert db.get_scan(scan_id) is not None
        assert db.get_scan(unsaved_id) is None

        # Settings persistence
        db.update_settings({"sherlock_timeout": 22, "compact_table": True})
        cfg = db.get_all_settings()
        assert cfg["sherlock_timeout"] == 22
        assert cfg["compact_table"] is True

        stats = db.get_stats()
        assert stats["total_scans"] == 1
        assert stats["saved_scans"] == 1
        assert stats["total_found"] == 1
    finally:
        db.close()
