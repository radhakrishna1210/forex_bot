"""
models/train_lstm.py
─────────────────────
Trains a stacked LSTM for 3-class direction prediction: SELL / HOLD / BUY.

Architecture
------------
  LSTM(64,  L2)  + Dropout(0.40)
  LSTM(32,  L2)  + Dropout(0.40)
  Dense(32, relu)
  Dense(3, softmax)          ← SELL=0  HOLD=1  BUY=2

Labels from preprocess.py use {-1, 0, 1}; they are remapped to {0, 1, 2}
before training so Keras can treat them as integer class indices.
Class weights are computed automatically to handle HOLD dominance.

Usage
-----
    python models/train_lstm.py
    python models/train_lstm.py --bars 5000 --epochs 100
"""

import argparse
import logging
import sys
from pathlib import Path

import numpy as np
from sklearn.utils.class_weight import compute_class_weight

# ── Ensure project root is on sys.path ───────────────────────────────────────
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

SAVE_DIR   = Path("models/saved")
SAVE_DIR.mkdir(parents=True, exist_ok=True)
MODEL_PATH = SAVE_DIR / "lstm_model.h5"

WINDOW    = 60   # LSTM lookback window (candles)

# Label mapping: preprocess uses {-1, 0, 1} → Keras needs {0, 1, 2}
LABEL_MAP = {-1: 0, 0: 1, 1: 2}   # SELL=0, HOLD=1, BUY=2
N_CLASSES  = 3

try:
    import tensorflow as tf
    from tensorflow.keras import Input, Model, regularizers
    from tensorflow.keras.callbacks import EarlyStopping, ModelCheckpoint, ReduceLROnPlateau
    from tensorflow.keras.layers import LSTM, Dense, Dropout
    TF_AVAILABLE = True
except ImportError:
    TF_AVAILABLE = False
    logger.warning("TensorFlow not installed – LSTM trainer will not run.")


# ── Data loading ──────────────────────────────────────────────────────────────

def load_data(symbol: str = "EURUSD", n_bars: int = 5000) -> "pd.DataFrame":
    """
    Load OHLCV data.  Tries MT5 first (saves a fresh CSV), then falls back
    to the largest existing CSV in data/.
    """
    import pandas as pd

    # Try MT5 live fetch
    try:
        import MetaTrader5 as mt5
        from config import Config
        config = Config()
        if mt5.initialize() and mt5.login(config.MT5_LOGIN, config.MT5_PASSWORD, config.MT5_SERVER):
            if mt5.symbol_select(symbol, True):
                rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_H1, 0, n_bars)
                mt5.shutdown()
                if rates is not None and len(rates):
                    df = pd.DataFrame(rates)
                    df["time"] = pd.to_datetime(df["time"], unit="s")
                    df = df[["time", "open", "high", "low", "close", "tick_volume"]].rename(
                        columns={"tick_volume": "volume"}
                    )
                    df.set_index("time", inplace=True)
                    out_path = Path(f"data/{symbol}_H1_{n_bars}bars.csv")
                    df.to_csv(out_path)
                    logger.info(f"Fetched {len(df)} bars from MT5 → saved to {out_path}")
                    return df
    except Exception as exc:
        logger.warning(f"MT5 fetch failed ({exc}) — falling back to CSV.")

    # Fall back to cached CSVs, largest first
    for n in [n_bars, 5000, 2000, 1000]:
        path = Path(f"data/{symbol}_H1_{n}bars.csv")
        if path.exists():
            df = pd.read_csv(path, index_col="time", parse_dates=True)
            logger.info(f"Loaded {len(df)} bars from {path}")
            return df

    raise FileNotFoundError(
        f"No data file found for {symbol}. Run  python data/fetch_data.py  first."
    )


# ── Label remapping ───────────────────────────────────────────────────────────

def remap_labels(y: np.ndarray) -> np.ndarray:
    """Convert {-1, 0, 1} labels to {0, 1, 2} for sparse_categorical_crossentropy."""
    out = np.empty_like(y, dtype=np.int32)
    for src, dst in LABEL_MAP.items():
        out[y == src] = dst
    return out


# ── Model architecture ────────────────────────────────────────────────────────

def build_lstm(input_shape: tuple, dropout: float = 0.40, l2: float = 1e-4) -> "tf.keras.Model":
    """
    Compact stacked LSTM with L2 regularization and dropout.

    Parameters
    ----------
    input_shape : (window_size, n_features)  e.g. (30, 10)
    dropout     : fraction of units to drop after each LSTM layer (0.40)
    l2          : L2 weight-decay applied inside both LSTM layers
    """
    reg = regularizers.l2(l2)

    inp = Input(shape=input_shape, name="input")

    x = LSTM(64, return_sequences=True,  kernel_regularizer=reg, name="lstm_1")(inp)
    x = Dropout(dropout, name="drop_1")(x)

    x = LSTM(32, return_sequences=False, kernel_regularizer=reg, name="lstm_2")(x)
    x = Dropout(dropout, name="drop_2")(x)

    x   = Dense(32, activation="relu", name="dense")(x)
    out = Dense(N_CLASSES, activation="softmax", name="output")(x)

    model = Model(inputs=inp, outputs=out, name="forex_lstm")
    model.compile(
        optimizer="adam",
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    model.summary(print_fn=logger.info)
    return model


# ── Training ──────────────────────────────────────────────────────────────────

def train(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_test: np.ndarray,
    y_test: np.ndarray,
    epochs: int     = 100,
    batch_size: int = 32,
    dropout: float  = 0.40,
    l2: float       = 1e-4,
    patience: int   = 15,
) -> "tf.keras.Model":
    """
    Train the LSTM with class-balanced weights and save the best checkpoint.
    Labels must be in {-1, 0, 1}; remapped to {0, 1, 2} internally.
    """
    if not TF_AVAILABLE:
        raise RuntimeError("TensorFlow is required. Run: pip install tensorflow")

    y_tr = remap_labels(y_train)
    y_te = remap_labels(y_test)

    # ── Label distribution ────────────────────────────────────────────────────
    for split_name, y_orig in [("Train", y_train), ("Test", y_test)]:
        logger.info(
            f"{split_name} labels — "
            f"SELL({(y_orig==-1).sum()})  HOLD({(y_orig==0).sum()})  BUY({(y_orig==1).sum()})"
        )

    # ── Class weights ─────────────────────────────────────────────────────────
    classes      = np.array([0, 1, 2])
    raw_w        = compute_class_weight("balanced", classes=classes, y=y_tr)
    class_weight = {int(c): float(w) for c, w in zip(classes, raw_w)}
    logger.info(
        f"Class weights — SELL={class_weight[0]:.3f}  "
        f"HOLD={class_weight[1]:.3f}  BUY={class_weight[2]:.3f}"
    )

    model = build_lstm(input_shape=X_train.shape[1:], dropout=dropout, l2=l2)

    callbacks = [
        EarlyStopping(
            monitor="val_accuracy",
            patience=patience,
            restore_best_weights=True,
            verbose=1,
        ),
        ModelCheckpoint(
            str(MODEL_PATH),
            monitor="val_accuracy",
            save_best_only=True,
            verbose=1,
        ),
        ReduceLROnPlateau(
            monitor="val_loss",
            factor=0.5,
            patience=5,
            min_lr=1e-6,
            verbose=1,
        ),
    ]

    logger.info(
        f"Training on {len(X_train)} samples | "
        f"validating on {len(X_test)} | "
        f"window={X_train.shape[1]} | features={X_train.shape[2]} | "
        f"epochs={epochs} | batch={batch_size}"
    )

    history = model.fit(
        X_train, y_tr,
        validation_data=(X_test, y_te),
        epochs=epochs,
        batch_size=batch_size,
        class_weight=class_weight,
        callbacks=callbacks,
        verbose=1,
    )

    best_val_acc = max(history.history["val_accuracy"])
    logger.info(f"Best val accuracy: {best_val_acc:.4f}")
    logger.info(f"Model saved → {MODEL_PATH}")
    return model


# ── CLI ───────────────────────────────────────────────────────────────────────

def parse_args():
    p = argparse.ArgumentParser(description="Train 3-class LSTM model")
    p.add_argument("--symbol",   default="EURUSD")
    p.add_argument("--bars",     type=int,   default=5000)
    p.add_argument("--window",   type=int,   default=WINDOW)
    p.add_argument("--epochs",   type=int,   default=100)
    p.add_argument("--batch",    type=int,   default=32)
    p.add_argument("--dropout",  type=float, default=0.40)
    p.add_argument("--l2",       type=float, default=1e-4)
    p.add_argument("--patience", type=int,   default=15)
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()

    import pandas as pd
    from data.preprocess import prepare_lstm

    df = load_data(symbol=args.symbol, n_bars=args.bars)

    (X_tr, y_tr), (X_te, y_te), _ = prepare_lstm(df, window=args.window)

    logger.info(f"X_train: {X_tr.shape} | X_test: {X_te.shape}")

    model = train(
        X_tr, y_tr, X_te, y_te,
        epochs=args.epochs,
        batch_size=args.batch,
        dropout=args.dropout,
        l2=args.l2,
        patience=args.patience,
    )

    # ── Final evaluation ──────────────────────────────────────────────────────
    y_te_mapped = remap_labels(y_te)
    loss, acc   = model.evaluate(X_te, y_te_mapped, verbose=0)
    logger.info(f"Test accuracy : {acc:.4f}  ({acc*100:.1f}%)")
    logger.info(f"Test loss     : {loss:.4f}")

    if acc >= 0.55:
        logger.info("✅ Target accuracy (55%) achieved.")
    else:
        logger.warning(f"⚠️  Accuracy {acc*100:.1f}% below 55% target — consider more data or tuning.")
