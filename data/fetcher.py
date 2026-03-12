"""
data/fetcher.py - Fetches live and historical OHLCV data from the broker API.
"""

import logging
import pandas as pd
import requests

logger = logging.getLogger(__name__)


class DataFetcher:
    def __init__(self, config):
        self.config  = config
        self.headers = {
            "Authorization": f"Bearer {config.BROKER_API_KEY}",
            "Content-Type" : "application/json",
        }

    # ── Historical data ───────────────────────────────────────────────────────
    def fetch_historical(
        self,
        pair: str,
        timeframe: str,
        start: str,
        end: str,
    ) -> pd.DataFrame:
        """Returns a DataFrame with columns: open, high, low, close, volume."""
        logger.info(f"Fetching historical {pair} [{timeframe}] {start} → {end}")

        url    = f"{self.config.BROKER_BASE_URL}/v3/instruments/{pair}/candles"
        params = {
            "granularity" : timeframe,
            "from"        : start,
            "to"          : end,
            "price"       : "M",  # midpoint
        }

        try:
            resp = requests.get(url, headers=self.headers, params=params, timeout=10)
            resp.raise_for_status()
            candles = resp.json().get("candles", [])
            return self._parse_candles(candles)
        except Exception as exc:
            logger.error(f"Failed to fetch historical data: {exc}")
            return pd.DataFrame()

    # ── Live / latest price ───────────────────────────────────────────────────
    def fetch_latest(self, pair: str) -> dict:
        """Returns the latest bid/ask for a currency pair."""
        url    = f"{self.config.BROKER_BASE_URL}/v3/instruments/{pair}/candles"
        params = {"count": 1, "granularity": self.config.TIMEFRAME, "price": "BA"}

        try:
            resp = requests.get(url, headers=self.headers, params=params, timeout=10)
            resp.raise_for_status()
            candle = resp.json()["candles"][-1]
            return {
                "pair" : pair,
                "bid"  : float(candle["bid"]["c"]),
                "ask"  : float(candle["ask"]["c"]),
                "time" : candle["time"],
            }
        except Exception as exc:
            logger.error(f"Failed to fetch latest price for {pair}: {exc}")
            return {}

    # ── Helpers ───────────────────────────────────────────────────────────────
    @staticmethod
    def _parse_candles(candles: list) -> pd.DataFrame:
        rows = []
        for c in candles:
            if c.get("complete"):
                rows.append(
                    {
                        "time"   : c["time"],
                        "open"   : float(c["mid"]["o"]),
                        "high"   : float(c["mid"]["h"]),
                        "low"    : float(c["mid"]["l"]),
                        "close"  : float(c["mid"]["c"]),
                        "volume" : int(c.get("volume", 0)),
                    }
                )
        df = pd.DataFrame(rows)
        if not df.empty:
            df["time"] = pd.to_datetime(df["time"])
            df.set_index("time", inplace=True)
        return df
