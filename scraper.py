from __future__ import annotations

import asyncio
import logging
import random
import re
from dataclasses import dataclass
from typing import Optional

import httpx
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright, Browser, BrowserContext, Page

from config import PRODUCTS, PLATFORMS, Product, Platform, ScraperConfig

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
#  Result model
# ──────────────────────────────────────────────

@dataclass
class ScrapeResult:
    product_id:    str
    platform_id:   str
    platform_name: str
    price:         Optional[float]
    product_url:   Optional[str]
    error:         Optional[str] = None


# ──────────────────────────────────────────────
#  Helpers
# ──────────────────────────────────────────────

def parse_price(raw: str) -> Optional[float]:
    cleaned = re.sub(r"[^\d.]", "", raw.strip())
    try:
        val = float(cleaned) if cleaned else None
        return val if val and 0 < val < 10000 else None
    except (ValueError, TypeError):
        return None


async def random_delay() -> None:
    ms = random.randint(ScraperConfig.MIN_DELAY_MS, ScraperConfig.MAX_DELAY_MS)
    await asyncio.sleep(ms / 1000)


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

HTTP_HEADERS = {
    "User-Agent":      random.choice(USER_AGENTS),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept":          "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


# ──────────────────────────────────────────────
#  Method 1: Shopify JSON API (fast, no browser)
# ──────────────────────────────────────────────

def scrape_shopify_json(product_url: str, price_in_cents: bool = False) -> Optional[float]:
    """
    Fetch price from Shopify's public JSON API.
    Append .json to any product URL — returns structured data instantly.
    """
    json_url = product_url.rstrip("/") + ".json"
    try:
        r = httpx.get(
            json_url,
            headers={**HTTP_HEADERS, "Accept": "application/json"},
            timeout=15,
            follow_redirects=True,
        )
        if r.status_code != 200:
            logger.warning(f"JSON API {r.status_code} for {json_url}")
            return None

        data  = r.json()
        price = float(data["product"]["variants"][0]["price"])

        if price_in_cents:
            price = round(price / 100, 2)

        if 0 < price < 10000:
            return price

        logger.warning(f"Suspicious price {price} from {json_url}")
        return None

    except Exception as e:
        logger.warning(f"JSON API failed for {json_url}: {e}")
        return None


# ──────────────────────────────────────────────
#  Method 2: Playwright HTML (for Credo only)
# ──────────────────────────────────────────────

async def _new_stealth_context(browser: Browser) -> BrowserContext:
    ctx = await browser.new_context(
        user_agent=random.choice(USER_AGENTS),
        viewport={"width": 1366, "height": 768},
        locale="en-US",
        timezone_id="America/New_York",
        extra_http_headers={
            "Accept-Language":           "en-US,en;q=0.9",
            "Accept":                    "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "DNT":                       "1",
            "Upgrade-Insecure-Requests": "1",
        },
    )
    await ctx.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
        Object.defineProperty(navigator, 'plugins',   { get: () => [1, 2, 3] });
        Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
        window.chrome = { runtime: {} };
    """)
    return ctx


COMMON_SELECTORS = [
    "span.price-item--regular",
    "span.price-item",
    "sale-price",
    ".price__current",
    "[data-product-price]",
    "span.price",
]


async def scrape_playwright_html(browser: Browser, url: str, primary_selector: str) -> Optional[float]:
    ctx  = await _new_stealth_context(browser)
    page: Page = await ctx.new_page()
    try:
        await page.goto(url, timeout=ScraperConfig.PAGE_TIMEOUT_MS, wait_until="domcontentloaded")
        await asyncio.sleep(3)
        html = await page.content()
        if len(html) < 500:
            return None

        soup = BeautifulSoup(html, "html.parser")
        for sel in [primary_selector] + COMMON_SELECTORS:
            el = soup.select_one(sel)
            if el:
                price = parse_price(el.get_text(strip=True))
                if price:
                    return price
        return None

    except Exception as e:
        logger.warning(f"Playwright failed for {url}: {e}")
        return None
    finally:
        await page.close()
        await ctx.close()


# ──────────────────────────────────────────────
#  Scrape one product on main site
# ──────────────────────────────────────────────

async def scrape_main_site(product: Product) -> ScrapeResult:
    for attempt in range(1, ScraperConfig.MAX_RETRIES + 1):
        price = scrape_shopify_json(product.main_url, price_in_cents=False)
        if price:
            logger.info(f"[main_site] {product.id} = ${price:.2f}")
            return ScrapeResult(
                product_id=product.id,
                platform_id="main_site",
                platform_name="Three Ships Beauty (Main)",
                price=price,
                product_url=product.main_url,
            )
        logger.warning(f"[main_site] Attempt {attempt}: no price for {product.id}")
        await asyncio.sleep(ScraperConfig.RETRY_DELAY_SECONDS * attempt)

    return ScrapeResult(
        product_id=product.id,
        platform_id="main_site",
        platform_name="Three Ships Beauty (Main)",
        price=None,
        product_url=product.main_url,
        error="Max retries reached",
    )


# ──────────────────────────────────────────────
#  Scrape one product on a third-party platform
# ──────────────────────────────────────────────

async def scrape_platform(
    product: Product,
    platform: Platform,
    browser: Optional[Browser] = None,
) -> ScrapeResult:
    url = product.platform_urls.get(platform.id)
    if not url:
        return ScrapeResult(
            product_id=product.id,
            platform_id=platform.id,
            platform_name=platform.name,
            price=None,
            product_url=None,
            error="No URL configured",
        )

    for attempt in range(1, ScraperConfig.MAX_RETRIES + 1):
        try:
            if platform.use_json_api:
                # Fast JSON API — no browser needed
                price = scrape_shopify_json(url, price_in_cents=platform.price_in_cents)
            else:
                # Playwright HTML for Credo
                if not browser:
                    raise RuntimeError("Browser required for Playwright scraping")
                price = await scrape_playwright_html(browser, url, platform.price_selector)

            if price:
                logger.info(f"[{platform.id}] {product.id} = ${price:.2f}")
                return ScrapeResult(
                    product_id=product.id,
                    platform_id=platform.id,
                    platform_name=platform.name,
                    price=price,
                    product_url=url,
                )
            logger.warning(f"[{platform.id}] Attempt {attempt}: no price for {product.id}")

        except Exception as e:
            logger.warning(f"[{platform.id}] Attempt {attempt} error for {product.id}: {e}")

        await asyncio.sleep(ScraperConfig.RETRY_DELAY_SECONDS * attempt)

    return ScrapeResult(
        product_id=product.id,
        platform_id=platform.id,
        platform_name=platform.name,
        price=None,
        product_url=url,
        error="Max retries reached",
    )


# ──────────────────────────────────────────────
#  Orchestrator
# ──────────────────────────────────────────────

async def run_all_scrapers() -> list[ScrapeResult]:
    results: list[ScrapeResult] = []

    # Only launch browser if at least one platform needs Playwright
    needs_browser = any(not p.use_json_api for p in PLATFORMS)

    async with async_playwright() as pw:
        browser = None
        if needs_browser:
            browser = await pw.chromium.launch(
                headless=ScraperConfig.HEADLESS,
                args=[
                    "--no-sandbox",
                    "--disable-blink-features=AutomationControlled",
                    "--disable-infobars",
                ],
            )
        try:
            for product in PRODUCTS:
                logger.info(f"--- Scraping: {product.name} ---")

                tasks = [scrape_main_site(product)]
                for platform in PLATFORMS:
                    tasks.append(scrape_platform(product, platform, browser))

                product_results = await asyncio.gather(*tasks)
                results.extend(product_results)
                await random_delay()

        finally:
            if browser:
                await browser.close()

    return results