"""
download_m15_data.py
════════════════════════════════════════════════════════════════
Download real M15 candles from MT5 for backtesting.

Downloads XAUUSD + EURUSD M15 data (10,000 bars each ≈ 5 months)
and saves to data/<SYMBOL>_M15_10000bars.csv

Requires: MT5 terminal installed (running + logged in is best).

Run:  python download_m15_data.py
"""

import sys
import pandas as pd
import MetaTrader5 as mt5

from config import Config

SYMBOLS = ["XAUUSD", "EURUSD"]
N_BARS  = 10_000
TIMEFRAME = mt5.TIMEFRAME_M15


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cfg = Config()

    print("Connecting to MT5...")
    # Try with credentials first, then bare initialize (uses terminal's session)
    ok = mt5.initialize(
        login=cfg.MT5_LOGIN, password=cfg.MT5_PASSWORD, server=cfg.MT5_SERVER
    )
    if not ok:
        print(f"  Credential init failed ({mt5.last_error()}), trying terminal session...")
        ok = mt5.initialize()

    if not ok:
        print(f"FAILED to connect: {mt5.last_error()}")
        print("Open the MT5 terminal, log in to your account, then rerun this script.")
        sys.exit(1)

    info = mt5.terminal_info()
    print(f"Connected. Terminal: {info.name if info else 'unknown'}")

    for symbol in SYMBOLS:
        print(f"\nDownloading {symbol} M15 x {N_BARS} bars...")

        if not mt5.symbol_select(symbol, True):
            print(f"  Symbol {symbol} not available on this broker, skipping.")
            continue

        rates = mt5.copy_rates_from_pos(symbol, TIMEFRAME, 0, N_BARS)
        if rates is None or len(rates) == 0:
            print(f"  No data returned for {symbol}: {mt5.last_error()}")
            continue

        df = pd.DataFrame(rates)
        df["time"] = pd.to_datetime(df["time"], unit="s")
        df = df.rename(columns={"tick_volume": "volume"})
        df = df[["time", "open", "high", "low", "close", "volume"]]

        out = f"data/{symbol}_M15_{len(df)}bars.csv"
        df.to_csv(out, index=False)
        print(f"  Saved {len(df)} bars -> {out}")
        print(f"  Range: {df['time'].iloc[0]} -> {df['time'].iloc[-1]}")

    mt5.shutdown()
    print("\nDone.")


if __name__ == "__main__":
    main()
