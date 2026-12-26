"""Peer verification, timeouts, account handling and cache isolation."""
import asyncio
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from app.config import settings
from app.schemas.models import AccountCredentials, OpenRequest, Page
from app.services import fetcher, pages
from app.utils.cache import TTLCache
from app.utils.url_safety import UnsafeURLError
from tests.test_fetcher import fake_dns, load  # noqa: F401 (fixture)
from tests.test_open import client, BASE

ACCOUNT = AccountCredentials(username="u", password="PW-SECRET", cookie="sid=CK-SECRET")


def ok(request):
    return httpx.Response(200, html="<p>ok</p>")


def test_mismatched_peer_is_refused():
    with pytest.raises(UnsafeURLError):
        load(ok, peer="10.0.0.1")


def test_missing_peer_information_is_refused():
    with pytest.raises(UnsafeURLError):
        asyncio.run(fetcher.load_page("https://example.com/", transport=httpx.MockTransport(ok)))


@pytest.mark.parametrize("validated,safe", [("127.0.0.1", True), ("127.0.0.2", False)])
def test_peer_check_with_a_real_socket(monkeypatch, validated, safe):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"hello")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    async def addresses(url):
        return ["127.0.0.1"]

    real_verify = fetcher._verify_peer
    monkeypatch.setattr(fetcher, "check_url", lambda url: None)
    monkeypatch.setattr(fetcher, "_safe_ips", addresses)
    monkeypatch.setattr(fetcher, "_verify_peer", lambda r, _: real_verify(r, [validated]))
    url = f"http://127.0.0.1:{server.server_port}/"
    try:
        if safe:
            assert asyncio.run(fetcher.load_page(url)).sections[0].text == "hello"
        else:
            with pytest.raises(UnsafeURLError):
                asyncio.run(fetcher.load_page(url))
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("large,expected", [(False, 20.0), (True, 60.0)])
def test_timeout_comes_from_settings(large, expected):
    seen = []

    def handler(request):
        seen.append(request.extensions["timeout"]["read"])
        return ok(request)

    load(handler, large_source=large)
    assert seen == [expected]


def test_slow_page_times_out(monkeypatch):
    async def slow(*args, **kwargs):
        await asyncio.sleep(1)

    monkeypatch.setattr(settings, "REQUEST_TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr(fetcher, "_download", slow)
    assert load(ok).access == "timeout"


def test_cookie_stays_on_the_requested_origin():
    seen = []

    def handler(request):
        seen.append((request.headers["host"], request.headers.get("cookie"),
                     request.headers.get("authorization")))
        if request.headers["host"] == "example.com":
            return httpx.Response(302, headers={"location": "https://other.example/x"})
        return ok(request)

    load(handler, account=ACCOUNT)
    assert seen == [("example.com", "sid=CK-SECRET", None), ("other.example", None, None)]


def test_invalid_cookie_is_login_required():
    page = load(ok, account=AccountCredentials(cookie="a\r\nX: y"))
    assert page.access == "login_required" and "X: y" not in page.error


def test_authenticated_pages_are_isolated_from_the_cache(monkeypatch):
    calls = []

    async def fake(url, *, account=None, large_source=False):
        calls.append(account)
        return Page(url=url, access="ok", retrieved_at="2026-12-26T00:00:00Z",
                    title="private" if account else "public")

    monkeypatch.setattr(pages, "load_page", fake)
    monkeypatch.setattr(pages, "_cache", TTLCache())

    def get(account=None):
        return asyncio.run(pages.get_page("https://example.com/a", account)).title

    assert [get(ACCOUNT), get(), get(ACCOUNT), get()] == [
        "private", "public", "private", "public"]
    assert len(calls) == 3  # only the second anonymous call was cached


@pytest.mark.parametrize("path,extra", [("/inspect", {"query": "q"}), ("/open", {"slice_id": "s1"})])
def test_login_required_warning(monkeypatch, path, extra):
    async def fake(url, **kwargs):
        return Page(url=url, access="login_required", error="HTTP 401",
                    retrieved_at="2026-12-26T00:00:00Z")

    monkeypatch.setattr(pages, "load_page", fake)
    monkeypatch.setattr(pages, "_cache", TTLCache())
    response = client.post(path, json={**BASE, **extra, "account": ACCOUNT.model_dump()})
    assert response.status_code == 200
    assert response.json()["warnings"][0]["code"] == "login_required"
    assert "SECRET" not in response.text


def test_credentials_are_masked():
    request = OpenRequest(**BASE, slice_id="s1", account=ACCOUNT)
    for text in (repr(ACCOUNT), str(ACCOUNT), f"{ACCOUNT}", repr(request), str(request)):
        assert "SECRET" not in text
