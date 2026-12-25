from __future__ import annotations

import csv
from io import StringIO
from pathlib import Path

from technical_trace.database import HistoryRecord
from technical_trace.models import CATEGORIES


def format_history_csv(records: tuple[HistoryRecord, ...]) -> str:
    """Create a summary-only CSV without HTML or detected finding values."""
    output = StringIO(newline="")
    fieldnames = [
        "scanned_at",
        "requested_url",
        "final_url",
        "status",
        "page_title",
        "exposure_score",
        *CATEGORIES,
        "reason",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for record in records:
        row = {
            "scanned_at": record.scanned_at,
            "requested_url": record.requested_url,
            "final_url": record.final_url or "",
            "status": record.status,
            "page_title": record.page_title or "",
            "exposure_score": "" if record.exposure_score is None else record.exposure_score,
            "reason": record.reason,
        }
        row.update({category: record.category_scores.get(category, 0) for category in CATEGORIES})
        writer.writerow(row)
    return output.getvalue()


def save_history_csv(path: str | Path, records: tuple[HistoryRecord, ...]) -> None:
    Path(path).write_text(format_history_csv(records), encoding="utf-8-sig", newline="")
