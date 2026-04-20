"""Tests for web_scout.utils"""

import re
import time

import pytest

from web_scout.utils import (
    build_default_headers,
    compile_patterns,
    get_domain,
    matches_any,
    normalize_url,
    rate_limit,
    same_domain,
)


class TestNormalizeUrl:
    def test_absolute_url_unchanged(self):
        url = "https://example.com/page"
        assert normalize_url(url) == "https://example.com/page"

    def test_fragment_is_stripped(self):
        assert normalize_url("https://example.com/page#section") == "https://example.com/page"

    def test_relative_url_resolved(self):
        assert normalize_url("/about", "https://example.com") == "https://example.com/about"

    def test_relative_url_with_base_path(self):
        result = normalize_url("../page", "https://example.com/dir/file.html")
        assert result == "https://example.com/page"

    def test_non_http_returns_empty(self):
        assert normalize_url("ftp://example.com/file") == ""
        assert normalize_url("mailto:user@example.com") == ""

    def test_empty_input(self):
        assert normalize_url("") == ""


class TestSameDomain:
    def test_same_host(self):
        assert same_domain("https://example.com/a", "https://example.com/b")

    def test_different_host(self):
        assert not same_domain("https://example.com", "https://other.com")

    def test_subdomain_is_different(self):
        assert not same_domain("https://example.com", "https://sub.example.com")


class TestGetDomain:
    def test_basic(self):
        assert get_domain("https://example.com/page") == "example.com"

    def test_with_port(self):
        assert get_domain("http://localhost:8080/") == "localhost:8080"


class TestBuildDefaultHeaders:
    def test_contains_user_agent(self):
        headers = build_default_headers()
        assert "User-Agent" in headers

    def test_extra_headers_merged(self):
        headers = build_default_headers({"X-Custom": "value"})
        assert headers["X-Custom"] == "value"

    def test_extra_overrides_default(self):
        headers = build_default_headers({"User-Agent": "my-bot"})
        assert headers["User-Agent"] == "my-bot"


class TestRateLimit:
    def test_no_wait_first_call(self):
        calls: list[float] = []
        start = time.monotonic()
        rate_limit(calls, 0.01)
        elapsed = time.monotonic() - start
        assert elapsed < 0.05  # should be near-instant
        assert len(calls) == 1

    def test_waits_between_calls(self):
        calls: list[float] = []
        rate_limit(calls, 0.05)
        start = time.monotonic()
        rate_limit(calls, 0.05)
        elapsed = time.monotonic() - start
        assert elapsed >= 0.04


class TestCompilePatterns:
    def test_compiles_valid_patterns(self):
        patterns = compile_patterns([r"/jobs?/", r"/careers?/"])
        assert len(patterns) == 2
        assert all(isinstance(p, re.Pattern) for p in patterns)

    def test_raises_on_invalid_pattern(self):
        with pytest.raises(ValueError, match="Invalid pattern"):
            compile_patterns([r"[invalid"])


class TestMatchesAny:
    def test_matches(self):
        patterns = compile_patterns([r"/jobs?/"])
        assert matches_any("https://example.com/jobs/engineer", patterns)

    def test_no_match(self):
        patterns = compile_patterns([r"/careers/"])
        assert not matches_any("https://example.com/about", patterns)
