"""Strategy protocol — strategies are pure functions of (bars, state)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

import pandas as pd

from algo.strategy.signals import Side, Signal


@dataclass
class StrategyState:
    """Mutable state the backtest passes back to a strategy each bar.

    The backtest owns this object's lifecycle; strategies read it but must
    not replace it. Position / equity fields are updated by the execution
    layer — strategies must not write them.
    """
    position: Side = Side.FLAT
    entry_price: float | None = None
    entry_index: int | None = None
    extras: dict[str, object] = field(default_factory=dict)


@runtime_checkable
class Strategy(Protocol):
    """Strategy protocol. Implementations MUST be deterministic and pure.

    ``on_bar`` is called once per bar in chronological order, with the full
    history up to and INCLUDING the current bar. Strategies may only use
    information available at ``bars.iloc[-1]`` — the backtest enforces the
    no-lookahead invariant by passing progressively larger slices.
    """

    name: str

    def on_bar(self, bars: pd.DataFrame, state: StrategyState) -> list[Signal]: ...
