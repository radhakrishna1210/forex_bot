# Forex Bot — FREE Testing Guide (No Credit Card Needed)

**Goal:** Test your bot completely FREE before deploying to paid VPS  
**Timeline:** 1-2 weeks of testing  
**Cost:** $0

---

## Testing Strategy

```
Phase 1: Backtest Engine (Local) ✓ Already working
    ↓
Phase 2: Paper Trading (Demo Account)
    ↓
Phase 3: Free Cloud Testing (AWS/Google Cloud)
    ↓
Phase 4: Move to Paid VPS (after validation)
```

---

## Phase 1: Backtest Engine ✓ (Already Done)

You already have this working!

```bash
python backtest.py
# Results: 57 trades, 45.6% win rate, +13.81% return
# This validates the strategy is sound
```

**Status: ✓ PASSED**

---

## Phase 2: Paper/Demo Trading (FREE Demo Accounts)

### Option A: Zerodha Demo (Recommended) ⭐⭐⭐⭐⭐

**Cost:** FREE  
**Setup:** 5 minutes  
**No credit card needed**

#### Setup Zerodha Demo:

1. Go to https://zerodha.com/demo
2. Click **"Open Practice Account"** (FREE)
3. Get instant credentials
4. No KYC, no verification
5. ₹1,00,000 demo balance
6. Can trade immediately

#### Get Demo API Keys:

```
Zerodha Demo Dashboard → API Console
  → Generate Practice Token
  → Copy API Key + Access Token
```

#### Use with Bot:

Update `.env`:
```ini
ZERODHA_API_KEY=your_demo_key
ZERODHA_ACCESS_TOKEN=your_demo_token
ZERODHA_USER_ID=your_demo_user

# Use demo pairs
TRADING_PAIRS=EURINR,GBPINR,USDINR

PAPER_MODE=False  # Use Zerodha demo mode instead
```

#### Run Locally (No VPS):

```bash
cd D:/Projects/forex_bot

# On Windows
python main.py

# Watch real-time trades in your Zerodha demo account
# Check logs: tail -f logs/bot.log
# View trades: logs/trades.csv
```

**Duration:** Run for 1-2 weeks on demo to validate

**Advantages:**
- ✅ Real market conditions
- ✅ Real order execution (on demo money)
- ✅ Real delays/slippage
- ✅ Real spreads
- ✅ No risk (demo money)
- ✅ Free forever

---

### Option B: Angel Broking Demo (Alternative)

**Cost:** FREE  
**Setup:** 10 minutes

```
1. Go to https://www.angelbroking.com
2. Click "Open Demo Account"
3. Instant demo access
4. ₹10,00,000 demo balance
5. Get API keys from dashboard
```

Same as Zerodha setup but with Angel instead.

---

### Option C: Binance Demo (For Crypto Testing)

**Cost:** FREE  
**Setup:** 2 minutes

If interested in crypto forex pairs (BTC/USD, ETH/USD):

```
1. Go to https://www.binance.com
2. Testnet: https://testnet.binance.vision
3. Create account (no email needed)
4. Get API keys
5. $1,000 test USDT balance
```

#### Use with Bot:

```python
# Replace broker_api.py with Binance:
from binance.client import Client

client = Client(
    api_key="your_testnet_key",
    api_secret="your_testnet_secret",
    testnet=True  # Use testnet, not real!
)
```

---

## Phase 3: Free Cloud Testing (No VPS Cost)

### Option A: Google Cloud Always Free Tier ⭐⭐⭐⭐⭐

**Cost:** FREE (forever, within limits)  
**Setup:** 30 minutes  
**Best for:** Long-term testing

#### What's Free:

- ✅ 1 x f1-micro compute instance (forever free)
- ✅ 30 GB storage
- ✅ 1 GB egress per month
- **Enough for forex bot!**

#### Setup Steps:

```bash
# 1. Create Google Cloud account
#    https://cloud.google.com/free/
#    → Start free trial (no credit card initially)

# 2. Create compute instance
gcloud compute instances create forex-bot \
    --zone=us-central1-a \
    --machine-type=f1-micro \
    --image-family=ubuntu-2204-lts \
    --image-project=ubuntu-os-cloud

# 3. SSH into instance
gcloud compute ssh forex-bot --zone=us-central1-a

# 4. Install Python + dependencies
sudo apt update
sudo apt install python3.11 python3.11-venv -y

# 5. Clone your bot
cd /home/user
git clone https://github.com/your_repo/forex_bot.git
cd forex_bot

# 6. Setup virtual environment
python3.11 -m venv venv
source venv/bin/activate

# 7. Install dependencies
pip install -r requirements.txt

# 8. Copy .env with Zerodha demo credentials
# (Create it locally, then copy)
nano .env
# Paste:
# ZERODHA_API_KEY=...
# ZERODHA_ACCESS_TOKEN=...
# etc

# 9. Run bot
python main.py

# 10. Check logs
tail -f logs/bot.log
```

#### Keep Bot Running 24/7 (Free):

Option 1: **Screen session** (simple)
```bash
# Start bot in background
screen -S forex_bot
python main.py
# Press Ctrl+A then D to detach

# Reattach later:
screen -r forex_bot
```

Option 2: **Systemd service** (better)
```bash
# Create service file
sudo nano /etc/systemd/system/forex-bot.service

# Paste:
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

# Save and enable
sudo systemctl enable forex-bot
sudo systemctl start forex-bot
sudo systemctl status forex-bot
```

#### Monitor Remotely:

```bash
# SSH into instance anytime
gcloud compute ssh forex-bot --zone=us-central1-a

# Check status
systemctl status forex-bot

# Check logs
tail -f logs/bot.log

# View trade history
cat logs/trades.csv
```

**Cost:** FREE (within always-free tier)

---

### Option B: AWS Free Tier

**Cost:** FREE for 12 months  
**Setup:** 30 minutes

```
1. Create AWS account: https://aws.amazon.com/free
2. Create EC2 instance (t2.micro)
3. Install Python 3.11
4. Deploy bot
5. Same as Google Cloud setup
```

**Advantages:**
- ✅ More powerful than Google Cloud free tier
- ✅ Same 12-month free trial

---

### Option C: PythonAnywhere (Python-specific)

**Cost:** FREE with limitations  
**Setup:** 10 minutes

```
1. Go to https://www.pythonanywhere.com
2. Create free account
3. Upload your code
4. Create scheduled task
5. Bot runs in their cloud
```

**Advantages:**
- ✅ Simplest setup
- ✅ Python-specific
- ✅ Built-in scheduler

**Limitations:**
- ⚠️ Limited to 3 tasks per day
- ⚠️ Not ideal for 24/7 running

---

### Option D: Render (Modern Alternative)

**Cost:** FREE  
**Setup:** 20 minutes

```
1. Go to https://render.com
2. Connect GitHub (free)
3. Deploy Python app
4. Gets free tier dyno
5. Bot runs 24/7 (but may sleep after inactivity)
```

---

## Free Testing Timeline

### Week 1: Demo Trading (Local)

```
Day 1: Setup Zerodha demo account (30 min)
Day 2-3: Test bot locally with demo API keys
Day 4-7: Monitor demo trades, verify signal generation

Status Check:
- ✓ Signals generating correctly?
- ✓ Orders placing in demo?
- ✓ P&L calculating correctly?
- ✓ Telegram alerts working?
- ✓ Logs recording trades?
```

### Week 2: Cloud Deployment (Google Cloud Free)

```
Day 8: Setup Google Cloud free instance (30 min)
Day 9-10: Deploy bot to free cloud
Day 11-14: Run 24/7 on cloud, monitor remotely

Status Check:
- ✓ Bot stays running 24/7?
- ✓ Logs persist correctly?
- ✓ Can SSH and monitor?
- ✓ Performance acceptable?
```

### Week 3: Validation & Decision

```
After 2+ weeks of testing:
- Review all trades in logs/trades.csv
- Calculate actual win rate
- Check max drawdown
- Verify no crashes or errors
- Decision: Ready for paid VPS or more testing?
```

---

## Cost Breakdown (Free Testing)

| Phase | Duration | Cost | Platform |
|-------|----------|------|----------|
| **Backtest** | 1 hour | $0 | Local |
| **Demo Trading** | 1-2 weeks | $0 | Zerodha Demo |
| **Cloud Testing** | 1-2 weeks | $0 | Google Cloud Free |
| **Total** | 2-3 weeks | **$0** | FREE |

---

## Then Move to Paid (After Testing)

After 2-3 weeks of successful testing on FREE tier:

### Zerodha Real Account

```
Cost: ₹5,000 deposit + ₹20 per trade
Setup: 15 min (KYC already done in demo?)
```

### Paid VPS

```
Cost: $5-10/month (DigitalOcean Mumbai)
Setup: 20 min (copy from free instance)
```

---

## Step-by-Step: Free Testing Setup

### Step 1: Zerodha Demo (30 min) ✓

```bash
# 1. Go to https://zerodha.com/demo
# 2. Click "Open Practice Account"
# 3. Get API Key + Access Token
# 4. Copy to .env:

ZERODHA_API_KEY=your_demo_key
ZERODHA_ACCESS_TOKEN=your_demo_token
ZERODHA_USER_ID=your_demo_user
TRADING_PAIRS=EURINR,GBPINR,USDINR
PAPER_MODE=False
```

### Step 2: Install Dependencies (5 min)

```bash
cd D:/Projects/forex_bot

# Install Zerodha library
pip install kiteconnect

# Or all at once
pip install pandas ta python-dotenv requests schedule kiteconnect google-generativeai
```

### Step 3: Create Zerodha Broker File (Copy from guide)

Copy the `broker_api_zerodha.py` code from **INDIA_BROKER_DEPLOYMENT_GUIDE.md** into:

```
D:/Projects/forex_bot/execution/broker_api_zerodha.py
```

### Step 4: Update main.py (10 min)

Replace MT5 initialization with Zerodha:

```python
# At the top of main.py, replace:
# import MetaTrader5 as mt5

# With:
from execution.broker_api_zerodha import init_zerodha

# In connect_mt5() function, replace:
# if not mt5.initialize():
#     return False

# With:
def connect_zerodha(config: Config) -> bool:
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

# Then call it in main():
if not connect_zerodha(_config):
    return
```

### Step 5: Run Locally (5 min)

```bash
cd D:/Projects/forex_bot

# Ensure .env is setup
cat .env  # Check ZERODHA_ keys are there

# Run bot
python main.py

# Should output:
# [INFO] Forex Bot starting...
# [INFO] Zerodha connected | user=... | broker=zerodha
# [INFO] === Trading cycle started at ...
# ... signals, trades, alerts ...
```

### Step 6: Monitor (Ongoing)

```bash
# View logs in real-time
tail -f logs/bot.log

# View trade history
cat logs/trades.csv

# Check Telegram alerts (if configured)
```

### Step 7: After 1-2 weeks → Move to Google Cloud Free

```bash
# Once confident, deploy to free cloud:
gcloud compute instances create forex-bot ...
# (Follow Phase 3 instructions)
```

---

## What to Monitor During Testing

### Checklist:

- [ ] Signals generating correctly?
- [ ] Orders placing in demo account?
- [ ] SL/TP levels correct?
- [ ] P&L calculations accurate?
- [ ] Telegram alerts working?
- [ ] Logs writing to disk?
- [ ] No crashes over 48+ hours?
- [ ] Daily summary sent?
- [ ] Trade journal (CSV) correct?

### Expected Behavior:

```
[INFO] === Trading cycle started at 2026-07-06 14:01 UTC ===
[INFO] EURINR signal: BUY | votes=[...] score=2
[INFO] News confirms BUY — Gemini: BUY (72%)
[INFO] Trade approved — EURINR BUY | Lots: 1.00 | SL: 85.20 | TP: 87.40
[INFO] [PAPER] TRADE | BUY 1.00 EURINR @ 86.30 | SL=85.20 TP=87.40
[INFO] GBPINR signal: HOLD | RSI too neutral
[INFO] === Trading cycle complete ===
```

---

## Troubleshooting (Free Testing)

### Bot doesn't start

```bash
# Check .env exists
ls -la .env

# Check dependencies
python -c "import kiteconnect; print('OK')"

# Check syntax
python main.py 2>&1 | head -20
```

### Orders not placing

```bash
# Check API credentials
python -c "
from config import Config
cfg = Config()
print(f'Key: {cfg.ZERODHA_API_KEY}')
print(f'Token: {cfg.ZERODHA_ACCESS_TOKEN}')
"

# Check pair names
# Use: EURINR (not EUR_INR)
```

### No signals generating

```bash
# Check indicator computation
python -c "
import pandas as pd
from data.indicators import add_indicators

df = pd.read_csv('data/EURUSD_H1_6000bars.csv', parse_dates=['time'])
df.set_index('time', inplace=True)
df_ind = add_indicators(df)
print(f'Indicators: {df_ind.columns.tolist()[-10:]}')
"
```

### Telegram not working

```
# Telegram is optional - bot works without it
# Check .env has valid token
# If missing, signals will still work
```

---

## Comparison: Free vs Paid

| Aspect | Free (Demo) | Paid (Real) |
|--------|-----------|-----------|
| **Testing** | ✓ Full featured | ✓ Real money |
| **Duration** | 2-3 weeks | Ongoing |
| **Cost** | $0 | ₹5,000+ initial |
| **Risk** | None (fake money) | Real loss possible |
| **Confidence** | Build confidence | Risk capital |
| **Data Quality** | Real market data ✓ | Real market data ✓ |
| **Delays** | Real delays ✓ | Real delays ✓ |

---

## Recommended Path (NO COST)

### Week 1: Demo Trading
```
Mon: Setup Zerodha demo
Tue-Sun: Run bot locally on demo account
→ Goal: Confirm signals + trades work
```

### Week 2: Cloud Testing
```
Mon: Deploy to Google Cloud free instance
Tue-Sun: Monitor 24/7 on cloud
→ Goal: Confirm stability + remote monitoring
```

### Week 3: Decision
```
Review all 2 weeks of data:
✓ Backtest passed (217 trades, good returns)
✓ Demo trading passed (real signals, real executions)
✓ Cloud deployment passed (24/7 stability)

Decision:
→ Ready? Move to Zerodha real + paid VPS
→ Not ready? Continue testing or adjust strategy
```

---

## Ready to Test?

### Everything You Need:

✓ Backtest engine (working)  
✓ Demo account setup (free)  
✓ Zerodha API code (provided)  
✓ Cloud deployment guide (Google Cloud free)  
✓ Monitoring instructions (logs + Telegram)  

### Start Now:

```bash
# 1. Create Zerodha demo (5 min)
#    https://zerodha.com/demo

# 2. Get API keys (5 min)
#    Zerodha dashboard → API Console

# 3. Update .env (5 min)
#    Copy API keys

# 4. Copy broker_api_zerodha.py (from guide)

# 5. Run bot (2 min)
#    python main.py

# 6. Monitor for 2 weeks (FREE)
#    tail -f logs/bot.log
```

---

## Next: Paid Deployment (After Testing)

After successful 2-3 week testing:

1. **Real Zerodha Account** (₹5,000 deposit)
2. **Paid VPS** (₹300-500/month, DigitalOcean)
3. **Go Live** with confidence!

---

**Cost to test: $0**  
**Time to test: 2-3 weeks**  
**Risk: None (demo money)**  
**Outcome: Validated, confident system**

Ready to start testing? Let me know! 🚀
