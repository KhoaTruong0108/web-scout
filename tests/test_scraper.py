"""Tests for web_scout.scraper"""

import pytest
import responses

from web_scout.scraper import Scraper, ScraperError

SIMPLE_HTML = """
<!DOCTYPE html>
<html>
<head>
  <title>Test Page</title>
  <meta name="description" content="A test page">
  <script type="application/ld+json">{"@type": "WebPage", "name": "Test"}</script>
</head>
<body>
  <h1>Hello World</h1>
  <p class="intro">Welcome to the test page.</p>
  <ul id="items">
    <li>Item 1</li>
    <li>Item 2</li>
    <li>Item 3</li>
  </ul>
  <a href="/about">About</a>
  <a href="https://external.com/page">External</a>
  <a href="/about">About (duplicate)</a>
  <table>
    <tr><th>Name</th><th>Score</th></tr>
    <tr><td>Alice</td><td>95</td></tr>
    <tr><td>Bob</td><td>87</td></tr>
  </table>
</body>
</html>
"""

BASE_URL = "https://example.com"


class TestScraperLoadHtml:
    def setup_method(self):
        self.scraper = Scraper()
        self.scraper.load_html(SIMPLE_HTML, BASE_URL)

    def test_title(self):
        assert self.scraper.title() == "Test Page"

    def test_extract_text(self):
        assert self.scraper.extract_text("h1") == "Hello World"

    def test_extract_text_missing_selector(self):
        assert self.scraper.extract_text("h2") == ""

    def test_extract_texts_multiple(self):
        texts = self.scraper.extract_texts("#items li")
        assert texts == ["Item 1", "Item 2", "Item 3"]

    def test_extract_links_absolute(self):
        links = self.scraper.extract_links()
        assert "https://example.com/about" in links
        assert "https://external.com/page" in links

    def test_extract_links_unique(self):
        links = self.scraper.extract_links()
        assert links.count("https://example.com/about") == 1

    def test_extract_fields(self):
        result = self.scraper.extract_fields({"heading": "h1", "intro": "p.intro"})
        assert result["heading"] == "Hello World"
        assert "Welcome" in result["intro"]

    def test_extract_list(self):
        items = self.scraper.extract_list("#items li")
        assert len(items) == 3

    def test_extract_table(self):
        rows = self.scraper.extract_table("table")
        assert len(rows) == 2
        assert rows[0]["Name"] == "Alice"
        assert rows[1]["Score"] == "87"

    def test_extract_table_no_header(self):
        rows = self.scraper.extract_table("table", header_row=False)
        assert rows[0]["col_0"] == "Name"

    def test_extract_json_ld(self):
        data = self.scraper.extract_json_ld()
        assert len(data) == 1
        assert data[0]["@type"] == "WebPage"

    def test_extract_meta_tags(self):
        meta = self.scraper.extract_meta_tags()
        assert meta.get("description") == "A test page"

    def test_extract_attribute(self):
        href = self.scraper.extract_attribute("a[href='/about']", "href")
        assert href == "/about"

    def test_extract_attributes_multiple(self):
        hrefs = self.scraper.extract_attributes("a[href]", "href")
        assert len(hrefs) == 3  # 3 <a> tags in HTML


class TestScraperSoupNotLoaded:
    def test_soup_raises_before_load(self):
        scraper = Scraper()
        with pytest.raises(ScraperError):
            _ = scraper.soup


@responses.activate
def test_load_success():
    responses.add(responses.GET, "https://example.com", body=SIMPLE_HTML, status=200)
    scraper = Scraper()
    scraper.load("https://example.com")
    assert scraper.title() == "Test Page"


@responses.activate
def test_load_http_error():
    responses.add(responses.GET, "https://example.com/missing", status=404)
    scraper = Scraper()
    with pytest.raises(ScraperError):
        scraper.load("https://example.com/missing")
