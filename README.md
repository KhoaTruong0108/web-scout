# web-scout

A Python utility package for **web scraping**, **form filling**, **URL crawling**, and **new-URL discovery** (job postings, home listings, product pages, articles, and more).

---

## Features

| Module | What it does |
|---|---|
| `Scraper` | Fetch pages and extract structured data via CSS selectors, JSON-LD, tables, and meta tags |
| `FormFiller` | Detect, fill, and submit HTML forms (GET & POST, CSRF-safe) |
| `Crawler` | Breadth-first multi-page crawler with depth/domain/rate controls |
| `Discovery` | Pattern-based URL classification for jobs, listings, products, and articles |

---

## Installation

```bash
pip install web-scout
```

Or install directly from source:

```bash
git clone https://github.com/KhoaTruong0108/web-scout.git
cd web-scout
pip install -e .
```

**Runtime dependencies:** `requests`, `beautifulsoup4`, `lxml`

---

## Quick Start

### Scraping a page

```python
from web_scout import Scraper

scraper = Scraper()
scraper.load("https://news.ycombinator.com")

# Extract text with a CSS selector
title = scraper.extract_text("title")

# Extract multiple elements
headlines = scraper.extract_texts("a.storylink")

# Extract hyperlinks (absolute, deduplicated)
links = scraper.extract_links()

# Extract multiple fields at once
data = scraper.extract_fields({
    "title": "h1",
    "author": ".byline",
    "date": "time",
})

# Parse a table into a list of dicts
rows = scraper.extract_table("table.results")

# Parse JSON-LD structured data
json_ld = scraper.extract_json_ld()
```

### Filling and submitting a form

```python
from web_scout import FormFiller

filler = FormFiller()
filler.load("https://example.com/login")

# Inspect available forms and fields
forms = filler.get_forms()
print(forms[0].field_names())   # ['username', 'password', 'csrf_token']

# Fill and submit in one step
response = filler.fill_and_submit({
    "username": "alice",
    "password": "s3cr3t",
})
print(response.status_code)
```

### Crawling a website

```python
from web_scout import Crawler

crawler = Crawler(
    max_depth=3,
    max_pages=100,
    delay=0.5,          # seconds between requests
    same_domain_only=True,
)

results = crawler.crawl("https://example.com")

for result in results:
    print(result.url, result.status_code, len(result.links), "links found")

# Or collect all discovered URLs as a set
all_urls = crawler.collect_urls("https://example.com")
```

### Discovering new content URLs

```python
from web_scout import Crawler, Discovery

# Crawl the site
crawler = Crawler(max_depth=2, max_pages=200)
results = crawler.crawl("https://jobs.example.com")
all_urls = {r.url for r in results} | {link for r in results for link in r.links}

# Classify and group discovered URLs
disc = Discovery()
groups = disc.group_by_category(all_urls)
print(groups.get("job_posting", []))
print(groups.get("home_listing", []))

# Track new URLs across multiple crawl runs
seen: set[str] = set()
new_urls = disc.discover_new(all_urls, seen)
print(new_urls)   # {'job_posting': [...], 'article': [...]}
```

### Custom discovery patterns

```python
from web_scout import Discovery
from web_scout import DiscoveryPattern

disc = Discovery()

# Add a custom category
disc.add_pattern(DiscoveryPattern(
    name="auction",
    patterns=[r"/auction/", r"/bid/", r"[?&]lot="],
))

# Remove a built-in category
disc.remove_pattern("product_listing")

# Check what categories a URL matches
disc.classify("https://example.com/auction/lot-42")
# → ['auction']
```

---

## Built-in Discovery Categories

| Category | Typical URL signals |
|---|---|
| `job_posting` | `/jobs/`, `/careers/`, `/vacancies/`, `greenhouse.io`, `lever.co` |
| `home_listing` | `/listings/`, `/property/`, `/for-sale/`, `zillow.com`, `realtor.com` |
| `product_listing` | `/products/`, `/item/`, `/shop/`, `/dp/` (Amazon ASIN) |
| `article` | `/blog/`, `/news/`, `/articles/`, date-based slugs |

---

## API Reference

### `Scraper`

| Method | Description |
|---|---|
| `load(url)` | Fetch a URL and parse the HTML |
| `load_html(html, base_url)` | Parse raw HTML |
| `extract_text(selector)` | First matching element's text |
| `extract_texts(selector)` | All matching elements' text |
| `extract_links(...)` | Page hyperlinks (absolute, unique) |
| `extract_attribute(selector, attr)` | Single element attribute |
| `extract_attributes(selector, attr)` | All matching element attributes |
| `extract_fields(field_map)` | Multi-field CSS-selector extraction |
| `extract_table(selector)` | HTML table → list of dicts |
| `extract_list(selector)` | List of text values |
| `extract_json_ld()` | Parsed JSON-LD blocks |
| `extract_meta_tags()` | `<meta>` name→content mapping |
| `title()` | Page `<title>` text |

### `FormFiller`

| Method | Description |
|---|---|
| `load(url)` | Fetch a page with forms |
| `load_html(html, base_url)` | Parse raw HTML |
| `get_forms()` | List of `Form` objects |
| `fill(form, values)` | Set field values |
| `build_payload(form)` | Build the submission dict |
| `submit(form)` | Submit the form, return response |
| `fill_and_submit(values, ...)` | Fill + submit in one call |

### `Crawler`

| Parameter | Default | Description |
|---|---|---|
| `max_depth` | `2` | Crawl depth (0 = seeds only) |
| `max_pages` | `0` | Page cap (0 = unlimited) |
| `delay` | `0.0` | Seconds between requests |
| `same_domain_only` | `True` | Stay on seed domain |
| `allowed_domains` | `None` | Explicit domain whitelist |
| `url_filter` | `None` | Callable URL filter |
| `ignore_patterns` | `None` | Regex patterns to skip |

### `Discovery`

| Method | Description |
|---|---|
| `classify(url)` | List of matching category names |
| `classify_urls(urls)` | `{url: [categories]}` mapping |
| `filter_by_category(urls, cat)` | URLs matching a single category |
| `group_by_category(urls)` | `{category: [urls]}` grouping |
| `discover_new(urls, seen)` | Novel URLs grouped by category |
| `is_new(url, seen)` | True when URL is new and categorised |
| `add_pattern(pattern)` | Register a custom category |
| `remove_pattern(name)` | Remove a category by name |

---

## Development

```bash
pip install -e ".[dev]"
pytest
```
