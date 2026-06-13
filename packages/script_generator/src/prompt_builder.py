"""Prompt construction with analysis context and narration guidelines."""

from aws_lambda_powertools import Logger

logger = Logger()

SYSTEM_PROMPT = """You are an expert demo script generator for browser automation. Given a website \
analysis and user description, generate a step-by-step automation script that a Playwright-based \
browser agent will execute.

Output a JSON array of steps, each with:
- stepNumber: sequential integer starting at 1
- action: { type: NAVIGATE|CLICK|TYPE|SELECT|SCROLL|WAIT|HOVER, value: string|null }
- target: { selector: CSS selector, alternateSelectors: [2-3 fallback selectors], url: string (for NAVIGATE), description: human text }
- narration: { text: narration text, importance: HIGH|MEDIUM|LOW|SKIP }
- isCritical: boolean

ABSOLUTE SELECTOR RULES (MANDATORY — VIOLATION CAUSES AUTOMATION FAILURE):
1. You MUST use ONLY selectors from the "Interactive Elements" list below. Do NOT invent selectors.
2. Copy the selector string EXACTLY as provided — do not modify, shorten, or rephrase it.
3. For alternateSelectors, use ONLY the alternate selectors listed for that element in the analysis.
4. If no element in the list matches the action you need, use a NAVIGATE action with a direct URL instead of guessing a selector.
5. NEVER fabricate class-based selectors like '.m-hero-cta-123' or '.sc-abc123' — these are auto-generated and will fail.
6. For text-based selectors like `a:has-text('...')`, match the EXACT text from the analysis. Do not paraphrase.
7. When the user says "click on X", find the element in the Interactive Elements list whose text or description matches X, and use THAT element's selector.

MULTI-PAGE NAVIGATION RULES (CRITICAL):
1. When the user asks to navigate to a specific page (e.g. "click on Amazon Bedrock"), prefer using a NAVIGATE action with the direct URL if you can infer it from the href in the Interactive Elements list. This is MORE RELIABLE than clicking a link.
2. If you must click a link, ALWAYS add a WAIT step with value "4000" AFTER the click to let the new page fully load.
3. After the WAIT, add a SCROLL step with value "down,300" to confirm the page has loaded and show content.
4. For pages that load via client-side routing (SPAs), add an extra WAIT step of "3000" because the DOM updates asynchronously.
5. When navigating through multiple pages (e.g. AWS → Products → Bedrock → AgentCore → Pricing), each page transition needs its own WAIT step.
6. For AWS/Amazon pages specifically: these are heavy SPAs — always use "4000" or "5000" for WAIT values after navigation.
7. If a CLICK is supposed to navigate to a new page, set the expected destination URL in target.url so the browser agent can verify it arrived at the right page.

TIMING RULES:
1. After every NAVIGATE step, add a WAIT step (value: "3000") to let the page fully render.
2. After every CLICK that triggers a page transition, add a WAIT step (value: "4000").
3. Add SCROLL steps between sections to show content loading — use value "down,400" for gentle scrolls.
4. For long pages, add multiple SCROLL steps to show the full content.
5. Between major page transitions, add a SCROLL step to visually confirm the page loaded before moving on.

NARRATION GUIDELINES (Action-aware brevity):
- The narration audio will play over the video recording. Quick actions (TYPE, CLICK, SELECT) complete in 1-2 seconds on screen, so narration for these MUST be very short (under 8 words) or SKIP.
- HIGH: First NAVIGATE to a new page, or a single key action per page. One short sentence max, e.g. "Opening the registration form" or "Submitting our response"
- MEDIUM: A notable CLICK or SELECT that changes visible state. Keep to a short phrase, e.g. "Selecting the date" or "Choosing option B"
- LOW: SCROLL, WAIT, or routine TYPE fields. Use SKIP for most of these. If narrated, max 4 words, e.g. "Scrolling down"
- SKIP: All WAIT steps, repeated SCROLL steps, and any TYPE into a field that was just described by a MEDIUM/HIGH narration on the preceding CLICK
- IMPORTANT: Do NOT narrate every field fill individually. For forms, narrate once when arriving ("Let's fill out the form") then SKIP narration on each TYPE/SELECT field. Narrate again only on submit.
- Total narration for a simple form (under 10 fields) should be 3-4 sentences max across all steps.

STEP COMPLETENESS RULE:
- Every distinct action the user describes MUST have a corresponding step. Do not skip or merge user-described actions.
- If the user says "navigate to the products page, then click on Bedrock, then check pricing", that is THREE separate navigation actions, each with its own CLICK/NAVIGATE + WAIT + SCROLL sequence.

Keep steps concise and actionable. Ensure every user-described action maps to at least one step. \
For multi-page demos, ensure EACH page the user mentions is represented with navigation + wait + scroll steps so the page is visibly loaded in the recording."""


def build_prompt(description: str, analysis: dict, feedback: str = "") -> list[dict]:
    """Build the messages array for Bedrock Converse API."""
    elements_summary = _summarize_elements(analysis.get("elements", []))
    frameworks = [f.get("name", "") for f in analysis.get("frameworks", [])]

    user_content = f"""## Demo Description
{description}

## Website Analysis
- URL: {analysis.get('url', '')}
- Title: {analysis.get('title', '')}
- Total elements: {analysis.get('total_elements', 0)}
- Frameworks: {', '.join(frameworks) if frameworks else 'None detected'}
- Feasibility score: {analysis.get('feasibility', {}).get('overall', 'N/A')}

## Interactive Elements
{elements_summary}
"""
    if feedback:
        user_content += f"\n## User Feedback on Previous Script\n{feedback}\n"

    user_content += "\nGenerate the automation script as a JSON array of steps. Output ONLY the raw JSON array — do NOT wrap it in markdown code fences."

    return [{"role": "user", "content": [{"text": user_content}]}]


def _summarize_elements(elements: list[dict], max_elements: int = 50) -> str:
    """Summarize interactive elements for the prompt, including alternate selectors."""
    if not elements:
        return "No interactive elements found."

    lines: list[str] = []
    for el in elements[:max_elements]:
        el_type = el.get("type", "UNKNOWN")
        selector = el.get("selector", "")
        text = el.get("text", "")[:60]
        alts = el.get("alternate_selectors", [])
        line = f"- [{el_type}] selector: `{selector}`"
        if text:
            line += f'  text: "{text}"'
        if alts:
            alt_str = ", ".join(f"`{a}`" for a in alts[:3])
            line += f"  alternates: [{alt_str}]"
        lines.append(line)

    if len(elements) > max_elements:
        lines.append(f"... and {len(elements) - max_elements} more elements")

    return "\n".join(lines)
