"""
backtest_intraday.py
════════════════════════════════════════════════════════════════
Backtest the INTRADAY signal model on real market data.

Replicates the exact voting + filter logic from
strategy/signal_models.py:generate_intraday_signal(), but with
indicators precomputed once (running the real function per-bar
would recompute indicators 6000 times).

Trade simulation (forward-scan, same approach as backtest.py):
  - Entry  : close of the signal bar
  - SL     : entry -/+ 1.0 x ATR
  - TP     : entry +/- 1.5 x ATR
  - Exit   : first bar whose low/high touches SL or TP
             (if both touched in one bar, counted as LOSS - conservative)
  - Timeout: closed at market after MAX_BARS_OPEN bars
  - One open trade at a time (new signals skipped while in a trade)

Run:  python backtest_intraday.py
"""

import sys
import pandas as pd
import numpy as np

from data.indicators import add_indicators
from data.intraday_indicators import add_intraday_indicators

# ── Parameters (must match INTRADAY_MODE_CONFIG) ────────────────────────────
SL_MULT        = 1.0
TP_MULT        = 1.5
MAX_BARS_OPEN  = 32
RISK_PCT       = 0.5          # % of account risked per trade
SESSION_START  = 7            # UTC
SESSION_END    = 17
VOL_MIN_RATIO  = 0.8

DATA_FILE = "data/EURUSD_H1_6000bars.csv"   # default; override via CLI arg


def load_data(path: str = None) -> pd.DataFrame:
    df = pd.read_csv(path or DATA_FILE, parse_dates=["time"])
    df.set_index("time", inplace=True)
    df = add_indicators(df)            # EMA/RSI/MACD/ATR (drops warmup rows)
    df = add_intraday_indicators(df)   # STOCH/CCI/MOMENTUM/VOLUME
    df = df.dropna(subset=["STOCH_K", "CCI", "MOMENTUM", "VOLUME_RATIO", "ATR_14", "EMA_200"])
    return df


def signal_at(df: pd.DataFrame, i: int, strict: bool) -> str:
    """Replicates generate_intraday_signal() voting for bar i. Returns BUY/SELL/HOLD."""
    last, prev = df.iloc[i], df.iloc[i - 1]

    # Session filter
    if strict and not (SESSION_START <= df.index[i].hour <= SESSION_END):
        return "HOLD"

    # Volume gate
    if last["VOLUME_RATIO"] < VOL_MIN_RATIO:
        return "HOLD"

    # Voter 1: Stochastic cross
    if prev["STOCH_K"] <= 20 and last["STOCH_K"] > 20:
        v_stoch = "BUY"
    elif prev["STOCH_K"] >= 80 and last["STOCH_K"] < 80:
        v_stoch = "SELL"
    else:
        v_stoch = "HOLD"

    # Voter 2: CCI extremes
    v_cci = "BUY" if last["CCI"] < -100 else "SELL" if last["CCI"] > 100 else "HOLD"

    # Voter 3: Momentum + EMA_20
    if last["MOMENTUM"] > 0 and last["close"] > last["EMA_20"]:
        v_mom = "BUY"
    elif last["MOMENTUM"] < 0 and last["close"] < last["EMA_20"]:
        v_mom = "SELL"
    else:
        v_mom = "HOLD"

    score = sum({"BUY": 1, "SELL": -1, "HOLD": 0}[v] for v in (v_stoch, v_cci, v_mom))
    action = "BUY" if score >= 2 else "SELL" if score <= -2 else "HOLD"

    if strict and action != "HOLD":
        # Filter B: Stochastic trigger must agree
        if v_stoch != action:
            return "HOLD"
        # Filter C: trend alignment vs EMA_200
        if action == "BUY" and last["close"] < last["EMA_200"]:
            return "HOLD"
        if action == "SELL" and last["close"] > last["EMA_200"]:
            return "HOLD"
        # Filter D: confirmation candle
        bullish = last["close"] > last["open"]
        if (action == "BUY" and not bullish) or (action == "SELL" and bullish):
            return "HOLD"

    return action


def run_backtest(df: pd.DataFrame, strict: bool) -> dict:
    trades = []
    i = 1
    n = len(df)

    while i < n - 1:
        action = signal_at(df, i, strict)
        if action == "HOLD":
            i += 1
            continue

        entry = float(df.iloc[i]["close"])
        atr   = float(df.iloc[i]["ATR_14"])
        if action == "BUY":
            sl, tp = entry - SL_MULT * atr, entry + TP_MULT * atr
        else:
            sl, tp = entry + SL_MULT * atr, entry - TP_MULT * atr

        # Forward-scan for SL/TP hit
        outcome, exit_bar = None, None
        for j in range(i + 1, min(i + 1 + MAX_BARS_OPEN, n)):
            hi, lo = float(df.iloc[j]["high"]), float(df.iloc[j]["low"])
            if action == "BUY":
                hit_sl, hit_tp = lo <= sl, hi >= tp
            else:
                hit_sl, hit_tp = hi >= sl, lo <= tp
            if hit_sl:              # SL checked first = conservative
                outcome, exit_bar = "LOSS", j
                break
            if hit_tp:
                outcome, exit_bar = "WIN", j
                break

        if outcome is None:         # timeout — close at market
            exit_bar = min(i + MAX_BARS_OPEN, n - 1)
            exit_px = float(df.iloc[exit_bar]["close"])
            pnl_r = (exit_px - entry) / (SL_MULT * atr) if action == "BUY" else (entry - exit_px) / (SL_MULT * atr)
            outcome = "WIN" if pnl_r > 0 else "LOSS"
        else:
            pnl_r = TP_MULT / SL_MULT if outcome == "WIN" else -1.0

        trades.append({
            "time": df.index[i], "action": action, "entry": entry,
            "outcome": outcome, "pnl_r": pnl_r, "bars_held": exit_bar - i,
        })
        i = exit_bar + 1            # one trade at a time

    # ── Metrics ──
    if not trades:
        return {"trades": 0}

    tr = pd.DataFrame(trades)
    wins   = (tr["outcome"] == "WIN").sum()
    losses = len(tr) - wins
    win_rate = 100 * wins / len(tr)

    # Equity curve at RISK_PCT per trade (compounded)
    equity = [100.0]
    for r in tr["pnl_r"]:
        equity.append(equity[-1] * (1 + r * RISK_PCT / 100))
    eq = pd.Series(equity)
    total_ret = eq.iloc[-1] - 100
    max_dd = ((eq - eq.cummax()) / eq.cummax() * 100).min()

    gross_win  = tr.loc[tr["pnl_r"] > 0, "pnl_r"].sum()
    gross_loss = abs(tr.loc[tr["pnl_r"] < 0, "pnl_r"].sum())
    pf = gross_win / gross_loss if gross_loss > 0 else float("inf")

    days = (df.index[-1] - df.index[0]).days or 1
    expectancy = tr["pnl_r"].mean()

    return {
        "trades": len(tr), "wins": int(wins), "losses": int(losses),
        "win_rate": win_rate, "total_return": total_ret, "max_dd": max_dd,
        "profit_factor": pf, "expectancy_r": expectancy,
        "avg_bars_held": tr["bars_held"].mean(),
        "trades_per_day": len(tr) / days, "days": days,
        "buy_trades": int((tr["action"] == "BUY").sum()),
        "sell_trades": int((tr["action"] == "SELL").sum()),
    }


def print_results(label: str, r: dict):
    print(f"\n--- {label} ---")
    if r["trades"] == 0:
        print("  No trades generated.")
        return
    print(f"  Trades:          {r['trades']}  (BUY {r['buy_trades']} / SELL {r['sell_trades']})")
    print(f"  Win rate:        {r['win_rate']:.1f}%  ({r['wins']}W / {r['losses']}L)")
    print(f"  Expectancy:      {r['expectancy_r']:+.3f}R per trade")
    print(f"  Profit factor:   {r['profit_factor']:.2f}")
    print(f"  Total return:    {r['total_return']:+.2f}%  (at {RISK_PCT}% risk/trade)")
    print(f"  Max drawdown:    {r['max_dd']:.2f}%")
    print(f"  Avg hold:        {r['avg_bars_held']:.1f} bars")
    print(f"  Frequency:       {r['trades_per_day']:.2f} trades/day over {r['days']} days")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    import logging
    logging.disable(logging.CRITICAL)

    data_file = sys.argv[1] if len(sys.argv) > 1 else DATA_FILE

    print("=" * 68)
    print(f"INTRADAY MODEL BACKTEST - {data_file}")
    print("=" * 68)

    df = load_data(data_file)
    print(f"Data: {len(df)} bars | {df.index[0]} -> {df.index[-1]}")
    print(f"Rules: SL={SL_MULT}xATR  TP={TP_MULT}xATR  max hold={MAX_BARS_OPEN} bars")

    loose  = run_backtest(df, strict=False)
    strict = run_backtest(df, strict=True)

    print_results("LOOSE (no accuracy filters)", loose)
    print_results("STRICT (with accuracy filters)", strict)

    print("\n" + "=" * 68)
    print("NOTE: Break-even win rate at 1:1.5 R:R is 40%.")
    print("Anything above 40% with these rules is profitable before costs.")
    print("=" * 68)
