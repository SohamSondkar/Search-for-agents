"""load_page(): safe HTTP fetch plus parsing. Playwright only for near-empty pages."""
import asyncio
import ipaddress
import socket
import time
from datetime import datetime, timezone

import httpx

from app.config import settings
from app.schemas.models import AccountCredentials, Page, Section
from app.services.parsing import parse_html
from app.services.rendering import render
from app.utils.url_safety import DNSResolutionError, UnsafeURL, check_url

MAX_BYTES = 8_000_000
MAX_REDIRECTS = 5
# Kept back from the endpoint limit for parsing, checks and the response.
PROCESSING_RESERVE_SECONDS = 5.0
USER_AGENT = "search-for-agents/0.1"


class _FetchError(Exception):
    def __init__(self, access: str, reason: str):
        self.access, self.reason = access, reason


async def _safe_ips(url: httpx.URL) -> list[str]:
    """Resolve once and validate every address, so we connect to a checked IP."""
    await asyncio.to_thread(check_url, str(url))
    try:
        results = await asyncio.to_thread(
            socket.getaddrinfo, url.host, url.port or 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise DNSResolutionError(f"Could not resolve {url.host!r}") from exc
    addresses = [result[4][0] for result in results]
    if not addresses:
        raise DNSResolutionError(f"No addresses for {url.host!r}")
    for address in addresses:
        host = f"[{address}]" if ipaddress.ip_address(address).version == 6 else address
        check_url(f"{url.scheme}://{host}/")
    return addresses


def _verify_peer(stream, addresses: list[str]) -> None:
    """Fail closed unless the socket's peer is one of the validated addresses."""
    peer = stream.get_extra_info("server_addr") if stream else None
    allowed = {ipaddress.ip_address(a) for a in addresses}
    if not peer or ipaddress.ip_address(peer[0]) not in allowed:
        raise UnsafeURL("Connected peer is not a validated address")


def _origin(url: httpx.URL) -> tuple[str, str, int | None]:
    return url.scheme, url.host, url.port


async def _download(url: str, transport, timeout: float, cookie: str | None = None,
                    cookie_url: str = "", scripts: bool = False) -> tuple[str, str, str]:
    """Return (final_url, content_type, body), checking every redirect."""
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        await asyncio.to_thread(check_url, current)
        target = httpx.URL(current)
        addresses = await _safe_ips(target)
        # A new client per hop: no connection reuse across hostnames, no env proxy.
        async with httpx.AsyncClient(transport=transport, trust_env=False,
                                     timeout=timeout) as client:
            headers = {"Host": target.netloc.decode(), "User-Agent": USER_AGENT}
            # The cookie goes only to the origin the caller asked for.
            if cookie and _origin(target) == _origin(httpx.URL(cookie_url)):
                headers["Cookie"] = cookie

            async def trace(event: str, info: dict) -> None:
                # Runs after TCP connect, before TLS and any request bytes.
                if event == "connection.connect_tcp.complete":
                    _verify_peer(info["return_value"], addresses)

            request = client.build_request(
                "GET", target.copy_with(host=addresses[0]),
                headers=headers,
                extensions={"sni_hostname": target.host, "trace": trace})
            response = await client.send(request, stream=True)
            try:
                # Second check: still fails closed if the connect event never ran.
                _verify_peer(response.extensions.get("network_stream"), addresses)
                status = response.status_code
                if status in (301, 302, 303, 307, 308) and "location" in response.headers:
                    current = str(target.join(response.headers["location"]))
                    continue
                if status == 401:
                    raise _FetchError("login_required", "HTTP 401")
                if status in (403, 429):
                    raise _FetchError("blocked", f"HTTP {status}")
                if status in (404, 410):
                    raise _FetchError("not_found", f"HTTP {status}")
                if status >= 300:
                    raise _FetchError("error", f"HTTP {status}")
                kind = response.headers.get("content-type", "").split(";")[0].strip().lower()
                allowed = ["text/html", "application/xhtml+xml", "text/plain"]
                if scripts:  # files a rendered page asks for
                    allowed += ["application/javascript", "text/javascript", "application/json"]
                if kind not in allowed:
                    raise _FetchError("unsupported", f"Content type {kind or 'missing'}")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise _FetchError("unsupported", "Page is larger than the size limit")
                try:
                    text = body.decode(response.charset_encoding or "utf-8", errors="replace")
                except LookupError:
                    text = body.decode("utf-8", errors="replace")
                return current, kind, text
            finally:
                await response.aclose()
    raise _FetchError("error", "Too many redirects")


async def load_page(url: str, *, account: AccountCredentials | None = None,
                    large_source: bool = False,
                    transport: httpx.AsyncBaseTransport | None = None) -> Page:
    """Fetch and parse a page. Raises UnsafeURLError; other failures go in Page."""
    now = datetime.now(timezone.utc).isoformat()
    started = time.monotonic()
    limit = (settings.LARGE_SOURCE_TIMEOUT_SECONDS if large_source
             else settings.REQUEST_TIMEOUT_SECONDS)
    budget = limit - PROCESSING_RESERVE_SECONDS  # fetching and rendering only
    # Only a supplied cookie is used. Login flows are provider-specific and none
    # is implemented, so username, password and login_url are not sent anywhere.
    cookie = account.cookie if account else None

    def failed(access: str, reason: str) -> Page:
        return Page(url=url, access=access, error=reason, retrieved_at=now)

    if cookie and not (cookie.isascii() and cookie.isprintable()):
        return failed("login_required", "The supplied cookie is not a valid header value")
    try:
        final_url, kind, body = await asyncio.wait_for(
            _download(url, transport, budget, cookie, url), budget)
    except _FetchError as exc:
        return failed(exc.access, exc.reason)
    except (asyncio.TimeoutError, httpx.TimeoutException):
        return failed("timeout", "Timed out")
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        return failed("error", type(exc).__name__)

    if kind == "text/plain":
        sections = [Section(id="s1", heading="", level=0, text=body.strip())]
        return Page(url=final_url, access="ok", sections=sections, retrieved_at=now)

    title, updated, version, sections = parse_html(body)
    chars = sum(len(s.text) for s in sections)
    rendered = False
    remaining = budget - (time.monotonic() - started)
    if chars < 200 and "<script" in body.lower() and remaining > 3:
        fetched = (final_url, kind, body)

        async def fetch_for_browser(u: str):
            if u == final_url:  # already downloaded
                return fetched
            return await _download(u, transport, budget, cookie, url, scripts=True)

        try:
            html = await asyncio.wait_for(render(
                final_url, fetch_for_browser,
                min(remaining, 8)), remaining)
            result = parse_html(html)
            new_chars = sum(len(s.text) for s in result[3])
            if new_chars > chars:
                title, updated, version, sections = result
                body, chars, rendered = html, new_chars, True
        except Exception:
            pass  # keep the plain HTTP result
    access = "ok"
    if chars < 500 and 'type="password"' in body.lower():
        access = "login_required"
    return Page(url=final_url, title=title, access=access, rendered=rendered, updated=updated[:10] if updated else None,
                version=version, sections=sections, retrieved_at=now)
