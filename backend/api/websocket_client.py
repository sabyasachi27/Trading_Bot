import asyncio
import websockets
import json
from typing import Callable, Dict, Any, Optional, Set
from datetime import datetime
import logging
from core import settings

logger = logging.getLogger(__name__)


class DhanWebSocketClient:
    """WebSocket client for Dhan live market data"""

    # Dhan WebSocket endpoints
    MARKET_DATA_URL = "wss://api-feed-prod.dhan.co"
    ORDER_UPDATES_URL = "wss://api-order-update.dhan.co"

    def __init__(self):
        self.client_id = settings.DHAN_CLIENT_ID
        self.access_token = settings.DHAN_ACCESS_TOKEN
        self.market_ws: Optional[websockets.WebSocketClientProtocol] = None
        self.order_ws: Optional[websockets.WebSocketClientProtocol] = None
        self.running = False
        self.subscribed_instruments: Set[str] = set()
        self.market_data_callbacks: List[Callable[[Dict[str, Any]], None]] = []
        self.order_update_callbacks: List[Callable[[Dict[str, Any]], None]] = []
        self._tasks: list = []

    def add_market_data_callback(self, callback: Callable[[Dict[str, Any]], None]):
        """Add callback for market data updates"""
        self.market_data_callbacks.append(callback)

    def add_order_update_callback(self, callback: Callable[[Dict[str, Any]], None]):
        """Add callback for order updates"""
        self.order_update_callbacks.append(callback)

    async def _connect_market_data(self):
        """Connect to market data WebSocket"""
        try:
            headers = {
                "Authorization": f"Bearer {self.access_token}",
                "client-id": self.client_id
            }

            self.market_ws = await websockets.connect(
                self.MARKET_DATA_URL,
                extra_headers=headers
            )
            logger.info("Connected to Dhan market data WebSocket")

            # Subscribe to previously subscribed instruments
            if self.subscribed_instruments:
                await self._subscribe_instruments(list(self.subscribed_instruments))

            await self._handle_market_messages()
        except Exception as e:
            logger.error(f"Market data WebSocket error: {e}")
            await asyncio.sleep(5)
            if self.running:
                asyncio.create_task(self._connect_market_data())

    async def _connect_order_updates(self):
        """Connect to order updates WebSocket"""
        try:
            headers = {
                "Authorization": f"Bearer {self.access_token}",
                "client-id": self.client_id
            }

            self.order_ws = await websockets.connect(
                self.ORDER_UPDATES_URL,
                extra_headers=headers
            )
            logger.info("Connected to Dhan order updates WebSocket")

            await self._handle_order_messages()
        except Exception as e:
            logger.error(f"Order update WebSocket error: {e}")
            await asyncio.sleep(5)
            if self.running:
                asyncio.create_task(self._connect_order_updates())

    async def _subscribe_instruments(self, instruments: list):
        """Subscribe to instruments"""
        if not self.market_ws:
            return

        subscribe_msg = {
            "action": "subscribe",
            "symbols": instruments
        }
        await self.market_ws.send(json.dumps(subscribe_msg))

    async def _handle_market_messages(self):
        """Handle incoming market data messages"""
        try:
            while self.running and self.market_ws:
                message = await self.market_ws.recv()
                data = json.loads(message)

                # Process market data
                for callback in self.market_data_callbacks:
                    try:
                        callback(data)
                    except Exception as e:
                        logger.error(f"Market data callback error: {e}")
        except websockets.exceptions.ConnectionClosed:
            logger.warning("Market data WebSocket closed")
        except Exception as e:
            logger.error(f"Market data handler error: {e}")

    async def _handle_order_messages(self):
        """Handle incoming order update messages"""
        try:
            while self.running and self.order_ws:
                message = await self.order_ws.recv()
                data = json.loads(message)

                # Process order updates
                for callback in self.order_update_callbacks:
                    try:
                        callback(data)
                    except Exception as e:
                        logger.error(f"Order update callback error: {e}")
        except websockets.exceptions.ConnectionClosed:
            logger.warning("Order update WebSocket closed")
        except Exception as e:
            logger.error(f"Order update handler error: {e}")

    async def subscribe(self, instruments: list):
        """Subscribe to market data for instruments"""
        for inst in instruments:
            self.subscribed_instruments.add(inst)

        if self.market_ws:
            await self._subscribe_instruments(instruments)

    async def unsubscribe(self, instruments: list):
        """Unsubscribe from market data"""
        if not self.market_ws:
            return

        unsubscribe_msg = {
            "action": "unsubscribe",
            "symbols": instruments
        }
        await self.market_ws.send(json.dumps(unsubscribe_msg))

        for inst in instruments:
            self.subscribed_instruments.discard(inst)

    async def start(self):
        """Start WebSocket connections"""
        self.running = True

        # Start both WebSocket connections
        self._tasks = [
            asyncio.create_task(self._connect_market_data()),
            asyncio.create_task(self._connect_order_updates())
        ]

        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def stop(self):
        """Stop WebSocket connections"""
        self.running = False

        if self.market_ws:
            await self.market_ws.close()
        if self.order_ws:
            await self.order_ws.close()

        for task in self._tasks:
            task.cancel()

        self._tasks.clear()
        logger.info("Dhan WebSocket client stopped")


# Global WebSocket client instance
dhan_ws_client = DhanWebSocketClient()
