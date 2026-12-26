"""load_page(): safe HTTP fetch plus parsing. Playwright fallback comes later."""
import asyncio
import ipaddress
import socket
from datetime import datetime, timezone

import httpx

from app.schemas.m2_placeholder import Page, Section
from app.services.parsing import parse_html
from app.utils.url_safety import DNSResolutionError, check_url

MAX_BYTES = 2_000_000
TIMEOUT = 10.0
MAX_REDIRECTS = 5
USER_AGENT = "search-for-agents/0.1"


class _FetchError(Exception):
    def __init__(self, access: str, reason: str):
        self.access, self.reason = access, reason


async def _safe_ip(url: httpx.URL) -> str:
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
    return addresses[0]


async def _download(url: str, transport) -> tuple[str, str, str]:
    """Return (final_url, content_type, body), checking every redirect."""
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        await asyncio.to_thread(check_url, current)
        target = httpx.URL(current)
        ip = await _safe_ip(target)
        # A new client per hop: no connection reuse across hostnames, no env proxy.
        async with httpx.AsyncClient(transport=transport, trust_env=False,
                                     timeout=TIMEOUT) as client:
            request = client.build_request(
                "GET", target.copy_with(host=ip),
                headers={"Host": target.netloc.decode(), "User-Agent": USER_AGENT},
                extensions={"sni_hostname": target.host})
            response = await client.send(request, stream=True)
            try:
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
                if kind not in ("text/html", "application/xhtml+xml", "text/plain"):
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


async def load_page(url: str, *, transport: httpx.AsyncBaseTransport | None = None) -> Page:
    """Fetch and parse a page. Raises UnsafeURLError; other failures go in Page."""
    now = datetime.now(timezone.utc).isoformat()

    def failed(access: str, reason: str) -> Page:
        return Page(url=url, access=access, error=reason, retrieved_at=now)

    try:
        final_url, kind, body = await asyncio.wait_for(_download(url, transport), TIMEOUT)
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
    access = "ok"
    if chars < 500 and 'type="password"' in body.lower():
        access = "login_required"
    return Page(url=final_url, title=title, access=access, updated=updated,
                version=version, sections=sections, retrieved_at=now)
