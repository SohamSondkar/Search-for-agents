"""Turn HTML into a title, dates and ordered sections."""
import json
import re
from datetime import datetime

from bs4 import BeautifulSoup, NavigableString, Tag

from app.schemas.m2_placeholder import Section

_HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_SKIP = {"script", "style", "noscript", "svg", "iframe", "nav", "footer", "aside", "button"}
_BLOCKS = {"p", "div", "li", "tr", "br", "pre", "ul", "ol", "table", "section",
           "article", "blockquote", "dt", "dd"}
_HIDDEN_STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)


def _is_hidden(tag: Tag) -> bool:
    return (tag.name == "template" or tag.has_attr("hidden")
            or str(tag.get("aria-hidden", "")).lower() == "true"
            or bool(_HIDDEN_STYLE.search(str(tag.get("style", "")))))


def _clean(text: str) -> str:
    lines = (line.rstrip() for line in text.split("\n"))
    return "\n".join(line for line in lines if line.strip()).strip()


def _iso(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return value


def _page_date(soup: BeautifulSoup) -> str | None:
    """Last-updated date first, then publish date. Never guessed."""
    linked: list[dict] = []
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except ValueError:
            continue
        if isinstance(data, dict):
            data = data.get("@graph", [data])
        if isinstance(data, list):
            linked += [item for item in data if isinstance(item, dict)]
    for meta_name, ld_key in (("article:modified_time", "dateModified"),
                              ("article:published_time", "datePublished")):
        tag = soup.find("meta", property=meta_name)
        for value in [tag.get("content") if tag else None] + [d.get(ld_key) for d in linked]:
            if _iso(value):
                return _iso(value)
    return None


def parse_html(html: str) -> tuple[str, str | None, str | None, list[Section]]:
    """Return (title, updated, version, sections)."""
    soup = BeautifulSoup(html, "html.parser")
    updated = _page_date(soup)
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    root = soup.find("main") or soup.body or soup

    # Each entry: [heading, level, visible parts, hidden parts]
    found: list[list] = [["", 0, [], []]]

    def walk(node: Tag, in_pre: bool = False) -> None:
        for child in node.children:
            if isinstance(child, NavigableString):
                if type(child) is not NavigableString:  # comments, doctype
                    continue
                found[-1][2].append(str(child) if in_pre else re.sub(r"\s+", " ", str(child)))
            elif _is_hidden(child):
                for junk in child.find_all(["script", "style"]):
                    junk.extract()
                text = child.get_text(" ", strip=True)
                if text:
                    found[-1][3].append(text)
            elif child.name in _SKIP:
                continue
            elif child.name in _HEADINGS:
                heading = " ".join(child.get_text().split()).rstrip("¶# ")
                found.append([heading, int(child.name[1]), [], []])
            else:
                block = child.name in _BLOCKS
                if block:
                    found[-1][2].append("\n")
                walk(child, in_pre or child.name == "pre")
                if child.name in {"td", "th"}:
                    found[-1][2].append(" | ")
                if block:
                    found[-1][2].append("\n")

    walk(root)

    sections = []
    for heading, level, visible, hidden in found:
        text = _clean("".join(visible))
        if heading or text or hidden:
            sections.append(Section(id=f"s{len(sections) + 1}", heading=heading,
                                    level=level, text=text, hidden_text=hidden))

    first = next((s.heading for s in sections if s.level == 1), "")
    match = re.search(r"(?<![\d.])\d+\.\d+(?:\.\d+)?(?![\d.])", f"{title} | {first}")
    return title or first, updated, match.group() if match else None, sections
