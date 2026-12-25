from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit


@dataclass(frozen=True)
class UrlValidationResult:
    is_valid: bool
    normalized_url: str | None = None
    message: str = ""


def validate_public_url(value: str) -> UrlValidationResult:
    """Validate and normalize a user-supplied public HTTP(S) URL.

    This deliberately performs syntax validation only. Whether a page is public
    and reachable is determined later by the fetch stage.
    """
    candidate = value.strip()
    if not candidate:
        return UrlValidationResult(False, message="Enter a public webpage URL.")

    if "://" not in candidate:
        candidate = f"https://{candidate}"

    try:
        parts = urlsplit(candidate)
        port = parts.port
    except ValueError:
        return UrlValidationResult(False, message="Enter a valid webpage URL.")

    if parts.scheme.lower() not in {"http", "https"}:
        return UrlValidationResult(False, message="Only HTTP and HTTPS URLs are supported.")
    if not parts.hostname or "." not in parts.hostname:
        return UrlValidationResult(False, message="Enter a complete hostname, such as example.com.")
    if parts.username or parts.password:
        return UrlValidationResult(False, message="URLs containing login details are not accepted.")

    hostname = parts.hostname.lower()
    if hostname in {"localhost", "127.0.0.1", "::1"}:
        return UrlValidationResult(False, message="Enter a publicly accessible webpage URL.")

    host = f"[{hostname}]" if ":" in hostname else hostname
    if port is not None:
        host = f"{host}:{port}"

    normalized = urlunsplit((parts.scheme.lower(), host, parts.path or "/", parts.query, ""))
    return UrlValidationResult(True, normalized_url=normalized, message="URL looks ready to analyze.")
