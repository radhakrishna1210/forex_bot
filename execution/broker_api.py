"""
execution/broker_api.py
────────────────────────
MetaTrader 5 broker interface.

Provides five core operations:
    get_balance()                → current account balance
    place_order(signal,size,sl,tp) → market order with SL/TP
    get_open_trades()            → list of open positions
    close_trade(ticket)          → close one position by ticket
    close_all()                  → emergency close every position

All MT5 calls are wrapped in try/except so the bot degrades gracefully
when the terminal is unavailable (returns safe defaults / mock values).
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

try:
    import MetaTrader5 as mt5
    MT5_AVAILABLE = True
except ImportError:
    MT5_AVAILABLE = False
    logger.warning("MetaTrader5 not installed — broker_api running in mock mode.")

MAGIC     = 202400
DEVIATION = 20
COMMENT   = "forex_bot"


def _filling_mode(symbol: str) -> int:
    """Auto-detect the supported order filling mode for a symbol."""
    if not MT5_AVAILABLE:
        return 0
    info = mt5.symbol_info(symbol)
    if info is None:
        return mt5.ORDER_FILLING_FOK
    modes = info.filling_mode
    if modes & 1:          # FOK supported
        return mt5.ORDER_FILLING_FOK
    if modes & 2:          # IOC supported
        return mt5.ORDER_FILLING_IOC
    return mt5.ORDER_FILLING_RETURN


# ── 1. get_balance ────────────────────────────────────────────────────────────

def get_balance() -> float:
    """Return current account balance.  Returns 0.0 on failure."""
    if not MT5_AVAILABLE:
        logger.warning("[MOCK] get_balance → 10000.0")
        return 10_000.0
    try:
        info = mt5.account_info()
        if info is None:
            logger.error(f"get_balance: account_info returned None — {mt5.last_error()}")
            return 0.0
        return float(info.balance)
    except Exception as exc:
        logger.error(f"get_balance error: {exc}")
        return 0.0


# ── 2. place_order ────────────────────────────────────────────────────────────

def place_order(
    signal: dict,
    size: float,
    sl: float,
    tp: float,
) -> Optional[dict]:
    """
    Place a market order on MT5.

    Parameters
    ----------
    signal : dict with "pair" (symbol str) and "action" ("BUY" | "SELL")
    size   : lot size  (e.g. 0.10)
    sl     : stop-loss price
    tp     : take-profit price

    Returns
    -------
    Trade-result dict on success (keys: order, price, volume, …), None on failure.
    """
    pair   = signal.get("pair", "")
    action = signal.get("action", "").upper()

    if action not in ("BUY", "SELL"):
        logger.error(f"place_order: invalid action '{action}' — must be BUY or SELL.")
        return None
    if size <= 0:
        logger.error(f"place_order: invalid size {size} — must be > 0.")
        return None

    if not MT5_AVAILABLE:
        logger.warning(f"[MOCK] place_order {action} {size} {pair} SL={sl} TP={tp}")
        return {"retcode": 0, "order": 0, "price": 0.0, "mock": True}

    try:
        # Ensure the symbol is visible in Market Watch
        if not mt5.symbol_select(pair, True):
            logger.error(f"place_order: symbol '{pair}' not available in Market Watch.")
            return None

        tick = mt5.symbol_info_tick(pair)
        if tick is None:
            logger.error(f"place_order: no tick data for {pair} — {mt5.last_error()}")
            return None

        price      = tick.ask if action == "BUY" else tick.bid
        order_type = mt5.ORDER_TYPE_BUY if action == "BUY" else mt5.ORDER_TYPE_SELL

        request = {
            "action"      : mt5.TRADE_ACTION_DEAL,
            "symbol"      : pair,
            "volume"      : float(size),
            "type"        : order_type,
            "price"       : price,
            "sl"          : float(sl),
            "tp"          : float(tp),
            "deviation"   : DEVIATION,
            "magic"       : MAGIC,
            "comment"     : COMMENT,
            "type_time"   : mt5.ORDER_TIME_GTC,
            "type_filling": _filling_mode(pair),
        }

        result = mt5.order_send(request)
        if result is None:
            logger.error(f"place_order: order_send returned None — {mt5.last_error()}")
            return None
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            logger.error(
                f"place_order: rejected — retcode={result.retcode} "
                f"comment='{result.comment}'"
            )
            return None

        logger.info(
            f"Order filled | {action} {size} {pair} @ {result.price} | "
            f"ticket #{result.order} | SL={sl} TP={tp}"
        )
        return result._asdict()

    except Exception as exc:
        logger.error(f"place_order error: {exc}")
        return None


# ── 3. get_open_trades ────────────────────────────────────────────────────────

def get_open_trades(symbol: Optional[str] = None) -> list[dict]:
    """
    Return all open positions, optionally filtered by symbol.

    Each dict contains MT5 position fields: ticket, symbol, type, volume,
    price_open, sl, tp, profit, etc.
    """
    if not MT5_AVAILABLE:
        logger.warning("[MOCK] get_open_trades → []")
        return []

    try:
        if symbol:
            positions = mt5.positions_get(symbol=symbol)
        else:
            positions = mt5.positions_get()

        if positions is None:
            err = mt5.last_error()
            # (1, "No positions") is normal when there are zero positions
            if err and err[0] != 1:
                logger.error(f"get_open_trades: positions_get failed — {err}")
            return []

        return [p._asdict() for p in positions]

    except Exception as exc:
        logger.error(f"get_open_trades error: {exc}")
        return []


# ── 4. close_trade ────────────────────────────────────────────────────────────

def close_trade(ticket: int) -> bool:
    """
    Close a specific open position by its ticket number.

    Automatically looks up the position's symbol, volume, and direction
    from MT5 so the caller only needs the ticket.
    """
    if not MT5_AVAILABLE:
        logger.warning(f"[MOCK] close_trade ticket #{ticket}")
        return True

    try:
        positions = mt5.positions_get(ticket=ticket)
        if not positions:
            logger.error(f"close_trade: no open position with ticket #{ticket}")
            return False

        pos = positions[0]

        # Reverse the direction to close
        if pos.type == mt5.ORDER_TYPE_BUY:
            close_type = mt5.ORDER_TYPE_SELL
        else:
            close_type = mt5.ORDER_TYPE_BUY

        tick = mt5.symbol_info_tick(pos.symbol)
        if tick is None:
            logger.error(
                f"close_trade #{ticket}: no tick for {pos.symbol} — {mt5.last_error()}"
            )
            return False

        price = tick.bid if pos.type == mt5.ORDER_TYPE_BUY else tick.ask

        request = {
            "action"      : mt5.TRADE_ACTION_DEAL,
            "symbol"      : pos.symbol,
            "volume"      : pos.volume,
            "type"        : close_type,
            "position"    : ticket,
            "price"       : price,
            "deviation"   : DEVIATION,
            "magic"       : MAGIC,
            "comment"     : "close_forex_bot",
            "type_time"   : mt5.ORDER_TIME_GTC,
            "type_filling": _filling_mode(pos.symbol),
        }

        result = mt5.order_send(request)
        if result is None:
            logger.error(
                f"close_trade #{ticket}: order_send returned None — {mt5.last_error()}"
            )
            return False
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            logger.error(
                f"close_trade #{ticket}: rejected — retcode={result.retcode} "
                f"comment='{result.comment}'"
            )
            return False

        logger.info(f"Position #{ticket} closed @ {result.price}")
        return True

    except Exception as exc:
        logger.error(f"close_trade #{ticket} error: {exc}")
        return False


# ── 5. close_all ──────────────────────────────────────────────────────────────

def close_all() -> int:
    """
    Emergency-close every open position.

    Returns the number of positions successfully closed.
    """
    positions = get_open_trades()
    if not positions:
        logger.info("close_all: no open positions.")
        return 0

    closed = 0
    for pos in positions:
        ticket = pos.get("ticket", 0)
        if close_trade(ticket):
            closed += 1
        else:
            logger.error(f"close_all: failed to close ticket #{ticket}")

    logger.info(f"close_all: closed {closed}/{len(positions)} positions.")
    return closed



# ── 6. get_trade_profit ───────────────────────────────────────────────────────

def get_trade_profit(ticket: int) -> Optional[float]:
    """
    Return realised P&L for a closed MT5 position from deal history.

    Sums all deals for the given position ticket (opening deal has profit=0;
    the closing deal carries the actual P&L).  Returns None if not found.
    """
    if not MT5_AVAILABLE:
        return None
    try:
        deals = mt5.history_deals_get(position=ticket)
        if deals is None or len(deals) == 0:
            return None
        return float(sum(d.profit for d in deals))
    except Exception as exc:
        logger.error(f"get_trade_profit #{ticket}: {exc}")
        return None
# main.py imports these three names; keep them working.

def get_account_info() -> dict:
    """Wrapper that returns a dict with balance, equity, margin_free, etc."""
    if not MT5_AVAILABLE:
        return {"balance": 10_000, "equity": 10_000, "margin_free": 10_000}
    try:
        info = mt5.account_info()
        if info is None:
            return {}
        return {
            k: getattr(info, k)
            for k in ("login", "balance", "equity", "margin_free", "currency")
        }
    except Exception as exc:
        logger.error(f"get_account_info error: {exc}")
        return {}


def get_open_positions(symbol: Optional[str] = None) -> list[dict]:
    """Alias for get_open_trades (kept for backward compatibility)."""
    return get_open_trades(symbol)


def place_market_order(
    symbol: str,
    action: str,
    volume: float,
    stop_loss: float,
    take_profit: float,
    **_kw,
) -> Optional[dict]:
    """Alias for place_order (kept for backward compatibility)."""
    return place_order({"pair": symbol, "action": action}, volume, stop_loss, take_profit)
