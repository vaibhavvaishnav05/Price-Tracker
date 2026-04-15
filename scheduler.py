from __future__ import annotations

import asyncio
import logging
import signal
import sys
from datetime import datetime

import pytz
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger

from config import PRODUCTS, SchedulerConfig
from database import (
    SessionLocal, init_db, upsert_products,
    create_run, finish_run, save_price_record,
)
from scraper import run_all_scrapers
from alerts import compare_prices, dispatch_alerts

logger = logging.getLogger(__name__)

IST = pytz.timezone(SchedulerConfig.TIMEZONE)

# Prevent overlapping runs
_is_running = False


# ──────────────────────────────────────────────
#  IST window check
# ──────────────────────────────────────────────

def is_within_window() -> bool:
    """
    Returns True if current IST time is between
    START_HOUR:START_MINUTE and END_HOUR:END_MINUTE.
    Handles overnight windows (e.g. 17:00 → 02:30).
    """
    now = datetime.now(IST)
    current_minutes = now.hour * 60 + now.minute

    start = SchedulerConfig.START_HOUR * 60 + SchedulerConfig.START_MINUTE
    end   = SchedulerConfig.END_HOUR   * 60 + SchedulerConfig.END_MINUTE

    if start > end:
        # Overnight window: 17:00 → 02:30
        return current_minutes >= start or current_minutes <= end
    else:
        return start <= current_minutes <= end


# ──────────────────────────────────────────────
#  Core pipeline — one full run
# ──────────────────────────────────────────────

def run_pipeline() -> None:
    global _is_running

    if _is_running:
        logger.warning("Previous run still in progress — skipping this tick.")
        return

    if not is_within_window():
        now_ist = datetime.now(IST).strftime("%H:%M")
        logger.info(f"Outside active window ({now_ist} IST) — skipping run.")
        return

    _is_running = True
    logger.info("=" * 60)
    logger.info(f"Pipeline started at {datetime.now(IST).strftime('%Y-%m-%d %H:%M:%S')} IST")

    db = SessionLocal()
    run = create_run(db)

    total_scraped = 0
    total_failed  = 0
    total_alerts  = 0

    try:
        # 1. Scrape all products × all platforms concurrently
        results = asyncio.run(run_all_scrapers())

        # 2. Save every result to DB
        for r in results:
            save_price_record(
                db,
                product_id=r.product_id,
                platform_id=r.platform_id,
                platform_name=r.platform_name,
                price=r.price,
                product_url=r.product_url,
                run_id=run.id,
            )
            if r.price is not None:
                total_scraped += 1
            else:
                total_failed += 1
                if r.error:
                    logger.error(
                        f"Scrape error [{r.platform_id}] {r.product_id}: {r.error}"
                    )

        # 3. Compare prices → generate alerts
        product_name_map = {p.id: p.name for p in PRODUCTS}
        alerts = compare_prices(results, product_name_map)

        logger.info(
            f"Scraped: {total_scraped} | Failed: {total_failed} | "
            f"Alerts triggered: {len(alerts)}"
        )

        # 4. Dispatch alerts (email + Slack) with dedup
        if alerts:
            total_alerts = dispatch_alerts(alerts, db)

        # 5. Mark run as success
        finish_run(
            db, run,
            status="success",
            total_scraped=total_scraped,
            total_failed=total_failed,
            total_alerts=total_alerts,
        )

    except Exception as e:
        logger.exception(f"Pipeline failed: {e}")
        finish_run(
            db, run,
            status="failed",
            total_scraped=total_scraped,
            total_failed=total_failed,
            total_alerts=total_alerts,
            error=str(e),
        )
    finally:
        db.close()
        _is_running = False
        logger.info(f"Pipeline finished. Alerts sent: {total_alerts}")
        logger.info("=" * 60)


# ──────────────────────────────────────────────
#  Graceful shutdown
# ──────────────────────────────────────────────

def _handle_shutdown(signum, frame):
    logger.info(f"Received signal {signum} — shutting down scheduler gracefully.")
    sys.exit(0)


signal.signal(signal.SIGTERM, _handle_shutdown)
signal.signal(signal.SIGINT,  _handle_shutdown)


# ──────────────────────────────────────────────
#  Entry point
# ──────────────────────────────────────────────

def start_scheduler() -> None:
    logger.info("Initialising database...")
    init_db()

    db = SessionLocal()
    upsert_products(db, PRODUCTS)
    db.close()

    scheduler = BlockingScheduler(timezone=IST)
    scheduler.add_job(
        func=run_pipeline,
        trigger=IntervalTrigger(minutes=SchedulerConfig.INTERVAL_MINUTES),
        id="price_tracker",
        name="Three Ships Price Tracker",
        replace_existing=True,
        max_instances=1,       # never run two copies at once
    )

    logger.info(
        f"Scheduler started — running every {SchedulerConfig.INTERVAL_MINUTES} min "
        f"| Active window: {SchedulerConfig.START_HOUR:02d}:{SchedulerConfig.START_MINUTE:02d}"
        f"–{SchedulerConfig.END_HOUR:02d}:{SchedulerConfig.END_MINUTE:02d} IST"
    )

    # Fire once immediately on startup (only if within window)
    run_pipeline()

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped.")


if __name__ == "__main__":
    from logging_config import setup_logging
    setup_logging()
    start_scheduler()