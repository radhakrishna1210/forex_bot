"""
strategy/signal_engine.py
──────────────────────────
Combines TA rule signals with ML model predictions into a single consolidated
trading decision.

Signal flow
-----------
1. Compute TA-based signals  (trend, momentum, volatility filters)
2. Get ML ensemble probability from predict.predict_latest()
3. Score and vote → final action: "BUY" | "SELL" | "HOLD"
"""

import logging
from typing import Literal

import pandas as pd

from data.indicators import add_indicators

logger = logging.getLogger(__name__)

# ML modules are optional — fall back to HOLD if not available
try:
    from data.preprocess import engineer_features, load_scaler, scale
    from models.predict import predict_latest
    ML_AVAILABLE = True
except ImportError:
    ML_AVAILABLE = False
    logger.warning("ML modules not found — signal_engine will use TA-only mode.")


# ── TA signal generators ──────────────────────────────────────────────────────

def _ema_trend_signal(df: pd.DataFrame) -> Literal["BUY", "SELL", "HOLD"]:
    """Golden/death cross on EMA_20 vs EMA_50."""
    fast = df["EMA_20"].iloc[-1]
    slow = df["EMA_50"].iloc[-1]
    prev_fast = df["EMA_20"].iloc[-2]
    prev_slow = df["EMA_50"].iloc[-2]

    if prev_fast < prev_slow and fast > slow:
        return "BUY"
    if prev_fast > prev_slow and fast < slow:
        return "SELL"
    return "HOLD"


def _rsi_signal(
    df: pd.DataFrame,
    oversold: float  = 35.0,
    overbought: float = 65.0,
) -> Literal["BUY", "SELL", "HOLD"]:
    rsi = df["RSI_14"].iloc[-1]
    if rsi < oversold:
        return "BUY"
    if rsi > overbought:
        return "SELL"
    return "HOLD"


def _macd_signal(df: pd.DataFrame) -> Literal["BUY", "SELL", "HOLD"]:
    hist_now  = df["MACDh_12_26_9"].iloc[-1]
    hist_prev = df["MACDh_12_26_9"].iloc[-2]
    if hist_prev < 0 and hist_now > 0:
        return "BUY"
    if hist_prev > 0 and hist_now < 0:
        return "SELL"
    return "HOLD"


def _bb_signal(df: pd.DataFrame) -> Literal["BUY", "SELL", "HOLD"]:
    """Price outside Bollinger Bands → mean-reversion signal."""
    close = df["close"].iloc[-1]
    upper = df["BBU_20_2.0"].iloc[-1]
    lower = df["BBL_20_2.0"].iloc[-1]
    if close < lower:
        return "BUY"
    if close > upper:
        return "SELL"
    return "HOLD"


# ── Scoring / voting ──────────────────────────────────────────────────────────

_SIGNAL_SCORE = {"BUY": 1, "HOLD": 0, "SELL": -1}


def _vote(ta_signals: list[str], ml_signal: str, ml_weight: int = 2) -> str:
    """
    Simple weighted vote.
    Each TA signal = weight 1, ML signal = weight `ml_weight`.
    """
    score = sum(_SIGNAL_SCORE[s] for s in ta_signals)
    score += _SIGNAL_SCORE[ml_signal] * ml_weight
    max_score = len(ta_signals) + ml_weight

    if score >= max_score * 0.5:
        return "BUY"
    if score <= -max_score * 0.5:
        return "SELL"
    return "HOLD"


# ── Public API ────────────────────────────────────────────────────────────────

def generate_signal(
    raw_df: pd.DataFrame,
    window: int           = 60,
    buy_threshold: float  = 0.60,
    sell_threshold: float = 0.40,
    ml_weight: int        = 2,
) -> dict:
    """
    Master signal generator.

    Parameters
    ----------
    raw_df         : raw OHLCV DataFrame (unscaled, no indicators)
    window         : LSTM lookback window
    buy_threshold  : ML prob threshold for BUY
    sell_threshold : ML prob threshold for SELL
    ml_weight      : voting weight of the ML signal vs each TA signal

    Returns
    -------
    {
        "action"       : "BUY" | "SELL" | "HOLD",
        "ml_prob"      : float,
        "ta_signals"   : {"ema": ..., "rsi": ..., "macd": ..., "bb": ...},
        "final_score"  : int,
        "close"        : float,
    }
    """
    # Add indicators in-place
    df = add_indicators(raw_df).dropna()
    if len(df) < window + 10:
        logger.warning("Not enough bars for signal generation.")
        return {"action": "HOLD"}

    # TA signals
    ta = {
        "ema" : _ema_trend_signal(df),
        "rsi" : _rsi_signal(df),
        "macd": _macd_signal(df),
        "bb"  : _bb_signal(df),
    }
    logger.debug(f"TA signals: {ta}")

    # ML signal (optional)
    ml_signal, ml_prob = "HOLD", 0.5
    if ML_AVAILABLE:
        try:
            scaler    = load_scaler()
            df_feat   = engineer_features(raw_df)
            df_scaled = scale(df_feat, scaler)
            ml_result = predict_latest(df_scaled, window, buy_threshold, sell_threshold)
            ml_signal = ml_result["signal"]
            ml_prob   = ml_result["ensemble_prob"]
        except Exception as exc:
            logger.warning(f"ML prediction failed ({exc}), defaulting to HOLD.")

    # Vote
    action = _vote(list(ta.values()), ml_signal, ml_weight)
    logger.info(
        f"Signal → {action} | TA: {list(ta.values())} | ML: {ml_signal} ({ml_prob:.3f})"
    )

    return {
        "action"     : action,
        "ml_prob"    : ml_prob,
        "ta_signals" : ta,
        "close"      : float(df["close"].iloc[-1]),
    }
