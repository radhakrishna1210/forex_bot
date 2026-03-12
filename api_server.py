"""
api_server.py — FastAPI backend for the Forex Bot dashboard
=============================================================
Endpoints:
    GET  /api/account       → balance, equity, margin, profit, currency
    GET  /api/trades        → trade history from logs/trades.csv
    GET  /api/open-trades   → live MT5 open positions
    GET  /api/signals       → current TA signals for all pairs
    GET  /api/config        → current bot configuration
    POST /api/config        → update .env config values
    GET  /api/prices        → latest bid/ask for all pairs
    GET  /api/candles/{pair}→ OHLCV candle data for charting

Run:  python api_server.py
      → serves on http://localhost:8000
      → frontend at http://localhost:3000 calls these endpoints
"""

import csv
import logging
import os
import sys
from pathlib import Path
from datetime import datetime, timezone, timedelta

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn

# ── Project imports ──────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import Config
from data.indicators import add_indicators

try:
    import MetaTrader5 as mt5
    MT5_AVAILABLE = True
except ImportError:
    MT5_AVAILABLE = False

import pandas as pd

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("api_server")

# ── App ──────────────────────────────────────────────────────────────────────
app = FastAPI(title="Forex Bot API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── MT5 Connection ───────────────────────────────────────────────────────────
_mt5_connected = False

TIMEFRAMES = {
    "M1": mt5.TIMEFRAME_M1 if MT5_AVAILABLE else 1,
    "M5": mt5.TIMEFRAME_M5 if MT5_AVAILABLE else 5,
    "M15": mt5.TIMEFRAME_M15 if MT5_AVAILABLE else 15,
    "M30": mt5.TIMEFRAME_M30 if MT5_AVAILABLE else 30,
    "H1": mt5.TIMEFRAME_H1 if MT5_AVAILABLE else 60,
    "H4": mt5.TIMEFRAME_H4 if MT5_AVAILABLE else 240,
    "D1": mt5.TIMEFRAME_D1 if MT5_AVAILABLE else 1440,
}


def ensure_mt5():
    """Connect to MT5 if not already connected."""
    global _mt5_connected
    if _mt5_connected:
        return True
    if not MT5_AVAILABLE:
        logger.warning("MetaTrader5 package not installed.")
        return False

    cfg = Config()
    if not mt5.initialize():
        logger.error(f"mt5.initialize() failed: {mt5.last_error()}")
        return False

    ok = mt5.login(login=cfg.MT5_LOGIN, password=cfg.MT5_PASSWORD, server=cfg.MT5_SERVER)
    if not ok:
        logger.error(f"mt5.login() failed: {mt5.last_error()}")
        mt5.shutdown()
        return False

    _mt5_connected = True
    logger.info("MT5 connected for API server.")
    return True


# ── 1. /api/account ──────────────────────────────────────────────────────────

@app.get("/api/account")
def get_account():
    """Return MT5 account info: balance, equity, profit, margin, currency."""
    if not ensure_mt5():
        return {"balance": 0, "equity": 0, "profit": 0, "margin_free": 0, "currency": "USD", "connected": False}

    info = mt5.account_info()
    if info is None:
        raise HTTPException(500, "Failed to get account info")

    return {
        "balance": info.balance,
        "equity": info.equity,
        "profit": info.profit,
        "margin_free": info.margin_free,
        "currency": info.currency,
        "leverage": info.leverage,
        "server": info.server,
        "login": info.login,
        "connected": True,
    }


# ── 2. /api/trades ──────────────────────────────────────────────────────────

@app.get("/api/trades")
def get_trades(limit: int = 50):
    """Return trade history from logs/trades.csv."""
    csv_path = ROOT / "logs" / "trades.csv"
    if not csv_path.exists():
        return {"trades": [], "total": 0}

    trades = []
    with open(csv_path, "r", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            trades.append({
                "timestamp": row.get("timestamp", ""),
                "pair": row.get("pair", ""),
                "action": row.get("action", ""),
                "entry": float(row.get("entry", 0)),
                "sl": float(row.get("sl", 0)),
                "tp": float(row.get("tp", 0)),
                "lots": float(row.get("lots", 0)),
                "confidence": float(row.get("confidence", 0)),
                "ticket": int(row.get("ticket", 0)),
                "mode": row.get("mode", "LIVE"),
            })

    trades.reverse()  # newest first
    total = len(trades)
    trades = trades[:limit]

    # Compute stats
    closed_pnl = 0.0
    wins = 0
    losses = 0
    for t in trades:
        # We don't have P&L in CSV directly, but we can flag direction
        pass

    return {"trades": trades, "total": total}


# ── 3. /api/open-trades ──────────────────────────────────────────────────────

@app.get("/api/open-trades")
def get_open_trades():
    """Return all currently open MT5 positions."""
    if not ensure_mt5():
        return {"positions": [], "count": 0}

    positions = mt5.positions_get()
    if positions is None:
        return {"positions": [], "count": 0}

    result = []
    for p in positions:
        result.append({
            "ticket": p.ticket,
            "pair": p.symbol,
            "type": "BUY" if p.type == 0 else "SELL",
            "volume": p.volume,
            "entry": p.price_open,
            "sl": p.sl,
            "tp": p.tp,
            "profit": p.profit,
            "swap": p.swap,
            "time": datetime.fromtimestamp(p.time, tz=timezone.utc).strftime("%Y-%m-%d %H:%M"),
            "pips": round(abs(p.price_current - p.price_open) * (10000 if "JPY" not in p.symbol else 100), 1),
            "current_price": p.price_current,
        })

    return {"positions": result, "count": len(result)}


# ── 4. /api/signals ──────────────────────────────────────────────────────────

@app.get("/api/signals")
def get_signals():
    """Generate live TA signals for all configured pairs."""
    if not ensure_mt5():
        return {"signals": [], "error": "MT5 not connected"}

    cfg = Config()
    tf = TIMEFRAMES.get(cfg.TIMEFRAME, mt5.TIMEFRAME_H1)
    atr_vol_bars = cfg.ATR_VOL_BARS
    signals = []

    for pair in cfg.TRADING_PAIRS:
        try:
            if not mt5.symbol_select(pair, True):
                signals.append({"pair": pair, "action": "ERROR", "error": "Symbol not available"})
                continue

            rates = mt5.copy_rates_from_pos(pair, tf, 0, 300)
            if rates is None or len(rates) == 0:
                signals.append({"pair": pair, "action": "ERROR", "error": "No data"})
                continue

            df = pd.DataFrame(rates)
            df["time"] = pd.to_datetime(df["time"], unit="s")
            df = df[["time", "open", "high", "low", "close", "tick_volume"]].rename(
                columns={"tick_volume": "volume"}
            )
            df.set_index("time", inplace=True)

            # Add indicators
            df = add_indicators(df)
            if len(df) < 5:
                signals.append({"pair": pair, "action": "HOLD", "reason": "Not enough data"})
                continue

            # ATR volatility filter
            df["atr_ma"] = df["ATR_14"].rolling(atr_vol_bars).mean()
            last = df.iloc[-1]
            prev = df.iloc[-2]

            atr_val = float(last["ATR_14"])
            atr_ma_val = float(last["atr_ma"]) if not pd.isna(last["atr_ma"]) else 0

            if pd.isna(last["atr_ma"]) or atr_val <= atr_ma_val:
                signals.append({
                    "pair": pair,
                    "action": "HOLD",
                    "reason": "ATR filter (ranging market)",
                    "rsi": round(float(last["RSI_14"]), 1),
                    "atr": round(atr_val, 5),
                    "close": round(float(last["close"]), 5),
                })
                continue

            # 4-voter signal
            votes = []

            # 1. EMA crossover
            if prev["EMA_20"] <= prev["EMA_50"] and last["EMA_20"] > last["EMA_50"]:
                votes.append("BUY")
            elif prev["EMA_20"] >= prev["EMA_50"] and last["EMA_20"] < last["EMA_50"]:
                votes.append("SELL")
            else:
                votes.append("HOLD")

            # 2. RSI
            rsi = float(last["RSI_14"])
            if rsi < 35:
                votes.append("BUY")
            elif rsi > 65:
                votes.append("SELL")
            else:
                votes.append("HOLD")

            # 3. MACD histogram crossover
            if prev["MACDh_12_26_9"] <= 0 and last["MACDh_12_26_9"] > 0:
                votes.append("BUY")
            elif prev["MACDh_12_26_9"] >= 0 and last["MACDh_12_26_9"] < 0:
                votes.append("SELL")
            else:
                votes.append("HOLD")

            # 4. Trend filter
            if last["uptrend"] == 1:
                votes.append("BUY")
            elif last["downtrend"] == 1:
                votes.append("SELL")
            else:
                votes.append("HOLD")

            score_map = {"BUY": 1, "SELL": -1, "HOLD": 0}
            score = sum(score_map[v] for v in votes)

            if score >= 2:
                action = "BUY"
            elif score <= -2:
                action = "SELL"
            else:
                action = "HOLD"

            agree = sum(1 for v in votes if v == action) if action != "HOLD" else 0
            confidence = (agree / len(votes)) * 100

            # SL/TP
            entry = float(last["close"])
            sl_mult = cfg.ATR_SL_MULTIPLIER
            tp_mult = cfg.ATR_TP_MULTIPLIER
            if action == "BUY":
                sl = round(entry - sl_mult * atr_val, 5)
                tp = round(entry + tp_mult * atr_val, 5)
            elif action == "SELL":
                sl = round(entry + sl_mult * atr_val, 5)
                tp = round(entry - tp_mult * atr_val, 5)
            else:
                sl, tp = 0, 0

            signals.append({
                "pair": pair,
                "action": action,
                "confidence": round(confidence, 1),
                "votes": votes,
                "score": score,
                "rsi": round(rsi, 1),
                "atr": round(atr_val, 5),
                "close": round(entry, 5),
                "sl": sl,
                "tp": tp,
                "trending": True,
            })

        except Exception as exc:
            signals.append({"pair": pair, "action": "ERROR", "error": str(exc)})

    return {"signals": signals, "timeframe": cfg.TIMEFRAME, "timestamp": datetime.now(timezone.utc).isoformat()}


# ── 5. /api/prices ──────────────────────────────────────────────────────────

@app.get("/api/prices")
def get_prices():
    """Return latest bid/ask for all configured pairs."""
    if not ensure_mt5():
        return {"prices": {}, "connected": False}

    cfg = Config()
    prices = {}

    for pair in cfg.TRADING_PAIRS:
        try:
            mt5.symbol_select(pair, True)
            tick = mt5.symbol_info_tick(pair)
            if tick:
                prices[pair] = {
                    "bid": tick.bid,
                    "ask": tick.ask,
                    "spread": round((tick.ask - tick.bid) * (10000 if "JPY" not in pair and "XAU" not in pair else 100), 1),
                    "time": datetime.fromtimestamp(tick.time, tz=timezone.utc).strftime("%H:%M:%S"),
                }
        except Exception:
            pass

    return {"prices": prices, "connected": True}


# ── 6. /api/candles/{pair} ───────────────────────────────────────────────────

@app.get("/api/candles/{pair}")
def get_candles(pair: str, timeframe: str = "H1", bars: int = 100):
    """Return OHLCV candle data for a pair."""
    if not ensure_mt5():
        raise HTTPException(503, "MT5 not connected")

    tf = TIMEFRAMES.get(timeframe)
    if tf is None:
        raise HTTPException(400, f"Unknown timeframe: {timeframe}")

    if not mt5.symbol_select(pair, True):
        raise HTTPException(404, f"Symbol {pair} not available")

    rates = mt5.copy_rates_from_pos(pair, tf, 0, min(bars, 1000))
    if rates is None or len(rates) == 0:
        raise HTTPException(404, f"No data for {pair}")

    candles = []
    for r in rates:
        candles.append({
            "time": datetime.fromtimestamp(int(r[0]), tz=timezone.utc).isoformat(),
            "open": float(r[1]),
            "high": float(r[2]),
            "low": float(r[3]),
            "close": float(r[4]),
            "volume": int(r[5]),
        })

    return {"pair": pair, "timeframe": timeframe, "candles": candles}


# ── 7. /api/config ──────────────────────────────────────────────────────────

@app.get("/api/config")
def get_config():
    """Return current bot configuration."""
    cfg = Config()
    return {
        "trading_pairs": cfg.TRADING_PAIRS,
        "timeframe": cfg.TIMEFRAME,
        "paper_mode": cfg.PAPER_MODE,
        "max_risk_per_trade_pct": cfg.MAX_RISK_PER_TRADE_PCT,
        "max_open_trades": cfg.MAX_OPEN_TRADES,
        "max_daily_loss_pct": cfg.MAX_DAILY_LOSS_PCT,
        "atr_sl_multiplier": cfg.ATR_SL_MULTIPLIER,
        "atr_tp_multiplier": cfg.ATR_TP_MULTIPLIER,
        "atr_vol_bars": cfg.ATR_VOL_BARS,
        "telegram_configured": bool(cfg.TELEGRAM_BOT_TOKEN and cfg.TELEGRAM_CHAT_ID),
    }


class ConfigUpdate(BaseModel):
    key: str
    value: str


@app.post("/api/config")
def update_config(update: ConfigUpdate):
    """Update a single .env config value."""
    env_path = ROOT / ".env"
    if not env_path.exists():
        raise HTTPException(404, ".env file not found")

    allowed_keys = {
        "TRADING_PAIRS", "TIMEFRAME", "PAPER_MODE",
        "MAX_RISK_PER_TRADE_PCT", "MAX_OPEN_TRADES", "MAX_DAILY_LOSS_PCT",
        "ATR_SL_MULTIPLIER", "ATR_TP_MULTIPLIER", "ATR_VOL_BARS",
    }
    if update.key not in allowed_keys:
        raise HTTPException(400, f"Key '{update.key}' is not configurable. Allowed: {allowed_keys}")

    lines = env_path.read_text().splitlines()
    found = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(update.key + "="):
            # Preserve any inline comment
            comment = ""
            if "#" in line and not line.strip().startswith("#"):
                parts = line.split("#", 1)
                comment = f"  # {parts[1].strip()}"
            lines[i] = f"{update.key}={update.value}{comment}"
            found = True
            break

    if not found:
        lines.append(f"{update.key}={update.value}")

    env_path.write_text("\n".join(lines) + "\n")
    logger.info(f"Config updated: {update.key}={update.value}")

    return {"status": "ok", "key": update.key, "value": update.value}


# ── Health ───────────────────────────────────────────────────────────────────

@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "mt5_connected": _mt5_connected,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# ── Main ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 50)
    print("  Forex Bot API Server")
    print("  http://localhost:8000")
    print("  Docs: http://localhost:8000/docs")
    print("=" * 50)
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
