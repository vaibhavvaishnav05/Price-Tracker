import os
from dataclasses import dataclass
from typing import List, Dict
from dotenv import load_dotenv

load_dotenv()


@dataclass
class Product:
    id:             str
    name:           str
    main_url:       str
    price_selector: str
    platform_urls:  Dict[str, str]


PRODUCTS: List[Product] = [
    Product(
        id="jelly-drops",
        name="Jelly Drops™ Hyaluronic Acid Serum",
        main_url="https://www.threeshipsbeauty.com/products/jelly-drops-mushroom-hyaluronic-acid-vitamin-c-serum",
        price_selector="span.price-item--regular",
        platform_urls={
            "credo":         "https://credobeauty.com/products/dew-drops-mushroom-hyaluronic-acid-vitamin-c-serum",
            "detox-market":  "https://www.thedetoxmarket.com/products/three-ships-jelly-drops-mushroom-hyaluronic-acid-vitamin-c-serum",
            "beauty-heroes": "https://shop.beauty-heroes.com/products/jelly-drops",
        },
    ),
    Product(
        id="skin-hero",
        name="SkinHero™ Bio-Retinol Serum",
        main_url="https://www.threeshipsbeauty.com/products/skin-hero-bakuchiol-calendula-bio-retinol-serum",
        price_selector="span.price-item--regular",
        platform_urls={
            "credo":         "https://credobeauty.com/products/skin-hero-bakuchiol-calendula-bio-retinol-serum",
            "detox-market":  "https://www.thedetoxmarket.com/products/three-ships-skin-hero-bakuchiol-calendula-bio-retinol-serum",
            "beauty-heroes": "https://shop.beauty-heroes.com/products/skin-hero-bakuchiol-calendula-serum",
        },
    ),
    Product(
        id="firm-believer",
        name="Firm Believer™ Neck + Face Cream",
        main_url="https://www.threeshipsbeauty.com/products/firm-believer-goji-stem-cell-pomegranate-smoothing-neck-face-cream",
        price_selector="span.price-item--regular",
        platform_urls={
            # Credo does not stock this product — omitted intentionally
            "detox-market":  "https://www.thedetoxmarket.com/products/three-ships-firm-believer-goji-stem-cell-pomegranate-smoothing-neck-face-cream",
            "beauty-heroes": "https://shop.beauty-heroes.com/products/firm-believer-smoothing-neck-face-cream",
        },
    ),
    Product(
        id="purify",
        name="Purify Aloe + Amino Acid Gel Cleanser",
        main_url="https://www.threeshipsbeauty.com/products/purify",
        price_selector="span.price-item--regular",
        platform_urls={
            "credo":         "https://credobeauty.com/products/purify-aloe-amino-acid-gel-cleanser",
            "detox-market":  "https://www.thedetoxmarket.com/products/purify-aloe-amino-acid-cleanser",
            "beauty-heroes": "https://shop.beauty-heroes.com/products/purify-aloe-amino-acid-cleanser",
        },
    ),
    Product(
        id="brighter-days",
        name="Brighter Days™ Biodegradable Eye Masks",
        main_url="https://www.threeshipsbeauty.com/products/brighter-days-red-algae-avocado-biodegradable-eye-mask",
        price_selector="span.price-item--regular",
        platform_urls={
            "credo":         "https://credobeauty.com/products/brighter-days-red-algae-avocado-biodegradable-eye-masks",
            "detox-market":  "https://www.thedetoxmarket.com/products/three-ships-brighter-days-red-algae-avocado-biodegradable-eye-mask",
            "beauty-heroes": "https://shop.beauty-heroes.com/products/brighter-days-biodegradable-eye-masks",
        },
    ),
]


@dataclass
class Platform:
    id:             str
    name:           str
    price_selector: str
    use_json_api:   bool = True
    price_in_cents: bool = False
    requires_js:    bool = False


PLATFORMS: List[Platform] = [
    Platform(
        id="credo",
        name="Credo Beauty",
        price_selector="span.price-item--regular",
        use_json_api=False,
        requires_js=True,
    ),
    Platform(
        id="detox-market",
        name="The Detox Market",
        price_selector="span.price",
        use_json_api=True,
        price_in_cents=True,
    ),
    Platform(
        id="beauty-heroes",
        name="Beauty Heroes",
        price_selector="sale-price",
        use_json_api=True,
    ),
]

PLATFORM_MAP = {p.id: p for p in PLATFORMS}


class SchedulerConfig:
    TIMEZONE         = "Asia/Kolkata"
    START_HOUR       = 17
    START_MINUTE     = 0
    END_HOUR         = 2
    END_MINUTE       = 30
    INTERVAL_MINUTES = 60


class AlertConfig:
    WARNING_THRESHOLD_PCT  = 5.0
    CRITICAL_THRESHOLD_PCT = 15.0
    DEDUP_WINDOW_HOURS     = 4


class ScraperConfig:
    MAX_RETRIES         = 3
    RETRY_DELAY_SECONDS = 5
    PAGE_TIMEOUT_MS     = 45_000
    HEADLESS            = False
    MIN_DELAY_MS        = 1000
    MAX_DELAY_MS        = 3000
    PROXY_ENABLED       = bool(os.getenv("SCRAPER_API_KEY"))


class DatabaseConfig:
    URL  = os.getenv("DATABASE_URL") or "sqlite:///./price_tracker.db"
    ECHO = os.getenv("DB_ECHO", "false").lower() == "true"


class EmailConfig:
    SENDGRID_API_KEY = os.getenv("SENDGRID_API_KEY", "")
    FROM_EMAIL       = os.getenv("ALERT_FROM_EMAIL", "alerts@yourdomain.com")
    TO_EMAILS        = os.getenv("ALERT_TO_EMAILS", "client@threeshipsbeauty.com").split(",")
    ENABLED          = bool(SENDGRID_API_KEY)


class SlackConfig:
    WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL", "")
    CHANNEL     = os.getenv("SLACK_CHANNEL", "#price-alerts")
    ENABLED     = bool(WEBHOOK_URL)


class LogConfig:
    LEVEL        = os.getenv("LOG_LEVEL", "INFO")
    DIR          = "logs"
    FILE_NAME    = "price_tracker.log"
    MAX_BYTES    = 5 * 1024 * 1024
    BACKUP_COUNT = 5