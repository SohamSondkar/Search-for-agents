"""POST /find, following the official "agent-search/1" contract."""
import asyncio
from datetime import datetime, timedelta, timezone
from itertools import zip_longest

from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse

from app.config import Settings, settings as shared_settings
from app.schemas.models import FindRequest, FindResponse, FindResult, FindResultItem, SearchHit
from app.services.freshness import parse_date
from app.services.ranking import AUTHORITY, rank, role_focus, source_type, tokenize
from app.services.search import SearchError, clean_text, search
from app.services.site_search import SiteError, search_site
from app.utils.find_cache import TTLCache

MAX_RESULTS = 10
MAX_REPLY_BYTES = 64 * 1024  # official limit for a /find reply
router = APIRouter()
cache = TTLCache()


def error_reply(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


def get_settings() -> Settings:
    return shared_settings


def get_transport():
    return None  # tests replace this to fake the site


@router.post("/find", response_model=FindResponse)
async def find(request: FindRequest, settings: Settings = Depends(get_settings),
               transport=Depends(get_transport)):
    query = " ".join(clean_text(request.query).split())
    if not query:
        return error_reply(400, "unsupported", "query must not be blank")
    role = clean_text(request.role) if request.role else None
    if request.source:
        # search only that site, never the web; not cached, as it may be behind a login
        cookie = request.account.cookie if request.account else None
        try:
            hits = await search_site(request.source.search_url, query, cookie, transport)
        except SiteError as error:
            return error_reply(error.status, error.code, str(error))
    else:
        if not settings.YDC_API_KEY:
            return error_reply(503, "internal", "YDC_API_KEY is not set. Add it to your .env file.")
        focus = role_focus(role)
        hits = cache.get((query, focus))
        if hits is None:
            try:
                hits = await gather_hits(query, focus, settings)
            except SearchError as error:
                return error_reply(502, "internal", str(error))
            if hits:
                cache.set((query, focus), hits, settings.CACHE_TTL_SECONDS)

    ranked = rank(query, hits, role=role)
    if request.freshness:
        ranked = apply_freshness(ranked, request.freshness.max_age_days)
    ranked = [r for r in ranked if len(r.url) <= 2000]  # one huge URL is no use to an agent
    items = [to_result(query, r) for r in ranked[:MAX_RESULTS]]
    # send the very bytes that were measured
    return Response(content=serialize_within_limit(items), media_type="application/json")


def serialize_within_limit(items: list[FindResultItem]) -> bytes:
    """JSON for the reply, dropping the lowest-ranked results until it fits."""
    kept = list(items)
    while True:
        body = FindResponse(results=kept).model_dump_json().encode("utf-8")
        if len(body) <= MAX_REPLY_BYTES or not kept:
            return body
        kept.pop()


async def gather_hits(query: str, focus: str, settings: Settings) -> list[SearchHit]:
    """Search for the question, and also for the question as this role would ask it."""
    queries = [query] + ([f"{query} {focus}"] if focus else [])
    replies = await asyncio.gather(
        *(search(q, settings.SEARCH_CANDIDATES, settings) for q in queries),
        return_exceptions=True,
    )
    if isinstance(replies[0], BaseException):
        raise replies[0]
    good = [r for r in replies if not isinstance(r, BaseException)]
    # take turns, so neither search is pushed to the bottom
    return [hit for group in zip_longest(*good) for hit in group if hit]


def apply_freshness(ranked: list[FindResult], max_age_days: int) -> list[FindResult]:
    """Drop pages known to be too old. Undated pages go after the dated ones."""
    try:
        oldest = datetime.now(timezone.utc) - timedelta(days=max_age_days)
    except OverflowError:
        return ranked
    dated, undated = [], []
    for result in ranked:
        date = parse_date(result.published)
        if date is None:
            undated.append(result)
        elif date >= oldest:
            dated.append(result)
    return dated + undated


def to_result(query: str, ranked: FindResult) -> FindResultItem:
    date = parse_date(ranked.published)
    # "why" is written by us, so text from a web page cannot slip instructions into it
    matched = sorted(set(tokenize(query)) & set(tokenize(f"{ranked.title} {ranked.snippet}")))
    kind = source_type(query, ranked.url)  # may be "official_repository"
    why = f"{kind.replace('_', ' ')} source"
    if matched:
        why += "; matches: " + ", ".join(matched)
    return FindResultItem(
        url=ranked.url,
        title=ranked.title[:200],
        date=date.date() if date else None,
        trust=AUTHORITY[kind],
        why=why[:300],
    )
