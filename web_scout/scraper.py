"""
web_scout.scraper – HTML scraping and structured data extraction.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, Tag

from .utils import build_default_headers, normalize_url


class ScraperError(Exception):
    """Raised when a scraping operation fails."""


class Scraper:
    """Fetch and parse a web page, then extract structured data from it.

    Parameters
    ----------
    session:
        An existing ``requests.Session`` to reuse (e.g. to share cookies).
        A new session is created automatically when *None*.
    headers:
        Extra HTTP headers merged into the default header set.
    timeout:
        Default request timeout in seconds.

    Examples
    --------
    >>> scraper = Scraper()
    >>> scraper.load("https://example.com")
    >>> title = scraper.extract_text("h1")
    >>> links = scraper.extract_links()
    """

    def __init__(
        self,
        session: requests.Session | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 15.0,
    ) -> None:
        self._session: requests.Session = session or requests.Session()
        self._session.headers.update(build_default_headers(headers))
        self.timeout = timeout

        self._url: str = ""
        self._soup: BeautifulSoup | None = None
        self._html: str = ""

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------

    def load(
        self,
        url: str,
        *,
        method: str = "GET",
        data: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
    ) -> "Scraper":
        """Fetch *url* and parse the response HTML.

        Parameters
        ----------
        url:
            The page URL to fetch.
        method:
            HTTP method (``"GET"`` or ``"POST"``).
        data:
            Form data for POST requests.
        params:
            Query-string parameters.

        Returns
        -------
        Scraper
            *self* – allows method chaining.

        Raises
        ------
        ScraperError
            On HTTP errors or network failures.
        """
        try:
            response = self._session.request(
                method.upper(),
                url,
                data=data,
                params=params,
                timeout=self.timeout,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise ScraperError(f"Failed to fetch {url!r}: {exc}") from exc

        self._url = response.url
        self._html = response.text
        self._soup = BeautifulSoup(self._html, "lxml")
        return self

    def load_html(self, html: str, base_url: str = "") -> "Scraper":
        """Parse a raw HTML string instead of fetching a URL.

        Parameters
        ----------
        html:
            Raw HTML content.
        base_url:
            Base URL used for resolving relative links returned by
            :meth:`extract_links`.

        Returns
        -------
        Scraper
            *self*.
        """
        self._html = html
        self._url = base_url
        self._soup = BeautifulSoup(html, "lxml")
        return self

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def url(self) -> str:
        """Final (possibly redirected) URL of the loaded page."""
        return self._url

    @property
    def html(self) -> str:
        """Raw HTML source of the loaded page."""
        return self._html

    @property
    def soup(self) -> BeautifulSoup:
        """Parsed ``BeautifulSoup`` document.

        Raises
        ------
        ScraperError
            If :meth:`load` or :meth:`load_html` has not been called yet.
        """
        if self._soup is None:
            raise ScraperError("No page loaded. Call load() or load_html() first.")
        return self._soup

    # ------------------------------------------------------------------
    # Text & element extraction
    # ------------------------------------------------------------------

    def extract_text(self, selector: str, *, separator: str = " ", strip: bool = True) -> str:
        """Return the combined text of the first element matching *selector*.

        Parameters
        ----------
        selector:
            CSS selector string.
        separator:
            String inserted between sibling text nodes.
        strip:
            Strip leading/trailing whitespace from the result.

        Returns
        -------
        str
            Extracted text, or ``""`` when no element matches.
        """
        element = self.soup.select_one(selector)
        if element is None:
            return ""
        text = element.get_text(separator=separator)
        return text.strip() if strip else text

    def extract_texts(
        self, selector: str, *, separator: str = " ", strip: bool = True
    ) -> list[str]:
        """Return a list of text values for *all* elements matching *selector*.

        Parameters
        ----------
        selector:
            CSS selector string.
        separator:
            Separator between sibling text nodes within each element.
        strip:
            Strip whitespace from each value.

        Returns
        -------
        list[str]
            One entry per matching element.
        """
        results: list[str] = []
        for element in self.soup.select(selector):
            text = element.get_text(separator=separator)
            results.append(text.strip() if strip else text)
        return results

    def extract_attribute(self, selector: str, attribute: str) -> str:
        """Return *attribute* from the first element matching *selector*.

        Parameters
        ----------
        selector:
            CSS selector string.
        attribute:
            HTML attribute name (e.g. ``"href"``, ``"src"``).

        Returns
        -------
        str
            Attribute value, or ``""`` when not found.
        """
        element = self.soup.select_one(selector)
        if element is None:
            return ""
        return str(element.get(attribute, ""))

    def extract_attributes(self, selector: str, attribute: str) -> list[str]:
        """Return *attribute* values from *all* elements matching *selector*.

        Parameters
        ----------
        selector:
            CSS selector string.
        attribute:
            HTML attribute name.

        Returns
        -------
        list[str]
            Attribute values (empty strings where the attribute is absent).
        """
        return [str(el.get(attribute, "")) for el in self.soup.select(selector)]

    # ------------------------------------------------------------------
    # Link extraction
    # ------------------------------------------------------------------

    def extract_links(
        self,
        *,
        selector: str = "a[href]",
        absolute: bool = True,
        unique: bool = True,
    ) -> list[str]:
        """Extract hyperlinks from the page.

        Parameters
        ----------
        selector:
            CSS selector to narrow which ``<a>`` tags are considered.
        absolute:
            Resolve relative URLs to absolute ones using :attr:`url`.
        unique:
            Remove duplicate URLs from the result.

        Returns
        -------
        list[str]
            List of URLs found on the page.
        """
        hrefs: list[str] = []
        for tag in self.soup.select(selector):
            href = str(tag.get("href", "")).strip()
            if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
                continue
            if absolute:
                href = normalize_url(href, self._url)
            if href:
                hrefs.append(href)
        if unique:
            seen: set[str] = set()
            unique_hrefs: list[str] = []
            for h in hrefs:
                if h not in seen:
                    seen.add(h)
                    unique_hrefs.append(h)
            return unique_hrefs
        return hrefs

    # ------------------------------------------------------------------
    # Structured extraction
    # ------------------------------------------------------------------

    def extract_table(
        self, selector: str = "table", *, header_row: bool = True
    ) -> list[dict[str, str]]:
        """Parse an HTML table into a list of row dictionaries.

        Parameters
        ----------
        selector:
            CSS selector to locate the ``<table>`` element.
        header_row:
            When *True*, treat the first ``<tr>`` (or ``<thead>`` row) as
            column headers.

        Returns
        -------
        list[dict[str, str]]
            Each row is a ``{header: cell_text}`` dict.  When *header_row* is
            *False* the keys are ``"col_0"``, ``"col_1"``, …
        """
        table = self.soup.select_one(selector)
        if table is None:
            return []

        rows: list[list[str]] = []
        for tr in table.find_all("tr"):
            cells = [td.get_text(strip=True) for td in tr.find_all(["th", "td"])]
            if cells:
                rows.append(cells)

        if not rows:
            return []

        if header_row:
            headers = rows[0]
            return [
                {headers[i] if i < len(headers) else f"col_{i}": cell for i, cell in enumerate(row)}
                for row in rows[1:]
            ]
        max_cols = max(len(r) for r in rows)
        col_keys = [f"col_{i}" for i in range(max_cols)]
        return [{col_keys[i]: cell for i, cell in enumerate(row)} for row in rows]

    def extract_fields(self, field_map: dict[str, str]) -> dict[str, str]:
        """Extract multiple fields in a single call using a CSS-selector map.

        Parameters
        ----------
        field_map:
            Mapping of ``{field_name: css_selector}``.  Each selector is
            passed to :meth:`extract_text`.

        Returns
        -------
        dict[str, str]
            Mapping of ``{field_name: extracted_text}``.

        Examples
        --------
        >>> result = scraper.extract_fields({
        ...     "title": "h1.job-title",
        ...     "company": "span.company-name",
        ...     "location": "span.location",
        ... })
        """
        return {field: self.extract_text(selector) for field, selector in field_map.items()}

    def extract_list(self, selector: str) -> list[str]:
        """Return text content from every element matching *selector*.

        Parameters
        ----------
        selector:
            CSS selector targeting list items (e.g. ``"ul.results li"``).

        Returns
        -------
        list[str]
            Text of each matching element.
        """
        return [el.get_text(strip=True) for el in self.soup.select(selector)]

    def extract_json_ld(self) -> list[dict[str, Any]]:
        """Return parsed JSON-LD ``<script>`` blocks found in the page.

        Returns
        -------
        list[dict[str, Any]]
            Each entry is one parsed JSON-LD object.  Empty when none are
            found or parsing fails.
        """
        import json

        results: list[dict[str, Any]] = []
        for script in self.soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or "")
                if isinstance(data, list):
                    results.extend(data)
                elif isinstance(data, dict):
                    results.append(data)
            except (json.JSONDecodeError, TypeError):
                continue
        return results

    def extract_meta_tags(self) -> dict[str, str]:
        """Return a dictionary of ``<meta>`` tag name→content pairs.

        Returns
        -------
        dict[str, str]
            Keys are the ``name`` or ``property`` attribute; values are
            ``content``.
        """
        meta: dict[str, str] = {}
        for tag in self.soup.find_all("meta"):
            key = tag.get("name") or tag.get("property") or ""
            content = tag.get("content", "")
            if key and content:
                meta[str(key)] = str(content)
        return meta

    def title(self) -> str:
        """Return the page ``<title>`` text, stripped of whitespace."""
        tag = self.soup.find("title")
        return tag.get_text(strip=True) if tag else ""
