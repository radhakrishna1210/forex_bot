"""
main.py - Forex Trading Bot
============================
Runs on a schedule:
  - Every hour at :01  -> scan all pairs, generate signals, place trades
  - Every day at 23:59 -> send daily summary, reset counters
  - On startup         -> send "Bot Started" Telegram alert

Never crashes. All errors are caught, logged, and sent to Telegram.
"""

import csv
import json
import logging
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

import schedule
import pandas as pd
import MetaTrader5 as mt5

from config import Config
from data.indicators import add_indicators
from data.intraday_indicators import add_intraday_indicators
from strategy.risk_manager import RiskManager, TradeProposal
from strategy.signal_models import generate_signal
from execution.broker_api import get_balance, place_order, get_open_trades, get_trade_profit
from alerts.telegram_bot import TelegramBot
from strategy.news_sentiment import get_news_signal
from mode_config import get_current_mode, get_mode_config, initialize_mode_system

# ── Logging ──────────────────────────────────────────────────────────────────

Path("logs").mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    handlers=[
        logging.FileHandler("logs/bot.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("forex_bot")

# ── Trade CSV log ────────────────────────────────────────────────────────────

TRADE_LOG = Path("logs/trades.csv")
TRADE_LOG_FIELDS = [
    "timestamp", "pair", "action", "entry", "sl", "tp",
    "lots", "confidence", "ticket", "mode",
]


def _log_trade_csv(
    pair: str, action: str, entry: float, sl: float, tp: float,
    lots: float, confidence: float, ticket: int, mode: str = "LIVE",
):
    """Append one row to logs/trades.csv. Creates the file with headers if needed."""
    write_header = not TRADE_LOG.exists()
    with open(TRADE_LOG, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=TRADE_LOG_FIELDS)
        if write_header:
            writer.writeheader()
        writer.writerow({
            "timestamp"  : datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            "pair"       : pair,
            "action"     : action,
            "entry"      : entry,
            "sl"         : sl,
            "tp"         : tp,
            "lots"       : lots,
            "confidence" : round(confidence, 1),
            "ticket"     : ticket,
            "mode"       : mode,
        })


# ── Dashboard status (for API) ──────────────────────────────────────────────

def _write_bot_status(last_signal: str = "—", open_trades: int = 0, daily_pnl: float = 0.0):
    """Write bot status to file for API dashboard."""
    try:
        status = {
            "status": "Running",
            "last_signal": last_signal,
            "open_trades": open_trades,
            "daily_pnl": round(daily_pnl, 2),
        }
        with open("bot_status.json", "w") as f:
            json.dump(status, f)
    except Exception as exc:
        logger.warning(f"Could not write bot status: {exc}")


# ── MT5 timeframe mapping ───────────────────────────────────────────────────

TIMEFRAMES = {
    "M1": mt5.TIMEFRAME_M1,   "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15, "M30": mt5.TIMEFRAME_M30,
    "H1": mt5.TIMEFRAME_H1,   "H4": mt5.TIMEFRAME_H4,
    "D1": mt5.TIMEFRAME_D1,
}

# ── Daily stats (reset each night) ──────────────────────────────────────────

_daily_trades = 0
_daily_wins   = 0
_daily_losses = 0
_daily_pnl    = 0.0

# ── Open trade tracking (for close monitoring) ───────────────────────────────
# Live mode: ticket → {pair, action, entry, sl, tp, lots}
_open_tickets: dict[int, dict] = {}
# Paper mode: list of simulated open trades
_paper_trades: list[dict] = []


def _reset_daily():
    global _daily_trades, _daily_wins, _daily_losses, _daily_pnl
    _daily_trades = 0
    _daily_wins   = 0
    _daily_losses = 0
    _daily_pnl    = 0.0


def _record_trade_result(pnl: float):
    global _daily_trades, _daily_wins, _daily_losses, _daily_pnl
    _daily_trades += 1
    _daily_pnl    += pnl
    if pnl >= 0:
        _daily_wins += 1
    else:
        _daily_losses += 1


# ── MT5 connection ───────────────────────────────────────────────────────────

def connect_mt5(config: Config) -> bool:
    """Initialise MT5 terminal and log in. Returns True on success."""
    if not mt5.initialize():
        logger.error(f"mt5.initialize() failed: {mt5.last_error()}")
        return False

    ok = mt5.login(
        login=config.MT5_LOGIN,
        password=config.MT5_PASSWORD,
        server=config.MT5_SERVER,
    )
    if not ok:
        logger.error(f"mt5.login() failed: {mt5.last_error()}")
        mt5.shutdown()
        return False

    info = mt5.account_info()
    logger.info(
        f"MT5 connected | account={info.login} "
        f"server={info.server} balance={info.balance} {info.currency}"
    )
    return True


# ── Data fetching ────────────────────────────────────────────────────────────

def fetch_candles(symbol: str, timeframe_str: str, n_bars: int = 300) -> pd.DataFrame:
    """Fetch the latest n_bars candles from MT5. Returns empty DataFrame on failure."""
    tf = TIMEFRAMES.get(timeframe_str)
    if tf is None:
        logger.error(f"Unknown timeframe '{timeframe_str}'")
        return pd.DataFrame()

    if not mt5.symbol_select(symbol, True):
        logger.error(f"Symbol '{symbol}' not available in Market Watch.")
        return pd.DataFrame()

    rates = mt5.copy_rates_from_pos(symbol, tf, 0, n_bars)
    if rates is None or len(rates) == 0:
        logger.error(f"No candle data for {symbol}: {mt5.last_error()}")
        return pd.DataFrame()

    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s")
    df = df[["time", "open", "high", "low", "close", "tick_volume"]].rename(
        columns={"tick_volume": "volume"},
    )
    df.set_index("time", inplace=True)
    return df


# ── Signal generation ────────────────────────────────────────────────────────
# Uses mode-aware signal generator from strategy/signal_models.py
# Automatically selects SWING or INTRADAY model based on current mode

def generate_mode_aware_signal(df: pd.DataFrame, pair: str, mode: str = "SWING") -> dict:
    """
    Mode-aware signal generator.

    Selects correct signal model based on trading mode.
    - SWING: Trend-following (4-voter system)
    - INTRADAY: Fast reversals (Stochastic, CCI, Momentum, Volume)

    Returns
    -------
    {
        "action"     : "BUY" | "SELL" | "HOLD",
        "close"      : latest close price,
        "atr"        : ATR_14 value for SL/TP,
        "confidence" : 0-100 score,
        "pair"       : symbol,
        "mode"       : trading mode used,
    }
    """
    # Add standard indicators
    df = add_indicators(df)

    # For INTRADAY, add fast indicators
    if mode == "INTRADAY":
        df = add_intraday_indicators(df)

    if len(df) < 5:
        return {"action": "HOLD", "pair": pair, "mode": mode}

    # Use mode-aware signal generator
    return generate_signal(df, pair, mode)


# ── Process one pair ─────────────────────────────────────────────────────────

def process_pair(
    symbol: str,
    config: Config,
    risk_mgr: RiskManager,
    telegram: TelegramBot,
):
    """Fetch data -> signal -> risk check -> place order -> alert -> log."""
    # 1. Fetch candles
    df = fetch_candles(symbol, config.TIMEFRAME, n_bars=300)
    if df.empty:
        logger.warning(f"{symbol}: no data, skipping.")
        return

    # 2. Generate signal (mode-aware: SWING or INTRADAY)
    mode = get_current_mode()
    sig = generate_mode_aware_signal(df, symbol, mode=mode)
    action = sig["action"]

    if action == "HOLD":
        return

    # 3. News sentiment check (5th voter — Gemini AI)
    if _config.FINNHUB_API_KEY and _config.GEMINI_API_KEY:
        news = get_news_signal(symbol, _config.FINNHUB_API_KEY, _config.GEMINI_API_KEY)

        if news["blocked"]:
            logger.info(f"{symbol}: Trade blocked by news — {news['reason']}")
            return

        news_action = news["action"]
        # Veto: if Gemini strongly disagrees with TA signal, skip
        if news_action not in ("HOLD", action) and news["confidence"] >= 65:
            logger.info(
                f"{symbol}: News veto — TA says {action} but Gemini says "
                f"{news_action} ({news['confidence']:.0f}%) — skipping"
            )
            return

        logger.info(
            f"{symbol}: News confirms {action} — "
            f"Gemini: {news_action} ({news['confidence']:.0f}%) | {news['reason']}"
        )

    # 4. Skip if already have same direction open
    open_trades = get_open_trades(symbol)
    for t in open_trades:
        direction = "BUY" if t.get("type", -1) == 0 else "SELL"
        if direction == action:
            logger.info(f"{symbol}: {action} already open, skipping.")
            return

    # 5. Compute SL / TP from ATR, using config multipliers
    entry = sig["close"]
    atr_val = sig["atr"]
    sl, tp = RiskManager.calc_sl_tp(
        action, entry, atr_val,
        sl_multiplier=config.ATR_SL_MULTIPLIER,
        tp_multiplier=config.ATR_TP_MULTIPLIER,
    )

    # 5. Risk check + position sizing
    balance = get_balance()
    proposal = TradeProposal(
        pair=symbol, action=action, entry_price=entry,
        stop_loss=sl, take_profit=tp,
    )

    if not risk_mgr.evaluate(proposal, balance):
        logger.info(f"{symbol}: risk manager rejected {action}.")
        return

    # 6. Place order — or simulate in paper mode
    if _config.PAPER_MODE:
        ticket = int(datetime.now(timezone.utc).timestamp())
        fill_price = entry
        trade_mode = "PAPER"
        logger.info(
            f"[PAPER] {symbol}: simulated {action} {proposal.lot_size} lots "
            f"@ {entry} | SL={sl} TP={tp}"
        )
    else:
        signal_dict = {"pair": symbol, "action": action}
        result = place_order(signal_dict, proposal.lot_size, sl, tp)

        if result is None:
            logger.error(f"{symbol}: order failed.")
            return

        ticket = result.get("order", 0)
        fill_price = result.get("price", entry)
        trade_mode = "LIVE"

    # 7. Track in risk manager
    risk_mgr.record_open(symbol, action, proposal.lot_size, fill_price, sl, tp)

    # Track ticket for close monitoring
    if _config.PAPER_MODE:
        _paper_trades.append({
            "pair"   : symbol,
            "action" : action,
            "entry"  : fill_price,
            "sl"     : sl,
            "tp"     : tp,
            "lots"   : proposal.lot_size,
            "ticket" : ticket,
            "balance_at_open": get_balance(),
        })
    else:
        _open_tickets[ticket] = {
            "pair"   : symbol,
            "action" : action,
            "entry"  : fill_price,
            "sl"     : sl,
            "tp"     : tp,
            "lots"   : proposal.lot_size,
        }

    # 8. Telegram alert
    telegram.trade_opened_alert(
        signal=action, pair=symbol, entry=fill_price,
        sl=sl, tp=tp, confidence=sig["confidence"],
    )

    # 9. CSV log
    _log_trade_csv(
        pair=symbol, action=action, entry=fill_price,
        sl=sl, tp=tp, lots=proposal.lot_size,
        confidence=sig["confidence"], ticket=ticket, mode=trade_mode,
    )

    logger.info(
        f"[{trade_mode}] [{mode}] TRADE | {action} {proposal.lot_size} {symbol} "
        f"@ {fill_price} | SL={sl} TP={tp} | ticket #{ticket}"
    )


# ── Trade close monitoring ────────────────────────────────────────────────────

def _handle_trade_close(pair: str, action: str, pnl: float, ticket: int = 0):
    """Common handler called when any trade (live or paper) is detected as closed."""
    _risk_mgr.record_close(pair, pnl)
    _record_trade_result(pnl)
    try:
        _telegram.trade_closed_alert(signal=action, profit=pnl, pips=round(abs(pnl) * 10, 1))
    except Exception:
        pass
    mode = "PAPER" if _config.PAPER_MODE else "LIVE"
    logger.info(
        f"[{mode}] CLOSED {action} {pair} | ticket #{ticket} | P&L={pnl:+.2f}"
    )


def _monitor_paper_trades():
    """Check each open paper trade against the latest candle's high/low."""
    global _paper_trades
    still_open = []

    for trade in _paper_trades:
        pair = trade["pair"]
        try:
            df = fetch_candles(pair, _config.TIMEFRAME, n_bars=5)
            if df.empty:
                still_open.append(trade)
                continue

            last   = df.iloc[-1]
            hi, lo = float(last["high"]), float(last["low"])
            action = trade["action"]
            sl, tp = trade["sl"], trade["tp"]

            # Estimate P&L using 1% risk rule on balance at open
            bal        = trade["balance_at_open"]
            risk_amt   = bal * (_config.MAX_RISK_PER_TRADE_PCT / 100)
            sl_dist    = abs(trade["entry"] - sl)
            tp_dist    = abs(tp - trade["entry"])
            r_multiple = (tp_dist / sl_dist) if sl_dist > 0 else 1.0

            closed = False
            if action == "BUY":
                if lo <= sl:
                    _handle_trade_close(pair, action, -risk_amt, trade["ticket"])
                    closed = True
                elif hi >= tp:
                    _handle_trade_close(pair, action, risk_amt * r_multiple, trade["ticket"])
                    closed = True
            else:  # SELL
                if hi >= sl:
                    _handle_trade_close(pair, action, -risk_amt, trade["ticket"])
                    closed = True
                elif lo <= tp:
                    _handle_trade_close(pair, action, risk_amt * r_multiple, trade["ticket"])
                    closed = True

            if not closed:
                still_open.append(trade)

        except Exception as exc:
            logger.error(f"monitor_paper_trades error for {pair}: {exc}")
            still_open.append(trade)

    _paper_trades = still_open


def _monitor_live_trades():
    """Detect live MT5 positions that closed since last cycle and record P&L."""
    if not _open_tickets:
        return

    current_tickets = {p["ticket"] for p in get_open_trades()}
    closed = [t for t in list(_open_tickets.keys()) if t not in current_tickets]

    for ticket in closed:
        trade = _open_tickets.pop(ticket)
        pnl   = get_trade_profit(ticket)
        if pnl is None:
            logger.warning(f"Could not retrieve P&L for closed ticket #{ticket} — recording 0")
            pnl = 0.0
        _handle_trade_close(trade["pair"], trade["action"], pnl, ticket)


def monitor_trades():
    """Check for closed trades and update risk manager + Telegram. Runs every 5 min."""
    try:
        if _config.PAPER_MODE:
            _monitor_paper_trades()
        else:
            _monitor_live_trades()
    except Exception as exc:
        logger.exception(f"monitor_trades error: {exc}")


# ── Scheduled jobs ───────────────────────────────────────────────────────────

_config: Config         = None  # type: ignore
_risk_mgr: RiskManager  = None  # type: ignore
_telegram: TelegramBot  = None  # type: ignore


def trading_cycle():
    """Run once per hour at :01. Scans all pairs."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    logger.info(f"=== Trading cycle started at {now} ===")

    monitor_trades()  # check for any closed trades before opening new ones
    for symbol in _config.TRADING_PAIRS:
        try:
            process_pair(symbol, _config, _risk_mgr, _telegram)
        except Exception as exc:
            msg = f"Error processing {symbol}: {exc}"
            logger.exception(msg)
            try:
                _telegram.error_alert(msg)
            except Exception:
                pass

    # Update dashboard status
    try:
        open_count = len(_paper_trades) if _config.PAPER_MODE else len(_open_tickets)
        _write_bot_status(
            last_signal="—",  # Could track this more precisely
            open_trades=open_count,
            daily_pnl=_daily_pnl,
        )
    except Exception as exc:
        logger.warning(f"Could not update bot status: {exc}")

    logger.info("=== Trading cycle complete ===")


def daily_summary():
    """Run once per day at 23:59. Sends summary and resets counters."""
    logger.info("=== Daily summary ===")
    try:
        balance = get_balance()
        total = _daily_trades
        win_rate = (_daily_wins / max(total, 1)) * 100
        _telegram.daily_summary_alert(
            trades=total,
            win_rate=win_rate,
            net_profit=_daily_pnl,
            balance=balance,
        )
        logger.info(
            f"Daily stats: trades={total} wins={_daily_wins} "
            f"losses={_daily_losses} pnl={_daily_pnl:.2f} balance={balance:.2f}"
        )
    except Exception as exc:
        logger.exception(f"Daily summary error: {exc}")
        try:
            _telegram.error_alert(f"Daily summary failed: {exc}")
        except Exception:
            pass

    _reset_daily()
    _risk_mgr._roll_daily()
    logger.info("Daily counters reset.")


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    global _config, _risk_mgr, _telegram

    # ── 0. Initialize mode system ────────────────────────────────────────────
    initialize_mode_system("SWING")  # Default to SWING, loads from trading_mode.json if exists
    current_mode = get_current_mode()
    logger.info(f"Trading mode: {current_mode}")

    _config   = Config()
    _risk_mgr = RiskManager(_config)
    _telegram = TelegramBot(_config.TELEGRAM_BOT_TOKEN, _config.TELEGRAM_CHAT_ID)

    # ── 1. Connect to MT5 ────────────────────────────────────────────────────
    mode_label = "PAPER MODE (no real orders)" if _config.PAPER_MODE else "LIVE MODE"
    logger.info(f"Forex Bot starting... [{mode_label}] [{current_mode} Mode]")

    if not connect_mt5(_config):
        logger.error("Could not connect to MT5. Exiting.")
        _telegram.error_alert("Bot failed to connect to MT5 on startup.")
        return

    # ── 2. Startup Telegram alert ────────────────────────────────────────────
    balance = get_balance()
    _telegram.bot_started(_config.TRADING_PAIRS, _config.TIMEFRAME)
    logger.info(
        f"Bot started | pairs={_config.TRADING_PAIRS} "
        f"tf={_config.TIMEFRAME} balance=${balance:,.2f}"
    )

    # ── 3. Schedule jobs ─────────────────────────────────────────────────────
    schedule.every().hour.at(":01").do(trading_cycle)
    schedule.every(5).minutes.do(monitor_trades)
    schedule.every().day.at("23:59").do(daily_summary)

    logger.info("Scheduled: trading_cycle at :01 every hour")
    logger.info("Scheduled: monitor_trades every 5 minutes")
    logger.info("Scheduled: daily_summary at 23:59 every day")

    # ── 4. Run first cycle immediately ───────────────────────────────────────
    trading_cycle()

    # ── 5. Loop forever ──────────────────────────────────────────────────────
    try:
        while True:
            try:
                schedule.run_pending()
                time.sleep(1)
            except Exception as exc:
                logger.exception(f"Scheduler error: {exc}")
                try:
                    _telegram.error_alert(f"Scheduler error: {exc}")
                except Exception:
                    pass
                time.sleep(60)

    except KeyboardInterrupt:
        logger.info("Bot stopped by user (Ctrl+C).")
        _telegram.bot_stopped("KeyboardInterrupt")

    finally:
        # Send final summary before shutting down
        try:
            daily_summary()
        except Exception:
            pass
        mt5.shutdown()
        logger.info("MT5 connection closed. Goodbye.")


if __name__ == "__main__":
    main()
