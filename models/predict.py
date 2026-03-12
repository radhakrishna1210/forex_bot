"""
models/predict.py
──────────────────
Loads saved LSTM and XGBoost models and generates prediction probabilities
for the current or a historical bar.

Exported functions
------------------
predict_lstm(X)      → np.ndarray of probabilities (shape: N,)
predict_xgboost(X)   → np.ndarray of probabilities (shape: N,)
predict_ensemble(X)  → averaged probability from both models
get_signal(prob)     → "BUY" | "SELL" | "HOLD"
"""

import logging
from pathlib import Path
from typing import Literal

import joblib
import numpy as np

logger = logging.getLogger(__name__)

SAVE_DIR       = Path("models/saved")
LSTM_PATH      = SAVE_DIR / "lstm_model.keras"
XGB_PATH       = SAVE_DIR / "xgboost_model.pkl"


# ── Lazy-loaded models ────────────────────────────────────────────────────────

_lstm_model = None
_xgb_model  = None


def _load_lstm():
    global _lstm_model
    if _lstm_model is None:
        try:
            import tensorflow as tf
            _lstm_model = tf.keras.models.load_model(str(LSTM_PATH))
            logger.info(f"LSTM model loaded from {LSTM_PATH}")
        except Exception as exc:
            logger.error(f"Could not load LSTM model: {exc}")
    return _lstm_model


def _load_xgb():
    global _xgb_model
    if _xgb_model is None:
        try:
            _xgb_model = joblib.load(XGB_PATH)
            logger.info(f"XGBoost model loaded from {XGB_PATH}")
        except Exception as exc:
            logger.error(f"Could not load XGBoost model: {exc}")
    return _xgb_model


# ── Individual predictors ─────────────────────────────────────────────────────

def predict_lstm(X: np.ndarray) -> np.ndarray:
    """
    X : (N, window, n_features) — sequences from build_sequences()
    Returns probability of UP move per sample.
    """
    model = _load_lstm()
    if model is None:
        return np.full(len(X), 0.5)
    proba = model.predict(X, verbose=0).flatten()
    return proba


def predict_xgboost(X: np.ndarray) -> np.ndarray:
    """
    X : (N, n_features) — flat feature rows from build_flat()
    Returns probability of UP move per sample.
    """
    model = _load_xgb()
    if model is None:
        return np.full(len(X), 0.5)
    return model.predict_proba(X)[:, 1]


# ── Ensemble ──────────────────────────────────────────────────────────────────

def predict_ensemble(
    X_seq: np.ndarray,
    X_flat: np.ndarray,
    lstm_weight: float  = 0.5,
    xgb_weight: float   = 0.5,
) -> np.ndarray:
    """
    Weighted average of LSTM and XGBoost probabilities.

    Parameters
    ----------
    X_seq  : input for LSTM (3-D)
    X_flat : input for XGBoost (2-D, same # of samples as X_seq)
    """
    assert len(X_seq) == len(X_flat), "Sample count mismatch between sequence and flat inputs."
    p_lstm = predict_lstm(X_seq)
    p_xgb  = predict_xgboost(X_flat)
    return lstm_weight * p_lstm + xgb_weight * p_xgb


# ── Signal converter ──────────────────────────────────────────────────────────

def get_signal(
    prob: float,
    buy_threshold: float  = 0.60,
    sell_threshold: float = 0.40,
) -> Literal["BUY", "SELL", "HOLD"]:
    """
    Convert a probability into a trading signal.
    prob > buy_threshold  → BUY
    prob < sell_threshold → SELL
    otherwise             → HOLD
    """
    if prob > buy_threshold:
        return "BUY"
    if prob < sell_threshold:
        return "SELL"
    return "HOLD"


# ── One-shot convenience ──────────────────────────────────────────────────────

def predict_latest(
    df_scaled,
    window: int = 60,
    buy_threshold: float  = 0.60,
    sell_threshold: float = 0.40,
) -> dict:
    """
    Given a pre-scaled DataFrame, build the last sequence/row and predict.
    Returns {"lstm_prob", "xgb_prob", "ensemble_prob", "signal"}.
    """
    from data.preprocess import build_sequences, build_flat, get_feature_cols

    X_seq,  _ = build_sequences(df_scaled, window)
    X_flat, _ = build_flat(df_scaled)

    # Use only the last sample
    p_lstm  = predict_lstm(X_seq[-1:]).item()
    p_xgb   = predict_xgboost(X_flat[-1:]).item()
    p_ens   = 0.5 * p_lstm + 0.5 * p_xgb
    signal  = get_signal(p_ens, buy_threshold, sell_threshold)

    logger.info(f"LSTM: {p_lstm:.3f} | XGB: {p_xgb:.3f} | Ensemble: {p_ens:.3f} → {signal}")
    return {
        "lstm_prob"     : round(p_lstm, 4),
        "xgb_prob"      : round(p_xgb, 4),
        "ensemble_prob" : round(p_ens, 4),
        "signal"        : signal,
    }
