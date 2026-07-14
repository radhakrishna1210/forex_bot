"""
config.py — Centralised settings loaded from .env + dynamic mode config
All sensitive values live in .env — never hard-code them here.
Trading mode (SWING vs INTRADAY) loaded from trading_mode.json
"""

import os
from dotenv import load_dotenv
from mode_config import get_mode_config, get_current_mode

load_dotenv()


class Config:
    # ── MetaTrader 5 ──────────────────────────────────────────────────────────
    MT5_LOGIN    : int  = int(os.getenv("MT5_LOGIN",    "0"))
    MT5_PASSWORD : str  = os.getenv("MT5_PASSWORD",    "")
    MT5_SERVER   : str  = os.getenv("MT5_SERVER",      "MetaQuotes-Demo")

    # ── Trading Mode System (SWING vs INTRADAY) ──────────────────────────────
    # Mode loaded from trading_mode.json, can be changed via API
    _mode_config = get_mode_config()
    TRADING_MODE      : str       = _mode_config.get("mode", "SWING")
    TIMEFRAME         : str       = _mode_config.get("timeframe", "H1")
    SIGNAL_MODEL      : str       = _mode_config.get("signal_model", "swing")

    # ── Trading pairs & polling ─────────────────────────────────────────────
    TRADING_PAIRS     : list[str] = _mode_config.get("trading_pairs", ["EURUSD", "GBPUSD"]).copy()
    POLL_INTERVAL_SECONDS: int    = int(os.getenv("POLL_INTERVAL_SECONDS", "3600"))

    # ── ML model settings ─────────────────────────────────────────────────────
    LSTM_WINDOW       : int   = int(os.getenv("LSTM_WINDOW",        "60"))
    ML_BUY_THRESHOLD  : float = float(os.getenv("ML_BUY_THRESHOLD",  "0.60"))
    ML_SELL_THRESHOLD : float = float(os.getenv("ML_SELL_THRESHOLD", "0.40"))

    # ── Risk management (mode-specific from trading_mode.json) ────────────────
    MAX_RISK_PER_TRADE_PCT : float = float(_mode_config.get("risk_per_trade_pct", 1.0))
    MAX_OPEN_TRADES        : int   = int(_mode_config.get("max_open_trades", 5))
    MAX_DAILY_LOSS_PCT     : float = float(_mode_config.get("max_daily_loss_pct", 3.0))
    ATR_SL_MULTIPLIER      : float = float(_mode_config.get("atr_sl_multiplier", 1.5))
    ATR_TP_MULTIPLIER      : float = float(_mode_config.get("atr_tp_multiplier", 2.5))
    ATR_VOL_BARS           : int   = int(_mode_config.get("atr_vol_bars", 50))

    # ── News & AI Sentiment ───────────────────────────────────────────────────
    FINNHUB_API_KEY    : str = os.getenv("FINNHUB_API_KEY",    "")
    GEMINI_API_KEY     : str = os.getenv("GEMINI_API_KEY",     "")
    # When you get your Anthropic key, add: ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

    # ── Telegram ──────────────────────────────────────────────────────────────
    TELEGRAM_BOT_TOKEN : str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID   : str = os.getenv("TELEGRAM_CHAT_ID",   "")

    # ── Intraday-specific parameters ──────────────────────────────────────────
    # Only used when TRADING_MODE == "INTRADAY"
    STOCHASTIC_WINDOW  : int   = int(_mode_config.get("stochastic_window", 14))
    STOCHASTIC_BUY     : int   = int(_mode_config.get("stochastic_buy_level", 20))
    STOCHASTIC_SELL    : int   = int(_mode_config.get("stochastic_sell_level", 80))
    CCI_WINDOW         : int   = int(_mode_config.get("cci_window", 20))
    CCI_BUY_LEVEL      : int   = int(_mode_config.get("cci_buy_level", -100))
    CCI_SELL_LEVEL     : int   = int(_mode_config.get("cci_sell_level", 100))
    MOMENTUM_WINDOW    : int   = int(_mode_config.get("momentum_window", 12))
    VOLUME_MIN_RATIO   : float = float(_mode_config.get("volume_min_ratio", 0.8))
    VOLUME_MAX_RATIO   : float = float(_mode_config.get("volume_max_ratio", 1.2))

    # ── Paper trading ─────────────────────────────────────────────────────────
    PAPER_MODE         : bool = _mode_config.get("paper_mode", False)

    # ── Paths ─────────────────────────────────────────────────────────────────
    DB_PATH            : str = os.getenv("DB_PATH",   "data/forex_bot.db")
    LOG_FILE           : str = os.getenv("LOG_FILE",  "logs/bot.log")
    LOG_LEVEL          : str = os.getenv("LOG_LEVEL", "INFO")
    MODEL_SAVE_DIR     : str = os.getenv("MODEL_SAVE_DIR", "models/saved")

    # ── Info ────────────────────────────────────────────────────────────────────
    @classmethod
    def print_mode_info(cls):
        """Print current trading mode information."""
        print(f"\n{'='*60}")
        print(f"TRADING MODE: {cls.TRADING_MODE}")
        print(f"TIMEFRAME: {cls.TIMEFRAME}")
        print(f"SIGNAL MODEL: {cls.SIGNAL_MODEL}")
        print(f"RISK/TRADE: {cls.MAX_RISK_PER_TRADE_PCT}%")
        print(f"SL MULT: {cls.ATR_SL_MULTIPLIER}x | TP MULT: {cls.ATR_TP_MULTIPLIER}x")
        print(f"{'='*60}\n")
