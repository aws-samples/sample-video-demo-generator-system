"""DOM extraction using BeautifulSoup."""

from aws_lambda_powertools import Logger
from bs4 import BeautifulSoup, Tag

logger = Logger()


def parse_dom(html: str) -> dict:
    """Parse HTML and extract DOM structure information."""
    soup = BeautifulSoup(html, "html.parser")

    title = soup.title.string.strip() if soup.title and soup.title.string else ""

    headings = []
    for level in range(1, 7):
        for h in soup.find_all(f"h{level}"):
            text = h.get_text(strip=True)
            if text:
                headings.append({"level": level, "text": text})

    sections = []
    for tag in soup.find_all(["section", "main", "article", "aside", "nav"]):
        section_id = tag.get("id", "")
        section_class = " ".join(tag.get("class", []))
        sections.append({
            "tag": tag.name,
            "id": section_id,
            "class": section_class,
        })

    forms = []
    for form in soup.find_all("form"):
        forms.append({
            "action": form.get("action", ""),
            "method": form.get("method", "GET"),
            "id": form.get("id", ""),
            "input_count": len(form.find_all(["input", "textarea", "select"])),
        })

    total_elements = len(soup.find_all(True))
    depth = _calculate_depth(soup)

    return {
        "title": title,
        "headings": headings,
        "sections": sections,
        "forms": forms,
        "total_elements": total_elements,
        "depth": depth,
    }


def _calculate_depth(soup: BeautifulSoup, max_depth: int = 50) -> int:
    """Calculate maximum DOM nesting depth."""
    def _depth(tag: Tag, current: int) -> int:
        if current >= max_depth:
            return current
        children = [c for c in tag.children if isinstance(c, Tag)]
        if not children:
            return current
        return max(_depth(c, current + 1) for c in children)

    body = soup.body
    if not body:
        return 0
    return _depth(body, 0)
