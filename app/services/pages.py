"""Cached page loading shared by /inspect and /open, so section IDs match."""
from app.schemas.m2_placeholder import Page
from app.services.fetcher import load_page
from app.utils.cache import TTLCache

_cache = TTLCache()


async def get_page(url: str) -> Page:
    page = _cache.get(url)
    if page is None:
        page = await load_page(url)
        if page.access == "ok":  # do not remember temporary failures
            _cache.set(url, page)
    return page
