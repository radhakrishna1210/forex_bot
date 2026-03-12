"""
strategy/ema_crossover.py - Simple EMA crossover strategy.

Signal logic:
  BUY  when the fast EMA crosses above the slow EMA (golden cross)
  SELL when the fast EMA crosses below the slow EMA (death cross)
"""

import logging
from typing import Optional
import pandas as pd
from .base_strategy import BaseStrategy

logger = logging.getLogger(__name__)


class EMACrossoverStrategy(BaseStrategy):
    def __init__(self, config, fast: int = 9, slow: int = 21):
        super().__init__(config)
        self.fast = fast
        self.slow = slow

    def generate_signal(self, df: pd.DataFrame) -> Optional[dict]:
        if len(df) < self.slow + 1:
            return None

        ema_fast = self.ema(df["close"], self.fast)
        ema_slow = self.ema(df["close"], self.slow)
        atr_val  = self.atr(df).iloc[-1]

        prev_diff = ema_fast.iloc[-2] - ema_slow.iloc[-2]
        curr_diff = ema_fast.iloc[-1] - ema_slow.iloc[-1]

        close = df["close"].iloc[-1]

        if prev_diff < 0 and curr_diff > 0:
            return {
                "action"      : "BUY",
                "stop_loss"   : round(close - 1.5 * atr_val, 5),
                "take_profit" : round(close + 3.0 * atr_val, 5),
                "reason"      : f"EMA({self.fast}) crossed above EMA({self.slow})",
            }

        if prev_diff > 0 and curr_diff < 0:
            return {
                "action"      : "SELL",
                "stop_loss"   : round(close + 1.5 * atr_val, 5),
                "take_profit" : round(close - 3.0 * atr_val, 5),
                "reason"      : f"EMA({self.fast}) crossed below EMA({self.slow})",
            }

        return {"action": "HOLD"}
