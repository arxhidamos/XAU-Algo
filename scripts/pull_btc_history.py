"""Convenience wrapper: pull BTCUSDT across every configured timeframe.

Equivalent to ``algo data pull-all --years 3`` for the default config.
"""
from __future__ import annotations

from algo.data.pipeline import run_pipeline_all
from algo.logging_setup import configure_logging


def main() -> None:
    configure_logging()
    results = run_pipeline_all(symbols=["BTCUSDT"], years=3.0)
    for r in results:
        print(
            f"{r.symbol} {r.timeframe:>4}  new={r.new_bars:>6}  total={r.total_bars:>6}"
        )


if __name__ == "__main__":
    main()
