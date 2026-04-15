from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional, List, Generator

from sqlalchemy import (
    create_engine, Column, String, Float, DateTime,
    Boolean, Integer, ForeignKey, Text, UniqueConstraint
)
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship

from config import DatabaseConfig

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────
#  Engine + Session
# ──────────────────────────────────────────────

engine = create_engine(DatabaseConfig.URL, echo=DatabaseConfig.ECHO)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


# ──────────────────────────────────────────────
#  Models
# ──────────────────────────────────────────────

class Product(Base):
    __tablename__ = "products"

    id           = Column(String, primary_key=True)   # e.g. "jelly-drops"
    name         = Column(String, nullable=False)
    main_url     = Column(String, nullable=False)
    created_at   = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    price_records = relationship("PriceRecord", back_populates="product")
    alert_logs    = relationship("AlertLog", back_populates="product")


class PriceRecord(Base):
    __tablename__ = "price_records"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    product_id   = Column(String, ForeignKey("products.id"), nullable=False)
    platform_id  = Column(String, nullable=False)    # "main_site" | "amazon" | etc.
    platform_name= Column(String, nullable=False)
    price        = Column(Float, nullable=True)      # None if scrape failed / OOS
    currency     = Column(String, default="USD")
    product_url  = Column(String, nullable=True)     # direct link on that platform
    scraped_at   = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    run_id       = Column(Integer, ForeignKey("scrape_runs.id"), nullable=True)

    product = relationship("Product", back_populates="price_records")
    run     = relationship("ScrapeRun", back_populates="price_records")


class AlertLog(Base):
    __tablename__ = "alert_logs"

    id             = Column(Integer, primary_key=True, autoincrement=True)
    product_id     = Column(String, ForeignKey("products.id"), nullable=False)
    platform_id    = Column(String, nullable=False)
    main_price     = Column(Float, nullable=False)
    third_price    = Column(Float, nullable=False)
    diff_pct       = Column(Float, nullable=False)
    severity       = Column(String, nullable=False)   # "warning" | "critical"
    email_sent     = Column(Boolean, default=False)
    slack_sent     = Column(Boolean, default=False)
    alerted_at     = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    product = relationship("Product", back_populates="alert_logs")


class ScrapeRun(Base):
    __tablename__ = "scrape_runs"

    id             = Column(Integer, primary_key=True, autoincrement=True)
    started_at     = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    finished_at    = Column(DateTime, nullable=True)
    status         = Column(String, default="running")  # running | success | failed
    total_scraped  = Column(Integer, default=0)
    total_failed   = Column(Integer, default=0)
    total_alerts   = Column(Integer, default=0)
    error_message  = Column(Text, nullable=True)

    price_records  = relationship("PriceRecord", back_populates="run")


# ──────────────────────────────────────────────
#  DB init
# ──────────────────────────────────────────────

def init_db():
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created / verified.")


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ──────────────────────────────────────────────
#  CRUD helpers
# ──────────────────────────────────────────────

def upsert_products(db: Session, products: list) -> None:
    """Sync config products into the DB (insert if not exists)."""
    for p in products:
        existing = db.query(Product).filter_by(id=p.id).first()
        if not existing:
            db.add(Product(id=p.id, name=p.name, main_url=p.main_url))
    db.commit()


def create_run(db: Session) -> ScrapeRun:
    run = ScrapeRun()
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def finish_run(db: Session, run: ScrapeRun, status: str,
               total_scraped: int, total_failed: int,
               total_alerts: int, error: Optional[str] = None) -> None:
    run.finished_at   = datetime.now(timezone.utc)
    run.status        = status
    run.total_scraped = total_scraped
    run.total_failed  = total_failed
    run.total_alerts  = total_alerts
    run.error_message = error
    db.commit()


def save_price_record(db: Session, product_id: str, platform_id: str,
                      platform_name: str, price: Optional[float],
                      product_url: Optional[str], run_id: int) -> PriceRecord:
    record = PriceRecord(
        product_id=product_id,
        platform_id=platform_id,
        platform_name=platform_name,
        price=price,
        product_url=product_url,
        run_id=run_id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def get_latest_main_price(db: Session, product_id: str) -> Optional[float]:
    record = (
        db.query(PriceRecord)
        .filter_by(product_id=product_id, platform_id="main_site")
        .order_by(PriceRecord.scraped_at.desc())
        .first()
    )
    return record.price if record else None


def get_price_history(db: Session, product_id: str,
                      platform_id: str, limit: int = 100) -> List[PriceRecord]:
    return (
        db.query(PriceRecord)
        .filter_by(product_id=product_id, platform_id=platform_id)
        .order_by(PriceRecord.scraped_at.desc())
        .limit(limit)
        .all()
    )


def was_recently_alerted(db: Session, product_id: str,
                          platform_id: str, hours: int) -> bool:
    """Return True if an alert was already sent for this product+platform within N hours."""
    from datetime import timedelta
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    exists = (
        db.query(AlertLog)
        .filter(
            AlertLog.product_id == product_id,
            AlertLog.platform_id == platform_id,
            AlertLog.alerted_at >= cutoff,
        )
        .first()
    )
    return exists is not None


def save_alert_log(db: Session, product_id: str, platform_id: str,
                   main_price: float, third_price: float,
                   diff_pct: float, severity: str,
                   email_sent: bool, slack_sent: bool) -> AlertLog:
    log = AlertLog(
        product_id=product_id,
        platform_id=platform_id,
        main_price=main_price,
        third_price=third_price,
        diff_pct=diff_pct,
        severity=severity,
        email_sent=email_sent,
        slack_sent=slack_sent,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log