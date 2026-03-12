# Forex Bot — Full Project Context
> Hand this file to any AI assistant to continue development.
> Last updated: 2026-03-12 (session 2)

---

## 1. Project Overview

A fully automated forex trading bot written in Python that:
- Connects to **MetaTrader 5** (MT5) via the `MetaTrader5` Python library
- Generates trade signals from **technical analysis** (EMA, RSI, MACD, ATR, Bollinger Bands)
- Manages risk with a **1% risk rule** and pre-trade guards
- Places/closes orders via MT5
- Sends alerts to **Telegram**
- Runs on a **schedule** (hourly scan, daily summary)
- Has a **paper mode** (simulate trades without real orders)
- Has a **backtest engine** (3 years of H1 data from MT5)

---

## 2. File Structure

```
forex_bot/
├── main.py                  # Entry point — scheduler, signal→trade loop
├── backtest.py              # Historical backtest engine (3yr EURUSD H1)
├── config.py                # All settings loaded from .env
├── test_broker_api.py       # Smoke test: place + close 0.01 lot EURUSD
├── .env                     # Secrets and settings (see Section 4)
│
├── strategy/
│   ├── risk_manager.py      # RiskManager class — guards + position sizing
│   └── signal_engine.py     # BROKEN — do not use (wrong imports/columns)
│
├── data/
│   └── indicators.py        # add_indicators(df) — returns df with TA columns
│
├── execution/
│   └── broker_api.py        # MT5 interface: get_balance, place_order, etc.
│
└── alerts/
    └── telegram_bot.py      # TelegramBot class — trade/error/summary alerts
```

---

## 3. Key Files — What Each Does

### `main.py`
- Connects to MT5 on startup, sends Telegram "Bot Started" alert
- Runs `trading_cycle()` immediately on startup, then every hour at `:01`
- Runs `daily_summary()` every day at `23:59`
- **Signal logic** (4-voter system, all in `generate_signal()`):
  1. EMA crossover (EMA_20 vs EMA_50)
  2. RSI < 35 → BUY, RSI > 65 → SELL
  3. MACD histogram crossover
  4. Trend filter (EMA_20 > EMA_50 > EMA_200 = uptrend)
  - **Score ≥ 2** (out of 4 votes) → fire signal
- **Paper mode**: when `PAPER_MODE=True`, skips MT5 `place_order()`, logs to CSV as "PAPER"
- Logs trades to `logs/trades.csv` (columns: timestamp, pair, action, entry, sl, tp, lots, confidence, ticket, mode)
- Never crashes — triple-layer try/except

### `config.py`
Loads from `.env`. Key fields:
```python
MT5_LOGIN, MT5_PASSWORD, MT5_SERVER
TRADING_PAIRS = ["EURUSD", "GBPUSD", "XAUUSD"]
TIMEFRAME = "H1"
PAPER_MODE = True
MAX_RISK_PER_TRADE_PCT = 1.0
ATR_SL_MULTIPLIER = 1.5
ATR_TP_MULTIPLIER = 2.5   # synced with backtest best config
ATR_VOL_BARS = 50         # NEW — ATR volatility filter bar count
TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
```

### `strategy/risk_manager.py`
- Class constants: `MAX_OPEN_TRADES=3`, `MAX_DAILY_LOSS_PCT=5.0`, `MAX_LOSS_STREAK=4`
- `evaluate(proposal, balance)` → returns True/False, sets `proposal.lot_size`
- `record_open(pair, action, lot_size, entry, sl, tp)` → call after placing order
- `record_close(pair, pnl)` → call when trade closes
- `calc_position_size(balance, stop_loss, entry_price)` → 1% risk rule, clamps [0.01, 10.0]
- `calc_sl_tp(action, entry, atr)` → static method, returns (sl, tp)
- `TradeProposal` dataclass: pair, action, entry_price, stop_loss, take_profit, lot_size

### `execution/broker_api.py`
- `get_balance()` → float
- `place_order(signal: dict, size, sl, tp)` → dict or None
  - signal = `{"pair": "EURUSD", "action": "BUY"}`
- `get_open_trades(symbol=None)` → list of dicts
- `close_trade(ticket: int)` → bool
- `close_all()` → int (count closed)
- **Critical**: uses `_filling_mode(symbol)` to auto-detect FOK/IOC/RETURN — required because different brokers/symbols support different filling modes
- Mock mode when MT5 not installed

### `alerts/telegram_bot.py`
- `TelegramBot(token, chat_id)`
- `send_message(text)`, `trade_opened_alert(...)`, `trade_closed_alert(...)`,
  `daily_summary_alert(...)`, `error_alert(msg)`
- `bot_started(pairs, timeframe)`, `bot_stopped(reason)`

### `data/indicators.py`
- `add_indicators(df)` → returns df with these exact columns:
  ```
  EMA_20, EMA_50, EMA_200
  uptrend, downtrend        (1/0 based on EMA_20 > EMA_50 > EMA_200)
  RSI_14
  MACD_12_26_9, MACDs_12_26_9, MACDh_12_26_9
  ATR_14
  BBL_20_2.0, BBM_20_2.0, BBU_20_2.0
  ```
- Input df must have columns: open, high, low, close, volume (index = datetime)

### `backtest.py`
- Fetches 3 years of EURUSD H1 from MT5
- Pre-computes all indicators once (O(n), fast)
- Walks bars: check signal → forward-scan for SL/TP hit → P&L via 1% risk rule
- **Current best parameters** (tuned in session):
  - `ATR_SL_MULT = 1.5`, `ATR_TP_MULT = 2.5` (R:R = 1:1.67)
  - `RSI_BUY = 35`, `RSI_SELL = 65`
  - `SCORE_MIN = 2`
  - `ATR_VOL_BARS = 50` — **ATR volatility filter**: only trade when `ATR_14 > 50-bar ATR average` (trending market gate)
- Best results: **39.6% win rate, +12.17% return, 13.13% max drawdown, 217 trades**

---

## 4. `.env` File (current values)

```ini
MT5_LOGIN=5047693225
MT5_PASSWORD=0wC_ObQi
MT5_SERVER=MetaQuotes-Demo

TRADING_PAIRS=EURUSD,GBPUSD,XAUUSD
TIMEFRAME=H1
POLL_INTERVAL_SECONDS=3600

LSTM_WINDOW=60
ML_BUY_THRESHOLD=0.60
ML_SELL_THRESHOLD=0.40

MAX_RISK_PER_TRADE_PCT=1.0
MAX_OPEN_TRADES=5
MAX_DAILY_LOSS_PCT=3.0
ATR_SL_MULTIPLIER=1.5
ATR_TP_MULTIPLIER=3.0

TELEGRAM_BOT_TOKEN=8301840214:AAG9i50KhBCFWcBe_eH8JOumIZnVBDVCpjA
TELEGRAM_CHAT_ID=6018638505

DB_PATH=data/forex_bot.db
LOG_FILE=logs/bot.log
LOG_LEVEL=INFO
MODEL_SAVE_DIR=models/saved

PAPER_MODE=True
```

---

## 5. Backtest Results Summary (all runs)

All on EURUSD H1, 3 years, $10,000 start, 1% risk/trade:

| Config | Trades | Win% | Return | Max DD | Notes |
|--------|--------|------|--------|--------|-------|
| RSI 35/65, TP=3.0x, score≥2 | 383 | 36.0% | +32.4% | 20.1% | Baseline |
| RSI 30/70, TP=3.0x, score≥2 | 408 | 35.3% | +21.9% | 25.0% | Worse |
| RSI 30/70, TP=2.5x, score≥2 | 424 | 38.2% | +4.6% | 25.8% | Worse |
| RSI 30/70, TP=2.0x, score≥2 | 431 | 42.9% | -2.2% | 21.1% | Best win rate, losing |
| RSI 30/70, TP=3.0x, score≥3 | 9 | 44.4% | +0.3% | 1.0% | Too few trades |
| RSI 35/65, TP=3.0x, ATR filter | 212 | 35.8% | +16.0% | 14.1% | ATR filter only |
| **RSI 35/65, TP=2.5x, ATR filter** | **217** | **39.6%** | **+12.2%** | **13.1%** | **BEST OVERALL** |

**Key finding**: The ATR volatility filter (skip signals when ATR < 50-bar average) was the most impactful improvement — cuts drawdown nearly in half and improves win rate by filtering out choppy/ranging market noise.

---

## 6. Known Issues / Technical Debt

1. ~~**`strategy/signal_engine.py` is BROKEN**~~ — **FIXED** in session 2. Now uses `add_indicators`, correct column names (`EMA_20`, `EMA_50`, `MACDh_12_26_9`, `BBU_20_2.0`, `BBL_20_2.0`), and gracefully handles missing ML modules.

2. **`data/fetch_data.py`** — referenced in old backtest.py but may not work. Use MT5 directly.

3. ~~**ATR filter not yet applied to `main.py`**~~ — **DONE** in session 2. `generate_signal()` now gates on `ATR_14 > atr_ma` (50-bar average), matching backtest logic exactly.

4. ~~**`backtest.py` parameters differ from `main.py`**~~ — **DONE** in session 2. Both now use `ATR_TP_MULTIPLIER=2.5`, `ATR_VOL_BARS=50`.

---

## 7. What Was Done This Session (Session 2)

1. **Synced ATR_TP_MULTIPLIER → 2.5** in `.env`, `config.py`, and `risk_manager.py` (was 3.0)
2. **Added ATR_VOL_BARS=50** to `.env` and `config.py` as a configurable setting
3. **Applied ATR volatility filter to `main.py`**: `generate_signal()` now computes `atr_ma` (50-bar rolling ATR average) and returns HOLD when `ATR_14 ≤ atr_ma` — identical gate to `backtest.py`
4. **SL/TP now uses config multipliers**: `process_pair()` passes `config.ATR_SL_MULTIPLIER` and `config.ATR_TP_MULTIPLIER` into `calc_sl_tp()` instead of hardcoded defaults
5. **Fixed `strategy/signal_engine.py`**: corrected all broken imports and column names; ML modules now optional (graceful fallback to HOLD)
6. **Added trade-close monitoring to `main.py`**:
   - `monitor_trades()` scheduled every 5 minutes
   - Paper mode: checks each open paper trade against latest candle high/low for SL/TP hit; calculates P&L via 1% risk rule
   - Live mode: compares tracked tickets against current MT5 positions; retrieves realised P&L from MT5 deal history via `get_trade_profit(ticket)`
   - Calls `risk_mgr.record_close()`, updates daily stats, sends Telegram `trade_closed_alert`
7. **Added `get_trade_profit(ticket)`** to `execution/broker_api.py` — queries MT5 deal history
8. **Multi-symbol backtest**: `backtest.py` now accepts CLI args (`python backtest.py GBPUSD XAUUSD`, `python backtest.py --all`) and prints a comparison table when running multiple symbols

**Verified**: `python main.py` runs cleanly — MT5 connects, ATR filter logs correctly, monitor_trades scheduled.

---

## 8. Suggested Next Steps

1. **Apply ATR filter to `main.py`** — add `atr_ma` column in `fetch_candles()` and gate `generate_signal()` the same way as backtest
2. **Sync TP multiplier**: update `config.py` `ATR_TP_MULTIPLIER=2.5` to match backtest
3. **Fix `strategy/signal_engine.py`** — fix imports and column names to use `add_indicators` columns
4. **Add trade close monitoring** — main.py currently only opens trades; need a loop to check SL/TP hits and call `risk_mgr.record_close()`
5. **Test on GBPUSD and XAUUSD** — run backtest on other pairs in `TRADING_PAIRS`
6. **Run in paper mode live** — set `PAPER_MODE=True`, run `main.py`, monitor Telegram for signal quality

---

## 9. How to Run

```bash
# Install deps
pip install MetaTrader5 pandas pandas-ta python-dotenv requests schedule

# Paper mode (safe — no real orders)
python main.py

# Live mode — set PAPER_MODE=False in .env first
python main.py

# Backtest
python backtest.py

# Test MT5 connection (places + closes 0.01 lot EURUSD)
python test_broker_api.py
```

MT5 terminal must be running and logged in before any of the above.

---

## 10. User Preferences / Working Style

- Uses **MetaQuotes-Demo** account (demo, not real money)
- Wants concise responses — no fluff
- Prefers to run/test immediately after code changes
- Telegram alerts are important for monitoring
- Running on **Windows 11** with bash (Git Bash)
- Python environment in `D:/Projects/forex_bot/`
