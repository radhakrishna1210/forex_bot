"""
backtest.py — Historical backtest of the TA signal strategy
============================================================
  • 3 years of H1 data from MT5 (EURUSD by default, or any symbol)
  • Same 4-voter signal logic as main.py
  • ATR-based SL / TP  (1.5x / 2.5x,  R:R = 1:1.67)
  • 1% risk-rule P&L   (risk * R:R on WIN,  -risk on LOSS)
  • Forward-scan trade outcome: SL or TP hit first, 100-bar timeout

Usage:
  python backtest.py                     # EURUSD only
  python backtest.py GBPUSD              # single symbol
  python backtest.py EURUSD GBPUSD XAUUSD  # multiple symbols
  python backtest.py --all               # EURUSD, GBPUSD, XAUUSD
"""

import sys
import time
from pathlib import Path
from datetime import datetime, timezone, timedelta

import pandas as pd
import MetaTrader5 as mt5

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from data.indicators import add_indicators

# ── Parameters ────────────────────────────────────────────────────────────────

DEFAULT_SYMBOLS = ["EURUSD"]
ALL_SYMBOLS     = ["EURUSD", "GBPUSD", "XAUUSD"]
TIMEFRAME     = mt5.TIMEFRAME_H1
YEARS         = 3
INITIAL_BAL   = 10_000.0
RISK_PCT      = 1.0       # % of balance risked per trade
ATR_SL_MULT   = 1.5
ATR_TP_MULT   = 2.5       # R:R = 2.5/1.5 = 1.67 — breakeven win rate = 37.5%
MAX_BARS_OPEN = 100       # close trade if SL/TP not hit within N bars
WARMUP_BARS   = 210       # skip first N bars (EMA_200 needs ~200-bar warm-up)
RSI_BUY       = 35        # oversold threshold
RSI_SELL      = 65        # overbought threshold
SCORE_MIN     = 2         # 2 of 4 voters must agree
ATR_VOL_BARS  = 50        # ATR must be above its N-bar average (trending filter)


# ── 1. Fetch 3 years of H1 data from MT5 ─────────────────────────────────────

def _load_csv_fallback(symbol: str) -> pd.DataFrame:
    """Try to load a local CSV for the symbol from the data/ folder."""
    data_dir = ROOT / "data"
    # Look for any CSV containing the symbol name, prefer more bars
    candidates = sorted(data_dir.glob(f"{symbol}_H1_*.csv"), reverse=True)
    if not candidates:
        # Also try without bar count suffix
        candidates = list(data_dir.glob(f"{symbol}*.csv"))
    if not candidates:
        return pd.DataFrame()

    csv_path = candidates[0]
    print(f"  -> Loading from CSV: {csv_path.name}")
    df = pd.read_csv(csv_path, parse_dates=["time"])
    df.set_index("time", inplace=True)
    # Keep only the columns we need
    df = df[["open", "high", "low", "close", "volume"]]
    return df


def fetch_data(symbol: str) -> pd.DataFrame:
    # Try MT5 first
    if mt5.initialize():
        date_to   = datetime.now(timezone.utc)
        date_from = date_to - timedelta(days=YEARS * 365)

        print(f"Fetching {symbol} H1  {date_from:%Y-%m-%d} -> {date_to:%Y-%m-%d} ...")

        if mt5.symbol_select(symbol, True):
            rates = mt5.copy_rates_range(symbol, TIMEFRAME, date_from, date_to)
            mt5.shutdown()

            if rates is not None and len(rates) > 0:
                df = pd.DataFrame(rates)
                df["time"] = pd.to_datetime(df["time"], unit="s")
                df = df[["time", "open", "high", "low", "close", "tick_volume"]].rename(
                    columns={"tick_volume": "volume"}
                )
                df.set_index("time", inplace=True)
                print(f"  -> {len(df):,} candles loaded from MT5.")
                return df
        mt5.shutdown()

    # MT5 unavailable (weekend / offline) — fall back to local CSV
    print(f"MT5 unavailable — trying local CSV for {symbol} ...")
    df = _load_csv_fallback(symbol)
    if df.empty:
        print(f"No CSV found for {symbol} in data/. Cannot run backtest.")
        sys.exit(1)

    print(f"  -> {len(df):,} candles loaded from CSV.")
    return df


# ── 2. Pre-compute all indicators once ───────────────────────────────────────

def prepare(df: pd.DataFrame) -> pd.DataFrame:
    print("Computing indicators ...")
    df_ind = add_indicators(df.copy())
    # ATR volatility filter: flag bars where ATR is above its rolling average
    # (above-average ATR = trending/volatile = better for trend-following signals)
    df_ind["atr_ma"] = df_ind["ATR_14"].rolling(ATR_VOL_BARS).mean()
    df_ind["trending"] = (df_ind["ATR_14"] > df_ind["atr_ma"]).astype(int)
    print(f"  -> Done. {len(df_ind):,} rows.")
    return df_ind


# ── 3. Signal check at bar i ─────────────────────────────────────────────────

REQUIRED_COLS = ["EMA_20", "EMA_50", "RSI_14", "MACDh_12_26_9", "ATR_14",
                 "uptrend", "downtrend", "atr_ma", "trending"]

def check_signal(df: pd.DataFrame, i: int) -> str:
    """Return 'BUY', 'SELL', or 'HOLD' for bar i. Indicators already computed."""
    last = df.iloc[i]
    prev = df.iloc[i - 1]

    if any(pd.isna(last[c]) for c in REQUIRED_COLS):
        return "HOLD"

    # Hard gate: only trade when ATR is above its 50-bar average (trending market)
    if last["trending"] == 0:
        return "HOLD"

    votes = []

    # 1. EMA crossover (EMA_20 vs EMA_50)
    if prev["EMA_20"] <= prev["EMA_50"] and last["EMA_20"] > last["EMA_50"]:
        votes.append("BUY")
    elif prev["EMA_20"] >= prev["EMA_50"] and last["EMA_20"] < last["EMA_50"]:
        votes.append("SELL")
    else:
        votes.append("HOLD")

    # 2. RSI
    rsi = last["RSI_14"]
    if rsi < RSI_BUY:
        votes.append("BUY")
    elif rsi > RSI_SELL:
        votes.append("SELL")
    else:
        votes.append("HOLD")

    # 3. MACD histogram crossover
    if prev["MACDh_12_26_9"] <= 0 and last["MACDh_12_26_9"] > 0:
        votes.append("BUY")
    elif prev["MACDh_12_26_9"] >= 0 and last["MACDh_12_26_9"] < 0:
        votes.append("SELL")
    else:
        votes.append("HOLD")

    # 4. Trend filter (EMA_20 / EMA_50 / EMA_200 alignment)
    if last["uptrend"] == 1:
        votes.append("BUY")
    elif last["downtrend"] == 1:
        votes.append("SELL")
    else:
        votes.append("HOLD")

    score_map = {"BUY": 1, "SELL": -1, "HOLD": 0}
    score = sum(score_map[v] for v in votes)

    if score >= SCORE_MIN:
        return "BUY"
    if score <= -SCORE_MIN:
        return "SELL"
    return "HOLD"


# ── 4. Backtest engine ────────────────────────────────────────────────────────

def run_backtest(df: pd.DataFrame) -> dict:
    n        = len(df)
    balance  = INITIAL_BAL
    peak_bal = INITIAL_BAL
    max_dd   = 0.0
    trades   = []
    i        = WARMUP_BARS

    print(f"Running backtest ({n:,} candles, warmup={WARMUP_BARS}) ...")

    while i < n - 1:
        action = check_signal(df, i)
        if action == "HOLD":
            i += 1
            continue

        entry = float(df["close"].iloc[i])
        atr   = float(df["ATR_14"].iloc[i])

        if atr == 0 or pd.isna(atr):
            i += 1
            continue

        # SL / TP
        if action == "BUY":
            sl = entry - ATR_SL_MULT * atr
            tp = entry + ATR_TP_MULT * atr
        else:
            sl = entry + ATR_SL_MULT * atr
            tp = entry - ATR_TP_MULT * atr

        sl_dist     = ATR_SL_MULT * atr
        tp_dist     = ATR_TP_MULT * atr
        risk_amount = balance * RISK_PCT / 100

        # Forward-scan: which level is touched first?
        outcome    = "TIMEOUT"
        exit_bar   = min(i + MAX_BARS_OPEN, n - 1)
        exit_price = float(df["close"].iloc[exit_bar])

        for j in range(i + 1, min(i + 1 + MAX_BARS_OPEN, n)):
            lo = float(df["low"].iloc[j])
            hi = float(df["high"].iloc[j])
            if action == "BUY":
                if lo <= sl:
                    outcome, exit_price, exit_bar = "LOSS", sl, j
                    break
                if hi >= tp:
                    outcome, exit_price, exit_bar = "WIN", tp, j
                    break
            else:  # SELL
                if hi >= sl:
                    outcome, exit_price, exit_bar = "LOSS", sl, j
                    break
                if lo <= tp:
                    outcome, exit_price, exit_bar = "WIN", tp, j
                    break

        # P&L via 1% risk rule
        if outcome == "WIN":
            pnl = risk_amount * (tp_dist / sl_dist)   # = risk * 2.0
        elif outcome == "LOSS":
            pnl = -risk_amount
        else:  # TIMEOUT
            move = (exit_price - entry) if action == "BUY" else (entry - exit_price)
            pnl  = risk_amount * (move / sl_dist)

        balance += pnl

        # Drawdown
        if balance > peak_bal:
            peak_bal = balance
        dd = (peak_bal - balance) / peak_bal * 100
        if dd > max_dd:
            max_dd = dd

        trades.append({
            "date"   : df.index[i],
            "action" : action,
            "entry"  : round(entry, 5),
            "sl"     : round(sl, 5),
            "tp"     : round(tp, 5),
            "outcome": outcome,
            "bars"   : exit_bar - i,
            "pnl"    : round(pnl, 2),
            "balance": round(balance, 2),
        })

        i = exit_bar + 1   # jump past this trade

    return {"trades": trades, "final_bal": balance, "max_dd": max_dd}


# ── 5. Print results ──────────────────────────────────────────────────────────

def print_results(result: dict, elapsed: float, symbol: str):
    trades    = result["trades"]
    final_bal = result["final_bal"]
    max_dd    = result["max_dd"]

    total    = len(trades)
    wins     = sum(1 for t in trades if t["outcome"] == "WIN")
    losses   = sum(1 for t in trades if t["outcome"] == "LOSS")
    timeouts = sum(1 for t in trades if t["outcome"] == "TIMEOUT")
    win_rate = (wins / total * 100) if total else 0.0
    ret_pct  = (final_bal - INITIAL_BAL) / INITIAL_BAL * 100
    net_pnl  = final_bal - INITIAL_BAL

    W = 54
    print("\n" + "=" * W)
    print(f"  BACKTEST RESULTS  --  {symbol} H1  --  3 Years")
    print("=" * W)
    print(f"  Initial Balance  : ${INITIAL_BAL:>10,.2f}")
    print(f"  Final Balance    : ${final_bal:>10,.2f}   ({ret_pct:+.2f}%)")
    print(f"  Net P&L          : ${net_pnl:>+10,.2f}")
    print("-" * W)
    print(f"  Total Trades     : {total:>6,}")
    if total:
        print(f"  Wins             : {wins:>6,}   ({wins   / total * 100:.1f}%)")
        print(f"  Losses           : {losses:>6,}   ({losses / total * 100:.1f}%)")
        print(f"  Timeouts         : {timeouts:>6,}   (held >{MAX_BARS_OPEN} bars)")
    print(f"  Win Rate         : {win_rate:>6.1f}%")
    print(f"  Max Drawdown     : {max_dd:>6.2f}%")
    print(f"  Risk per Trade   : {RISK_PCT:.1f}%   "
          f"(SL={ATR_SL_MULT}xATR  TP={ATR_TP_MULT}xATR  R:R=1:{ATR_TP_MULT/ATR_SL_MULT:.1f})")
    print(f"  Signal Filter    : RSI<{RSI_BUY}/>{RSI_SELL}  "
          f"score>={SCORE_MIN}/4 voters  ATR>{ATR_VOL_BARS}bar avg")
    print("=" * W)

    if trades:
        print("\n  Last 10 trades:")
        print(f"  {'Date':<20}  {'Dir':<5}  {'Result':<8}  {'P&L':>8}  {'Balance':>10}  Bars")
        print("  " + "-" * 60)
        for t in trades[-10:]:
            print(
                f"  {str(t['date']):<20}  {t['action']:<5}  {t['outcome']:<8}  "
                f"${t['pnl']:>7,.2f}  ${t['balance']:>9,.2f}  {t['bars']}"
            )

    print(f"\n  Completed in {elapsed:.1f}s")


# ── Main ──────────────────────────────────────────────────────────────────────

def _run_symbol(symbol: str) -> dict:
    """Run full backtest for one symbol. Returns summary dict."""
    t0     = time.perf_counter()
    df     = fetch_data(symbol)
    df_ind = prepare(df)
    result = run_backtest(df_ind)
    elapsed = time.perf_counter() - t0
    print_results(result, elapsed, symbol)

    trades = result["trades"]
    total  = len(trades)
    wins   = sum(1 for t in trades if t["outcome"] == "WIN")
    return {
        "symbol"   : symbol,
        "trades"   : total,
        "win_pct"  : (wins / total * 100) if total else 0.0,
        "return"   : (result["final_bal"] - INITIAL_BAL) / INITIAL_BAL * 100,
        "max_dd"   : result["max_dd"],
        "final_bal": result["final_bal"],
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    args = sys.argv[1:]
    if not args:
        symbols = DEFAULT_SYMBOLS
    elif args == ["--all"]:
        symbols = ALL_SYMBOLS
    else:
        symbols = args

    summaries = []
    for sym in symbols:
        summaries.append(_run_symbol(sym))

    if len(summaries) > 1:
        W = 68
        print("\n" + "=" * W)
        print("  MULTI-SYMBOL COMPARISON")
        print("=" * W)
        print(f"  {'Symbol':<10}  {'Trades':>6}  {'Win%':>6}  {'Return':>8}  {'MaxDD':>7}  {'FinalBal':>11}")
        print("  " + "-" * 58)
        for s in summaries:
            print(
                f"  {s['symbol']:<10}  {s['trades']:>6,}  {s['win_pct']:>5.1f}%"
                f"  {s['return']:>+7.2f}%  {s['max_dd']:>6.2f}%  ${s['final_bal']:>10,.2f}"
            )
        print("=" * W)
