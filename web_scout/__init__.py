"""
web_scout – utility package for web scraping, form filling,
URL crawling, and new-URL discovery.
"""

from .scraper import Scraper
from .form_filler import FormFiller
from .crawler import Crawler
from .discovery import Discovery, DiscoveryPattern

__all__ = [
    "Scraper",
    "FormFiller",
    "Crawler",
    "Discovery",
    "DiscoveryPattern",
]

__version__ = "0.1.0"
