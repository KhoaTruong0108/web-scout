"""
web_scout.utils – shared helpers used across the package.
"""

from __future__ import annotations

import re
import time
from typing import Any
from urllib.parse import urljoin, urlparse, urlunparse


def normalize_url(url: str, base_url: str = "") -> str:
    """Return an absolute, normalised URL.

    Relative URLs are resolved against *base_url*.  Fragments are stripped so
    that ``https://example.com/page#section`` and
    ``https://example.com/page`` are treated as the same resource.

    Parameters
    ----------
    url:
        The URL to normalise.  May be relative.
    base_url:
        Base URL used to resolve relative *url* values.

    Returns
    -------
    str
        Absolute URL without a fragment component, or an empty string if the
        input cannot be resolved to a valid HTTP/HTTPS URL.
    """
    if base_url:
        url = urljoin(base_url, url)
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return ""
    # Strip fragment
    normalised = urlunparse(parsed._replace(fragment=""))
    return normalised


def same_domain(url_a: str, url_b: str) -> bool:
    """Return *True* when both URLs share the same network location (host).

    Parameters
    ----------
    url_a:
        First URL.
    url_b:
        Second URL.
    """
    return urlparse(url_a).netloc == urlparse(url_b).netloc


def get_domain(url: str) -> str:
    """Return the network location (``host[:port]``) of *url*.

    Parameters
    ----------
    url:
        Absolute URL.
    """
    return urlparse(url).netloc


def build_default_headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Return a sensible set of request headers, optionally merged with *extra*.

    Parameters
    ----------
    extra:
        Additional headers to merge in (these take precedence).
    """
    headers: dict[str, str] = {
        "User-Agent": (
            "Mozilla/5.0 (compatible; web-scout/0.1; "
            "+https://github.com/KhoaTruong0108/web-scout)"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
    }
    if extra:
        headers.update(extra)
    return headers


def rate_limit(calls: list[float], min_interval: float) -> None:
    """Block until at least *min_interval* seconds have passed since the last call.

    Appends the current timestamp to *calls* after any required sleep.

    Parameters
    ----------
    calls:
        Mutable list of previous call timestamps (``time.monotonic()``).
        Pass an empty list for the first call; it is modified in-place.
    min_interval:
        Minimum number of seconds between successive calls.
    """
    if calls:
        elapsed = time.monotonic() - calls[-1]
        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)
    calls.append(time.monotonic())


def compile_patterns(patterns: list[str]) -> list[re.Pattern[str]]:
    """Compile a list of regex pattern strings into ``re.Pattern`` objects.

    Parameters
    ----------
    patterns:
        List of regular-expression strings.

    Returns
    -------
    list[re.Pattern[str]]
        Compiled patterns.

    Raises
    ------
    ValueError
        If any pattern string is not a valid regular expression.
    """
    compiled: list[re.Pattern[str]] = []
    for pat in patterns:
        try:
            compiled.append(re.compile(pat))
        except re.error as exc:
            raise ValueError(f"Invalid pattern {pat!r}: {exc}") from exc
    return compiled


def matches_any(text: str, patterns: list[re.Pattern[str]]) -> bool:
    """Return *True* when *text* matches at least one pattern in *patterns*.

    Parameters
    ----------
    text:
        The string to test.
    patterns:
        Pre-compiled regular expressions.
    """
    return any(pat.search(text) for pat in patterns)


def extract_meta(soup: Any, name: str) -> str:
    """Extract the ``content`` attribute of a ``<meta name="…">`` tag.

    Parameters
    ----------
    soup:
        A ``BeautifulSoup`` document object.
    name:
        Value of the ``name`` attribute to look for (case-insensitive).

    Returns
    -------
    str
        The value of the ``content`` attribute, or an empty string if the tag
        is not found.
    """
    tag = soup.find("meta", attrs={"name": re.compile(name, re.IGNORECASE)})
    if tag and tag.get("content"):
        return str(tag["content"])
    return ""
