"""
data/fetch_data.py
──────────────────
Connects to MetaTrader 5 using credentials from config.py,
fetches 2000 EURUSD H1 candles, saves them to CSV, and
prints the last 5 rows to verify.

Run directly:
    python -m data.fetch_data
or:
    python data/fetch_data.py
"""

import sys
from pathlib import Path

import pandas as pd

# ── Make sure project root is on sys.path when run as a script ────────────────
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import Config

# ── MT5 import ────────────────────────────────────────────────────────────────
try:
    import MetaTrader5 as mt5
except ImportError:
    print("ERROR: MetaTrader5 package is not installed.")
    print("       Run:  pip install MetaTrader5")
    sys.exit(1)

# ── Settings ──────────────────────────────────────────────────────────────────
SYMBOL     = "EURUSD"
TIMEFRAME  = mt5.TIMEFRAME_H1
N_BARS     = 2000
CSV_DIR    = ROOT / "data"
CSV_PATH   = CSV_DIR / f"{SYMBOL}_H1_{N_BARS}bars.csv"


# ── Helpers ───────────────────────────────────────────────────────────────────

def connect(config: Config) -> bool:
    """Initialise MT5 and log in with credentials from config.py."""
    if not mt5.initialize():
        print(f"[ERROR] mt5.initialize() failed: {mt5.last_error()}")
        print("        Is MetaTrader 5 installed and running?")
        return False

    ok = mt5.login(
        login    = config.MT5_LOGIN,
        password = config.MT5_PASSWORD,
        server   = config.MT5_SERVER,
    )
    if not ok:
        print(f"[ERROR] mt5.login() failed: {mt5.last_error()}")
        mt5.shutdown()
        return False

    info = mt5.account_info()
    print(f"[OK]  Connected to MT5")
    print(f"      Account : {info.login}")
    print(f"      Server  : {info.server}")
    print(f"      Balance : {info.balance} {info.currency}")
    return True


def fetch_candles(symbol: str, timeframe: int, n_bars: int) -> pd.DataFrame:
    """Pull the last *n_bars* closed candles and return as a DataFrame."""
    # Ensure the symbol is visible in Market Watch
    if not mt5.symbol_select(symbol, True):
        print(f"[ERROR] Symbol '{symbol}' not found or could not be selected.")
        return pd.DataFrame()

    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, n_bars)

    if rates is None or len(rates) == 0:
        print(f"[ERROR] No data returned: {mt5.last_error()}")
        return pd.DataFrame()

    df = pd.DataFrame(rates)

    # Convert MT5 epoch seconds → datetime
    df["time"] = pd.to_datetime(df["time"], unit="s")

    # Keep only the columns we care about and rename tick_volume → volume
    df = df[["time", "open", "high", "low", "close", "tick_volume"]].rename(
        columns={"tick_volume": "volume"}
    )

    df.set_index("time", inplace=True)
    return df


def save_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path)
    print(f"\n[OK]  Data saved -> {path}  ({len(df)} rows)")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    config = Config()

    print(f"\nFetching {N_BARS} {SYMBOL} H1 candles from MT5…\n")

    # 1. Connect
    if not connect(config):
        print("\nTIP: Make sure MetaTrader 5 is open and logged in before running this script.")
        sys.exit(1)

    try:
        # 2. Fetch candles
        df = fetch_candles(SYMBOL, TIMEFRAME, N_BARS)
        if df.empty:
            print("[ERROR] DataFrame is empty — no data to save.")
            sys.exit(1)

        # 3. Save to CSV
        save_csv(df, CSV_PATH)

        # 4. Print last 5 rows to verify
        print("\n── Last 5 rows ──────────────────────────────────────────────")
        print(df.tail(5).to_string())
        print("─────────────────────────────────────────────────────────────\n")

    finally:
        mt5.shutdown()
        print("[OK]  MT5 connection closed.")


if __name__ == "__main__":
    main()
