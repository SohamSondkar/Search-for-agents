"""Turn HTML into a title, dates and ordered sections."""
import json
import re
from datetime import datetime

from bs4 import BeautifulSoup, Comment, NavigableString, Tag
from dateutil import parser as dates
from pydantic import Field

from app.schemas.models import Section


class ParsedSection(Section):
    """Shared Section plus the hidden (untrusted) text found inside it."""
    hidden_text: list[str] = Field(default_factory=list)

_HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_SKIP = {"script", "style", "noscript", "svg", "iframe", "nav", "footer", "aside", "button"}
_BLOCKS = {"p", "div", "li", "tr", "br", "pre", "ul", "ol", "table", "section",
           "article", "blockquote", "dt", "dd"}
_HIDDEN_STYLE = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?![.\d])"
    r"|font-size\s*:\s*0(?:px|pt|em|rem|%)?\s*(?:;|!|$)", re.I)
_MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?"
_DATE = rf"(\d{{4}}-\d\d-\d\d|\d{{1,2}} {_MONTH},? \d{{4}}|{_MONTH} \d{{1,2}},? \d{{4}})"


def _text_date(text: str) -> str | None:
    """A labelled date written on the page, such as 'Last updated: 8 May 2026'."""
    for label in (r"(?:last[ -]updated|last[ -]modified|updated)", r"published"):
        match = re.search(rf"\b{label}(?: on)?\s*:?\s*{_DATE}", text, re.I)
        if match:
            try:
                return dates.parse(match.group(1)).date().isoformat()
            except (ValueError, OverflowError):
                pass
    return None


def _hidden_selectors(soup: BeautifulSoup) -> set[str]:
    """Simple .class and #id rules in <style> blocks that hide content."""
    found: set[str] = set()
    for style in soup.find_all("style"):
        css = re.sub(r"@media[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", style.string or "")
        for selectors, rules in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if _HIDDEN_STYLE.search(rules.strip()):
                found.update(s.strip() for s in selectors.split(",")
                             if re.fullmatch(r"\s*[.#][\w-]+\s*", s))
    return found


def _is_hidden(tag: Tag, selectors: set[str]) -> bool:
    names = {f".{c}" for c in tag.get("class", [])} | {f"#{tag.get('id')}"}
    return (bool(names & selectors) or tag.name == "template" or tag.has_attr("hidden")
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
    selectors = _hidden_selectors(soup)

    # Each entry: [heading, level, visible parts, hidden parts]
    found: list[list] = [["", 0, [], []]]

    def walk(node: Tag, in_pre: bool = False) -> None:
        for child in node.children:
            if isinstance(child, NavigableString):
                if isinstance(child, Comment):
                    note = " ".join(child.split())
                    if len(note.split()) >= 4 and not note.startswith("[if"):
                        found[-1][3].append(note)
                    continue
                if type(child) is not NavigableString:  # doctype etc.
                    continue
                found[-1][2].append(str(child) if in_pre else re.sub(r"\s+", " ", str(child)))
            elif _is_hidden(child, selectors):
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
            sections.append(ParsedSection(id=f"s{len(sections) + 1}", heading=heading,
                                    level=level, text=text, hidden_text=hidden))

    updated = updated or _text_date("\n".join(s.text for s in sections[:2]))
    first = next((s.heading for s in sections if s.level == 1), "")
    match = re.search(r"(?<![\d.])\d+\.\d+(?:\.\d+)?(?![\d.])", f"{title} | {first}")
    return title or first, updated, match.group() if match else None, sections
