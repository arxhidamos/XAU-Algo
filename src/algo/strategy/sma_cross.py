"""Dummy long-only SMA-crossover strategy.

NOT meant to be profitable. Its only job is to exercise every layer of the
architecture — data → strategy → execution → report — and prove they wire
together correctly.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from algo.strategy.base import StrategyState
from algo.strategy.signals import OrderIntent, Side, Signal, SignalKind


@dataclass
class SmaCrossover:
    """Long-only fast/slow simple-moving-average crossover.

    Enter long when fast SMA crosses ABOVE slow SMA on the completed bar.
    Exit when fast SMA crosses BELOW slow SMA. No shorts. No pyramiding.
    """
    fast: int = 20
    slow: int = 50
    stop_pct: float = 0.02
    name: str = "sma_cross"

    def __post_init__(self) -> None:
        if self.fast < 2:
            raise ValueError("fast must be >= 2")
        if self.slow <= self.fast:
            raise ValueError("slow must be > fast")
        if self.stop_pct <= 0:
            raise ValueError("stop_pct must be > 0")

    def on_bar(self, bars: pd.DataFrame, state: StrategyState) -> list[Signal]:
        if len(bars) <= self.slow:
            return []

        closes = bars["close"]
        fast_now = float(closes.iloc[-self.fast :].mean())
        slow_now = float(closes.iloc[-self.slow :].mean())
        fast_prev = float(closes.iloc[-self.fast - 1 : -1].mean())
        slow_prev = float(closes.iloc[-self.slow - 1 : -1].mean())

        cross_up = fast_prev <= slow_prev and fast_now > slow_now
        cross_down = fast_prev >= slow_prev and fast_now < slow_now

        last_index = len(bars) - 1
        ts = pd.Timestamp(bars["ts_open"].iloc[-1])
        close = float(closes.iloc[-1])

        signals: list[Signal] = []
        if state.position is Side.FLAT and cross_up:
            signals.append(
                Signal(
                    ts=ts,
                    bar_index=last_index,
                    intent=OrderIntent(
                        kind=SignalKind.ENTER_LONG,
                        reference_price=close,
                        stop_price=close * (1.0 - self.stop_pct),
                    ),
                    reason=f"sma{self.fast} crossed above sma{self.slow}",
                )
            )
        elif state.position is Side.LONG and cross_down:
            signals.append(
                Signal(
                    ts=ts,
                    bar_index=last_index,
                    intent=OrderIntent(
                        kind=SignalKind.EXIT_LONG,
                        reference_price=close,
                    ),
                    reason=f"sma{self.fast} crossed below sma{self.slow}",
                )
            )
        return signals
