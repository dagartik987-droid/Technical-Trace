from __future__ import annotations

from pathlib import Path

from technical_trace.models import AnalysisReport
from technical_trace.scoring import CATEGORY_CAPS


def format_report(
    report: AnalysisReport,
    analyzed_url: str,
    category_filter: str | None = None,
) -> str:
    lines = [
        "TECHNICAL TRACE - PUBLIC EXPOSURE REPORT",
        "=" * 43,
        f"URL: {analyzed_url}",
        f"Page: {report.page_title}",
        f"Exposure score: {report.exposure_score}/100",
        "",
        "Important: This score summarizes supported public signals detected on",
        "the supplied webpage. It is not a danger probability or a guarantee",
        "that all information on the page was found.",
        "",
        "CATEGORY SCORES",
        "-" * 15,
    ]
    lines.extend(f"{category}: {score}" for category, score in report.category_scores.items())

    visible_findings = tuple(
        finding
        for finding in report.findings
        if category_filter is None or finding.category == category_filter
    )
    lines.extend(["", "PUBLICLY VISIBLE FINDINGS", "-" * 25])
    if category_filter:
        lines.append(f"On-screen category filter: {category_filter}")
        lines.append("")
    if visible_findings:
        for number, finding in enumerate(visible_findings, start=1):
            lines.extend(
                [
                    f"{number}. [{finding.category}] {finding.kind}",
                    f"   Value: {finding.value}",
                    f"   Source: {finding.source}",
                    f"   Visibility: {finding.visibility}",
                    f"   Points: +{finding.points} before category cap",
                    f"   Why it matters: {finding.explanation}",
                    "",
                ]
            )
    elif category_filter:
        lines.extend(
            [
                f"No supported findings were detected in {category_filter}.",
                "The overall score and category totals above remain unchanged.",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "No supported explicit signals were detected.",
                "This does not prove that the page contains no personal information.",
                "",
            ]
        )

    lines.extend(["RECOMMENDATIONS", "-" * 15])
    if report.recommendations:
        lines.extend(f"- {recommendation}" for recommendation in report.recommendations)
    else:
        lines.append("No category-specific recommendation was generated.")

    lines.extend(
        [
            "",
            "SCOPE",
            "-" * 5,
            "Technical Trace analyzes only the user-supplied public webpage.",
            "It does not log in, bypass privacy settings, match identities across",
            "platforms, or extract private information.",
            "",
        ]
    )
    return "\n".join(lines)


def save_report(path: str | Path, report: AnalysisReport, analyzed_url: str) -> None:
    Path(path).write_text(format_report(report, analyzed_url), encoding="utf-8")


def format_filtered_findings(report: AnalysisReport, category: str) -> str:
    """Create a concise on-screen view for one selected category."""
    findings = tuple(finding for finding in report.findings if finding.category == category)
    score = report.category_scores.get(category, 0)
    cap = CATEGORY_CAPS[category]
    lines = [
        f"{category.upper()} FINDINGS",
        "=" * (len(category) + 9),
        f"Category score: {score}/{cap}",
        "",
    ]
    if findings:
        for number, finding in enumerate(findings, start=1):
            lines.extend(
                [
                    f"{number}. {finding.kind}",
                    f"   Value: {finding.value}",
                    f"   Source: {finding.source}",
                    f"   Visibility: {finding.visibility}",
                    f"   Points: +{finding.points} before category cap",
                    f"   Why it matters: {finding.explanation}",
                    "",
                ]
            )
    else:
        lines.extend(
            [
                "No supported explicit signals were detected in this category.",
                "This does not prove that the page contains no such information.",
                "",
            ]
        )
    lines.append("Choose All categories to return to the complete report.")
    return "\n".join(lines)
