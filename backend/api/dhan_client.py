import httpx
import json
import asyncio
from typing import Optional, Dict, Any, List
from datetime import datetime
from core import settings


class DhanClient:
    """Dhan API Client for trading operations"""

    BASE_URL = "https://api.dhan.co"
    BASE_URL_2 = "https://api.dhan.co/v2"

    def __init__(self):
        self.client_id = settings.DHAN_CLIENT_ID
        self.access_token = settings.DHAN_ACCESS_TOKEN
        self.headers = {
            "Content-Type": "application/json",
            "access-token": self.access_token,
            "client-id": self.client_id
        }
        self._http_client: Optional[httpx.AsyncClient] = None

    @property
    async def http_client(self) -> httpx.AsyncClient:
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(headers=self.headers, timeout=30.0)
        return self._http_client

    async def close(self):
        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None

    # ===== Account & Funds =====
    async def get_funds(self) -> Dict[str, Any]:
        """Get available funds and limits"""
        client = await self.http_client
        response = await client.get(f"{self.BASE_URL}/v2/fundlimit")
        response.raise_for_status()
        return response.json()

    async def get_holdings(self) -> List[Dict[str, Any]]:
        """Get current holdings"""
        client = await self.http_client
        response = await client.get(f"{self.BASE_URL}/v2/holdings")
        response.raise_for_status()
        return response.json().get("data", [])

    async def get_positions(self) -> List[Dict[str, Any]]:
        """Get current positions"""
        client = await self.http_client
        response = await client.get(f"{self.BASE_URL}/v2/positions")
        response.raise_for_status()
        return response.json().get("data", [])

    # ===== Orders =====
    async def place_order(self, order_data: Dict[str, Any]) -> Dict[str, Any]:
        """Place a new order"""
        client = await self.http_client

        payload = {
            "dhanClientId": self.client_id,
            "correlationId": order_data.get("correlation_id", ""),
            "transactionType": order_data["transaction_type"],  # BUY or SELL
            "exchangeSegment": order_data.get("exchange_segment", "NSE_EQ"),
            "productType": order_data.get("product_type", "CNC"),  # CNC, MIS, NRML
            "orderType": order_data["order_type"],  # MARKET, LIMIT, SL, SL-M
            "validity": order_data.get("validity", "DAY"),
            "securityId": order_data["security_id"],
            "quantity": order_data["quantity"],
            "disclosedQuantity": order_data.get("disclosed_quantity", 0),
            "price": order_data.get("price", 0),
            "triggerPrice": order_data.get("trigger_price", 0),
            "afterMarket": order_data.get("after_market", False),
            "boProfitValue": order_data.get("bo_profit_value", 0),
            "boStopLossValue": order_data.get("bo_stop_loss_value", 0),
        }

        response = await client.post(
            f"{self.BASE_URL}/v2/orders",
            json=payload
        )
        response.raise_for_status()
        return response.json()

    async def modify_order(self, order_id: str, order_data: Dict[str, Any]) -> Dict[str, Any]:
        """Modify an existing order"""
        client = await self.http_client

        payload = {
            "dhanClientId": self.client_id,
            "orderId": order_id,
            "orderType": order_data["order_type"],
            "legName": order_data.get("leg_name", "ENTRY_LEG"),
            "quantity": order_data["quantity"],
            "disclosedQuantity": order_data.get("disclosed_quantity", 0),
            "price": order_data.get("price", 0),
            "triggerPrice": order_data.get("trigger_price", 0),
            "validity": order_data.get("validity", "DAY"),
        }

        response = await client.put(
            f"{self.BASE_URL}/v2/orders/{order_id}",
            json=payload
        )
        response.raise_for_status()
        return response.json()

    async def cancel_order(self, order_id: str) -> Dict[str, Any]:
        """Cancel an order"""
        client = await self.http_client
        response = await client.delete(f"{self.BASE_URL}/v2/orders/{order_id}")
        response.raise_for_status()
        return response.json()

    async def get_order_status(self, order_id: str) -> Dict[str, Any]:
        """Get order status by ID"""
        client = await self.http_client
        response = await client.get(f"{self.BASE_URL}/v2/orders/{order_id}")
        response.raise_for_status()
        return response.json()

    async def get_order_list(self, from_date: Optional[str] = None,
                             to_date: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get list of orders"""
        client = await self.http_client

        params = {}
        if from_date:
            params["fromDate"] = from_date
        if to_date:
            params["toDate"] = to_date

        response = await client.get(f"{self.BASE_URL}/v2/orders", params=params)
        response.raise_for_status()
        return response.json().get("data", [])

    async def get_trades(self, from_date: Optional[str] = None,
                         to_date: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get executed trades"""
        client = await self.http_client

        params = {}
        if from_date:
            params["fromDate"] = from_date
        if to_date:
            params["toDate"] = to_date

        response = await client.get(f"{self.BASE_URL}/v2/trades", params=params)
        response.raise_for_status()
        return response.json().get("data", [])

    # ===== Intraday Candle Data =====
    async def get_intraday_candles(self, security_id: str, exchange_segment: str = "NSE_EQ",
                                    instrument: str = "EQUITY", interval: str = "1",
                                    from_date: Optional[str] = None,
                                    to_date: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get intraday candle data"""
        client = await self.http_client

        params = {
            "securityId": security_id,
            "exchangeSegment": exchange_segment,
            "instrument": instrument,
        }

        if from_date:
            params["fromDate"] = from_date
        if to_date:
            params["toDate"] = to_date

        response = await client.get(
            f"{self.BASE_URL_2}/charts/intraday/{interval}",
            params=params
        )
        response.raise_for_status()
        return response.json().get("data", [])

    # ===== Historical Data =====
    async def get_historical_data(self, security_id: str, exchange_segment: str = "NSE_EQ",
                                   instrument: str = "EQUITY", interval: str = "DAY",
                                   from_date: Optional[str] = None,
                                   to_date: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get historical candle data"""
        client = await self.http_client

        params = {
            "securityId": security_id,
            "exchangeSegment": exchange_segment,
            "instrument": instrument,
        }

        if from_date:
            params["fromDate"] = from_date
        if to_date:
            params["toDate"] = to_date

        response = await client.get(
            f"{self.BASE_URL_2}/charts/historical/{interval}",
            params=params
        )
        response.raise_for_status()
        return response.json().get("data", [])

    # ===== Market Data =====
    async def get_quote(self, security_id: str, exchange_segment: str = "NSE_EQ") -> Dict[str, Any]:
        """Get LTP and market depth for a symbol"""
        client = await self.http_client

        params = {
            "securityId": security_id,
            "exchangeSegment": exchange_segment,
        }

        response = await client.get(f"{self.BASE_URL_2}/market/v1/quote", params=params)
        response.raise_for_status()
        return response.json()

    async def get_ticker_data(self, symbols: List[str]) -> List[Dict[str, Any]]:
        """Get ticker data for multiple symbols"""
        client = await self.http_client

        response = await client.post(
            f"{self.BASE_URL_2}/market/v1/tickers",
            json={"symbols": symbols}
        )
        response.raise_for_status()
        return response.json().get("data", [])


# Global client instance
dhan_client = DhanClient()
