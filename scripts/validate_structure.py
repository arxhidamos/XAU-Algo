"""Convenience wrapper for the validation harness.

    python scripts/validate_structure.py BTCUSDT 15m 2024-06-01 2024-06-15 out.html
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from algo.config import get_settings
from algo.data.storage import ParquetStorage
from algo.logging_setup import configure_logging
from algo.research.parser import parse_structure
from algo.viz.charts import render_structure_chart


def main(argv: list[str]) -> int:
    if len(argv) != 6:
        print(
            "Usage: validate_structure.py SYMBOL TIMEFRAME START_ISO END_ISO OUT_HTML",
            file=sys.stderr,
        )
        return 2
    _, symbol, timeframe, start, end, out = argv
    configure_logging()

    s = get_settings()
    storage = ParquetStorage(s.ohlcv_dir)
    bars = storage.load(
        symbol, timeframe,
        start=pd.Timestamp(start, tz="UTC"),
        end=pd.Timestamp(end, tz="UTC"),
    )
    if bars.empty:
        print(f"No bars for {symbol} {timeframe} in [{start}, {end}]", file=sys.stderr)
        return 1
    report = parse_structure(bars)
    path = render_structure_chart(bars, report, Path(out), title=f"{symbol} {timeframe}")
    print(f"Wrote {path}")
    print(report.summary())
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
