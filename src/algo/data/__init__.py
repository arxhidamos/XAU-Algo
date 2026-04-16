"""Data layer — fetch, store, and load OHLCV bars.

Public surface:
    - OHLCV_COLUMNS, TIMEFRAME_MS
    - BinanceClient
    - ParquetStorage
    - run_pipeline
"""
from __future__ import annotations

from algo.data.binance import BinanceClient
from algo.data.pipeline import run_pipeline
from algo.data.schema import OHLCV_COLUMNS, TIMEFRAME_MS, normalize_klines
from algo.data.storage import ParquetStorage

__all__ = [
    "BinanceClient",
    "OHLCV_COLUMNS",
    "ParquetStorage",
    "TIMEFRAME_MS",
    "normalize_klines",
    "run_pipeline",
]
