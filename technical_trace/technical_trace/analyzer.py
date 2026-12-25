from technical_trace.detector import detect_findings
from technical_trace.models import AnalysisReport
from technical_trace.parser import parse_html
from technical_trace.recommendations import build_recommendations
from technical_trace.scoring import calculate_score


def analyze_html(html: str, url: str) -> AnalysisReport:
    page = parse_html(html, url)
    findings = detect_findings(page)
    score, category_scores = calculate_score(findings)
    return AnalysisReport(
        page_title=page.title,
        findings=findings,
        category_scores=category_scores,
        exposure_score=score,
        recommendations=build_recommendations(findings),
    )
