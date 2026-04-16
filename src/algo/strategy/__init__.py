"""Strategy layer — pure-function strategies.

A Strategy is a function of (bars, state) -> list[Signal]. No I/O. No
network. No time dependencies beyond the bar timestamps it's given.

Public surface:
    - Strategy, StrategyState
    - Signal, SignalKind, Side, OrderIntent
    - SmaCrossover
"""
from __future__ import annotations

from algo.strategy.base import Strategy, StrategyState
from algo.strategy.signals import OrderIntent, Side, Signal, SignalKind
from algo.strategy.sma_cross import SmaCrossover

__all__ = [
    "OrderIntent",
    "Side",
    "Signal",
    "SignalKind",
    "SmaCrossover",
    "Strategy",
    "StrategyState",
]
