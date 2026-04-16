"""Parquet-based OHLCV storage. Partitioned by symbol/timeframe, one file per year."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from algo.data.schema import OHLCV_DTYPES, timeframe_ms, validate_ohlcv
from algo.logging_setup import get_logger


def _empty_ohlcv() -> pd.DataFrame:
    """Produce a canonical, schema-valid empty OHLCV dataframe."""
    df = pd.DataFrame(
        {
            "ts_open": pd.Series(dtype="datetime64[ns, UTC]"),
            "open": pd.Series(dtype="float64"),
            "high": pd.Series(dtype="float64"),
            "low": pd.Series(dtype="float64"),
            "close": pd.Series(dtype="float64"),
            "volume": pd.Series(dtype="float64"),
            "ts_close": pd.Series(dtype="datetime64[ns, UTC]"),
        }
    )
    # Type assertion: satisfy validate_ohlcv by going through it once.
    _ = OHLCV_DTYPES
    return validate_ohlcv(df)

log = get_logger(__name__)


class ParquetStorage:
    """Directory-backed Parquet store for OHLCV bars.

    Layout::

        <root>/
          symbol=BTCUSDT/
            timeframe=15m/
              2022.parquet
              2023.parquet
              2024.parquet
    """

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    # --- path helpers ---
    def _part_dir(self, symbol: str, timeframe: str) -> Path:
        return self.root / f"symbol={symbol}" / f"timeframe={timeframe}"

    def _year_file(self, symbol: str, timeframe: str, year: int) -> Path:
        return self._part_dir(symbol, timeframe) / f"{year}.parquet"

    def list_year_files(self, symbol: str, timeframe: str) -> list[Path]:
        d = self._part_dir(symbol, timeframe)
        if not d.exists():
            return []
        return sorted(d.glob("*.parquet"))

    # --- reads ---
    def load(
        self,
        symbol: str,
        timeframe: str,
        start: pd.Timestamp | None = None,
        end: pd.Timestamp | None = None,
    ) -> pd.DataFrame:
        """Load all bars for the given symbol/timeframe, optionally filtered to a window."""
        files = self.list_year_files(symbol, timeframe)
        if not files:
            return _empty_ohlcv()
        frames = [pd.read_parquet(f) for f in files]
        df = pd.concat(frames, ignore_index=True)
        df = validate_ohlcv(df)
        if start is not None:
            df = df[df["ts_open"] >= start]
        if end is not None:
            df = df[df["ts_open"] <= end]
        return df.reset_index(drop=True)

    def latest_ts_ms(self, symbol: str, timeframe: str) -> int | None:
        """Return the most recent bar open-time in milliseconds, or None if no data stored."""
        files = self.list_year_files(symbol, timeframe)
        if not files:
            return None
        # Fast path: read last file only, take max of ts_open.
        df = pd.read_parquet(files[-1], columns=["ts_open"])
        if df.empty:
            return None
        ts_max = pd.Timestamp(df["ts_open"].max())
        return int(ts_max.timestamp() * 1000)

    # --- writes ---
    def save(self, symbol: str, timeframe: str, df: pd.DataFrame) -> int:
        """Merge ``df`` into storage. Deduplicates on ``ts_open`` keeping the latest.

        Returns the number of newly written bars (after dedup against existing storage).
        """
        if df.empty:
            return 0
        df = validate_ohlcv(df)
        existing = self.load(symbol, timeframe)
        combined = pd.concat([existing, df], ignore_index=True)
        combined = combined.drop_duplicates("ts_open", keep="last")
        combined = combined.sort_values("ts_open").reset_index(drop=True)

        new_rows = len(combined) - len(existing)

        part_dir = self._part_dir(symbol, timeframe)
        part_dir.mkdir(parents=True, exist_ok=True)

        # Group by year of ts_open and rewrite whole-year files. Year files are
        # small and atomic-rewrite keeps the format simple and dedup-safe.
        combined["_year"] = combined["ts_open"].dt.year
        for year_val, group in combined.groupby("_year", sort=True):
            out = self._year_file(symbol, timeframe, int(cast(Any, year_val)))
            table = pa.Table.from_pandas(
                group.drop(columns="_year"),
                preserve_index=False,
            )
            pq.write_table(table, out, compression="snappy")
        log.info(
            "storage_saved",
            symbol=symbol,
            timeframe=timeframe,
            new_bars=new_rows,
            total_bars=len(combined),
        )
        return max(new_rows, 0)

    # --- gaps ---
    def detect_gaps(
        self,
        symbol: str,
        timeframe: str,
        start: pd.Timestamp | None = None,
        end: pd.Timestamp | None = None,
    ) -> list[tuple[int, int]]:
        """Return list of (gap_start_ms, gap_end_ms) pairs where bars are missing.

        A gap is any stretch of missing ts_open values between the first and last
        present bar, measured in whole-bar increments.
        """
        df = self.load(symbol, timeframe, start=start, end=end)
        if len(df) < 2:
            return []
        tf_ms = timeframe_ms(timeframe)
        ts_ms = (df["ts_open"].astype("int64") // 1_000_000).to_numpy()
        gaps: list[tuple[int, int]] = []
        for i in range(1, len(ts_ms)):
            expected = int(ts_ms[i - 1]) + tf_ms
            actual = int(ts_ms[i])
            if actual > expected:
                gaps.append((expected, actual - tf_ms))
        return gaps


def iter_windows(
    start_ms: int, end_ms: int, window_ms: int
) -> Iterable[tuple[int, int]]:
    """Yield consecutive (start, end) millisecond windows covering [start_ms, end_ms)."""
    cursor = start_ms
    while cursor < end_ms:
        nxt = min(cursor + window_ms, end_ms)
        yield (cursor, nxt)
        cursor = nxt


def now_ms() -> int:
    """Current UTC wall-clock time in milliseconds."""
    return int(datetime.now(tz=UTC).timestamp() * 1000)
