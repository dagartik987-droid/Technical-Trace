from dataclasses import dataclass, field
import json
from urllib.parse import urljoin

from bs4 import BeautifulSoup


@dataclass(frozen=True)
class PageContent:
    url: str
    title: str
    text_lines: tuple[str, ...]
    headings: tuple[str, ...]
    links: tuple[tuple[str, str], ...]
    metadata: dict[str, str] = field(default_factory=dict)
    structured_data: tuple[dict, ...] = field(default_factory=tuple)


def _clean(value: str) -> str:
    return " ".join(value.split()).strip()


def parse_html(html: str, url: str) -> PageContent:
    """Extract human-visible text and declared metadata from downloaded HTML."""
    soup = BeautifulSoup(html, "html.parser")

    structured_data: list[dict] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            decoded = json.loads(script.string or script.get_text())
        except (json.JSONDecodeError, TypeError):
            continue
        candidates = decoded if isinstance(decoded, list) else [decoded]
        for candidate in candidates:
            if isinstance(candidate, dict):
                graph = candidate.get("@graph")
                if isinstance(graph, list):
                    structured_data.extend(item for item in graph if isinstance(item, dict))
                else:
                    structured_data.append(candidate)

    for element in soup(["script", "style", "noscript", "template", "svg"]):
        element.decompose()

    title = _clean(soup.title.get_text(" ", strip=True)) if soup.title else "Untitled page"

    lines: list[str] = []
    seen_lines: set[str] = set()
    for raw_line in soup.get_text("\n").splitlines():
        line = _clean(raw_line)
        key = line.casefold()
        if line and key not in seen_lines:
            seen_lines.add(key)
            lines.append(line)

    headings = tuple(
        text
        for heading in soup.find_all(["h1", "h2", "h3"])
        if (text := _clean(heading.get_text(" ", strip=True)))
    )

    links: list[tuple[str, str]] = []
    for anchor in soup.find_all("a", href=True):
        href = urljoin(url, anchor["href"].strip())
        label = _clean(anchor.get_text(" ", strip=True))
        links.append((label, href))

    metadata: dict[str, str] = {}
    for meta in soup.find_all("meta"):
        key = meta.get("name") or meta.get("property")
        value = meta.get("content")
        if key and value:
            clean_value = _clean(value)
            if clean_value:
                metadata[key.lower()] = clean_value

    return PageContent(
        url=url,
        title=title,
        text_lines=tuple(lines),
        headings=headings,
        links=tuple(links),
        metadata=metadata,
        structured_data=tuple(structured_data),
    )
