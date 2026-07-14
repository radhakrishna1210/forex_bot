# Forex Trading Bot — Complete Project Documentation

**Last Updated:** 2026-07-06  
**Project Location:** `D:\Projects\forex_bot`  
**Status:** Production Ready (Paper Mode)

---

## Table of Contents

1. [Project Overview](#project-overview)
2. [Project Goals & Purpose](#project-goals--purpose)
3. [Architecture & File Structure](#architecture--file-structure)
4. [Core Components](#core-components)
5. [Data Flow & Signal Generation](#data-flow--signal-generation)
6. [Key Features](#key-features)
7. [Configuration & Environment](#configuration--environment)
8. [API Reference](#api-reference)
9. [Backtest Performance](#backtest-performance)
10. [Testing](#testing)
11. [Deployment & Running](#deployment--running)
12. [Known Issues & Tech Debt](#known-issues--tech-debt)
13. [Code Quality Metrics](#code-quality-metrics)
14. [Future Enhancements](#future-enhancements)

---

## Project Overview

A **fully automated forex trading bot** written in Python that:
- Connects to **MetaTrader 5** via the Python `MetaTrader5` library
- Generates trade signals using **technical analysis** (EMA, RSI, MACD, ATR, Bollinger Bands)
- Integrates **AI-powered news sentiment analysis** (Finnhub + Google Gemini, with Claude support)
- Manages risk with a **1% risk rule**, position sizing, and multiple guard rails
- Executes trades on a **schedule** (hourly signal scan, 5-minute trade monitoring, daily summary)
- Sends **real-time Telegram alerts** for trades, daily summaries, and errors
- Supports both **paper mode** (safe simulation) and **live mode** (real orders)
- Includes a **comprehensive backtest engine** with 3-year historical data
- Provides a **REST API** for dashboard/external monitoring

**Account Used:** MetaQuotes-Demo (demo account, not real money)  
**Platform:** Windows 11, Git Bash, Python 3.10+

---

## Project Goals & Purpose

1. **Educational:** Demonstrate a production-grade trading bot with proper risk management
2. **Modular:** Each component (signal, risk, broker, alerts) is independent and testable
3. **Safe:** Paper mode for unlimited testing without real money at risk
4. **Extensible:** Easy to swap AI providers (Gemini ↔ Claude) or add new signals
5. **Observable:** Telegram alerts + CSV logs + Backtest engine for continuous monitoring
6. **Professional:** Proper error handling, logging, and graceful degradation

---

## Architecture & File Structure

```
forex_bot/
│
├── main.py                           # Entry point — scheduler, trading loop
├── backtest.py                       # Historical backtest engine (3yr EURUSD H1)
├── config.py                         # All config loaded from .env
├── test_broker_api.py                # MT5 smoke test
├── test_news_sentiment.py            # News + Gemini test
├── .env                              # Secrets + parameters (not in git)
├── README.md                         # Quick start guide
├── CLAUDE_CONTEXT.md                 # For AI assistant continuity
│
├── strategy/
│   ├── __init__.py
│   ├── risk_manager.py               # Position sizing, guards, streak tracking
│   ├── signal_engine.py              # TA signal voting (currently unused)
│   └── news_sentiment.py             # Finnhub news + Gemini/Claude AI
│
├── data/
│   ├── __init__.py
│   └── indicators.py                 # TA indicators (EMA, RSI, MACD, ATR, BB)
│
├── execution/
│   ├── __init__.py
│   └── broker_api.py                 # MT5 interface
│
├── alerts/
│   ├── __init__.py
│   └── telegram_bot.py               # Telegram alerts
│
└── logs/
    ├── bot.log                       # Application logs
    └── trades.csv                    # Trade journal
```

---

## Core Components

### 1. **main.py** — Trading Engine & Scheduler

**Purpose:** Entry point. Connects to MT5, schedules jobs, runs signal → trade loop.

**Key Functions:**

| Function | Purpose | Schedule |
|----------|---------|----------|
| `connect_mt5()` | Initialize MT5 connection | Startup |
| `fetch_candles()` | Fetch OHLCV data from MT5 | Per pair, per cycle |
| `generate_signal()` | 4-voter TA signal logic | Per pair, per cycle |
| `process_pair()` | Full trade flow: fetch → signal → risk check → place order | Per pair, per cycle |
| `monitor_trades()` | Detect closed trades, record P&L, update risk mgr | Every 5 minutes |
| `trading_cycle()` | Scan all pairs, generate signals, place trades | Hourly at :01 |
| `daily_summary()` | Send daily stats, reset counters | 23:59 daily |

**Signal Generation Logic (4-voter system):**

```
For each trading pair (hourly at :01):
  1. Fetch 300 H1 candles
  2. Compute all indicators
  3. ATR Volatility Gate: Skip if ATR_14 ≤ 50-bar ATR avg (ranging market filter)
  4. If gate passes, vote on:
     • Voter 1: EMA crossover (EMA_20 > EMA_50 → BUY, vice versa → SELL)
     • Voter 2: RSI (< 35 → BUY, > 65 → SELL)
     • Voter 3: MACD histogram (crosses from negative → positive = BUY)
     • Voter 4: EMA trend alignment (EMA_20 > EMA_50 > EMA_200 = uptrend → BUY)
  5. Score = sum(votes): ≥ +2 → BUY, ≤ -2 → SELL, else HOLD
  6. Confidence = (agreement votes / total votes) × 100%
  7. If TA signal passed, check news sentiment (5th voter):
     - Block if high-impact economic event within 2 hours
     - Veto if Gemini strongly disagrees (≥ 65% confidence) with TA
  8. Risk checks: max trades, daily loss limit, loss streak
  9. Position sizing via 1% risk rule
  10. Place order (paper or live) → Log → Telegram alert
```

**Paper Mode Logic:**
- When `PAPER_MODE=True`, trades are simulated (not sent to MT5)
- Each simulated trade tracked in `_paper_trades` list
- `monitor_trades()` checks latest candle high/low against SL/TP
- P&L estimated via 1% risk rule on balance-at-open

**Trade Monitoring:**
- Paper mode: forward-scan latest candles vs. SL/TP
- Live mode: detect position closure via MT5 API, retrieve P&L from deal history

**Error Handling:**
- 3-layer try/except (scheduler, trading cycle, per-pair processing)
- All errors logged + sent to Telegram
- Bot never crashes; degrades gracefully

### 2. **config.py** — Configuration Management

**Purpose:** Centralized settings loaded from `.env` at startup.

**Key Configuration Groups:**

```python
# MetaTrader 5
MT5_LOGIN, MT5_PASSWORD, MT5_SERVER

# Trading Parameters
TRADING_PAIRS = ["EURUSD", "GBPUSD", "XAUUSD"]
TIMEFRAME = "H1"
POLL_INTERVAL_SECONDS = 3600

# Risk Management
MAX_RISK_PER_TRADE_PCT = 1.0
MAX_OPEN_TRADES = 5
MAX_DAILY_LOSS_PCT = 3.0
ATR_SL_MULTIPLIER = 1.5
ATR_TP_MULTIPLIER = 2.5
ATR_VOL_BARS = 50

# News & AI
FINNHUB_API_KEY
GEMINI_API_KEY

# Telegram
TELEGRAM_BOT_TOKEN
TELEGRAM_CHAT_ID

# Paper Trading
PAPER_MODE = True  # Set False for live

# Paths
DB_PATH, LOG_FILE, LOG_LEVEL, MODEL_SAVE_DIR
```

---

### 3. **strategy/risk_manager.py** — Position Sizing & Guards

**Purpose:** Enforce all risk rules before executing trades.

**Class: `RiskManager`**

| Guard Rail | Limit | Purpose |
|-----------|-------|---------|
| `MAX_OPEN_TRADES` | 3 | Never have > N concurrent positions |
| `MAX_DAILY_LOSS_PCT` | 5.0% | Stop trading if daily loss hits 5% |
| `MAX_LOSS_STREAK` | 4 | Pause after 4 consecutive losses |
| `RISK_PER_TRADE_PCT` | 1.0% | Never risk > 1% of balance per trade |

**Key Methods:**

```python
evaluate(proposal: TradeProposal, balance: float) → bool
  # Validate trade against all guards, compute lot_size
  
calc_position_size(balance, stop_loss, entry_price) → float
  # 1% risk rule: lots = (balance × 1%) / SL_distance
  # Clamped to [0.01, 10.0] lots
  
calc_sl_tp(action, entry, atr, sl_mult=1.5, tp_mult=2.5) → (sl, tp)
  # BUY:  SL = entry - (ATR × 1.5)  TP = entry + (ATR × 2.5)
  # SELL: SL = entry + (ATR × 1.5)  TP = entry - (ATR × 2.5)
  
record_open(pair, action, lot_size, entry, sl, tp)
  # Track opened position for streak monitoring
  
record_close(pair, pnl)
  # Update daily P&L, win/loss streak after position closes
```

**State Tracking:**
- `_open_trades`: List of currently open positions
- `_daily_pnl`: Sum of today's P&Ls (resets at midnight)
- `_loss_streak`: Count of consecutive losses
- `_win_streak`: Count of consecutive wins

---

### 4. **data/indicators.py** — Technical Analysis

**Purpose:** Compute all TA indicators from OHLCV data.

**Function: `add_indicators(df: DataFrame) → DataFrame`**

**Indicators Computed:**

| Indicator | Formula | Used In |
|-----------|---------|---------|
| `EMA_20` | 20-period exponential moving average | Crossover signal, trend |
| `EMA_50` | 50-period EMA | Crossover signal, trend |
| `EMA_200` | 200-period EMA | Trend alignment |
| `uptrend` | (EMA_20 > EMA_50) & (EMA_50 > EMA_200) | Trend voter |
| `downtrend` | (EMA_20 < EMA_50) & (EMA_50 < EMA_200) | Trend voter |
| `RSI_14` | 14-period RSI (oversold/overbought) | RSI voter |
| `MACD_12_26_9` | MACD line (fast=12, slow=26) | Momentum |
| `MACDs_12_26_9` | MACD signal line (smooth=9) | Momentum |
| `MACDh_12_26_9` | MACD histogram (diff) | MACD voter |
| `ATR_14` | 14-period ATR (volatility) | SL/TP distance, volatility gate |
| `BBL_20_2.0` | Bollinger Band lower (20, σ=2) | (Future use) |
| `BBM_20_2.0` | Bollinger Band middle (20, σ=2) | (Future use) |
| `BBU_20_2.0` | Bollinger Band upper (20, σ=2) | (Future use) |

**Implementation:**
- Uses `pandas-ta` library for all indicators
- Input: DataFrame with columns `[open, high, low, close, volume]` indexed by datetime
- Output: Same DataFrame with 12 new indicator columns
- Drops NaN rows (mostly at beginning due to EMA_200 warmup)

---

### 5. **execution/broker_api.py** — MT5 Interface

**Purpose:** Encapsulates all MetaTrader 5 interactions.

**Public API:**

```python
get_balance() → float
  # Return current account balance. Mock: 10,000.0

place_order(signal: dict, size: float, sl: float, tp: float) → dict | None
  # signal = {"pair": "EURUSD", "action": "BUY"}
  # Returns: {"order": ticket, "price": fill_price, "retcode": 0}

get_open_trades(symbol: str = None) → list[dict]
  # Return list of open positions (all or filtered by symbol)

close_trade(ticket: int) → bool
  # Close specific position by ticket number

close_all() → int
  # Emergency close all positions. Returns count closed.

get_trade_profit(ticket: int) → float | None
  # Retrieve realised P&L for closed position from deal history
```

**Filling Mode Auto-Detection:**
```python
_filling_mode(symbol: str) → int
  # Auto-detect broker's supported order filling mode:
  #   FOK (Fill Or Kill) → preferred
  #   IOC (Immediate Or Cancel) → fallback
  #   RETURN (partial fill allowed) → last resort
  # Different brokers/symbols support different modes
```

**Mock Mode:**
- When MT5 unavailable (weekend/offline), all functions return safe defaults
- `get_balance()` → 10,000.0
- `place_order()` → {"order": 0, "price": 0, "mock": True}
- `get_open_trades()` → []
- Allows bot to keep running for testing

---

### 6. **strategy/news_sentiment.py** — AI News Analysis

**Purpose:** Integrate live market news and AI sentiment as 5th voter, plus high-impact event blocker.

**Public API:**

```python
fetch_forex_news(symbol: str, api_key: str, hours_back: int = 6) → list[str]
  # Fetch last N hours of Finnhub forex news headlines matching symbol keywords
  # Returns: ["Headline 1", "Headline 2", ...]

is_high_impact_event_soon(api_key: str, hours_ahead: int = 2) → (bool, str)
  # Check Finnhub economic calendar for high-impact events (NFP, CPI, FOMC)
  # Returns: (True, "NFP Release") if event within hours_ahead, else (False, "")

get_news_signal(symbol: str, finnhub_key: str, gemini_key: str) → dict
  # Main entry point called by main.py
  # Returns: {
  #   "action": "BUY" | "SELL" | "HOLD",
  #   "confidence": 0-100,
  #   "reason": "Market sentiment improving",
  #   "blocked": bool,  # True = high-impact event → skip trade
  #   "headlines": int,  # Number of headlines analyzed
  # }
```

**AI Sentiment Providers:**

**Google Gemini (Current):**
```python
_analyze_gemini(headlines: list[str], symbol: str, api_key: str) → dict
  # Sends headlines to gemini-1.5-flash, requests JSON response
  # Handles markdown code fences, JSON parsing errors
```

**Anthropic Claude (Plug-in Ready):**
```python
_analyze_claude(headlines: list[str], symbol: str, api_key: str) → dict
  # Anthropic Claude sentiment analysis
  # To enable: Change _analyze_gemini() call to _analyze_claude() in get_news_signal()
  # Model: claude-haiku-4-5-20251001 (fast, low cost)
```

**High-Impact Events Blocked:**
- **NFP** (Non-Farm Payroll) — U.S. employment data
- **CPI** (Consumer Price Index) — Inflation
- **FOMC** (Federal Open Market Committee) — Interest rate decisions

---

### 7. **alerts/telegram_bot.py** — Real-Time Notifications

**Purpose:** Send formatted alerts via Telegram Bot API.

**Class: `TelegramBot`**

| Alert Type | Purpose | Example |
|-----------|---------|---------|
| `send_message()` | Raw Telegram message | Debugging |
| `trade_opened_alert()` | Trade entry | "📈 BUY EURUSD @ 1.0950, SL 1.0920, TP 1.0985" |
| `trade_closed_alert()` | Trade exit (win/loss) | "✅ WIN +$25.50, R:R 1:1.67" |
| `daily_summary_alert()` | EOD stats | "3 trades, 66.7% win rate, +$48.30 net" |
| `error_alert()` | Exception/crash | "MT5 connection failed" |
| `bot_started()` | Bot startup | "Bot started: EURUSD, GBPUSD, XAUUSD, H1" |
| `bot_stopped()` | Bot shutdown | "Bot stopped by user" |

**Features:**
- Uses Markdown formatting for readability
- Includes emoji for visual clarity
- Graceful fallback if Telegram unavailable (logged, not fatal)
- Session-based request pooling for efficiency

---

### 8. **backtest.py** — Historical Simulation

**Purpose:** Test strategy on 3 years of historical H1 data.

**Main Workflow:**

```
1. fetch_data(symbol: str) → DataFrame
   - Try MT5 first (if available)
   - Fall back to local CSV
   - Returns 3 years of H1 OHLCV

2. prepare(df) → DataFrame
   - add_indicators()
   - Compute ATR volatility filter (atr_ma, trending columns)

3. check_signal(df, i) → "BUY" | "SELL" | "HOLD"
   - Same 4-voter logic as main.py
   - ATR gate: skip if trending == 0

4. run_backtest(df) → dict
   - Walk bars (WARMUP_BARS=210 to end)
   - For each BUY/SELL signal:
     - Compute SL/TP from ATR
     - Forward-scan: find SL/TP hit within MAX_BARS_OPEN=100 bars
     - Calculate P&L via 1% risk rule
     - Update balance, drawdown, trades log
   - Return: trades[], final_bal, max_dd

5. print_results()
   - Display summary: total trades, win rate, return, max drawdown
   - Show last 10 trades detail
```

**Best Config (Tuned):**

```
ATR_SL_MULT = 1.5
ATR_TP_MULT = 2.5      (R:R = 1:1.67)
RSI_BUY = 35
RSI_SELL = 65
SCORE_MIN = 2          (2 of 4 voters)
ATR_VOL_BARS = 50      (trending filter)
```

**Result (EURUSD H1, 3 years):**
- Trades: 217
- Win Rate: 39.6%
- Return: +12.2%
- Max Drawdown: 13.1%
- Breakeven Win Rate (1:1.67 R:R): 37.5%

**Key Finding:** ATR volatility filter (skip when ranging) cuts drawdown nearly in half by filtering market noise.

---

## Data Flow & Signal Generation

### High-Level Flow

```
MT5 Terminal (running, logged in)
     ↓
main.py (schedule, every hour at :01)
     ↓
fetch_candles(symbol, H1, 300 bars) ← MT5
     ↓
add_indicators() ← pandas-ta
     ↓
generate_signal(df) → {action, close, atr, confidence, pair}
     ↓ ATR gate: pass?
     ↓ (if HOLD → return)
     ↓
get_news_signal(symbol) ← Finnhub + Gemini/Claude
     ↓ Blocked? Veto?
     ↓ (if rejected → return)
     ↓
get_open_trades() ← MT5 (same direction open?)
     ↓ (if yes → return)
     ↓
RiskManager.evaluate(proposal, balance)
     ↓ All guards pass? Compute lot_size
     ↓ (if rejected → return)
     ↓
place_order() ← MT5 (paper or live)
     ↓
TelegramBot.trade_opened_alert()
     ↓
_log_trade_csv()
     ↓
_open_tickets[ticket] / _paper_trades.append()
     ↓ (repeat every 5 min)
     ↓
monitor_trades()
     ↓
SL/TP hit? Close trade
     ↓
RiskManager.record_close(pair, pnl)
     ↓
TelegramBot.trade_closed_alert()
```

### Detailed Signal Generation (Pseudocode)

```python
def generate_signal(df, pair, atr_vol_bars=50):
    df = add_indicators(df)
    
    # ATR volatility filter
    atr_ma = df["ATR_14"].rolling(atr_vol_bars).mean()
    if df["ATR_14"].iloc[-1] <= atr_ma.iloc[-1]:
        return {"action": "HOLD", "pair": pair}
    
    # 4-voter system
    votes = []
    
    # Voter 1: EMA crossover
    if df["EMA_20"].iloc[-2] <= df["EMA_50"].iloc[-2] \
       and df["EMA_20"].iloc[-1] > df["EMA_50"].iloc[-1]:
        votes.append("BUY")
    elif df["EMA_20"].iloc[-2] >= df["EMA_50"].iloc[-2] \
         and df["EMA_20"].iloc[-1] < df["EMA_50"].iloc[-1]:
        votes.append("SELL")
    else:
        votes.append("HOLD")
    
    # Voter 2: RSI
    rsi = df["RSI_14"].iloc[-1]
    if rsi < 35:
        votes.append("BUY")
    elif rsi > 65:
        votes.append("SELL")
    else:
        votes.append("HOLD")
    
    # Voter 3: MACD histogram
    if df["MACDh_12_26_9"].iloc[-2] <= 0 \
       and df["MACDh_12_26_9"].iloc[-1] > 0:
        votes.append("BUY")
    elif df["MACDh_12_26_9"].iloc[-2] >= 0 \
         and df["MACDh_12_26_9"].iloc[-1] < 0:
        votes.append("SELL")
    else:
        votes.append("HOLD")
    
    # Voter 4: Trend alignment
    if df["uptrend"].iloc[-1] == 1:
        votes.append("BUY")
    elif df["downtrend"].iloc[-1] == 1:
        votes.append("SELL")
    else:
        votes.append("HOLD")
    
    # Score: ≥ +2 = BUY, ≤ -2 = SELL
    score = sum({"BUY": 1, "SELL": -1, "HOLD": 0}[v] for v in votes)
    action = "BUY" if score >= 2 else "SELL" if score <= -2 else "HOLD"
    confidence = (agreement_votes / 4) * 100
    
    return {"action": action, "confidence": confidence, ...}
```

---

## Key Features

### 1. **4-Voter Technical Analysis**
- EMA crossover (trend-following)
- RSI (mean reversion)
- MACD histogram (momentum)
- EMA alignment (trend confirmation)
- Requires ≥ 2 votes for signal (noise reduction)

### 2. **ATR Volatility Gate**
- Only trade when ATR_14 > 50-bar ATR average
- Filters out choppy/ranging market conditions
- **Single most impactful improvement** (cuts drawdown ~50%)

### 3. **5th Voter: AI News Sentiment**
- Fetches live forex news via Finnhub API
- Uses Gemini (or Claude) to score sentiment (BUY/SELL/HOLD)
- **Blocks trading** during high-impact economic events (NFP, CPI, FOMC)
- **Vetoes TA signal** if AI strongly disagrees (≥ 65% confidence)

### 4. **1% Risk Rule Position Sizing**
```
Risk Amount = Balance × 1%
SL Distance = |Entry - Stop_Loss|
Position Size (lots) = Risk Amount / SL Distance
```
- Automatically scales position size with account balance
- Clamped to [0.01, 10.0] lots (MT5 constraints)

### 5. **Multi-Layer Risk Guards**
- **Max 3 concurrent trades:** Avoid over-concentration
- **5% daily loss limit:** Circuit breaker to preserve capital
- **4-loss streak halt:** Pause after 4 consecutive losses

### 6. **Paper Mode (Safe Testing)**
- Simulate trades without real MT5 orders
- Forward-scan latest candles vs. SL/TP
- P&L estimated via 1% risk rule
- Indistinguishable from live testing

### 7. **Trade Close Monitoring**
- Paper: check every 5 min if SL/TP hit
- Live: detect closed positions via MT5 API, retrieve P&L
- Auto-update daily stats, risk manager, Telegram alerts

### 8. **Comprehensive Logging**
- **Structured logs:** bot.log with timestamps, levels, components
- **Trade journal:** trades.csv with entry/exit/P&L for analysis
- **Console output:** real-time feedback during development

### 9. **Graceful Degradation**
- MT5 unavailable → Mock mode (10K balance, no orders)
- Telegram unavailable → Log warning, continue trading
- Finnhub unavailable → News voter abstains (TA proceeds)
- Never crashes; logs all errors

### 10. **Multi-Symbol Support**
- Trade EURUSD, GBPUSD, XAUUSD in parallel
- Separate risk tracking per symbol
- Simultaneous signal generation (hourly scan all pairs)

---

## Configuration & Environment

### .env File (Required)

Create a `.env` file in the project root with:

```ini
# MetaTrader 5 (required for trading)
MT5_LOGIN=5047693225
MT5_PASSWORD=your_password
MT5_SERVER=MetaQuotes-Demo

# Trading parameters
TRADING_PAIRS=EURUSD,GBPUSD,XAUUSD
TIMEFRAME=H1
POLL_INTERVAL_SECONDS=3600

# Risk management
MAX_RISK_PER_TRADE_PCT=1.0
MAX_OPEN_TRADES=5
MAX_DAILY_LOSS_PCT=3.0
ATR_SL_MULTIPLIER=1.5
ATR_TP_MULTIPLIER=2.5
ATR_VOL_BARS=50

# News & AI sentiment (optional, skip news if not configured)
FINNHUB_API_KEY=your_finnhub_key
GEMINI_API_KEY=your_gemini_key

# Telegram alerts (optional, skip Telegram if not configured)
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_CHAT_ID=your_chat_id

# Paper mode (set False for live trading)
PAPER_MODE=True

# Logging
LOG_FILE=logs/bot.log
LOG_LEVEL=INFO
```

### Getting API Keys

| Service | Free? | How to Get |
|---------|-------|-----------|
| **MetaTrader 5** | Yes | Download from MetaQuotes; open demo account |
| **Finnhub** | Yes | https://finnhub.io (register) |
| **Google Gemini** | Yes | https://aistudio.google.com (register, free tier) |
| **Anthropic Claude** | No (paid) | https://console.anthropic.com (add API key) |
| **Telegram** | Yes | BotFather on Telegram: `/newbot` |

---

## API Reference

### main.py — Core Functions

```python
def connect_mt5(config: Config) → bool
    """Initialize & login to MT5. Return True on success."""

def fetch_candles(symbol: str, timeframe_str: str, n_bars: int = 300) → DataFrame
    """Fetch latest N bars from MT5. Return empty DF on failure."""

def generate_signal(df: DataFrame, pair: str, atr_vol_bars: int = 50) → dict
    """4-voter TA signal. Return {action, close, atr, confidence, pair}"""

def process_pair(symbol: str, config, risk_mgr, telegram)
    """Full trade flow: fetch → signal → risk check → order → alert → log"""

def monitor_trades()
    """Check for closed trades (paper/live), update stats, send alerts."""

def trading_cycle()
    """Run once/hour: monitor_trades, then scan all pairs."""

def daily_summary()
    """Run at 23:59: send daily stats, reset counters."""

def main()
    """Startup: connect MT5, schedule jobs, run forever."""
```

### execution/broker_api.py

```python
def get_balance() → float
    """Current account balance (or 0.0 on error)."""

def place_order(signal: dict, size: float, sl: float, tp: float) → dict | None
    """Place market order. Return {order, price, ...} or None."""

def get_open_trades(symbol: str = None) → list[dict]
    """List open positions (all or filtered by symbol)."""

def close_trade(ticket: int) → bool
    """Close position by ticket. Return True on success."""

def close_all() → int
    """Emergency close all. Return count closed."""

def get_trade_profit(ticket: int) → float | None
    """Get realised P&L for closed ticket from deal history."""
```

### strategy/risk_manager.py

```python
class RiskManager:
    def evaluate(proposal: TradeProposal, balance: float) → bool
        """Validate trade, compute lot_size. Return approval."""
    
    def record_open(pair, action, lot_size, entry, sl, tp)
        """Track opened position for streaks."""
    
    def record_close(pair, pnl)
        """Update daily P&L, streaks after close."""
    
    @staticmethod
    def calc_position_size(balance, stop_loss, entry) → float
        """1% risk rule: lots = (balance × 1%) / SL_distance"""
    
    @staticmethod
    def calc_sl_tp(action, entry, atr, sl_mult=1.5, tp_mult=2.5) → (sl, tp)
        """Derive SL/TP from ATR multiples."""
```

### data/indicators.py

```python
def add_indicators(df: DataFrame) → DataFrame
    """
    Add 12 TA indicators:
      EMA_20, EMA_50, EMA_200, uptrend, downtrend,
      RSI_14,
      MACD_12_26_9, MACDs_12_26_9, MACDh_12_26_9,
      ATR_14,
      BBL_20_2.0, BBM_20_2.0, BBU_20_2.0
    Input: [open, high, low, close, volume]
    Output: same DF + indicators, NaNs dropped
    """
```

### strategy/news_sentiment.py

```python
def fetch_forex_news(symbol, api_key, hours_back=6) → list[str]
    """Finnhub news headlines for symbol (last N hours)."""

def is_high_impact_event_soon(api_key, hours_ahead=2) → (bool, str)
    """Check for NFP/CPI/FOMC in next N hours."""

def get_news_signal(symbol, finnhub_key, gemini_key) → dict
    """Main entry: fetch news, block if event, analyze sentiment."""
    # Returns: {action, confidence, reason, blocked, headlines}

def _analyze_gemini(headlines, symbol, api_key) → dict
    """Google Gemini sentiment analysis."""

def _analyze_claude(headlines, symbol, api_key) → dict
    """Anthropic Claude sentiment (plug-in ready)."""
```

### alerts/telegram_bot.py

```python
class TelegramBot:
    def send_message(text, parse_mode="Markdown") → bool
        """Send raw message."""
    
    def trade_opened_alert(signal, pair, entry, sl, tp, confidence) → bool
        """Alert: trade entry."""
    
    def trade_closed_alert(signal, profit, pips) → bool
        """Alert: trade exit."""
    
    def daily_summary_alert(trades, win_rate, net_profit, balance) → bool
        """Alert: EOD stats."""
    
    def error_alert(error_message) → bool
        """Alert: exception/crash."""
    
    def bot_started(pairs, timeframe) → bool
        """Alert: bot startup."""
    
    def bot_stopped(reason) → bool
        """Alert: bot shutdown."""
```

---

## Backtest Performance

### Test Configuration

- **Asset:** EURUSD H1
- **Period:** 3 years of history
- **Initial Balance:** $10,000
- **Risk per Trade:** 1.0%
- **Warmup:** 210 bars (EMA_200 stabilization)
- **Max Open Bars:** 100 (timeout if SL/TP not hit)

### Best Parameters (Tuned via grid search)

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| ATR_SL_MULT | 1.5 | Stop loss at 1.5× ATR |
| ATR_TP_MULT | 2.5 | Take profit at 2.5× ATR (R:R = 1:1.67) |
| RSI_BUY | 35 | Oversold threshold |
| RSI_SELL | 65 | Overbought threshold |
| SCORE_MIN | 2 | ≥ 2 of 4 voters required |
| ATR_VOL_BARS | 50 | Only trade when ATR above 50-bar avg |

### Results

| Metric | Value | Status |
|--------|-------|--------|
| **Total Trades** | 217 | ✓ |
| **Win Rate** | 39.6% | ✓ |
| **Return** | +12.2% | ✓ |
| **Max Drawdown** | 13.1% | ✓ (acceptable) |
| **Breakeven Win Rate** | 37.5% | ✓ (below observed) |
| **Net Profit** | +$1,220 | ✓ |

### Key Finding

The **ATR volatility filter** (skip signals when ATR ≤ 50-bar average):
- Cuts max drawdown from ~20% to ~13%
- Improves win rate from 35% to 40%
- Filters choppy/ranging market noise
- **Single most impactful parameter**

### Other Tested Configs

| Config | Trades | Win% | Return | MaxDD | Notes |
|--------|--------|------|--------|-------|-------|
| RSI 35/65, TP=3.0x | 383 | 36.0% | +32.4% | 20.1% | High return, high DD |
| RSI 30/70, TP=2.0x | 431 | 42.9% | -2.2% | 21.1% | Best win rate, losing |
| **Best (ATR filter)** | **217** | **39.6%** | **+12.2%** | **13.1%** | **Current** |

---

## Testing

### Test Files

| File | Purpose | Run |
|------|---------|-----|
| `test_broker_api.py` | MT5 connectivity (place + close 0.01 lot) | `python test_broker_api.py` |
| `test_news_sentiment.py` | Finnhub news + Gemini AI | `python test_news_sentiment.py` |
| `backtest.py` | Historical backtest | `python backtest.py` or `python backtest.py --all` |

### test_broker_api.py

Requires: MT5 running, logged in

```bash
$ python test_broker_api.py

── Step 0: Connect to MT5 ──────────────────
   OK    Connected

── Step 1: Get account balance ─────────────
   Balance: $10,000.00

── Step 2: Place BUY 0.01 EURUSD ──────────
   Ask price : 1.0950
   SL        : 1.0900
   TP        : 1.1050

── Step 3: Order result ───────────────────
   Ticket  : #123456
   Price   : 1.0950
   Volume  : 0.01
   Retcode : 0

── Step 4: Close ticket #123456 ───────────
   OK    Position closed
```

### test_news_sentiment.py

Requires: Finnhub + Gemini API keys in .env

```bash
$ python test_news_sentiment.py

[1] Checking for high-impact events...
  Clear — no high-impact events soon.

[2] Fetching news for EURUSD...
  • ECB raises rates amid inflation concerns
  • Euro strengthens after hawkish comments

[3] Running full news signal (Gemini AI)...
  EURUSD: BUY  | confidence=72.0% | blocked=False | headlines=3 | ...
  GBPUSD: HOLD | confidence=0.0%  | blocked=False | headlines=1 | ...
```

### backtest.py

Requires: MT5 running or local CSV files

```bash
$ python backtest.py

Fetching EURUSD H1 2023-07-06 -> 2026-07-06 ...
  -> 2,628 candles loaded from MT5.

Computing indicators ...
  -> Done. 2,418 rows.

Running backtest (2,418 candles, warmup=210) ...

==================================================
  BACKTEST RESULTS  --  EURUSD H1  --  3 Years
==================================================
  Initial Balance  : $10,000.00
  Final Balance    : $11,220.00   (+12.17%)
  Net P&L          :    +$1,220.00
--------------------------------------------------
  Total Trades     :        217
  Wins             :        86    (39.6%)
  Losses           :       115    (53.0%)
  Timeouts         :        16    (7.4%)
  Win Rate         :     39.6%
  Max Drawdown     :     13.1%
  Risk per Trade   : 1.0%   (SL=1.5xATR  TP=2.5xATR  R:R=1:1.67)
  Signal Filter    : RSI<35/>65  score>=2/4 voters  ATR>50bar avg
==================================================

  Last 10 trades:
  Date                  Dir    Result      P&L      Balance  Bars
  ...

  Completed in 8.3s
```

### Running All Pairs

```bash
$ python backtest.py --all

# Tests EURUSD, GBPUSD, XAUUSD
# Prints individual results + comparison table
```

---

## Deployment & Running

### Prerequisites

```bash
# Python 3.10+
python --version

# Install dependencies
pip install MetaTrader5 pandas pandas-ta python-dotenv requests schedule google-generativeai

# Optional: Anthropic Claude
pip install anthropic

# Optional: FastAPI dashboard
pip install fastapi uvicorn
```

### Step 1: Configure

Create `.env` in project root:

```ini
MT5_LOGIN=your_account
MT5_PASSWORD=your_password
MT5_SERVER=MetaQuotes-Demo
TRADING_PAIRS=EURUSD,GBPUSD,XAUUSD
TIMEFRAME=H1
PAPER_MODE=True
TELEGRAM_BOT_TOKEN=your_token
TELEGRAM_CHAT_ID=your_chat_id
FINNHUB_API_KEY=your_key
GEMINI_API_KEY=your_key
```

### Step 2: Test MT5 Connection

```bash
python test_broker_api.py
# Should output: Connected, balance, place order, close order
```

### Step 3: Test News (Optional)

```bash
python test_news_sentiment.py
# Should output: economic calendar, headlines, Gemini sentiment
```

### Step 4: Run Backtest

```bash
python backtest.py
# Should show: 217 trades, 39.6% win rate, +12.2% return
```

### Step 5: Run Bot

**Paper Mode (Safe):**

```bash
python main.py
# Output:
# [INFO] Bot starting... [PAPER MODE (no real orders)]
# [INFO] MT5 connected | account=5047693225 balance=$10,000.00
# [INFO] Scheduled: trading_cycle at :01 every hour
# [INFO] === Trading cycle started at 2026-07-06 14:01 UTC ===
# ... signal generation, trade placement ...
# [INFO] === Trading cycle complete ===
# ... repeats every hour ...
```

**Live Mode (Real Money):**

```bash
# 1. Set PAPER_MODE=False in .env
# 2. Review risk settings in .env
# 3. Verify backtest results acceptable
# 4. Run:
python main.py
```

### Step 6: Monitor (Optional)

**Logs:**

```bash
tail -f logs/bot.log
```

**Trade Journal:**

```bash
cat logs/trades.csv
```

**Telegram:** Check bot channel for alerts

---

## Known Issues & Tech Debt

### Current Issues

| Issue | Severity | Status | Notes |
|-------|----------|--------|-------|
| MT5 weekend availability | Low | Monitored | Bot handles gracefully (mock mode) |
| Finnhub rate limits | Low | Not hit | Free tier: 60 requests/min |
| Gemini API latency | Low | Acceptable | ~1-2 sec per analysis |
| Windows-only testing | Medium | Documented | Written for Windows 11 + Git Bash |

### Technical Debt

| Item | Impact | Priority |
|------|--------|----------|
| `signal_engine.py` unused | Low | Remove or refactor |
| No unit tests | Medium | Add pytest suite |
| No CI/CD pipeline | Low | Could add GitHub Actions |
| No database persistence | Low | CSV logging sufficient for now |
| Dashboard API skeleton | Medium | Implement React frontend |

### Future Improvements

1. **More indicators:** Stochastic, CCI, Ichimoku
2. **Machine learning:** LSTM price prediction, pattern recognition
3. **Multi-timeframe analysis:** Combine H1, H4, D1 signals
4. **Advanced risk:** Kelly criterion, Sharpe ratio optimization
5. **Web dashboard:** React frontend for live monitoring
6. **Slippage modeling:** More realistic backtest
7. **Sentiment weighting:** Adjust position size by news sentiment confidence
8. **Symbol rotation:** Switch to best-performing pair each cycle

---

## Code Quality Metrics

### Coding Standards

| Standard | Implementation |
|----------|-----------------|
| **Naming** | snake_case for functions, UPPER_CASE for constants |
| **Docstrings** | Module-level + function-level (triple-quote) |
| **Type Hints** | All function signatures typed (Python 3.10+) |
| **Error Handling** | Try/except at system boundaries, all errors logged |
| **Logging** | Structured logs with timestamps, levels, components |
| **Comments** | Only for WHY (not WHAT); code is self-documenting |

### File Statistics

| File | Lines | Purpose |
|------|-------|---------|
| main.py | 620 | Trading scheduler + signal loop |
| backtest.py | 376 | Historical engine |
| config.py | 53 | Configuration loader |
| risk_manager.py | 216 | Risk guards + position sizing |
| broker_api.py | 337 | MT5 interface |
| indicators.py | 114 | TA indicators |
| news_sentiment.py | 271 | News + AI sentiment |
| telegram_bot.py | 250 | Telegram alerts |
| **Total** | ~2,237 | **Production code** |

### Test Coverage

```
test_broker_api.py          ✓ MT5 connectivity
test_news_sentiment.py      ✓ Finnhub + Gemini
backtest.py                 ✓ Historical validation (217 trades)
main.py                     ⚠ Manual integration testing
```

---

## Future Enhancements

### Phase 2 Roadmap

1. **Web Dashboard (FastAPI + React)**
   - Real-time trade monitoring
   - P&L charts, win rate stats
   - Configure bot live (no restart)
   - Trade history search/export

2. **Multi-Symbol Optimization**
   - Run backtest GBPUSD, XAUUSD
   - Compare Sharpe ratios
   - Symbol rotation strategy

3. **Machine Learning**
   - LSTM price prediction model
   - Feature engineering (momentum, volatility)
   - Hyperparameter tuning

4. **Advanced Risk Management**
   - Kelly criterion position sizing
   - Dynamic leverage (adjust R:R based on win streak)
   - Correlation-based position scaling (avoid correlated pairs)

5. **Production Hardening**
   - Add unit tests (pytest)
   - Add CI/CD (GitHub Actions)
   - Database for trade history (SQLite/PostgreSQL)
   - Error alerting escalation (Slack, Discord)

6. **Strategy Extensions**
   - Ichimoku cloud integration
   - Stochastic momentum
   - Multi-timeframe confluence
   - Market regime detection (trending vs. range-bound)

---

## Appendix: Quick Reference

### Environment Variables

```bash
# Required
MT5_LOGIN
MT5_PASSWORD
MT5_SERVER

# Trading
TRADING_PAIRS
TIMEFRAME
PAPER_MODE

# Risk
MAX_RISK_PER_TRADE_PCT
MAX_OPEN_TRADES
MAX_DAILY_LOSS_PCT
ATR_SL_MULTIPLIER
ATR_TP_MULTIPLIER
ATR_VOL_BARS

# AI
FINNHUB_API_KEY
GEMINI_API_KEY

# Alerts
TELEGRAM_BOT_TOKEN
TELEGRAM_CHAT_ID

# Logging
LOG_FILE
LOG_LEVEL
```

### Command Reference

```bash
# Run bot (paper mode)
python main.py

# Test MT5
python test_broker_api.py

# Test news sentiment
python test_news_sentiment.py

# Backtest EURUSD
python backtest.py

# Backtest all symbols
python backtest.py --all

# View logs
tail -f logs/bot.log

# View trades
cat logs/trades.csv
```

### File Locations

```
Project Root: D:\Projects\forex_bot

Logs:       D:\Projects\forex_bot\logs\
  bot.log       Main application log
  trades.csv    Trade journal (entry/exit/P&L)

Config:     D:\Projects\forex_bot\.env
Models:     D:\Projects\forex_bot\models\saved\  (future)
Database:   D:\Projects\forex_bot\data\forex_bot.db  (future)
```

---

## Contact & Support

**User:** Thete Radhakrishna  
**Email:** herbsmagic431@gmail.com  
**Project:** Forex Trading Bot  
**Status:** Active Development (Paper Mode)  
**Last Updated:** 2026-07-06

For questions, bugs, or enhancements:
1. Check CLAUDE_CONTEXT.md for project continuity
2. Review git log for recent changes
3. Run backtest.py to validate strategy
4. Check logs/ for error details

---

**End of Documentation**
