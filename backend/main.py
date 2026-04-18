#!/usr/bin/env python3
"""
Trading Bot with Dhan API Integration
Live Dashboard for Automated Trading
"""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from api.routes import router
from api.dhan_client import dhan_client
from api.websocket_client import dhan_ws_client
from websocket.server import dashboard_ws_server
from core.trading_engine import trading_engine
from strategies.manager import strategy_manager
from strategies.moving_average import MovingAverageCrossover, EMAStrategy
from database.models import init_db

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# Startup/Shutdown events
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Handle startup and shutdown events"""
    # Startup
    logger.info("Starting Trading Bot...")

    # Initialize database
    init_db()
    logger.info("Database initialized")

    # Register strategies
    ma_strategy = MovingAverageCrossover(short_period=9, long_period=21)
    ema_strategy = EMAStrategy(ema_period=20)

    # Add NIFTY 50 stocks to watchlist (example)
    nifty50_symbols = [
        "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK",
        "HINDUNILVR", "ITC", "SBIN", "BHARTIARTL", "KOTAKBANK"
    ]
    ma_strategy.add_to_watchlist(nifty50_symbols)
    ema_strategy.add_to_watchlist(nifty50_symbols)

    strategy_manager.register_strategy(ma_strategy)
    strategy_manager.register_strategy(ema_strategy)

    # Connect strategy manager to trading engine
    strategy_manager.add_signal_callback(trading_engine.process_signal)

    logger.info("Strategies registered")

    # Start dashboard WebSocket server
    await dashboard_ws_server.start()

    logger.info("Trading Bot started successfully")
    logger.info(f"Dashboard available at: http://localhost:8000")

    yield

    # Shutdown
    logger.info("Shutting down Trading Bot...")

    await trading_engine.stop()
    await dashboard_ws_server.stop()
    await dhan_ws_client.stop()
    await dhan_client.close()

    logger.info("Trading Bot shutdown complete")


# Create FastAPI app
app = FastAPI(
    title="Trading Bot API",
    description="Automated Trading Bot with Dhan Integration",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routes
app.include_router(router, prefix="/api")


# Serve static files (dashboard)
try:
    app.mount("/static", StaticFiles(directory="static"), name="static")
except:
    pass


@app.get("/")
async def root():
    """Serve the dashboard"""
    try:
        return FileResponse("static/index.html")
    except:
        return {"message": "Trading Bot API is running", "docs": "/docs"}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for dashboard updates"""
    await websocket.accept()
    dashboard_ws_server.clients.add(websocket)

    try:
        while True:
            data = await websocket.receive_json()
            await dashboard_ws_server._handle_message(websocket, data)
    except:
        pass
    finally:
        dashboard_ws_server.clients.discard(websocket)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
