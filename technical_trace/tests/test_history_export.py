import csv
import tempfile
import unittest
from io import StringIO
from pathlib import Path

from technical_trace.database import HistoryRecord
from technical_trace.history_export import format_history_csv, save_history_csv


class HistoryExportTests(unittest.TestCase):
    def setUp(self):
        self.records = (
            HistoryRecord(
                record_id=1,
                scanned_at="2026-11-16T12:00:00+00:00",
                requested_url="https://example.com/",
                final_url="https://example.com/profile",
                status="Analyzed",
                page_title="Example Profile",
                exposure_score=20,
                category_scores={"Identity": 8, "Contact": 12},
                reason="",
            ),
        )

    def test_csv_contains_summary_columns_only(self):
        text = format_history_csv(self.records)
        rows = list(csv.DictReader(StringIO(text)))
        self.assertEqual(rows[0]["exposure_score"], "20")
        self.assertEqual(rows[0]["Identity"], "8")
        self.assertNotIn("html", rows[0])
        self.assertNotIn("findings", rows[0])
        self.assertNotIn("detected_values", rows[0])

    def test_saves_excel_friendly_utf8_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.csv"
            save_history_csv(path, self.records)
            data = path.read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))


if __name__ == "__main__":
    unittest.main()
