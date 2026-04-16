"""Binance public-API client for historical klines (no auth required)."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, cast

import httpx
import pandas as pd
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from algo.config import get_settings
from algo.data.schema import normalize_klines, timeframe_ms
from algo.logging_setup import get_logger

log = get_logger(__name__)


class BinanceAPIError(RuntimeError):
    """Raised on unexpected HTTP errors from the Binance public API."""


_RETRYABLE = (httpx.TransportError, httpx.HTTPStatusError)


@dataclass(frozen=True)
class KlineRequest:
    symbol: str
    timeframe: str
    start_ms: int
    end_ms: int
    limit: int


class BinanceClient:
    """Thin wrapper over the public Binance REST klines endpoint.

    Handles pagination, rate-limit-aware pacing, and retries. Designed to be
    instantiated inside a ``with`` block or used as a plain context-free object;
    the underlying ``httpx.Client`` is created per-instance and closed on ``close``.
    """

    def __init__(
        self,
        base_url: str | None = None,
        klines_path: str | None = None,
        timeout: float = 30.0,
        max_limit: int | None = None,
    ) -> None:
        s = get_settings()
        self.base_url = (base_url or s.binance_base_url).rstrip("/")
        self.klines_path = klines_path or s.binance_klines_path
        self.max_limit = max_limit or s.binance_max_limit
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            headers={"User-Agent": "algo/0.1 (+https://github.com/arxhidamos/xau-algo)"},
        )

    def __enter__(self) -> "BinanceClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    @retry(
        reraise=True,
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1, min=1, max=30),
        retry=retry_if_exception_type(_RETRYABLE),
    )
    def _get_klines_page(
        self, symbol: str, timeframe: str, start_ms: int, end_ms: int, limit: int
    ) -> list[list[Any]]:
        resp = self._client.get(
            self.klines_path,
            params={
                "symbol": symbol,
                "interval": timeframe,
                "startTime": start_ms,
                "endTime": end_ms,
                "limit": limit,
            },
        )
        if resp.status_code == 429:
            retry_after = float(resp.headers.get("Retry-After", "2"))
            log.warning("binance_rate_limited", retry_after=retry_after)
            time.sleep(retry_after)
            resp.raise_for_status()
        if resp.status_code >= 400:
            raise BinanceAPIError(
                f"Binance API error {resp.status_code} for {symbol} {timeframe}: {resp.text[:200]}"
            )
        data = resp.json()
        if not isinstance(data, list):
            raise BinanceAPIError(f"Unexpected payload: {type(data).__name__}")
        return cast(list[list[Any]], data)

    def fetch_klines(
        self,
        symbol: str,
        timeframe: str,
        start_ms: int,
        end_ms: int,
    ) -> pd.DataFrame:
        """Fetch klines for ``symbol`` between ``start_ms`` and ``end_ms`` (inclusive).

        Paginates internally in chunks of ``max_limit`` bars. Returns the canonical
        OHLCV dataframe (possibly empty). Gaps in exchange data are not synthesized.
        """
        if start_ms >= end_ms:
            return normalize_klines([])

        tf_ms = timeframe_ms(timeframe)
        all_rows: list[list[Any]] = []
        cursor = start_ms

        log.info(
            "binance_fetch_start",
            symbol=symbol,
            timeframe=timeframe,
            start_ms=start_ms,
            end_ms=end_ms,
            bars_estimated=(end_ms - start_ms) // tf_ms,
        )

        while cursor < end_ms:
            page = self._get_klines_page(
                symbol=symbol,
                timeframe=timeframe,
                start_ms=cursor,
                end_ms=end_ms,
                limit=self.max_limit,
            )
            if not page:
                break
            all_rows.extend(page)
            last_open_ms = int(page[-1][0])
            next_cursor = last_open_ms + tf_ms
            if next_cursor <= cursor:
                break  # defensive: no forward progress
            cursor = next_cursor
            # Be nice to the public API even though historical endpoints have generous limits.
            time.sleep(0.15)

        df = normalize_klines(all_rows)
        log.info(
            "binance_fetch_done",
            symbol=symbol,
            timeframe=timeframe,
            bars_returned=len(df),
        )
        return df
