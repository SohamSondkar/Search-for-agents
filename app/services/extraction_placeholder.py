"""TEMPORARY stand-in for M3's extract(): simple keyword matching.

It has no injection checks. Replace it with app/services/extraction.py.
"""
import re

from app.schemas.m2_placeholder import Evidence, Page


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


async def extract(page: Page, need: str, max_chars: int) -> list[Evidence]:
    wanted = _words(need)
    matches = []
    for section in page.sections:
        for line in section.text.split("\n"):
            quote = line.strip()
            found = wanted & _words(quote)
            if found:
                matches.append(Evidence(
                    url=page.url, section_id=section.id, heading=section.heading,
                    quote=quote, score=round(len(found) / len(wanted), 2)))
    chosen, used = [], 0
    for item in sorted(matches, key=lambda m: m.score, reverse=True):
        if used + len(item.quote) <= max_chars:
            chosen.append(item)
            used += len(item.quote)
    return chosen
