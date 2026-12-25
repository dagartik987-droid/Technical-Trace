import unittest

from technical_trace.demo_data import DEMO_URL, build_demo_report
from technical_trace.methodology import methodology_text
from technical_trace.models import CATEGORIES
from technical_trace.scoring import CATEGORY_CAPS


class DemoTests(unittest.TestCase):
    def test_demo_is_clearly_synthetic_and_covers_categories(self):
        report = build_demo_report()
        categories = {finding.category for finding in report.findings}
        self.assertTrue(DEMO_URL.startswith("demo://"))
        self.assertIn("Synthetic", report.page_title)
        self.assertTrue(set(CATEGORIES).issubset(categories))
        self.assertGreater(report.exposure_score, 0)


class MethodologyTests(unittest.TestCase):
    def test_methodology_lists_every_category_cap(self):
        text = methodology_text()
        for category, cap in CATEGORY_CAPS.items():
            self.assertIn(category, text)
            self.assertIn(f"maximum {cap} points", text)
        self.assertIn("not the probability of harm", text)
        self.assertIn("COULD NOT VERIFY", text)
        self.assertIn("not a guarantee", text)


if __name__ == "__main__":
    unittest.main()
