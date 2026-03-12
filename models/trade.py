"""
models/trade.py - Data models for trades and orders.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Order:
    pair        : str
    action      : str          # "BUY" | "SELL"
    lot_size    : float
    stop_loss   : float
    take_profit : float
    order_type  : str = "MARKET"
    comment     : str = ""


@dataclass
class Trade:
    order_id    : str
    pair        : str
    action      : str
    lot_size    : float
    entry_price : float
    stop_loss   : float
    take_profit : float
    open_time   : datetime        = field(default_factory=datetime.utcnow)
    close_time  : Optional[datetime] = None
    close_price : Optional[float]    = None
    pnl         : float           = 0.0
    status      : str             = "OPEN"   # OPEN | CLOSED | CANCELLED

    def close(self, close_price: float):
        self.close_price = close_price
        self.close_time  = datetime.utcnow()
        self.status      = "CLOSED"
        pip_value        = 0.0001 if "JPY" not in self.pair else 0.01
        direction        = 1 if self.action == "BUY" else -1
        self.pnl         = round(
            direction * (close_price - self.entry_price) / pip_value * self.lot_size, 2
        )
        return self
