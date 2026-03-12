"""
data/preprocess.py
──────────────────
Transforms raw OHLCV data into ML-ready feature matrices for LSTM training
and inference.

Pipeline
--------
1. Compute exactly 10 normalised features directly from OHLCV:
     returns       – 1-bar percentage price change
     hl_ratio      – (high - low) / close
     oc_ratio      – (close - open) / open
     rsi_norm      – RSI_14 / 100
     atr_norm      – ATR_14 / close
     bb_position   – where price sits inside Bollinger Band (clipped 0–1)
     ema_norm      – (EMA_20 / close) - 1  (deviation from fast EMA)
     macd_norm     – MACD line / ATR_14  (trend strength relative to volatility)
     macd_hist_norm– MACD histogram / ATR_14  (momentum relative to volatility)
     volume_norm   – volume / 20-bar rolling mean volume
2. Create 3-bar-ahead labels:
     price up ≥ 8 pips  →  BUY  ( 1)
     price down ≥ 8 pips → SELL (-1)
     flat               → HOLD ( 0)
3. Drop NaN rows; last LABEL_LOOKAHEAD rows have no future label → dropped
4. Fit MinMaxScaler on training rows (first 80% of rows) only
5. Scale the full dataset, build ALL sliding-window sequences, then split 80/20
6. This avoids losing `window` samples at the test boundary
"""

import logging
import sys
from pathlib import Path
from typing import Tuple

# Ensure project root is on sys.path when this file is run directly as a script
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import joblib
import numpy as np
import pandas as pd
import ta
from sklearn.preprocessing import MinMaxScaler

logger = logging.getLogger(__name__)

SCALER_PATH = Path("models/saved/scaler.pkl")

DEFAULT_PIP_SIZE     = 0.0001   # non-JPY pairs
JPY_PIP_SIZE         = 0.01
LABEL_PIP_THRESHOLD  = 8        # pips required for a directional label (lower = more BUY/SELL labels)
LABEL_LOOKAHEAD      = 3        # bars ahead used for labelling

# Exactly 10 features — in the order the scaler and LSTM expect them
FEATURE_COLS: list[str] = [
    "returns",
    "hl_ratio",
    "oc_ratio",
    "rsi_norm",
    "atr_norm",
    "bb_position",
    "ema_norm",
    "macd_norm",
    "macd_hist_norm",
    "volume_norm",
]


# ── Internal feature builder ──────────────────────────────────────────────────

def _compute_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute all 10 features from raw OHLCV without importing add_indicators.
    Using only small-lookback indicators (max ~34 bars) to preserve data rows.
    """
    out = df.copy()

    # 1-bar return
    out["returns"]  = out["close"].pct_change(1)

    # Price structure ratios
    out["hl_ratio"] = (out["high"] - out["low"]) / out["close"]
    out["oc_ratio"] = (out["close"] - out["open"]) / out["open"]

    # RSI / 100
    out["rsi_norm"] = ta.momentum.rsi(out["close"], window=14) / 100.0

    # ATR normalised by close
    atr14 = ta.volatility.average_true_range(
        out["high"], out["low"], out["close"], window=14
    )
    out["atr_norm"] = atr14 / out["close"]

    # Bollinger Band position (0 = at lower band, 1 = at upper band)
    bb        = ta.volatility.BollingerBands(out["close"], window=20, window_dev=2)
    bb_range  = bb.bollinger_hband() - bb.bollinger_lband()
    out["bb_position"] = (
        (out["close"] - bb.bollinger_lband()) / bb_range.replace(0, np.nan)
    ).clip(0.0, 1.0)

    # EMA_20 deviation — how far price is from its 20-bar EMA
    ema20           = ta.trend.ema_indicator(out["close"], window=20)
    out["ema_norm"] = (ema20 / out["close"]) - 1.0

    # MACD components normalised by ATR
    macd                   = ta.trend.MACD(out["close"], window_slow=26, window_fast=12, window_sign=9)
    atr_safe               = atr14.replace(0, np.nan)
    out["macd_norm"]       = macd.macd()      / atr_safe   # MACD line / ATR
    out["macd_hist_norm"]  = macd.macd_diff() / atr_safe   # histogram / ATR

    # Volume relative to 20-bar rolling mean (scale-independent)
    vol_mean             = out["volume"].rolling(20).mean()
    out["volume_norm"]   = out["volume"] / vol_mean.replace(0, np.nan)

    return out


# ── Feature engineering + labelling ──────────────────────────────────────────

def engineer_features(df: pd.DataFrame, pip_size: float = DEFAULT_PIP_SIZE) -> pd.DataFrame:
    """
    Compute 10 features and attach a 3-bar-ahead directional label.

    Parameters
    ----------
    df       : raw OHLCV DataFrame (columns: open, high, low, close, volume)
    pip_size : 0.0001 for most pairs, 0.01 for JPY pairs

    Returns
    -------
    DataFrame with FEATURE_COLS + 'label'; NaN rows dropped.
    """
    out = _compute_features(df)

    # 3-bar-ahead label — initialised NaN so last LABEL_LOOKAHEAD rows are
    # removed by dropna() instead of silently receiving a HOLD label.
    future_close = out["close"].shift(-LABEL_LOOKAHEAD)
    pip_change   = (future_close - out["close"]) / pip_size

    out["label"] = np.nan
    out.loc[pip_change >=  LABEL_PIP_THRESHOLD, "label"] =  1   # BUY
    out.loc[pip_change <= -LABEL_PIP_THRESHOLD, "label"] = -1   # SELL
    out.loc[
        (pip_change > -LABEL_PIP_THRESHOLD) & (pip_change < LABEL_PIP_THRESHOLD),
        "label",
    ] = 0   # HOLD

    out.dropna(inplace=True)
    return out


# ── Train / test split ────────────────────────────────────────────────────────

def train_test_split(
    df: pd.DataFrame,
    test_ratio: float = 0.20,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Chronological 80 / 20 split — no random shuffling (time-series safe).

    Returns
    -------
    train_df, test_df
    """
    n       = len(df)
    n_train = int(n * (1.0 - test_ratio))
    train   = df.iloc[:n_train]
    test    = df.iloc[n_train:]
    logger.info(f"Split — train: {len(train)} bars | test: {len(test)} bars")
    return train, test


# ── Scaling ───────────────────────────────────────────────────────────────────

def fit_scaler(train_df: pd.DataFrame) -> MinMaxScaler:
    """Fit a MinMaxScaler on the training set feature columns and persist it."""
    cols   = [c for c in FEATURE_COLS if c in train_df.columns]
    scaler = MinMaxScaler()
    scaler.fit(train_df[cols])
    SCALER_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(scaler, SCALER_PATH)
    logger.info(f"Scaler fitted on {len(cols)} features and saved → {SCALER_PATH}")
    return scaler


def load_scaler() -> MinMaxScaler:
    """Load the persisted scaler (must have been fitted first)."""
    if not SCALER_PATH.exists():
        raise FileNotFoundError(f"No scaler at {SCALER_PATH}. Run training first.")
    return joblib.load(SCALER_PATH)


def scale(df: pd.DataFrame, scaler: MinMaxScaler) -> pd.DataFrame:
    """Apply a fitted scaler to the feature columns; preserve the label column."""
    cols   = [c for c in FEATURE_COLS if c in df.columns]
    scaled = scaler.transform(df[cols])
    result = pd.DataFrame(scaled, columns=cols, index=df.index)
    if "label" in df.columns:
        result["label"] = df["label"].values
    return result


# ── Sequence builder (LSTM) ───────────────────────────────────────────────────

def build_sequences(
    df: pd.DataFrame,
    window: int = 60,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Slide a window of `window` bars over the scaled DataFrame.

    Returns
    -------
    X : shape (N, window, n_features)  — float32
    y : shape (N,)                     — int32, values in {-1, 0, 1}
    """
    feat_cols = [c for c in FEATURE_COLS if c in df.columns]
    data      = df[feat_cols].values
    labels    = df["label"].values

    X_list, y_list = [], []
    for i in range(len(data) - window):
        X_list.append(data[i : i + window])
        y_list.append(labels[i + window])

    X = np.array(X_list, dtype=np.float32)
    y = np.array(y_list, dtype=np.int32)
    logger.info(
        f"Sequences built — X: {X.shape}, y: {y.shape} | "
        f"BUY: {(y==1).sum()}  SELL: {(y==-1).sum()}  HOLD: {(y==0).sum()}"
    )
    return X, y


# ── Flat feature matrix (XGBoost / gradient boosting) ────────────────────────

def build_flat(df: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
    """Return a flat (N, n_features) matrix and labels for tree-based models."""
    feat_cols = [c for c in FEATURE_COLS if c in df.columns]
    X = df[feat_cols].values.astype(np.float32)
    y = df["label"].values.astype(np.int32)
    logger.info(f"Flat matrix built — X: {X.shape}, y: {y.shape}")
    return X, y


# ── Full pipeline (convenience wrappers) ──────────────────────────────────────

def prepare_lstm(
    df: pd.DataFrame,
    window: int = 60,
    test_ratio: float = 0.20,
    pip_size: float = DEFAULT_PIP_SIZE,
) -> Tuple[Tuple, Tuple, MinMaxScaler]:
    """
    End-to-end pipeline: engineer → scale → build ALL sequences → split 80/20.

    Building sequences before splitting ensures no samples are lost at the
    train/test boundary (avoids discarding the first `window` test rows).
    The scaler is still fitted only on the first 80% of rows to prevent leakage.

    Returns
    -------
    (X_train, y_train), (X_test, y_test), scaler
    """
    df_feat = engineer_features(df, pip_size=pip_size)

    # Fit scaler on training rows only (no leakage)
    n_rows       = len(df_feat)
    n_train_rows = int(n_rows * (1.0 - test_ratio))
    scaler       = fit_scaler(df_feat.iloc[:n_train_rows])

    # Scale the full dataset with the training-fitted scaler
    df_sc = scale(df_feat, scaler)

    # Build ALL sequences from the full scaled dataset
    X, y = build_sequences(df_sc, window)

    # Split sequences 80/20 chronologically
    n_seq       = len(X)
    n_train_seq = int(n_seq * (1.0 - test_ratio))
    X_tr, y_tr  = X[:n_train_seq], y[:n_train_seq]
    X_te, y_te  = X[n_train_seq:], y[n_train_seq:]

    print(f"\nShapes after pipeline:")
    print(f"  X_train: {X_tr.shape}  y_train: {y_tr.shape}")
    print(f"  X_test : {X_te.shape}  y_test : {y_te.shape}")
    print(f"  Train labels — BUY: {(y_tr==1).sum()}  SELL: {(y_tr==-1).sum()}  HOLD: {(y_tr==0).sum()}")
    print(f"  Test  labels — BUY: {(y_te==1).sum()}  SELL: {(y_te==-1).sum()}  HOLD: {(y_te==0).sum()}")

    return (X_tr, y_tr), (X_te, y_te), scaler


def prepare_xgboost(
    df: pd.DataFrame,
    test_ratio: float = 0.20,
    pip_size: float = DEFAULT_PIP_SIZE,
) -> Tuple[Tuple, Tuple, MinMaxScaler]:
    """
    End-to-end pipeline: engineer → split → scale → flat matrix.

    Returns
    -------
    (X_train, y_train), (X_test, y_test), scaler
    """
    df_feat     = engineer_features(df, pip_size=pip_size)
    train, test = train_test_split(df_feat, test_ratio=test_ratio)
    scaler      = fit_scaler(train)
    train_sc    = scale(train, scaler)
    test_sc     = scale(test,  scaler)
    X_tr, y_tr  = build_flat(train_sc)
    X_te, y_te  = build_flat(test_sc)
    return (X_tr, y_tr), (X_te, y_te), scaler


# ── Quick smoke-test ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    csv_path = Path(__file__).resolve().parent / "EURUSD_H1_2000bars.csv"
    if not csv_path.exists():
        print(f"Data file not found: {csv_path}\nRun data/fetch_data.py first.")
    else:
        raw = pd.read_csv(csv_path, index_col="time", parse_dates=True)
        print(f"Raw shape: {raw.shape}")

        (X_tr, y_tr), (X_te, y_te), scaler = prepare_lstm(raw)

        print(f"\nScaler saved → {SCALER_PATH}")
