import httpx
import random
from bs4 import BeautifulSoup

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

def find_price_elements(url, name):
    print(f"\n{'='*60}")
    print(f"Platform: {name}")
    headers = {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    r = httpx.get(url, headers=headers, timeout=20, follow_redirects=True)
    print(f"Status: {r.status_code}")
    soup = BeautifulSoup(r.text, "html.parser")

    print("\n--- Elements containing $ and a number ---")
    seen = set()
    for tag in soup.find_all(True):
        text = tag.get_text(strip=True)
        if '$' in text and len(text) < 25 and any(c.isdigit() for c in text):
            classes = '.'.join(tag.get('class', []))
            key = f"{tag.name}.{classes}"
            if key not in seen:
                seen.add(key)
                print(f"  <{tag.name} class='{classes}'> → '{text}'")

    print("\n--- JSON price data in page ---")
    import re
    prices = re.findall(r'"price"\s*:\s*"?(\d+\.?\d*)"?', r.text[:50000])
    if prices:
        print(f"  Prices found in JSON: {prices[:10]}")

find_price_elements(
    "https://www.thedetoxmarket.com/products/purify-aloe-amino-acid-cleanser",
    "The Detox Market"
)
find_price_elements(
    "https://shop.beauty-heroes.com/products/purify-aloe-amino-acid-cleanser",
    "Beauty Heroes"
)