"""Turn page sections into contract slices. slice_id is the section id."""
import re

from app.schemas.m2_placeholder import Page, Section

MAX_SLICES = 150  # keeps /inspect well under 64 KiB
MAX_TITLE = 120


def kind(section: Section) -> str:
    """'table' if most lines are table rows. Only 'table' is shown in the guide."""
    lines = section.text.split("\n")
    rows = sum(" | " in line for line in lines)
    return "table" if rows > len(lines) / 2 else "text"


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def outline(page: Page, query: str) -> list[dict]:
    """List slices, best query match first (page order breaks ties)."""
    wanted = _words(query)
    usable = [s for s in page.sections if s.text]
    usable.sort(key=lambda s: len(wanted & _words(f"{s.heading} {s.text}")), reverse=True)
    return [{"slice_id": s.id, "kind": kind(s),
             "title": (s.heading or page.title or "Introduction")[:MAX_TITLE],
             "tokens": max(1, len(s.text) // 4)}  # rough estimate
            for s in usable[:MAX_SLICES]]


def warnings_for(page: Page, sections: list[Section]) -> list[dict]:
    found = []
    if page.access != "ok":
        found.append({"code": page.access, "detail": page.error or "Page is not readable."})
    if any(s.hidden_text for s in sections):
        found.append({"code": "hidden_text", "detail": "Hidden text was left out."})
    return found
