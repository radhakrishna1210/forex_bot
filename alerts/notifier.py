"""
alerts/notifier.py - Sends trade alerts via Telegram and/or Email.
"""

import logging
import smtplib
from email.mime.text import MIMEText
import requests

logger = logging.getLogger(__name__)


class Notifier:
    def __init__(self, config):
        self.config = config

    # ── Public API ────────────────────────────────────────────────────────────
    def send_alert(self, message: str):
        """Dispatch the alert over all configured channels."""
        if self.config.TELEGRAM_BOT_TOKEN and self.config.TELEGRAM_CHAT_ID:
            self._send_telegram(message)
        if self.config.EMAIL_SENDER and self.config.EMAIL_RECIPIENT:
            self._send_email("Forex Bot Alert", message)

    def notify_trade_opened(self, pair: str, action: str, entry: float, sl: float, tp: float):
        msg = (
            f"📈 *Trade Opened*\n"
            f"Pair   : {pair}\n"
            f"Action : {action}\n"
            f"Entry  : {entry}\n"
            f"SL     : {sl}\n"
            f"TP     : {tp}"
        )
        self.send_alert(msg)

    def notify_trade_closed(self, pair: str, pnl: float):
        emoji = "✅" if pnl >= 0 else "❌"
        msg   = f"{emoji} *Trade Closed* — {pair}\nP&L: {pnl:+.2f} pips"
        self.send_alert(msg)

    # ── Channels ──────────────────────────────────────────────────────────────
    def _send_telegram(self, text: str):
        url     = f"https://api.telegram.org/bot{self.config.TELEGRAM_BOT_TOKEN}/sendMessage"
        payload = {
            "chat_id"    : self.config.TELEGRAM_CHAT_ID,
            "text"       : text,
            "parse_mode" : "Markdown",
        }
        try:
            resp = requests.post(url, json=payload, timeout=10)
            resp.raise_for_status()
            logger.info("Telegram alert sent.")
        except Exception as exc:
            logger.error(f"Telegram alert failed: {exc}")

    def _send_email(self, subject: str, body: str):
        msg            = MIMEText(body)
        msg["Subject"] = subject
        msg["From"]    = self.config.EMAIL_SENDER
        msg["To"]      = self.config.EMAIL_RECIPIENT
        try:
            with smtplib.SMTP(self.config.SMTP_HOST, self.config.SMTP_PORT) as server:
                server.starttls()
                server.login(self.config.EMAIL_SENDER, self.config.EMAIL_PASSWORD)
                server.sendmail(self.config.EMAIL_SENDER, self.config.EMAIL_RECIPIENT, msg.as_string())
            logger.info("Email alert sent.")
        except Exception as exc:
            logger.error(f"Email alert failed: {exc}")
