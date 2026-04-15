from __future__ import annotations

import logging
import smtplib
import os
from dataclasses import dataclass
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List, Optional

from config import AlertConfig, EmailConfig
from database import Session, was_recently_alerted, save_alert_log
from scraper import ScrapeResult

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
#  Alert data model
# ──────────────────────────────────────────────

@dataclass
class PriceAlert:
    product_id:    str
    product_name:  str
    platform_id:   str
    platform_name: str
    main_price:    float
    third_price:   float
    diff_amount:   float
    diff_pct:      float
    severity:      str            # "warning" | "critical"
    product_url:   Optional[str]


# ──────────────────────────────────────────────
#  Price comparison engine
# ──────────────────────────────────────────────

def compare_prices(
    results: List[ScrapeResult],
    product_name_map: dict,
) -> List[PriceAlert]:
    by_product: dict[str, dict[str, ScrapeResult]] = {}
    for r in results:
        by_product.setdefault(r.product_id, {})[r.platform_id] = r

    alerts: List[PriceAlert] = []

    for product_id, platform_results in by_product.items():
        main = platform_results.get("main_site")
        if not main or main.price is None:
            logger.warning(f"No main site price for {product_id} — skipping comparison")
            continue

        for platform_id, result in platform_results.items():
            if platform_id == "main_site":
                continue
            if result.price is None:
                continue

            diff_amount = main.price - result.price
            diff_pct    = (diff_amount / main.price) * 100

            if diff_pct < AlertConfig.WARNING_THRESHOLD_PCT:
                continue

            severity = (
                "critical"
                if diff_pct >= AlertConfig.CRITICAL_THRESHOLD_PCT
                else "warning"
            )

            alerts.append(PriceAlert(
                product_id=product_id,
                product_name=product_name_map.get(product_id, product_id),
                platform_id=platform_id,
                platform_name=result.platform_name,
                main_price=main.price,
                third_price=result.price,
                diff_amount=round(diff_amount, 2),
                diff_pct=round(diff_pct, 2),
                severity=severity,
                product_url=result.product_url,
            ))

    return alerts


# ──────────────────────────────────────────────
#  Gmail SMTP sender
# ──────────────────────────────────────────────

def _build_email_html(alert: PriceAlert) -> str:
    color = "#D32F2F" if alert.severity == "critical" else "#F57C00"
    label = alert.severity.upper()
    link_html = (
        f'<p><a href="{alert.product_url}" style="color:#1565C0;">'
        f'View on {alert.platform_name}</a></p>'
        if alert.product_url else ""
    )
    return f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;">
      <div style="background:{color};color:white;padding:12px 20px;border-radius:6px 6px 0 0;">
        <strong>[{label}] Price Undercut Detected — Three Ships Beauty</strong>
      </div>
      <div style="border:1px solid #ddd;padding:20px;border-radius:0 0 6px 6px;">
        <h3 style="margin-top:0;">{alert.product_name}</h3>
        <table style="width:100%;border-collapse:collapse;font-size:14px;">
          <tr style="background:#f5f5f5;">
            <td style="padding:8px 12px;"><strong>Main site price</strong></td>
            <td style="padding:8px 12px;">${alert.main_price:.2f}</td>
          </tr>
          <tr>
            <td style="padding:8px 12px;"><strong>Seller</strong></td>
            <td style="padding:8px 12px;">{alert.platform_name}</td>
          </tr>
          <tr style="background:#f5f5f5;">
            <td style="padding:8px 12px;"><strong>Seller price</strong></td>
            <td style="padding:8px 12px;color:{color};"><strong>${alert.third_price:.2f}</strong></td>
          </tr>
          <tr>
            <td style="padding:8px 12px;"><strong>Undercut by</strong></td>
            <td style="padding:8px 12px;color:{color};">
              <strong>${alert.diff_amount:.2f} ({alert.diff_pct:.1f}%)</strong>
            </td>
          </tr>
        </table>
        {link_html}
        <hr style="border:none;border-top:1px solid #eee;margin:16px 0;">
        <p style="font-size:12px;color:#888;margin:0;">
          Sent by Three Ships Beauty Price Tracker &mdash; automated alert
        </p>
      </div>
    </div>
    """


def send_email(alert: PriceAlert) -> bool:
    gmail_user     = os.getenv("ALERT_FROM_EMAIL", "")
    gmail_password = os.getenv("GMAIL_APP_PASSWORD", "")
    to_emails      = os.getenv("ALERT_TO_EMAILS", "").split(",")

    if not gmail_user or not gmail_password:
        logger.info("Gmail credentials not set — skipping email alert")
        return False

    try:
        label   = alert.severity.upper()
        subject = (
            f"[{label}] Price Undercut: {alert.product_name} "
            f"on {alert.platform_name} (-{alert.diff_pct:.1f}%)"
        )

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = gmail_user
        msg["To"]      = ", ".join(to_emails)

        # Plain text fallback
        plain = (
            f"{label} — Price Undercut Detected\n\n"
            f"Product : {alert.product_name}\n"
            f"Seller  : {alert.platform_name}\n"
            f"Main    : ${alert.main_price:.2f}\n"
            f"Seller  : ${alert.third_price:.2f}\n"
            f"Diff    : -${alert.diff_amount:.2f} ({alert.diff_pct:.1f}%)\n"
            f"URL     : {alert.product_url or 'N/A'}\n"
        )
        msg.attach(MIMEText(plain, "plain"))
        msg.attach(MIMEText(_build_email_html(alert), "html"))

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(gmail_user, gmail_password)
            server.sendmail(gmail_user, to_emails, msg.as_string())

        logger.info(f"Email sent for {alert.product_id} on {alert.platform_id}")
        return True

    except Exception as e:
        logger.error(f"Email send failed for {alert.product_id}: {e}")
        return False


# ──────────────────────────────────────────────
#  Test email — sends a dummy alert to verify setup
# ──────────────────────────────────────────────

def send_test_email() -> bool:
    test_alert = PriceAlert(
        product_id="purify",
        product_name="Purify Aloe + Amino Acid Gel Cleanser",
        platform_id="test-platform",
        platform_name="Test Platform",
        main_price=24.00,
        third_price=18.00,
        diff_amount=6.00,
        diff_pct=25.0,
        severity="critical",
        product_url="https://www.threeshipsbeauty.com/products/purify",
    )
    logger.info("Sending test email...")
    result = send_email(test_alert)
    if result:
        logger.info("Test email sent successfully!")
    else:
        logger.error("Test email failed — check .env credentials")
    return result


# ──────────────────────────────────────────────
#  Main dispatch — called from pipeline
# ──────────────────────────────────────────────

def dispatch_alerts(alerts: List[PriceAlert], db: Session) -> int:
    sent_count = 0

    for alert in alerts:
        if was_recently_alerted(
            db,
            alert.product_id,
            alert.platform_id,
            AlertConfig.DEDUP_WINDOW_HOURS,
        ):
            logger.info(
                f"Skipping duplicate alert: {alert.product_id} / {alert.platform_id}"
            )
            continue

        email_sent = send_email(alert)

        save_alert_log(
            db,
            product_id=alert.product_id,
            platform_id=alert.platform_id,
            main_price=alert.main_price,
            third_price=alert.third_price,
            diff_pct=alert.diff_pct,
            severity=alert.severity,
            email_sent=email_sent,
            slack_sent=False,
        )

        if email_sent:
            sent_count += 1

    return sent_count