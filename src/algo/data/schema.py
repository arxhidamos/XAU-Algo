"""Canonical OHLCV schema. All bars in the system conform to this shape."""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any, Final, cast

import pandas as pd

# Columns every OHLCV dataframe in the system must carry.
OHLCV_COLUMNS: Final[tuple[str, ...]] = (
    "ts_open",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "ts_close",
)

# Numeric dtypes per column. ts_* columns are UTC tz-aware datetimes.
OHLCV_DTYPES: Final[dict[str, str]] = {
    "open": "float64",
    "high": "float64",
    "low": "float64",
    "close": "float64",
    "volume": "float64",
}

# Supported Binance kline interval strings and their millisecond durations.
TIMEFRAME_MS: Final[dict[str, int]] = {
    "1m": 60_000,
    "3m": 3 * 60_000,
    "5m": 5 * 60_000,
    "15m": 15 * 60_000,
    "30m": 30 * 60_000,
    "1h": 60 * 60_000,
    "2h": 2 * 60 * 60_000,
    "4h": 4 * 60 * 60_000,
    "6h": 6 * 60 * 60_000,
    "8h": 8 * 60 * 60_000,
    "12h": 12 * 60 * 60_000,
    "1d": 24 * 60 * 60_000,
    "3d": 3 * 24 * 60 * 60_000,
    "1w": 7 * 24 * 60 * 60_000,
}


def timeframe_ms(timeframe: str) -> int:
    """Return the millisecond duration of a Binance timeframe string."""
    try:
        return TIMEFRAME_MS[timeframe]
    except KeyError as exc:
        raise ValueError(
            f"Unsupported timeframe: {timeframe!r}. "
            f"Supported: {sorted(TIMEFRAME_MS)}"
        ) from exc


def normalize_klines(rows: Iterable[Sequence[Any]]) -> pd.DataFrame:
    """Convert raw Binance kline rows into the canonical OHLCV dataframe.

    Binance klines rows have 12 elements:
        [open_time, open, high, low, close, volume, close_time, ...]
    We keep only the fields we need and coerce types.
    """
    records: list[dict[str, Any]] = []
    for row in rows:
        records.append(
            {
                "ts_open": int(row[0]),
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
                "ts_close": int(row[6]),
            }
        )
    df = pd.DataFrame.from_records(records, columns=list(OHLCV_COLUMNS))
    df["ts_open"] = pd.to_datetime(df["ts_open"], unit="ms", utc=True)
    df["ts_close"] = pd.to_datetime(df["ts_close"], unit="ms", utc=True)
    return validate_ohlcv(df)


def validate_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    """Ensure a dataframe matches the canonical schema. Returns the df unchanged."""
    missing = set(OHLCV_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"OHLCV dataframe missing columns: {sorted(missing)}")
    if not isinstance(df["ts_open"].dtype, pd.DatetimeTZDtype):
        raise TypeError("ts_open must be UTC tz-aware datetime")
    if not isinstance(df["ts_close"].dtype, pd.DatetimeTZDtype):
        raise TypeError("ts_close must be UTC tz-aware datetime")
    for col, dtype in OHLCV_DTYPES.items():
        if str(df[col].dtype) != dtype:
            df[col] = df[col].astype(cast(Any, dtype))
    if not df["ts_open"].is_monotonic_increasing:
        df = df.sort_values("ts_open").reset_index(drop=True)
    if df.duplicated("ts_open").any():
        df = df.drop_duplicates("ts_open", keep="last").reset_index(drop=True)
    return df
