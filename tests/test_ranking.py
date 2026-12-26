from datetime import datetime, timezone

from app.schemas.models import SearchHit
from app.services.freshness import freshness_score, version_mismatch
from app.services.ranking import bm25, canonical_url, rank, source_type

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def hit(url, title="Widget release notes", snippet="widget release", published=None, rank_=0):
    return SearchHit(title=title, url=url, snippet=snippet, published=published, provider_rank=rank_)


def test_official_site_beats_blog_copy():
    results = rank("widget release", [
        hit("https://medium.com/@x/widget"),
        hit("https://widget.org/releases", rank_=1),
    ], NOW)
    assert results[0].url == "https://widget.org/releases"
    assert results[0].source_type == "official"


def test_lookalike_domain_is_not_official():
    assert source_type("widget release", "https://widget-downloads.com/a") == "web"


def test_newer_page_ranks_higher():
    results = rank("widget release", [
        hit("https://a.example.com/old", published="2019-01-01T00:00:00"),
        hit("https://b.example.com/new", published="2025-12-01T00:00:00Z"),
    ], NOW)
    assert results[0].url.endswith("/new")


def test_wrong_version_is_pushed_down():
    results = rank("widget 3.0 config", [
        hit("https://docs.widget.org/2.0/config", title="Widget 2.0 config"),
        hit("https://docs.widget.org/3.0/config", title="Widget 3.0 config", rank_=1),
    ], NOW)
    assert "/3.0/" in results[0].url
    assert version_mismatch("widget 3.0", "Widget 2.0")
    assert not version_mismatch("widget 3.0", "Widget 3.0.4")


def test_duplicate_urls_are_merged():
    results = rank("widget", [
        hit("https://www.example.com/page/"),
        hit("http://example.com/page?utm_source=x#top"),
    ], NOW)
    assert len(results) == 1
    assert canonical_url("https://a.com/p?id=1") != canonical_url("https://a.com/p?id=2")


def test_keyword_match_and_bad_inputs():
    scores = bm25("python asyncio", ["python asyncio tasks", "cooking pasta at home"])
    assert scores[0] > scores[1] == 0
    assert bm25("x", []) == []
    assert rank("anything", [], NOW) == []
    assert freshness_score("not a date", NOW) == 0.4


def test_snippet_drops_repeated_sentences():
    from app.services.search import build_snippet
    full = "Version 3 added many features. Support for version 2 ended in 2020."
    text = build_snippet([full], "Version 3 added many ... ended in 2020. A new fact here.")
    assert text.count("ended in 2020") == 1
    assert text.count("added many") == 1
    assert text.endswith("A new fact here.")
    assert build_snippet(None, None) == ""


def test_project_subdomain_counts_as_documentation():
    assert source_type("widget tasks", "https://widget.maker.com/tutorial/tasks") == "documentation"
    assert source_type("widget tasks", "https://widget.github.io/tasks") == "blog"
    assert source_type("widget tasks", "https://other.maker.com/widget") == "web"


def test_asking_for_docs_lifts_documentation():
    pages = [
        hit("https://tutorials.example.com/widget", title="Widget documentation tutorial",
            snippet="widget documentation", published="2025-12-01T00:00:00"),
        hit("https://widget.maker.com/tasks", title="Tasks", snippet="widget tasks", rank_=1),
    ]
    assert rank("widget tasks documentation", pages, NOW)[0].url == "https://widget.maker.com/tasks"


def test_dotted_and_hyphenated_names_match_their_site():
    assert source_type("Widget.js 22 dates", "https://widgetjs.org/releases") == "official"
    assert source_type("widget-kit setup", "https://widgetkit.io/start") == "official"
    assert source_type("widget js dates", "https://widgetjs.org/releases") == "web"


def test_official_code_organisation():
    assert source_type("widget schedule", "https://github.com/widget/Release") == "official_repository"
    assert source_type("widget schedule", "https://github.com/someone/widget") == "repository"


def test_relevant_official_page_beats_repeated_keywords():
    results = rank("widget 22 end of life date", [
        hit("https://seo.example.com/eol", title="Widget 22 end of life date",
            snippet="widget 22 end of life date " * 5, published="2025-12-20T00:00:00"),
        hit("https://widget.org/about/releases", title="Releases",
            snippet="widget 22 release schedule with each end of life date", rank_=1,
            published="2025-12-20T00:00:00"),
    ], NOW)
    assert results[0].url.startswith("https://widget.org")


def test_wrong_whole_number_version():
    assert version_mismatch("Widget.js 22 end of life", "Widget 20 End of Life: upgrade to 22")
    assert version_mismatch("Widget 22", "/blog/widgetjs-20-eol")
    assert not version_mismatch("Widget 22", "Widget 22 vs Widget 24")
    assert not version_mismatch("Widget 22", "Widget dates for April 2027")
    assert not version_mismatch("Widget 22", "Gadget 5 guide")


def test_one_site_cannot_fill_the_top():
    pages = [hit(f"https://a.example.com/{i}", rank_=i) for i in range(4)]
    pages.append(hit("https://b.example.org/x", title="Other", snippet="other", rank_=4))
    results = rank("widget release", pages, NOW)
    assert len(results) == 5
    assert "b.example.org" in results[2].url


def test_role_changes_the_order():
    pages = [
        hit("https://a.example.com/x", title="Widget pricing", snippet="widget cost and billing plans"),
        hit("https://b.example.org/y", title="Widget security", snippet="widget encryption and compliance", rank_=1),
    ]
    assert rank("widget", pages, NOW, role="finance analyst")[0].title == "Widget pricing"
    assert rank("widget", pages, NOW, role="Security engineer")[0].title == "Widget security"
    assert len(rank("widget", pages, NOW, role="zookeeper")) == 2
