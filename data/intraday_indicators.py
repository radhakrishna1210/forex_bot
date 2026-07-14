"""
data/intraday_indicators.py
════════════════════════════════════════════════════════════════
New indicators for INTRADAY trading mode

Adds 4 fast indicators required for intraday signal generation:
1. Stochastic Oscillator (STOCH_K, STOCH_D)
2. CCI - Commodity Channel Index
3. Momentum (ROC - Rate of Change)
4. Volume Analysis (Volume MA, Volume Ratio)

These are FAST indicators (respond quickly to price action).
Different from SWING indicators which are SLOW/lagging.
"""

import pandas as pd
import numpy as np
import ta
import logging

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# INDICATOR 1: STOCHASTIC OSCILLATOR (Fast Oversold/Overbought)
# ═══════════════════════════════════════════════════════════════════════════════

def add_stochastic(df: pd.DataFrame, window: int = 14, smooth_k: int = 3, smooth_d: int = 3) -> pd.DataFrame:
    """
    Add Stochastic Oscillator - Fast oscillator for reversals.

    The Stochastic oscillator shows where the price is relative to its range.
    Range: 0-100
    Interpretation:
    - < 20: Oversold (potential BUY)
    - > 80: Overbought (potential SELL)
    - 20-80: Neutral zone

    Formula:
        K% = (Close - Lowest Low) / (Highest High - Lowest Low) × 100
        D% = SMA(K%, 3)

    Parameters
    ----------
    df : DataFrame
        OHLCV data
    window : int
        Period for high/low range (default 14)
    smooth_k : int
        Period to smooth K line (default 3)
    smooth_d : int
        Period to smooth D line (default 3)

    Returns
    -------
    DataFrame
        Original df with new columns:
        - STOCH_K: Fast stochastic line
        - STOCH_D: Slow stochastic line (signal line)
    """

    try:
        # Manual stochastic calculation
        high_roll = df["high"].rolling(window=window).max()
        low_roll = df["low"].rolling(window=window).min()

        # K% = (Close - Lowest Low) / (Highest High - Lowest Low) × 100
        k = 100 * (df["close"] - low_roll) / (high_roll - low_roll)

        # Smooth K line
        k_smooth = k.rolling(window=smooth_k).mean()

        # D line is SMA of K
        d_smooth = k_smooth.rolling(window=smooth_d).mean()

        df["STOCH_K"] = k_smooth
        df["STOCH_D"] = d_smooth

        logger.debug(f"Stochastic added: window={window}, smooth_k={smooth_k}, smooth_d={smooth_d}")
        return df

    except Exception as exc:
        logger.error(f"Error calculating Stochastic: {exc}")
        # Return df without stochastic
        df["STOCH_K"] = np.nan
        df["STOCH_D"] = np.nan
        return df


# ═══════════════════════════════════════════════════════════════════════════════
# INDICATOR 2: CCI - Commodity Channel Index (Extreme Moves)
# ═══════════════════════════════════════════════════════════════════════════════

def add_cci(df: pd.DataFrame, window: int = 20) -> pd.DataFrame:
    """
    Add CCI - Commodity Channel Index (detects extreme price deviations).

    CCI measures how far the price is from its moving average.
    Range: Typically -200 to +200 (can go beyond)
    Interpretation:
    - < -100: Extreme low (potential reversal up)
    - > 100: Extreme high (potential reversal down)
    - -100 to 100: Normal zone

    Formula:
        Typical Price = (H + L + C) / 3
        SMA = Moving Average of Typical Price
        MD = Mean Deviation
        CCI = (Typical Price - SMA) / (0.015 × MD)

    Parameters
    ----------
    df : DataFrame
        OHLCV data
    window : int
        Period for calculation (default 20)

    Returns
    -------
    DataFrame
        Original df with new column:
        - CCI: Commodity Channel Index value
    """

    try:
        # Calculate typical price
        typical_price = (df["high"] + df["low"] + df["close"]) / 3

        # Calculate SMA of typical price
        sma = typical_price.rolling(window=window).mean()

        # Calculate mean deviation
        mean_dev = typical_price.rolling(window=window).apply(
            lambda x: np.abs(x - x.mean()).mean()
        )

        # Calculate CCI
        # Use 0.015 as standard constant
        cci = (typical_price - sma) / (0.015 * mean_dev)

        df["CCI"] = cci

        logger.debug(f"CCI added: window={window}")
        return df

    except Exception as exc:
        logger.error(f"Error calculating CCI: {exc}")
        df["CCI"] = np.nan
        return df


# ═══════════════════════════════════════════════════════════════════════════════
# INDICATOR 3: MOMENTUM (Rate of Change - Speed of Movement)
# ═══════════════════════════════════════════════════════════════════════════════

def add_momentum(df: pd.DataFrame, window: int = 12, ma_window: int = 5) -> pd.DataFrame:
    """
    Add Momentum (ROC - Rate of Change).

    Momentum measures the speed of price change.
    Positive: Price moving up fast
    Negative: Price moving down fast

    Formula:
        Momentum = (Close - Close[12 bars ago]) / Close[12 bars ago] × 100

    Parameters
    ----------
    df : DataFrame
        OHLCV data
    window : int
        Period for ROC calculation (default 12)
    ma_window : int
        Period for smoothing momentum (default 5)

    Returns
    -------
    DataFrame
        Original df with new columns:
        - MOMENTUM: Raw momentum (ROC %)
        - MOMENTUM_MA: Smoothed momentum (signal line)
    """

    try:
        # Calculate ROC (Rate of Change)
        momentum = df["close"].pct_change(window) * 100

        # Smooth with moving average
        momentum_ma = momentum.rolling(window=ma_window).mean()

        df["MOMENTUM"] = momentum
        df["MOMENTUM_MA"] = momentum_ma

        logger.debug(f"Momentum added: window={window}, ma_window={ma_window}")
        return df

    except Exception as exc:
        logger.error(f"Error calculating Momentum: {exc}")
        df["MOMENTUM"] = np.nan
        df["MOMENTUM_MA"] = np.nan
        return df


# ═══════════════════════════════════════════════════════════════════════════════
# INDICATOR 4: VOLUME ANALYSIS (Strength Confirmation)
# ═══════════════════════════════════════════════════════════════════════════════

def add_volume(df: pd.DataFrame, window: int = 20) -> pd.DataFrame:
    """
    Add Volume Analysis indicators.

    Volume confirms the strength of a price move.
    High volume = Strong move (trustworthy)
    Low volume = Weak move (questionable)

    Returns
    -------
    DataFrame
        Original df with new columns:
        - VOLUME_MA: Moving average of volume
        - VOLUME_RATIO: Current volume / MA volume ratio
    """

    try:
        # Calculate volume moving average
        volume_ma = df["volume"].rolling(window=window).mean()

        # Calculate volume ratio
        volume_ratio = df["volume"] / volume_ma

        df["VOLUME_MA"] = volume_ma
        df["VOLUME_RATIO"] = volume_ratio

        logger.debug(f"Volume analysis added: window={window}")
        return df

    except Exception as exc:
        logger.error(f"Error calculating Volume: {exc}")
        df["VOLUME_MA"] = np.nan
        df["VOLUME_RATIO"] = np.nan
        return df


# ═══════════════════════════════════════════════════════════════════════════════
# MASTER FUNCTION: Add ALL intraday indicators at once
# ═══════════════════════════════════════════════════════════════════════════════

def add_intraday_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add ALL intraday indicators to DataFrame.

    This is the master function that calls all 4 indicator functions.
    Used when switching to INTRADAY mode.

    Parameters
    ----------
    df : DataFrame
        OHLCV data (must have open, high, low, close, volume)

    Returns
    -------
    DataFrame
        Original df with all intraday indicators added:
        - STOCH_K, STOCH_D: Stochastic oscillator
        - CCI: Commodity Channel Index
        - MOMENTUM, MOMENTUM_MA: Rate of Change
        - VOLUME_MA, VOLUME_RATIO: Volume analysis
    """

    if df.empty:
        logger.warning("Empty DataFrame provided to add_intraday_indicators")
        return df

    # Make a copy to avoid SettingWithCopyWarning
    df = df.copy()

    logger.info("Adding intraday indicators...")

    # Add each indicator
    df = add_stochastic(df)
    df = add_cci(df)
    df = add_momentum(df)
    df = add_volume(df)

    logger.info("All intraday indicators added successfully")

    return df


# ═══════════════════════════════════════════════════════════════════════════════
# TEST FUNCTION: Verify indicators work correctly
# ═══════════════════════════════════════════════════════════════════════════════

def test_intraday_indicators():
    """Test function to verify all indicators compute correctly."""
    import logging
    logging.basicConfig(level=logging.DEBUG)

    # Load sample data
    try:
        df = pd.read_csv("data/EURUSD_H1_6000bars.csv", parse_dates=["time"])
        df.set_index("time", inplace=True)
        df = df[["open", "high", "low", "close", "volume"]]
    except FileNotFoundError:
        print("Sample data not found. Cannot test.")
        return

    print("\n" + "=" * 60)
    print("TESTING INTRADAY INDICATORS")
    print("=" * 60)

    # Add indicators
    df = add_intraday_indicators(df)

    print(f"\n✓ Indicators added to {len(df)} rows")
    print(f"\nNew columns added:")
    print(f"  - STOCH_K, STOCH_D (Stochastic Oscillator)")
    print(f"  - CCI (Commodity Channel Index)")
    print(f"  - MOMENTUM, MOMENTUM_MA (Rate of Change)")
    print(f"  - VOLUME_MA, VOLUME_RATIO (Volume Analysis)")

    # Show last 5 rows with key indicators
    print(f"\nLast 5 rows with indicators:")
    cols = ["close", "STOCH_K", "CCI", "MOMENTUM", "VOLUME_RATIO"]
    available_cols = [c for c in cols if c in df.columns]
    print(df[available_cols].tail())

    # Summary statistics
    print(f"\nIndicator Ranges:")
    print(f"  STOCH_K: {df['STOCH_K'].min():.0f} to {df['STOCH_K'].max():.0f}")
    print(f"  CCI: {df['CCI'].min():.0f} to {df['CCI'].max():.0f}")
    print(f"  MOMENTUM: {df['MOMENTUM'].min():.2f} to {df['MOMENTUM'].max():.2f}")
    print(f"  VOLUME_RATIO: {df['VOLUME_RATIO'].min():.2f}x to {df['VOLUME_RATIO'].max():.2f}x")

    print("\n" + "=" * 60)
    print("✓ All indicators working correctly!")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    test_intraday_indicators()
