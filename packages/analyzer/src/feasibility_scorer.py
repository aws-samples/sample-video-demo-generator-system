"""Automation feasibility scoring with weighted formula."""

from aws_lambda_powertools import Logger

from .models import DetectedFramework, FeasibilityScore, InteractiveElement

logger = Logger()


def calculate_feasibility(
    elements: list[InteractiveElement],
    dom_info: dict,
    frameworks: list[DetectedFramework],
) -> FeasibilityScore:
    """Calculate automation feasibility score (0-100)."""
    element_score = _score_element_accessibility(elements)
    nav_score = _score_navigation_clarity(dom_info)
    dynamic_score = _score_dynamic_content(frameworks, dom_info)
    auth_score = _score_auth_complexity(elements, dom_info)

    # Weighted average: 40% elements, 25% nav, 20% dynamic, 15% auth
    overall = (
        element_score * 0.40
        + nav_score * 0.25
        + dynamic_score * 0.20
        + auth_score * 0.15
    )

    challenges: list[str] = []
    recommendations: list[str] = []

    if element_score < 50:
        challenges.append("Many elements lack IDs or aria-labels")
        recommendations.append("Use data-testid attributes for reliable targeting")
    if dynamic_score < 50:
        challenges.append("Heavy dynamic content detected")
        recommendations.append("Add explicit waits for content loading")
    if auth_score < 50:
        challenges.append("Complex authentication flow detected")
        recommendations.append("Pre-authenticate via session injection")

    return FeasibilityScore(
        overall=round(overall, 1),
        element_accessibility=round(element_score, 1),
        navigation_clarity=round(nav_score, 1),
        dynamic_content=round(dynamic_score, 1),
        auth_complexity=round(auth_score, 1),
        challenges=challenges,
        recommendations=recommendations,
    )


def _score_element_accessibility(elements: list[InteractiveElement]) -> float:
    if not elements:
        return 50.0
    accessible = sum(
        1 for e in elements
        if e.aria_label or e.selector.startswith("#") or "data-testid" in e.selector
    )
    return min(100.0, (accessible / len(elements)) * 100)


def _score_navigation_clarity(dom_info: dict) -> float:
    score = 70.0  # baseline
    sections = dom_info.get("sections", [])
    nav_count = sum(1 for s in sections if s.get("tag") == "nav")
    if nav_count >= 1:
        score += 15
    headings = dom_info.get("headings", [])
    if len(headings) >= 3:
        score += 15
    return min(100.0, score)


def _score_dynamic_content(frameworks: list[DetectedFramework], dom_info: dict) -> float:
    score = 80.0
    spa_frameworks = {"React", "Angular", "Vue", "Next.js"}
    for fw in frameworks:
        if fw.name in spa_frameworks:
            score -= 15
    depth = dom_info.get("depth", 0)
    if depth > 20:
        score -= 10
    return max(0.0, min(100.0, score))


def _score_auth_complexity(elements: list[InteractiveElement], dom_info: dict) -> float:
    score = 90.0
    forms = dom_info.get("forms", [])
    login_forms = [f for f in forms if "login" in f.get("action", "").lower() or "auth" in f.get("action", "").lower()]
    if login_forms:
        score -= 20
    password_fields = [e for e in elements if "password" in e.selector.lower()]
    if password_fields:
        score -= 10
    return max(0.0, min(100.0, score))
