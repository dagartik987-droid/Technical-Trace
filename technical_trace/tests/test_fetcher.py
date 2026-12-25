import unittest
from unittest.mock import patch

import requests

from technical_trace.fetcher import MAX_DOWNLOAD_BYTES, fetch_public_page


class FakeResponse:
    def __init__(self, status=200, content_type="text/html", body=b"<html>ok</html>", location=None, encoding="utf-8"):
        self.status_code = status
        self.headers = {"Content-Type": content_type}
        if location:
            self.headers["Location"] = location
        self.encoding = encoding
        self.is_redirect = status in {301, 302, 303, 307, 308}
        self.is_permanent_redirect = status in {301, 308}
        self._body = body

    def iter_content(self, chunk_size=16_384):
        yield self._body

    def close(self):
        pass


class FakeSession:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.headers = {}

    def get(self, *args, **kwargs):
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


@patch("technical_trace.fetcher._host_is_public", return_value=True)
class FetcherTests(unittest.TestCase):
    def test_fetches_public_html(self, _public):
        result = fetch_public_page("https://example.com/", FakeSession([FakeResponse()]))
        self.assertTrue(result.was_analyzed)
        self.assertEqual(result.html, "<html>ok</html>")

    def test_marks_non_html_as_unanalyzed(self, _public):
        result = fetch_public_page(
            "https://example.com/file.pdf",
            FakeSession([FakeResponse(content_type="application/pdf")]),
        )
        self.assertEqual(result.status, "Unanalyzed")
        self.assertIn("HTML", result.reason)

    def test_marks_timeout_as_unanalyzed(self, _public):
        result = fetch_public_page(
            "https://example.com/",
            FakeSession([requests.Timeout()]),
        )
        self.assertEqual(result.status, "Unanalyzed")
        self.assertIn("timed out", result.reason)

    def test_follows_limited_redirect(self, _public):
        session = FakeSession(
            [FakeResponse(status=302, location="/profile"), FakeResponse(body=b"profile")]
        )
        result = fetch_public_page("https://example.com/", session)
        self.assertTrue(result.was_analyzed)
        self.assertEqual(result.final_url, "https://example.com/profile")

    def test_rejects_oversized_html(self, _public):
        body = b"x" * (MAX_DOWNLOAD_BYTES + 1)
        result = fetch_public_page("https://example.com/", FakeSession([FakeResponse(body=body)]))
        self.assertEqual(result.status, "Unanalyzed")
        self.assertIn("1 MB", result.reason)

    def test_rejects_nonstandard_port(self, _public):
        result = fetch_public_page("https://example.com:9000/", FakeSession([]))
        self.assertEqual(result.status, "Unanalyzed")
        self.assertIn("ports", result.reason)

    def test_explains_website_block_response(self, _public):
        result = fetch_public_page(
            "https://example.com/",
            FakeSession([FakeResponse(status=999)]),
        )
        self.assertEqual(result.status, "Unanalyzed")
        self.assertIn("blocked automated public access", result.reason)

    def test_unknown_declared_encoding_falls_back_safely(self, _public):
        response = FakeResponse(body=b"<html>ok</html>", encoding="not-a-real-codec")
        result = fetch_public_page("https://example.com/", FakeSession([response]))
        self.assertTrue(result.was_analyzed)
        self.assertEqual(result.html, "<html>ok</html>")


if __name__ == "__main__":
    unittest.main()
