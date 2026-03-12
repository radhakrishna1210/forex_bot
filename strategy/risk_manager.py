"""
strategy/risk_manager.py
─────────────────────────
Handles all position-sizing, guard-rail, and risk-limit logic.
Called by main.py before every order is passed to the broker.

Tracks open trades, daily P&L, and win/loss streaks internally.
"""

import logging
from dataclasses import dataclass
from datetime import date

logger = logging.getLogger(__name__)


@dataclass
class TradeProposal:
    pair        : str
    action      : str           # "BUY" | "SELL"
    entry_price : float
    stop_loss   : float
    take_profit : float
    lot_size    : float = 0.0   # filled by RiskManager


class RiskManager:
    MAX_OPEN_TRADES    = 3
    MAX_DAILY_LOSS_PCT = 5.0
    MAX_LOSS_STREAK    = 4
    RISK_PER_TRADE_PCT = 1.0
    ATR_SL_MULTIPLIER  = 1.5
    ATR_TP_MULTIPLIER  = 2.5

    def __init__(self, config=None):
        self.config = config
        self._open_trades: list[dict] = []
        self._daily_pnl: float = 0.0
        self._daily_date: date = date.today()
        self._loss_streak: int = 0
        self._win_streak: int = 0

    # ── Public interface ──────────────────────────────────────────────────────

    def evaluate(self, proposal: TradeProposal, balance: float, open_trades: list = None) -> bool:
        """
        Validate a trade proposal against all risk rules.
        Fills proposal.lot_size if approved.

        Parameters
        ----------
        proposal    : the trade to evaluate
        balance     : current account balance
        open_trades : ignored (kept for backward compatibility);
                      internal tracking via record_open/record_close is used instead.

        Returns True if the trade is allowed, False if rejected.
        """
        self._roll_daily()

        if not self._check_max_trades():
            return False
        if not self._check_daily_loss(balance):
            return False
        if not self._check_loss_streak():
            return False

        proposal.lot_size = self.calc_position_size(balance, proposal.stop_loss, proposal.entry_price)
        if proposal.lot_size <= 0:
            logger.warning(f"Lot size ≤ 0 for {proposal.pair} — skipping.")
            return False

        logger.info(
            f"Trade approved — {proposal.pair} {proposal.action} | "
            f"Lots: {proposal.lot_size:.2f} | SL: {proposal.stop_loss} | TP: {proposal.take_profit}"
        )
        return True

    def record_open(self, pair: str, action: str, lot_size: float,
                    entry_price: float, sl: float, tp: float):
        """Track an opened trade internally."""
        self._open_trades.append({
            "pair": pair, "action": action, "lot_size": lot_size,
            "entry_price": entry_price, "sl": sl, "tp": tp,
        })
        logger.info(f"Tracking open: {action} {lot_size} {pair} @ {entry_price}")

    def record_close(self, pair: str, pnl: float):
        """
        Update daily P&L and win/loss streak after a trade closes.

        Call this every time a position is closed so the risk manager
        can enforce daily-loss and streak limits on subsequent trades.
        """
        self._roll_daily()
        self._daily_pnl += pnl

        # Remove first matching open trade
        for i, t in enumerate(self._open_trades):
            if t["pair"] == pair:
                self._open_trades.pop(i)
                break

        if pnl >= 0:
            self._loss_streak = 0
            self._win_streak += 1
            logger.info(f"Win on {pair} (+{pnl:.2f}) | streak W{self._win_streak}")
        else:
            self._win_streak = 0
            self._loss_streak += 1
            logger.info(f"Loss on {pair} ({pnl:.2f}) | streak L{self._loss_streak}")

    # ── Checks ────────────────────────────────────────────────────────────────

    def _roll_daily(self):
        """Reset daily counters when the date rolls over."""
        today = date.today()
        if today != self._daily_date:
            self._daily_pnl = 0.0
            self._daily_date = today
            logger.info("Daily P&L counter reset.")

    def _check_max_trades(self) -> bool:
        if len(self._open_trades) >= self.MAX_OPEN_TRADES:
            logger.warning(f"Max open trades ({self.MAX_OPEN_TRADES}) reached — rejecting.")
            return False
        return True

    def _check_daily_loss(self, balance: float) -> bool:
        if balance <= 0:
            return False
        if self._daily_pnl >= 0:
            return True
        loss_pct = abs(self._daily_pnl) / balance * 100
        if loss_pct >= self.MAX_DAILY_LOSS_PCT:
            logger.warning(
                f"Daily loss {loss_pct:.1f}% >= limit {self.MAX_DAILY_LOSS_PCT}% — rejecting."
            )
            return False
        return True

    def _check_loss_streak(self) -> bool:
        if self._loss_streak >= self.MAX_LOSS_STREAK:
            logger.warning(
                f"Loss streak {self._loss_streak} >= limit {self.MAX_LOSS_STREAK} — rejecting."
            )
            return False
        return True

    # ── Position sizing ───────────────────────────────────────────────────────

    def calc_position_size(self, balance: float, stop_loss: float, entry_price: float) -> float:
        """
        1 % risk-rule position sizing.

            Risk Amount   = Balance × 1%
            SL Distance   = |entry − stop_loss|   (= ATR × 1.5 when using calc_sl_tp)
            Position Size = Risk Amount ÷ SL Distance

        Result is clamped to [0.01, 10.0] lots.
        """
        risk_amount = balance * (self.RISK_PER_TRADE_PCT / 100)
        sl_distance = abs(entry_price - stop_loss)
        if sl_distance == 0:
            return 0.0
        raw_lots = risk_amount / sl_distance
        lots = round(max(0.01, min(raw_lots, 10.0)), 2)
        logger.debug(
            f"Sizing: balance={balance:.2f} risk={risk_amount:.2f} "
            f"SL_dist={sl_distance:.5f} lots={lots}"
        )
        return lots

    # ── ATR-based SL / TP ─────────────────────────────────────────────────────

    @staticmethod
    def calc_sl_tp(
        action: str,
        entry: float,
        atr: float,
        sl_multiplier: float = 1.5,
        tp_multiplier: float = 3.0,
    ) -> tuple[float, float]:
        """
        Derive stop-loss and take-profit from ATR.

        BUY  → SL = entry − (ATR × 1.5)   TP = entry + (ATR × 2.5)
        SELL → SL = entry + (ATR × 1.5)   TP = entry − (ATR × 2.5)
        """
        if action == "BUY":
            sl = round(entry - sl_multiplier * atr, 5)
            tp = round(entry + tp_multiplier * atr, 5)
        else:
            sl = round(entry + sl_multiplier * atr, 5)
            tp = round(entry - tp_multiplier * atr, 5)
        return sl, tp

    # ── State accessors ──────────────────────────────────────────────────────

    @property
    def open_trade_count(self) -> int:
        return len(self._open_trades)

    @property
    def daily_pnl(self) -> float:
        self._roll_daily()
        return self._daily_pnl

    @property
    def loss_streak(self) -> int:
        return self._loss_streak

    @property
    def win_streak(self) -> int:
        return self._win_streak
