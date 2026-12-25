from __future__ import annotations

from dataclasses import dataclass
import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import requests


MAX_DOWNLOAD_BYTES = 1_000_000
MAX_REDIRECTS = 4
REQUEST_TIMEOUT = (4, 8)


@dataclass(frozen=True)
class FetchResult:
    status: str
    requested_url: str
    final_url: str | None = None
    html: str | None = None
    http_status: int | None = None
    reason: str = ""

    @property
    def was_analyzed(self) -> bool:
        return self.status == "Fetched"


def _host_is_public(hostname: str) -> bool:
    """Return True only when every resolved address is globally routable."""
    try:
        addresses = {
            item[4][0]
            for item in socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
        }
    except (socket.gaierror, OSError, UnicodeError):
        return False

    if not addresses:
        return False

    try:
        return all(ipaddress.ip_address(address).is_global for address in addresses)
    except ValueError:
        return False


def _safe_public_target(url: str) -> tuple[bool, str]:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False, "The URL is malformed."

    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        return False, "Only complete HTTP and HTTPS URLs can be fetched."
    if parts.username or parts.password:
        return False, "URLs containing login details are not accepted."
    if port is not None and port not in {80, 443}:
        return False, "Only standard public web ports are supported."
    if not _host_is_public(parts.hostname):
        return False, "The address is not a publicly routable webpage."
    return True, ""


def fetch_public_page(url: str, session: requests.Session | None = None) -> FetchResult:
    """Fetch a public HTML page without authentication or privacy bypasses."""
    client = session or requests.Session()
    if session is None:
        # Ignore machine proxy variables so the checked destination and the
        # actual direct request follow the same public-address policy.
        client.trust_env = False
    client.headers.update(
        {
            "User-Agent": "TechnicalTrace/0.1 (privacy-awareness student project)",
            "Accept": "text/html,application/xhtml+xml",
        }
    )
    current_url = url

    for redirect_count in range(MAX_REDIRECTS + 1):
        is_safe, reason = _safe_public_target(current_url)
        if not is_safe:
            return FetchResult("Unanalyzed", url, final_url=current_url, reason=reason)

        try:
            response = client.get(
                current_url,
                allow_redirects=False,
                stream=True,
                timeout=REQUEST_TIMEOUT,
            )
        except requests.Timeout:
            return FetchResult("Unanalyzed", url, final_url=current_url, reason="The page timed out.")
        except requests.RequestException:
            return FetchResult(
                "Unanalyzed",
                url,
                final_url=current_url,
                reason="The page could not be reached publicly.",
            )

        if response.is_redirect or response.is_permanent_redirect:
            location = response.headers.get("Location")
            response.close()
            if not location:
                return FetchResult("Unanalyzed", url, final_url=current_url, reason="Invalid redirect response.")
            if redirect_count == MAX_REDIRECTS:
                return FetchResult("Unanalyzed", url, final_url=current_url, reason="Too many redirects.")
            current_url = urljoin(current_url, location)
            continue

        if response.status_code != 200:
            response.close()
            if response.status_code == 999:
                reason = "This website blocked automated public access."
            elif response.status_code in {401, 403}:
                reason = "This website refused public automated access."
            elif response.status_code == 429:
                reason = "This website temporarily limited automated requests."
            else:
                reason = f"The server returned HTTP {response.status_code}."
            return FetchResult(
                "Unanalyzed",
                url,
                final_url=current_url,
                http_status=response.status_code,
                reason=reason,
            )

        content_type = response.headers.get("Content-Type", "").lower()
        if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
            response.close()
            return FetchResult(
                "Unanalyzed",
                url,
                final_url=current_url,
                http_status=response.status_code,
                reason="The URL did not return an HTML webpage.",
            )

        body = bytearray()
        try:
            for chunk in response.iter_content(chunk_size=16_384):
                if not chunk:
                    continue
                body.extend(chunk)
                if len(body) > MAX_DOWNLOAD_BYTES:
                    return FetchResult(
                        "Unanalyzed",
                        url,
                        final_url=current_url,
                        http_status=response.status_code,
                        reason="The webpage is larger than the 1 MB analysis limit.",
                    )
        except requests.RequestException:
            return FetchResult(
                "Unanalyzed",
                url,
                final_url=current_url,
                reason="The webpage download was interrupted.",
            )
        finally:
            response.close()

        encoding = response.encoding or "utf-8"
        try:
            html = bytes(body).decode(encoding, errors="replace")
        except LookupError:
            html = bytes(body).decode("utf-8", errors="replace")
        return FetchResult(
            "Fetched",
            url,
            final_url=current_url,
            html=html,
            http_status=response.status_code,
            reason="Public HTML fetched successfully.",
        )

    return FetchResult("Unanalyzed", url, final_url=current_url, reason="Too many redirects.")
