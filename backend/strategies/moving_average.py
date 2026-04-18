from typing import Optional, List
from strategies.base import BaseStrategy, TradeSignal, SignalType, MarketData
import logging

logger = logging.getLogger(__name__)


class MovingAverageCrossover(BaseStrategy):
    """
    Moving Average Crossover Strategy
    Generates BUY signal when short MA crosses above long MA
    Generates SELL signal when short MA crosses below long MA
    """

    def __init__(self, short_period: int = 9, long_period: int = 21, **kwargs):
        parameters = {
            "short_period": short_period,
            "long_period": long_period,
            "stop_loss_percent": kwargs.get("stop_loss_percent", 0.02),
            "target_percent": kwargs.get("target_percent", 0.04),
            **kwargs
        }
        super().__init__("MA_Crossover", parameters)
        self.price_history: dict = {}  # symbol -> list of prices

    def _calculate_ma(self, prices: List[float], period: int) -> float:
        """Calculate simple moving average"""
        if len(prices) < period:
            return sum(prices) / len(prices) if prices else 0
        return sum(prices[-period:]) / period

    def analyze(self, market_data: MarketData, historical_data: List[MarketData] = None) -> Optional[TradeSignal]:
        if not self.is_active:
            return None

        symbol = market_data.symbol

        # Update price history
        if symbol not in self.price_history:
            self.price_history[symbol] = []

        self.price_history[symbol].append(market_data.close)

        # Need enough data for both MAs
        short_period = self.parameters["short_period"]
        long_period = self.parameters["long_period"]

        if len(self.price_history[symbol]) < long_period:
            return None

        # Calculate moving averages
        short_ma = self._calculate_ma(self.price_history[symbol], short_period)
        long_ma = self._calculate_ma(self.price_history[symbol], long_period)

        # Calculate previous MAs to detect crossover
        if len(self.price_history[symbol]) > long_period:
            prev_short_ma = self._calculate_ma(self.price_history[symbol][:-1], short_period)
            prev_long_ma = self._calculate_ma(self.price_history[symbol][:-1], long_period)
        else:
            return None

        price = market_data.price
        stop_loss_percent = self.parameters["stop_loss_percent"]
        target_percent = self.parameters["target_percent"]

        # Check for crossover
        if prev_short_ma <= prev_long_ma and short_ma > long_ma:
            # Golden Cross - Buy Signal
            return TradeSignal(
                signal_type=SignalType.BUY,
                symbol=symbol,
                security_id=market_data.security_id,
                price=price,
                quantity=1,  # Will be determined by position sizing
                stop_loss=price * (1 - stop_loss_percent),
                target=price * (1 + target_percent),
                confidence=abs(short_ma - long_ma) / long_ma,
                reason=f"MA Crossover: {short_period}MA ({short_ma:.2f}) crossed above {long_period}MA ({long_ma:.2f})"
            )
        elif prev_short_ma >= prev_long_ma and short_ma < long_ma:
            # Death Cross - Sell Signal
            return TradeSignal(
                signal_type=SignalType.SELL,
                symbol=symbol,
                security_id=market_data.security_id,
                price=price,
                quantity=1,
                stop_loss=price * (1 + stop_loss_percent),
                target=price * (1 - target_percent),
                confidence=abs(short_ma - long_ma) / long_ma,
                reason=f"MA Crossover: {short_period}MA ({short_ma:.2f}) crossed below {long_period}MA ({long_ma:.2f})"
            )

        return None


class EMAStrategy(BaseStrategy):
    """
    Exponential Moving Average Strategy
    Uses EMA for faster response to price changes
    """

    def __init__(self, ema_period: int = 20, **kwargs):
        parameters = {
            "ema_period": ema_period,
            "stop_loss_percent": kwargs.get("stop_loss_percent", 0.015),
            "target_percent": kwargs.get("target_percent", 0.03),
            **kwargs
        }
        super().__init__("EMA_Strategy", parameters)
        self.price_history: dict = {}
        self.ema_values: dict = {}

    def _calculate_ema(self, prices: List[float], period: int) -> float:
        """Calculate exponential moving average"""
        if len(prices) == 0:
            return 0

        multiplier = 2 / (period + 1)

        if len(prices) <= period:
            return sum(prices) / len(prices)

        # Start with SMA
        ema = sum(prices[:period]) / period

        # Calculate EMA for remaining prices
        for price in prices[period:]:
            ema = (price * multiplier) + (ema * (1 - multiplier))

        return ema

    def analyze(self, market_data: MarketData, historical_data: List[MarketData] = None) -> Optional[TradeSignal]:
        if not self.is_active:
            return None

        symbol = market_data.symbol

        if symbol not in self.price_history:
            self.price_history[symbol] = []

        self.price_history[symbol].append(market_data.close)

        ema_period = self.parameters["ema_period"]

        if len(self.price_history[symbol]) < ema_period + 5:
            return None

        ema = self._calculate_ema(self.price_history[symbol], ema_period)
        prev_ema = self._calculate_ema(self.price_history[symbol][:-1], ema_period)

        price = market_data.price
        prev_price = self.price_history[symbol][-2] if len(self.price_history[symbol]) > 1 else price

        stop_loss_percent = self.parameters["stop_loss_percent"]
        target_percent = self.parameters["target_percent"]

        # Price crosses above EMA - Buy
        if prev_price <= prev_ema and price > ema:
            return TradeSignal(
                signal_type=SignalType.BUY,
                symbol=symbol,
                security_id=market_data.security_id,
                price=price,
                quantity=1,
                stop_loss=price * (1 - stop_loss_percent),
                target=price * (1 + target_percent),
                confidence=abs(price - ema) / ema,
                reason=f"Price crossed above EMA{ema_period}: Price={price:.2f}, EMA={ema:.2f}"
            )

        # Price crosses below EMA - Sell
        elif prev_price >= prev_ema and price < ema:
            return TradeSignal(
                signal_type=SignalType.SELL,
                symbol=symbol,
                security_id=market_data.security_id,
                price=price,
                quantity=1,
                stop_loss=price * (1 + stop_loss_percent),
                target=price * (1 - target_percent),
                confidence=abs(price - ema) / ema,
                reason=f"Price crossed below EMA{ema_period}: Price={price:.2f}, EMA={ema:.2f}"
            )

        return None
