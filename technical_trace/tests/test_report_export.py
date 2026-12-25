import tempfile
import unittest
from pathlib import Path

from technical_trace.analyzer import analyze_html
from technical_trace.report_export import format_filtered_findings, format_report, save_report


class ReportExportTests(unittest.TestCase):
    def setUp(self):
        self.url = "https://example.com/profile"
        self.report = analyze_html(
            """
            <html><head><title>Example Profile</title></head>
            <body><p>Name: Mira Sen</p><p>Email: mira@example.com</p></body></html>
            """,
            self.url,
        )

    def test_formats_score_evidence_and_scope(self):
        text = format_report(self.report, self.url)
        self.assertIn("Exposure score:", text)
        self.assertIn("[Identity]", text)
        self.assertIn("mira@example.com", text)
        self.assertIn("not a danger probability", text)
        self.assertIn("does not log in", text)

    def test_saves_utf8_text_report(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.txt"
            save_report(path, self.report, self.url)
            saved = path.read_text(encoding="utf-8")
        self.assertIn("TECHNICAL TRACE", saved)
        self.assertIn(self.url, saved)

    def test_on_screen_filter_limits_findings_but_keeps_scores(self):
        text = format_report(self.report, self.url, "Identity")
        self.assertIn("On-screen category filter: Identity", text)
        self.assertIn("[Identity]", text)
        self.assertNotIn("[Contact] email address", text)
        self.assertIn("CATEGORY SCORES", text)

    def test_concise_filter_view_starts_with_selected_category(self):
        text = format_filtered_findings(self.report, "Contact")
        self.assertTrue(text.startswith("CONTACT FINDINGS"))
        self.assertIn("mira@example.com", text)
        self.assertNotIn("Mira Sen", text)
        self.assertNotIn("TECHNICAL TRACE - PUBLIC EXPOSURE REPORT", text)


if __name__ == "__main__":
    unittest.main()
