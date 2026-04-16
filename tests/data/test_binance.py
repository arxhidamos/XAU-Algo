"""Binance client tests — HTTP mocked via respx."""
from __future__ import annotations

import httpx
import pytest
import respx

from algo.data.binance import BinanceAPIError, BinanceClient


def _kline(open_ms: int, close_ms: int, o: float, h: float, lo: float, c: float, v: float) -> list[object]:
    return [open_ms, str(o), str(h), str(lo), str(c), str(v), close_ms, "0", 0, "0", "0", "0"]


@respx.mock
def test_fetch_klines_paginates() -> None:
    # Return one page, then an empty page to terminate.
    respx.get("https://api.binance.com/api/v3/klines").mock(
        side_effect=[
            httpx.Response(200, json=[_kline(0, 899_999, 1, 2, 0.5, 1.5, 10.0)]),
            httpx.Response(200, json=[]),
        ]
    )
    with BinanceClient() as client:
        df = client.fetch_klines("BTCUSDT", "15m", start_ms=0, end_ms=2_000_000)
    assert len(df) == 1
    assert df["open"].iloc[0] == 1.0


@respx.mock
def test_fetch_klines_raises_on_http_error() -> None:
    respx.get("https://api.binance.com/api/v3/klines").mock(
        return_value=httpx.Response(500, text="server boom")
    )
    with BinanceClient() as client, pytest.raises(BinanceAPIError):
        client.fetch_klines("BTCUSDT", "15m", start_ms=0, end_ms=1_000)


def test_fetch_klines_empty_on_inverted_range() -> None:
    # Zero-width window shouldn't call the API.
    with BinanceClient() as client:
        df = client.fetch_klines("BTCUSDT", "15m", start_ms=1000, end_ms=1000)
    assert df.empty
