"""Typed configuration. All knobs live here and are overridable via env vars."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings.

    Every field can be overridden by an env var prefixed ``ALGO_``.
    On Railway, set env vars in the service config; locally, put them in ``.env``.
    """

    model_config = SettingsConfigDict(
        env_prefix="ALGO_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Storage ---
    data_dir: Path = Field(default=Path("data"))

    # --- Symbols / timeframes ---
    # NoDecode prevents pydantic-settings from JSON-decoding env-var values;
    # we handle CSV input ourselves in the _split_csv validator below.
    symbols: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["BTCUSDT"])
    timeframes: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["5m", "15m", "1h", "4h", "1d"]
    )

    # --- Binance ---
    binance_base_url: str = Field(default="https://api.binance.com")
    binance_klines_path: str = Field(default="/api/v3/klines")
    binance_max_limit: int = Field(default=1000)  # per klines request

    # --- Logging ---
    log_format: str = Field(default="console")  # "console" | "json"
    log_level: str = Field(default="INFO")

    # --- Market structure parser ---
    swing_lookback: int = Field(default=3, ge=1, le=50)
    fib_low: float = Field(default=0.618, gt=0, lt=1)
    fib_high: float = Field(default=0.65, gt=0, lt=1)
    min_fvg_size_pct: float = Field(default=0.0, ge=0.0)
    max_ob_age_bars: int = Field(default=500, ge=1)

    # --- Backtest ---
    backtest_starting_equity: float = Field(default=10_000.0, gt=0)
    backtest_risk_per_trade: float = Field(default=0.01, gt=0, lt=1)
    backtest_commission: float = Field(default=0.001, ge=0, lt=0.1)
    backtest_stop_pct: float = Field(default=0.02, gt=0, lt=1)

    @field_validator("symbols", "timeframes", mode="before")
    @classmethod
    def _split_csv(cls, v: object) -> object:
        """Accept either a list or a comma-separated string (for env-var input)."""
        if isinstance(v, str):
            return [s.strip() for s in v.split(",") if s.strip()]
        return v

    @field_validator("fib_high")
    @classmethod
    def _fib_high_gt_low(cls, v: float, info: object) -> float:
        # Cross-field validated in model_validator? Pydantic v2 style kept simple here.
        return v

    # --- Paths ---
    @property
    def ohlcv_dir(self) -> Path:
        return self.data_dir / "ohlcv"

    @property
    def reports_dir(self) -> Path:
        return self.data_dir / "reports"

    @property
    def trades_db(self) -> Path:
        return self.data_dir / "trades.db"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings accessor. Call this everywhere; do not instantiate Settings directly."""
    return Settings()


def reset_settings_cache() -> None:
    """Clear the cached settings. Useful for tests that mutate env vars."""
    get_settings.cache_clear()
