"""JavaScript framework detection."""

import re

from aws_lambda_powertools import Logger

from .models import DetectedFramework

logger = Logger()

_FRAMEWORK_PATTERNS: list[dict] = [
    {
        "name": "React",
        "patterns": [r"__REACT_DEVTOOLS", r"_reactRootContainer", r"data-reactroot", r"react\.production"],
        "implications": ["Virtual DOM may delay element availability", "Use data-testid selectors when available"],
    },
    {
        "name": "Angular",
        "patterns": [r"ng-version", r"\[ng-app\]", r"ng-controller", r"angular\.module"],
        "implications": ["Two-way binding may cause timing issues", "Use ng-model selectors"],
    },
    {
        "name": "Vue",
        "patterns": [r"__VUE__", r"data-v-[a-f0-9]", r"vue\.runtime", r"v-bind"],
        "implications": ["Reactive updates may need wait strategies", "Use data-v- attribute selectors"],
    },
    {
        "name": "jQuery",
        "patterns": [r"jquery", r"jQuery\.fn"],
        "implications": ["Generally automation-friendly", "Standard selectors work well"],
    },
    {
        "name": "Next.js",
        "patterns": [r"__NEXT_DATA__", r"_next/static"],
        "implications": ["Server-side rendering may affect initial load", "Route changes are client-side"],
    },
]


def detect_frameworks(html: str) -> list[DetectedFramework]:
    """Detect JavaScript frameworks from HTML content."""
    detected: list[DetectedFramework] = []

    for fw in _FRAMEWORK_PATTERNS:
        for pattern in fw["patterns"]:
            if re.search(pattern, html, re.IGNORECASE):
                detected.append(DetectedFramework(
                    name=fw["name"],
                    implications=fw["implications"],
                ))
                break

    logger.info("Frameworks detected", frameworks=[f.name for f in detected])
    return detected
