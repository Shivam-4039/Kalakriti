"""
Polite scraper for IndiaMART category pages.

One record per product card. Each record keeps the specification rows
(label -> value) exactly as shown on the page. Mapping labels to schema
columns happens later, in the enrichment stage, so this file never guesses.

Features:
  - One output file per category (data/raw/<category>.json), so one category
    can be rerun without touching the others
  - Categories switched on or off with the 'enabled' flag
  - Random delay before each live request, rotating User-Agents
  - Local HTML cache: a cached page is never downloaded again
  - One record per product card, deduplicated by listing ID

Usage (from AI_Model/):
    python pricing/scraper/indiamart_scraper.py
"""

import json
import random
import re
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

import requests
from bs4 import BeautifulSoup, Tag

AI_MODEL_DIR = Path(__file__).resolve().parents[2]
if str(AI_MODEL_DIR) not in sys.path:
    sys.path.insert(0, str(AI_MODEL_DIR))

from pricing import config as cfg  # noqa: E402

CACHE_DIR = cfg.SCRAPER_CACHE_DIR
RAW_DIR = cfg.RAW_DIR
CACHE_DIR.mkdir(parents=True, exist_ok=True)
RAW_DIR.mkdir(parents=True, exist_ok=True)

# Selectors observed in the cached IndiaMART category pages
CARD_SELECTOR = "article.template7-product-card"
FALLBACK_CARD_SELECTOR = ".card, .lst_cl, .m_lst, .prd-card"
TITLE_SELECTOR = "a.prdtitle, h2"
PRICE_SELECTOR = ".prc, .price, .card-price, .p-price"
UNIT_SELECTOR = ".prcut"
SPEC_LIST_SELECTOR = "dl.template7-isq-list"
CONTACT_BUTTON_SELECTOR = "button.contact-supplier-btn"
SELLER_SELECTOR = ".company-name, .supplier-name, .company, .c-name"
CITY_FILTER_SELECTOR = "[class*='fltr-item--city']"

PRICE_PATTERN = re.compile(r"(?:₹|Rs\.?|INR)\s*([\d,]+(?:\.\d+)?)", re.IGNORECASE)
LISTING_ID_IN_BUTTON = re.compile(r"dispId(\d+)")
LISTING_ID_IN_URL = re.compile(r"-(\d+)\.html$")
COUNT_SUFFIX_PATTERN = re.compile(r"\s*\(\s*[\d,]+\s*\)\s*$")
LOCATION_NAME_PATTERN = re.compile(r"[A-Za-z][A-Za-z .'\-]{1,39}")

@dataclass
class ScrapedListing:
    category_key: str
    source: str
    listing_id: str
    title: str
    price_text: str
    numeric_price_inr: Optional[float]
    price_unit: str
    seller_name: str
    seller_type: str
    location_text: str
    specs: dict
    product_url: str
    scraped_at: str


def get_request_headers() -> dict:
    return {
        "User-Agent": cfg.SCRAPER_USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Connection": "keep-alive",
    }


def fetch_category_html(category_key: str, url: Optional[str]) -> Optional[str]:
    """Returns HTML from the local cache, or downloads it once and caches it. None if neither is available."""
    cache_file = CACHE_DIR / f"{category_key}.html"

    if cache_file.exists():
        print(f"[cache] Loading local HTML for category '{category_key}'")
        return cache_file.read_text(encoding="utf-8")

    if not cfg.SCRAPER_ALLOW_LIVE_FETCH:
        print(
            f"[skip] '{category_key}': no cached HTML; live fetching is disabled "
            "in config.SCRAPER_ALLOW_LIVE_FETCH"
        )
        return None

    if not url:
        print(f"[skip] '{category_key}': no cache file and no URL configured")
        return None

    print(f"[fetch] Downloading live page for '{category_key}': {url}")
    time.sleep(
        random.uniform(
            cfg.SCRAPER_DELAY_MIN_SECONDS,
            cfg.SCRAPER_DELAY_MAX_SECONDS,
        )
    )

    response = requests.get(
        url,
        headers=get_request_headers(),
        timeout=cfg.SCRAPER_REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()

    cache_file.write_text(response.text, encoding="utf-8")
    print(f"[fetch] Saved to cache: {cache_file.name}")
    return response.text


def select_cards(soup: BeautifulSoup, category_key: str) -> list[Tag]:
    cards = soup.select(CARD_SELECTOR)
    if cards:
        return cards
    print(f"[warn] Primary card selector matched nothing for '{category_key}'; using fallback selector")
    return soup.select(FALLBACK_CARD_SELECTOR)


def build_city_vocabulary(soup: BeautifulSoup) -> dict[str, str]:
    """Maps lowercase location name -> display name, taken from the category's filter sidebar."""
    vocabulary: dict[str, str] = {}
    for element in soup.select(CITY_FILTER_SELECTOR):
        for text in element.find_all(string=True):
            name = COUNT_SUFFIX_PATTERN.sub("", text).strip()
            if LOCATION_NAME_PATTERN.fullmatch(name):
                vocabulary.setdefault(name.lower(), name)
    return vocabulary


def extract_location(card: Tag, city_vocabulary: dict[str, str]) -> str:
    """Returns the first text node in the card that exactly matches a known location name."""
    if not city_vocabulary:
        return ""
    for text in card.find_all(string=True):
        match = city_vocabulary.get(text.strip().lower())
        if match:
            return match
    return ""


def extract_price(card: Tag) -> tuple[str, Optional[float]]:
    price_elem = card.select_one(PRICE_SELECTOR)
    text = price_elem.get_text(" ", strip=True) if price_elem else card.get_text(" ", strip=True)
    match = PRICE_PATTERN.search(text)
    if not match:
        return "", None
    price_text = match.group(0)
    number = float(match.group(1).replace(",", ""))
    if not (cfg.MIN_VALID_PRICE <= number <= cfg.MAX_VALID_PRICE):
        return price_text, None
    return price_text, number


def extract_price_unit(card: Tag) -> str:
    unit_elem = card.select_one(UNIT_SELECTOR)
    return unit_elem.get_text(" ", strip=True) if unit_elem else ""


def extract_product_url(card: Tag) -> str:
    link = (
        card.select_one("a.prdtitle")
        or card.select_one("a[href*='proddetail']")
        or card.select_one("a[href]")
    )
    if not link:
        return ""
    href = (link.get("href") or "").strip()
    if href.startswith("//"):
        href = "https:" + href
    return href


def extract_listing_id(card: Tag, product_url: str) -> str:
    button = card.select_one(CONTACT_BUTTON_SELECTOR)
    if button:
        match = LISTING_ID_IN_BUTTON.search(button.get("id", ""))
        if match:
            return match.group(1)
    match = LISTING_ID_IN_URL.search(product_url)
    return match.group(1) if match else ""


def extract_seller_name(card: Tag) -> str:
    element = card.select_one(SELLER_SELECTOR)
    return element.get_text(" ", strip=True) if element else ""


def extract_specs(card: Tag) -> dict:
    """Returns the specification rows as {label: value}. Empty dict if the card has no spec block."""
    spec_list = card.select_one(SPEC_LIST_SELECTOR)
    if spec_list is None:
        return {}

    specs: dict[str, str] = {}
    pending_label = None
    for element in spec_list.find_all(["dt", "dd"]):
        text = element.get_text(" ", strip=True)
        if element.name == "dt":
            pending_label = text
        elif pending_label:
            specs.setdefault(pending_label, text)
            pending_label = None
    return specs


def parse_indiamart_listings(
    category_key: str,
    html_content: str,
    scraped_at: str,
    source_name: str,
    seller_type: str,
) -> list[ScrapedListing]:
    soup = BeautifulSoup(html_content, "html.parser")
    cards = select_cards(soup, category_key)
    city_vocabulary = build_city_vocabulary(soup)

    listings: list[ScrapedListing] = []
    seen_keys: set[str] = set()

    for card in cards:
        title_elem = card.select_one(TITLE_SELECTOR)
        title = title_elem.get_text(" ", strip=True) if title_elem else ""
        if len(title) < cfg.SCRAPER_MIN_TITLE_LENGTH:
            continue

        product_url = extract_product_url(card)
        listing_id = extract_listing_id(card, product_url)
        dedupe_key = listing_id or product_url or title
        if dedupe_key in seen_keys:
            continue
        seen_keys.add(dedupe_key)

        price_text, numeric_price = extract_price(card)

        listings.append(ScrapedListing(
            category_key=category_key,
            source=source_name,
            listing_id=listing_id,
            title=title,
            price_text=price_text,
            numeric_price_inr=numeric_price,
            price_unit=extract_price_unit(card),
            seller_name=extract_seller_name(card),
            seller_type=seller_type,
            location_text=extract_location(card, city_vocabulary),
            specs=extract_specs(card),
            product_url=product_url,
            scraped_at=scraped_at,
        ))

    priced = sum(1 for x in listings if x.numeric_price_inr is not None)
    located = sum(1 for x in listings if x.location_text)
    with_specs = sum(1 for x in listings if x.specs)
    print(
        f"[parser] '{category_key}': {len(cards)} cards -> {len(listings)} listings | "
        f"price {priced} | location {located} | specs {with_specs} | "
        f"no spec block {len(listings) - with_specs} | "
        f"city names in sidebar {len(city_vocabulary)}"
    )
    return listings


def save_category_file(category_key: str, listings: list[ScrapedListing]) -> Path:
    path = RAW_DIR / f"{category_key}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump([asdict(item) for item in listings], f, indent=2, ensure_ascii=False)
    return path


def main():
    run_timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    total = 0
    failures = []

    for cat_key, settings in cfg.CATEGORIES.items():
        if not settings.get("enabled"):
            print(f"[skip] '{cat_key}': disabled in config.CATEGORIES")
            continue

        try:
            source_name = settings.get("source")
            source = cfg.SOURCES.get(source_name)
            if source is None:
                raise ValueError(
                    f"Source '{source_name}' for category '{cat_key}' "
                    "is not configured in config.SOURCES"
                )

            html = fetch_category_html(cat_key, settings.get("url"))
            if html is None:
                raise RuntimeError(f"No cached HTML or URL available for '{cat_key}'")

            listings = parse_indiamart_listings(
                cat_key,
                html,
                run_timestamp,
                source_name,
                source["seller_type"],
            )
            if not listings:
                raise RuntimeError(
                    f"No listings parsed for '{cat_key}'; existing raw file left unchanged"
                )

            path = save_category_file(cat_key, listings)
            total += len(listings)
            print(f"[done] '{cat_key}': {len(listings)} listings saved to {path}")
        except Exception as e:
            print(f"[error] Failed scraping '{cat_key}': {e}")
            failures.append(cat_key)

    print(f"\n[done] Total listings written this run: {total}")
    if failures:
        raise SystemExit(f"[error] Scraping failed for configured categories: {', '.join(failures)}")


if __name__ == "__main__":
    main()