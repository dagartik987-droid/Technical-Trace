from pathlib import Path

from technical_trace.image_models import ImageExposureReport


def format_image_report(report: ImageExposureReport) -> str:
    lines = [
        "TECHNICAL TRACE - IMAGE PRIVACY REPORT",
        "=" * 38,
        f"File: {report.file_name}",
        f"Dimensions: {report.width} × {report.height}",
        f"Overall image exposure score: {report.exposure_score}/100",
        "",
        report.ocr_status,
        "",
        "Important: OCR reports readable evidence, not identity certainty. Technical Trace does not use face recognition, identify people, or guess a school from appearance alone.",
        "",
        "WHAT IS VISIBLE",
        "-" * 15,
    ]
    if report.evidence:
        for number, item in enumerate(report.evidence, start=1):
            confidence = f" ({item.confidence.lower()} confidence)" if item.confidence != "High" else ""
            lines.append(f"{number}. {item.kind}: {item.value}{confidence}")
    else:
        lines.extend(
            [
                "No supported evidence was detected.",
                "This does not prove that the image reveals no personal information.",
            ]
        )
    risk_map = {
        "Identity": "The image may help connect the photo to a person, account, badge, or vehicle.",
        "Contact": "Visible contact details could invite unwanted messages, spam, scams, or impersonation attempts.",
        "Location": "Location clues may reveal a precise place, campus, regular route, or routine.",
        "Education & Work": "School, workplace, class, or club details may reveal where someone studies, works, or regularly attends.",
        "Personal": "IDs, schedules, dates, or personal details may support profiling or social-engineering attempts.",
        "Metadata": "Hidden file metadata may disclose device or creation details that are not obvious from the picture itself.",
    }
    present = {item.category for item in report.evidence}
    lines.extend(["", "WHAT THIS INFORMATION COULD REVEAL", "-" * 34])
    risks = [text for category, text in risk_map.items() if category in present]
    lines.extend(f"- {risk}" for risk in risks or ["No supported risk was confirmed, but OCR can miss difficult text."])
    lines.extend(["", "SAFER SHARING SUGGESTIONS", "-" * 25])
    lines.extend(f"- {recommendation}" for recommendation in report.recommendations or ("Inspect the image manually before posting it publicly.",))
    if report.extracted_text:
        lines.extend(["OCR TEXT (for verification)", "-" * 27, report.extracted_text, ""])
    return "\n".join(lines)


def save_image_report(path: str | Path, report: ImageExposureReport) -> None:
    Path(path).write_text(format_image_report(report), encoding="utf-8")
