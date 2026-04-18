from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    DHAN_CLIENT_ID: str
    DHAN_ACCESS_TOKEN: str
    DATABASE_URL: str = "sqlite:///./trading_bot.db"
    DEBUG: bool = True
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    SECRET_KEY: str = "change-this-secret-key"

    # Trading Settings
    DEFAULT_QUANTITY: int = 1
    MAX_POSITIONS: int = 5
    RISK_PER_TRADE: float = 0.02

    class Config:
        env_file = ".env"


settings = Settings()
