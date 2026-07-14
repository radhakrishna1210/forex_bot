"""
strategy/trade_memory.py
════════════════════════════════════════════════════════════════
Trade experience database — the bot's memory of every trade it takes.

Each trade is stored with:
  - the full market context at entry (features: hour, volatility,
    trend strength, indicator readings, ...)
  - the outcome once the trade closes (win/loss, P&L)

The LearningFilter (strategy/learning_filter.py) trains on this
history to predict which future setups are likely to lose, and
blocks them.

Storage:
  data/trade_memory.csv    - closed trades (features + outcome)
  data/pending_trades.json - open trades awaiting an outcome
"""

import csv
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

MEMORY_FILE = Path("data/trade_memory.csv")
PENDING_FILE = Path("data/pending_trades.json")

# Feature columns every trade must carry (order matters for the model)
FEATURE_COLUMNS = [
    "hour",            # hour of day (UTC)
    "day_of_week",     # 0=Mon .. 6=Sun
    "is_buy",          # 1=BUY, 0=SELL
    "stoch_k",         # Stochastic K at entry
    "rsi",             # RSI_14 at entry
    "atr_regime",      # ATR / 50-bar ATR mean (volatility regime)
    "trend_strength",  # (close - EMA_200) / ATR  (signed, in ATRs)
    "ema_separation",  # (EMA_50 - EMA_200) / ATR (trend maturity)
    "candle_body",     # |close-open| / ATR (conviction of entry candle)
    "momentum",        # 12-bar ROC %
]

ALL_COLUMNS = ["trade_id", "time", "pair", "mode"] + FEATURE_COLUMNS + ["pnl", "win"]


class TradeMemory:
    """Records trades with context, joins outcomes when they close."""

    def __init__(self):
        MEMORY_FILE.parent.mkdir(exist_ok=True)
        self._pending = self._load_pending()

    # ── Recording ────────────────────────────────────────────────────────────

    def record_entry(self, trade_id, pair: str, mode: str, time_str: str, features: dict):
        """Store an opened trade, waiting for its outcome."""
        self._pending[str(trade_id)] = {
            "trade_id": str(trade_id),
            "time": time_str,
            "pair": pair,
            "mode": mode,
            **{k: float(features.get(k, 0.0)) for k in FEATURE_COLUMNS},
        }
        self._save_pending()
        logger.info(f"TradeMemory: entry recorded for #{trade_id} ({pair})")

    def record_outcome(self, trade_id, pnl: float):
        """Join the outcome to a pending trade and persist it to history."""
        entry = self._pending.pop(str(trade_id), None)
        if entry is None:
            logger.warning(f"TradeMemory: no pending entry for #{trade_id}, outcome dropped")
            return

        entry["pnl"] = round(float(pnl), 4)
        entry["win"] = 1 if pnl > 0 else 0

        write_header = not MEMORY_FILE.exists()
        with open(MEMORY_FILE, "a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=ALL_COLUMNS)
            if write_header:
                writer.writeheader()
            writer.writerow(entry)

        self._save_pending()
        logger.info(f"TradeMemory: outcome recorded for #{trade_id} "
                    f"({'WIN' if entry['win'] else 'LOSS'}, pnl={pnl:.2f})")

    # ── Reading ──────────────────────────────────────────────────────────────

    def load_history(self):
        """Return closed-trade history as a DataFrame (or None if empty)."""
        import pandas as pd
        if not MEMORY_FILE.exists():
            return None
        df = pd.read_csv(MEMORY_FILE)
        return df if len(df) > 0 else None

    def n_trades(self) -> int:
        hist = self.load_history()
        return 0 if hist is None else len(hist)

    # ── Pending persistence ──────────────────────────────────────────────────

    def _load_pending(self) -> dict:
        try:
            if PENDING_FILE.exists():
                with open(PENDING_FILE) as f:
                    return json.load(f)
        except Exception as exc:
            logger.warning(f"TradeMemory: could not load pending trades: {exc}")
        return {}

    def _save_pending(self):
        try:
            with open(PENDING_FILE, "w") as f:
                json.dump(self._pending, f, indent=2)
        except Exception as exc:
            logger.error(f"TradeMemory: could not save pending trades: {exc}")
