import unittest

from technical_trace.analyzer import analyze_html
from technical_trace.parser import parse_html


SAMPLE_HTML = """
<!doctype html>
<html>
<head>
  <title>Public Profile</title>
  <meta name="author" content="Asha Rao">
  <meta name="description" content="A public portfolio">
  <style>.hidden { display: none; }</style>
  <script>const secret = 'not visible';</script>
</head>
<body>
  <h1>Asha's Portfolio</h1>
  <p>Name: Asha Rao</p>
  <p>Location: Bengaluru, Karnataka</p>
  <p>University: Example University</p>
  <p>Email: asha@example.com</p>
  <a href="tel:+919876543210">Call</a>
</body>
</html>
"""


class ParserTests(unittest.TestCase):
    def test_extracts_visible_content_and_ignores_script(self):
        page = parse_html(SAMPLE_HTML, "https://example.com/profile")
        self.assertEqual(page.title, "Public Profile")
        self.assertIn("Asha's Portfolio", page.headings)
        self.assertNotIn("not visible", " ".join(page.text_lines))
        self.assertEqual(page.metadata["author"], "Asha Rao")

    def test_tolerates_malformed_html(self):
        page = parse_html("<html><body><h1>Profile<p>Name: Mira", "https://example.com/")
        self.assertTrue(any("Profile" in heading for heading in page.headings))
        self.assertIn("Name: Mira", " ".join(page.text_lines))


class AnalysisTests(unittest.TestCase):
    def test_classifies_explicit_public_information(self):
        report = analyze_html(SAMPLE_HTML, "https://example.com/profile")
        categories = {finding.category for finding in report.findings}
        self.assertTrue({"Identity", "Contact", "Location", "Education & Work", "Metadata"}.issubset(categories))
        self.assertGreater(report.exposure_score, 0)
        self.assertLessEqual(report.exposure_score, 100)

    def test_does_not_treat_unlabelled_words_as_identity_or_location(self):
        report = analyze_html(
            "<html><body><p>Jordan visited Paris and enjoyed the trip.</p></body></html>",
            "https://example.com/",
        )
        self.assertEqual(report.findings, ())
        self.assertEqual(report.exposure_score, 0)

    def test_score_is_transparent_sum_of_capped_categories(self):
        report = analyze_html(SAMPLE_HTML, "https://example.com/profile")
        self.assertEqual(report.exposure_score, sum(report.category_scores.values()))

    def test_date_is_not_reported_as_phone_number(self):
        report = analyze_html(
            "<html><body><p>Article published on 2026-11-16.</p></body></html>",
            "https://example.com/",
        )
        self.assertFalse(any(finding.kind == "phone number" for finding in report.findings))

    def test_detects_easy_to_miss_json_ld_and_declared_profile_link(self):
        html = """
        <html><head>
          <script type="application/ld+json">
          {"@type":"Person","name":"Mira Sen","email":"mira@example.com",
           "alumniOf":{"name":"Example University"}}
          </script>
        </head><body>
          <a href="https://www.instagram.com/mira.example/">Photos</a>
        </body></html>
        """
        report = analyze_html(html, "https://example.com/")
        kinds = {finding.kind for finding in report.findings}
        self.assertIn("structured profile name", kinds)
        self.assertIn("structured email address", kinds)
        self.assertIn("structured education", kinds)
        self.assertIn("linked Instagram profile", kinds)
        self.assertTrue(
            all(
                "Easy to miss" in finding.visibility
                for finding in report.findings
            )
        )


if __name__ == "__main__":
    unittest.main()
