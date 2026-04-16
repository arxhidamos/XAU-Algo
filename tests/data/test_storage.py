"""Parquet storage tests: round-trip, dedup, gap detection."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from algo.data.storage import ParquetStorage
from tests.conftest import make_bars


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    storage = ParquetStorage(tmp_path / "ohlcv")
    bars = make_bars([100.0, 101.0, 102.0, 103.0], timeframe_minutes=15)
    n = storage.save("BTCUSDT", "15m", bars)
    assert n == len(bars)
    loaded = storage.load("BTCUSDT", "15m")
    assert len(loaded) == len(bars)
    assert loaded["close"].tolist() == [100.0, 101.0, 102.0, 103.0]


def test_save_is_idempotent(tmp_path: Path) -> None:
    storage = ParquetStorage(tmp_path / "ohlcv")
    bars = make_bars([100.0, 101.0, 102.0])
    first = storage.save("BTCUSDT", "15m", bars)
    second = storage.save("BTCUSDT", "15m", bars)
    assert first == len(bars)
    assert second == 0
    assert len(storage.load("BTCUSDT", "15m")) == len(bars)


def test_save_merges_overlapping_ranges(tmp_path: Path) -> None:
    storage = ParquetStorage(tmp_path / "ohlcv")
    b1 = make_bars([100.0, 101.0, 102.0], start="2024-01-01T00:00:00Z")
    b2 = make_bars([102.0, 103.0, 104.0], start="2024-01-01T00:30:00Z")  # overlaps last of b1
    storage.save("BTCUSDT", "15m", b1)
    new = storage.save("BTCUSDT", "15m", b2)
    combined = storage.load("BTCUSDT", "15m")
    assert len(combined) == 5  # 3 + 3 - 1 overlap
    assert new == 2


def test_latest_ts_ms_returns_none_when_empty(tmp_path: Path) -> None:
    storage = ParquetStorage(tmp_path / "ohlcv")
    assert storage.latest_ts_ms("BTCUSDT", "15m") is None


def test_latest_ts_ms_matches_last_bar(tmp_path: Path) -> None:
    storage = ParquetStorage(tmp_path / "ohlcv")
    bars = make_bars([100.0, 101.0, 102.0], start="2024-06-01T00:00:00Z")
    storage.save("BTCUSDT", "15m", bars)
    last_ts = bars["ts_open"].iloc[-1]
    assert storage.latest_ts_ms("BTCUSDT", "15m") == int(last_ts.timestamp() * 1000)


def test_detect_gaps_returns_empty_when_contiguous(tmp_path: Path) -> None:
    storage = ParquetStorage(tmp_path / "ohlcv")
    bars = make_bars([100.0] * 10)
    storage.save("BTCUSDT", "15m", bars)
    assert storage.detect_gaps("BTCUSDT", "15m") == []


def test_detect_gaps_finds_missing_window(tmp_path: Path) -> None:
    storage = ParquetStorage(tmp_path / "ohlcv")
    # Drop middle bars to simulate a gap.
    b1 = make_bars([100.0, 101.0, 102.0], start="2024-01-01T00:00:00Z")
    b2 = make_bars([103.0, 104.0, 105.0], start="2024-01-01T02:00:00Z")  # 2h later
    storage.save("BTCUSDT", "15m", b1)
    storage.save("BTCUSDT", "15m", b2)
    gaps = storage.detect_gaps("BTCUSDT", "15m")
    assert len(gaps) == 1
    gap_start_ms, gap_end_ms = gaps[0]
    assert gap_end_ms > gap_start_ms
