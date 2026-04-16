"""Shared fixtures + synthetic bar generators used across the suite."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from algo.config import reset_settings_cache
from algo.data.schema import validate_ohlcv


@pytest.fixture(autouse=True)
def _clean_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    """Give every test an isolated data dir and fresh settings cache."""
    monkeypatch.setenv("ALGO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ALGO_SYMBOLS", "BTCUSDT")
    monkeypatch.setenv("ALGO_TIMEFRAMES", "15m")
    monkeypatch.setenv("ALGO_LOG_LEVEL", "WARNING")
    reset_settings_cache()
    yield
    reset_settings_cache()


def make_bars(
    prices: list[tuple[float, float, float, float]] | list[float],
    start: str = "2024-01-01T00:00:00Z",
    timeframe_minutes: int = 15,
    volume: float = 1.0,
) -> pd.DataFrame:
    """Build a canonical OHLCV dataframe from:
        - a list of (open, high, low, close) tuples, OR
        - a list of close prices (OHLC all set to the close).
    """
    ts_open = pd.date_range(start=start, periods=len(prices), freq=f"{timeframe_minutes}min", tz="UTC")
    ts_close = ts_open + pd.Timedelta(minutes=timeframe_minutes) - pd.Timedelta(milliseconds=1)
    rows: list[dict[str, object]] = []
    for ts_o, ts_c, p in zip(ts_open, ts_close, prices, strict=True):
        if isinstance(p, tuple):
            o, hi, lo, c = p
        else:
            o = hi = lo = c = float(p)
        rows.append(
            {
                "ts_open": ts_o,
                "open": float(o),
                "high": float(hi),
                "low": float(lo),
                "close": float(c),
                "volume": float(volume),
                "ts_close": ts_c,
            }
        )
    df = pd.DataFrame.from_records(rows)
    return validate_ohlcv(df)


@pytest.fixture()
def rng() -> np.random.Generator:
    return np.random.default_rng(seed=42)


@pytest.fixture()
def uptrend_bars() -> pd.DataFrame:
    """A clean zig-zag uptrend — higher highs, higher lows."""
    # OHLC tuples sculpted to produce clear swings at lookback=3.
    # Valleys at indexes 4, 12 ; peaks at 8, 16 ; prices rise overall.
    ohlc = [
        # index 0..3 : opening drift
        (100, 101, 99, 100),
        (100, 101.5, 99.5, 101),
        (101, 102, 100.5, 101.5),
        (101.5, 102.5, 101, 102),
        # index 4 : swing low at 95 (below neighbors)
        (102, 102.5, 95, 96),
        (96, 97, 95.5, 96.5),
        (96.5, 98, 96, 97.5),
        (97.5, 99, 97, 98.5),
        # index 8 : swing high at 110 (above neighbors)
        (98.5, 110, 98, 109),
        (109, 109.5, 108, 108.5),
        (108.5, 109, 106, 107),
        (107, 107.5, 105, 106),
        # index 12 : swing low at 100 (below neighbors)
        (106, 106.5, 100, 101),
        (101, 102, 100.5, 101.5),
        (101.5, 103, 101, 102.5),
        (102.5, 104, 102, 103.5),
        # index 16 : swing high at 115 (higher than previous peak)
        (103.5, 115, 103, 114),
        (114, 114.5, 113, 113.5),
        (113.5, 114, 112, 112.5),
        (112.5, 113, 111, 111.5),
    ]
    return make_bars(ohlc)


@pytest.fixture()
def downtrend_bars() -> pd.DataFrame:
    """A clean zig-zag downtrend — lower highs, lower lows."""
    ohlc = [
        (100, 101, 99, 100),
        (100, 100.5, 98.5, 99),
        (99, 99.5, 97.5, 98),
        (98, 98.5, 96.5, 97),
        # index 4 : swing high at 105
        (97, 105, 96.5, 98),
        (98, 98.5, 96, 96.5),
        (96.5, 97, 94, 94.5),
        (94.5, 95, 92, 92.5),
        # index 8 : swing low at 85
        (92.5, 93, 85, 87),
        (87, 89, 86, 88),
        (88, 90, 87, 89),
        (89, 91, 88, 90),
        # index 12 : swing high at 93 (lower than prev peak)
        (90, 93, 89.5, 91),
        (91, 91.5, 90, 90.5),
        (90.5, 91, 88, 88.5),
        (88.5, 89, 86, 86.5),
        # index 16 : swing low at 80 (lower low)
        (86.5, 87, 80, 82),
        (82, 83, 81, 82.5),
        (82.5, 83, 81.5, 82),
        (82, 82.5, 81, 81.5),
    ]
    return make_bars(ohlc)


@pytest.fixture()
def flat_bars() -> pd.DataFrame:
    """20 identical bars — no swings should be detected."""
    return make_bars([100.0] * 20)


@pytest.fixture()
def random_walk_bars(rng: np.random.Generator) -> pd.DataFrame:
    """Longer random walk for smoke tests of the full parser."""
    n = 400
    steps = rng.standard_normal(n).cumsum()
    closes = 100 + steps
    ohlc = []
    for i in range(n):
        c = float(closes[i])
        o = c - float(rng.standard_normal() * 0.2)
        h = max(o, c) + abs(float(rng.standard_normal())) * 0.3
        lo = min(o, c) - abs(float(rng.standard_normal())) * 0.3
        ohlc.append((o, h, lo, c))
    return make_bars(ohlc)
