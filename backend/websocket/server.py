import asyncio
import websockets
import json
from typing import Dict, Set, Any
from datetime import datetime
import logging

from strategies.manager import strategy_manager
from strategies.base import TradeSignal
from core.trading_engine import trading_engine

logger = logging.getLogger(__name__)


class DashboardWebSocketServer:
    """WebSocket server for live dashboard updates"""

    def __init__(self, host: str = "0.0.0.0", port: int = 8765):
        self.host = host
        self.port = port
        self.clients: Set[websockets.WebSocketServerProtocol] = set()
        self.server = None
        self.running = False

        # Subscribe to events
        trading_engine.add_trade_callback(self._on_trade_event)
        strategy_manager.add_signal_callback(self._on_signal)

    async def start(self):
        """Start the WebSocket server"""
        self.running = True
        self.server = await websockets.serve(
            self._handle_client,
            self.host,
            self.port
        )
        logger.info(f"Dashboard WebSocket server started on ws://{self.host}:{self.port}")

    async def stop(self):
        """Stop the WebSocket server"""
        self.running = False
        if self.server:
            self.server.close()
            await self.server.wait_closed()

        # Close all client connections
        for client in self.clients:
            await client.close()

        logger.info("Dashboard WebSocket server stopped")

    async def _handle_client(self, websocket: websockets.WebSocketServerProtocol, path: str):
        """Handle new client connection"""
        self.clients.add(websocket)
        client_ip = websocket.remote_address[0] if websocket.remote_address else "unknown"
        logger.info(f"Client connected: {client_ip}. Total clients: {len(self.clients)}")

        try:
            # Send initial state
            await self._send_initial_state(websocket)

            async for message in websocket:
                try:
                    data = json.loads(message)
                    await self._handle_message(websocket, data)
                except json.JSONDecodeError:
                    logger.error(f"Invalid JSON received from client: {message}")
                except Exception as e:
                    logger.error(f"Error handling message: {e}")
        except websockets.exceptions.ConnectionClosed:
            logger.info(f"Client disconnected: {client_ip}")
        finally:
            self.clients.discard(websocket)

    async def _send_initial_state(self, websocket: websockets.WebSocketServerProtocol):
        """Send initial state to newly connected client"""
        # Send current positions
        positions = [
            {
                "symbol": pos.symbol,
                "security_id": pos.security_id,
                "quantity": pos.quantity,
                "avg_price": pos.avg_price,
                "unrealized_pnl": pos.unrealized_pnl,
                "opened_at": pos.opened_at.isoformat() if pos.opened_at else None
            }
            for pos in trading_engine.positions.values()
        ]

        await websocket.send(json.dumps({
            "type": "INITIAL_STATE",
            "data": {
                "positions": positions,
                "open_positions_count": trading_engine.open_positions_count,
                "daily_pnl": trading_engine.daily_pnl,
                "total_pnl": trading_engine.total_pnl,
                "engine_active": trading_engine.active
            }
        }))

    async def _handle_message(self, websocket: websockets.WebSocketServerProtocol, data: Dict):
        """Handle incoming client messages"""
        msg_type = data.get("type")

        if msg_type == "GET_POSITIONS":
            await self._send_positions(websocket)
        elif msg_type == "GET_STRATEGIES":
            await self._send_strategies(websocket)
        elif msg_type == "TOGGLE_STRATEGY":
            await self._toggle_strategy(data.get("strategy_name"))
        elif msg_type == "UPDATE_STRATEGY_PARAMS":
            await self._update_strategy_params(
                data.get("strategy_name"),
                data.get("parameters", {})
            )
        elif msg_type == "START_ENGINE":
            await trading_engine.start()
            await self.broadcast({"type": "ENGINE_STATUS", "active": True})
        elif msg_type == "STOP_ENGINE":
            await trading_engine.stop()
            await self.broadcast({"type": "ENGINE_STATUS", "active": False})
        elif msg_type == "GET_STATUS":
            await websocket.send(json.dumps({
                "type": "ENGINE_STATUS",
                "data": trading_engine.get_status()
            }))

    async def _send_positions(self, websocket: websockets.WebSocketServerProtocol):
        """Send current positions to client"""
        positions = [
            {
                "symbol": pos.symbol,
                "quantity": pos.quantity,
                "avg_price": pos.avg_price,
                "unrealized_pnl": pos.unrealized_pnl
            }
            for pos in trading_engine.positions.values()
        ]

        await websocket.send(json.dumps({
            "type": "POSITIONS_UPDATE",
            "data": positions
        }))

    async def _send_strategies(self, websocket: websockets.WebSocketServerProtocol):
        """Send all strategies status"""
        strategies = strategy_manager.get_status()
        await websocket.send(json.dumps({
            "type": "STRATEGIES_UPDATE",
            "data": strategies
        }))

    async def _toggle_strategy(self, strategy_name: str):
        """Toggle strategy on/off"""
        strategy = strategy_manager.get_strategy(strategy_name)
        if strategy:
            if strategy.is_active:
                strategy_manager.deactivate_strategy(strategy_name)
            else:
                strategy_manager.activate_strategy(strategy_name)

            await self.broadcast({
                "type": "STRATEGY_STATUS",
                "name": strategy_name,
                "is_active": not strategy.is_active
            })

    async def _update_strategy_params(self, strategy_name: str, parameters: Dict):
        """Update strategy parameters"""
        strategy_manager.update_strategy_parameters(strategy_name, parameters)
        await self.broadcast({
            "type": "STRATEGY_UPDATED",
            "name": strategy_name,
            "parameters": parameters
        })

    async def _on_trade_event(self, event: Dict):
        """Handle trade events from trading engine"""
        await self.broadcast({
            "type": "TRADE_EVENT",
            "data": event
        })

    async def _on_signal(self, signal: TradeSignal):
        """Handle strategy signals"""
        await self.broadcast({
            "type": "SIGNAL",
            "data": {
                "signal_type": signal.signal_type.value,
                "symbol": signal.symbol,
                "price": signal.price,
                "quantity": signal.quantity,
                "confidence": signal.confidence,
                "reason": signal.reason,
                "timestamp": signal.timestamp.isoformat()
            }
        })

    async def broadcast(self, message: Dict):
        """Broadcast message to all connected clients"""
        if not self.clients:
            return

        message_json = json.dumps(message)
        disconnected = set()

        for client in self.clients:
            try:
                await client.send(message_json)
            except websockets.exceptions.ConnectionClosed:
                disconnected.add(client)
            except Exception as e:
                logger.error(f"Error broadcasting to client: {e}")
                disconnected.add(client)

        # Remove disconnected clients
        self.clients -= disconnected

    async def send_market_data(self, data: Dict):
        """Broadcast market data"""
        await self.broadcast({
            "type": "MARKET_DATA",
            "data": data
        })


# Global WebSocket server instance
dashboard_ws_server = DashboardWebSocketServer()
