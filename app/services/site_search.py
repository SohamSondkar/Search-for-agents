"""Search one given site (source.search_url). Fallback: the official format is unpublished."""
import asyncio
import html
import json
import unicodedata
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from app.schemas.models import SearchHit
from app.services.fetcher import _download, _FetchError
from app.services.parsing import _hidden_selectors, _is_hidden
from app.services.ranking import tokenize
from app.services.search import SearchError, clean_text
from app.services.security import check_injection
from app.utils.url_safety import DNSResolutionError, UnsafeURLError

TIMEOUT_SECONDS = 15.0
QUERY_NAMES = {"q", "query", "search", "s", "term", "keywords", "keyword", "k", "text"}


class SiteError(SearchError):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code = status, code


def fill_url(url: str, query: str) -> str | None:
    """Put the query where the URL itself shows it belongs, else None."""
    for mark in ("{query}", "%7Bquery%7D", "%7bquery%7d"):
        if mark in url:
            return url.replace(mark, quote(query, safe=""))
    parts = urlsplit(url)
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    empty = [i for i, (_, value) in enumerate(pairs) if not value]
    named = [i for i in empty if pairs[i][0].lower() in QUERY_NAMES]
    if named or len(empty) == 1:
        index = (named or empty)[0]
        pairs[index] = (pairs[index][0], query)
        return urlunsplit(parts._replace(query=urlencode(pairs)))
    return None


def form_url(page_url: str, body: str, query: str) -> str | None:
    """The address a GET search form on the page would open."""
    for form in BeautifulSoup(body, "html.parser").find_all("form"):
        if (form.get("method") or "get").lower() != "get":
            continue
        inputs = form.find_all("input")
        box = next((i for i in inputs if i.get("name")
                    and (i.get("type") or "text").lower() in ("text", "search")), None)
        if box is None:
            continue
        pairs = [(i["name"], i.get("value", "")) for i in inputs
                 if i.get("name") and (i.get("type") or "").lower() == "hidden"]
        pairs.append((box["name"], query))
        target = urlsplit(urljoin(page_url, form.get("action") or page_url))
        if target.netloc.lower() != urlsplit(page_url).netloc.lower():
            continue  # never send the query to another site
        return urlunsplit(target._replace(query=urlencode(pairs), fragment=""))
    return None


def drop_hidden(soup: BeautifulSoup) -> None:
    """Remove elements a reader cannot see (same rules as /inspect and /open)."""
    selectors = _hidden_selectors(soup)
    for tag in soup.find_all(True):
        if not tag.decomposed and _is_hidden(tag, selectors):
            tag.decompose()


def plain(text: str, markup: bool = False) -> str:
    """Decode entities and invisible characters, so the checker sees what is said."""
    text = html.unescape(text)
    if markup and "<" in text:
        soup = BeautifulSoup(text, "html.parser")
        drop_hidden(soup)
        for tag in soup(["script", "style"]):
            tag.decompose()
        text = soup.get_text(" ")
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    return " ".join(clean_text(text).split())


def make_hits(rows, markup: bool = False) -> list[SearchHit]:
    rows = [(url, plain(title, markup), plain(snippet, markup), date)
            for url, title, snippet, date in rows]
    # leave out any address whose title or text tries to give the agent orders
    bad = {url for url, title, snippet, _ in rows
           if check_injection(title) or check_injection(snippet)}
    hits, seen = [], set(bad)
    for url, title, snippet, date in rows:
        if url in seen or url != clean_text(url) or len(url) > 2000:
            continue
        try:
            if urlsplit(url).scheme not in ("http", "https") or not urlsplit(url).hostname:
                continue
        except ValueError:
            continue
        seen.add(url)
        hits.append(SearchHit(
            url=url, title=title[:300] or url, snippet=snippet[:500],
            published=clean_text(date) if date else None, provider_rank=len(hits)))
    return hits


def parse_json(page_url: str, data) -> list[SearchHit]:
    if isinstance(data, dict):
        data = next((data[k] for k in ("results", "items", "data")
                     if isinstance(data.get(k), list)), None)
    if not isinstance(data, list):
        raise SiteError(502, "unsupported", "The search reply has an unknown format")

    def text(item, *names):
        return next((item[n] for n in names if isinstance(item.get(n), str) and item[n]), "")

    rows = []
    for item in data:
        if isinstance(item, dict) and text(item, "url", "link"):
            try:
                url = urljoin(page_url, text(item, "url", "link"))
            except ValueError:
                continue
            rows.append((url, text(item, "title", "name"),
                         text(item, "snippet", "description", "summary"),
                         text(item, "date", "published", "page_age")))
    return make_hits(rows, markup=True)


def parse_links(page_url: str, body: str) -> list[SearchHit]:
    soup = BeautifulSoup(body, "html.parser")
    drop_hidden(soup)  # before <style> goes: its rules say what is hidden
    for tag in soup(["script", "style", "nav", "header", "footer", "template"]):
        tag.decompose()
    rows = []
    for link in soup.find_all("a", href=True):
        title = link.get_text(" ", strip=True)
        try:
            url = urljoin(page_url, link["href"]).split("#")[0]
        except ValueError:
            continue
        if not title or url == page_url.split("#")[0]:
            continue
        box = link.find_parent(["li", "article", "tr", "div"])
        # nearby text only counts when the box belongs to this one result
        if box is not None and len(box.find_all("a", href=True)) > 1:
            box = None
        time = box.find("time") if box else None
        rows.append((url, title, box.get_text(" ", strip=True) if box else "",
                     time.get("datetime") if time else None))
    return make_hits(rows)


async def search_site(search_url: str, query: str, cookie: str | None = None,
                      transport=None) -> list[SearchHit]:
    if cookie and not (cookie.isascii() and cookie.isprintable()):
        cookie = None

    async def get(url):
        # scripts=True is the downloader's switch that also accepts JSON.
        # The cookie only ever goes to the origin of search_url.
        return await _download(url, transport, TIMEOUT_SECONDS, cookie, search_url, scripts=True)

    async def run():
        filled = fill_url(search_url, query)
        final, kind, body = await get(filled or search_url)
        searched = filled is not None
        if not searched and "json" not in kind:
            target = form_url(final, body, query)
            if target:
                final, kind, body = await get(target)
                searched = True
        if "json" in kind or body.lstrip().startswith(("{", "[")):
            try:
                hits = parse_json(final, json.loads(body))
            except (ValueError, RecursionError):
                raise SiteError(502, "unsupported", "The search reply is not valid JSON") from None
        else:
            hits = parse_links(final, body)
        if not searched:
            # nothing was searched for us, so keep only what matches the question
            words = set(tokenize(query))
            hits = [h for h in hits if words & set(tokenize(f"{h.title} {h.snippet}"))]
        return hits

    try:
        return await asyncio.wait_for(run(), TIMEOUT_SECONDS)
    except (UnsafeURLError, DNSResolutionError):
        raise SiteError(400, "blocked", "search_url is not a safe public address") from None
    except _FetchError as error:
        code = {"login_required": "blocked", "blocked": "blocked",
                "not_found": "not_found", "unsupported": "unsupported"}.get(error.access, "internal")
        raise SiteError(502, code, "The site search could not be read") from None
    except SiteError:
        raise
    except Exception:  # timeouts, connection errors, broken pages
        raise SiteError(502, "internal", "The site search failed") from None
