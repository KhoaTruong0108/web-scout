"""
web_scout.crawler – multi-page URL crawling with depth and domain controls.
"""

from __future__ import annotations

import logging
import re
from collections import deque
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from .utils import build_default_headers, get_domain, normalize_url, rate_limit, same_domain

logger = logging.getLogger(__name__)


class CrawlerError(Exception):
    """Raised when the crawler encounters an unrecoverable error."""


@dataclass
class CrawlResult:
    """Result produced for a single crawled URL.

    Attributes
    ----------
    url:
        The URL that was fetched.
    status_code:
        HTTP status code, or ``0`` for network-level errors.
    links:
        All absolute URLs discovered on this page.
    error:
        Error message when fetching failed (empty string on success).
    depth:
        Crawl depth at which this URL was discovered (seed URLs are depth 0).
    """

    url: str
    status_code: int = 0
    links: list[str] = field(default_factory=list)
    error: str = ""
    depth: int = 0


class Crawler:
    """Breadth-first web crawler that discovers URLs starting from seed URLs.

    Parameters
    ----------
    session:
        Reuse an existing ``requests.Session``.
    headers:
        Extra HTTP headers.
    timeout:
        Request timeout in seconds.
    max_depth:
        Maximum crawl depth. ``0`` means only the seed URLs are fetched;
        ``1`` means their direct links are also followed, and so on.
    max_pages:
        Maximum total pages to crawl (across all depths).  ``0`` = unlimited.
    delay:
        Minimum seconds between successive requests (rate limiting).
    same_domain_only:
        When *True* (default), only follow links whose host matches the seed
        URL.
    allowed_domains:
        Explicit set of domains to allow (overrides *same_domain_only* when
        provided).
    url_filter:
        Optional callable ``(url: str) -> bool`` – return *True* to allow a
        URL, *False* to skip it.
    ignore_patterns:
        List of regex strings; any URL matching at least one pattern is skipped.

    Examples
    --------
    >>> crawler = Crawler(max_depth=2, max_pages=50, delay=0.5)
    >>> results = list(crawler.crawl("https://example.com"))
    >>> all_urls = crawler.visited
    """

    def __init__(
        self,
        session: requests.Session | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 10.0,
        max_depth: int = 2,
        max_pages: int = 0,
        delay: float = 0.0,
        same_domain_only: bool = True,
        allowed_domains: set[str] | None = None,
        url_filter: Callable[[str], bool] | None = None,
        ignore_patterns: list[str] | None = None,
    ) -> None:
        self._session: requests.Session = session or requests.Session()
        self._session.headers.update(build_default_headers(headers))
        self.timeout = timeout
        self.max_depth = max_depth
        self.max_pages = max_pages
        self.delay = delay
        self.same_domain_only = same_domain_only
        self.allowed_domains: set[str] = allowed_domains or set()
        self.url_filter = url_filter
        self._ignore_compiled: list[re.Pattern[str]] = []
        if ignore_patterns:
            for pat in ignore_patterns:
                self._ignore_compiled.append(re.compile(pat))

        self._visited: set[str] = set()
        self._call_times: list[float] = []

    # ------------------------------------------------------------------
    # Public state
    # ------------------------------------------------------------------

    @property
    def visited(self) -> set[str]:
        """Set of all URLs successfully fetched so far."""
        return set(self._visited)

    def reset(self) -> None:
        """Clear crawl state so the crawler can be reused."""
        self._visited.clear()
        self._call_times.clear()

    # ------------------------------------------------------------------
    # Crawling
    # ------------------------------------------------------------------

    def crawl(self, *seed_urls: str) -> list[CrawlResult]:
        """Crawl starting from one or more *seed_urls*.

        The crawl proceeds breadth-first, respecting :attr:`max_depth` and
        :attr:`max_pages`.

        Parameters
        ----------
        *seed_urls:
            One or more starting URLs.

        Returns
        -------
        list[CrawlResult]
            One :class:`CrawlResult` per fetched page, in BFS order.
        """
        results: list[CrawlResult] = []
        # queue items: (url, depth)
        queue: deque[tuple[str, int]] = deque()

        # Determine seed domains for same_domain_only enforcement
        seed_domains = {get_domain(u) for u in seed_urls if u}

        for url in seed_urls:
            normalised = normalize_url(url)
            if normalised and normalised not in self._visited:
                queue.append((normalised, 0))

        while queue:
            if self.max_pages and len(results) >= self.max_pages:
                break

            url, depth = queue.popleft()
            if url in self._visited:
                continue
            if not self._should_visit(url, seed_domains):
                continue

            result = self._fetch(url, depth)
            self._visited.add(url)
            results.append(result)

            if depth < self.max_depth:
                for link in result.links:
                    if link not in self._visited and self._should_visit(link, seed_domains):
                        queue.append((link, depth + 1))

        return results

    def _should_visit(self, url: str, seed_domains: set[str]) -> bool:
        """Return *True* when *url* should be crawled."""
        # Ignore patterns
        for pat in self._ignore_compiled:
            if pat.search(url):
                return False
        # Custom filter
        if self.url_filter is not None and not self.url_filter(url):
            return False
        # Domain restrictions
        domain = get_domain(url)
        if self.allowed_domains:
            return domain in self.allowed_domains
        if self.same_domain_only:
            return domain in seed_domains
        return True

    def _fetch(self, url: str, depth: int) -> CrawlResult:
        """Fetch *url* and return a :class:`CrawlResult`."""
        if self.delay > 0:
            rate_limit(self._call_times, self.delay)

        logger.debug("Crawling %s (depth=%d)", url, depth)
        try:
            response = self._session.get(url, timeout=self.timeout)
            status = response.status_code
            response.raise_for_status()
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else 0
            return CrawlResult(url=url, status_code=status, error=str(exc), depth=depth)
        except requests.RequestException as exc:
            return CrawlResult(url=url, status_code=0, error=str(exc), depth=depth)

        links = self._extract_links(response.text, response.url)
        return CrawlResult(url=url, status_code=status, links=links, depth=depth)

    def _extract_links(self, html: str, base_url: str) -> list[str]:
        """Extract and normalise all hyperlinks from *html*."""
        soup = BeautifulSoup(html, "lxml")
        links: list[str] = []
        for tag in soup.find_all("a", href=True):
            href = str(tag["href"]).strip()
            if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
                continue
            absolute = normalize_url(href, base_url)
            if absolute:
                links.append(absolute)
        # Deduplicate while preserving order
        seen: set[str] = set()
        unique: list[str] = []
        for link in links:
            if link not in seen:
                seen.add(link)
                unique.append(link)
        return unique

    # ------------------------------------------------------------------
    # Convenience helpers
    # ------------------------------------------------------------------

    def collect_urls(self, *seed_urls: str) -> set[str]:
        """Return the set of all URLs discovered (including seeds).

        This is a thin wrapper around :meth:`crawl` that discards the per-page
        detail and returns only the URL set.

        Parameters
        ----------
        *seed_urls:
            Starting URLs.

        Returns
        -------
        set[str]
            Every URL that was visited or discovered during the crawl.
        """
        results = self.crawl(*seed_urls)
        all_urls: set[str] = set()
        for result in results:
            all_urls.add(result.url)
            all_urls.update(result.links)
        return all_urls
