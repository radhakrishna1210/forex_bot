"""
alerts/telegram_bot.py
───────────────────────
Sends trade alerts and status updates via the Telegram Bot API.

Core API
--------
    send_message(text)
    trade_opened_alert(signal, pair, entry, sl, tp, confidence)
    trade_closed_alert(signal, profit, pips)
    daily_summary_alert(trades, win_rate, net_profit, balance)
    error_alert(error_message)
"""

import logging
from datetime import datetime, timezone
from typing import Optional

import requests

logger = logging.getLogger(__name__)

API_URL = "https://api.telegram.org/bot{token}/sendMessage"


class TelegramBot:

    def __init__(self, token: str, chat_id: str):
        self.token   = token
        self.chat_id = chat_id
        self._session = requests.Session()

    # ── helpers ───────────────────────────────────────────────────────────────

    def _is_configured(self) -> bool:
        return bool(self.token and self.chat_id)

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    # ── 1. send_message ──────────────────────────────────────────────────────

    def send_message(self, text: str, parse_mode: str = "Markdown") -> bool:
        """Send any text to the configured Telegram chat."""
        if not self._is_configured():
            logger.debug("Telegram not configured — skipping.")
            return False

        url     = API_URL.format(token=self.token)
        payload = {
            "chat_id"   : self.chat_id,
            "text"      : text,
            "parse_mode": parse_mode,
        }
        try:
            resp = self._session.post(url, json=payload, timeout=10)
            resp.raise_for_status()
            logger.debug("Telegram message sent.")
            return True
        except requests.ConnectionError:
            logger.error("Telegram send failed: no internet connection.")
            return False
        except requests.Timeout:
            logger.error("Telegram send failed: request timed out.")
            return False
        except requests.HTTPError as exc:
            logger.error(f"Telegram send failed: HTTP {exc.response.status_code}")
            return False
        except Exception as exc:
            logger.error(f"Telegram send failed: {exc}")
            return False

    # ── 2. trade_opened_alert ────────────────────────────────────────────────

    def trade_opened_alert(
        self,
        signal    : str,
        pair      : str,
        entry     : float,
        sl        : float,
        tp        : float,
        confidence: float,
    ) -> bool:
        """
        Formatted alert when a new trade is opened.

        Parameters
        ----------
        signal     : "BUY" or "SELL"
        pair       : symbol, e.g. "EURUSD"
        entry      : entry price
        sl         : stop-loss price
        tp         : take-profit price
        confidence : ML confidence 0-100
        """
        emoji = "\U0001f4c8" if signal == "BUY" else "\U0001f4c9"  # chart up/down
        risk_pips  = abs(entry - sl)
        reward_pips = abs(tp - entry)
        rr = reward_pips / risk_pips if risk_pips > 0 else 0

        msg = (
            f"{emoji} *Trade Opened*\n"
            f"{'=' * 24}\n"
            f"\U0001f4b1 *Pair:* `{pair}`\n"
            f"\U0001f4cc *Signal:* `{signal}`\n"
            f"\U0001f3af *Entry:* `{entry}`\n"
            f"\U0001f6d1 *Stop Loss:* `{sl}`\n"
            f"\u2705 *Take Profit:* `{tp}`\n"
            f"\U0001f916 *Confidence:* `{confidence:.1f}%`\n"
            f"\u2696\ufe0f *R:R:* `1:{rr:.1f}`\n"
            f"\U0001f552 `{self._now()}`"
        )
        return self.send_message(msg)

    # ── 3. trade_closed_alert ────────────────────────────────────────────────

    def trade_closed_alert(
        self,
        signal: str,
        profit: float,
        pips  : float,
    ) -> bool:
        """
        Alert when a trade is closed.

        Parameters
        ----------
        signal : "BUY" or "SELL" (the direction of the closed trade)
        profit : realised P&L in account currency (e.g. USD)
        pips   : realised P&L in pips
        """
        win  = profit >= 0
        emoji = "\u2705" if win else "\u274c"
        sign  = "+" if win else ""
        label = "WIN" if win else "LOSS"

        msg = (
            f"{emoji} *Trade Closed - {label}*\n"
            f"{'=' * 24}\n"
            f"\U0001f4cc *Signal:* `{signal}`\n"
            f"\U0001f4b0 *Profit:* `{sign}${profit:.2f}`\n"
            f"\U0001f4ca *Pips:* `{sign}{pips:.1f}`\n"
            f"\U0001f552 `{self._now()}`"
        )
        return self.send_message(msg)

    # ── 4. daily_summary_alert ───────────────────────────────────────────────

    def daily_summary_alert(
        self,
        trades    : int,
        win_rate  : float,
        net_profit: float,
        balance   : float,
    ) -> bool:
        """
        End-of-day performance summary.

        Parameters
        ----------
        trades     : total number of closed trades today
        win_rate   : win rate as a percentage 0-100
        net_profit : total P&L in account currency
        balance    : current account balance after the day
        """
        emoji = "\U0001f4c8" if net_profit >= 0 else "\U0001f4c9"
        sign  = "+" if net_profit >= 0 else ""

        msg = (
            f"{emoji} *Daily Summary*\n"
            f"{'=' * 24}\n"
            f"\U0001f4ca *Trades:* `{trades}`\n"
            f"\U0001f3af *Win Rate:* `{win_rate:.1f}%`\n"
            f"\U0001f4b0 *Net P&L:* `{sign}${net_profit:.2f}`\n"
            f"\U0001f4b5 *Balance:* `${balance:,.2f}`\n"
            f"\U0001f552 `{self._now()}`"
        )
        return self.send_message(msg)

    # ── 5. error_alert ───────────────────────────────────────────────────────

    def error_alert(self, error_message: str) -> bool:
        """Send an error / crash notification."""
        safe = str(error_message).replace("`", "'")[:400]
        msg = (
            f"\U0001f534 *Bot Error*\n"
            f"{'=' * 24}\n"
            f"```\n{safe}\n```\n"
            f"\U0001f552 `{self._now()}`"
        )
        return self.send_message(msg)

    # ── backward-compatible aliases ──────────────────────────────────────────
    # main.py calls these; keep them working.

    def send(self, text: str, parse_mode: str = "Markdown") -> bool:
        """Alias for send_message."""
        return self.send_message(text, parse_mode)

    def trade_opened(
        self,
        symbol: str,
        action: str,
        volume: float,
        entry: float,
        sl: float,
        tp: float,
        ml_prob: Optional[float] = None,
    ) -> bool:
        """Alias that maps the old signature to trade_opened_alert."""
        confidence = (ml_prob or 0.5) * 100
        return self.trade_opened_alert(action, symbol, entry, sl, tp, confidence)

    def trade_closed(
        self,
        symbol: str,
        action: str,
        pnl: float,
        close_price: float,
    ) -> bool:
        """Alias that maps the old signature to trade_closed_alert."""
        return self.trade_closed_alert(action, pnl, pnl)

    def bot_started(self, pairs: list[str], timeframe: str) -> bool:
        msg = (
            f"\U0001f680 *Forex Bot Started*\n"
            f"{'=' * 24}\n"
            f"\U0001f4ca *Pairs:* `{', '.join(pairs)}`\n"
            f"\u23f1 *Timeframe:* `{timeframe}`\n"
            f"\U0001f552 `{self._now()}`"
        )
        return self.send_message(msg)

    def bot_stopped(self, reason: str = "User request") -> bool:
        msg = (
            f"\u26d4 *Bot Stopped*\n"
            f"Reason: `{reason}`\n"
            f"\U0001f552 `{self._now()}`"
        )
        return self.send_message(msg)

    def daily_summary(self, summary: dict) -> bool:
        """Alias that maps the old dict-based signature."""
        total   = summary.get("closed", 0)
        pnl     = summary.get("total_pnl", 0)
        wr      = (summary.get("wins", 0) / max(total, 1)) * 100 if total else 0
        balance = summary.get("balance", 0)
        return self.daily_summary_alert(total, wr, pnl, balance)
