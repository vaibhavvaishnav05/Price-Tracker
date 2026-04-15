import httpx
import asyncio
import random
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

TESTS = [
    {
        "name":     "main_site",
        "url":      "https://www.threeshipsbeauty.com/products/purify",
        "selector": "span.price-item--regular",
        "js":       False,
    },
    {
        "name":     "beauty_heroes",
        "url":      "https://shop.beauty-heroes.com/products/purify-aloe-amino-acid-cleanser",
        "selector": "sale-price",
        "js":       False,
    },
    {
        "name":     "detox_market",
        "url":      "https://www.thedetoxmarket.com/products/purify-aloe-amino-acid-cleanser",
        "selector": "span.price",
        "js":       True,    # needs Playwright
    },
    {
        "name":     "credo",
        "url":      "https://credobeauty.com/products/purify-aloe-amino-acid-gel-cleanser",
        "selector": "span.price__current",
        "js":       True,    # needs Playwright
    },
]

COMMON = ["span.price-item--regular","span.price-item","sale-price",".price__current","span.price","[data-product-price]"]

def check_html(html, primary_selector, name):
    soup = BeautifulSoup(html, "html.parser")
    for sel in [primary_selector] + COMMON:
        el = soup.select_one(sel)
        if el:
            text = el.get_text(strip=True)
            import re
            val = re.sub(r"[^\d.]", "", text)
            try:
                price = float(val)
                if 0 < price < 10000:
                    print(f"  Price : ${price:.2f}  (selector: {sel})  ✅")
                    return
            except Exception:
                pass
    print(f"  Price : NOT FOUND ❌")


async def run_tests():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)

        for t in TESTS:
            print(f"\n{'='*55}")
            print(f"Platform : {t['name']}")
            print(f"URL      : {t['url']}")
            print(f"Method   : {'Playwright' if t['js'] else 'HTTP'}")

            if not t["js"]:
                # Plain HTTP
                r = httpx.get(t["url"], headers={"User-Agent": random.choice(USER_AGENTS)},
                              timeout=20, follow_redirects=True)
                print(f"Status   : {r.status_code}")
                if r.status_code == 200:
                    check_html(r.text, t["selector"], t["name"])
                else:
                    print(f"  BLOCKED ❌")
            else:
                # Playwright
                ctx  = await browser.new_context(user_agent=random.choice(USER_AGENTS))
                page = await ctx.new_page()
                await page.add_init_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
                try:
                    await page.goto(t["url"], timeout=45000, wait_until="domcontentloaded")
                    await asyncio.sleep(3)
                    html = await page.content()
                    print(f"HTML len : {len(html)}")
                    check_html(html, t["selector"], t["name"])
                except Exception as e:
                    print(f"  ERROR: {e} ❌")
                finally:
                    await page.close()
                    await ctx.close()

        await browser.close()

asyncio.run(run_tests())