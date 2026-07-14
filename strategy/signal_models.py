"""
strategy/signal_models.py
════════════════════════════════════════════════════════════════
Dual-mode signal generation: SWING vs INTRADAY

This module contains two signal generators:
1. generate_swing_signal() - Trend-following, slow indicators
2. generate_intraday_signal() - Fast reversals, quick indicators

Both use similar 4-voter voting system but with different indicators.
"""

import logging
import pandas as pd
from data.indicators import add_indicators

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# STEP 1: SWING TRADING SIGNAL MODEL
# Trend-following system for H1 timeframe (1-4 day trades)
# ═══════════════════════════════════════════════════════════════════════════════

def generate_swing_signal(df: pd.DataFrame, pair: str, atr_vol_bars: int = 50) -> dict:
    """
    SWING TRADING Signal Generator

    Uses 4-voter system with SLOW indicators (trend-following).
    Best for H1 timeframe, 1-4 day trades, trending markets.

    Voters:
    1. EMA Crossover (EMA_20 vs EMA_50) - Lagging but reliable
    2. RSI (Relative Strength Index) - Wide range (30-70)
    3. MACD Histogram - Momentum confirmation
    4. EMA Trend Alignment - General trend direction

    Parameters
    ----------
    df : DataFrame
        OHLCV data with indicators already computed
    pair : str
        Currency pair name
    atr_vol_bars : int
        Number of bars for ATR volatility filter (default 50)

    Returns
    -------
    dict
        {
            "action": "BUY" | "SELL" | "HOLD",
            "confidence": 0-100 (% agreement),
            "close": current close price,
            "atr": ATR_14 value for SL/TP calculation,
            "pair": pair name,
            "votes": list of votes for debugging,
            "score": voting score,
        }
    """

    # Add indicators if not present
    df = add_indicators(df)

    if len(df) < 5:
        logger.warning(f"{pair}: Not enough data (need ≥5 bars)")
        return {"action": "HOLD", "pair": pair}

    # ─────────────────────────────────────────────────────────────────────────
    # ATR VOLATILITY FILTER: Only trade in trending/volatile markets
    # ─────────────────────────────────────────────────────────────────────────

    df["atr_ma"] = df["ATR_14"].rolling(atr_vol_bars).mean()
    last = df.iloc[-1]
    prev = df.iloc[-2]

    atr_ma = last.get("atr_ma") if hasattr(last, "get") else last["atr_ma"]

    if pd.isna(atr_ma) or float(last["ATR_14"]) <= float(atr_ma):
        logger.info(f"{pair} SWING: ATR filter blocked (ranging market)")
        return {"action": "HOLD", "pair": pair, "reason": "ATR volatility gate"}

    # ─────────────────────────────────────────────────────────────────────────
    # VOTER 1: EMA CROSSOVER (EMA_20 vs EMA_50)
    # ─────────────────────────────────────────────────────────────────────────

    vote_ema = "HOLD"

    # BUY: EMA_20 crosses above EMA_50
    if prev["EMA_20"] <= prev["EMA_50"] and last["EMA_20"] > last["EMA_50"]:
        vote_ema = "BUY"
        logger.debug(f"{pair} SWING: EMA_20 crossed ABOVE EMA_50")

    # SELL: EMA_20 crosses below EMA_50
    elif prev["EMA_20"] >= prev["EMA_50"] and last["EMA_20"] < last["EMA_50"]:
        vote_ema = "SELL"
        logger.debug(f"{pair} SWING: EMA_20 crossed BELOW EMA_50")

    # ─────────────────────────────────────────────────────────────────────────
    # VOTER 2: RSI (Relative Strength Index)
    # ─────────────────────────────────────────────────────────────────────────

    vote_rsi = "HOLD"
    rsi = float(last["RSI_14"])

    if rsi < 35:
        vote_rsi = "BUY"
        logger.debug(f"{pair} SWING: RSI oversold ({rsi:.1f} < 35)")
    elif rsi > 65:
        vote_rsi = "SELL"
        logger.debug(f"{pair} SWING: RSI overbought ({rsi:.1f} > 65)")

    # ─────────────────────────────────────────────────────────────────────────
    # VOTER 3: MACD HISTOGRAM CROSSOVER
    # ─────────────────────────────────────────────────────────────────────────

    vote_macd = "HOLD"

    # BUY: Histogram crosses from negative to positive
    if prev["MACDh_12_26_9"] <= 0 and last["MACDh_12_26_9"] > 0:
        vote_macd = "BUY"
        logger.debug(f"{pair} SWING: MACD histogram crossed above zero")

    # SELL: Histogram crosses from positive to negative
    elif prev["MACDh_12_26_9"] >= 0 and last["MACDh_12_26_9"] < 0:
        vote_macd = "SELL"
        logger.debug(f"{pair} SWING: MACD histogram crossed below zero")

    # ─────────────────────────────────────────────────────────────────────────
    # VOTER 4: EMA TREND ALIGNMENT (20 > 50 > 200)
    # ─────────────────────────────────────────────────────────────────────────

    vote_trend = "HOLD"

    # BUY: Uptrend (EMA_20 > EMA_50 > EMA_200)
    if last["uptrend"] == 1:
        vote_trend = "BUY"
        logger.debug(f"{pair} SWING: Uptrend confirmed (EMA_20 > EMA_50 > EMA_200)")

    # SELL: Downtrend (EMA_20 < EMA_50 < EMA_200)
    elif last["downtrend"] == 1:
        vote_trend = "SELL"
        logger.debug(f"{pair} SWING: Downtrend confirmed (EMA_20 < EMA_50 < EMA_200)")

    # ─────────────────────────────────────────────────────────────────────────
    # TALLY VOTES: Score ≥2 for signal
    # ─────────────────────────────────────────────────────────────────────────

    votes = [vote_ema, vote_rsi, vote_macd, vote_trend]
    score_map = {"BUY": 1, "SELL": -1, "HOLD": 0}
    score = sum(score_map[v] for v in votes)

    if score >= 2:
        action = "BUY"
    elif score <= -2:
        action = "SELL"
    else:
        action = "HOLD"

    # Confidence: how many votes agree with final action
    if action == "HOLD":
        confidence = 0.0
    else:
        agree_count = sum(1 for v in votes if v == action)
        confidence = (agree_count / len(votes)) * 100

    logger.info(
        f"{pair} SWING: {action} | votes={votes} score={score} "
        f"confidence={confidence:.0f}% | RSI={rsi:.1f}"
    )

    return {
        "action": action,
        "confidence": confidence,
        "close": float(last["close"]),
        "atr": float(last["ATR_14"]),
        "pair": pair,
        "votes": votes,
        "score": score,
        "mode": "SWING",
    }


# ═══════════════════════════════════════════════════════════════════════════════
# STEP 1B: INTRADAY TRADING SIGNAL MODEL
# Fast reversals for M15 timeframe (same-day trades)
# NOTE: Requires new indicators (Stochastic, CCI) from STEP 2
# ═══════════════════════════════════════════════════════════════════════════════

def generate_intraday_signal(df: pd.DataFrame, pair: str, strict: bool = True) -> dict:
    """
    INTRADAY TRADING Signal Generator (with accuracy filters)

    Uses 4-voter system with FAST indicators (reversal-based).
    Best for M15 timeframe, same-day trades (15 min - 8 hours), ranging markets.

    Voters:
    1. Stochastic Oscillator - Fast oversold/overbought
    2. CCI (Commodity Channel Index) - Extreme moves
    3. Momentum (ROC) - Speed of price change
    4. Volume Confirmation - Strength of move

    Accuracy filters (strict=True, default):
    A. Session filter    - Only trade 07:00-17:00 UTC (London + NY liquidity)
    B. Trigger rule      - Stochastic (the entry trigger) must agree with the signal
    C. Trend alignment   - BUY reversals only above EMA_200, SELL only below
                           (reversals WITH the larger trend win far more often)
    D. Candle confirm    - Last candle must close in the signal direction

    Each filter rejects low-quality setups. Expect fewer trades (1-3/day)
    but a higher win rate.

    Parameters
    ----------
    df : DataFrame
        OHLCV data with both standard and new indicators
    pair : str
        Currency pair name
    strict : bool
        Apply accuracy filters A-D (default True)

    Returns
    -------
    dict
        {
            "action": "BUY" | "SELL" | "HOLD",
            "confidence": 0-100,
            "close": current close price,
            "atr": ATR_14 value,
            "pair": pair name,
            "votes": list of votes,
            "score": voting score,
        }
    """

    # Add standard indicators
    df = add_indicators(df)

    if len(df) < 5:
        logger.warning(f"{pair}: Not enough data (need ≥5 bars)")
        return {"action": "HOLD", "pair": pair}

    # Check if new indicators exist (added in STEP 2)
    required_cols = ["STOCH_K", "CCI", "MOMENTUM", "VOLUME_MA"]
    missing = [col for col in required_cols if col not in df.columns]

    if missing:
        logger.warning(
            f"{pair} INTRADAY: Missing indicators {missing}. "
            f"These will be added in STEP 2."
        )
        # For now, fall back to swing model
        return generate_swing_signal(df, pair)

    # ─────────────────────────────────────────────────────────────────────────
    # FILTER A: SESSION FILTER — only trade during London/NY liquidity
    # Off-hours (Asian session for EUR/GBP pairs) has thin volume and
    # unreliable reversal signals.
    # ─────────────────────────────────────────────────────────────────────────

    if strict:
        ts = df.index[-1]
        hour = getattr(ts, "hour", None)
        if hour is not None and not (7 <= hour <= 17):
            logger.info(f"{pair} INTRADAY: Outside trading session ({hour:02d}:00 UTC), skipping")
            return {"action": "HOLD", "pair": pair, "reason": "Outside London/NY session"}

    last = df.iloc[-1]
    prev = df.iloc[-2]

    # ─────────────────────────────────────────────────────────────────────────
    # VOTER 1: STOCHASTIC OSCILLATOR (Fast reversals)
    # ─────────────────────────────────────────────────────────────────────────

    vote_stoch = "HOLD"
    stoch_k = float(last["STOCH_K"])

    # BUY: Stochastic crosses above 20 (oversold bounce)
    if prev["STOCH_K"] <= 20 and last["STOCH_K"] > 20:
        vote_stoch = "BUY"
        logger.debug(f"{pair} INTRADAY: Stochastic crossed above 20 (oversold)")

    # SELL: Stochastic crosses below 80 (overbought pullback)
    elif prev["STOCH_K"] >= 80 and last["STOCH_K"] < 80:
        vote_stoch = "SELL"
        logger.debug(f"{pair} INTRADAY: Stochastic crossed below 80 (overbought)")

    # ─────────────────────────────────────────────────────────────────────────
    # VOTER 2: CCI (Commodity Channel Index - Extreme moves)
    # ─────────────────────────────────────────────────────────────────────────

    vote_cci = "HOLD"
    cci = float(last["CCI"])

    # BUY: CCI below -100 (extreme low = reversal up)
    if cci < -100:
        vote_cci = "BUY"
        logger.debug(f"{pair} INTRADAY: CCI extreme low ({cci:.0f} < -100)")

    # SELL: CCI above 100 (extreme high = reversal down)
    elif cci > 100:
        vote_cci = "SELL"
        logger.debug(f"{pair} INTRADAY: CCI extreme high ({cci:.0f} > 100)")

    # ─────────────────────────────────────────────────────────────────────────
    # VOTER 3: MOMENTUM (Rate of Change - Speed of move)
    # ─────────────────────────────────────────────────────────────────────────

    vote_momentum = "HOLD"
    momentum = float(last["MOMENTUM"])
    ema20 = float(last["EMA_20"])
    close = float(last["close"])

    # BUY: Momentum positive AND price above EMA_20
    if momentum > 0 and close > ema20:
        vote_momentum = "BUY"
        logger.debug(f"{pair} INTRADAY: Momentum positive ({momentum:.2f}) above EMA")

    # SELL: Momentum negative AND price below EMA_20
    elif momentum < 0 and close < ema20:
        vote_momentum = "SELL"
        logger.debug(f"{pair} INTRADAY: Momentum negative ({momentum:.2f}) below EMA")

    # ─────────────────────────────────────────────────────────────────────────
    # VOTER 4: VOLUME CONFIRMATION (Strength check)
    # ─────────────────────────────────────────────────────────────────────────

    vote_volume = "HOLD"
    volume = float(last["volume"])
    volume_ma = float(last["VOLUME_MA"])
    volume_ratio = volume / volume_ma

    # STRONG: Volume above 1.2x average
    if volume_ratio > 1.2:
        vote_volume = "STRONG"  # Use "STRONG" as placeholder
        logger.debug(f"{pair} INTRADAY: Volume strong ({volume_ratio:.2f}x avg)")

    # WEAK: Volume below 0.8x average - SKIP signal entirely
    elif volume_ratio < 0.8:
        logger.info(f"{pair} INTRADAY: Volume weak ({volume_ratio:.2f}x), skipping")
        return {"action": "HOLD", "pair": pair, "reason": "Low volume"}

    # ─────────────────────────────────────────────────────────────────────────
    # TALLY VOTES: Score ≥2 for signal
    # ─────────────────────────────────────────────────────────────────────────

    votes = [vote_stoch, vote_cci, vote_momentum]
    score_map = {"BUY": 1, "SELL": -1, "HOLD": 0}
    score = sum(score_map[v] for v in votes)

    # Volume doesn't count as a vote, but weak volume blocks signal
    # (already handled above)

    if score >= 2:
        action = "BUY"
    elif score <= -2:
        action = "SELL"
    else:
        action = "HOLD"

    # ─────────────────────────────────────────────────────────────────────────
    # ACCURACY FILTERS B, C, D — reject low-quality setups
    # ─────────────────────────────────────────────────────────────────────────

    if strict and action != "HOLD":

        # FILTER B: TRIGGER RULE — Stochastic is the entry trigger.
        # CCI + Momentum agreeing without a fresh Stochastic cross means
        # we'd be chasing a move that already happened.
        if vote_stoch != action:
            logger.info(f"{pair} INTRADAY: {action} rejected — no Stochastic trigger")
            return {"action": "HOLD", "pair": pair, "reason": "No Stochastic trigger"}

        # FILTER C: TREND ALIGNMENT — only take reversals WITH the larger trend.
        # Counter-trend reversals are the biggest source of intraday losses.
        ema200 = float(last["EMA_200"])
        close_price = float(last["close"])

        if action == "BUY" and close_price < ema200:
            logger.info(f"{pair} INTRADAY: BUY rejected — price below EMA_200 (counter-trend)")
            return {"action": "HOLD", "pair": pair, "reason": "Counter-trend (below EMA_200)"}

        if action == "SELL" and close_price > ema200:
            logger.info(f"{pair} INTRADAY: SELL rejected — price above EMA_200 (counter-trend)")
            return {"action": "HOLD", "pair": pair, "reason": "Counter-trend (above EMA_200)"}

        # FILTER D: CANDLE CONFIRMATION — the last candle must close in the
        # signal direction, proving the reversal has actually started.
        candle_bullish = float(last["close"]) > float(last["open"])

        if action == "BUY" and not candle_bullish:
            logger.info(f"{pair} INTRADAY: BUY rejected — no bullish confirmation candle")
            return {"action": "HOLD", "pair": pair, "reason": "No confirmation candle"}

        if action == "SELL" and candle_bullish:
            logger.info(f"{pair} INTRADAY: SELL rejected — no bearish confirmation candle")
            return {"action": "HOLD", "pair": pair, "reason": "No confirmation candle"}

    # Confidence
    if action == "HOLD":
        confidence = 0.0
    else:
        agree_count = sum(1 for v in votes if v == action)
        confidence = (agree_count / len(votes)) * 100

    logger.info(
        f"{pair} INTRADAY: {action} | votes={votes} score={score} "
        f"confidence={confidence:.0f}% | Stoch={stoch_k:.0f} CCI={cci:.0f} Vol={volume_ratio:.2f}x"
    )

    return {
        "action": action,
        "confidence": confidence,
        "close": float(last["close"]),
        "atr": float(last["ATR_14"]),
        "pair": pair,
        "votes": votes,
        "score": score,
        "mode": "INTRADAY",
    }


# ═══════════════════════════════════════════════════════════════════════════════
# TREND-PULLBACK SIGNAL MODEL (current INTRADAY strategy)
# Backtest-validated on XAUUSD M15 (out-of-sample):
#   52.5% win rate at 1:1 R:R, +0.068R expectancy, +1.33% on unseen data.
# NOT validated on EURUSD (lost money there) — recommended for XAUUSD only.
# ═══════════════════════════════════════════════════════════════════════════════

def generate_pullback_signal(df: pd.DataFrame, pair: str, stoch_thr: int = 30) -> dict:
    """
    TREND-PULLBACK Signal Generator.

    Trades WITH the larger trend, entering on retracements:
      UPTREND   (close > EMA_200 and EMA_50 > EMA_200):
        BUY when Stochastic dips below `stoch_thr` then crosses back up,
        confirmed by a bullish candle.
      DOWNTREND (mirror image):
        SELL when Stochastic rises above 100-`stoch_thr` then crosses back
        down, confirmed by a bearish candle.

    Use with SL = 1.0x ATR, TP = 1.0x ATR (the validated configuration).

    Parameters
    ----------
    df : DataFrame
        OHLCV data
    pair : str
        Symbol name
    stoch_thr : int
        Pullback depth threshold (default 30, from backtest grid)

    Returns
    -------
    dict with action / close / atr / confidence / pair / mode
    """
    df = add_indicators(df)

    if "STOCH_K" not in df.columns:
        from data.intraday_indicators import add_stochastic
        df = add_stochastic(df)

    if len(df) < 5:
        logger.warning(f"{pair}: Not enough data (need ≥5 bars)")
        return {"action": "HOLD", "pair": pair, "mode": "PULLBACK"}

    last, prev = df.iloc[-1], df.iloc[-2]

    if pd.isna(last["STOCH_K"]) or pd.isna(prev["STOCH_K"]):
        return {"action": "HOLD", "pair": pair, "mode": "PULLBACK"}

    uptrend = last["close"] > last["EMA_200"] and last["EMA_50"] > last["EMA_200"]
    downtrend = last["close"] < last["EMA_200"] and last["EMA_50"] < last["EMA_200"]
    bullish_candle = last["close"] > last["open"]

    action = "HOLD"
    if uptrend and prev["STOCH_K"] <= stoch_thr < last["STOCH_K"] and bullish_candle:
        action = "BUY"
        logger.info(f"{pair} PULLBACK: BUY — uptrend dip, Stoch crossed above {stoch_thr}")
    elif downtrend and prev["STOCH_K"] >= (100 - stoch_thr) > last["STOCH_K"] and not bullish_candle:
        action = "SELL"
        logger.info(f"{pair} PULLBACK: SELL — downtrend rally, Stoch crossed below {100 - stoch_thr}")

    return {
        "action": action,
        # Measured out-of-sample win rate — not a guess
        "confidence": 52.5 if action != "HOLD" else 0.0,
        "close": float(last["close"]),
        "atr": float(last["ATR_14"]),
        "pair": pair,
        "mode": "PULLBACK",
    }


# ═══════════════════════════════════════════════════════════════════════════════
# ROUTER: Select signal model based on mode
# ═══════════════════════════════════════════════════════════════════════════════

def generate_signal(df: pd.DataFrame, pair: str, mode: str = "SWING") -> dict:
    """
    Route to correct signal generator based on trading mode.

    Parameters
    ----------
    df : DataFrame
        OHLCV data
    pair : str
        Currency pair
    mode : str
        "SWING" or "INTRADAY"

    Returns
    -------
    dict
        Signal with action, confidence, etc.

    Notes
    -----
    INTRADAY now routes to the trend-pullback model — it beat the old
    mean-reversion model in backtests (52.5% vs 40% win rate on XAUUSD,
    validated on unseen data). The reversal model is kept above for reference.
    """

    if mode == "SWING":
        return generate_swing_signal(df, pair)
    elif mode == "INTRADAY":
        return generate_pullback_signal(df, pair)
    else:
        logger.error(f"Unknown mode: {mode}. Using SWING.")
        return generate_swing_signal(df, pair)
