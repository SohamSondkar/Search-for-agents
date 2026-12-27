import httpx

from app.services.parsing import parse_html
from tests.test_fetcher import fake_dns, load  # noqa: F401 (fixture)


def test_javascript_page_is_rendered_through_the_safe_downloader():
    seen = []

    def handler(request):
        seen.append(request.url.path)
        if request.url.path == "/app.js":
            return httpx.Response(200, headers={"content-type": "text/javascript"}, text=
                "document.body.insertAdjacentHTML('beforeend','<h1>Loaded</h1><p>"
                "Built by script</p>');fetch('http://127.0.0.1/secret').catch(()=>0)")
        return httpx.Response(200, html="<body><script src='/app.js'></script></body>")

    page = load(handler)
    assert page.rendered and page.sections[0].heading == "Loaded"
    assert page.sections[0].text == "Built by script"
    assert seen == ["/docs", "/app.js"]  # the private address was never fetched


def test_date_written_in_the_text():
    assert parse_html("<p>Last updated: 8 May 2026</p>")[1] == "2026-05-08"
    assert parse_html("<p>Updated often since 2020</p>")[1] is None


def test_more_kinds_of_hidden_text():
    sections = parse_html(
        "<style>.ghost{display:none}</style><p>Seen</p><p class='ghost'>by class</p>"
        "<p style='opacity:0'>by opacity</p><p style='opacity:0.5'>faded</p>"
        "<!-- a sentence in a comment -->")[3]
    assert sections[0].text == "Seen\nfaded"
    assert sections[0].hidden_text == ["by class", "by opacity", "a sentence in a comment"]
