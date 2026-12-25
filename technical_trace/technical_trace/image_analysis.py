from __future__ import annotations

from difflib import SequenceMatcher
from dataclasses import replace
from pathlib import Path
import re
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QImageReader

from technical_trace.image_metadata import ImageInfo, read_image_info
from technical_trace.image_models import ImageEvidence, ImageExposureReport, OcrResult
from technical_trace.models import CATEGORIES
from technical_trace.scoring import CATEGORY_CAPS
from technical_trace.windows_ocr import run_windows_ocr

EMAIL_PATTERN = re.compile(r"(?<![\w.+-])([\w.+-]+@[\w-]+(?:\.[\w-]+)+)(?![\w.-])", re.I)
PHONE_PATTERN = re.compile(r"(?<!\w)(\+?\d[\d\s().-]{7,}\d)(?!\w)")
HANDLE_PATTERN = re.compile(r"(?<!\w)(@[A-Za-z0-9._]{3,30})\b")
INSTITUTION_PATTERN = re.compile(r"\b(school|college|university|academy|institute|polytechnic|vidyalaya)\b", re.I)
WORK_PATTERN = re.compile(r"\b(company|corporation|private limited|pvt\.?\s*ltd\.?|llc|inc\.)\b", re.I)
CLUB_PATTERN = re.compile(r"\b(club|team|society|association)\b", re.I)
ID_PATTERN = re.compile(r"\b(student\s*id|employee\s*id|identity\s*card|admission\s*(?:no|number))\b", re.I)
LOCATION_PATTERN = re.compile(r"\b(address|location|street|road|avenue|district|pin\s*code|pincode)\b", re.I)
GRADE_PATTERN = re.compile(r"\b(?:grade|class)\s*\d{1,2}\s*[- ]?[A-Z]?\b", re.I)
INDIAN_PLATE_PATTERN = re.compile(r"\b[A-Z]{2}\s*\d{1,2}\s*[A-Z]{1,3}\s*\d{4}\b", re.I)
POSTAL_PATTERN = re.compile(r"\b[1-9]\d{5}\b")
INSTITUTION_WORDS = ("school", "college", "university", "academy", "institute", "polytechnic", "vidyalaya")


def analyze_image(path: str | Path) -> ImageExposureReport:
    info = read_image_info(path)
    return build_image_report(Path(path).name, info, run_enhanced_ocr(path))


def run_enhanced_ocr(path: str | Path, ocr_runner=run_windows_ocr) -> OcrResult:
    """Run orientation-aware, enhanced and overlapping regional OCR passes."""
    image_path = Path(path)
    reader = QImageReader(str(image_path))
    reader.setAutoTransform(True)
    original = reader.read()
    attempts: list[tuple[OcrResult, float, float, float, float]] = [(ocr_runner(image_path), 1.0, 1.0, 0.0, 0.0)]
    if not original.isNull():
        maximum = max(original.width(), original.height())
        factor = 2400 / maximum if maximum > 2400 else min(2.5, 2200 / max(maximum, 1)) if maximum < 1800 else 1.0
        width, height = max(1, round(original.width() * factor)), max(1, round(original.height() * factor))
        normalized = original.scaled(width, height, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        enhanced = _increase_contrast(normalized.convertToFormat(QImage.Format.Format_Grayscale8))
        thresholded = _threshold_image(enhanced)
        with tempfile.TemporaryDirectory(prefix="technical-trace-ocr-") as directory:
            normal_path = Path(directory) / "normalized.png"
            enhanced_path = Path(directory) / "grayscale-enhanced.png"
            threshold_path = Path(directory) / "text-isolated.png"
            if normalized.save(str(normal_path), "PNG"):
                attempts.append((ocr_runner(normal_path), factor, factor, 0.0, 0.0))
            if enhanced.save(str(enhanced_path), "PNG"):
                attempts.append((ocr_runner(enhanced_path), factor, factor, 0.0, 0.0))
            if thresholded.save(str(threshold_path), "PNG"):
                attempts.append((ocr_runner(threshold_path), factor, factor, 0.0, 0.0))
            for number, (x, y, tile_width, tile_height) in enumerate(_tile_regions(width, height), start=1):
                tile_path = Path(directory) / f"tile-{number}.png"
                if enhanced.copy(x, y, tile_width, tile_height).save(str(tile_path), "PNG"):
                    attempts.append((ocr_runner(tile_path), factor, factor, float(x), float(y)))
    successful = [attempt for attempt in attempts if attempt[0].available]
    if not successful:
        errors = [attempt[0].error for attempt in attempts if attempt[0].error]
        return OcrResult(False, error=errors[0] if errors else "Local OCR was unavailable.")
    lines, seen = [], set()
    for result, scale_x, scale_y, offset_x, offset_y in successful:
        for line in result.lines:
            key = " ".join(line.text.split()).casefold()
            if not key or key in seen:
                continue
            seen.add(key)
            words = tuple(type(word)(word.text, (word.x + offset_x) / scale_x, (word.y + offset_y) / scale_y, word.width / scale_x, word.height / scale_y) for word in line.words)
            lines.append(type(line)(line.text, words))
    return OcrResult(True, text="\n".join(line.text for line in lines), lines=tuple(lines))


def _increase_contrast(image: QImage) -> QImage:
    enhanced = image.convertToFormat(QImage.Format.Format_Grayscale8).copy()
    view, stride = memoryview(enhanced.bits()), enhanced.bytesPerLine()
    for y in range(enhanced.height()):
        for x in range(enhanced.width()):
            index = y * stride + x
            view[index] = max(0, min(255, round((view[index] - 128) * 1.65 + 128)))
    return enhanced


def _threshold_image(image: QImage) -> QImage:
    """Create a clean black-and-white pass that can recover faint sign and badge text."""
    result = image.convertToFormat(QImage.Format.Format_Grayscale8).copy()
    view, stride = memoryview(result.bits()), result.bytesPerLine()
    sample_step = max(1, min(result.width(), result.height()) // 300)
    samples = [
        view[y * stride + x]
        for y in range(0, result.height(), sample_step)
        for x in range(0, result.width(), sample_step)
    ]
    average = sum(samples) / max(1, len(samples))
    threshold = max(90, min(185, round(average * 0.88)))
    for y in range(result.height()):
        for x in range(result.width()):
            index = y * stride + x
            view[index] = 255 if view[index] >= threshold else 0
    return result


def _tile_regions(width: int, height: int) -> list[tuple[int, int, int, int]]:
    if width < 2 or height < 2:
        return []
    overlap_x, overlap_y = max(1, round(width * 0.12)), max(1, round(height * 0.12))
    middle_x, middle_y = width // 2, height // 2
    xs = ((0, min(width, middle_x + overlap_x)), (max(0, middle_x - overlap_x), width))
    ys = ((0, min(height, middle_y + overlap_y)), (max(0, middle_y - overlap_y), height))
    return [(left, top, right - left, bottom - top) for top, bottom in ys for left, right in xs]


def build_image_report(file_name: str, info: ImageInfo, ocr: OcrResult) -> ImageExposureReport:
    evidence = _detect_ocr_evidence(ocr) if ocr.available else []
    evidence.extend(_detect_metadata_evidence(info.metadata))
    evidence = _deduplicate(evidence)
    scores = {category: 0 for category in CATEGORIES}
    for item in evidence:
        scores[item.category] = min(CATEGORY_CAPS[item.category], scores[item.category] + item.points)
    if ocr.available and ocr.text.strip():
        status = "Enhanced local OCR completed using full-image and overlapping regional passes. Recognition can still miss stylized, blurred, or very small text."
    elif ocr.available:
        status = "Local OCR completed but found no readable text. Try a clearer image or crop around the relevant sign, badge, or profile details."
    else:
        status = f"OCR unavailable: {ocr.error}"
    return ImageExposureReport(file_name, info.width, info.height, tuple(evidence), scores, min(100, sum(scores.values())), tuple(dict.fromkeys(item.recommendation for item in evidence)), ocr.text, status)


def _detect_ocr_evidence(ocr: OcrResult) -> list[ImageEvidence]:
    evidence: list[ImageEvidence] = []
    lines = [line for line in ocr.lines if line.text.strip()]
    for index, line in enumerate(lines):
        clean = _clean_value(line.text)
        if not clean or len(clean) > 220:
            continue
        box = _line_box(line)
        for match in EMAIL_PATTERN.finditer(clean):
            evidence.append(_visible("Contact", "email visible in image", match.group(1), 12, "Remove, crop, blur, or replace unnecessary contact details before posting.", box=box))
        for match in PHONE_PATTERN.finditer(clean):
            value, digits = match.group(1).strip(), re.sub(r"\D", "", match.group(1))
            if 8 <= len(digits) <= 15 and not re.fullmatch(r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}", value):
                evidence.append(_visible("Contact", "possible phone number visible in image", value, 12, "Blur or crop public phone numbers that do not need to be visible.", "Medium", box))
        for match in HANDLE_PATTERN.finditer(clean):
            evidence.append(_visible("Identity", "social username visible in image", match.group(1), 5, "Review whether the visible username links this image to another public profile.", box=box))
        confidence = _institution_confidence(clean)
        if confidence:
            institution_value = _institution_value(lines, index, clean)
            evidence.append(_visible("Education & Work", "school or institution text visible in image", institution_value, 10, "Crop or blur school names, badges, uniforms, certificates, and campus signs before posting.", confidence, box))
        if WORK_PATTERN.search(clean):
            evidence.append(_visible("Education & Work", "company text visible in image", clean, 8, "Crop or blur employer names, badges, uniforms, and office signs when unnecessary.", box=box))
        if CLUB_PATTERN.search(clean):
            evidence.append(_visible("Education & Work", "organization or club text visible in image", clean, 6, "Review whether club, team, or organization text links the image to a routine or institution.", box=box))
        if ID_PATTERN.search(clean):
            evidence.append(_visible("Personal", "identity-card text visible in image", clean, 8, "Do not post readable student, employee, or identity cards; crop or blur them.", box=box))
        if LOCATION_PATTERN.search(clean) or POSTAL_PATTERN.search(clean):
            evidence.append(_visible("Location", "location text visible in image", clean, 10, "Crop or blur addresses, street signs, postal codes, and precise location text before posting.", box=box))
        if GRADE_PATTERN.search(clean):
            evidence.append(_visible("Education & Work", "grade or class text visible in image", clean, 5, "Crop or blur class and grade details when they are not necessary.", box=box))
        if INDIAN_PLATE_PATTERN.search(clean):
            evidence.append(_visible("Identity", "vehicle registration visible in image", clean, 7, "Blur readable vehicle registration numbers before posting publicly.", box=box))
        if _looks_like_name(clean) and _near_student_context(lines, index):
            evidence.append(_visible("Identity", "possible name near student context", clean, 5, "Check badges and cards for readable names; crop or blur them before sharing.", "Medium", box))
    return evidence


def _institution_confidence(text: str) -> str | None:
    if INSTITUTION_PATTERN.search(text):
        return "High"
    normalized = text.casefold().translate(str.maketrans({"0": "o", "1": "i", "5": "s", "8": "b"}))
    tokens = re.findall(r"[a-z]+", normalized)
    return "Medium" if any(SequenceMatcher(None, token, keyword).ratio() >= 0.78 for token in tokens for keyword in INSTITUTION_WORDS) else None


def _institution_value(lines, index: int, institution_text: str) -> str:
    """Join a nearby name line with generic text such as PUBLIC SCHOOL."""
    generic_words = {"public", "private", "international", "school", "college", "university", "academy", "institute"}
    institution_tokens = set(re.findall(r"[A-Za-z]+", institution_text.casefold()))
    if not institution_tokens or not institution_tokens.issubset(generic_words):
        return institution_text
    for candidate_index in (index - 1, index + 1, index - 2):
        if not 0 <= candidate_index < len(lines):
            continue
        candidate = _clean_value(lines[candidate_index].text)
        words = candidate.split()
        if not 1 <= len(words) <= 4 or len(candidate) < 4:
            continue
        if not all(re.fullmatch(r"[A-Za-z][A-Za-z.'-]*", word) for word in words):
            continue
        if any(pattern.search(candidate) for pattern in (INSTITUTION_PATTERN, CLUB_PATTERN, LOCATION_PATTERN, ID_PATTERN)):
            continue
        if candidate.upper() != candidate:
            continue
        return f"{candidate} {institution_text}"
    return institution_text


def _clean_value(text: str) -> str:
    value = " ".join(text.split()).strip()
    value = re.sub(r"^[\\|*/:;,_~`]+", "", value).strip()
    value = re.sub(r"[\\|]+$", "", value).strip()
    return value


def _looks_like_name(text: str) -> bool:
    words = text.split()
    blocked = {"public", "school", "student", "identity", "card", "campus", "club", "road"}
    return 2 <= len(words) <= 3 and all(re.fullmatch(r"[A-Za-z][A-Za-z.'-]*", word) for word in words) and not any(word.casefold() in blocked for word in words)


def _near_student_context(lines, index: int) -> bool:
    nearby = " ".join(line.text for line in lines[max(0, index - 1):index + 2])
    return bool(re.search(r"\b(student|admission)\b", nearby, re.I))


def _detect_metadata_evidence(metadata: dict[str, str]) -> list[ImageEvidence]:
    evidence: list[ImageEvidence] = []
    for key, value in metadata.items():
        lowered = key.casefold()
        if "gps" in lowered:
            evidence.append(_hidden("Location", "GPS coordinates embedded in image", value, 20, "Remove GPS metadata before sharing the image publicly."))
        elif "camera" in lowered or lowered in {"make", "model"}:
            evidence.append(_hidden("Metadata", "camera information embedded in image", f"{key}: {value}", 4, "Strip device metadata when it is not needed."))
        elif "date" in lowered or "time" in lowered:
            evidence.append(_hidden("Personal", "capture date/time embedded in image", value, 5, "Remove capture timestamps if they reveal routines or event timing."))
        elif "software" in lowered or "author" in lowered or "comment" in lowered or "description" in lowered:
            evidence.append(_hidden("Metadata", "descriptive metadata embedded in image", f"{key}: {value}", 3, "Review and remove author, editing, comment, and description metadata before sharing."))
    return evidence


def _visible(category: str, kind: str, value: str, points: int, recommendation: str, confidence: str = "High", box=None) -> ImageEvidence:
    return ImageEvidence(category=category, kind=kind, value=value, source="local OCR", visibility="Visible in pixels", explanation="A stranger viewing the public image may read this text.", recommendation=recommendation, points=points, confidence=confidence, box=box)


def _hidden(category: str, kind: str, value: str, points: int, recommendation: str) -> ImageEvidence:
    return ImageEvidence(category=category, kind=kind, value=value, source="image metadata", visibility="Easy to miss: embedded file metadata", explanation="The information may remain inside the public image file even when it is not visible in the pixels.", recommendation=recommendation, points=points, confidence="High")


def _deduplicate(evidence: list[ImageEvidence]) -> list[ImageEvidence]:
    groups: list[list[ImageEvidence]] = []
    for item in evidence:
        for group in groups:
            if _same_evidence(group[0], item):
                group.append(item)
                break
        else:
            groups.append([item])
    unique: list[ImageEvidence] = []
    for group in groups:
        canonical_counts = {
            _canonical_value(item.kind, item.value): sum(
                _canonical_value(other.kind, other.value) == _canonical_value(item.kind, item.value)
                for other in group
            )
            for item in group
        }
        best = max(
            group,
            key=lambda item: (
                canonical_counts[_canonical_value(item.kind, item.value)],
                _display_quality(item),
            ),
        )
        unique.append(replace(best, value=_clean_value(best.value)))
    return unique


def _same_evidence(first: ImageEvidence, second: ImageEvidence) -> bool:
    if first.kind != second.kind or first.category != second.category:
        return False
    left, right = _canonical_value(first.kind, first.value), _canonical_value(second.kind, second.value)
    if left == right:
        return True
    shorter, longer = sorted((left, right), key=len)
    if len(shorter) >= 4 and shorter in longer:
        return True
    ratio = SequenceMatcher(None, left, right).ratio()
    if "phone" in first.kind:
        return ratio >= 0.90 and _boxes_similar(first.box, second.box)
    if "location" in first.kind and POSTAL_PATTERN.search(first.value) and POSTAL_PATTERN.search(second.value):
        return ratio >= 0.78
    return ratio >= 0.84 and (_boxes_similar(first.box, second.box) or len(shorter) >= 7)


def _canonical_value(kind: str, value: str) -> str:
    normalized = value.casefold().translate(str.maketrans({"0": "o", "1": "i", "5": "s", "8": "b"}))
    if "phone" in kind:
        return re.sub(r"\D", "", value)
    if "vehicle registration" in kind:
        return re.sub(r"[^a-z0-9]", "", normalized)
    return re.sub(r"[^a-z0-9@]", "", normalized)


def _display_quality(item: ImageEvidence) -> tuple[int, int, int, int]:
    ascii_text = item.value.isascii()
    alphanumeric = len(re.sub(r"[^A-Za-z0-9]", "", item.value))
    useful_spacing = min(item.value.count(" "), 4)
    return (1 if item.confidence == "High" else 0, 1 if ascii_text else 0, alphanumeric, useful_spacing)


def _boxes_similar(first, second) -> bool:
    if not first or not second:
        return False
    ax, ay, aw, ah = first
    bx, by, bw, bh = second
    intersection_width = max(0.0, min(ax + aw, bx + bw) - max(ax, bx))
    intersection_height = max(0.0, min(ay + ah, by + bh) - max(ay, by))
    intersection = intersection_width * intersection_height
    smaller_area = max(1.0, min(aw * ah, bw * bh))
    return intersection / smaller_area >= 0.45


def _line_box(line) -> tuple[float, float, float, float] | None:
    if not line.words:
        return None
    left, top = min(word.x for word in line.words), min(word.y for word in line.words)
    right, bottom = max(word.x + word.width for word in line.words), max(word.y + word.height for word in line.words)
    return (left, top, right - left, bottom - top)
