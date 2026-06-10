from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./smart_lamp.db"
    SECRET_KEY: str = "your-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    TIMEZONE: str = "Asia/Shanghai"
    
    MIDNIGHT_START: int = 0
    MIDNIGHT_END: int = 5
    LOW_BRIGHTNESS: int = 30
    NORMAL_BRIGHTNESS: int = 100
    LOW_LUX_THRESHOLD: float = 50
    HIGH_LUX_THRESHOLD: float = 500
    FAULT_TIMEOUT_MINUTES: int = 30
    SOLAR_LOW_THRESHOLD: int = 20
    LAMP_LIFESPAN_HOURS: int = 50000
    TRIGGER_BRIGHTNESS_DURATION: int = 300

    class Config:
        env_file = ".env"


settings = Settings()
