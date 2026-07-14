"""
api_server.py
════════════════════════════════════════════════════════════════
FastAPI server for Forex Trading Bot dashboard

Endpoints:
- POST /api/set-mode          - Change trading mode
- GET /api/current-mode       - Get current mode
- GET /api/dashboard          - Get dashboard data
- GET /api/config             - Get full configuration
- GET /api/health             - Health check
- GET / (root)                - Serve dashboard.html

Run:
    python api_server.py

Then open: http://localhost:8000
"""

import logging
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, Any

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import uvicorn

from mode_config import (
    get_mode_manager,
    set_current_mode,
    get_current_mode,
    get_mode_config,
    get_mode_info,
)

# Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)

# FastAPI App
app = FastAPI(
    title="Forex Trading Bot API",
    description="REST API for dual-mode trading bot",
    version="2.0.0",
)

# Static files
static_path = Path("static")
if static_path.exists():
    app.mount("/static", StaticFiles(directory="static"), name="static")

# ═════════════════════════════════════════════════════════════
# REQUEST/RESPONSE MODELS
# ═════════════════════════════════════════════════════════════

class SetModeRequest(BaseModel):
    mode: str

class SetModeResponse(BaseModel):
    status: str
    mode: str
    message: str

class DashboardData(BaseModel):
    mode: str
    status: str
    last_signal: str
    open_trades: int
    daily_pnl: float
    timestamp: str

class ConfigResponse(BaseModel):
    mode: str
    timeframe: str
    signal_model: str
    trading_pairs: list[str]
    risk_per_trade_pct: float
    atr_sl_multiplier: float
    atr_tp_multiplier: float
    max_open_trades: int
    max_daily_loss_pct: float

class HealthResponse(BaseModel):
    status: str
    timestamp: str
    version: str

# ═════════════════════════════════════════════════════════════
# ROUTES
# ═════════════════════════════════════════════════════════════

@app.get("/", tags=["UI"])
async def get_dashboard():
    """Serve dashboard HTML page."""
    dashboard_path = Path("static") / "dashboard.html"
    if not dashboard_path.exists():
        raise HTTPException(status_code=404, detail="Dashboard not found")
    return FileResponse(dashboard_path)

@app.post("/api/set-mode", response_model=SetModeResponse, tags=["Mode"])
async def set_mode(request: SetModeRequest):
    """Change trading mode."""
    if request.mode not in ("SWING", "INTRADAY"):
        raise HTTPException(status_code=400, detail="Invalid mode")
    
    success = set_current_mode(request.mode)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to set mode")
    
    logger.info(f"Mode changed to {request.mode}")
    return SetModeResponse(
        status="success",
        mode=request.mode,
        message=f"Mode changed to {request.mode}",
    )

@app.get("/api/current-mode", tags=["Mode"])
async def get_mode():
    """Get current mode."""
    try:
        return get_mode_info()
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Failed to get mode")

@app.get("/api/dashboard", response_model=DashboardData, tags=["Dashboard"])
async def get_dashboard_data():
    """Get dashboard data."""
    try:
        status_data = _read_bot_status()
        return DashboardData(
            mode=get_current_mode(),
            status=status_data.get("status", "Running"),
            last_signal=status_data.get("last_signal", "—"),
            open_trades=status_data.get("open_trades", 0),
            daily_pnl=status_data.get("daily_pnl", 0.0),
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Failed to get data")

@app.get("/api/config", response_model=ConfigResponse, tags=["Config"])
async def get_config():
    """Get configuration."""
    try:
        config = get_mode_config()
        return ConfigResponse(
            mode=config.get("mode", "SWING"),
            timeframe=config.get("timeframe", "H1"),
            signal_model=config.get("signal_model", "swing"),
            trading_pairs=config.get("trading_pairs", []),
            risk_per_trade_pct=config.get("risk_per_trade_pct", 1.0),
            atr_sl_multiplier=config.get("atr_sl_multiplier", 1.5),
            atr_tp_multiplier=config.get("atr_tp_multiplier", 2.5),
            max_open_trades=config.get("max_open_trades", 5),
            max_daily_loss_pct=config.get("max_daily_loss_pct", 3.0),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Failed to get config")

@app.get("/api/health", response_model=HealthResponse, tags=["System"])
async def health_check():
    """Health check."""
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        version="2.0.0",
    )

# ═════════════════════════════════════════════════════════════
# HELPERS
# ═════════════════════════════════════════════════════════════

def _read_bot_status() -> Dict[str, Any]:
    """Read bot status from file."""
    status_file = Path("bot_status.json")
    try:
        if status_file.exists():
            with open(status_file, "r") as f:
                return json.load(f)
    except Exception as exc:
        logger.warning(f"Could not read bot status: {exc}")
    
    return {
        "status": "Running",
        "last_signal": "—",
        "open_trades": 0,
        "daily_pnl": 0.0,
    }

def write_bot_status(status_data: Dict[str, Any]):
    """Write bot status to file."""
    try:
        with open("bot_status.json", "w") as f:
            json.dump(status_data, f)
    except Exception as exc:
        logger.error(f"Error writing status: {exc}")

# ═════════════════════════════════════════════════════════════
# MAIN
# ═════════════════════════════════════════════════════════════

def main():
    """Start API server."""
    logger.info("=" * 60)
    logger.info("Forex Trading Bot API Server v2.0")
    logger.info("=" * 60)
    logger.info("🚀 Starting API server...")
    logger.info("📊 Dashboard: http://localhost:8000")
    logger.info("📚 API Docs: http://localhost:8000/docs")
    logger.info(f"⚙️  Mode: {get_current_mode()}")
    logger.info("=" * 60)
    
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")

if __name__ == "__main__":
    main()
