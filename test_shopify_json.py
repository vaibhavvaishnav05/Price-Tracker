import httpx
import random

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

# Shopify JSON API — just add .json to any product URL
JSON_URLS = {
    "main_site":    "https://www.threeshipsbeauty.com/products/purify.json",
    "credo":        "https://credobeauty.com/products/purify-aloe-amino-acid-gel-cleanser.json",
    "detox_market": "https://www.thedetoxmarket.com/products/purify-aloe-amino-acid-cleanser.json",
    "beauty_heroes":"https://shop.beauty-heroes.com/products/purify-aloe-amino-acid-cleanser.json",
}

headers = {
    "User-Agent":      random.choice(USER_AGENTS),
    "Accept":          "application/json",
    "Accept-Language": "en-US,en;q=0.9",
}

for name, url in JSON_URLS.items():
    print(f"\n{'='*50}")
    print(f"Platform : {name}")
    print(f"URL      : {url}")
    try:
        r = httpx.get(url, headers=headers, timeout=15, follow_redirects=True)
        print(f"Status   : {r.status_code}")
        if r.status_code == 200:
            data  = r.json()
            title = data["product"]["title"]
            price = data["product"]["variants"][0]["price"]
            print(f"Title    : {title}")
            print(f"Price    : ${price}  ✅")
        else:
            print(f"Result   : API not available")
    except Exception as e:
        print(f"Error    : {e}")
# Verify Detox Market price format
print("\n=== Detox Market variant details ===")
r = httpx.get(
    "https://www.thedetoxmarket.com/products/purify-aloe-amino-acid-cleanser.json",
    headers=headers, timeout=15, follow_redirects=True
)
data = r.json()["product"]
print(f"Title: {data['title']}")
for v in data["variants"]:
    price = float(v["price"])
    print(f"  variant={v['title']}  raw={v['price']}  div100=${price/100:.2f}  as-is=${price:.2f}")