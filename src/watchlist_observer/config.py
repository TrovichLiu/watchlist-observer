from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    comein_mcp_url: str = "https://mcp-server-global.comein.cn/mcp-servers/mcp-server-brm"
    comein_mcp_key: str = ""

    host: str = "127.0.0.1"
    port: int = 8765
    database_path: str = "data/watchlist.db"

    fundamentals_sync_interval: int = 600
    technical_scan_interval: int = 900

    kline_freq: str = "1d"
    kline_limit: int = 180
    ma_short: int = 5
    ma_long: int = 20
    alert_cooldown_days: int = 2

    @property
    def db_path(self) -> Path:
        path = Path(self.database_path)
        if not path.is_absolute():
            path = ROOT / path
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
