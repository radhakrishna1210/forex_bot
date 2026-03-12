"""
config.py — Centralised settings loaded from .env
All sensitive values live in .env — never hard-code them here.
"""

import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # ── MetaTrader 5 ──────────────────────────────────────────────────────────
    MT5_LOGIN    : int  = int(os.getenv("MT5_LOGIN",    "0"))
    MT5_PASSWORD : str  = os.getenv("MT5_PASSWORD",    "")
    MT5_SERVER   : str  = os.getenv("MT5_SERVER",      "MetaQuotes-Demo")

    # ── Trading pairs & timeframe ─────────────────────────────────────────────
    TRADING_PAIRS     : list[str] = os.getenv("TRADING_PAIRS", "EURUSD,GBPUSD,USDJPY").split(",")
    TIMEFRAME         : str       = os.getenv("TIMEFRAME",     "H1")   # M1 M5 M15 H1 H4 D1
    POLL_INTERVAL_SECONDS: int    = int(os.getenv("POLL_INTERVAL_SECONDS", "3600"))

    # ── ML model settings ─────────────────────────────────────────────────────
    LSTM_WINDOW       : int   = int(os.getenv("LSTM_WINDOW",        "60"))
    ML_BUY_THRESHOLD  : float = float(os.getenv("ML_BUY_THRESHOLD",  "0.60"))
    ML_SELL_THRESHOLD : float = float(os.getenv("ML_SELL_THRESHOLD", "0.40"))

    # ── Risk management ───────────────────────────────────────────────────────
    MAX_RISK_PER_TRADE_PCT : float = float(os.getenv("MAX_RISK_PER_TRADE_PCT", "1.0"))
    MAX_OPEN_TRADES        : int   = int(os.getenv("MAX_OPEN_TRADES",          "5"))
    MAX_DAILY_LOSS_PCT     : float = float(os.getenv("MAX_DAILY_LOSS_PCT",     "3.0"))
    ATR_SL_MULTIPLIER      : float = float(os.getenv("ATR_SL_MULTIPLIER",      "1.5"))
    ATR_TP_MULTIPLIER      : float = float(os.getenv("ATR_TP_MULTIPLIER",      "2.5"))
    ATR_VOL_BARS           : int   = int(os.getenv("ATR_VOL_BARS",             "50"))

    # ── Telegram ──────────────────────────────────────────────────────────────
    TELEGRAM_BOT_TOKEN : str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID   : str = os.getenv("TELEGRAM_CHAT_ID",   "")

    # ── Paper trading ─────────────────────────────────────────────────────────
    PAPER_MODE         : bool = os.getenv("PAPER_MODE", "False").lower() == "true"

    # ── Paths ─────────────────────────────────────────────────────────────────
    DB_PATH            : str = os.getenv("DB_PATH",   "data/forex_bot.db")
    LOG_FILE           : str = os.getenv("LOG_FILE",  "logs/bot.log")
    LOG_LEVEL          : str = os.getenv("LOG_LEVEL", "INFO")
    MODEL_SAVE_DIR     : str = os.getenv("MODEL_SAVE_DIR", "models/saved")
