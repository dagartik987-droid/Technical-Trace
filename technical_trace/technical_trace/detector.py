import re
from collections.abc import Iterable
from urllib.parse import urlsplit

from technical_trace.models import Finding
from technical_trace.parser import PageContent


EMAIL_PATTERN = re.compile(r"(?<![\w.+-])([\w.+-]+@[\w-]+(?:\.[\w-]+)+)(?![\w.-])", re.I)
PHONE_PATTERN = re.compile(r"(?<!\w)(\+?\d[\d\s().-]{7,}\d)(?!\w)")
SOCIAL_HOSTS = {
    "linkedin.com": "LinkedIn",
    "instagram.com": "Instagram",
    "youtube.com": "YouTube",
    "youtu.be": "YouTube",
    "facebook.com": "Facebook",
    "x.com": "X",
    "twitter.com": "X",
    "tiktok.com": "TikTok",
}

LABEL_RULES = (
    ("Identity", "name", ("name", "full name", "display name"), 8, "An explicit identity label is publicly visible."),
    ("Location", "location", ("location", "address", "city", "based in"), 12, "An explicit location label is publicly visible."),
    (
        "Education & Work",
        "work or education",
        ("company", "employer", "occupation", "job title", "works at", "school", "college", "university", "education"),
        8,
        "An explicit education or work label is publicly visible.",
    ),
    (
        "Personal",
        "personal detail",
        ("birthday", "date of birth", "hobbies", "interests", "about me", "bio"),
        5,
        "An explicitly labelled personal detail is publicly visible.",
    ),
)


def _trim(value: str, limit: int = 180) -> str:
    value = " ".join(value.split())
    return value if len(value) <= limit else value[: limit - 1] + "…"


def _looks_like_phone(value: str) -> bool:
    digits = re.sub(r"\D", "", value)
    if not 8 <= len(digits) <= 15:
        return False
    if re.fullmatch(r"\s*\d{4}[-/.]\d{1,2}[-/.]\d{1,2}\s*", value):
        return False
    if re.fullmatch(r"\s*\d{1,2}[-/.]\d{1,2}[-/.]\d{4}\s*", value):
        return False
    return True


def _deduplicate(findings: Iterable[Finding]) -> tuple[Finding, ...]:
    unique: list[Finding] = []
    seen: set[tuple[str, str, str]] = set()
    for finding in findings:
        key = (finding.category, finding.kind, finding.value.casefold())
        if key not in seen:
            seen.add(key)
            unique.append(finding)
    return tuple(unique)


def detect_findings(page: PageContent) -> tuple[Finding, ...]:
    """Detect only explicit, publicly displayed signals; do not infer identity."""
    findings: list[Finding] = []
    combined_text = "\n".join(page.text_lines)

    for match in EMAIL_PATTERN.finditer(combined_text):
        findings.append(
            Finding("Contact", "email address", match.group(1), "visible text", "A public email address can enable direct contact or unwanted messages.", 12)
        )

    for label, href in page.links:
        lowered = href.lower()
        if lowered.startswith("mailto:"):
            email = href[7:].split("?", 1)[0].strip()
            if EMAIL_PATTERN.fullmatch(email):
                findings.append(Finding("Contact", "email address", email, "email link", "A clickable public email address is available.", 12))
        elif lowered.startswith("tel:"):
            phone = href[4:].split("?", 1)[0].strip()
            if _looks_like_phone(phone):
                findings.append(Finding("Contact", "phone number", phone, "telephone link", "A clickable public phone number is available.", 15))
        else:
            hostname = (urlsplit(href).hostname or "").lower()
            hostname = hostname.removeprefix("www.")
            platform = next(
                (name for domain, name in SOCIAL_HOSTS.items() if hostname == domain or hostname.endswith(f".{domain}")),
                None,
            )
            if platform:
                findings.append(
                    Finding(
                        "Identity",
                        f"linked {platform} profile",
                        _trim(href),
                        "public link declared on page",
                        "A visitor can follow this declared link to another public profile. Technical Trace does not visit or identity-match it.",
                        4,
                        "Easy to miss: link in page HTML",
                    )
                )

    for match in PHONE_PATTERN.finditer(combined_text):
        value = match.group(1).strip()
        if _looks_like_phone(value):
            findings.append(Finding("Contact", "phone number", value, "visible text", "A possible phone number is publicly visible.", 10))

    for line in page.text_lines:
        if len(line) > 240:
            continue
        lowered = line.casefold()
        for category, kind, labels, points, explanation in LABEL_RULES:
            matched_label = next(
                (label for label in labels if re.match(rf"^\s*{re.escape(label)}\s*[:\-–]", lowered)),
                None,
            )
            if matched_label:
                value = re.split(r"[:\-–]", line, maxsplit=1)[-1].strip()
                if 2 <= len(value) <= 180:
                    findings.append(Finding(category, kind, _trim(value), f"label: {matched_label}", explanation, points))
                break

    metadata_rules = {
        "author": ("author metadata", 6),
        "description": ("page description", 3),
        "og:description": ("social sharing description", 3),
        "og:title": ("social sharing title", 3),
        "twitter:title": ("social sharing title", 3),
        "twitter:description": ("social sharing description", 3),
        "profile:first_name": ("profile name metadata", 6),
        "profile:last_name": ("profile name metadata", 6),
    }
    for key, (kind, points) in metadata_rules.items():
        value = page.metadata.get(key)
        if value:
            findings.append(
                Finding("Metadata", kind, _trim(value), f"meta tag: {key}", "Information declared in page metadata may be visible to search and sharing services.", points, "Easy to miss: public page source")
            )

    for item in page.structured_data:
        item_type = item.get("@type")
        types = item_type if isinstance(item_type, list) else [item_type]
        normalized_types = {str(value).casefold() for value in types if value}
        if not normalized_types.intersection({"person", "profilepage"}):
            continue
        _add_structured_data_findings(findings, item)

    return _deduplicate(findings)


def _structured_text(value) -> str | None:
    if isinstance(value, str):
        return _trim(value)
    if isinstance(value, dict):
        for key in ("name", "streetAddress", "addressLocality"):
            if isinstance(value.get(key), str):
                return _trim(value[key])
    return None


def _add_structured_data_findings(findings: list[Finding], item: dict) -> None:
    rules = (
        ("name", "Identity", "structured profile name", 8),
        ("email", "Contact", "structured email address", 12),
        ("telephone", "Contact", "structured phone number", 15),
        ("address", "Location", "structured address", 15),
        ("homeLocation", "Location", "structured home location", 12),
        ("workLocation", "Location", "structured work location", 8),
        ("jobTitle", "Education & Work", "structured job title", 8),
        ("worksFor", "Education & Work", "structured employer", 8),
        ("alumniOf", "Education & Work", "structured education", 8),
        ("birthDate", "Personal", "structured birth date", 8),
    )
    for key, category, kind, points in rules:
        value = _structured_text(item.get(key))
        if not value:
            continue
        findings.append(
            Finding(
                category,
                kind,
                value,
                f"JSON-LD field: {key}",
                "Structured data is publicly readable by search engines and automated tools even when it is not prominent on the page.",
                points,
                "Easy to miss: JSON-LD page source",
            )
        )
