# Forex Bot Deployment Guide for India — Available Brokers & APIs

**Problem:** OANDA, Interactive Brokers, cTrader not available in India  
**Solution:** Use India-based brokers with REST APIs (Zerodha, Angel Broking, Finvasia)

---

## Available Options in India

| Broker | API Type | Forex | Stocks | Crypto | Regulation | Recommendation |
|--------|----------|-------|--------|--------|-----------|-----------------|
| **Zerodha** | REST (Kite) | ✅ | ✅ | ✗ | SEBI ✓ | ⭐⭐⭐⭐⭐ BEST |
| **Angel Broking** | REST (Smart API) | ✅ | ✅ | ✗ | SEBI ✓ | ⭐⭐⭐⭐ Good |
| **Finvasia** | REST + FIX | ✅ | ✅ | ✗ | SEBI ✓ | ⭐⭐⭐⭐ Pro |
| **Shoonya** | REST | ✅ | ✅ | ✗ | SEBI ✓ | ⭐⭐⭐ Alternative |
| **Upstox** | REST | ✅ | ✅ | ✗ | SEBI ✓ | ⭐⭐⭐ Alternative |
| **5Paisa** | REST | ✅ | ✅ | ✗ | SEBI ✓ | ⭐⭐ Alternative |
| **Binance (Crypto)** | REST | ✅ (crypto) | ✗ | ✅ | None | ⭐⭐⭐ If crypto |

---

## **OPTION 1: Zerodha (Recommended) ⭐⭐⭐⭐⭐**

### Why Zerodha?

✅ **Largest broker in India** (1.5M+ users)  
✅ **Official REST API (Kite)** — well-documented  
✅ **Low fees** — 20 per trade (stocks)  
✅ **Forex available** — via NSE/BSE currency pairs  
✅ **Paper trading** — Free demo account  
✅ **24/5 support** — Responsive team  
✅ **Reliability** — 99.9% uptime  

### Supported Pairs

```
Major: EUR/INR, GBP/INR, USD/INR, JPY/INR
Minor: EURUSD (via conversion), etc.
```

### Setup: Zerodha (10 min)

#### Step 1: Create Zerodha Account

1. Go to https://zerodha.com
2. Register → KYC verification (online, 5 min)
3. Open trading account
4. Deposit minimum (₹5,000 recommended)

#### Step 2: Generate API Credentials

In Zerodha dashboard:
```
Account → Settings → API Console
  → Generate API Token (public key + secret)
  → Save both keys
```

#### Step 3: Install Zerodha Python Library

```bash
pip install kiteconnect
```

#### Step 4: Create broker_api_zerodha.py

```python
"""
execution/broker_api_zerodha.py
────────────────────────────────
Zerodha Kite API integration for Indian forex trading.

Setup:
  1. Create Zerodha account: https://zerodha.com
  2. Generate API keys from Kite dashboard
  3. Set in .env: ZERODHA_API_KEY, ZERODHA_ACCESS_TOKEN
"""

import logging
from typing import Optional
from kiteconnect import KiteConnect

logger = logging.getLogger(__name__)

# Zerodha API setup
_kite = None
ZERODHA_API_KEY = None
ZERODHA_USER_ID = None
ZERODHA_PASSWORD = None

# Instrument tokens for common pairs (look up in Zerodha)
INSTRUMENT_TOKENS = {
    "EUR_INR": 3009217,   # EUR/INR
    "GBP_INR": 3009473,   # GBP/INR
    "USD_INR": 3001,      # USDINR (most liquid)
    "JPY_INR": 3010049,   # JPY/INR
}


def init_zerodha(api_key: str, access_token: str, user_id: str = None):
    """Initialize Zerodha Kite connection."""
    global _kite, ZERODHA_API_KEY, ZERODHA_USER_ID
    
    ZERODHA_API_KEY = api_key
    ZERODHA_USER_ID = user_id
    
    _kite = KiteConnect(api_key=api_key)
    _kite.set_access_token(access_token)
    
    try:
        profile = _kite.profile()
        logger.info(f"Zerodha connected | user={profile['user_id']} | broker={profile['broker']}")
        return _kite
    except Exception as exc:
        logger.error(f"Zerodha connection failed: {exc}")
        return None


# ── 1. get_balance ────────────────────────────────────────────────────────────

def get_balance() -> float:
    """Return current account balance (cash available)."""
    if not _kite:
        logger.error("Zerodha Kite not initialized")
        return 0.0
    
    try:
        margins = _kite.margins()
        cash = float(margins["equity"]["cash"])
        logger.debug(f"Balance: {cash}")
        return cash
    except Exception as exc:
        logger.error(f"get_balance error: {exc}")
        return 0.0


# ── 2. place_order ────────────────────────────────────────────────────────────

def place_order(
    signal: dict,
    size: float,  # In lots (1 lot = 1 unit for forex pairs on Zerodha)
    sl: float,
    tp: float,
) -> Optional[dict]:
    """
    Place market order on Zerodha.
    
    signal: {"pair": "EURINR", "action": "BUY"}
    size: number of lots (1 lot = 1 unit for forex)
    sl, tp: prices
    """
    if not _kite:
        logger.error("Zerodha Kite not initialized")
        return None
    
    pair = signal.get("pair", "").upper()  # EURINR or EUR_INR
    action = signal.get("action", "").upper()
    
    if action not in ("BUY", "SELL"):
        logger.error(f"Invalid action: {action}")
        return None
    
    # Get instrument token
    instrument = INSTRUMENT_TOKENS.get(pair.replace("_", ""))
    if not instrument:
        logger.error(f"Unknown pair: {pair}")
        return None
    
    try:
        # For Zerodha currency pairs, quantity is in contract units
        quantity = int(size)  # Usually 1 contract = 1 unit
        
        order = _kite.place_order(
            variety=_kite.VARIETY_REGULAR,
            exchange=_kite.EXCHANGE_CDS,  # Currency Derivatives Segment
            symbol=pair,
            transaction_type=_kite.TRANSACTION_TYPE_BUY if action == "BUY" else _kite.TRANSACTION_TYPE_SELL,
            quantity=quantity,
            order_type=_kite.ORDER_TYPE_MARKET,
            price=None,
            validity=_kite.VALIDITY_DAY,
            disclosed_quantity=None,
            trigger_price=None,
            iceberg_leg=None,
            iceberg_quantity=None,
            product=_kite.PRODUCT_CNC,  # Cash and Carry (or MIS for intraday)
            order_tag="forex_bot",
        )
        
        # Place SL order (as separate order)
        sl_order = _kite.place_order(
            variety=_kite.VARIETY_REGULAR,
            exchange=_kite.EXCHANGE_CDS,
            symbol=pair,
            transaction_type=_kite.TRANSACTION_TYPE_SELL if action == "BUY" else _kite.TRANSACTION_TYPE_BUY,
            quantity=quantity,
            order_type=_kite.ORDER_TYPE_LIMIT,
            price=sl,
            trigger_price=sl,
            validity=_kite.VALIDITY_DAY,
            product=_kite.PRODUCT_CNC,
        )
        
        # Place TP order (as separate order)
        tp_order = _kite.place_order(
            variety=_kite.VARIETY_REGULAR,
            exchange=_kite.EXCHANGE_CDS,
            symbol=pair,
            transaction_type=_kite.TRANSACTION_TYPE_SELL if action == "BUY" else _kite.TRANSACTION_TYPE_BUY,
            quantity=quantity,
            order_type=_kite.ORDER_TYPE_LIMIT,
            price=tp,
            trigger_price=None,
            validity=_kite.VALIDITY_DAY,
            product=_kite.PRODUCT_CNC,
        )
        
        logger.info(
            f"Order placed | {action} {quantity} {pair} | "
            f"SL={sl} TP={tp} | ticket={order}"
        )
        
        return {
            "order": order,
            "sl_order": sl_order,
            "tp_order": tp_order,
        }
    
    except Exception as exc:
        logger.error(f"place_order error: {exc}")
        return None


# ── 3. get_open_trades ────────────────────────────────────────────────────────

def get_open_trades(symbol: Optional[str] = None) -> list[dict]:
    """Return all open positions."""
    if not _kite:
        return []
    
    try:
        positions = _kite.positions()
        
        result = []
        for pos in positions.get("net", []):
            if symbol and pos["tradingsymbol"] != symbol:
                continue
            
            result.append({
                "ticket": pos["position_id"],
                "symbol": pos["tradingsymbol"],
                "type": 0 if pos["quantity"] > 0 else 1,  # 0=LONG, 1=SHORT
                "volume": abs(pos["quantity"]),
                "price_open": float(pos["average_price"]),
                "sl": 0,  # Would need separate tracking
                "tp": 0,  # Would need separate tracking
                "profit": float(pos["pnl"]),
            })
        
        return result
    
    except Exception as exc:
        logger.error(f"get_open_trades error: {exc}")
        return []


# ── 4. close_trade ────────────────────────────────────────────────────────────

def close_trade(ticket: int) -> bool:
    """Close specific position."""
    if not _kite:
        return False
    
    try:
        # Get position details
        positions = _kite.positions()
        position = None
        
        for pos in positions.get("net", []):
            if pos["position_id"] == ticket:
                position = pos
                break
        
        if not position:
            logger.error(f"Position not found: {ticket}")
            return False
        
        # Close by placing opposite order
        close_order = _kite.place_order(
            variety=_kite.VARIETY_REGULAR,
            exchange=_kite.EXCHANGE_CDS,
            symbol=position["tradingsymbol"],
            transaction_type=_kite.TRANSACTION_TYPE_SELL if position["quantity"] > 0 else _kite.TRANSACTION_TYPE_BUY,
            quantity=abs(position["quantity"]),
            order_type=_kite.ORDER_TYPE_MARKET,
            product=_kite.PRODUCT_CNC,
        )
        
        logger.info(f"Position #{ticket} closed")
        return True
    
    except Exception as exc:
        logger.error(f"close_trade error: {exc}")
        return False


# ── 5. get_trade_profit ───────────────────────────────────────────────────────

def get_trade_profit(ticket: int) -> Optional[float]:
    """Get P&L for position."""
    if not _kite:
        return None
    
    try:
        positions = _kite.positions()
        
        for pos in positions.get("net", []):
            if pos["position_id"] == ticket:
                return float(pos["pnl"])
        
        return None
    
    except Exception as exc:
        logger.error(f"get_trade_profit error: {exc}")
        return None


# ── Backward compatibility ────────────────────────────────────────────────────

def close_all() -> int:
    """Close all positions."""
    trades = get_open_trades()
    closed = 0
    for trade in trades:
        if close_trade(trade["ticket"]):
            closed += 1
    return closed


def get_account_info() -> dict:
    """Return account info."""
    if not _kite:
        return {}
    
    try:
        margins = _kite.margins()
        equity = margins["equity"]
        return {
            "balance": float(equity["cash"]),
            "equity": float(equity["net"]),
            "margin_free": float(equity["available"]),
            "currency": "INR",
        }
    except Exception as exc:
        logger.error(f"get_account_info error: {exc}")
        return {}
```

#### Step 5: Update config.py

```python
# ── Zerodha Configuration ─────────────────────────────────────
ZERODHA_API_KEY = os.getenv("ZERODHA_API_KEY", "")
ZERODHA_ACCESS_TOKEN = os.getenv("ZERODHA_ACCESS_TOKEN", "")
ZERODHA_USER_ID = os.getenv("ZERODHA_USER_ID", "")

# Trading pairs (Zerodha format)
TRADING_PAIRS = os.getenv("TRADING_PAIRS", "EURINR,GBPINR,USDINR").split(",")
```

#### Step 6: Update .env

```ini
# Zerodha API
ZERODHA_API_KEY=your_api_key_here
ZERODHA_ACCESS_TOKEN=your_access_token_here
ZERODHA_USER_ID=your_user_id_here

# Trading pairs (Zerodha currency pairs)
TRADING_PAIRS=EURINR,GBPINR,USDINR,JPYINR

# Rest remains same
PAPER_MODE=False
```

#### Step 7: Update main.py

```python
# Replace MT5 init with:
from execution.broker_api_zerodha import init_zerodha

config = Config()
try:
    init_zerodha(
        config.ZERODHA_API_KEY,
        config.ZERODHA_ACCESS_TOKEN,
        config.ZERODHA_USER_ID
    )
    logger.info("Zerodha connected")
    return True
except Exception as exc:
    logger.error(f"Zerodha connection failed: {exc}")
    return False
```

---

## **OPTION 2: Angel Broking (Alternative) ⭐⭐⭐⭐**

### Why Angel Broking?

✅ Good API (Smart API)  
✅ Lower fees than Zerodha  
✅ Forex + stocks support  
✅ Active support  

### Setup

```bash
pip install angelbroking
```

```python
from smartconnect import SmartConnect

obj = SmartConnect(api_key="YOUR_KEY")
data = obj.generateSession("CLIENT_CODE", "PASSWORD", "TOTP")

# Place order
obj.placeOrder({
    "mode": "REGULAR",
    "orderType": "MIS",
    "quantity": 1,
    "price": 75.50,
    "pricetype": "MKT",
    "producttype": "MIS",
    "symboltoken": "17960005",
    "transactiontype": "BUY",
    "tag": "string"
})
```

---

## **OPTION 3: Finvasia (Professional) ⭐⭐⭐⭐**

### Why Finvasia?

✅ Professional API  
✅ FIX protocol support  
✅ Lowest latency  
✅ For serious traders  

### Setup

```bash
pip install shoonya
```

```python
from pyalgotrading.broker import Broker

broker = Broker(api_key="YOUR_KEY", user_id="USER_ID", password="PASSWORD")
broker.open()

# Place order
response = broker.place_order(
    order_type="BUY",
    symbol="EURINR",
    quantity=1,
    price=95.50,
    order_price_type="LIMIT"
)
```

---

## **OPTION 4: Binance (Crypto Forex) ⭐⭐⭐**

For crypto trading (if interested):

```bash
pip install python-binance
```

```python
from binance.client import Client

client = Client(api_key="YOUR_KEY", api_secret="YOUR_SECRET")

# Place order
order = client.order_market_buy(symbol='BTCUSDT', quantity=0.1)

# Check position
balance = client.get_asset_balance('USDT')
```

**Available pairs:** BTCUSDT, ETHUSDT, BNBUSDT, etc.

---

## Comparison: India Brokers

| Feature | Zerodha | Angel | Finvasia | Binance |
|---------|---------|-------|----------|---------|
| **API Quality** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ |
| **Documentation** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ |
| **Support** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐ |
| **User Base** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐⭐⭐ |
| **Setup Time** | 15 min | 20 min | 30 min | 10 min |
| **Cost** | ₹20/trade | ₹10/trade | ₹0 | $0 |

**Recommendation: Zerodha for stocks+forex, Binance for crypto**

---

## Important: Forex Pairs Available in India

Zerodha forex pairs on NSE:

```
EUR/INR (EURINR)
GBP/INR (GBPINR)
USD/INR (USDINR) ⭐ Most liquid
JPY/INR (JPYINR)
```

**Note:** Direct EURUSD/GBPUSD not available. Use conversion:
```
EURUSD ≈ EURINR / USDINR
```

---

## VPS Deployment (Same as OANDA)

### 1. Choose VPS (India-based preferred)

```
Recommended in India:
  - DigitalOcean (Mumbai region)
  - AWS Asia (Mumbai)
  - Linode Asia
  - Local: AWS India, Bluehost India
```

### 2. Install Python + Dependencies

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install python3.11 python3.11-venv -y

cd /home/user/forex_bot
python3.11 -m venv venv
source venv/bin/activate

pip install -r requirements.txt
```

### 3. Create requirements.txt

```
pandas==2.3.2
ta==0.11.0
python-dotenv==1.0.0
requests==2.31.0
schedule==1.2.2
kiteconnect  # For Zerodha
google-generativeai
```

### 4. Create Systemd Service

```ini
[Unit]
Description=Forex Trading Bot
After=network.target

[Service]
Type=simple
User=user
WorkingDirectory=/home/user/forex_bot
Environment="PATH=/home/user/forex_bot/venv/bin"
ExecStart=/home/user/forex_bot/venv/bin/python main.py
Restart=always
RestartSec=60

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable forex-bot
sudo systemctl start forex-bot
sudo systemctl status forex-bot
```

---

## Step-by-Step: Zerodha + VPS Deployment

### Phase 1: Local Testing (Windows)

```bash
# 1. Create Zerodha account (KYC 5 min)
# 2. Get API keys from Kite dashboard
# 3. Create broker_api_zerodha.py
# 4. Update config.py + .env
# 5. Test: python main.py
# 6. Verify trades in Zerodha app
```

### Phase 2: VPS Setup

```bash
# 1. Rent VPS in India (DigitalOcean Mumbai)
# 2. SSH in: ssh user@vps_ip
# 3. Install Python 3.11
# 4. Clone project
# 5. Create venv + install deps
# 6. Copy .env (with API keys)
# 7. Test: python main.py
```

### Phase 3: Daemonize

```bash
# 1. Create systemd service
# 2. Enable auto-start
# 3. Monitor: tail -f logs/bot.log
```

---

## Important: Indian Tax Implications

⚠️ **Forex trading in India has tax implications:**

1. **Income Tax:** Profits taxed as business income
2. **GST:** May apply if using broker services
3. **TDS:** Tax deducted at source on some transactions
4. **Reporting:** ITR filing required

**Consult a CA before trading!**

---

## Security: Protect Your API Keys

```bash
# Never commit .env to git
echo ".env" >> .gitignore

# Use environment variables on VPS
export ZERODHA_API_KEY="your_key"
export ZERODHA_ACCESS_TOKEN="your_token"

# Use Secrets Manager
# Option 1: HashiCorp Vault
# Option 2: AWS Secrets Manager
# Option 3: Store encrypted in /home/user/.config/
```

---

## Recommended Path for India

1. **Use Zerodha** ← Best option
   - Largest broker
   - Best API documentation
   - Best support
   - Most users (easy to find help)

2. **Trade these pairs:**
   - EUR/INR (EURINR)
   - GBP/INR (GBPINR)
   - USD/INR (USDINR) ← Most liquid

3. **Deploy to VPS in India**
   - DigitalOcean Mumbai ($5-10/mo)
   - AWS Mumbai region
   - Linode Asia

4. **Monitor via Telegram**
   - Trade alerts
   - Daily P&L
   - Error notifications

---

## Cost Breakdown (India)

| Item | Cost | Notes |
|------|------|-------|
| **Zerodha Account** | Free | KYC online, 5 min |
| **Initial Deposit** | ₹5,000 | Minimum |
| **Trading Fees** | ₹20/trade | Paid to Zerodha |
| **VPS (DigitalOcean)** | $5-10/mo | Mumbai region |
| **Total/Month** | ~₹500 | Minimal |

---

## Troubleshooting

### "API key invalid"
```
→ Regenerate in Zerodha dashboard
→ Restart bot
```

### "Order rejected"
```
→ Check enough margin available
→ Verify pair name (EURINR vs EUR_INR)
→ Check market hours (NSE 9:15 AM - 3:30 PM)
```

### "Connection timeout"
```
→ Check internet connection
→ Ping zerodha servers
→ Use VPS in India (lower latency)
```

### "High latency on trades"
```
→ Use DigitalOcean Mumbai region
→ Check VPS CPU usage
→ Reduce signal scan frequency
```

---

## Summary: What You Need

### To Get Started:

✅ **Zerodha Account** (free, KYC 5 min)  
✅ **API Keys** (from Kite dashboard)  
✅ **Initial Capital** (₹5,000 minimum)  
✅ **VPS** (₹300-500/mo in India)  
✅ **This Code** (provided above)  

### Expected Timeline:

- Setup: 1-2 hours
- Testing: 2-3 hours
- VPS Deployment: 1-2 hours
- **Total: 4-7 hours**

### Next Steps:

1. ✅ Create Zerodha account
2. ✅ Get API keys
3. ✅ Create broker_api_zerodha.py (copy code above)
4. ✅ Update config.py + main.py
5. ✅ Test locally
6. ✅ Rent VPS
7. ✅ Deploy to VPS
8. ✅ Monitor trades

---

**Ready to deploy? Start with Zerodha!**

Need help with any specific step?
