"""
data/indicators.py
──────────────────
Technical analysis indicator library using the 'ta' package.
Takes a DataFrame with open, high, low, close, volume columns
and adds EMA, RSI, MACD, ATR, Bollinger Bands, and custom trend/crossover signals.
"""

import pandas as pd
import ta

def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    Computes TA indicators using the 'ta' library and adds them as columns.
    Drops rows with NaN values at the end.
    
    Required columns in df: 'open', 'high', 'low', 'close', 'volume'
    """
    if df.empty:
        return df
        
    # Operate on a copy to avoid SettingWithCopyWarning
    df = df.copy()
    
    # ── 1. EMAs ─────────────────────────────────────────────────────────────
    df["EMA_20"] = ta.trend.ema_indicator(close=df["close"], window=20)
    df["EMA_50"] = ta.trend.ema_indicator(close=df["close"], window=50)
    df["EMA_200"] = ta.trend.ema_indicator(close=df["close"], window=200)
    
    # Custom trend columns
    # uptrend = 1 when EMA20 > EMA50 > EMA200
    df["uptrend"] = (
        (df["EMA_20"] > df["EMA_50"]) & 
        (df["EMA_50"] > df["EMA_200"])
    ).astype(int)
    
    # downtrend = 1 when EMA20 < EMA50 < EMA200
    df["downtrend"] = (
        (df["EMA_20"] < df["EMA_50"]) & 
        (df["EMA_50"] < df["EMA_200"])
    ).astype(int)
    
    # ── 2. RSI ──────────────────────────────────────────────────────────────
    df["RSI_14"] = ta.momentum.rsi(close=df["close"], window=14)
    
    # ── 3. MACD ─────────────────────────────────────────────────────────────
    # macd(fast=12, slow=26, signal=9)
    macd = ta.trend.MACD(close=df["close"], window_slow=26, window_fast=12, window_sign=9)
    df["MACD_12_26_9"] = macd.macd()
    df["MACDs_12_26_9"] = macd.macd_signal()
    df["MACDh_12_26_9"] = macd.macd_diff()
    
    macd_line = "MACD_12_26_9"
    signal_line = "MACDs_12_26_9"
    
    # MACD crossovers
    # Crossover UP: MACD line crosses above Signal line
    df["macd_cross_up"] = (
        (df[macd_line] > df[signal_line]) & 
        (df[macd_line].shift(1) <= df[signal_line].shift(1))
    ).astype(int)
    
    # Crossover DOWN: MACD line crosses below Signal line
    df["macd_cross_down"] = (
        (df[macd_line] < df[signal_line]) & 
        (df[macd_line].shift(1) >= df[signal_line].shift(1))
    ).astype(int)
    
    # ── 4. ATR ──────────────────────────────────────────────────────────────
    df["ATR_14"] = ta.volatility.average_true_range(
        high=df["high"], low=df["low"], close=df["close"], window=14
    )
    
    # ── 5. Bollinger Bands ──────────────────────────────────────────────────
    # window=20, window_dev=2
    bb = ta.volatility.BollingerBands(close=df["close"], window=20, window_dev=2)
    df["BBL_20_2.0"] = bb.bollinger_lband()
    df["BBM_20_2.0"] = bb.bollinger_mavg()
    df["BBU_20_2.0"] = bb.bollinger_hband()
    
    # ── Final Cleanup ───────────────────────────────────────────────────────
    # Drop rows that have NaN values (mostly at the beginning due to lookback periods like EMA200)
    df.dropna(inplace=True)
    
    return df

# ── Simple test if run directly ───────────────────────────────────────────────
if __name__ == "__main__":
    from pathlib import Path
    
    # Try to load the data we fetched earlier
    data_path = Path(__file__).resolve().parent / "EURUSD_H1_2000bars.csv"
    
    if data_path.exists():
        print(f"Loading data from {data_path}...")
        df = pd.read_csv(data_path, index_col="time", parse_dates=True)
        print(f"Original shape: {df.shape}")
        
        df_ind = add_indicators(df)
        print(f"After indicators (NaNs dropped): {df_ind.shape}")
        print("\nColumns added:")
        new_cols = [c for c in df_ind.columns if c not in df.columns]
        for col in new_cols:
            print(f"  - {col}")
            
        print("\nLast 3 rows with indicators:")
        # Print a subset of important columns to fit on screen
        cols_to_print = ["close", "EMA_20", "uptrend", "downtrend", "RSI_14", "macd_cross_up"]
        avail_cols = [c for c in cols_to_print if c in df_ind.columns]
        print(df_ind[avail_cols].tail(3))
    else:
        print(f"Data file not found: {data_path}")
        print("Run fetch_data.py first to test this script.")
