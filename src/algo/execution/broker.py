"""Broker abstraction. BacktestBroker fills orders at next-bar open."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

import pandas as pd

from algo.strategy.signals import OrderIntent, SignalKind


@dataclass(frozen=True, slots=True)
class Fill:
    ts: pd.Timestamp
    bar_index: int
    kind: SignalKind
    price: float
    quantity: float
    commission: float


@runtime_checkable
class Broker(Protocol):
    """Minimal broker protocol shared between backtest and (future) live."""

    def submit(
        self,
        intent: OrderIntent,
        bar: pd.Series,
        bar_index: int,
        quantity: float,
    ) -> Fill: ...


class BacktestBroker:
    """Fills at the NEXT bar's open to prevent same-bar lookahead.

    The backtest loop is responsible for passing the *next* bar via
    ``submit(...)`` — the broker does not look into the future itself. The
    no-lookahead invariant is a property of the loop + broker together.
    """

    def __init__(self, commission: float = 0.001) -> None:
        if commission < 0 or commission >= 0.1:
            raise ValueError("commission must be in [0, 0.1)")
        self.commission = commission

    def submit(
        self,
        intent: OrderIntent,
        bar: pd.Series,
        bar_index: int,
        quantity: float,
    ) -> Fill:
        fill_price = float(bar["open"])
        notional = fill_price * quantity
        commission = abs(notional) * self.commission
        return Fill(
            ts=pd.Timestamp(bar["ts_open"]),
            bar_index=bar_index,
            kind=intent.kind,
            price=fill_price,
            quantity=quantity,
            commission=commission,
        )
