import asyncio
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime
from sqlalchemy.orm import Session

from api.dhan_client import dhan_client
from strategies.base import TradeSignal, SignalType
from database.models import Trade, Position, get_db
from core import settings

logger = logging.getLogger(__name__)


class TradingEngine:
    """Core trading engine that executes trades based on signals"""

    def __init__(self):
        self.active = False
        self.positions: Dict[str, Position] = {}  # symbol -> Position
        self.pending_orders: Dict[str, Trade] = {}  # order_id -> Trade
        self.open_positions_count = 0
        self.daily_pnl = 0.0
        self.total_pnl = 0.0
        self.trade_callbacks: List = []

    async def start(self):
        """Start the trading engine"""
        self.active = True

        # Load existing positions from database
        await self._load_positions()

        logger.info("Trading engine started")

    async def stop(self):
        """Stop the trading engine"""
        self.active = False
        logger.info("Trading engine stopped")

    async def _load_positions(self):
        """Load open positions from database"""
        try:
            db = next(get_db())
            positions = db.query(Position).filter_by(is_open=True).all()
            for pos in positions:
                self.positions[pos.symbol] = pos
                self.open_positions_count += 1
            logger.info(f"Loaded {len(positions)} open positions")
        except Exception as e:
            logger.error(f"Error loading positions: {e}")

    def add_trade_callback(self, callback):
        """Add callback for trade events"""
        self.trade_callbacks.append(callback)

    async def process_signal(self, signal: TradeSignal):
        """Process a trade signal and execute if conditions are met"""
        if not self.active:
            logger.warning("Trading engine is not active")
            return

        symbol = signal.symbol

        # Risk management checks
        if not await self._check_risk_management(signal):
            return

        # Execute based on signal type
        if signal.signal_type == SignalType.BUY:
            await self._execute_buy(signal)
        elif signal.signal_type == SignalType.SELL:
            await self._execute_sell(signal)

    async def _check_risk_management(self, signal: TradeSignal) -> bool:
        """Check risk management rules"""
        symbol = signal.symbol

        # Check max positions
        if signal.signal_type == SignalType.BUY:
            if self.open_positions_count >= settings.MAX_POSITIONS:
                logger.warning(f"Max positions reached ({settings.MAX_POSITIONS}). Skipping signal for {symbol}")
                return False

            # Check if already have position in this symbol
            if symbol in self.positions:
                logger.warning(f"Already have position in {symbol}. Skipping buy signal")
                return False

        # Check if trying to sell without position
        if signal.signal_type == SignalType.SELL:
            if symbol not in self.positions:
                logger.warning(f"No position in {symbol}. Cannot execute sell signal")
                return False

        # Check available funds
        try:
            funds = await dhan_client.get_funds()
            available_funds = funds.get("availabelBalance", 0)  # Note: API typo in Dhan

            required_funds = signal.price * signal.quantity

            if available_funds < required_funds:
                logger.warning(f"Insufficient funds. Available: {available_funds}, Required: {required_funds}")
                return False
        except Exception as e:
            logger.error(f"Error checking funds: {e}")
            return False

        return True

    async def _execute_buy(self, signal: TradeSignal):
        """Execute a buy order"""
        try:
            order_data = {
                "transaction_type": "BUY",
                "security_id": signal.security_id,
                "exchange_segment": "NSE_EQ",
                "product_type": "CNC",
                "order_type": "MARKET",
                "quantity": signal.quantity,
                "price": 0,  # Market order
            }

            # If stop loss is set, use SL order
            if signal.stop_loss:
                order_data["order_type"] = "SL"
                order_data["trigger_price"] = signal.stop_loss

            response = await dhan_client.place_order(order_data)
            order_id = response.get("orderId")

            # Create trade record
            trade = Trade(
                order_id=order_id,
                symbol=signal.symbol,
                security_id=signal.security_id,
                transaction_type="BUY",
                order_type=order_data["order_type"],
                quantity=signal.quantity,
                entry_price=signal.price,
                stop_loss=signal.stop_loss,
                target=signal.target,
                status="PENDING",
                strategy=signal.reason
            )

            # Save to database
            db = next(get_db())
            db.add(trade)
            db.commit()

            self.pending_orders[order_id] = trade

            logger.info(f"Buy order placed: {order_id} for {signal.symbol}")

            # Notify callbacks
            for callback in self.trade_callbacks:
                await callback({
                    "type": "ORDER_PLACED",
                    "trade": trade
                })

            # Start monitoring order
            asyncio.create_task(self._monitor_order(order_id))

        except Exception as e:
            logger.error(f"Error executing buy order: {e}")

    async def _execute_sell(self, signal: TradeSignal):
        """Execute a sell order"""
        try:
            position = self.positions.get(signal.symbol)
            if not position:
                return

            order_data = {
                "transaction_type": "SELL",
                "security_id": signal.security_id,
                "exchange_segment": "NSE_EQ",
                "product_type": "CNC",
                "order_type": "MARKET",
                "quantity": position.quantity,
                "price": 0,
            }

            response = await dhan_client.place_order(order_data)
            order_id = response.get("orderId")

            # Create trade record
            trade = Trade(
                order_id=order_id,
                symbol=signal.symbol,
                security_id=signal.security_id,
                transaction_type="SELL",
                order_type="MARKET",
                quantity=position.quantity,
                entry_price=position.avg_price,
                exit_price=signal.price,
                status="PENDING",
                strategy=signal.reason
            )

            db = next(get_db())
            db.add(trade)
            db.commit()

            self.pending_orders[order_id] = trade

            logger.info(f"Sell order placed: {order_id} for {signal.symbol}")

            # Notify callbacks
            for callback in self.trade_callbacks:
                await callback({
                    "type": "ORDER_PLACED",
                    "trade": trade
                })

            # Start monitoring order
            asyncio.create_task(self._monitor_order(order_id))

        except Exception as e:
            logger.error(f"Error executing sell order: {e}")

    async def _monitor_order(self, order_id: str):
        """Monitor order status until filled or failed"""
        max_attempts = 60  # Monitor for 5 minutes
        attempt = 0

        while attempt < max_attempts:
            try:
                order_status = await dhan_client.get_order_status(order_id)
                status = order_status.get("orderStatus", "PENDING")

                if status in ["EXECUTED", "COMPLETED"]:
                    await self._handle_order_filled(order_id, order_status)
                    return
                elif status in ["REJECTED", "CANCELLED", "EXPIRED"]:
                    await self._handle_order_failed(order_id, order_status)
                    return

                await asyncio.sleep(5)
                attempt += 1

            except Exception as e:
                logger.error(f"Error monitoring order {order_id}: {e}")
                await asyncio.sleep(5)
                attempt += 1

        logger.warning(f"Order monitoring timeout for {order_id}")

    async def _handle_order_filled(self, order_id: str, order_status: Dict):
        """Handle filled order"""
        trade = self.pending_orders.get(order_id)
        if not trade:
            return

        try:
            db = next(get_db())

            # Get execution details
            executed_price = order_status.get("price", trade.entry_price)
            executed_qty = order_status.get("quantity", trade.quantity)

            trade.status = "EXECUTED"
            trade.executed_at = datetime.utcnow()

            if trade.transaction_type == "BUY":
                trade.entry_price = executed_price

                # Create position
                position = Position(
                    symbol=trade.symbol,
                    security_id=trade.security_id,
                    quantity=executed_qty,
                    avg_price=executed_price,
                    transaction_type="LONG",
                    strategy=trade.strategy
                )
                db.add(position)
                db.commit()

                self.positions[trade.symbol] = position
                self.open_positions_count += 1

            else:  # SELL
                trade.exit_price = executed_price
                trade.closed_at = datetime.utcnow()

                # Calculate P&L
                position = self.positions.get(trade.symbol)
                if position:
                    trade.pnl = (executed_price - position.avg_price) * executed_qty
                    self.total_pnl += trade.pnl
                    self.daily_pnl += trade.pnl

                    # Close position
                    position.is_open = False
                    position.realized_pnl = trade.pnl
                    del self.positions[trade.symbol]
                    self.open_positions_count -= 1

            db.commit()

            logger.info(f"Order {order_id} filled. P&L: {getattr(trade, 'pnl', 'N/A')}")

            # Notify callbacks
            for callback in self.trade_callbacks:
                await callback({
                    "type": "ORDER_FILLED",
                    "trade": trade,
                    "pnl": getattr(trade, 'pnl', None)
                })

            # Remove from pending
            del self.pending_orders[order_id]

        except Exception as e:
            logger.error(f"Error handling filled order: {e}")

    async def _handle_order_failed(self, order_id: str, order_status: Dict):
        """Handle failed/rejected order"""
        trade = self.pending_orders.get(order_id)
        if not trade:
            return

        try:
            db = next(get_db())
            trade.status = order_status.get("orderStatus", "REJECTED")
            db.commit()

            logger.error(f"Order {order_id} failed: {trade.status}")

            # Notify callbacks
            for callback in self.trade_callbacks:
                await callback({
                    "type": "ORDER_FAILED",
                    "trade": trade,
                    "reason": order_status.get("text", "Unknown error")
                })

            del self.pending_orders[order_id]

        except Exception as e:
            logger.error(f"Error handling failed order: {e}")

    def get_status(self) -> Dict[str, Any]:
        """Get current trading engine status"""
        return {
            "active": self.active,
            "open_positions": self.open_positions_count,
            "pending_orders": len(self.pending_orders),
            "daily_pnl": self.daily_pnl,
            "total_pnl": self.total_pnl,
            "positions": [
                {
                    "symbol": pos.symbol,
                    "quantity": pos.quantity,
                    "avg_price": pos.avg_price,
                    "unrealized_pnl": pos.unrealized_pnl
                }
                for pos in self.positions.values()
            ]
        }


# Global trading engine instance
trading_engine = TradingEngine()
