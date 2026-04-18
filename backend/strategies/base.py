from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class SignalType(Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass
class TradeSignal:
    signal_type: SignalType
    symbol: str
    security_id: str
    price: float
    quantity: int
    stop_loss: Optional[float] = None
    target: Optional[float] = None
    confidence: float = 0.0
    reason: str = ""
    timestamp: datetime = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()


@dataclass
class MarketData:
    symbol: str
    security_id: str
    price: float
    open: float
    high: float
    low: float
    close: float
    volume: int
    timestamp: datetime
    exchange: str = "NSE"


class BaseStrategy(ABC):
    """Base class for all trading strategies"""

    def __init__(self, name: str, parameters: Dict[str, Any] = None):
        self.name = name
        self.parameters = parameters or {}
        self.is_active = False
        self.watchlist: List[str] = []

    @abstractmethod
    def analyze(self, market_data: MarketData, historical_data: List[MarketData] = None) -> Optional[TradeSignal]:
        """
        Analyze market data and return a trade signal if conditions are met.

        Args:
            market_data: Current market data
            historical_data: Optional historical data for calculations

        Returns:
            TradeSignal if conditions are met, None otherwise
        """
        pass

    def activate(self):
        """Activate the strategy"""
        self.is_active = True

    def deactivate(self):
        """Deactivate the strategy"""
        self.is_active = False

    def update_parameters(self, parameters: Dict[str, Any]):
        """Update strategy parameters"""
        self.parameters.update(parameters)

    def add_to_watchlist(self, symbols: List[str]):
        """Add symbols to watchlist"""
        self.watchlist.extend(symbols)

    def remove_from_watchlist(self, symbols: List[str]):
        """Remove symbols from watchlist"""
        self.watchlist = [s for s in self.watchlist if s not in symbols]

    def get_status(self) -> Dict[str, Any]:
        """Get current strategy status"""
        return {
            "name": self.name,
            "is_active": self.is_active,
            "parameters": self.parameters,
            "watchlist_count": len(self.watchlist)
        }
