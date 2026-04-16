"""Immutable dataclasses representing detected market structures."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

import pandas as pd


class SwingSide(StrEnum):
    HIGH = "HIGH"
    LOW = "LOW"


class Trend(StrEnum):
    UP = "UP"
    DOWN = "DOWN"
    UNDEFINED = "UNDEFINED"


@dataclass(frozen=True, slots=True)
class Swing:
    """A fractal swing pivot."""
    index: int          # positional bar index in the dataframe
    ts: pd.Timestamp    # UTC timestamp of the pivot bar
    price: float        # high (if HIGH) or low (if LOW)
    side: SwingSide


@dataclass(frozen=True, slots=True)
class BOS:
    """Break of Structure: the close that breaks a prior opposing swing."""
    break_index: int    # bar where the break was confirmed (close beyond level)
    break_ts: pd.Timestamp
    broken_swing: Swing
    trend_after: Trend


@dataclass(frozen=True, slots=True)
class CHoCH:
    """Change of Character: first BOS that reverses the prior trend."""
    bos: BOS
    prior_trend: Trend
    new_trend: Trend


@dataclass(frozen=True, slots=True)
class OrderBlock:
    """ICT order block: the last opposing candle before the impulsive move that caused a BOS."""
    index: int
    ts: pd.Timestamp
    top: float
    bottom: float
    direction: Trend    # UP = bullish OB (a down candle preceding up impulse)
    bos: BOS
    mitigated: bool = False
    mitigated_index: int | None = None


@dataclass(frozen=True, slots=True)
class FVG:
    """Fair Value Gap: 3-candle imbalance (bar i-1 vs bar i+1)."""
    start_index: int    # index of candle (i-1)
    mid_index: int      # index of candle (i), the impulsive bar
    end_index: int      # index of candle (i+1)
    start_ts: pd.Timestamp
    end_ts: pd.Timestamp
    top: float
    bottom: float
    direction: Trend    # UP = bullish FVG (gap up)


@dataclass(frozen=True, slots=True)
class FibZone:
    """Golden-pocket-style retracement zone between two opposing swings."""
    anchor_low: Swing
    anchor_high: Swing
    fib_low: float           # retracement ratio for the "shallow" edge (default 0.618)
    fib_high: float          # retracement ratio for the "deep" edge (default 0.65)
    price_low: float         # zone lower bound (in price)
    price_high: float        # zone upper bound (in price)
    direction: Trend         # UP = retracement in an uptrend (buy zone)


@dataclass(frozen=True)
class StructureReport:
    """Complete market-structure snapshot for a bar window."""
    swings: list[Swing] = field(default_factory=list)
    bos_events: list[BOS] = field(default_factory=list)
    choch_events: list[CHoCH] = field(default_factory=list)
    order_blocks: list[OrderBlock] = field(default_factory=list)
    fvgs: list[FVG] = field(default_factory=list)
    fib_zones: list[FibZone] = field(default_factory=list)
    final_trend: Trend = Trend.UNDEFINED

    def summary(self) -> dict[str, int | str]:
        return {
            "swings": len(self.swings),
            "bos": len(self.bos_events),
            "choch": len(self.choch_events),
            "order_blocks": len(self.order_blocks),
            "fvgs": len(self.fvgs),
            "fib_zones": len(self.fib_zones),
            "final_trend": self.final_trend.value,
        }
