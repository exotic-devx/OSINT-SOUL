"""Thread-safe local SQLite storage for OSINT SOUL."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from .config import DEFAULT_DB_PATH, DEFAULT_SETTINGS
from .models import ScanRecord, SearchResult, utc_now_iso

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query TEXT NOT NULL,
    normalized_query TEXT NOT NULL,
    input_type TEXT NOT NULL,
    module TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT DEFAULT '',
    duration_seconds REAL DEFAULT 0.0,
    total_results INTEGER DEFAULT 0,
    found_count INTEGER DEFAULT 0,
    summary TEXT DEFAULT '',
    error_message TEXT DEFAULT '',
    is_saved INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scan_id INTEGER NOT NULL,
    platform TEXT NOT NULL,
    status TEXT NOT NULL,
    source_tool TEXT NOT NULL,
    url TEXT DEFAULT '',
    details TEXT DEFAULT '',
    category TEXT DEFAULT '',
    confidence TEXT DEFAULT 'verified',
    found_at TEXT NOT NULL,
    raw_data TEXT DEFAULT '',
    FOREIGN KEY (scan_id) REFERENCES scans(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_results_scan_id ON results(scan_id);
CREATE INDEX IF NOT EXISTS idx_scans_started_at ON scans(started_at DESC);
CREATE INDEX IF NOT EXISTS idx_scans_saved ON scans(is_saved);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class Database:
    """Lightweight SQLite manager with WAL mode and per-call locking."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            timeout=15.0,
        )
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA foreign_keys = ON;")
            self._conn.execute("PRAGMA journal_mode = WAL;")
            self._conn.execute("PRAGMA synchronous = NORMAL;")
            self._conn.executescript(_SCHEMA_SQL)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ── Scans ────────────────────────────────────────────────────────────────
    def create_scan(self, scan: ScanRecord) -> int:
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO scans (
                    query, normalized_query, input_type, module, status,
                    started_at, finished_at, duration_seconds,
                    total_results, found_count, summary, error_message, is_saved
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scan.query,
                    scan.normalized_query,
                    scan.input_type,
                    scan.module,
                    scan.status,
                    scan.started_at or utc_now_iso(),
                    scan.finished_at,
                    scan.duration_seconds,
                    scan.total_results,
                    scan.found_count,
                    scan.summary,
                    scan.error_message,
                    1 if scan.is_saved else 0,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def update_scan_completion(
        self,
        scan_id: int,
        *,
        status: str,
        finished_at: str,
        duration_seconds: float,
        total_results: int,
        found_count: int,
        summary: str = "",
        error_message: str = "",
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE scans
                SET status = ?, finished_at = ?, duration_seconds = ?,
                    total_results = ?, found_count = ?, summary = ?, error_message = ?
                WHERE id = ?
                """,
                (
                    status,
                    finished_at,
                    round(duration_seconds, 2),
                    total_results,
                    found_count,
                    summary,
                    error_message,
                    scan_id,
                ),
            )
            self._conn.commit()

    def set_scan_saved(self, scan_id: int, is_saved: bool) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE scans SET is_saved = ? WHERE id = ?",
                (1 if is_saved else 0, scan_id),
            )
            self._conn.commit()

    def delete_scan(self, scan_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM scans WHERE id = ?", (scan_id,))
            self._conn.commit()

    def clear_history(self, keep_saved: bool = True) -> int:
        with self._lock:
            if keep_saved:
                cur = self._conn.execute("DELETE FROM scans WHERE is_saved = 0")
            else:
                cur = self._conn.execute("DELETE FROM scans")
            self._conn.commit()
            return cur.rowcount

    def get_scan(self, scan_id: int) -> ScanRecord | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM scans WHERE id = ?", (scan_id,)
            ).fetchone()
            return self._row_to_scan(row) if row else None

    def list_scans(
        self,
        *,
        search_text: str = "",
        module_filter: str = "",
        saved_only: bool = False,
        limit: int = 200,
    ) -> list[ScanRecord]:
        clauses: list[str] = []
        params: list[Any] = []
        if search_text.strip():
            like = f"%{search_text.strip()}%"
            clauses.append("(query LIKE ? OR normalized_query LIKE ? OR summary LIKE ?)")
            params.extend([like, like, like])
        if module_filter and module_filter != "all":
            clauses.append("module = ?")
            params.append(module_filter)
        if saved_only:
            clauses.append("is_saved = 1")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM scans {where} ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [self._row_to_scan(r) for r in rows]

    # ── Results ──────────────────────────────────────────────────────────────
    def add_results(self, scan_id: int, results: list[SearchResult]) -> None:
        if not results:
            return
        with self._lock:
            self._conn.executemany(
                """
                INSERT INTO results (
                    scan_id, platform, status, source_tool, url,
                    details, category, confidence, found_at, raw_data
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        scan_id,
                        r.platform,
                        r.status,
                        r.source_tool,
                        r.url,
                        r.details,
                        r.category,
                        r.confidence,
                        r.found_at or utc_now_iso(),
                        r.raw_data,
                    )
                    for r in results
                ],
            )
            self._conn.commit()

    def get_results_for_scan(self, scan_id: int) -> list[SearchResult]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM results WHERE scan_id = ? ORDER BY id ASC",
                (scan_id,),
            ).fetchall()
            return [self._row_to_result(r) for r in rows]

    def get_stats(self) -> dict[str, int]:
        with self._lock:
            total_scans = self._conn.execute("SELECT COUNT(*) FROM scans").fetchone()[0]
            saved_scans = self._conn.execute(
                "SELECT COUNT(*) FROM scans WHERE is_saved = 1"
            ).fetchone()[0]
            total_found = self._conn.execute(
                "SELECT COUNT(*) FROM results WHERE status = 'found'"
            ).fetchone()[0]
            total_results = self._conn.execute("SELECT COUNT(*) FROM results").fetchone()[0]
            return {
                "total_scans": int(total_scans),
                "saved_scans": int(saved_scans),
                "total_found": int(total_found),
                "total_results": int(total_results),
            }

    # ── Settings ─────────────────────────────────────────────────────────────
    def get_setting(self, key: str, default: Any = None) -> Any:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM settings WHERE key = ?", (key,)
            ).fetchone()
            if row is None:
                return DEFAULT_SETTINGS.get(key, default)
            try:
                return json.loads(row["value"])
            except json.JSONDecodeError:
                return row["value"]

    def set_setting(self, key: str, value: Any) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, json.dumps(value)),
            )
            self._conn.commit()

    def get_all_settings(self) -> dict[str, Any]:
        settings = dict(DEFAULT_SETTINGS)
        with self._lock:
            rows = self._conn.execute("SELECT key, value FROM settings").fetchall()
            for row in rows:
                try:
                    settings[row["key"]] = json.loads(row["value"])
                except json.JSONDecodeError:
                    settings[row["key"]] = row["value"]
        return settings

    def update_settings(self, updates: dict[str, Any]) -> None:
        with self._lock:
            self._conn.executemany(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                [(k, json.dumps(v)) for k, v in updates.items()],
            )
            self._conn.commit()

    # ── Row helpers ──────────────────────────────────────────────────────────
    @staticmethod
    def _row_to_scan(row: sqlite3.Row) -> ScanRecord:
        return ScanRecord(
            id=int(row["id"]),
            query=row["query"],
            normalized_query=row["normalized_query"],
            input_type=row["input_type"],
            module=row["module"],
            status=row["status"],
            started_at=row["started_at"],
            finished_at=row["finished_at"] or "",
            duration_seconds=float(row["duration_seconds"] or 0.0),
            total_results=int(row["total_results"] or 0),
            found_count=int(row["found_count"] or 0),
            summary=row["summary"] or "",
            error_message=row["error_message"] or "",
            is_saved=bool(row["is_saved"]),
        )

    @staticmethod
    def _row_to_result(row: sqlite3.Row) -> SearchResult:
        return SearchResult(
            id=int(row["id"]),
            scan_id=int(row["scan_id"]),
            platform=row["platform"],
            status=row["status"],
            source_tool=row["source_tool"],
            url=row["url"] or "",
            details=row["details"] or "",
            category=row["category"] or "",
            confidence=row["confidence"] or "verified",
            found_at=row["found_at"] or "",
            raw_data=row["raw_data"] or "",
        )
