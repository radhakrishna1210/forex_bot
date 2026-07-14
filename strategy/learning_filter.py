"""
strategy/learning_filter.py
════════════════════════════════════════════════════════════════
Self-learning trade filter.

Learns from the bot's own trade history (strategy/trade_memory.py):
which market conditions produced losses, which produced wins.
Before each new trade, it predicts the win probability of the setup
and BLOCKS trades that look like past losers.

Honesty rules built in:
  - With fewer than MIN_TRADES closed trades, the filter passes
    everything through (not enough evidence to judge).
  - The model retrains automatically as new outcomes arrive.
  - Uses logistic regression: simple, hard to overfit on small data,
    and its coefficients are inspectable (you can see WHAT it learned).

Usage:
    lf = LearningFilter(memory)
    features = extract_features(df, action)
    if lf.should_take_trade(features):
        ...place order...
"""

import logging
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from strategy.trade_memory import TradeMemory, FEATURE_COLUMNS

logger = logging.getLogger(__name__)

MODEL_FILE = Path("models/learning_filter.pkl")

MIN_TRADES = 30        # don't judge until we have this much evidence
RETRAIN_EVERY = 10     # retrain after every N new closed trades
PROB_THRESHOLD = 0.45  # block trades with predicted win prob below this


# ═══════════════════════════════════════════════════════════════════════════════
# FEATURE EXTRACTION — market context at the moment of a signal
# ═══════════════════════════════════════════════════════════════════════════════

def extract_features(df: pd.DataFrame, action: str) -> dict:
    """
    Build the feature vector for the current (last) bar of df.
    df must already have indicators (EMA/RSI/ATR + STOCH_K).
    """
    last = df.iloc[-1]
    atr = float(last["ATR_14"]) or 1e-9

    atr_ma = df["ATR_14"].rolling(50).mean().iloc[-1]
    ts = df.index[-1]

    return {
        "hour": float(getattr(ts, "hour", 12)),
        "day_of_week": float(getattr(ts, "dayofweek", 2)),
        "is_buy": 1.0 if action == "BUY" else 0.0,
        "stoch_k": float(last.get("STOCH_K", 50.0)),
        "rsi": float(last.get("RSI_14", 50.0)),
        "atr_regime": float(atr / atr_ma) if pd.notna(atr_ma) and atr_ma > 0 else 1.0,
        "trend_strength": float((last["close"] - last["EMA_200"]) / atr),
        "ema_separation": float((last["EMA_50"] - last["EMA_200"]) / atr),
        "candle_body": float(abs(last["close"] - last["open"]) / atr),
        "momentum": float(df["close"].pct_change(12).iloc[-1] * 100)
        if len(df) > 12 else 0.0,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# LEARNING FILTER
# ═══════════════════════════════════════════════════════════════════════════════

class LearningFilter:
    """Predicts win probability of a setup from the bot's trade history."""

    def __init__(self, memory: TradeMemory = None):
        self.memory = memory or TradeMemory()
        self.model = None
        self.scaler = None
        self.trained_on = 0          # trades in history at last training
        MODEL_FILE.parent.mkdir(exist_ok=True)
        self._load_model()
        # Train at startup if enough history and no saved model
        if self.model is None:
            self.retrain()

    # ── Decisions ────────────────────────────────────────────────────────────

    def predict_win_prob(self, features: dict) -> float:
        """Predicted probability that this setup wins. 0.5 = unknown."""
        if self.model is None:
            return 0.5
        x = np.array([[features.get(c, 0.0) for c in FEATURE_COLUMNS]])
        x = self.scaler.transform(x)
        return float(self.model.predict_proba(x)[0, 1])

    def should_take_trade(self, features: dict) -> tuple[bool, float, str]:
        """
        Returns (take, win_prob, reason).
        Passes everything through until MIN_TRADES of evidence exists.
        """
        n = self.memory.n_trades()
        if n < MIN_TRADES:
            return True, 0.5, f"Learning phase ({n}/{MIN_TRADES} trades) — no filtering yet"

        prob = self.predict_win_prob(features)
        if prob < PROB_THRESHOLD:
            return False, prob, f"Blocked — setup resembles past losers (win prob {prob:.0%})"
        return True, prob, f"Approved — win prob {prob:.0%}"

    # ── Training ─────────────────────────────────────────────────────────────

    def retrain(self) -> bool:
        """Retrain from full trade history. Returns True if a model was fit."""
        hist = self.memory.load_history()
        if hist is None or len(hist) < MIN_TRADES:
            logger.info(f"LearningFilter: not enough history to train "
                        f"({0 if hist is None else len(hist)}/{MIN_TRADES})")
            return False
        if hist["win"].nunique() < 2:
            logger.info("LearningFilter: history has only one outcome class, cannot train")
            return False

        from sklearn.linear_model import LogisticRegression
        from sklearn.preprocessing import StandardScaler

        X = hist[FEATURE_COLUMNS].values.astype(float)
        y = hist["win"].values.astype(int)

        self.scaler = StandardScaler().fit(X)
        self.model = LogisticRegression(C=0.5, max_iter=1000).fit(
            self.scaler.transform(X), y
        )
        self.trained_on = len(hist)
        self._save_model()

        logger.info(f"LearningFilter: retrained on {len(hist)} trades "
                    f"({y.sum()}W/{len(y)-y.sum()}L)")
        return True

    def maybe_retrain(self):
        """Retrain if RETRAIN_EVERY new trades closed since last training."""
        n = self.memory.n_trades()
        if n >= MIN_TRADES and n - self.trained_on >= RETRAIN_EVERY:
            self.retrain()

    def learned_rules(self) -> dict:
        """Human-readable view of what the model has learned (coefficients)."""
        if self.model is None:
            return {}
        return dict(zip(FEATURE_COLUMNS, np.round(self.model.coef_[0], 3)))

    # ── Persistence ──────────────────────────────────────────────────────────

    def _save_model(self):
        try:
            with open(MODEL_FILE, "wb") as f:
                pickle.dump({"model": self.model, "scaler": self.scaler,
                             "trained_on": self.trained_on}, f)
        except Exception as exc:
            logger.error(f"LearningFilter: could not save model: {exc}")

    def _load_model(self):
        try:
            if MODEL_FILE.exists():
                with open(MODEL_FILE, "rb") as f:
                    data = pickle.load(f)
                self.model = data["model"]
                self.scaler = data["scaler"]
                self.trained_on = data.get("trained_on", 0)
                logger.info(f"LearningFilter: model loaded (trained on {self.trained_on} trades)")
        except Exception as exc:
            logger.warning(f"LearningFilter: could not load model: {exc}")
