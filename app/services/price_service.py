import asyncio
import json
import re
from urllib.parse import quote_plus, urlparse

import httpx
from bs4 import BeautifulSoup
from ddgs import DDGS

try:
    from playwright.sync_api import sync_playwright
except Exception:  # pragma: no cover - optional runtime dependency behavior
    sync_playwright = None


def parse_inr_price(*, raw_text: str) -> float | None:
    matched_value = re.search(r"(?:₹|Rs\.?\s?)\s*([\d,]+(?:\.\d{1,2})?)", raw_text)
    if not matched_value:
        matched_value = re.search(r"\b([\d]{1,3}(?:,[\d]{2,3})+(?:\.\d{1,2})?)\b", raw_text)
    if not matched_value:
        return None
    normalized_value = matched_value.group(1).replace(",", "")
    try:
        return float(normalized_value)
    except ValueError:
        return None


def clean_text(*, value: str) -> str:
    return " ".join(value.split())


def normalize_store_name(*, source: str) -> str:
    normalized = source.strip().lower()
    if "amazon" in normalized:
        return "amazon"
    if "flipkart" in normalized:
        return "flipkart"
    if "myntra" in normalized:
        return "myntra"
    if "croma" in normalized:
        return "croma"
    return normalized or "unknown"


def is_preferred_store_url(*, store: str, product_url: str) -> bool:
    hostname = (urlparse(product_url).hostname or "").lower()
    store_domains = {
        "amazon": ("amazon.in", "amzn.in"),
        "flipkart": ("flipkart.com",),
        "myntra": ("myntra.com",),
        "croma": ("croma.com",),
    }
    allowed_domains = store_domains.get(store, ())
    return any(domain in hostname for domain in allowed_domains)


def parse_json_ld_products(*, html: str, store: str, max_results: int) -> list[dict[str, str | float]]:
    soup = BeautifulSoup(html, "html.parser")
    parsed_items: list[dict[str, str | float]] = []
    scripts = soup.select("script[type='application/ld+json']")

    for script_tag in scripts:
        script_text = script_tag.string or script_tag.get_text(strip=True)
        if not script_text:
            continue
        try:
            payload = json.loads(script_text)
        except Exception:
            continue

        entries = payload if isinstance(payload, list) else [payload]
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            name = clean_text(value=str(entry.get("name", "")))
            url = str(entry.get("url", ""))
            offers = entry.get("offers")
            offer_entries = offers if isinstance(offers, list) else [offers]
            price = None
            for offer in offer_entries:
                if isinstance(offer, dict) and offer.get("price") is not None:
                    try:
                        price = float(str(offer.get("price")).replace(",", ""))
                    except ValueError:
                        price = None
                    if price is not None:
                        break
            if not name or not url or price is None:
                continue
            parsed_items.append(
                {
                    "store": store,
                    "title": name,
                    "price": price,
                    "currency": "INR",
                    "product_url": url,
                }
            )
            if len(parsed_items) >= max_results:
                return parsed_items
    return parsed_items


async def fetch_page(*, client: httpx.AsyncClient, url: str) -> str:
    try:
        response = await client.get(url, timeout=20.0)
        response.raise_for_status()
        return response.text
    except Exception:
        return ""


def _fetch_pages_with_playwright_sync(*, urls: list[str]) -> dict[str, str]:
    if not urls or sync_playwright is None:
        return {}
    rendered_pages: dict[str, str] = {}
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/128.0.0.0 Safari/537.36"
                )
            )
            page = context.new_page()
            for url in urls:
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=45000)
                    page.wait_for_timeout(2000)
                    rendered_pages[url] = page.content()
                except Exception:
                    rendered_pages[url] = ""
            browser.close()
    except Exception:
        return {}
    return rendered_pages


async def fetch_pages_with_playwright(*, urls: list[str]) -> dict[str, str]:
    return await asyncio.to_thread(_fetch_pages_with_playwright_sync, urls=urls)


def parse_amazon_products(*, html: str, max_results: int) -> list[dict[str, str | float]]:
    soup = BeautifulSoup(html, "html.parser")
    parsed_items: list[dict[str, str | float]] = []
    cards = soup.select("div[data-component-type='s-search-result']")
    for card in cards:
        title_element = card.select_one("h2 span")
        price_element = (
            card.select_one("span.a-price > span.a-offscreen")
            or card.select_one("span.a-price-whole")
            or card.select_one("span.a-offscreen")
        )
        link_element = card.select_one("h2 a")
        if not title_element or not price_element or not link_element:
            continue
        parsed_price = parse_inr_price(raw_text=price_element.get_text(strip=True))
        if parsed_price is None:
            continue
        raw_href = str(link_element.get("href", ""))
        product_url = raw_href if raw_href.startswith("http") else f"https://www.amazon.in{raw_href}"
        parsed_items.append(
            {
                "store": "amazon",
                "title": clean_text(value=title_element.get_text(strip=True)),
                "price": parsed_price,
                "currency": "INR",
                "product_url": product_url,
            }
        )
        if len(parsed_items) >= max_results:
            return parsed_items
    return parsed_items


def parse_flipkart_products(*, html: str, max_results: int) -> list[dict[str, str | float]]:
    soup = BeautifulSoup(html, "html.parser")
    parsed_items: list[dict[str, str | float]] = []
    cards = soup.select("div[data-id]")
    for card in cards:
        title_element = card.select_one("a[title]") or card.select_one("div.KzDlHZ")
        price_element = card.select_one("div.Nx9bqj") or card.select_one("div._30jeq3")
        link_element = card.select_one("a[href]")
        if not title_element or not price_element or not link_element:
            continue
        parsed_price = parse_inr_price(raw_text=price_element.get_text(strip=True))
        if parsed_price is None:
            continue
        title_value = title_element.get("title") or title_element.get_text(strip=True)
        parsed_items.append(
            {
                "store": "flipkart",
                "title": clean_text(value=title_value),
                "price": parsed_price,
                "currency": "INR",
                "product_url": f"https://www.flipkart.com{link_element.get('href', '')}",
            }
        )
        if len(parsed_items) >= max_results:
            return parsed_items
    return parsed_items


def parse_myntra_products(*, html: str, max_results: int) -> list[dict[str, str | float]]:
    soup = BeautifulSoup(html, "html.parser")
    parsed_items: list[dict[str, str | float]] = []
    cards = soup.select("li.product-base")
    for card in cards:
        title_brand = card.select_one("h3.product-brand")
        title_name = card.select_one("h4.product-product")
        price_element = card.select_one("span.product-discountedPrice")
        link_element = card.select_one("a")
        if not title_name or not price_element or not link_element:
            continue
        parsed_price = parse_inr_price(raw_text=price_element.get_text(strip=True))
        if parsed_price is None:
            continue
        title_text = clean_text(
            value=f"{title_brand.get_text(strip=True) if title_brand else ''} {title_name.get_text(strip=True)}"
        )
        parsed_items.append(
            {
                "store": "myntra",
                "title": title_text,
                "price": parsed_price,
                "currency": "INR",
                "product_url": f"https://www.myntra.com/{link_element.get('href', '').lstrip('/')}",
            }
        )
        if len(parsed_items) >= max_results:
            return parsed_items
    return parsed_items


def parse_croma_products(*, html: str, max_results: int) -> list[dict[str, str | float]]:
    soup = BeautifulSoup(html, "html.parser")
    parsed_items: list[dict[str, str | float]] = []
    cards = soup.select("li.product-item")
    for card in cards:
        title_element = card.select_one("h3.product-title") or card.select_one("h3")
        price_element = card.select_one("span.amount") or card.select_one(".new-price")
        link_element = card.select_one("a[href]")
        if not title_element or not price_element or not link_element:
            continue
        parsed_price = parse_inr_price(raw_text=price_element.get_text(strip=True))
        if parsed_price is None:
            continue
        raw_href = link_element.get("href", "")
        product_url = raw_href if raw_href.startswith("http") else f"https://www.croma.com{raw_href}"
        parsed_items.append(
            {
                "store": "croma",
                "title": clean_text(value=title_element.get_text(strip=True)),
                "price": parsed_price,
                "currency": "INR",
                "product_url": product_url,
            }
        )
        if len(parsed_items) >= max_results:
            return parsed_items
    return parsed_items


def _search_duckduckgo_prices(*, product_query: str, max_results_per_store: int) -> list[dict[str, str | float]]:
    store_queries = {
        "amazon": f"site:amazon.in {product_query} price",
        "flipkart": f"site:flipkart.com {product_query} price",
        "myntra": f"site:myntra.com {product_query} price",
        "croma": f"site:croma.com {product_query} price",
    }
    aggregated: list[dict[str, str | float]] = []
    with DDGS() as ddgs:
        for store, query in store_queries.items():
            collected_count = 0
            try:
                search_results = ddgs.text(
                    query,
                    region="in-en",
                    safesearch="off",
                    max_results=max(max_results_per_store * 6, 20),
                )
            except Exception:
                search_results = []

            for result in search_results:
                title_text = clean_text(value=str(result.get("title", "")))
                snippet_text = clean_text(value=str(result.get("body", "")))
                product_url = str(result.get("href", "")).strip()
                if not product_url or not is_preferred_store_url(store=store, product_url=product_url):
                    continue

                parsed_price = parse_inr_price(raw_text=f"{title_text} {snippet_text}")
                if parsed_price is None:
                    continue
                aggregated.append(
                    {
                        "store": store,
                        "title": title_text,
                        "price": parsed_price,
                        "currency": "INR",
                        "product_url": product_url,
                    }
                )
                collected_count += 1
                if collected_count >= max_results_per_store:
                    break
    return aggregated


async def fetch_duckduckgo_prices(*, product_query: str, max_results_per_store: int) -> list[dict[str, str | float]]:
    return await asyncio.to_thread(
        _search_duckduckgo_prices,
        product_query=product_query,
        max_results_per_store=max_results_per_store,
    )


async def compare_prices(*, product_query: str, max_results_per_store: int) -> list[dict[str, str | float]]:
    if not product_query.strip():
        return []

    encoded_query = quote_plus(product_query.strip())
    amazon_url = f"https://www.amazon.in/s?k={encoded_query}"
    flipkart_url = f"https://www.flipkart.com/search?q={encoded_query}"
    myntra_url = f"https://www.myntra.com/{encoded_query}"
    croma_url = f"https://www.croma.com/searchB?q={encoded_query}%3Arelevance"

    headers = {
        "user-agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/128.0.0.0 Safari/537.36"
        ),
        "accept-language": "en-IN,en;q=0.9",
        "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "referer": "https://www.google.com/",
    }
    async with httpx.AsyncClient(headers=headers, follow_redirects=True) as client:
        responses = await asyncio.gather(
            fetch_page(client=client, url=amazon_url),
            fetch_page(client=client, url=flipkart_url),
            fetch_page(client=client, url=myntra_url),
            fetch_page(client=client, url=croma_url),
        )

    amazon_html, flipkart_html, myntra_html, croma_html = responses
    amazon_prices = parse_amazon_products(html=amazon_html, max_results=max_results_per_store)
    if not amazon_prices:
        amazon_prices = parse_json_ld_products(
            html=amazon_html, store="amazon", max_results=max_results_per_store
        )

    flipkart_prices = parse_flipkart_products(html=flipkart_html, max_results=max_results_per_store)
    if not flipkart_prices:
        flipkart_prices = parse_json_ld_products(
            html=flipkart_html, store="flipkart", max_results=max_results_per_store
        )

    myntra_prices = parse_myntra_products(html=myntra_html, max_results=max_results_per_store)
    if not myntra_prices:
        myntra_prices = parse_json_ld_products(
            html=myntra_html, store="myntra", max_results=max_results_per_store
        )

    croma_prices = parse_croma_products(html=croma_html, max_results=max_results_per_store)
    if not croma_prices:
        croma_prices = parse_json_ld_products(
            html=croma_html, store="croma", max_results=max_results_per_store
        )

    # Fallback to Playwright-rendered content for stores often blocked on static scraping.
    playwright_needed_urls: list[str] = []
    if not flipkart_prices:
        playwright_needed_urls.append(flipkart_url)
    if not croma_prices:
        playwright_needed_urls.append(croma_url)
    if not myntra_prices:
        playwright_needed_urls.append(myntra_url)

    if playwright_needed_urls:
        playwright_pages = await fetch_pages_with_playwright(urls=playwright_needed_urls)
        if not flipkart_prices and playwright_pages.get(flipkart_url):
            flipkart_prices = parse_flipkart_products(
                html=playwright_pages[flipkart_url],
                max_results=max_results_per_store,
            ) or parse_json_ld_products(
                html=playwright_pages[flipkart_url],
                store="flipkart",
                max_results=max_results_per_store,
            )
        if not croma_prices and playwright_pages.get(croma_url):
            croma_prices = parse_croma_products(
                html=playwright_pages[croma_url],
                max_results=max_results_per_store,
            ) or parse_json_ld_products(
                html=playwright_pages[croma_url],
                store="croma",
                max_results=max_results_per_store,
            )
        if not myntra_prices and playwright_pages.get(myntra_url):
            myntra_prices = parse_myntra_products(
                html=playwright_pages[myntra_url],
                max_results=max_results_per_store,
            ) or parse_json_ld_products(
                html=playwright_pages[myntra_url],
                store="myntra",
                max_results=max_results_per_store,
            )

    all_prices = [
        *amazon_prices,
        *flipkart_prices,
        *myntra_prices,
        *croma_prices,
    ]
    unique_prices: list[dict[str, str | float]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for item in all_prices:
        dedupe_key = (
            str(item.get("store", "")).lower(),
            str(item.get("product_url", "")).strip(),
        )
        if dedupe_key in seen_pairs:
            continue
        seen_pairs.add(dedupe_key)
        unique_prices.append(item)

    if len(unique_prices) < 2:
        duckduckgo_prices = await fetch_duckduckgo_prices(
            product_query=product_query,
            max_results_per_store=max_results_per_store,
        )
        for item in duckduckgo_prices:
            dedupe_key = (
                str(item.get("store", "")).lower(),
                str(item.get("product_url", "")).strip(),
            )
            if dedupe_key in seen_pairs:
                continue
            seen_pairs.add(dedupe_key)
            unique_prices.append(item)

    return sorted(unique_prices, key=lambda item: float(item["price"]))
