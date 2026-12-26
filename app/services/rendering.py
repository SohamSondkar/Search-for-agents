"""Run a page's JavaScript in Chromium without giving the browser network access.

Every browser request is answered by our own checked downloader, so the URL
safety rules apply to scripts and redirects too.
"""
from playwright.async_api import async_playwright

# Nothing can leave directly: unintercepted traffic goes to a dead proxy.
_LAUNCH = {"proxy": {"server": "http://127.0.0.1:9"},
           "args": ["--force-webrtc-ip-handling-policy=disable_non_proxied_udp"]}
_NEEDED = {"document", "script", "xhr", "fetch"}
MAX_REQUESTS = 40


async def render(url: str, fetch, timeout: float) -> str:
    """Return the HTML after scripts ran. fetch(url) -> (url, type, text)."""
    count = 0

    async def handle(route):
        nonlocal count
        request = route.request
        count += 1
        if request.method != "GET" or request.resource_type not in _NEEDED or count > MAX_REQUESTS:
            return await route.abort()
        try:
            _, kind, body = await fetch(request.url)
        except Exception:
            return await route.abort()
        await route.fulfill(status=200, body=body,
                            headers={"content-type": f"{kind}; charset=utf-8",
                                     "access-control-allow-origin": "*"})

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(**_LAUNCH)
        try:
            context = await browser.new_context(service_workers="block")
            await context.route("**/*", handle)
            await context.route_web_socket("**/*", lambda socket: socket.close())
            page = await context.new_page()
            await page.goto(url, timeout=timeout * 1000, wait_until="domcontentloaded")
            try:
                await page.wait_for_load_state("networkidle", timeout=timeout * 500)
            except Exception:
                pass  # use what has rendered so far
            return await page.content()
        finally:
            await browser.close()
