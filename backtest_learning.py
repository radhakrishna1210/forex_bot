"""
backtest_learning.py
════════════════════════════════════════════════════════════════
Honest evaluation of the self-learning trade filter.

Protocol:
  1. Run the pullback strategy over real XAUUSD M15 data,
     collecting every trade WITH its feature vector.
  2. Split trades chronologically: first 70% = the bot's "past
     experience", last 30% = "the future" (unseen).
  3. Train the LearningFilter on past experience only.
  4. Replay the future trades twice:
        a) taking every signal (no learning)
        b) skipping trades the filter blocks (with learning)
  5. Compare. If the filter doesn't improve unseen data, say so.

Also bootstraps data/trade_memory.csv with the historical trades so
the live bot starts with experience instead of an empty memory.

Run:  python backtest_learning.py
"""

import sys
import numpy as np
import pandas as pd

from data.indicators import add_indicators
from data.intraday_indicators import add_stochastic
from strategy.trade_memory import FEATURE_COLUMNS

DATA_FILE = "data/XAUUSD_M15_4491bars.csv"
STOCH_THR = 30
SL_MULT, TP_MULT = 1.0, 1.0
MAX_BARS_OPEN = 32
RISK_PCT = 0.5
PROB_THRESHOLD = 0.45


def load_data():
    df = pd.read_csv(DATA_FILE, parse_dates=["time"]).set_index("time")
    df = add_indicators(df)
    df = add_stochastic(df)
    df["atr_ma50"] = df["ATR_14"].rolling(50).mean()
    df["roc12"] = df["close"].pct_change(12) * 100
    return df.dropna(subset=["STOCH_K", "ATR_14", "EMA_200", "EMA_50", "atr_ma50"])


def features_at(df, i, action):
    last = df.iloc[i]
    atr = float(last["ATR_14"]) or 1e-9
    return {
        "hour": float(df.index[i].hour),
        "day_of_week": float(df.index[i].dayofweek),
        "is_buy": 1.0 if action == "BUY" else 0.0,
        "stoch_k": float(last["STOCH_K"]),
        "rsi": float(last["RSI_14"]),
        "atr_regime": float(atr / last["atr_ma50"]),
        "trend_strength": float((last["close"] - last["EMA_200"]) / atr),
        "ema_separation": float((last["EMA_50"] - last["EMA_200"]) / atr),
        "candle_body": float(abs(last["close"] - last["open"]) / atr),
        "momentum": float(last["roc12"]),
    }


def collect_trades(df):
    """Run pullback strategy, return list of trades with features + outcome (R)."""
    trades, i, n = [], 1, len(df)
    while i < n - 1:
        last, prev = df.iloc[i], df.iloc[i - 1]
        up = last["close"] > last["EMA_200"] and last["EMA_50"] > last["EMA_200"]
        dn = last["close"] < last["EMA_200"] and last["EMA_50"] < last["EMA_200"]
        bullish = last["close"] > last["open"]

        action = "HOLD"
        if up and prev["STOCH_K"] <= STOCH_THR < last["STOCH_K"] and bullish:
            action = "BUY"
        elif dn and prev["STOCH_K"] >= 100 - STOCH_THR > last["STOCH_K"] and not bullish:
            action = "SELL"
        if action == "HOLD":
            i += 1
            continue

        entry = float(last["close"])
        atr = float(last["ATR_14"])
        sl = entry - SL_MULT * atr if action == "BUY" else entry + SL_MULT * atr
        tp = entry + TP_MULT * atr if action == "BUY" else entry - TP_MULT * atr

        pnl_r, exit_bar = None, None
        for j in range(i + 1, min(i + 1 + MAX_BARS_OPEN, n)):
            hi, lo = float(df.iloc[j]["high"]), float(df.iloc[j]["low"])
            hit_sl = lo <= sl if action == "BUY" else hi >= sl
            hit_tp = hi >= tp if action == "BUY" else lo <= tp
            if hit_sl:
                pnl_r, exit_bar = -1.0, j
                break
            if hit_tp:
                pnl_r, exit_bar = TP_MULT / SL_MULT, j
                break
        if pnl_r is None:
            exit_bar = min(i + MAX_BARS_OPEN, n - 1)
            px = float(df.iloc[exit_bar]["close"])
            diff = px - entry if action == "BUY" else entry - px
            pnl_r = diff / (SL_MULT * atr)

        trades.append({
            "time": df.index[i], "action": action, "entry": entry,
            "features": features_at(df, i, action), "pnl_r": pnl_r,
            "win": 1 if pnl_r > 0 else 0,
        })
        i = exit_bar + 1
    return trades


def stats(pnls):
    if not pnls:
        return {"trades": 0, "win_rate": 0.0, "expectancy": 0.0, "ret": 0.0}
    arr = np.array(pnls)
    eq = 100.0
    for r in arr:
        eq *= 1 + r * RISK_PCT / 100
    return {
        "trades": len(arr),
        "win_rate": 100 * (arr > 0).mean(),
        "expectancy": arr.mean(),
        "ret": eq - 100,
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    import logging
    logging.disable(logging.CRITICAL)

    print("=" * 72)
    print("SELF-LEARNING FILTER - HONEST EVALUATION (XAUUSD M15)")
    print("=" * 72)

    df = load_data()
    trades = collect_trades(df)
    print(f"\nStrategy trades collected: {len(trades)} "
          f"({sum(t['win'] for t in trades)}W / {sum(1 - t['win'] for t in trades)}L)")

    split = int(len(trades) * 0.7)
    past, future = trades[:split], trades[split:]
    print(f"Past experience (training): {len(past)} trades")
    print(f"Future (unseen test):       {len(future)} trades")

    # Train filter on PAST trades only
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    X_tr = np.array([[t["features"][c] for c in FEATURE_COLUMNS] for t in past])
    y_tr = np.array([t["win"] for t in past])
    scaler = StandardScaler().fit(X_tr)
    model = LogisticRegression(C=0.5, max_iter=1000).fit(scaler.transform(X_tr), y_tr)

    # Replay FUTURE trades with and without the filter
    no_filter_pnls = [t["pnl_r"] for t in future]
    with_filter_pnls, blocked = [], []
    for t in future:
        x = scaler.transform(np.array([[t["features"][c] for c in FEATURE_COLUMNS]]))
        prob = model.predict_proba(x)[0, 1]
        if prob >= PROB_THRESHOLD:
            with_filter_pnls.append(t["pnl_r"])
        else:
            blocked.append(t)

    base = stats(no_filter_pnls)
    filt = stats(with_filter_pnls)

    print(f"\n{'':24}{'WITHOUT learning':>18}{'WITH learning':>18}")
    print(f"{'Trades taken':24}{base['trades']:>18}{filt['trades']:>18}")
    print(f"{'Win rate':24}{base['win_rate']:>17.1f}%{filt['win_rate']:>17.1f}%")
    print(f"{'Expectancy (R/trade)':24}{base['expectancy']:>+18.3f}{filt['expectancy']:>+18.3f}")
    print(f"{'Return':24}{base['ret']:>+17.2f}%{filt['ret']:>+17.2f}%")

    n_blocked = len(blocked)
    if n_blocked:
        blocked_losses = sum(1 for t in blocked if t["win"] == 0)
        print(f"\nBlocked trades: {n_blocked} — of these, {blocked_losses} "
              f"({100*blocked_losses/n_blocked:.0f}%) would have been LOSSES")

    print("\nWhat the model learned (feature weights, + favors wins):")
    for feat, w in sorted(zip(FEATURE_COLUMNS, model.coef_[0]),
                          key=lambda x: -abs(x[1])):
        print(f"  {feat:16} {w:+.3f}")

    # Bootstrap live memory with ALL historical trades
    print("\nBootstrapping data/trade_memory.csv with historical experience...")
    import csv
    from strategy.trade_memory import MEMORY_FILE, ALL_COLUMNS
    MEMORY_FILE.parent.mkdir(exist_ok=True)
    with open(MEMORY_FILE, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=ALL_COLUMNS)
        writer.writeheader()
        for k, t in enumerate(trades):
            writer.writerow({
                "trade_id": f"boot_{k}", "time": str(t["time"]),
                "pair": "XAUUSD", "mode": "INTRADAY",
                **{c: round(t["features"][c], 5) for c in FEATURE_COLUMNS},
                "pnl": round(t["pnl_r"], 4), "win": t["win"],
            })
    print(f"Saved {len(trades)} trades to memory — the live bot starts experienced.")

    # Train + persist the production model on the full history
    logging.disable(logging.NOTSET)
    logging.basicConfig(level=logging.ERROR)
    from strategy.learning_filter import LearningFilter
    lf = LearningFilter()
    lf.retrain()
    print("Production model trained and saved to models/learning_filter.pkl")
    print("=" * 72)
