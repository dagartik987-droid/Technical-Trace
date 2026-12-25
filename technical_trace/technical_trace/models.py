from dataclasses import dataclass, field


CATEGORIES = (
    "Identity",
    "Contact",
    "Location",
    "Education & Work",
    "Personal",
    "Metadata",
)


@dataclass(frozen=True)
class Finding:
    category: str
    kind: str
    value: str
    source: str
    explanation: str
    points: int
    visibility: str = "Visible on page"


@dataclass(frozen=True)
class AnalysisReport:
    page_title: str
    findings: tuple[Finding, ...] = field(default_factory=tuple)
    category_scores: dict[str, int] = field(default_factory=dict)
    exposure_score: int = 0
    recommendations: tuple[str, ...] = field(default_factory=tuple)
