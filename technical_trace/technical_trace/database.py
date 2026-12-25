from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import sys


def default_database_path() -> Path:
    """Use the project folder in source mode and local app data when packaged."""
    if getattr(sys, "frozen", False):
        local_app_data = os.environ.get("LOCALAPPDATA")
        base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
        return base / "Technical Trace" / "technical_trace.db"
    return Path(__file__).resolve().parent.parent / "technical_trace.db"


DEFAULT_DATABASE_PATH = default_database_path()


@dataclass(frozen=True)
class HistoryRecord:
    record_id: int
    scanned_at: str
    requested_url: str
    final_url: str | None
    status: str
    page_title: str | None
    exposure_score: int | None
    category_scores: dict[str, int]
    reason: str


class HistoryDatabase:
    """Store scan summaries locally without retaining HTML or finding values."""

    def __init__(self, path: str | Path = DEFAULT_DATABASE_PATH) -> None:
        self.path = Path(path)
        self._create_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def _create_schema(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS scan_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scanned_at TEXT NOT NULL,
                    requested_url TEXT NOT NULL,
                    final_url TEXT,
                    status TEXT NOT NULL,
                    page_title TEXT,
                    exposure_score INTEGER,
                    category_scores TEXT NOT NULL DEFAULT '{}',
                    reason TEXT NOT NULL DEFAULT ''
                )
                """
            )
            connection.commit()

    def add_scan(
        self,
        *,
        requested_url: str,
        final_url: str | None,
        status: str,
        page_title: str | None = None,
        exposure_score: int | None = None,
        category_scores: dict[str, int] | None = None,
        reason: str = "",
    ) -> None:
        scanned_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with closing(self._connect()) as connection:
            connection.execute(
                """
                INSERT INTO scan_history (
                    scanned_at, requested_url, final_url, status, page_title,
                    exposure_score, category_scores, reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scanned_at,
                    requested_url,
                    final_url,
                    status,
                    page_title,
                    exposure_score,
                    json.dumps(category_scores or {}, sort_keys=True),
                    reason,
                ),
            )
            connection.commit()

    def recent_scans(self, limit: int = 50) -> tuple[HistoryRecord, ...]:
        safe_limit = max(1, min(limit, 200))
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT id, scanned_at, requested_url, final_url, status, page_title,
                       exposure_score, category_scores, reason
                FROM scan_history
                ORDER BY id DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        return tuple(
            HistoryRecord(
                record_id=row["id"],
                scanned_at=row["scanned_at"],
                requested_url=row["requested_url"],
                final_url=row["final_url"],
                status=row["status"],
                page_title=row["page_title"],
                exposure_score=row["exposure_score"],
                category_scores=self._decode_category_scores(row["category_scores"]),
                reason=row["reason"],
            )
            for row in rows
        )

    @staticmethod
    def _decode_category_scores(value: str) -> dict[str, int]:
        try:
            decoded = json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return {}
        if not isinstance(decoded, dict):
            return {}
        return {
            str(category): score
            for category, score in decoded.items()
            if isinstance(score, int) and score >= 0
        }

    def clear_history(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute("DELETE FROM scan_history")
            connection.commit()

    def delete_scan(self, record_id: int) -> bool:
        with closing(self._connect()) as connection:
            cursor = connection.execute(
                "DELETE FROM scan_history WHERE id = ?",
                (record_id,),
            )
            connection.commit()
            return cursor.rowcount == 1

    def delete_legacy_scans(self) -> int:
        """Remove exposure-score records created before the link-safety workflow."""
        with closing(self._connect()) as connection:
            cursor = connection.execute(
                "DELETE FROM scan_history WHERE exposure_score IS NOT NULL"
            )
            connection.commit()
            return cursor.rowcount
