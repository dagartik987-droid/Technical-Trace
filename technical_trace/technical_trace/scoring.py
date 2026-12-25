from technical_trace.models import CATEGORIES, Finding


CATEGORY_CAPS = {
    "Identity": 20,
    "Contact": 25,
    "Location": 20,
    "Education & Work": 15,
    "Personal": 10,
    "Metadata": 10,
}


def calculate_score(findings: tuple[Finding, ...]) -> tuple[int, dict[str, int]]:
    """Add declared finding points, capped per category and at 100 overall."""
    category_scores = {category: 0 for category in CATEGORIES}
    for finding in findings:
        if finding.category in category_scores:
            cap = CATEGORY_CAPS[finding.category]
            category_scores[finding.category] = min(
                cap, category_scores[finding.category] + finding.points
            )
    return min(100, sum(category_scores.values())), category_scores
