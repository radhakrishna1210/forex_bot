# Forex Bot VPS Deployment Guide — Alternative to MetaTrader 5

**Problem:** MT5 is Windows-only, requires terminal to run, not suitable for headless VPS  
**Solution:** Switch to REST API brokers designed for automated trading

---

## Option Comparison

| Broker | API Type | Forex | Stocks | Crypto | Latency | Cost | Recommendation |
|--------|----------|-------|--------|--------|---------|------|-----------------|
| **OANDA** | REST | ✅ | ✗ | ✗ | Low | $0 | ⭐⭐⭐⭐⭐ Best |
| **Interactive Brokers** | REST | ✅ | ✅ | ✅ | Low | $10/mo | ⭐⭐⭐⭐⭐ Professional |
| **cTrader** | REST | ✅ | ✗ | ✗ | Low | $0 | ⭐⭐⭐⭐ Good |
| **Binance** | REST | ✅ (crypto) | ✗ | ✅ | Low | $0 | ⭐⭐⭐ If crypto |
| **Forex.com** | REST | ✅ | ✗ | ✗ | Low | $0 | ⭐⭐⭐ Alternative |
| **FXCM** | REST (deprecated) | ✅ | ✗ | ✗ | Low | ✗ | ❌ Legacy |

---

## Recommended: OANDA (Best for Forex)

### Why OANDA?

✅ **Excellent REST API** — Clean, well-documented  
✅ **Multiple pairs** — 150+ forex pairs + commodities  
✅ **Paper trading** — Free demo account  
✅ **Low spreads** — Competitive pricing  
✅ **No fees** — Spreads only  
✅ **Easy setup** — Simple authentication  
✅ **Reliable uptime** — 99.9% SLA  

### Setup: OANDA on VPS (5 min)

#### Step 1: Create OANDA Account

1. Go to https://www.oanda.com
2. Register → Open **Practice Account** (free)
3. Verify email
4. Login → Copy your **Account ID** and **API Token**

#### Step 2: Create API Token

In OANDA dashboard:
```
Manage Account → API Access
  → Enable API
  → Create Personal Access Token
  → Copy token (save securely)
```

#### Step 3: Install OANDA Python Library

```bash
pip install v20
```

#### Step 4: Create broker_api.py for OANDA

Replace `execution/broker_api.py` with:

```python
"""
execution/broker_api_oanda.py
─────────────────────────────
OANDA REST API interface for forex trading on VPS.

Setup:
  1. Create OANDA account: https://www.oanda.com
  2. Enable API access
  3. Create personal access token
  4. Set in .env: OANDA_ACCOUNT_ID, OANDA_API_TOKEN, OANDA_ENVIRONMENT
"""

import logging
from typing import Optional
import v20

logger = logging.getLogger(__name__)

# OANDA API setup
OANDA_ENVIRONMENT = "practice"  # "practice" or "live" (careful with live!)
OANDA_ACCOUNT_ID = None  # Set from config
OANDA_API_TOKEN = None  # Set from config
_client = None


def init_oanda(account_id: str, api_token: str, environment: str = "practice"):
    """Initialize OANDA client."""
    global _client
    OANDA_ACCOUNT_ID = account_id
    OANDA_API_TOKEN = api_token
    OANDA_ENVIRONMENT = environment
    
    if environment == "live":
        url = "https://api-fxpractice.oanda.com"
    else:
        url = "https://api-fxpractice.oanda.com"
    
    _client = v20.Context(
        hostname=url,
        token=api_token,
        account_id=account_id,
    )
    logger.info(f"OANDA connected | account={account_id} env={environment}")
    return _client


# ── 1. get_balance ────────────────────────────────────────────────────────────

def get_balance() -> float:
    """Return current account balance."""
    if not _client:
        logger.error("OANDA client not initialized")
        return 0.0
    
    try:
        response = _client.account.get(OANDA_ACCOUNT_ID)
        balance = float(response.get("account").balance)
        logger.debug(f"Balance: {balance}")
        return balance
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
    Place market order via OANDA.
    
    signal: {"pair": "EUR_USD", "action": "BUY"}
    size: units (not lots; 1 lot = 100,000 units for most pairs)
    sl, tp: prices
    """
    if not _client:
        logger.error("OANDA client not initialized")
        return None
    
    pair = signal.get("pair", "").replace("/", "_")  # EUR/USD → EUR_USD
    action = signal.get("action", "").upper()
    
    if action not in ("BUY", "SELL"):
        logger.error(f"Invalid action: {action}")
        return None
    
    try:
        # Convert lots to units (1 lot = 100,000 units)
        units = int(size * 100_000)
        if action == "SELL":
            units = -units  # Negative for sells
        
        order_data = {
            "order": {
                "instrument": pair,
                "units": str(units),
                "type": "MARKET",
                "priceBound": str(0.0005),  # Max slippage
                "stopLossOnFill": {
                    "price": str(sl),
                },
                "takeProfitOnFill": {
                    "price": str(tp),
                },
            }
        }
        
        response = _client.order.create(OANDA_ACCOUNT_ID, data=order_data)
        
        if response.status >= 400:
            logger.error(f"Order failed: {response.body}")
            return None
        
        result = response.get("orderFillTransaction")
        logger.info(
            f"Order filled | {action} {size} {pair} @ {result.price} | "
            f"SL={sl} TP={tp}"
        )
        
        return {
            "order": result.id,
            "price": float(result.price),
            "volume": size,
        }
    
    except Exception as exc:
        logger.error(f"place_order error: {exc}")
        return None


# ── 3. get_open_trades ────────────────────────────────────────────────────────

def get_open_trades(symbol: Optional[str] = None) -> list[dict]:
    """Return all open positions."""
    if not _client:
        return []
    
    try:
        response = _client.trade.list_open(OANDA_ACCOUNT_ID)
        trades = response.get("trades", [])
        
        result = []
        for trade in trades:
            if symbol and trade.instrument != symbol.replace("/", "_"):
                continue
            result.append({
                "ticket": trade.id,
                "symbol": trade.instrument,
                "type": 0 if trade.initialUnits > 0 else 1,  # 0=BUY, 1=SELL
                "volume": abs(int(trade.initialUnits / 100_000)),
                "price_open": float(trade.price),
                "sl": float(trade.stopLossOrder.price) if trade.stopLossOrder else 0,
                "tp": float(trade.takeProfitOrder.price) if trade.takeProfitOrder else 0,
                "profit": float(trade.unrealizedPL),
            })
        
        return result
    
    except Exception as exc:
        logger.error(f"get_open_trades error: {exc}")
        return []


# ── 4. close_trade ────────────────────────────────────────────────────────────

def close_trade(ticket: str) -> bool:
    """Close specific trade by ID."""
    if not _client:
        return False
    
    try:
        response = _client.trade.close(OANDA_ACCOUNT_ID, ticket, data={"units": "ALL"})
        
        if response.status >= 400:
            logger.error(f"close_trade failed: {response.body}")
            return False
        
        logger.info(f"Trade #{ticket} closed")
        return True
    
    except Exception as exc:
        logger.error(f"close_trade error: {exc}")
        return False


# ── 5. get_trade_profit ───────────────────────────────────────────────────────

def get_trade_profit(ticket: str) -> Optional[float]:
    """Get realized P&L for closed trade."""
    if not _client:
        return None
    
    try:
        response = _client.trade.details(OANDA_ACCOUNT_ID, ticket)
        trade = response.get("trade")
        return float(trade.realizedPL)
    
    except Exception as exc:
        logger.error(f"get_trade_profit error: {exc}")
        return None


# ── Backward compatibility ────────────────────────────────────────────────────

def close_all() -> int:
    """Emergency close all positions."""
    trades = get_open_trades()
    closed = 0
    for trade in trades:
        if close_trade(trade["ticket"]):
            closed += 1
    logger.info(f"Closed {closed}/{len(trades)} positions")
    return closed


def get_account_info() -> dict:
    """Return account info."""
    if not _client:
        return {}
    
    try:
        response = _client.account.get(OANDA_ACCOUNT_ID)
        acc = response.get("account")
        return {
            "balance": float(acc.balance),
            "equity": float(acc.balance) + float(acc.unrealizedPL),
            "margin_free": float(acc.marginAvailable),
            "currency": acc.currency,
        }
    except Exception as exc:
        logger.error(f"get_account_info error: {exc}")
        return {}
```

#### Step 5: Update config.py

Add to `config.py`:

```python
# ── OANDA Configuration ───────────────────────────────────────────────
OANDA_ACCOUNT_ID = os.getenv("OANDA_ACCOUNT_ID", "")
OANDA_API_TOKEN = os.getenv("OANDA_API_TOKEN", "")
OANDA_ENVIRONMENT = os.getenv("OANDA_ENVIRONMENT", "practice")  # "practice" or "live"
```

#### Step 6: Update .env

```ini
# OANDA (instead of MT5)
OANDA_ACCOUNT_ID=your_account_id_here
OANDA_API_TOKEN=your_api_token_here
OANDA_ENVIRONMENT=practice

# Trading pairs (OANDA format: EUR_USD not EURUSD)
TRADING_PAIRS=EUR_USD,GBP_USD,XAU_USD

# Rest of config...
PAPER_MODE=False  # OANDA practice account = paper mode
```

#### Step 7: Update main.py

Replace MT5 initialization:

```python
# Instead of:
# import MetaTrader5 as mt5
# if not mt5.initialize():
#     return False

# Use:
from config import Config
from execution.broker_api_oanda import init_oanda

config = Config()
try:
    init_oanda(config.OANDA_ACCOUNT_ID, config.OANDA_API_TOKEN, config.OANDA_ENVIRONMENT)
    logger.info("OANDA connected")
    return True
except Exception as exc:
    logger.error(f"OANDA connection failed: {exc}")
    return False
```

---

## Alternative: Interactive Brokers (More Professional)

If you need multiple asset classes (stocks + crypto + forex):

### Setup

```bash
pip install ib-insync
```

### Example

```python
from ib_insync import *

# Create connection
ib = IB()
ib.connect('127.0.0.1', 7497, clientId=1)  # TWS/Gateway running on localhost

# Place order
contract = Forex('EURUSD')
order = MarketOrder('BUY', 100000)  # 1 lot
trade = ib.placeOrder(contract, order)

# Monitor
ib.sleep(1)
print(trade.orderStatus.status)
```

**Pros:** 
- Professional-grade
- Multiple asset classes
- Excellent execution

**Cons:**
- Requires TWS/IB Gateway running
- More complex setup
- Monthly fees ($10)

---

## Alternative: cTrader (Modern Clean API)

cTrader by Spotware is gaining popularity:

```bash
pip install spotware
```

**Pros:**
- Modern REST API
- Clean documentation
- Multiple forex brokers use it (Pepperstone, IC Markets)

**Cons:**
- Smaller ecosystem than OANDA

---

## Alternative: Binance (Crypto Forex)

If trading crypto pairs (BTC/USD, ETH/USD):

```bash
pip install python-binance
```

```python
from binance.client import Client

client = Client(api_key="your_key", api_secret="your_secret")

# Place order
order = client.order_market_buy(symbol='BTCUSDT', quantity=0.1)
```

---

## VPS Deployment Architecture

Once you pick a broker, here's the VPS setup:

### 1. VPS Requirements

```
OS:     Linux (Ubuntu 22.04 LTS recommended)
CPU:    2+ cores
RAM:    2+ GB
Disk:   20+ GB
Network: Static IP recommended
```

### 2. Install Python & Dependencies

```bash
# SSH into VPS
ssh user@vps_ip

# Update system
sudo apt update && sudo apt upgrade -y

# Install Python 3.11+
sudo apt install python3.11 python3.11-venv -y

# Create project directory
mkdir /home/user/forex_bot
cd /home/user/forex_bot

# Create virtual environment
python3.11 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Create requirements.txt

```
pandas==2.3.2
ta==0.11.0
python-dotenv==1.0.0
requests==2.31.0
schedule==1.2.2
v20==3.0.25  # For OANDA
google-generativeai  # For Gemini
```

### 4. Create Systemd Service (Auto-start)

Create `/etc/systemd/system/forex-bot.service`:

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

Then:

```bash
# Enable and start
sudo systemctl enable forex-bot
sudo systemctl start forex-bot

# Monitor
sudo systemctl status forex-bot
tail -f /home/user/forex_bot/logs/bot.log
```

### 5. Setup Logging to Remote Server

Send logs to a central location:

```python
# In main.py, add:
import logging.handlers

# Send logs to remote syslog
handler = logging.handlers.SysLogHandler(address=('your-log-server', 514))
logger.addHandler(handler)
```

---

## Comparison: OANDA vs MT5 on VPS

| Aspect | MT5 on VPS | OANDA on VPS |
|--------|-----------|--------------|
| **OS** | Windows only ❌ | Linux/Mac/Windows ✅ |
| **Terminal** | Requires GUI ❌ | Headless API ✅ |
| **Setup** | Complex ❌ | 15 minutes ✅ |
| **Reliability** | Moderate | Excellent ✅ |
| **Uptime** | Depends on VPS | 99.9% SLA ✅ |
| **Cost** | Low | Free ✅ |
| **Support** | MetaQuotes | OANDA 24/5 ✅ |
| **Documentation** | Good | Excellent ✅ |

---

## Step-by-Step VPS Deployment (OANDA)

### Phase 1: Local Testing (Windows)

```bash
# 1. Create OANDA practice account
# 2. Get Account ID + API Token
# 3. Update .env with OANDA credentials
# 4. Install v20: pip install v20
# 5. Test locally: python main.py
# 6. Verify trades in OANDA dashboard
```

### Phase 2: VPS Preparation

```bash
# 1. Rent VPS (DigitalOcean, Linode, AWS)
# 2. SSH in, install Python 3.11
# 3. Clone project to VPS
# 4. Create virtual environment
# 5. Install dependencies
```

### Phase 3: Configure for OANDA

```bash
# 1. Copy .env to VPS (with OANDA credentials)
# 2. Update broker_api.py to use OANDA
# 3. Test: python main.py
# 4. Check logs: tail -f logs/bot.log
```

### Phase 4: Daemonize

```bash
# 1. Create systemd service
# 2. Enable auto-start
# 3. Monitor status
```

---

## Security Best Practices

### 1. Protect API Credentials

```bash
# Never commit .env to git
echo ".env" >> .gitignore

# Use VPS environment variables
export OANDA_API_TOKEN="your_token"
export OANDA_ACCOUNT_ID="your_account"
```

### 2. Use VPS Secrets Manager

```bash
# DigitalOcean: Use Spaces + encrypted .env
# AWS: Use Secrets Manager
# Generic: Use HashiCorp Vault
```

### 3. Restrict API Token Permissions

In OANDA dashboard:
```
API Access → Personal Access Token
  → Scopes: Trade, Account read (not modify)
  → IP whitelist: Your VPS IP only
```

### 4. Monitor Account Activity

```python
# Add to main.py:
import logging

# Log all trades
logger.info(f"TRADE OPENED: {symbol} {action} {lots}")
logger.info(f"TRADE CLOSED: {symbol} P&L={pnl}")

# Send alerts on unusual activity
if balance < initial_balance * 0.5:
    telegram.error_alert("Account balance dropped 50%!")
```

---

## Troubleshooting

### OANDA Connection Fails

```python
# Check credentials
response = _client.account.get(OANDA_ACCOUNT_ID)
print(response)

# Check network
curl -X GET https://api-fxpractice.oanda.com/v3/accounts \
  -H "Authorization: Bearer YOUR_TOKEN"
```

### Orders Rejected

```python
# Check pair format (EUR_USD not EURUSD)
# Check units (multiples of 1000 for most pairs)
# Check balance sufficient for margin
```

### High Latency

```
OANDA datacenters:
  - US: us-east (New York)
  - EU: eu-west (Ireland)
  - AP: ap-southeast (Singapore)

Use closest datacenter region.
```

---

## Recommended Path Forward

### For Immediate VPS Deployment:

1. **Switch to OANDA**
   - Setup: 15 minutes
   - Cost: Free
   - Reliability: 99.9%
   - Documentation: Excellent

2. **Deploy to VPS**
   - Linux (Ubuntu 22.04)
   - Python 3.11
   - Systemd service
   - Automated logs

3. **Monitor**
   - Telegram alerts
   - CSV trade journal
   - Remote logging

### Code Changes Needed:

1. Replace `execution/broker_api.py` with OANDA version
2. Update `config.py` with OANDA fields
3. Update `main.py` MT5 init → OANDA init
4. Update `.env` with OANDA credentials
5. Update `backtest.py` to use historical data (CSV or API)

### Estimated Effort:

- Setup: 1-2 hours
- Testing: 2-3 hours
- VPS deployment: 1-2 hours
- **Total: 4-7 hours**

---

## Final Recommendation

| Scenario | Best Choice |
|----------|-------------|
| **Quick VPS deployment** | OANDA ⭐ |
| **Professional / Multiple assets** | Interactive Brokers ⭐ |
| **Crypto focus** | Binance ⭐ |
| **Maximum compatibility** | cTrader ⭐ |

**Start with OANDA.** It's the fastest path to production VPS deployment.

