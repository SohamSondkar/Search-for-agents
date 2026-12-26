"""Cached page loading shared by /inspect and /open, so section IDs match."""
from app.config import settings
from app.schemas.models import AccountCredentials, Page
from app.services.fetcher import load_page
from app.utils.cache import TTLCache

_cache = TTLCache(ttl=settings.CACHE_TTL_SECONDS)


async def get_page(url: str, account: AccountCredentials | None = None,
                   large_source: bool = False) -> Page:
    # Requests with any account value never read from or write to the shared cache.
    private = account is not None and any(account.model_dump().values())
    page = None if private else _cache.get(url)
    if page is None:
        page = await load_page(url, account=account, large_source=large_source)
        if page.access == "ok" and not private:  # do not remember temporary failures
            _cache.set(url, page)
    return page
