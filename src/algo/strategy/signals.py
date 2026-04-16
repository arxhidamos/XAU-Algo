"""Signal / order-intent dataclasses emitted by strategies."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import pandas as pd


class Side(StrEnum):
    LONG = "LONG"
    FLAT = "FLAT"


class SignalKind(StrEnum):
    ENTER_LONG = "ENTER_LONG"
    EXIT_LONG = "EXIT_LONG"


@dataclass(frozen=True, slots=True)
class OrderIntent:
    """A strategy's *intent* to change position. Not an order yet — the
    broker converts intents to fills using its own pricing model.
    """
    kind: SignalKind
    reference_price: float   # bar close used to compute the intent
    stop_price: float | None = None  # hard stop (optional)


@dataclass(frozen=True, slots=True)
class Signal:
    ts: pd.Timestamp
    bar_index: int
    intent: OrderIntent
    reason: str = ""
