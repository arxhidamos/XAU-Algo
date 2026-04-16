"""SMA crossover strategy tests."""
from __future__ import annotations

import pytest

from algo.strategy.base import StrategyState
from algo.strategy.signals import Side, SignalKind
from algo.strategy.sma_cross import SmaCrossover
from tests.conftest import make_bars


def test_sma_cross_requires_fast_lt_slow() -> None:
    with pytest.raises(ValueError):
        SmaCrossover(fast=50, slow=50)


def test_no_signal_before_slow_window() -> None:
    strat = SmaCrossover(fast=3, slow=5)
    bars = make_bars([100.0] * 4)
    assert strat.on_bar(bars, StrategyState()) == []


def test_enters_long_on_golden_cross() -> None:
    strat = SmaCrossover(fast=3, slow=5)
    # Declining then rising: fast SMA should cross above slow.
    prices = [110, 108, 106, 104, 102, 100, 105, 110, 115, 120, 125]
    bars = make_bars(prices)
    state = StrategyState()
    entries: list[SignalKind] = []
    for i in range(1, len(bars) + 1):
        signals = strat.on_bar(bars.iloc[:i], state)
        for s in signals:
            entries.append(s.intent.kind)
            if s.intent.kind is SignalKind.ENTER_LONG:
                state.position = Side.LONG
    assert SignalKind.ENTER_LONG in entries


def test_exits_long_on_death_cross() -> None:
    strat = SmaCrossover(fast=3, slow=5)
    # Rising then falling so fast crosses below slow while long.
    prices = [100, 102, 104, 106, 108, 110, 108, 105, 100, 95, 90, 85]
    bars = make_bars(prices)
    state = StrategyState(position=Side.LONG, entry_price=105.0, entry_index=3)
    exits: list[SignalKind] = []
    for i in range(1, len(bars) + 1):
        for s in strat.on_bar(bars.iloc[:i], state):
            if s.intent.kind is SignalKind.EXIT_LONG:
                exits.append(s.intent.kind)
                state.position = Side.FLAT
    assert exits, "expected at least one exit signal on a death cross while long"


def test_stop_price_populated_on_entry() -> None:
    strat = SmaCrossover(fast=3, slow=5, stop_pct=0.02)
    prices = [110, 108, 106, 104, 102, 100, 105, 110, 115, 120, 125]
    bars = make_bars(prices)
    state = StrategyState()
    for i in range(1, len(bars) + 1):
        for s in strat.on_bar(bars.iloc[:i], state):
            if s.intent.kind is SignalKind.ENTER_LONG:
                assert s.intent.stop_price is not None
                assert s.intent.stop_price < s.intent.reference_price
                return
    pytest.fail("no entry produced")
