"""
mode_config.py
════════════════════════════════════════════════════════════════
Dynamic trading mode configuration system

This module handles:
1. Loading current trading mode from file
2. Switching between SWING and INTRADAY modes
3. Applying mode-specific parameters
4. Providing mode-aware configuration

The mode can be changed via:
- API endpoint (/api/set-mode)
- Web UI toggle button
- Direct file edit (trading_mode.json)
"""

import json
import logging
from pathlib import Path
from typing import Dict, Any

logger = logging.getLogger(__name__)

# Path to mode configuration file
MODE_CONFIG_FILE = Path("trading_mode.json")


# ═══════════════════════════════════════════════════════════════════════════════
# DEFAULT CONFIGURATIONS FOR EACH MODE
# ═══════════════════════════════════════════════════════════════════════════════

SWING_MODE_CONFIG = {
    "mode": "SWING",
    "description": "Trend-following, 1-4 day trades on H1 timeframe",
    "timeframe": "H1",
    "timeframe_minutes": 60,
    "signal_model": "swing",

    # Risk parameters
    "atr_sl_multiplier": 1.5,
    "atr_tp_multiplier": 2.5,
    "max_bars_open": 100,  # Max hold time in bars (100 H1 = 4+ days)
    "risk_per_trade_pct": 1.0,

    # Trade frequency
    "signal_frequency": "hourly",
    "trades_per_week": "5-20",

    # Indicator settings
    "atr_vol_bars": 50,
    "rsi_buy_threshold": 35,
    "rsi_sell_threshold": 65,

    # Target metrics
    "target_win_rate": "60-65%",
    "target_accuracy": "60-65%",
}

INTRADAY_MODE_CONFIG = {
    "mode": "INTRADAY",
    "description": "Trend-pullback entries, same-day trades on M15 (validated on XAUUSD)",
    "timeframe": "M15",
    "timeframe_minutes": 15,
    "signal_model": "pullback",

    # XAUUSD only — the pullback model lost money on EURUSD in backtests.
    # Mode-specific pairs override the common list (see get_config merge order).
    "trading_pairs": ["XAUUSD"],

    # Risk parameters (validated config: 1:1 R:R at 1.0x ATR)
    "atr_sl_multiplier": 1.0,
    "atr_tp_multiplier": 1.0,
    "max_bars_open": 32,  # Max hold time in bars (32 M15 = 8 hours)
    "risk_per_trade_pct": 0.5,

    # Trade frequency
    "signal_frequency": "every_15min",
    "trades_per_day": "2-5",

    # Indicator settings (pullback model)
    "stochastic_window": 14,
    "stoch_pullback_threshold": 30,  # Buy dips below 30 in uptrend, sell rallies above 70 in downtrend

    # Measured metrics — from out-of-sample backtest on XAUUSD M15
    # (train 53.8% / test 52.5% win rate, +0.068R expectancy per trade)
    "target_win_rate": "52-56% (measured out-of-sample)",
    "target_accuracy": "52-56% (measured out-of-sample)",
}


# ═══════════════════════════════════════════════════════════════════════════════
# MASTER CONFIG PARAMETERS (Common to both modes)
# ═══════════════════════════════════════════════════════════════════════════════

COMMON_CONFIG = {
    "trading_pairs": ["EURUSD", "GBPUSD", "XAUUSD"],  # Or EUR/INR, GBP/INR for Zerodha
    "max_open_trades": 5,
    "max_daily_loss_pct": 3.0,
    "max_loss_streak": 4,
    "paper_mode": False,
}


# ═══════════════════════════════════════════════════════════════════════════════
# MODE MANAGER CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class ModeManager:
    """
    Manages trading mode configuration.

    Handles loading, switching, and applying mode-specific settings.
    """

    def __init__(self, default_mode: str = "SWING"):
        """
        Initialize mode manager.

        Parameters
        ----------
        default_mode : str
            Default mode if config file not found ("SWING" or "INTRADAY")
        """
        self.default_mode = default_mode
        self.current_mode = self._load_mode()

    def _load_mode(self) -> str:
        """
        Load current mode from file or use default.

        Returns
        -------
        str
            Current trading mode ("SWING" or "INTRADAY")
        """
        try:
            if MODE_CONFIG_FILE.exists():
                with open(MODE_CONFIG_FILE, "r") as f:
                    config = json.load(f)
                    mode = config.get("mode", self.default_mode)
                    logger.info(f"Mode loaded from file: {mode}")
                    return mode
        except Exception as exc:
            logger.warning(f"Could not load mode from file: {exc}. Using default: {self.default_mode}")

        return self.default_mode

    def get_current_mode(self) -> str:
        """
        Get current trading mode.

        Returns
        -------
        str
            "SWING" or "INTRADAY"
        """
        return self.current_mode

    def set_mode(self, mode: str) -> bool:
        """
        Change trading mode and save to file.

        Parameters
        ----------
        mode : str
            New mode ("SWING" or "INTRADAY")

        Returns
        -------
        bool
            True if successful, False otherwise
        """
        if mode not in ("SWING", "INTRADAY"):
            logger.error(f"Invalid mode: {mode}. Must be SWING or INTRADAY.")
            return False

        try:
            # Common defaults first, then mode-specific keys override them
            # (so INTRADAY can e.g. restrict trading_pairs to XAUUSD)
            config = COMMON_CONFIG.copy()
            if mode == "SWING":
                config.update(SWING_MODE_CONFIG)
            else:
                config.update(INTRADAY_MODE_CONFIG)

            # Save to file
            with open(MODE_CONFIG_FILE, "w") as f:
                json.dump(config, f, indent=2)

            self.current_mode = mode
            logger.info(f"Mode changed to: {mode}")
            return True

        except Exception as exc:
            logger.error(f"Error setting mode: {exc}")
            return False

    def get_config(self) -> Dict[str, Any]:
        """
        Get full configuration for current mode.

        Returns
        -------
        dict
            Configuration dictionary with all parameters
        """
        # Common defaults first, then mode-specific keys override them
        config = COMMON_CONFIG.copy()
        if self.current_mode == "SWING":
            config.update(SWING_MODE_CONFIG)
        else:
            config.update(INTRADAY_MODE_CONFIG)

        # Try to load from file (might have been updated)
        try:
            if MODE_CONFIG_FILE.exists():
                with open(MODE_CONFIG_FILE, "r") as f:
                    file_config = json.load(f)
                    # Override with file values (for manual edits)
                    config.update(file_config)
        except Exception as exc:
            logger.warning(f"Could not load file config: {exc}")

        return config

    def get_mode_info(self) -> Dict[str, Any]:
        """
        Get human-readable info about current mode.

        Returns
        -------
        dict
            Mode information
        """
        config = self.get_config()
        return {
            "mode": config.get("mode"),
            "description": config.get("description"),
            "timeframe": config.get("timeframe"),
            "signal_frequency": config.get("signal_frequency"),
            "max_bars_open": config.get("max_bars_open"),
            "risk_per_trade": config.get("risk_per_trade_pct"),
            "target_accuracy": config.get("target_accuracy"),
        }


# ═══════════════════════════════════════════════════════════════════════════════
# GLOBAL MODE MANAGER INSTANCE
# ═══════════════════════════════════════════════════════════════════════════════

_mode_manager = None


def get_mode_manager(default_mode: str = "SWING") -> ModeManager:
    """
    Get or create global mode manager instance.

    Parameters
    ----------
    default_mode : str
        Default mode for initialization

    Returns
    -------
    ModeManager
        Global mode manager instance
    """
    global _mode_manager

    if _mode_manager is None:
        _mode_manager = ModeManager(default_mode)

    return _mode_manager


# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════════

def get_current_mode() -> str:
    """Get current trading mode."""
    return get_mode_manager().get_current_mode()


def set_current_mode(mode: str) -> bool:
    """Set trading mode."""
    return get_mode_manager().set_mode(mode)


def get_mode_config() -> Dict[str, Any]:
    """Get configuration for current mode."""
    return get_mode_manager().get_config()


def get_mode_info() -> Dict[str, Any]:
    """Get info about current mode."""
    return get_mode_manager().get_mode_info()


def get_timeframe() -> str:
    """Get timeframe for current mode."""
    return get_mode_config().get("timeframe", "H1")


def get_signal_model() -> str:
    """Get signal model for current mode."""
    return get_mode_config().get("signal_model", "swing")


def get_risk_parameters() -> Dict[str, float]:
    """Get risk parameters for current mode."""
    config = get_mode_config()
    return {
        "atr_sl_multiplier": config.get("atr_sl_multiplier", 1.5),
        "atr_tp_multiplier": config.get("atr_tp_multiplier", 2.5),
        "risk_per_trade_pct": config.get("risk_per_trade_pct", 1.0),
        "max_bars_open": config.get("max_bars_open", 100),
    }


# ═══════════════════════════════════════════════════════════════════════════════
# INITIALIZATION & TEST
# ═══════════════════════════════════════════════════════════════════════════════

def initialize_mode_system(default_mode: str = "SWING"):
    """
    Initialize mode system with default mode.

    Call this in main.py at startup.

    Parameters
    ----------
    default_mode : str
        Default mode ("SWING" or "INTRADAY")
    """
    manager = get_mode_manager(default_mode)
    logger.info(f"Mode system initialized. Current mode: {manager.get_current_mode()}")


def print_mode_status():
    """Print current mode status."""
    manager = get_mode_manager()
    info = manager.get_mode_info()

    print("\n" + "=" * 60)
    print("TRADING MODE STATUS")
    print("=" * 60)
    print(f"Mode: {info['mode']}")
    print(f"Description: {info['description']}")
    print(f"Timeframe: {info['timeframe']}")
    print(f"Signal Frequency: {info['signal_frequency']}")
    print(f"Max Hold: {info['max_bars_open']} bars")
    print(f"Risk/Trade: {info['risk_per_trade']}%")
    print(f"Target Accuracy: {info['target_accuracy']}")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    # Test mode system
    logging.basicConfig(level=logging.INFO)

    print("\nInitializing SWING mode...")
    initialize_mode_system("SWING")
    print_mode_status()

    print("Switching to INTRADAY mode...")
    set_current_mode("INTRADAY")
    print_mode_status()

    print("Getting config for current mode:")
    config = get_mode_config()
    print(f"Timeframe: {config['timeframe']}")
    print(f"Signal Model: {config['signal_model']}")
    print(f"Risk Parameters: {get_risk_parameters()}")
