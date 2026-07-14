# Dual-Mode Trading System: SWING vs INTRADAY with UI Toggle

**Goal:** Build system that switches between SWING and INTRADAY trading modes via UI toggle  
**Architecture:** Config-driven, different models for each mode  
**UI:** Simple toggle button: SWING ↔ INTRADAY

---

## Part 1: Understanding SWING vs INTRADAY

### **SWING Trading (Current System)**

```
Timeframe: H1 (1-hour candles)
Hold Duration: 1-4 days
Entry: Trend-following signals
Exit: SL or TP hit, or 100-bar timeout (4+ days)
Trades per week: 5-20
Best for: Catching larger moves
Accuracy target: 60-65%

Indicators:
├─ EMA Crossover (slow)
├─ RSI (30-70 range)
├─ MACD (momentum)
└─ Trend alignment (EMA 20/50/200)

Risk per trade: 1% (position size)
SL Distance: 1.5 × ATR
TP Distance: 2.5 × ATR
R:R Ratio: 1:1.67

Pros:
✅ Capture large moves (50-100 pips)
✅ Fewer trades (less stress)
✅ Better sleep at night
✅ Lower commissions (fewer trades)

Cons:
❌ Slower profits
❌ Larger drawdowns possible
❌ Need patience
```

### **INTRADAY Trading (New Mode)**

```
Timeframe: M15 or M5 (15-min or 5-min candles)
Hold Duration: 15 min to 8 hours (same day close)
Entry: Quick reversal/momentum signals
Exit: SL or TP hit, or market close
Trades per day: 2-5
Best for: Quick profits, active trading
Accuracy target: 55-60% (harder than swing)

Indicators:
├─ Stochastic (fast oscillator)
├─ CCI (Commodity Channel Index)
├─ Volume profile
├─ Momentum (fast)
└─ Support/Resistance levels

Risk per trade: 0.5% (smaller, more frequent)
SL Distance: 1.0 × ATR
TP Distance: 1.5 × ATR
R:R Ratio: 1:1.5

Pros:
✅ Fast profits (15 min - 8 hours)
✅ More trading opportunities
✅ Quick feedback (know result same day)
✅ Active trading feel

Cons:
❌ Higher frequency = more commissions
❌ Requires active monitoring
❌ Harder to get 60%+ accuracy
❌ Emotional stress (more decisions)
```

---

## Part 2: System Architecture

### **Config-Driven Dual Mode**

```python
# config.py
TRADING_MODE = "SWING"  # or "INTRADAY"

if TRADING_MODE == "SWING":
    TIMEFRAME = "H1"
    INDICATORS_SET = "swing_indicators"
    SL_MULTIPLIER = 1.5
    TP_MULTIPLIER = 2.5
    MAX_BARS_OPEN = 100
    RISK_PER_TRADE = 1.0
    
elif TRADING_MODE == "INTRADAY":
    TIMEFRAME = "M15"  # or "M5"
    INDICATORS_SET = "intraday_indicators"
    SL_MULTIPLIER = 1.0
    TP_MULTIPLIER = 1.5
    MAX_BARS_OPEN = 32  # 8 hours of 15-min bars
    RISK_PER_TRADE = 0.5
```

---

## Part 3: Different Signal Models

### **SWING Model (Current - Trend Following)**

```python
def generate_swing_signal(df, pair):
    """
    Swing trading: Trend-following system
    Works best in trending markets
    """
    df = add_indicators(df)
    
    votes = []
    last = df.iloc[-1]
    prev = df.iloc[-2]
    
    # Voter 1: EMA Crossover (lagging but reliable)
    if prev["EMA_20"] <= prev["EMA_50"] and last["EMA_20"] > last["EMA_50"]:
        votes.append("BUY")
    elif prev["EMA_20"] >= prev["EMA_50"] and last["EMA_20"] < last["EMA_50"]:
        votes.append("SELL")
    else:
        votes.append("HOLD")
    
    # Voter 2: RSI (wide range)
    rsi = last["RSI_14"]
    if rsi < 35:
        votes.append("BUY")
    elif rsi > 65:
        votes.append("SELL")
    else:
        votes.append("HOLD")
    
    # Voter 3: MACD (momentum)
    if prev["MACDh"] <= 0 and last["MACDh"] > 0:
        votes.append("BUY")
    elif prev["MACDh"] >= 0 and last["MACDh"] < 0:
        votes.append("SELL")
    else:
        votes.append("HOLD")
    
    # Voter 4: Trend alignment
    if last["uptrend"] == 1:
        votes.append("BUY")
    elif last["downtrend"] == 1:
        votes.append("SELL")
    else:
        votes.append("HOLD")
    
    # Score: ≥2 votes for signal
    score = sum({"BUY": 1, "SELL": -1, "HOLD": 0}[v] for v in votes)
    
    if score >= 2:
        action = "BUY"
    elif score <= -2:
        action = "SELL"
    else:
        action = "HOLD"
    
    confidence = (len([v for v in votes if v == action]) / 4) * 100
    
    return {
        "action": action,
        "confidence": confidence,
        "close": float(last["close"]),
        "atr": float(last["ATR_14"]),
    }
```

### **INTRADAY Model (New - Fast Reversals)**

```python
def generate_intraday_signal(df, pair):
    """
    Intraday trading: Quick reversal system
    Works best in oscillating/ranging markets
    Higher frequency, faster exits
    """
    df = add_indicators(df)
    df = add_stochastic(df)  # New indicator
    df = add_cci(df)         # New indicator
    df = add_momentum(df)    # New indicator
    
    votes = []
    last = df.iloc[-1]
    prev = df.iloc[-2]
    
    # Voter 1: Stochastic (FAST oscillator)
    stoch_k = last["STOCH_K"]
    
    if prev["STOCH_K"] <= 20 and last["STOCH_K"] > 20:
        votes.append("BUY")  # Oversold bounce
    elif prev["STOCH_K"] >= 80 and last["STOCH_K"] < 80:
        votes.append("SELL")  # Overbought pullback
    else:
        votes.append("HOLD")
    
    # Voter 2: CCI (fast reversal indicator)
    cci = last["CCI"]
    
    if cci < -100:
        votes.append("BUY")  # Extreme low = bounce
    elif cci > 100:
        votes.append("SELL")  # Extreme high = pullback
    else:
        votes.append("HOLD")
    
    # Voter 3: Momentum (ROC - Rate of Change)
    momentum = last["MOMENTUM"]
    
    if momentum > 0 and last["close"] > last["EMA_20"]:
        votes.append("BUY")
    elif momentum < 0 and last["close"] < last["EMA_20"]:
        votes.append("SELL")
    else:
        votes.append("HOLD")
    
    # Voter 4: Volume confirmation (quick check)
    if last["volume"] > last["volume_ma"]:
        # Volume confirms = stronger signal
        pass
    else:
        # Low volume = weaker signal, skip
        return {"action": "HOLD", "reason": "Low volume"}
    
    # Score: ≥2 votes for signal (same threshold, faster indicators)
    score = sum({"BUY": 1, "SELL": -1, "HOLD": 0}[v] for v in votes)
    
    if score >= 2:
        action = "BUY"
    elif score <= -2:
        action = "SELL"
    else:
        action = "HOLD"
    
    confidence = (len([v for v in votes if v == action]) / 4) * 100
    
    return {
        "action": action,
        "confidence": confidence,
        "close": float(last["close"]),
        "atr": float(last["ATR_14"]),
    }
```

---

## Part 4: New Indicators for INTRADAY

### **Add Stochastic Oscillator**

```python
def add_stochastic(df):
    """Stochastic: Fast oversold/overbought detector"""
    stoch = ta.momentum.stoch(
        high=df["high"],
        low=df["low"],
        close=df["close"],
        window=14,
        smooth_k=3,
        smooth_d=3
    )
    df["STOCH_K"] = stoch.iloc[:, 0]
    df["STOCH_D"] = stoch.iloc[:, 1]
    return df

# STOCH_K < 20 = Oversold (BUY opportunity)
# STOCH_K > 80 = Overbought (SELL opportunity)
```

### **Add CCI (Commodity Channel Index)**

```python
def add_cci(df):
    """CCI: Detects extreme price deviations"""
    cci = ta.volatility.donchian_channel(
        high=df["high"],
        low=df["low"],
        close=df["close"],
        window=20
    )
    # Or use: ta.momentum.cci(high, low, close, window=20)
    df["CCI"] = cci
    return df

# CCI < -100 = Extreme low = BUY
# CCI > 100 = Extreme high = SELL
```

### **Add Momentum (ROC)**

```python
def add_momentum(df):
    """ROC: Rate of Change (momentum indicator)"""
    df["MOMENTUM"] = df["close"].pct_change(12) * 100
    df["MOMENTUM_MA"] = df["MOMENTUM"].rolling(5).mean()
    return df

# Momentum > 0 and rising = BUY pressure
# Momentum < 0 and falling = SELL pressure
```

### **Add Volume Analysis**

```python
def add_volume(df):
    """Volume: Confirms strength of move"""
    df["VOLUME_MA"] = df["volume"].rolling(20).mean()
    df["VOLUME_RATIO"] = df["volume"] / df["VOLUME_MA"]
    return df

# Volume_ratio > 1.2 = Strong move
# Volume_ratio < 0.8 = Weak move (skip)
```

---

## Part 5: UI Toggle Implementation

### **Simple Web UI (HTML + JavaScript)**

```html
<!-- dashboard.html -->
<!DOCTYPE html>
<html>
<head>
    <title>Forex Bot Dashboard</title>
    <style>
        .toggle {
            display: flex;
            gap: 10px;
            margin: 20px;
        }
        .toggle button {
            padding: 10px 20px;
            font-size: 16px;
            border: 2px solid #ccc;
            cursor: pointer;
        }
        .toggle button.active {
            background: #4CAF50;
            color: white;
            border-color: #4CAF50;
        }
    </style>
</head>
<body>
    <h1>Forex Trading Bot</h1>
    
    <!-- Mode Toggle -->
    <div class="toggle">
        <button id="swing-btn" class="active">SWING Trading</button>
        <button id="intraday-btn">INTRADAY Trading</button>
    </div>
    
    <!-- Display Current Mode -->
    <div id="mode-display">
        <h2>Mode: <span id="current-mode">SWING</span></h2>
        <p>Timeframe: <span id="timeframe">H1</span></p>
        <p>Hold: <span id="hold-time">1-4 days</span></p>
        <p>Trades/week: <span id="trades-freq">5-20</span></p>
    </div>
    
    <!-- Status -->
    <div id="status">
        <h3>Status</h3>
        <p>Running in: <span id="mode-status">SWING MODE</span></p>
        <p>Last signal: <span id="last-signal">-</span></p>
        <p>Open trades: <span id="open-trades">0</span></p>
    </div>
    
    <script>
        // Toggle between modes
        document.getElementById('swing-btn').addEventListener('click', () => {
            setMode('SWING');
        });
        
        document.getElementById('intraday-btn').addEventListener('click', () => {
            setMode('INTRADAY');
        });
        
        function setMode(mode) {
            // Send to backend
            fetch('/api/set-mode', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({mode: mode})
            });
            
            // Update UI
            document.getElementById('current-mode').textContent = mode;
            document.getElementById('mode-status').textContent = mode + ' MODE';
            
            if (mode === 'SWING') {
                document.getElementById('timeframe').textContent = 'H1';
                document.getElementById('hold-time').textContent = '1-4 days';
                document.getElementById('trades-freq').textContent = '5-20';
                document.getElementById('swing-btn').classList.add('active');
                document.getElementById('intraday-btn').classList.remove('active');
            } else {
                document.getElementById('timeframe').textContent = 'M15';
                document.getElementById('hold-time').textContent = '15 min - 8 hours';
                document.getElementById('trades-freq').textContent = '2-5';
                document.getElementById('swing-btn').classList.remove('active');
                document.getElementById('intraday-btn').classList.add('active');
            }
        }
    </script>
</body>
</html>
```

### **Backend API (FastAPI)**

```python
# api_server.py

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
import json

app = FastAPI()

# Global mode setting
current_mode = {"mode": "SWING"}

@app.post("/api/set-mode")
async def set_mode(request: dict):
    """Change trading mode"""
    mode = request.get("mode", "SWING")
    current_mode["mode"] = mode
    
    # Update config file
    config_data = {
        "trading_mode": mode,
        "timeframe": "H1" if mode == "SWING" else "M15",
        "sl_multiplier": 1.5 if mode == "SWING" else 1.0,
        "tp_multiplier": 2.5 if mode == "SWING" else 1.5,
        "max_bars_open": 100 if mode == "SWING" else 32,
        "risk_per_trade": 1.0 if mode == "SWING" else 0.5,
    }
    
    # Save to config file (bot will read on next cycle)
    with open("trading_mode.json", "w") as f:
        json.dump(config_data, f)
    
    return {"status": "Mode changed", "mode": mode}

@app.get("/api/current-mode")
async def get_current_mode():
    """Get current trading mode"""
    return current_mode

@app.get("/api/dashboard")
async def get_dashboard():
    """Get dashboard data"""
    return {
        "mode": current_mode["mode"],
        "status": "Running",
        "trades": 5,
        "win_rate": 45.6,
    }

# Serve static files
app.mount("/", StaticFiles(directory="static", html=True))
```

---

## Part 6: Config Structure

### **config.py - Dynamic Mode Selection**

```python
import os
import json
from dotenv import load_dotenv

load_dotenv()

# Default mode
DEFAULT_MODE = os.getenv("TRADING_MODE", "SWING")

# Load mode from file if changed via UI
try:
    with open("trading_mode.json", "r") as f:
        mode_config = json.load(f)
        TRADING_MODE = mode_config.get("mode", DEFAULT_MODE)
        TIMEFRAME = mode_config.get("timeframe", "H1")
        ATR_SL_MULTIPLIER = mode_config.get("sl_multiplier", 1.5)
        ATR_TP_MULTIPLIER = mode_config.get("tp_multiplier", 2.5)
        MAX_BARS_OPEN = mode_config.get("max_bars_open", 100)
        MAX_RISK_PER_TRADE_PCT = mode_config.get("risk_per_trade", 1.0)
except:
    # Use defaults
    TRADING_MODE = DEFAULT_MODE
    
    if TRADING_MODE == "SWING":
        TIMEFRAME = "H1"
        ATR_SL_MULTIPLIER = 1.5
        ATR_TP_MULTIPLIER = 2.5
        MAX_BARS_OPEN = 100
        MAX_RISK_PER_TRADE_PCT = 1.0
    else:  # INTRADAY
        TIMEFRAME = "M15"
        ATR_SL_MULTIPLIER = 1.0
        ATR_TP_MULTIPLIER = 1.5
        MAX_BARS_OPEN = 32
        MAX_RISK_PER_TRADE_PCT = 0.5

# Rest of config...
TRADING_PAIRS = os.getenv("TRADING_PAIRS", "EURUSD,GBPUSD").split(",")
```

---

## Part 7: Updated main.py

### **Mode-Aware Signal Generation**

```python
def generate_signal(df, pair, config):
    """Generate signal based on current mode"""
    
    if config.TRADING_MODE == "SWING":
        return generate_swing_signal(df, pair)
    else:
        return generate_intraday_signal(df, pair)

def generate_swing_signal(df, pair):
    """Original system - trend following"""
    # ... (existing 4-voter code)
    pass

def generate_intraday_signal(df, pair):
    """New system - fast reversals"""
    # ... (stochastic + CCI + momentum code)
    pass
```

---

## Part 8: Comparison Matrix

### **Mode Selection Guide**

```
                    SWING           INTRADAY
Timeframe           H1              M15
Hold Duration       1-4 days        15 min - 8 hours
Trades/day          1-2             2-5
Trades/week         5-20            10-25
Entry Signal        Trend break     Reversal
Exit Signal         TP/SL hit       TP/SL/close
Risk per trade      1.0%            0.5%
SL Distance         1.5×ATR         1.0×ATR
TP Distance         2.5×ATR         1.5×ATR
R:R Ratio           1:1.67          1:1.5
Accuracy target     60-65%          55-60%
Best market         Trending        Ranging
Indicators          Slow (EMA,RSI)  Fast (Stoch,CCI)
Emotional stress    Low             High
Commission cost     Low             Medium
Monitoring required Part-time       Active
Best for            Patient         Active
```

---

## Part 9: Implementation Steps

### **Step 1: Create Signal Models (1 hour)**

```
Create two functions:
├─ generate_swing_signal() [already exists]
└─ generate_intraday_signal() [create new]

New indicators for intraday:
├─ add_stochastic()
├─ add_cci()
├─ add_momentum()
└─ add_volume()
```

### **Step 2: Create Config System (30 min)**

```
├─ Update config.py for dual mode
├─ Create trading_mode.json file
└─ Load mode dynamically
```

### **Step 3: Create Web Dashboard (1 hour)**

```
├─ HTML page with toggle buttons
├─ CSS styling
└─ JavaScript toggle logic
```

### **Step 4: Create API Endpoints (30 min)**

```
├─ /api/set-mode (POST)
├─ /api/current-mode (GET)
└─ /api/dashboard (GET)
```

### **Step 5: Update main.py (30 min)**

```
├─ Read trading mode
├─ Select correct signal generator
├─ Apply correct parameters
└─ Log mode in trades.csv
```

### **Step 6: Test Both Modes (1 hour)**

```
├─ Backtest SWING mode
├─ Backtest INTRADAY mode
├─ Compare results
└─ Validate toggle works
```

**Total Implementation Time: 4-5 hours**

---

## Part 10: Full Architecture Diagram

```
┌─────────────────────────────────────────────────────┐
│          Web Dashboard (HTML + JavaScript)          │
│                                                     │
│    [SWING Toggle] ←→ [INTRADAY Toggle]             │
│          ↓              ↓                           │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│            API Server (FastAPI)                     │
│                                                     │
│    POST /api/set-mode                              │
│    ↓                                                │
│    Save to trading_mode.json                        │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│            Main Bot (main.py)                       │
│                                                     │
│    1. Read trading_mode.json                        │
│    2. Load correct config (SWING or INTRADAY)       │
│    3. Fetch candles (H1 or M15)                     │
│    4. Generate signal (swing or intraday model)     │
│    5. Place order with correct parameters           │
│    6. Log mode in CSV                               │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│         Signal Generators                           │
│                                                     │
│    SWING Mode:                                      │
│    ├─ EMA Crossover (slow)                          │
│    ├─ RSI (wide range)                              │
│    ├─ MACD                                          │
│    └─ Trend Alignment                               │
│                                                     │
│    INTRADAY Mode:                                   │
│    ├─ Stochastic (fast)                             │
│    ├─ CCI (reversals)                               │
│    ├─ Momentum (ROC)                                │
│    └─ Volume (confirmation)                         │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│         Broker Interface (Zerodha)                  │
│                                                     │
│    Place orders with mode-appropriate parameters    │
│    ├─ SWING: Larger SL, larger TP                   │
│    └─ INTRADAY: Tight SL, quick TP                  │
└─────────────────────────────────────────────────────┘
```

---

## Part 11: Expected Results

### **SWING Mode Results (Existing)**

```
Timeframe: H1
Accuracy: 45-65% (with improvements)
Avg Trade Duration: 24-96 hours
Trades/week: 5-20
Win Rate: 50-65%
Drawdown: 5-15%
Return: +15-35% annually
```

### **INTRADAY Mode Results (New)**

```
Timeframe: M15
Accuracy: 50-60% (harder than swing)
Avg Trade Duration: 2-8 hours
Trades/day: 2-5
Win Rate: 48-58%
Drawdown: 3-8% (smaller moves)
Return: +10-25% annually
```

---

## Summary: What You're Building

```
┌────────────────────────────────────┐
│   Dual-Mode Trading System         │
│                                    │
│   [Toggle] SWING ↔ INTRADAY        │
│                                    │
│   Each mode has:                   │
│   ├─ Different timeframe (H1 vs M15)
│   ├─ Different indicators          │
│   ├─ Different parameters          │
│   ├─ Different risk sizing         │
│   └─ Different accuracy targets    │
│                                    │
│   Backend selects model based on   │
│   current mode → generates signal  │
└────────────────────────────────────┘
```

---

## Ready to Build?

### What I'll Create:

1. **Signal Models**
   - Swing signal generator (improved 4-voter)
   - Intraday signal generator (stochastic-based)

2. **New Indicators**
   - Stochastic oscillator
   - CCI
   - Momentum/ROC
   - Volume analysis

3. **Config System**
   - Dynamic mode loading
   - Parameter switching per mode

4. **Web Dashboard**
   - Toggle buttons (SWING/INTRADAY)
   - Mode display
   - Status indicators

5. **API Endpoints**
   - Set mode endpoint
   - Get mode endpoint
   - Dashboard data endpoint

6. **Updated main.py**
   - Mode-aware signal generation
   - Correct parameter application

### Which part do you want first?

1. Signal models (code the indicators)
2. Web dashboard (UI with toggle)
3. Config system (backend setup)
4. All together (complete system)

Let me know! 🚀
