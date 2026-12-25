import unittest

from technical_trace.url_validation import validate_public_url


class UrlValidationTests(unittest.TestCase):
    def test_adds_https_when_scheme_is_missing(self) -> None:
        result = validate_public_url("Example.com/profile")
        self.assertTrue(result.is_valid)
        self.assertEqual(result.normalized_url, "https://example.com/profile")

    def test_accepts_http_and_removes_fragment(self) -> None:
        result = validate_public_url("http://example.com/page?q=1#private-fragment")
        self.assertTrue(result.is_valid)
        self.assertEqual(result.normalized_url, "http://example.com/page?q=1")

    def test_rejects_non_web_scheme(self) -> None:
        result = validate_public_url("file://example.com/test")
        self.assertFalse(result.is_valid)

    def test_rejects_credentials(self) -> None:
        result = validate_public_url("https://user:secret@example.com")
        self.assertFalse(result.is_valid)

    def test_rejects_localhost(self) -> None:
        result = validate_public_url("http://localhost:8000")
        self.assertFalse(result.is_valid)


if __name__ == "__main__":
    unittest.main()
