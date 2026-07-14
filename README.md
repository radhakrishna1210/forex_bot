# Forex Trading Bot

An automated forex trading bot built in Python that connects to **MetaTrader 5**, generates trade signals using technical analysis + AI-powered news sentiment, manages risk, and sends real-time **Telegram alerts**.

---

## Features

- **4-Voter TA Signal Engine** — EMA crossover, RSI, MACD histogram, EMA trend alignment
- **ATR Volatility Gate** — only trades in trending markets, skips choppy/ranging conditions
- **AI News Sentiment** — fetches live forex news via Finnhub and scores it with Google Gemini AI
- **High-Impact Event Blocker** — automatically skips trades 2 hours before NFP, CPI, FOMC
- **1% Risk Rule** — position sizing based on account balance and ATR stop-loss distance
- **Pre-Trade Guards** — max 3 open trades, 5% daily loss limit, 4-loss streak halt
- **Paper Mode** — simulate trades with no real orders (safe for testing)
- **Live Mode** — places real MT5 orders with auto fill-mode detection (FOK/IOC/RETURN)
- **Trade Close Monitor** — detects SL/TP hits in paper mode, tracks live P&L from MT5 history
- **Telegram Alerts** — trade open/close, daily summary, error notifications
- **Backtest Engine** — 3-year H1 historical backtest with forward-scan outcome resolution
- **FastAPI Dashboard** — REST API backend + React frontend for live monitoring
- **Multi-Symbol Support** — EURUSD, GBPUSD, XAUUSD (configurable)

---

## Architecture

```
forex_bot/
├── main.py                    # Entry point — scheduler, signal→trade loop
├── backtest.py                # Historical backtest engine
├── api_server.py              # FastAPI REST API for dashboard
├── config.py                  # All settings loaded from .env
├── test_broker_api.py         # MT5 smoke test
├── test_news_sentiment.py     # News + Gemini integration test
│
├── strategy/
│   ├── risk_manager.py        # Position sizing, guards, streak tracking
│   ├── signal_engine.py       # TA + ML signal voting
│   └── news_sentiment.py      # Finnhub news + Gemini AI sentiment
│
├── data/
│   └── indicators.py          # add_indicators() — EMA, RSI, MACD, ATR, BB
│
├── execution/
│   └── broker_api.py          # MT5 interface — place/close orders, P&L history
│
├── alerts/
│   └── telegram_bot.py        # Telegram alerts
│
└── dashboard-ui/              # React frontend
```

---

## Signal Logic

Every hour, for each trading pair:

```
1. Fetch 300 H1 candles from MT5
2. ATR Gate: skip if ATR_14 ≤ 50-bar ATR average (ranging market)
3. 4 TA Voters:
   - EMA crossover (EMA_20 vs EMA_50)
   - RSI < 35 → BUY  |  RSI > 65 → SELL
   - MACD histogram crossover
   - EMA_20/50/200 trend alignment
   → Score ≥ +2 → BUY  |  Score ≤ -2 → SELL
4. News Sentiment (5th voter via Gemini AI):
   - Block if high-impact event within 2 hours
   - Veto if Gemini strongly disagrees with TA signal (≥65% confidence)
5. Risk Manager: max trades / daily loss / loss streak checks
6. Position sizing: 1% risk rule based on ATR stop-loss distance
7. Place order (paper or live) → Telegram alert → CSV log
```

---

## Backtest Results (EURUSD H1)

Best configuration (tuned over multiple runs):

| Parameter | Value |
|-----------|-------|
| ATR SL multiplier | 1.5x |
| ATR TP multiplier | 2.5x |
| RSI thresholds | 35 / 65 |
| Score minimum | 2 / 4 voters |
| ATR volatility filter | 50-bar average |

| Metric | Result |
|--------|--------|
| Win Rate | 45.6% |
| Net Return | +13.81% |
| Max Drawdown | 4.28% |
| Risk:Reward | 1:1.67 |
| Total Trades | 57 |

> The ATR volatility filter was the single most impactful improvement — cuts drawdown significantly by filtering out choppy market noise.

---

## Prerequisites

- Python 3.10+
- MetaTrader 5 terminal installed and running
- MT5 demo or live account
- Telegram bot token + chat ID
- Finnhub API key (free at [finnhub.io](https://finnhub.io))
- Google Gemini API key (free at [aistudio.google.com](https://aistudio.google.com))

---

## Installation

```bash
# Clone the repo
git clone https://github.com/radhakrishna1210/forex_bot.git
cd forex_bot

# Install dependencies
pip install MetaTrader5 pandas pandas-ta python-dotenv requests schedule fastapi uvicorn google-generativeai
```

---

## Configuration

Copy `.env` and fill in your values:

```ini
# MetaTrader 5
MT5_LOGIN=your_account_number
MT5_PASSWORD=your_password
MT5_SERVER=MetaQuotes-Demo

# Trading
TRADING_PAIRS=EURUSD,GBPUSD,XAUUSD
TIMEFRAME=H1
PAPER_MODE=True              # Set False for live trading

# Risk
MAX_RISK_PER_TRADE_PCT=1.0
MAX_OPEN_TRADES=5
MAX_DAILY_LOSS_PCT=3.0
ATR_SL_MULTIPLIER=1.5
ATR_TP_MULTIPLIER=2.5
ATR_VOL_BARS=50

# News & AI Sentiment
FINNHUB_API_KEY=your_finnhub_key
GEMINI_API_KEY=your_gemini_key

# Telegram
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_CHAT_ID=your_chat_id
```

---

## Running

```bash
# Run in paper mode (safe — no real orders)
python main.py

# Run backtest on EURUSD
python backtest.py

# Run backtest on all pairs
python backtest.py --all

# Test news + Gemini sentiment
python test_news_sentiment.py

# Start API server (dashboard backend)
python api_server.py

# Start dashboard frontend
cd dashboard-ui && npm start
```

> **Note:** MT5 terminal must be open and logged in before running `main.py` or `backtest.py`. The forex market is closed on weekends — run on weekdays for live data.

---

## Telegram Alerts

The bot sends alerts for:

| Event | Alert |
|-------|-------|
| Bot started | Pairs, timeframe, balance |
| Trade opened | Pair, direction, entry, SL, TP, R:R, confidence |
| Trade closed | Win/Loss, P&L, pips |
| Daily summary | Trades, win rate, net P&L, balance |
| Error | Error message with timestamp |

---

## Dashboard API Endpoints

Start with `python api_server.py` → `http://localhost:8000`

| Endpoint | Description |
|----------|-------------|
| `GET /api/account` | Balance, equity, margin, currency |
| `GET /api/trades` | Trade history from CSV log |
| `GET /api/open-trades` | Live open MT5 positions |
| `GET /api/signals` | Current TA signals for all pairs |
| `GET /api/prices` | Latest bid/ask for all pairs |
| `GET /api/candles/{pair}` | OHLCV candle data for charting |
| `GET /api/config` | Current bot configuration |
| `POST /api/config` | Update config values live |
| `GET /api/health` | Health check |

Interactive docs: `http://localhost:8000/docs`

---

## Switching AI Provider

The news sentiment module is designed for easy provider swap.

Currently using **Google Gemini**. To switch to **Anthropic Claude**:

1. Add `ANTHROPIC_API_KEY=your_key` to `.env`
2. In `strategy/news_sentiment.py`, change one line in `get_news_signal()`:
   ```python
   # From:
   result = _analyze_gemini(headlines, symbol, gemini_key)
   # To:
   result = _analyze_claude(headlines, symbol, anthropic_key)
   ```

---

## Risk Disclaimer

This bot is for **educational and research purposes only**. Forex trading carries significant financial risk. Always test in paper mode before going live. Past backtest performance does not guarantee future results.

---

## License

MIT
