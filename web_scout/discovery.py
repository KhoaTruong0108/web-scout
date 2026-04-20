"""
web_scout.discovery – pattern-based discovery of domain-specific URLs.

Built-in patterns cover common URL shapes for job postings and real-estate
listings.  Custom patterns can be supplied at construction time or registered
afterwards with :meth:`Discovery.add_pattern`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable


class DiscoveryError(Exception):
    """Raised when a discovery configuration is invalid."""


@dataclass
class DiscoveryPattern:
    """A named pattern used to classify URLs.

    Attributes
    ----------
    name:
        Human-readable category name (e.g. ``"job_posting"``).
    patterns:
        List of regular-expression strings.  A URL is matched when *any*
        pattern in the list matches.
    compiled:
        Pre-compiled patterns (populated automatically on first use).

    Examples
    --------
    >>> pat = DiscoveryPattern("job", [r"/jobs?/", r"/careers?/"])
    >>> pat.matches("https://example.com/jobs/engineer-123")
    True
    """

    name: str
    patterns: list[str]
    compiled: list[re.Pattern[str]] = field(default_factory=list, repr=False, compare=False)

    def __post_init__(self) -> None:
        self._compile()

    def _compile(self) -> None:
        self.compiled = []
        for pat in self.patterns:
            try:
                self.compiled.append(re.compile(pat, re.IGNORECASE))
            except re.error as exc:
                raise DiscoveryError(f"Invalid pattern {pat!r}: {exc}") from exc

    def matches(self, url: str) -> bool:
        """Return *True* when *url* matches at least one pattern.

        Parameters
        ----------
        url:
            URL string to test.
        """
        return any(pat.search(url) for pat in self.compiled)


# ---------------------------------------------------------------------------
# Built-in patterns
# ---------------------------------------------------------------------------

#: URL patterns that typically indicate a job or career posting.
JOB_PATTERNS = DiscoveryPattern(
    name="job_posting",
    patterns=[
        r"/jobs?/",
        r"/job[-_]posting",
        r"/careers?/",
        r"/career[-_]",
        r"/vacancies?/",
        r"/vacancy[-_]",
        r"/positions?/",
        r"/openings?/",
        r"/apply[-_/]",
        r"[?&]job[_-]?id=",
        r"[?&]jobid=",
        r"lever\.co/",
        r"greenhouse\.io/",
        r"workable\.com/",
        r"boards\.greenhouse\.io",
        r"jobs\.lever\.co",
        r"apply\.workable\.com",
    ],
)

#: URL patterns that typically indicate a real-estate or home listing.
HOME_LISTING_PATTERNS = DiscoveryPattern(
    name="home_listing",
    patterns=[
        r"/listings?/",
        r"/property[-_/]",
        r"/properties/",
        r"/homes?[-_/]",
        r"/house[-_/]",
        r"/apartment[-_/]",
        r"/flat[-_/]",
        r"/real[-_]estate/",
        r"/mls[-_]?[0-9]",
        r"[?&]listing[_-]?id=",
        r"[?&]prop(erty)?id=",
        r"/for[-_]sale/",
        r"/for[-_]rent/",
        r"zillow\.com/homedetails",
        r"realtor\.com/realestateandhomes-detail",
        r"redfin\.com/[A-Z]{2}/",
    ],
)

#: URL patterns that typically indicate a product listing (e-commerce).
PRODUCT_PATTERNS = DiscoveryPattern(
    name="product_listing",
    patterns=[
        r"/products?/",
        r"/item[-_/]",
        r"/sku[-_/]",
        r"/shop/",
        r"/store/",
        r"/catalog(ue)?/",
        r"[?&]sku=",
        r"[?&]product[_-]?id=",
        r"/dp/[A-Z0-9]{10}",  # Amazon ASIN pattern
    ],
)

#: URL patterns for news or blog articles.
ARTICLE_PATTERNS = DiscoveryPattern(
    name="article",
    patterns=[
        r"/articles?/",
        r"/news/",
        r"/blog/",
        r"/posts?/",
        r"/story[-_/]",
        r"/[0-9]{4}/[0-9]{2}/[0-9]{2}/",  # date-based slug
        r"[?&]article[_-]?id=",
    ],
)

#: Default set of built-in patterns.
DEFAULT_PATTERNS: list[DiscoveryPattern] = [
    JOB_PATTERNS,
    HOME_LISTING_PATTERNS,
    PRODUCT_PATTERNS,
    ARTICLE_PATTERNS,
]


# ---------------------------------------------------------------------------
# Discovery engine
# ---------------------------------------------------------------------------


class Discovery:
    """Classify and filter URLs into domain-specific categories.

    Parameters
    ----------
    patterns:
        Initial list of :class:`DiscoveryPattern` objects.  When *None*, the
        :data:`DEFAULT_PATTERNS` are used.
    include_defaults:
        When *True* (and *patterns* is provided), the default patterns are
        merged in *before* any custom ones.

    Examples
    --------
    >>> disc = Discovery()
    >>> disc.classify("https://example.com/jobs/software-engineer")
    ['job_posting']

    >>> disc.filter_by_category(urls, "job_posting")
    ['https://example.com/jobs/software-engineer']
    """

    def __init__(
        self,
        patterns: list[DiscoveryPattern] | None = None,
        include_defaults: bool = False,
    ) -> None:
        if patterns is None:
            self._patterns: list[DiscoveryPattern] = list(DEFAULT_PATTERNS)
        else:
            self._patterns = []
            if include_defaults:
                self._patterns.extend(DEFAULT_PATTERNS)
            self._patterns.extend(patterns)

    # ------------------------------------------------------------------
    # Pattern management
    # ------------------------------------------------------------------

    def add_pattern(self, pattern: DiscoveryPattern) -> None:
        """Add a single :class:`DiscoveryPattern` to the registry.

        Parameters
        ----------
        pattern:
            The pattern to register.
        """
        self._patterns.append(pattern)

    def remove_pattern(self, name: str) -> bool:
        """Remove all patterns with the given *name*.

        Parameters
        ----------
        name:
            Category name to remove.

        Returns
        -------
        bool
            *True* if at least one pattern was removed.
        """
        before = len(self._patterns)
        self._patterns = [p for p in self._patterns if p.name != name]
        return len(self._patterns) < before

    @property
    def pattern_names(self) -> list[str]:
        """Return a list of all registered category names."""
        return [p.name for p in self._patterns]

    # ------------------------------------------------------------------
    # Classification
    # ------------------------------------------------------------------

    def classify(self, url: str) -> list[str]:
        """Return the category names that match *url*.

        Parameters
        ----------
        url:
            The URL to classify.

        Returns
        -------
        list[str]
            Ordered list of matching category names (may be empty).
        """
        return [p.name for p in self._patterns if p.matches(url)]

    def classify_urls(self, urls: Iterable[str]) -> dict[str, list[str]]:
        """Classify every URL in *urls*.

        Parameters
        ----------
        urls:
            Iterable of URL strings.

        Returns
        -------
        dict[str, list[str]]
            Mapping ``{url: [category_name, …]}``.
        """
        return {url: self.classify(url) for url in urls}

    # ------------------------------------------------------------------
    # Filtering helpers
    # ------------------------------------------------------------------

    def filter_by_category(self, urls: Iterable[str], category: str) -> list[str]:
        """Return only URLs that match *category*.

        Parameters
        ----------
        urls:
            Iterable of URL strings to filter.
        category:
            Category name to filter by (e.g. ``"job_posting"``).

        Returns
        -------
        list[str]
            URLs classified under *category*.
        """
        return [url for url in urls if category in self.classify(url)]

    def group_by_category(self, urls: Iterable[str]) -> dict[str, list[str]]:
        """Group URLs by their detected categories.

        A URL that matches multiple categories appears in each group.
        URLs that match no category are placed under the key ``"uncategorised"``.

        Parameters
        ----------
        urls:
            Iterable of URL strings.

        Returns
        -------
        dict[str, list[str]]
            ``{category_name: [url, …]}``.
        """
        groups: dict[str, list[str]] = {}
        for url in urls:
            cats = self.classify(url)
            if not cats:
                groups.setdefault("uncategorised", []).append(url)
            for cat in cats:
                groups.setdefault(cat, []).append(url)
        return groups

    def is_new(self, url: str, seen: set[str]) -> bool:
        """Return *True* when *url* has not been seen before AND matches at
        least one known category.

        This is a convenience helper for incremental discovery pipelines where
        you want to track novel content URLs.

        Parameters
        ----------
        url:
            URL to test.
        seen:
            Set of already-processed URLs (modified in-place when *url* is
            novel).

        Returns
        -------
        bool
            *True* when the URL is new and matches a known pattern.
        """
        if url in seen:
            return False
        if not self.classify(url):
            return False
        seen.add(url)
        return True

    def discover_new(
        self, urls: Iterable[str], seen: set[str] | None = None
    ) -> dict[str, list[str]]:
        """Filter *urls* to those that are new and match known categories.

        Parameters
        ----------
        urls:
            Iterable of URL strings (e.g. from a :class:`~web_scout.Crawler`
            result).
        seen:
            Set of previously seen URLs.  Defaults to an empty set, meaning
            every matching URL is treated as new.

        Returns
        -------
        dict[str, list[str]]
            ``{category_name: [url, …]}`` containing only newly discovered
            URLs.
        """
        if seen is None:
            seen = set()
        novel: list[str] = []
        for url in urls:
            if url not in seen and self.classify(url):
                seen.add(url)
                novel.append(url)
        return self.group_by_category(novel)
