from technical_trace.models import Finding


RECOMMENDATIONS = {
    "Identity": "Review whether your full identifying name needs to be displayed publicly.",
    "Contact": "Consider using limited-purpose contact details and remove any phone number or email that does not need to be public.",
    "Location": "Reduce location precision where possible—for example, show a region instead of a street address.",
    "Education & Work": "Check whether public school and employer details are necessary and current.",
    "Personal": "Remove personal details that are not needed for the page's purpose.",
    "Metadata": "Review page metadata because search engines and link previews may expose it even when it is not prominent on the page.",
}


def build_recommendations(findings: tuple[Finding, ...]) -> tuple[str, ...]:
    present_categories = {finding.category for finding in findings}
    return tuple(
        recommendation
        for category, recommendation in RECOMMENDATIONS.items()
        if category in present_categories
    )
