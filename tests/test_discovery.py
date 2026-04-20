"""Tests for web_scout.discovery"""

import pytest

from web_scout.discovery import (
    ARTICLE_PATTERNS,
    DEFAULT_PATTERNS,
    HOME_LISTING_PATTERNS,
    JOB_PATTERNS,
    PRODUCT_PATTERNS,
    Discovery,
    DiscoveryError,
    DiscoveryPattern,
)


class TestDiscoveryPattern:
    def test_job_url_matches(self):
        assert JOB_PATTERNS.matches("https://example.com/jobs/senior-engineer")
        assert JOB_PATTERNS.matches("https://example.com/careers/apply")
        assert JOB_PATTERNS.matches("https://boards.greenhouse.io/acme/jobs/123")

    def test_home_listing_matches(self):
        assert HOME_LISTING_PATTERNS.matches("https://example.com/listings/home-123")
        assert HOME_LISTING_PATTERNS.matches("https://example.com/property/456")
        assert HOME_LISTING_PATTERNS.matches("https://example.com/for-sale/house")

    def test_product_listing_matches(self):
        assert PRODUCT_PATTERNS.matches("https://example.com/products/widget")
        assert PRODUCT_PATTERNS.matches("https://amazon.com/dp/B07XYZ1234")

    def test_article_matches(self):
        assert ARTICLE_PATTERNS.matches("https://example.com/blog/post-title")
        assert ARTICLE_PATTERNS.matches("https://news.example.com/2024/01/15/story")

    def test_no_match(self):
        assert not JOB_PATTERNS.matches("https://example.com/about")
        assert not HOME_LISTING_PATTERNS.matches("https://example.com/contact")

    def test_invalid_pattern_raises(self):
        with pytest.raises(DiscoveryError):
            DiscoveryPattern(name="bad", patterns=[r"[invalid"])

    def test_pattern_case_insensitive(self):
        assert JOB_PATTERNS.matches("https://example.com/JOBS/123")


class TestDiscoveryClassify:
    def setup_method(self):
        self.disc = Discovery()

    def test_classify_job_url(self):
        cats = self.disc.classify("https://example.com/jobs/engineer")
        assert "job_posting" in cats

    def test_classify_home_url(self):
        cats = self.disc.classify("https://example.com/listings/home-123")
        assert "home_listing" in cats

    def test_classify_unknown_url(self):
        cats = self.disc.classify("https://example.com/about-us")
        assert cats == []

    def test_classify_multiple_categories(self):
        # /blog/ matches article; /careers/ matches job_posting
        cats = self.disc.classify("https://example.com/blog/careers/spotlight")
        assert "job_posting" in cats
        assert "article" in cats


class TestDiscoveryFilterAndGroup:
    def setup_method(self):
        self.disc = Discovery()
        self.urls = [
            "https://example.com/jobs/engineer",
            "https://example.com/listings/home-456",
            "https://example.com/about",
            "https://example.com/careers/apply",
            "https://example.com/products/widget",
        ]

    def test_filter_by_category_job(self):
        jobs = self.disc.filter_by_category(self.urls, "job_posting")
        assert len(jobs) == 2
        assert "https://example.com/jobs/engineer" in jobs
        assert "https://example.com/careers/apply" in jobs

    def test_filter_by_category_home(self):
        homes = self.disc.filter_by_category(self.urls, "home_listing")
        assert len(homes) == 1

    def test_group_by_category(self):
        groups = self.disc.group_by_category(self.urls)
        assert "job_posting" in groups
        assert "home_listing" in groups
        assert "uncategorized" in groups
        assert "https://example.com/about" in groups["uncategorized"]

    def test_classify_urls(self):
        result = self.disc.classify_urls(self.urls)
        assert isinstance(result, dict)
        assert "job_posting" in result["https://example.com/jobs/engineer"]


class TestDiscoveryIsNew:
    def test_new_url(self):
        disc = Discovery()
        seen: set[str] = set()
        assert disc.is_new("https://example.com/jobs/123", seen) is True
        assert "https://example.com/jobs/123" in seen

    def test_already_seen(self):
        disc = Discovery()
        seen = {"https://example.com/jobs/123"}
        assert disc.is_new("https://example.com/jobs/123", seen) is False

    def test_unmatched_url_not_new(self):
        disc = Discovery()
        seen: set[str] = set()
        assert disc.is_new("https://example.com/about", seen) is False


class TestDiscoverNew:
    def setup_method(self):
        self.disc = Discovery()
        self.urls = [
            "https://example.com/jobs/engineer",
            "https://example.com/jobs/designer",
            "https://example.com/about",
        ]

    def test_discover_new_returns_grouped(self):
        result = self.disc.discover_new(self.urls)
        assert "job_posting" in result
        assert len(result["job_posting"]) == 2

    def test_discover_new_respects_seen(self):
        seen = {"https://example.com/jobs/engineer"}
        result = self.disc.discover_new(self.urls, seen)
        assert len(result.get("job_posting", [])) == 1

    def test_discover_new_updates_seen(self):
        seen: set[str] = set()
        self.disc.discover_new(self.urls, seen)
        assert "https://example.com/jobs/engineer" in seen


class TestDiscoveryPatternManagement:
    def test_add_custom_pattern(self):
        disc = Discovery()
        custom = DiscoveryPattern("auction", [r"/auction/", r"/bid/"])
        disc.add_pattern(custom)
        assert "auction" in disc.pattern_names
        # Use a URL that only matches the auction pattern, not any default
        cats = disc.classify("https://example.com/auction/lot-456")
        assert "auction" in cats

    def test_remove_pattern(self):
        disc = Discovery()
        removed = disc.remove_pattern("job_posting")
        assert removed is True
        assert "job_posting" not in disc.pattern_names

    def test_remove_nonexistent_pattern(self):
        disc = Discovery()
        removed = disc.remove_pattern("nonexistent")
        assert removed is False

    def test_custom_patterns_only(self):
        custom = DiscoveryPattern("custom", [r"/custom/"])
        disc = Discovery(patterns=[custom])
        assert disc.pattern_names == ["custom"]

    def test_include_defaults_with_custom(self):
        custom = DiscoveryPattern("custom", [r"/custom/"])
        disc = Discovery(patterns=[custom], include_defaults=True)
        assert "job_posting" in disc.pattern_names
        assert "custom" in disc.pattern_names
