"""Peer verification, timeouts, account handling and cache isolation."""
import asyncio
import logging
import ssl

import certifi
import httpx
import pytest
import trustme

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


def fetch_from_local_server(monkeypatch, tmp_path, scheme, *, peer="127.0.0.1",
                            cert_name="example.test", trusted=True, account=None):
    """Real sockets and real TLS. Only DNS and the URL check are replaced."""
    ca = trustme.CA()
    ca_file = tmp_path / "ca.pem"
    (ca if trusted else trustme.CA()).cert_pem.write_to_path(str(ca_file))
    monkeypatch.setattr(certifi, "where", lambda: str(ca_file))
    received, names = bytearray(), []

    async def addresses(url):
        return ["127.0.0.1"]

    real_verify = fetcher._verify_peer
    monkeypatch.setattr(fetcher, "check_url", lambda url: None)
    monkeypatch.setattr(fetcher, "_safe_ips", addresses)
    monkeypatch.setattr(fetcher, "_verify_peer", lambda s, _: real_verify(s, [peer]))

    async def run():
        closed = asyncio.Event()

        async def serve(reader, writer):
            try:
                data = await reader.read(65536)
                received.extend(data)
                if data:
                    writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n"
                                 b"Content-Length: 5\r\nConnection: close\r\n\r\nhello")
                    await writer.drain()
            except OSError:
                pass
            finally:
                writer.close()
                closed.set()

        context = None
        if scheme == "https":
            context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
            ca.issue_cert(cert_name).configure_cert(context)
            context.sni_callback = lambda sock, name, ctx: names.append(name)
        server = await asyncio.start_server(serve, "127.0.0.1", 0, ssl=context)
        port = server.sockets[0].getsockname()[1]
        try:
            url = f"{scheme}://example.test:{port}/"
            options = {"account": account} if account else {}
            return await fetcher.load_page(url, **options)
        finally:
            try:
                await asyncio.wait_for(closed.wait(), 0.5)
            except asyncio.TimeoutError:
                pass  # a failed TLS handshake never reaches serve()
            server.close()

    return run, received, names


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_mismatched_peer_receives_zero_bytes(monkeypatch, tmp_path, scheme):
    # A raw TCP server, so TLS handshake bytes would be counted too.
    run, received, _ = fetch_from_local_server(
        monkeypatch, tmp_path, "http", peer="127.0.0.2")
    if scheme == "https":
        real_load = fetcher.load_page
        monkeypatch.setattr(fetcher, "load_page",
                            lambda url: real_load(url.replace("http:", "https:")))
    with pytest.raises(UnsafeURLError):
        asyncio.run(run())
    assert received == b""


def test_https_verifies_the_original_hostname(monkeypatch, tmp_path):
    run, received, names = fetch_from_local_server(monkeypatch, tmp_path, "https")
    page = asyncio.run(run())
    assert page.sections[0].text == "hello"
    assert names == ["example.test"]
    assert b"Host: example.test:" in received


@pytest.mark.parametrize("problem", [{"cert_name": "other.test"}, {"trusted": False}])
def test_https_rejects_a_bad_certificate(monkeypatch, tmp_path, problem):
    run, received, _ = fetch_from_local_server(monkeypatch, tmp_path, "https", **problem)
    page = asyncio.run(run())
    assert (page.access, page.error) == ("error", "ConnectError")
    assert received == b""


@pytest.mark.parametrize("large,expected", [(False, 15.0), (True, 55.0)])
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

    monkeypatch.setattr(settings, "REQUEST_TIMEOUT_SECONDS",
                        fetcher.PROCESSING_RESERVE_SECONDS + 0.01)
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


def test_credentials_are_not_logged(monkeypatch, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    run, received, _ = fetch_from_local_server(
        monkeypatch, tmp_path, "https", account=ACCOUNT)
    asyncio.run(run())
    assert b"sid=CK-SECRET" in received  # the cookie really was sent
    assert "httpcore" in {r.name.split(".")[0] for r in caplog.records}
    assert "SECRET" not in caplog.text
