from dataclasses import dataclass, field


@dataclass(frozen=True)
class OcrWord:
    text: str
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class OcrLine:
    text: str
    words: tuple[OcrWord, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class OcrResult:
    available: bool
    text: str = ""
    lines: tuple[OcrLine, ...] = field(default_factory=tuple)
    error: str = ""


@dataclass(frozen=True)
class ImageEvidence:
    category: str
    kind: str
    value: str
    source: str
    visibility: str
    explanation: str
    recommendation: str
    points: int
    confidence: str = "High"
    box: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class ImageExposureReport:
    file_name: str
    width: int
    height: int
    evidence: tuple[ImageEvidence, ...]
    category_scores: dict[str, int]
    exposure_score: int
    recommendations: tuple[str, ...]
    extracted_text: str
    ocr_status: str
