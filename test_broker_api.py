"""
test_broker_api.py - Smoke test for execution/broker_api.py

Connects to MT5, places a tiny 0.01-lot BUY on EURUSD,
prints the result, then closes it immediately.

Run:  python test_broker_api.py
"""

import sys
import time
from pathlib import Path

# Fix Windows console encoding
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import MetaTrader5 as mt5
from config import Config
from execution.broker_api import get_balance, place_order, get_open_trades, close_trade


def main():
    config = Config()

    # ── Connect ───────────────────────────────────────────────────────────────
    print("\n── Step 0: Connect to MT5 ─────────────────────────────────")
    if not mt5.initialize():
        print(f"   FAIL  mt5.initialize() — {mt5.last_error()}")
        print("   Is MetaTrader 5 running?")
        sys.exit(1)

    if not mt5.login(config.MT5_LOGIN, config.MT5_PASSWORD, config.MT5_SERVER):
        print(f"   FAIL  mt5.login() — {mt5.last_error()}")
        mt5.shutdown()
        sys.exit(1)
    print("   OK    Connected")

    try:
        # ── 1. Balance ────────────────────────────────────────────────────────
        print("\n── Step 1: Get account balance ────────────────────────────")
        balance = get_balance()
        print(f"   Balance: ${balance:,.2f}")

        if balance == 0.0:
            print("   FAIL  balance is zero — aborting.")
            return

        # ── 2. Place order ────────────────────────────────────────────────────
        print("\n── Step 2: Place BUY 0.01 EURUSD ─────────────────────────")

        tick = mt5.symbol_info_tick("EURUSD")
        if tick is None:
            mt5.symbol_select("EURUSD", True)
            time.sleep(0.5)
            tick = mt5.symbol_info_tick("EURUSD")

        if tick is None:
            print(f"   FAIL  no tick data for EURUSD — {mt5.last_error()}")
            return

        ask = tick.ask
        sl  = round(ask - 0.0050, 5)   # 50 pips below entry
        tp  = round(ask + 0.0100, 5)   # 100 pips above entry
        print(f"   Ask price : {ask}")
        print(f"   SL        : {sl}  (−50 pips)")
        print(f"   TP        : {tp}  (+100 pips)")

        signal = {"pair": "EURUSD", "action": "BUY"}
        result = place_order(signal, size=0.01, sl=sl, tp=tp)

        # ── 3. Print result ───────────────────────────────────────────────────
        print("\n── Step 3: Order result ───────────────────────────────────")
        if result is None:
            print("   FAIL  order was not placed (see logs above).")
            return

        ticket = result.get("order", 0)
        print(f"   Ticket  : #{ticket}")
        print(f"   Price   : {result.get('price', 'N/A')}")
        print(f"   Volume  : {result.get('volume', 'N/A')}")
        print(f"   Retcode : {result.get('retcode', 'N/A')}")

        # Quick sanity check: trade should appear in open list
        time.sleep(1)
        open_trades = get_open_trades("EURUSD")
        found = any(t["ticket"] == ticket for t in open_trades)
        print(f"   Open EURUSD trades: {len(open_trades)}  "
              f"(ticket #{ticket} {'found' if found else 'NOT FOUND'})")

        # ── 4. Close ──────────────────────────────────────────────────────────
        print(f"\n── Step 4: Close ticket #{ticket} ────────────────────────")
        closed = close_trade(ticket)
        if closed:
            print("   OK    Position closed")
        else:
            print("   FAIL  could not close position")
            return

        # Verify it's gone
        time.sleep(0.5)
        remaining = get_open_trades("EURUSD")
        still_open = any(t["ticket"] == ticket for t in remaining)
        if not still_open:
            print(f"   OK    #{ticket} confirmed removed from open trades")
        else:
            print(f"   WARN  #{ticket} still appears in open trades")

    finally:
        mt5.shutdown()
        print("\n── Done ───────────────────────────────────────────────────")
        print("   MT5 connection closed.\n")


if __name__ == "__main__":
    main()
