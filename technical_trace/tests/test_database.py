import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from technical_trace.database import HistoryDatabase


class HistoryDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database = HistoryDatabase(Path(self.temporary_directory.name) / "history.db")

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_adds_and_reads_summary(self):
        self.database.add_scan(
            requested_url="https://example.com/",
            final_url="https://example.com/profile",
            status="Analyzed",
            page_title="Example Profile",
            exposure_score=24,
            category_scores={"Identity": 8, "Contact": 16},
        )
        records = self.database.recent_scans()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].exposure_score, 24)
        self.assertEqual(records[0].category_scores["Contact"], 16)

    def test_does_not_store_html_or_finding_values(self):
        self.database.add_scan(
            requested_url="https://example.com/",
            final_url=None,
            status="Unanalyzed",
            reason="Blocked",
        )
        with closing(self.database._connect()) as connection:
            columns = {
                row[1]
                for row in connection.execute("PRAGMA table_info(scan_history)").fetchall()
            }
        self.assertNotIn("html", columns)
        self.assertNotIn("findings", columns)

    def test_clear_history(self):
        self.database.add_scan(
            requested_url="https://example.com/",
            final_url=None,
            status="Unanalyzed",
        )
        self.database.clear_history()
        self.assertEqual(self.database.recent_scans(), ())

    def test_deletes_one_selected_record(self):
        self.database.add_scan(
            requested_url="https://first.example/",
            final_url=None,
            status="Unanalyzed",
        )
        self.database.add_scan(
            requested_url="https://second.example/",
            final_url=None,
            status="Unanalyzed",
        )
        records = self.database.recent_scans()
        self.assertTrue(self.database.delete_scan(records[0].record_id))
        remaining = self.database.recent_scans()
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0].requested_url, "https://first.example/")
        self.assertFalse(self.database.delete_scan(999_999))

    def test_damaged_category_json_does_not_break_history(self):
        self.database.add_scan(
            requested_url="https://example.com/",
            final_url=None,
            status="Analyzed",
            exposure_score=10,
            category_scores={"Identity": 10},
        )
        with closing(self.database._connect()) as connection:
            connection.execute("UPDATE scan_history SET category_scores = 'not-json'")
            connection.commit()
        records = self.database.recent_scans()
        self.assertEqual(records[0].category_scores, {})


if __name__ == "__main__":
    unittest.main()
