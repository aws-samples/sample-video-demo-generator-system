"""Main analysis orchestration — cache check, fetch, parse, score.

Uses AgentCore Browser (Playwright over CDP) to render SPAs and extract
the fully-rendered DOM, instead of static HTTP fetch which only sees
server-rendered HTML.
"""

import os
import uuid

import httpx
from aws_lambda_powertools import Logger

from .cache_manager import CacheManager
from .dom_parser import parse_dom
from .element_extractor import extract_elements
from .feasibility_scorer import calculate_feasibility
from .framework_detector import detect_frameworks
from .models import WebsiteAnalysis

logger = Logger()
cache = CacheManager()

REGION = os.environ.get("AWS_REGION", "us-east-1")
BROWSER_IDENTIFIER = os.environ.get("AGENTCORE_BROWSER_ID", "")


def analyze_website(url: str, request_id: str) -> WebsiteAnalysis:
    """Orchestrate full website analysis with caching."""
    # Check cache first
    cached = cache.get(url)
    if cached:
        logger.info("Cache hit", url=url)
        cached.cached = True
        return cached

    # Fetch page content using browser rendering for full SPA support
    logger.info("Fetching page via browser rendering", url=url)
    html = _fetch_page_with_browser(url)

    # Parse and analyze
    dom_info = parse_dom(html)
    elements = extract_elements(html)
    frameworks = detect_frameworks(html)
    feasibility = calculate_feasibility(elements, dom_info, frameworks)

    analysis = WebsiteAnalysis(
        analysis_id=str(uuid.uuid4()),
        url=url,
        title=dom_info.get("title", ""),
        elements=elements,
        frameworks=frameworks,
        feasibility=feasibility,
        total_elements=dom_info.get("total_elements", 0),
        dom_depth=dom_info.get("depth", 0),
    )

    # Cache result
    cache.put(url, analysis)
    logger.info("Analysis complete", url=url, element_count=len(elements))

    return analysis


def _fetch_page_with_browser(url: str) -> str:
    """Render page via AgentCore Browser and return the fully-rendered DOM HTML.

    This connects to a managed Chrome instance via CDP, navigates to the URL,
    waits for the SPA to finish rendering, then extracts document.documentElement.outerHTML.
    Falls back to static HTTP fetch if AgentCore Browser is unavailable.
    """
    try:
        from bedrock_agentcore.tools import browser_session

        identifier = BROWSER_IDENTIFIER or None
        logger.info("Starting AgentCore Browser for analysis", url=url, region=REGION)

        with browser_session(
            region=REGION,
            viewport={"width": 1920, "height": 1080},
            identifier=identifier,
        ) as client:
            ws_url, headers = client.generate_ws_headers()
            logger.info("AgentCore session ready", session_id=client.session_id)

            pw = None
            browser = None
            context = None
            page = None
            try:
                from playwright.sync_api import sync_playwright
                pw = sync_playwright().start()
                browser = pw.chromium.connect_over_cdp(ws_url, headers=headers)
                context = browser.new_context(
                    viewport={"width": 1920, "height": 1080},
                    ignore_https_errors=True,
                )
                page = context.new_page()

                # Navigate and wait for SPA rendering
                try:
                    page.goto(url, wait_until="networkidle", timeout=45000)
                except Exception:
                    logger.warning("networkidle timed out, falling back to load")
                    page.goto(url, wait_until="load", timeout=30000)

                # Extra wait for lazy-loaded JS content
                page.wait_for_timeout(3000)

                # Scroll down to trigger lazy-loaded elements, then back up
                page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
                page.wait_for_timeout(1500)
                page.evaluate("window.scrollTo(0, 0)")
                page.wait_for_timeout(1000)

                # Extract the fully-rendered DOM
                html = page.evaluate("document.documentElement.outerHTML")
                logger.info("Browser-rendered DOM extracted", url=url, html_len=len(html))
            finally:
                # Tear down in reverse order, guarding each call so a
                # half-initialised state (e.g. ``sync_playwright().start()``
                # raising) does not leave the AgentCore browser session
                # leaked or trigger an ``AttributeError`` on ``None.stop()``.
                if page is not None:
                    try:
                        page.close()
                    except Exception as exc:  # noqa: BLE001
                        logger.debug("page.close failed", error=str(exc))
                if context is not None:
                    try:
                        context.close()
                    except Exception as exc:  # noqa: BLE001
                        logger.debug("context.close failed", error=str(exc))
                if browser is not None:
                    try:
                        browser.close()
                    except Exception as exc:  # noqa: BLE001
                        logger.debug("browser.close failed", error=str(exc))
                if pw is not None:
                    try:
                        pw.stop()
                    except Exception as exc:  # noqa: BLE001
                        logger.debug("playwright.stop failed", error=str(exc))

            return html

    except Exception as e:
        logger.warning(
            "AgentCore Browser unavailable, falling back to static fetch",
            error=str(e)[:200],
        )
        return _fetch_page_static(url)


def _fetch_page_static(url: str, timeout: float = 30.0) -> str:
    """Fallback: static HTTP fetch (no JS rendering)."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml",
    }
    with httpx.Client(timeout=timeout, follow_redirects=True, verify=True) as client:
        response = client.get(url, headers=headers)
        response.raise_for_status()
        return response.text
