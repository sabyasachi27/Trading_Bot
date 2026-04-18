from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta

from database.models import Trade, Position, TradeLog, get_db
from api.dhan_client import dhan_client
from core.trading_engine import trading_engine
from strategies.manager import strategy_manager
from strategies.base import BaseStrategy
from strategies.moving_average import MovingAverageCrossover, EMAStrategy

router = APIRouter()


# ===== Trading Engine Endpoints =====

@router.get("/engine/status")
async def get_engine_status():
    """Get trading engine status"""
    return trading_engine.get_status()


@router.post("/engine/start")
async def start_engine():
    """Start the trading engine"""
    await trading_engine.start()
    return {"status": "success", "message": "Trading engine started"}


@router.post("/engine/stop")
async def stop_engine():
    """Stop the trading engine"""
    await trading_engine.stop()
    return {"status": "success", "message": "Trading engine stopped"}


# ===== Positions Endpoints =====

@router.get("/positions")
async def get_positions(db: Session = Depends(get_db)):
    """Get all positions"""
    positions = db.query(Position).filter_by(is_open=True).all()
    return [
        {
            "id": pos.id,
            "symbol": pos.symbol,
            "security_id": pos.security_id,
            "quantity": pos.quantity,
            "avg_price": pos.avg_price,
            "transaction_type": pos.transaction_type,
            "unrealized_pnl": pos.unrealized_pnl,
            "realized_pnl": pos.realized_pnl,
            "opened_at": pos.opened_at.isoformat() if pos.opened_at else None
        }
        for pos in positions
    ]


@router.get("/positions/closed")
async def get_closed_positions(db: Session = Depends(get_db)):
    """Get closed positions"""
    positions = db.query(Position).filter_by(is_open=False).order_by(Position.updated_at.desc()).limit(100).all()
    return [
        {
            "id": pos.id,
            "symbol": pos.symbol,
            "realized_pnl": pos.realized_pnl,
            "opened_at": pos.opened_at.isoformat() if pos.opened_at else None,
            "closed_at": pos.updated_at.isoformat() if pos.updated_at else None
        }
        for pos in positions
    ]


# ===== Trades Endpoints =====

@router.get("/trades")
async def get_trades(limit: int = 100, db: Session = Depends(get_db)):
    """Get recent trades"""
    trades = db.query(Trade).order_by(Trade.created_at.desc()).limit(limit).all()
    return [
        {
            "id": trade.id,
            "order_id": trade.order_id,
            "symbol": trade.symbol,
            "transaction_type": trade.transaction_type,
            "quantity": trade.quantity,
            "entry_price": trade.entry_price,
            "exit_price": trade.exit_price,
            "status": trade.status,
            "pnl": trade.pnl,
            "strategy": trade.strategy,
            "created_at": trade.created_at.isoformat() if trade.created_at else None
        }
        for trade in trades
    ]


@router.get("/trades/today")
async def get_today_trades(db: Session = Depends(get_db)):
    """Get today's trades"""
    today = datetime.utcnow().date()
    tomorrow = today + timedelta(days=1)

    trades = db.query(Trade).filter(
        Trade.created_at >= today,
        Trade.created_at < tomorrow
    ).order_by(Trade.created_at.desc()).all()

    total_pnl = sum(t.pnl for t in trades if t.pnl is not None)

    return {
        "trades": [
            {
                "id": trade.id,
                "symbol": trade.symbol,
                "transaction_type": trade.transaction_type,
                "quantity": trade.quantity,
                "entry_price": trade.entry_price,
                "exit_price": trade.exit_price,
                "status": trade.status,
                "pnl": trade.pnl,
                "created_at": trade.created_at.isoformat() if trade.created_at else None
            }
            for trade in trades
        ],
        "count": len(trades),
        "total_pnl": total_pnl
    }


# ===== Strategy Endpoints =====

@router.get("/strategies")
async def get_strategies():
    """Get all strategies status"""
    return strategy_manager.get_status()


@router.post("/strategies/{strategy_name}/activate")
async def activate_strategy(strategy_name: str):
    """Activate a strategy"""
    strategy = strategy_manager.get_strategy(strategy_name)
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")

    strategy_manager.activate_strategy(strategy_name)
    return {"status": "success", "message": f"Strategy {strategy_name} activated"}


@router.post("/strategies/{strategy_name}/deactivate")
async def deactivate_strategy(strategy_name: str):
    """Deactivate a strategy"""
    strategy = strategy_manager.get_strategy(strategy_name)
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")

    strategy_manager.deactivate_strategy(strategy_name)
    return {"status": "success", "message": f"Strategy {strategy_name} deactivated"}


@router.put("/strategies/{strategy_name}/parameters")
async def update_strategy_parameters(strategy_name: str, parameters: Dict[str, Any]):
    """Update strategy parameters"""
    strategy = strategy_manager.get_strategy(strategy_name)
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")

    strategy_manager.update_strategy_parameters(strategy_name, parameters)
    return {"status": "success", "parameters": strategy.parameters}


@router.post("/strategies/{strategy_name}/watchlist")
async def add_to_watchlist(strategy_name: str, symbols: List[str]):
    """Add symbols to strategy watchlist"""
    strategy = strategy_manager.get_strategy(strategy_name)
    if not strategy:
        raise HTTPException(status_code=404, detail="Strategy not found")

    strategy.add_to_watchlist(symbols)
    return {"status": "success", "watchlist": strategy.watchlist}


# ===== Market Data Endpoints =====

@router.get("/market/funds")
async def get_funds():
    """Get account funds"""
    try:
        funds = await dhan_client.get_funds()
        return funds
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/market/holdings")
async def get_holdings():
    """Get holdings from broker"""
    try:
        holdings = await dhan_client.get_holdings()
        return {"holdings": holdings}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/market/quote/{security_id}")
async def get_quote(security_id: str, exchange: str = "NSE_EQ"):
    """Get quote for a symbol"""
    try:
        quote = await dhan_client.get_quote(security_id, exchange)
        return quote
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ===== Performance Endpoints =====

@router.get("/performance/summary")
async def get_performance_summary(db: Session = Depends(get_db)):
    """Get trading performance summary"""
    # Get all completed trades
    trades = db.query(Trade).filter(
        Trade.status.in_(["EXECUTED", "COMPLETED"])
    ).all()

    total_trades = len(trades)
    winning_trades = len([t for t in trades if t.pnl and t.pnl > 0])
    losing_trades = len([t for t in trades if t.pnl and t.pnl < 0])

    total_pnl = sum(t.pnl for t in trades if t.pnl is not None)
    avg_pnl = total_pnl / total_trades if total_trades > 0 else 0

    win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0

    # Today's performance
    today = datetime.utcnow().date()
    today_trades = [t for t in trades if t.executed_at and t.executed_at.date() == today]
    today_pnl = sum(t.pnl for t in today_trades if t.pnl is not None)

    return {
        "total_trades": total_trades,
        "winning_trades": winning_trades,
        "losing_trades": losing_trades,
        "win_rate": round(win_rate, 2),
        "total_pnl": round(total_pnl, 2),
        "average_pnl": round(avg_pnl, 2),
        "today_pnl": round(today_pnl, 2),
        "open_positions": trading_engine.open_positions_count
    }


# ===== Manual Order Endpoints =====

@router.post("/orders")
async def place_manual_order(order: Dict[str, Any]):
    """Place a manual order"""
    try:
        response = await dhan_client.place_order(order)
        return {"status": "success", "order": response}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/orders/{order_id}")
async def cancel_order(order_id: str):
    """Cancel an order"""
    try:
        response = await dhan_client.cancel_order(order_id)
        return {"status": "success", "order": response}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/orders/{order_id}")
async def get_order_status(order_id: str):
    """Get order status"""
    try:
        status = await dhan_client.get_order_status(order_id)
        return status
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
