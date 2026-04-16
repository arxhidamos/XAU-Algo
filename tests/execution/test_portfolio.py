"""Portfolio accounting tests."""
from __future__ import annotations

import pandas as pd
import pytest

from algo.execution.broker import Fill
from algo.execution.portfolio import Portfolio
from algo.strategy.signals import SignalKind


def _fill(kind: SignalKind, price: float, qty: float, commission: float = 0.0) -> Fill:
    return Fill(
        ts=pd.Timestamp("2024-01-01T00:00:00Z"),
        bar_index=0,
        kind=kind,
        price=price,
        quantity=qty,
        commission=commission,
    )


def test_fixed_fractional_sizing() -> None:
    p = Portfolio(starting_equity=10_000, risk_per_trade=0.01, stop_pct=0.02)
    qty = p.size_long_entry(entry_price=100.0)
    # risk = 100, stop distance = 2 per unit → qty = 50, capped by cash (100).
    assert qty == pytest.approx(50.0)


def test_entry_then_exit_pnl() -> None:
    p = Portfolio(starting_equity=10_000, risk_per_trade=0.01, stop_pct=0.02)
    p.apply_fill(_fill(SignalKind.ENTER_LONG, price=100, qty=10, commission=1))
    assert p.position_qty == 10
    p.apply_fill(_fill(SignalKind.EXIT_LONG, price=110, qty=10, commission=1))
    assert p.position_qty == 0
    assert p.trades[0].pnl == pytest.approx(10 * 10 - 2)  # (110-100)*10 - entry_com - exit_com


def test_cannot_exit_flat() -> None:
    p = Portfolio(starting_equity=10_000, risk_per_trade=0.01, stop_pct=0.02)
    with pytest.raises(RuntimeError):
        p.apply_fill(_fill(SignalKind.EXIT_LONG, price=100, qty=1))


def test_cannot_pyramid() -> None:
    p = Portfolio(starting_equity=10_000, risk_per_trade=0.01, stop_pct=0.02)
    p.apply_fill(_fill(SignalKind.ENTER_LONG, price=100, qty=1))
    with pytest.raises(RuntimeError):
        p.apply_fill(_fill(SignalKind.ENTER_LONG, price=100, qty=1))
