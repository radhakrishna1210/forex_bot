"""
models/train_xgboost.py
────────────────────────
Trains an XGBoost classifier for binary direction prediction.
Performs Optuna hyperparameter search (optional) and saves the best model.

Usage
-----
    python -m models.train_xgboost --symbol EURUSD --tf H1 --bars 5000
    python -m models.train_xgboost --symbol EURUSD --tf H1 --tune --n-trials 50
"""

import argparse
import logging
from pathlib import Path

import joblib
import numpy as np
from sklearn.metrics import accuracy_score, roc_auc_score, classification_report

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

SAVE_DIR  = Path("models/saved")
SAVE_DIR.mkdir(parents=True, exist_ok=True)
MODEL_PATH = SAVE_DIR / "xgboost_model.pkl"

try:
    import xgboost as xgb
    XGB_AVAILABLE = True
except ImportError:
    XGB_AVAILABLE = False
    logger.warning("xgboost not installed.")

try:
    import optuna
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    OPTUNA_AVAILABLE = True
except ImportError:
    OPTUNA_AVAILABLE = False


# ── Default hyperparameters ───────────────────────────────────────────────────

DEFAULT_PARAMS = {
    "objective"        : "binary:logistic",
    "eval_metric"      : ["logloss", "auc"],
    "n_estimators"     : 500,
    "learning_rate"    : 0.05,
    "max_depth"        : 6,
    "subsample"        : 0.8,
    "colsample_bytree" : 0.8,
    "min_child_weight" : 5,
    "gamma"            : 0.1,
    "reg_alpha"        : 0.1,
    "reg_lambda"       : 1.0,
    "use_label_encoder": False,
    "random_state"     : 42,
    "early_stopping_rounds": 30,
    "verbosity"        : 0,
}


# ── Training ──────────────────────────────────────────────────────────────────

def train(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    params: dict = None,
) -> "xgb.XGBClassifier":
    if not XGB_AVAILABLE:
        raise RuntimeError("xgboost is required.")

    p = {**DEFAULT_PARAMS, **(params or {})}

    model = xgb.XGBClassifier(**p)
    model.fit(
        X_train, y_train,
        eval_set=[(X_val, y_val)],
        verbose=False,
    )

    preds = model.predict(X_val)
    proba = model.predict_proba(X_val)[:, 1]
    logger.info(f"Val  Acc : {accuracy_score(y_val, preds):.4f}")
    logger.info(f"Val  AUC : {roc_auc_score(y_val, proba):.4f}")
    logger.info("\n" + classification_report(y_val, preds, target_names=["DOWN", "UP"]))

    joblib.dump(model, MODEL_PATH)
    logger.info(f"Model saved → {MODEL_PATH}")
    return model


# ── Optuna hyperparameter search ──────────────────────────────────────────────

def tune(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    n_trials: int = 50,
) -> dict:
    if not OPTUNA_AVAILABLE:
        raise RuntimeError("optuna not installed. Run: pip install optuna")

    def objective(trial):
        params = {
            "objective"            : "binary:logistic",
            "eval_metric"          : "auc",
            "n_estimators"         : trial.suggest_int("n_estimators", 100, 1000),
            "learning_rate"        : trial.suggest_float("learning_rate", 1e-3, 0.3, log=True),
            "max_depth"            : trial.suggest_int("max_depth", 3, 10),
            "subsample"            : trial.suggest_float("subsample", 0.5, 1.0),
            "colsample_bytree"     : trial.suggest_float("colsample_bytree", 0.5, 1.0),
            "min_child_weight"     : trial.suggest_int("min_child_weight", 1, 20),
            "gamma"                : trial.suggest_float("gamma", 0, 1),
            "reg_alpha"            : trial.suggest_float("reg_alpha", 1e-4, 10, log=True),
            "reg_lambda"           : trial.suggest_float("reg_lambda", 1e-4, 10, log=True),
            "use_label_encoder"    : False,
            "early_stopping_rounds": 20,
            "verbosity"            : 0,
            "random_state"         : 42,
        }
        m = xgb.XGBClassifier(**params)
        m.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=False)
        return roc_auc_score(y_val, m.predict_proba(X_val)[:, 1])

    study = optuna.create_study(direction="maximize")
    study.optimize(objective, n_trials=n_trials, show_progress_bar=True)
    logger.info(f"Best trial AUC: {study.best_value:.4f}")
    logger.info(f"Best params   : {study.best_params}")
    return study.best_params


# ── CLI ───────────────────────────────────────────────────────────────────────

def parse_args():
    p = argparse.ArgumentParser(description="Train XGBoost model")
    p.add_argument("--symbol",   default="EURUSD")
    p.add_argument("--tf",       default="H1")
    p.add_argument("--bars",     type=int, default=5000)
    p.add_argument("--tune",     action="store_true", help="Run Optuna HPO first")
    p.add_argument("--n-trials", type=int, default=50)
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()

    from config import Config
    from data.fetch_data import fetch_candles
    from data.preprocess import prepare_xgboost

    config = Config()
    df     = fetch_candles(args.symbol, args.tf, n_bars=args.bars, use_cache=True)
    (Xtr, ytr), (Xva, yva), (Xte, yte), _ = prepare_xgboost(df)

    best_params = None
    if args.tune:
        best_params = tune(Xtr, ytr, Xva, yva, n_trials=args.n_trials)

    model = train(Xtr, ytr, Xva, yva, params=best_params)

    # Final test evaluation
    preds = model.predict(Xte)
    proba = model.predict_proba(Xte)[:, 1]
    logger.info(f"Test Acc : {accuracy_score(yte, preds):.4f}")
    logger.info(f"Test AUC : {roc_auc_score(yte, proba):.4f}")
