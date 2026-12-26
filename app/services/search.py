"""Talks to the You.com Search API. Only this file knows the provider's format."""
import asyncio
import re
from urllib.parse import urlsplit

import httpx

from app.config import Settings
from app.schemas.models import SearchHit

SNIPPET_CHARS = 500


class SearchError(Exception):
    """The provider could not give us results. The message never contains the key."""


async def search(query: str, limit: int, settings: Settings) -> list[SearchHit]:
    headers = {"X-API-Key": settings.YDC_API_KEY}
    body = {"query": query, "count": limit}
    problem = "unknown error"

    async with httpx.AsyncClient(timeout=settings.SEARCH_TIMEOUT_SECONDS) as client:
        for attempt in range(2):  # one retry for temporary failures
            try:
                response = await client.post(settings.SEARCH_URL, json=body, headers=headers)
            except httpx.HTTPError as error:
                problem = f"could not reach search provider ({type(error).__name__})"
            else:
                if response.status_code == 200:
                    try:
                        return parse_results(response.json())
                    except ValueError:
                        raise SearchError("search provider sent invalid JSON")
                problem = f"search provider returned HTTP {response.status_code}"
                if response.status_code != 429 and response.status_code < 500:
                    break  # a bad key or bad request will not fix itself
            if attempt == 0:
                await asyncio.sleep(0.5)

    raise SearchError(problem)


def clean_text(text: str) -> str:
    """Swap characters that cannot be written as UTF-8 for "?"."""
    return text.encode("utf-8", "replace").decode("utf-8")


def parse_results(data) -> list[SearchHit]:
    """Read web and news results, skipping anything malformed."""
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, dict):
        raise SearchError("search provider sent an unexpected response")

    hits = []
    for group in ("web", "news"):
        for item in results.get(group) or []:
            if not isinstance(item, dict):
                continue
            url = item.get("url")
            if not isinstance(url, str) or url != clean_text(url) or not _is_web_url(url):
                continue
            published = item.get("page_age")
            hits.append(SearchHit(
                title=clean_text(str(item.get("title") or url)),
                url=url,
                snippet=clean_text(build_snippet(item.get("snippets"), item.get("description"))),
                published=clean_text(published) if isinstance(published, str) else None,
                provider_rank=len(hits),
            ))
    return hits


def build_snippet(snippets, description) -> str:
    """Join the provider's text, leaving out sentences we already have."""
    parts = (snippets if isinstance(snippets, list) else []) + [description]
    kept, seen = [], []
    for part in parts:
        if not isinstance(part, str):
            continue
        for piece in re.split(r"(?<=[.!?])\s+|\s*(?:\.{3,}|…)\s*", " ".join(part.split())):
            key = piece.lower().rstrip(".!?")
            # short pieces must match exactly; long ones may sit inside a longer sentence
            repeated = key in seen or (len(key) > 12 and any(key in old for old in seen))
            if key and not repeated:
                kept.append(piece)
                seen.append(key)
    return " ".join(kept)[:SNIPPET_CHARS]


def _is_web_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
        return parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:
        return False
