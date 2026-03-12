"""
execution/broker.py - Handles order placement and trade management via the broker REST API.
"""

import logging
import requests
from models.trade import Order, Trade

logger = logging.getLogger(__name__)


class Broker:
    def __init__(self, config):
        self.config   = config
        self.base_url = config.BROKER_BASE_URL
        self.headers  = {
            "Authorization": f"Bearer {config.BROKER_API_KEY}",
            "Content-Type" : "application/json",
        }

    # ── Order execution ───────────────────────────────────────────────────────
    def place_order(self, order: Order) -> dict:
        url     = f"{self.base_url}/v3/accounts/{self.config.BROKER_ACCOUNT_ID}/orders"
        payload = {
            "order": {
                "type"               : order.order_type,
                "instrument"         : order.pair,
                "units"              : str(int(order.lot_size * 100_000))
                                       if order.action == "BUY"
                                       else str(-int(order.lot_size * 100_000)),
                "stopLossOnFill"     : {"price": str(order.stop_loss)},
                "takeProfitOnFill"   : {"price": str(order.take_profit)},
                "timeInForce"        : "FOK",
            }
        }
        try:
            resp = requests.post(url, json=payload, headers=self.headers, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            logger.info(f"Order placed: {data}")
            return data
        except Exception as exc:
            logger.error(f"Failed to place order: {exc}")
            return {}

    # ── Account info ──────────────────────────────────────────────────────────
    def get_account_balance(self) -> float:
        url = f"{self.base_url}/v3/accounts/{self.config.BROKER_ACCOUNT_ID}/summary"
        try:
            resp = requests.get(url, headers=self.headers, timeout=10)
            resp.raise_for_status()
            return float(resp.json()["account"]["balance"])
        except Exception as exc:
            logger.error(f"Failed to get balance: {exc}")
            return 0.0

    def get_open_trades(self) -> list:
        url = f"{self.base_url}/v3/accounts/{self.config.BROKER_ACCOUNT_ID}/openTrades"
        try:
            resp = requests.get(url, headers=self.headers, timeout=10)
            resp.raise_for_status()
            return resp.json().get("trades", [])
        except Exception as exc:
            logger.error(f"Failed to get open trades: {exc}")
            return []

    # ── Risk guard ────────────────────────────────────────────────────────────
    def can_open_trade(self) -> bool:
        open_trades = self.get_open_trades()
        if len(open_trades) >= self.config.MAX_OPEN_TRADES:
            logger.warning("Max open trades reached — skipping new order.")
            return False
        return True
