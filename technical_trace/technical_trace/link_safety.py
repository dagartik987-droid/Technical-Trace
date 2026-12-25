from __future__ import annotations

from dataclasses import dataclass
import ipaddress
import re
from urllib.parse import unquote, urlsplit

from technical_trace.fetcher import FetchResult


SUSPICIOUS_HOST_WORDS = {
    "account", "confirm", "login", "password", "payment", "recover",
    "secure", "signin", "support", "unlock", "update", "verify", "wallet",
}
HIGH_RISK_TLDS = {"click", "gq", "link", "mov", "rest", "tk", "top", "work", "zip"}


@dataclass(frozen=True)
class LinkSafetyReport:
    checked_url: str
    final_url: str | None
    verdict: str
    tone: str
    summary: str
    checks: tuple[str, ...]
    recommendation: str


def assess_link_safety(url: str, fetch: FetchResult) -> LinkSafetyReport:
    parts = urlsplit(url)
    hostname = (parts.hostname or "").casefold()
    warnings: list[str] = []
    positive: list[str] = []
    score = 0

    if parts.scheme.casefold() == "https":
        positive.append("The link uses HTTPS encryption.")
    else:
        warnings.append("The link uses unencrypted HTTP.")
        score += 2

    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        warnings.append("The destination uses a raw IP address instead of a normal domain name.")
        score += 3

    if "xn--" in hostname:
        warnings.append("The hostname contains internationalized-domain encoding that can imitate familiar names.")
        score += 3
    if hostname.count(".") >= 4:
        warnings.append("The hostname has an unusually deep chain of subdomains.")
        score += 1
    if hostname.count("-") >= 3 or len(hostname) > 55:
        warnings.append("The hostname is unusually complex.")
        score += 1

    host_tokens = set(re.findall(r"[a-z0-9]+", hostname))
    suspicious_tokens = sorted(host_tokens & SUSPICIOUS_HOST_WORDS)
    if len(suspicious_tokens) >= 2:
        warnings.append("The hostname combines urgency or account-related words: " + ", ".join(suspicious_tokens) + ".")
        score += 2
    elif suspicious_tokens:
        warnings.append("The hostname contains an account or urgency-related word: " + suspicious_tokens[0] + ".")
        score += 1

    suffix = hostname.rsplit(".", 1)[-1] if "." in hostname else ""
    if suffix in HIGH_RISK_TLDS:
        warnings.append(f"The .{suffix} domain ending deserves extra caution.")
        score += 2

    decoded = unquote(parts.path + "?" + parts.query)
    if len(url) > 180:
        warnings.append("The URL is unusually long and may conceal its true purpose.")
        score += 1
    if url.count("%") >= 5 or any(ord(character) < 32 for character in decoded):
        warnings.append("The URL contains heavy or unusual encoding.")
        score += 2

    if fetch.final_url:
        final_parts = urlsplit(fetch.final_url)
        final_host = (final_parts.hostname or "").casefold()
        if final_host and _site_key(final_host) != _site_key(hostname):
            warnings.append(f"The link redirects to a different site: {final_host}.")
            score += 2
        elif fetch.final_url != url:
            positive.append("Redirects remained on the same site.")

    if fetch.was_analyzed:
        positive.append("The public destination responded successfully with a webpage.")
    else:
        warnings.append("Technical Trace could not verify the destination: " + (fetch.reason or "no public response") + ".")

    if score >= 5:
        verdict = "AVOID OPENING"
        tone = "danger"
        summary = "This link has multiple strong warning signs."
        recommendation = "Do not open it or enter information. Confirm the address through an independent trusted source."
    elif score >= 2:
        verdict = "USE CAUTION"
        tone = "warning"
        summary = "This link has warning signs that should be checked first."
        recommendation = "Do not sign in, download files, or provide personal information unless you independently confirm the destination."
    elif not fetch.was_analyzed:
        verdict = "COULD NOT VERIFY"
        tone = "unknown"
        summary = "The link could not be reached safely enough to verify it."
        recommendation = "Treat it as unverified. Confirm the domain with the sender or organization before opening it."
    else:
        verdict = "LIKELY SAFE TO OPEN"
        tone = "safe"
        summary = "No obvious warning signs were found by the supported local checks."
        recommendation = "You may open it, but still check the browser address before signing in or sharing sensitive information."

    checks = tuple(warnings + positive)
    return LinkSafetyReport(url, fetch.final_url, verdict, tone, summary, checks, recommendation)


def format_link_safety_report(report: LinkSafetyReport) -> str:
    lines = [
        "TECHNICAL TRACE - LINK SAFETY CHECK",
        "=" * 35,
        f"Checked link: {report.checked_url}",
        f"Final destination: {report.final_url or 'Not verified'}",
        "",
        f"VERDICT: {report.verdict}",
        report.summary,
        "",
        "CHECKS",
        "------",
    ]
    lines.extend(f"- {check}" for check in report.checks)
    lines.extend(["", "RECOMMENDATION", "--------------", report.recommendation, "", "Important: this is a local warning-sign check, not a guarantee that a website is harmless."])
    return "\n".join(lines)


def _site_key(hostname: str) -> str:
    labels = [label for label in hostname.split(".") if label]
    return ".".join(labels[-2:]) if len(labels) >= 2 else hostname
