"""Tests for web_scout.crawler"""

import responses

from web_scout.crawler import Crawler

SEED_HTML = """
<!DOCTYPE html>
<html>
<body>
  <a href="/page-a">Page A</a>
  <a href="/page-b">Page B</a>
  <a href="https://external.com/page">External</a>
  <a href="#fragment-only">Fragment</a>
  <a href="javascript:void(0)">JS link</a>
</body>
</html>
"""

PAGE_A_HTML = """
<!DOCTYPE html>
<html>
<body>
  <a href="/page-c">Page C</a>
</body>
</html>
"""

PAGE_B_HTML = """
<!DOCTYPE html>
<html>
<body>
  <p>No links here</p>
</body>
</html>
"""

PAGE_C_HTML = """
<!DOCTYPE html>
<html>
<body>
  <p>Deep page</p>
</body>
</html>
"""

BASE = "https://example.com"


def _register_pages():
    """Register all mock pages with the active responses context."""
    responses.add(responses.GET, f"{BASE}/", body=SEED_HTML, status=200)
    responses.add(responses.GET, f"{BASE}/page-a", body=PAGE_A_HTML, status=200)
    responses.add(responses.GET, f"{BASE}/page-b", body=PAGE_B_HTML, status=200)
    responses.add(responses.GET, f"{BASE}/page-c", body=PAGE_C_HTML, status=200)


@responses.activate
def test_crawl_depth_0_only_seed():
    responses.add(responses.GET, f"{BASE}/", body=SEED_HTML, status=200)
    crawler = Crawler(max_depth=0)
    results = crawler.crawl(f"{BASE}/")
    assert len(results) == 1
    assert results[0].url == f"{BASE}/"


@responses.activate
def test_crawl_depth_1_follows_links():
    _register_pages()
    crawler = Crawler(max_depth=1)
    results = crawler.crawl(f"{BASE}/")
    urls = [r.url for r in results]
    assert f"{BASE}/" in urls
    assert f"{BASE}/page-a" in urls
    assert f"{BASE}/page-b" in urls


@responses.activate
def test_crawl_same_domain_only():
    _register_pages()
    crawler = Crawler(max_depth=1)
    results = crawler.crawl(f"{BASE}/")
    urls = [r.url for r in results]
    assert "https://external.com/page" not in urls


@responses.activate
def test_crawl_ignores_fragment_links():
    _register_pages()
    crawler = Crawler(max_depth=1)
    results = crawler.crawl(f"{BASE}/")
    for r in results:
        assert "#" not in r.url


@responses.activate
def test_crawl_depth_2_follows_second_level():
    _register_pages()
    crawler = Crawler(max_depth=2)
    results = crawler.crawl(f"{BASE}/")
    urls = [r.url for r in results]
    assert f"{BASE}/page-c" in urls


@responses.activate
def test_crawl_max_pages():
    _register_pages()
    crawler = Crawler(max_depth=2, max_pages=2)
    results = crawler.crawl(f"{BASE}/")
    assert len(results) <= 2


@responses.activate
def test_allowed_domains_restricts_crawl():
    responses.add(responses.GET, f"{BASE}/", body=SEED_HTML, status=200)
    responses.add(responses.GET, "https://external.com/page", body="<html></html>", status=200)
    crawler = Crawler(max_depth=1, allowed_domains={"external.com"})
    results = crawler.crawl(f"{BASE}/")
    urls = [r.url for r in results]
    assert f"{BASE}/" not in urls


@responses.activate
def test_url_filter_applied():
    _register_pages()
    crawler = Crawler(max_depth=1, url_filter=lambda u: "page-a" not in u)
    results = crawler.crawl(f"{BASE}/")
    urls = [r.url for r in results]
    assert f"{BASE}/page-a" not in urls
    assert f"{BASE}/page-b" in urls


@responses.activate
def test_ignore_pattern():
    _register_pages()
    crawler = Crawler(max_depth=1, ignore_patterns=[r"/page-a"])
    results = crawler.crawl(f"{BASE}/")
    urls = [r.url for r in results]
    assert f"{BASE}/page-a" not in urls


@responses.activate
def test_http_error_recorded():
    responses.add(responses.GET, f"{BASE}/bad", status=404)
    crawler = Crawler(max_depth=0)
    results = crawler.crawl(f"{BASE}/bad")
    assert len(results) == 1
    assert results[0].error != ""
    assert results[0].status_code == 404


@responses.activate
def test_network_error_recorded():
    import requests as req_lib

    responses.add(
        responses.GET,
        f"{BASE}/unreachable",
        body=req_lib.exceptions.ConnectionError("connection refused"),
    )
    crawler = Crawler(max_depth=0)
    results = crawler.crawl(f"{BASE}/unreachable")
    assert results[0].status_code == 0
    assert results[0].error != ""


@responses.activate
def test_reset_clears_visited():
    responses.add(responses.GET, f"{BASE}/", body=SEED_HTML, status=200)
    responses.add(responses.GET, f"{BASE}/", body=SEED_HTML, status=200)
    crawler = Crawler(max_depth=0)
    crawler.crawl(f"{BASE}/")
    assert f"{BASE}/" in crawler.visited
    crawler.reset()
    assert len(crawler.visited) == 0
    crawler.crawl(f"{BASE}/")
    assert f"{BASE}/" in crawler.visited


@responses.activate
def test_collect_urls_returns_set():
    _register_pages()
    crawler = Crawler(max_depth=1)
    all_urls = crawler.collect_urls(f"{BASE}/")
    assert isinstance(all_urls, set)
    assert f"{BASE}/page-a" in all_urls
