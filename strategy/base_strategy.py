"""
strategy/base_strategy.py - Abstract base class for all trading strategies.
Subclass this and implement `generate_signal` to create your own strategy.
"""

import logging
from abc import ABC, abstractmethod
from typing import Optional
import pandas as pd

logger = logging.getLogger(__name__)


class BaseStrategy(ABC):
    """All concrete strategies must inherit from this class."""

    def __init__(self, config):
        self.config = config

    @abstractmethod
    def generate_signal(self, df: pd.DataFrame) -> Optional[dict]:
        """
        Analyse the OHLCV DataFrame and return a signal dict, e.g.:
            {
                "action"      : "BUY",   # "BUY" | "SELL" | "HOLD"
                "pair"        : "EUR_USD",
                "stop_loss"   : 1.0800,
                "take_profit" : 1.0900,
                "reason"      : "EMA crossover",
            }
        Return None or a dict with action="HOLD" to skip this bar.
        """
        ...

    # ── Shared indicator helpers ──────────────────────────────────────────────
    @staticmethod
    def ema(series: pd.Series, period: int) -> pd.Series:
        return series.ewm(span=period, adjust=False).mean()

    @staticmethod
    def sma(series: pd.Series, period: int) -> pd.Series:
        return series.rolling(window=period).mean()

    @staticmethod
    def rsi(series: pd.Series, period: int = 14) -> pd.Series:
        delta  = series.diff()
        gain   = delta.clip(lower=0).rolling(period).mean()
        loss   = (-delta.clip(upper=0)).rolling(period).mean()
        rs     = gain / loss.replace(0, float("inf"))
        return 100 - (100 / (1 + rs))

    @staticmethod
    def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
        hl  = df["high"] - df["low"]
        hpc = (df["high"] - df["close"].shift()).abs()
        lpc = (df["low"]  - df["close"].shift()).abs()
        tr  = pd.concat([hl, hpc, lpc], axis=1).max(axis=1)
        return tr.rolling(period).mean()
