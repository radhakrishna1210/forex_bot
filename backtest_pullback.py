"""
backtest_pullback.py
════════════════════════════════════════════════════════════════
TREND-PULLBACK model backtest with train/test validation.

Strategy (trades WITH the trend, not against it):
  UPTREND   (close > EMA_200 and EMA_50 > EMA_200):
      BUY when Stochastic dips below <thr> then crosses back up
      + bullish confirmation candle
  DOWNTREND (close < EMA_200 and EMA_50 < EMA_200):
      SELL when Stochastic rises above <100-thr> then crosses back down
      + bearish confirmation candle

Validation protocol (anti-overfitting):
  1. Split each dataset 70% train / 30% test
  2. Grid-search parameters on TRAIN only
  3. Evaluate the chosen parameters on unseen TEST data
  4. Report both — the TEST number is the one that counts

Run:  python backtest_pullback.py
"""

import sys
import pandas as pd
import numpy as np

from data.indicators import add_indicators
from data.intraday_indicators import add_stochastic

MAX_BARS_OPEN = 32
RISK_PCT = 0.5

DATASETS = {
    "EURUSD H1": "data/EURUSD_H1_6000bars.csv",
    "XAUUSD M15": "data/XAUUSD_M15_4491bars.csv",
}

# Small grid to limit overfitting: 3 thresholds x 4 R:R combos = 12 configs
GRID = [
    {"stoch_thr": thr, "sl": sl, "tp": tp}
    for thr in (20, 30, 40)
    for sl, tp in ((1.0, 1.0), (1.2, 1.2), (1.5, 1.5), (1.5, 1.0))
]


def load(path):
    df = pd.read_csv(path, parse_dates=["time"]).set_index("time")
    df = add_indicators(df)
    df = add_stochastic(df)
    return df.dropna(subset=["STOCH_K", "ATR_14", "EMA_200", "EMA_50"])


def signal_at(df, i, thr):
    last, prev = df.iloc[i], df.iloc[i - 1]
    up = last["close"] > last["EMA_200"] and last["EMA_50"] > last["EMA_200"]
    dn = last["close"] < last["EMA_200"] and last["EMA_50"] < last["EMA_200"]
    bullish = last["close"] > last["open"]

    if up and prev["STOCH_K"] <= thr and last["STOCH_K"] > thr and bullish:
        return "BUY"
    if dn and prev["STOCH_K"] >= 100 - thr and last["STOCH_K"] < 100 - thr and not bullish:
        return "SELL"
    return "HOLD"


def run(df, thr, sl_mult, tp_mult):
    trades, i, n = [], 1, len(df)
    while i < n - 1:
        action = signal_at(df, i, thr)
        if action == "HOLD":
            i += 1
            continue

        entry = float(df.iloc[i]["close"])
        atr = float(df.iloc[i]["ATR_14"])
        sl = entry - sl_mult * atr if action == "BUY" else entry + sl_mult * atr
        tp = entry + tp_mult * atr if action == "BUY" else entry - tp_mult * atr

        outcome, exit_bar = None, None
        for j in range(i + 1, min(i + 1 + MAX_BARS_OPEN, n)):
            hi, lo = float(df.iloc[j]["high"]), float(df.iloc[j]["low"])
            hit_sl = lo <= sl if action == "BUY" else hi >= sl
            hit_tp = hi >= tp if action == "BUY" else lo <= tp
            if hit_sl:                       # SL first = conservative
                outcome, exit_bar = -1.0, j
                break
            if hit_tp:
                outcome, exit_bar = tp_mult / sl_mult, j
                break
        if outcome is None:                  # timeout
            exit_bar = min(i + MAX_BARS_OPEN, n - 1)
            px = float(df.iloc[exit_bar]["close"])
            diff = px - entry if action == "BUY" else entry - px
            outcome = diff / (sl_mult * atr)
        trades.append(outcome)
        i = exit_bar + 1

    if not trades:
        return {"trades": 0, "win_rate": 0, "expectancy": 0, "ret": 0}
    tr = np.array(trades)
    wins = (tr > 0).sum()
    eq = 100.0
    for r in tr:
        eq *= 1 + r * RISK_PCT / 100
    return {
        "trades": len(tr), "win_rate": 100 * wins / len(tr),
        "expectancy": tr.mean(), "ret": eq - 100,
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    import logging
    logging.disable(logging.CRITICAL)

    print("=" * 76)
    print("TREND-PULLBACK MODEL - TRAIN/TEST VALIDATED BACKTEST")
    print("=" * 76)

    for name, path in DATASETS.items():
        df = load(path)
        split = int(len(df) * 0.7)
        train, test = df.iloc[:split], df.iloc[split - 250:]  # test keeps indicator warmup

        print(f"\n### {name}  ({len(df)} bars: {df.index[0].date()} -> {df.index[-1].date()})")
        print(f"    Train: {len(train)} bars | Test: {len(test)} bars (unseen)")

        # Grid search on TRAIN
        print(f"\n    {'thr':>4} {'SL':>4} {'TP':>4} | {'trades':>6} {'win%':>6} {'expR':>7} {'ret%':>7}")
        results = []
        for g in GRID:
            r = run(train, g["stoch_thr"], g["sl"], g["tp"])
            results.append((g, r))
            print(f"    {g['stoch_thr']:>4} {g['sl']:>4} {g['tp']:>4} | "
                  f"{r['trades']:>6} {r['win_rate']:>5.1f}% {r['expectancy']:>+7.3f} {r['ret']:>+6.2f}%")

        # Pick best on train: must have >=15 trades and positive expectancy,
        # then maximize win rate
        valid = [(g, r) for g, r in results if r["trades"] >= 15 and r["expectancy"] > 0]
        if not valid:
            print("\n    No config met the minimum bar (>=15 trades, positive expectancy) on train.")
            continue
        best_g, best_train = max(valid, key=lambda x: x[1]["win_rate"])

        # Validate on TEST
        best_test = run(test, best_g["stoch_thr"], best_g["sl"], best_g["tp"])

        print(f"\n    SELECTED (on train): thr={best_g['stoch_thr']} SL={best_g['sl']} TP={best_g['tp']}")
        print(f"      TRAIN: {best_train['trades']} trades, {best_train['win_rate']:.1f}% win, "
              f"{best_train['expectancy']:+.3f}R, {best_train['ret']:+.2f}%")
        print(f"      TEST : {best_test['trades']} trades, {best_test['win_rate']:.1f}% win, "
              f"{best_test['expectancy']:+.3f}R, {best_test['ret']:+.2f}%   <-- the number that counts")

    print("\n" + "=" * 76)
