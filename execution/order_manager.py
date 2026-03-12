"""
execution/order_manager.py
───────────────────────────
Tracks and manages open trade records in memory (and optionally SQLite).
Provides helpers for checking duplicate trades, trailing stops, and
retrieving unrealised PnL.
"""

import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

DB_PATH = Path("data/forex_bot.db")
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


# ── Database setup ────────────────────────────────────────────────────────────

@contextmanager
def _db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with _db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS trades (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket       INTEGER UNIQUE,
                symbol       TEXT,
                action       TEXT,
                volume       REAL,
                entry_price  REAL,
                stop_loss    REAL,
                take_profit  REAL,
                open_time    TEXT,
                close_time   TEXT,
                close_price  REAL,
                pnl          REAL,
                status       TEXT DEFAULT 'OPEN',
                comment      TEXT
            )
            """
        )
    logger.info(f"Database initialised at {DB_PATH}")


# ── Trade record operations ───────────────────────────────────────────────────

def record_open(
    ticket     : int,
    symbol     : str,
    action     : str,
    volume     : float,
    entry_price: float,
    stop_loss  : float,
    take_profit: float,
    comment    : str = "",
):
    with _db() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO trades
              (ticket, symbol, action, volume, entry_price, stop_loss, take_profit, open_time, status, comment)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?)
            """,
            (ticket, symbol, action, volume, entry_price, stop_loss, take_profit,
             datetime.utcnow().isoformat(), comment),
        )
    logger.info(f"Trade #{ticket} recorded (OPEN).")


def record_close(ticket: int, close_price: float, pnl: float):
    with _db() as conn:
        conn.execute(
            """
            UPDATE trades SET status='CLOSED', close_time=?, close_price=?, pnl=?
            WHERE ticket=?
            """,
            (datetime.utcnow().isoformat(), close_price, pnl, ticket),
        )
    logger.info(f"Trade #{ticket} closed | PnL: {pnl:+.2f}")


def get_open_trades() -> list[dict]:
    with _db() as conn:
        rows = conn.execute("SELECT * FROM trades WHERE status='OPEN'").fetchall()
    return [dict(r) for r in rows]


def get_trade(ticket: int) -> Optional[dict]:
    with _db() as conn:
        row = conn.execute("SELECT * FROM trades WHERE ticket=?", (ticket,)).fetchone()
    return dict(row) if row else None


def already_open(symbol: str, action: str) -> bool:
    """Prevent duplicate trades on the same symbol+direction."""
    trades = get_open_trades()
    return any(t["symbol"] == symbol and t["action"] == action for t in trades)


# ── Summary helpers ───────────────────────────────────────────────────────────

def get_daily_pnl() -> float:
    today = datetime.utcnow().date().isoformat()
    with _db() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(pnl), 0) FROM trades WHERE status='CLOSED' AND close_time LIKE ?",
            (f"{today}%",),
        ).fetchone()
    return float(row[0])


def get_trade_summary() -> dict:
    with _db() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status='OPEN'   THEN 1 ELSE 0 END) AS open,
                SUM(CASE WHEN status='CLOSED' THEN 1 ELSE 0 END) AS closed,
                COALESCE(SUM(CASE WHEN status='CLOSED' THEN pnl END), 0) AS total_pnl,
                COALESCE(MAX(CASE WHEN status='CLOSED' THEN pnl END), 0) AS best_trade,
                COALESCE(MIN(CASE WHEN status='CLOSED' THEN pnl END), 0) AS worst_trade
            FROM trades
            """
        ).fetchone()
    return dict(row)
