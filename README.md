# Trading Bot with Dhan API

An automated trading system with live dashboard for the Indian stock market using Dhan API.

## Features

- **Automated Trading**: Multiple strategies (MA Crossover, EMA) with configurable parameters
- **Live Dashboard**: Real-time WebSocket updates for trades, positions, and signals
- **Risk Management**: Position sizing, max positions limit, stop-loss management
- **Trade History**: SQLite database for tracking all trades and performance
- **Dhan Integration**: Full integration with Dhan API for order placement and market data

## Architecture

```
trading-bot/
├── backend/
│   ├── api/
│   │   ├── dhan_client.py       # Dhan REST API client
│   │   ├── websocket_client.py  # Dhan WebSocket for live data
│   │   └── routes.py            # FastAPI endpoints
│   ├── core/
│   │   ├── config.py            # Configuration settings
│   │   └── trading_engine.py    # Trade execution engine
│   ├── database/
│   │   └── models.py            # SQLAlchemy models
│   ├── strategies/
│   │   ├── base.py              # Base strategy class
│   │   ├── moving_average.py    # MA Crossover & EMA strategies
│   │   └── manager.py           # Strategy manager
│   ├── websocket/
│   │   └── server.py            # Dashboard WebSocket server
│   ├── static/
│   │   └── index.html           # Dashboard UI
│   ├── main.py                  # FastAPI application entry
│   └── requirements.txt         # Python dependencies
└── README.md
```

## Setup

### 1. Install Dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 2. Configure API Credentials

Create a `.env` file in the `backend` directory:

```bash
cp .env.example .env
```

Edit `.env` with your Dhan credentials:

```env
DHAN_CLIENT_ID=your_client_id_here
DHAN_ACCESS_TOKEN=your_access_token_here
```

Get your credentials from: https://dhan.co

### 3. Run the Application

```bash
cd backend
python main.py
```

Or with uvicorn:

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 4. Access the Dashboard

Open your browser: http://localhost:8000

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/engine/status` | GET | Get trading engine status |
| `/api/engine/start` | POST | Start trading engine |
| `/api/engine/stop` | POST | Stop trading engine |
| `/api/positions` | GET | Get open positions |
| `/api/trades` | GET | Get recent trades |
| `/api/trades/today` | GET | Get today's trades with P&L |
| `/api/strategies` | GET | Get all strategies |
| `/api/market/funds` | GET | Get account funds |
| `/api/market/quote/{security_id}` | GET | Get LTP for symbol |
| `/api/performance/summary` | GET | Get performance metrics |

## Strategies

### Moving Average Crossover
- **Buy Signal**: Short MA crosses above Long MA
- **Sell Signal**: Short MA crosses below Long MA
- Default: 9-day and 21-day moving averages

### EMA Strategy
- **Buy Signal**: Price crosses above EMA
- **Sell Signal**: Price crosses below EMA
- Default: 20-period EMA

## Adding Custom Strategies

1. Create a new file in `strategies/`
2. Inherit from `BaseStrategy`
3. Implement the `analyze()` method
4. Register in `main.py`

```python
from strategies.base import BaseStrategy, TradeSignal, SignalType

class MyStrategy(BaseStrategy):
    def analyze(self, market_data, historical_data=None):
        # Your logic here
        if condition_met:
            return TradeSignal(
                signal_type=SignalType.BUY,
                symbol=market_data.symbol,
                security_id=market_data.security_id,
                price=market_data.price,
                quantity=1
            )
        return None
```

## WebSocket Events

The dashboard receives real-time updates via WebSocket:

- `INITIAL_STATE`: Initial connection state
- `ENGINE_STATUS`: Engine start/stop events
- `POSITIONS_UPDATE`: Position changes
- `TRADE_EVENT`: Order placement and fills
- `SIGNAL`: Strategy-generated signals
- `MARKET_DATA`: Live market data (optional)

## Risk Management

Configure in `.env`:

- `MAX_POSITIONS`: Maximum concurrent positions (default: 5)
- `RISK_PER_TRADE`: Risk per trade as percentage
- `DEFAULT_QUANTITY`: Default order quantity

## Security Notes

- Never commit `.env` file with credentials
- Use Dhan's sandbox environment for testing
- Enable 2FA on your Dhan account
- Review all strategies before live trading

## Disclaimer

This software is for educational purposes. Automated trading involves significant financial risk. Always test thoroughly in paper trading mode before using real funds.

## License

MIT
