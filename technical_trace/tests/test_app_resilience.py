import sqlite3
import base64
import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from technical_trace.app import TechnicalTraceWindow
from technical_trace.image_analysis import build_image_report
from technical_trace.image_metadata import ImageInfo
from technical_trace.image_models import OcrLine, OcrResult


class BrokenHistoryDatabase:
    def recent_scans(self, limit=50):
        raise sqlite3.OperationalError("history unavailable")

    def add_scan(self, **_summary):
        raise sqlite3.OperationalError("history unavailable")


class AppResilienceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.application = QApplication.instance() or QApplication([])

    def test_history_failure_does_not_prevent_window_or_analysis_summary(self):
        window = TechnicalTraceWindow(BrokenHistoryDatabase())
        self.assertEqual(window.history_table.rowCount(), 0)
        self.assertEqual(window.validation_label.property("state"), "error")
        stored = window._store_history(
            requested_url="https://example.com/",
            final_url=None,
            status="Unanalyzed",
        )
        self.assertFalse(stored)
        window.close()

    def test_standard_window_controls_are_requested(self):
        window = TechnicalTraceWindow(BrokenHistoryDatabase())
        flags = window.windowFlags()
        self.assertTrue(flags & Qt.WindowType.WindowMinimizeButtonHint)
        self.assertTrue(flags & Qt.WindowType.WindowMaximizeButtonHint)
        self.assertTrue(flags & Qt.WindowType.WindowCloseButtonHint)
        window.close()

    def test_suspicious_link_demo_shows_simple_verdict(self):
        window = TechnicalTraceWindow(BrokenHistoryDatabase())
        window._run_demo()
        self.assertEqual(window.analysis_heading.text(), "AVOID OPENING")
        self.assertIn("Why Technical Trace gave this result", window.report_view.toPlainText())
        self.assertFalse(window.score_panel.isVisible())
        self.assertFalse(window.category_filter.isVisible())
        window.close()

    def test_visible_in_app_window_controls_exist(self):
        window = TechnicalTraceWindow(BrokenHistoryDatabase())
        self.assertEqual(window.minimize_button.accessibleName(), "Minimize window")
        self.assertEqual(window.maximize_button.accessibleName(), "Maximize or restore window")
        self.assertEqual(window.close_button.accessibleName(), "Close window")
        self.assertEqual(window.landing_minimize_button.accessibleName(), "Minimize window")
        self.assertEqual(window.landing_maximize_button.accessibleName(), "Maximize or restore window")
        self.assertEqual(window.landing_close_button.accessibleName(), "Close window")
        window.close()

    def test_popup_menus_have_explicit_readable_colors(self):
        window = TechnicalTraceWindow(BrokenHistoryDatabase())
        style = window.styleSheet()
        self.assertIn("QMenu { background: #fffefa; color: #403b4d", style)
        self.assertIn("QMenu::item:disabled { color: #9b96a3", style)
        self.assertIn("QMenu::item:selected { background: #e8f2e8", style)
        window.close()

    def test_start_screen_offers_two_clear_analysis_choices(self):
        window = TechnicalTraceWindow(BrokenHistoryDatabase())
        self.assertTrue(window.landing_panel.isVisibleTo(window))
        self.assertIn("WEBSITE & LINK CHECK", window.website_choice_button.text())
        self.assertIn("IMAGE PRIVACY SCANNER", window.image_choice_button.text())
        window._open_image_scanner()
        self.assertFalse(window.landing_panel.isVisible())
        self.assertFalse(window.workspace.isHidden())
        window.close()

    def test_image_report_appears_without_entering_scan_history(self):
        window = TechnicalTraceWindow(BrokenHistoryDatabase())
        report = build_image_report(
            "profile.png",
            ImageInfo(800, 600, {}),
            OcrResult(True, "ABC School", (OcrLine("ABC School"),)),
        )
        window._image_analysis_finished(report)
        self.assertIn("IMAGE PRIVACY REPORT", window.image_result_view.toPlainText())
        self.assertIn("What is visible", window.image_result_view.toPlainText())
        self.assertIn("What this information could reveal", window.image_result_view.toPlainText())
        self.assertEqual(window.image_overall_bar.value(), report.exposure_score)
        self.assertTrue(window.copy_image_report_button.isEnabled())
        self.assertIn("1 evidence item", window.image_status_label.text())
        self.assertEqual(window.history_table.rowCount(), 0)
        window.close()

    def test_image_is_previewed_before_user_starts_clue_search(self):
        tiny_png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "preview.png"
            path.write_bytes(tiny_png)
            window = TechnicalTraceWindow(BrokenHistoryDatabase())
            window._prepare_image(str(path))
            self.assertTrue(window.start_image_scan_button.isEnabled())
            self.assertFalse(window.image_score_panel.isVisible())
            self.assertFalse(window.image_result_view.isVisible())
            self.assertIn("ready", window.image_status_label.text().casefold())
            preview = window.image_preview.pixmap().toImage()
            self.assertEqual(preview.pixelColor(0, 0).alpha(), 0)
            window.close()

    def test_score_arrow_expands_graphs_without_hiding_summary(self):
        window = TechnicalTraceWindow(BrokenHistoryDatabase())
        report = build_image_report(
            "profile.png", ImageInfo(800, 600, {}),
            OcrResult(True, "ABC School", (OcrLine("ABC School"),)),
        )
        window._image_analysis_finished(report)
        self.assertFalse(window.image_result_view.isHidden())
        self.assertTrue(window.image_breakdown_panel.isHidden())
        window._toggle_image_details()
        self.assertFalse(window.image_breakdown_panel.isHidden())
        self.assertFalse(window.image_result_view.isHidden())
        window._toggle_image_details()
        self.assertTrue(window.image_breakdown_panel.isHidden())
        self.assertFalse(window.image_result_view.isHidden())
        window.close()

    def test_history_tab_is_hidden_only_in_image_scanner(self):
        window = TechnicalTraceWindow(BrokenHistoryDatabase())
        window._open_image_scanner()
        self.assertFalse(window.tabs.isTabVisible(1))
        window._open_web_checker()
        self.assertTrue(window.tabs.isTabVisible(1))
        window.close()


if __name__ == "__main__":
    unittest.main()
