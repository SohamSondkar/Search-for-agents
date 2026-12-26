"""Cached page loading shared by /inspect and /open, so section IDs match."""
from app.config import settings
from app.schemas.models import Page
from app.services.fetcher import load_page
from app.utils.cache import TTLCache

_cache = TTLCache(ttl=settings.CACHE_TTL_SECONDS)


async def get_page(url: str) -> Page:
    page = _cache.get(url)
    if page is None:
        page = await load_page(url)
        if page.access == "ok":  # do not remember temporary failures
            _cache.set(url, page)
    return page
