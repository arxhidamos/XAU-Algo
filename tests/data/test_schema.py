"""Schema + normalization tests."""
from __future__ import annotations

import pandas as pd
import pytest

from algo.data.schema import (
    OHLCV_COLUMNS,
    TIMEFRAME_MS,
    normalize_klines,
    timeframe_ms,
    validate_ohlcv,
)


def _raw_klines() -> list[list[object]]:
    # Minimal Binance klines rows: [open_time_ms, o, h, l, c, vol, close_time_ms, ...]
    return [
        [1_704_067_200_000, "40000.0", "40100.0", "39900.0", "40050.0", "1.5", 1_704_067_499_999, "0", 0, "0", "0", "0"],
        [1_704_067_500_000, "40050.0", "40200.0", "40000.0", "40100.0", "2.0", 1_704_067_799_999, "0", 0, "0", "0", "0"],
    ]


def test_normalize_klines_produces_canonical_columns() -> None:
    df = normalize_klines(_raw_klines())
    assert list(df.columns) == list(OHLCV_COLUMNS)
    assert isinstance(df["ts_open"].dtype, pd.DatetimeTZDtype)
    assert df["open"].dtype == "float64"
    assert len(df) == 2


def test_normalize_klines_empty_input() -> None:
    df = normalize_klines([])
    assert list(df.columns) == list(OHLCV_COLUMNS)
    assert df.empty


def test_timeframe_ms_known_and_unknown() -> None:
    assert timeframe_ms("15m") == 15 * 60_000
    assert timeframe_ms("1d") == 24 * 60 * 60_000
    with pytest.raises(ValueError):
        timeframe_ms("7m")  # not in our supported set


def test_all_timeframe_strings_monotonically_increasing() -> None:
    vals = list(TIMEFRAME_MS.values())
    assert vals == sorted(vals)


def test_validate_ohlcv_rejects_missing_columns() -> None:
    with pytest.raises(ValueError):
        validate_ohlcv(pd.DataFrame({"close": [1.0]}))


def test_validate_ohlcv_deduplicates_and_sorts() -> None:
    df = normalize_klines(_raw_klines())
    dup = pd.concat([df, df.iloc[[0]]], ignore_index=True)
    # Unsort to force a sort.
    dup = dup.sort_values("ts_open", ascending=False).reset_index(drop=True)
    cleaned = validate_ohlcv(dup)
    assert cleaned["ts_open"].is_monotonic_increasing
    assert not cleaned.duplicated("ts_open").any()
