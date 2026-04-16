"""Data-pipeline orchestrator: fetch → normalize → persist, idempotently."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from algo.config import get_settings
from algo.data.binance import BinanceClient
from algo.data.schema import timeframe_ms
from algo.data.storage import ParquetStorage, now_ms
from algo.logging_setup import get_logger

log = get_logger(__name__)


@dataclass(frozen=True)
class PipelineResult:
    symbol: str
    timeframe: str
    new_bars: int
    total_bars: int
    start_ms: int
    end_ms: int


def run_pipeline(
    symbol: str,
    timeframe: str,
    years: float | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    client: BinanceClient | None = None,
    storage: ParquetStorage | None = None,
) -> PipelineResult:
    """Pull bars for (symbol, timeframe) and merge them into local storage.

    Idempotency:
        - If storage already contains bars, fetch resumes from the last stored
          bar + one timeframe interval.
        - If ``start`` is provided and precedes the earliest stored bar, the
          missing prefix is backfilled.
    """
    settings = get_settings()
    storage = storage or ParquetStorage(settings.ohlcv_dir)

    tf_ms = timeframe_ms(timeframe)
    end_dt = end or datetime.now(tz=UTC)
    end_ms = int(end_dt.timestamp() * 1000)

    if start is not None:
        requested_start_ms = int(start.timestamp() * 1000)
    elif years is not None:
        requested_start_ms = int((end_dt - timedelta(days=365.25 * years)).timestamp() * 1000)
    else:
        raise ValueError("Provide either `years` or an explicit `start` datetime.")

    latest_stored_ms = storage.latest_ts_ms(symbol, timeframe)
    if latest_stored_ms is not None:
        fetch_start_ms = max(latest_stored_ms + tf_ms, requested_start_ms)
    else:
        fetch_start_ms = requested_start_ms

    if fetch_start_ms >= end_ms:
        log.info(
            "pipeline_up_to_date",
            symbol=symbol,
            timeframe=timeframe,
            latest_stored_ms=latest_stored_ms,
        )
        df_existing = storage.load(symbol, timeframe)
        return PipelineResult(
            symbol=symbol,
            timeframe=timeframe,
            new_bars=0,
            total_bars=len(df_existing),
            start_ms=requested_start_ms,
            end_ms=end_ms,
        )

    owns_client = client is None
    client = client or BinanceClient()
    try:
        bars = client.fetch_klines(
            symbol=symbol,
            timeframe=timeframe,
            start_ms=fetch_start_ms,
            end_ms=end_ms,
        )
    finally:
        if owns_client:
            client.close()

    new_bars = storage.save(symbol, timeframe, bars)
    total = len(storage.load(symbol, timeframe))
    log.info(
        "pipeline_done",
        symbol=symbol,
        timeframe=timeframe,
        new_bars=new_bars,
        total_bars=total,
    )
    return PipelineResult(
        symbol=symbol,
        timeframe=timeframe,
        new_bars=new_bars,
        total_bars=total,
        start_ms=fetch_start_ms,
        end_ms=end_ms,
    )


def run_pipeline_all(
    symbols: list[str] | None = None,
    timeframes: list[str] | None = None,
    years: float = 3.0,
) -> list[PipelineResult]:
    """Run the pipeline for the cross-product of symbols × timeframes."""
    settings = get_settings()
    symbols = symbols or settings.symbols
    timeframes = timeframes or settings.timeframes

    results: list[PipelineResult] = []
    with BinanceClient() as client:
        for symbol in symbols:
            for tf in timeframes:
                results.append(
                    run_pipeline(
                        symbol=symbol,
                        timeframe=tf,
                        years=years,
                        client=client,
                    )
                )
    return results


__all__ = ["PipelineResult", "run_pipeline", "run_pipeline_all", "now_ms"]
