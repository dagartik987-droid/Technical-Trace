import unittest

from technical_trace.fetcher import FetchResult
from technical_trace.link_safety import assess_link_safety, format_link_safety_report


class LinkSafetyTests(unittest.TestCase):
    def test_clean_https_page_is_likely_safe(self):
        fetch = FetchResult("Fetched", "https://example.com/", final_url="https://example.com/", html="<html></html>", http_status=200)
        report = assess_link_safety(fetch.requested_url, fetch)
        self.assertEqual(report.verdict, "LIKELY SAFE TO OPEN")

    def test_suspicious_encoded_account_link_is_avoid(self):
        url = "http://secure-account-verify.example.click/login?next=%41%42%43%44%45"
        fetch = FetchResult("Unanalyzed", url, final_url=url, reason="The page could not be reached publicly.")
        report = assess_link_safety(url, fetch)
        self.assertEqual(report.verdict, "AVOID OPENING")
        self.assertEqual(report.tone, "danger")

    def test_inaccessible_clean_link_is_not_called_safe(self):
        url = "https://example.com/"
        fetch = FetchResult("Unanalyzed", url, final_url=url, reason="The page timed out.")
        report = assess_link_safety(url, fetch)
        self.assertEqual(report.verdict, "COULD NOT VERIFY")

    def test_cross_site_redirect_is_reported(self):
        url = "https://example.com/offer"
        fetch = FetchResult("Fetched", url, final_url="https://different.test/login", html="<html></html>", http_status=200)
        report = assess_link_safety(url, fetch)
        self.assertIn("redirects to a different site", " ".join(report.checks))

    def test_plain_report_includes_limit(self):
        fetch = FetchResult("Fetched", "https://example.com/", final_url="https://example.com/", html="<html></html>")
        text = format_link_safety_report(assess_link_safety(fetch.requested_url, fetch))
        self.assertIn("not a guarantee", text)


if __name__ == "__main__":
    unittest.main()
