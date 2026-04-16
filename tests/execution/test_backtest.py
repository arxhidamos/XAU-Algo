"""End-to-end backtest engine tests."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import pytest

from algo.execution.backtest import BacktestConfig, run_backtest
from algo.strategy.base import StrategyState
from algo.strategy.signals import OrderIntent, Signal, SignalKind
from algo.strategy.sma_cross import SmaCrossover
from tests.conftest import make_bars


@dataclass
class EnterOnFirstExitOnFifth:
    """Tiny deterministic strategy: enter on bar 1, exit on bar 5."""
    name: str = "fixed"

    def on_bar(self, bars: pd.DataFrame, state: StrategyState) -> list[Signal]:
        i = len(bars) - 1
        ts = pd.Timestamp(bars["ts_open"].iloc[-1])
        close = float(bars["close"].iloc[-1])
        if i == 1 and state.position.value == "FLAT":
            return [Signal(ts=ts, bar_index=i, intent=OrderIntent(SignalKind.ENTER_LONG, close, close * 0.98))]
        if i == 5 and state.position.value == "LONG":
            return [Signal(ts=ts, bar_index=i, intent=OrderIntent(SignalKind.EXIT_LONG, close))]
        return []


def test_backtest_executes_at_next_bar_open() -> None:
    bars = make_bars([100.0, 101.0, 102.0, 103.0, 104.0, 105.0, 106.0, 107.0])
    cfg = BacktestConfig(starting_equity=10_000, risk_per_trade=0.01, stop_pct=0.02, commission=0.0)
    result = run_backtest(bars, EnterOnFirstExitOnFifth(), config=cfg)
    assert len(result.fills) == 2
    entry, exit_ = result.fills
    # Entry emitted on bar 1 → fills at bar 2's open (102).
    assert entry.price == pytest.approx(102.0)
    # Exit emitted on bar 5 → fills at bar 6's open (106).
    assert exit_.price == pytest.approx(106.0)


def test_backtest_computes_pnl_correctly() -> None:
    bars = make_bars([100.0, 101.0, 102.0, 103.0, 104.0, 105.0, 106.0, 107.0])
    cfg = BacktestConfig(starting_equity=10_000, risk_per_trade=0.01, stop_pct=0.02, commission=0.0)
    result = run_backtest(bars, EnterOnFirstExitOnFifth(), config=cfg)
    assert result.num_trades == 1
    t = result.trades[0]
    # Entered at 102, exited at 106 → +4 per unit. qty = risk / stop = 100 / (102*0.02) ≈ 49.019
    expected_qty = (10_000 * 0.01) / (102.0 * 0.02)
    assert t.quantity == pytest.approx(expected_qty, rel=1e-6)
    assert t.pnl == pytest.approx((106.0 - 102.0) * t.quantity, rel=1e-6)


def test_backtest_closes_open_position_at_end() -> None:
    # Strategy enters but never exits; engine should flat-close the last bar.
    @dataclass
    class EnterOnly:
        name: str = "enter_only"

        def on_bar(self, bars: pd.DataFrame, state: StrategyState) -> list[Signal]:
            if len(bars) == 2 and state.position.value == "FLAT":
                ts = pd.Timestamp(bars["ts_open"].iloc[-1])
                c = float(bars["close"].iloc[-1])
                return [Signal(ts=ts, bar_index=1, intent=OrderIntent(SignalKind.ENTER_LONG, c, c * 0.98))]
            return []

    bars = make_bars([100.0, 101.0, 102.0, 103.0, 104.0])
    cfg = BacktestConfig(starting_equity=10_000, risk_per_trade=0.01, stop_pct=0.02, commission=0.0)
    result = run_backtest(bars, EnterOnly(), config=cfg)
    assert result.num_trades == 1
    assert result.trades[0].exit_price == pytest.approx(104.0)


def test_backtest_commission_reduces_equity() -> None:
    bars = make_bars([100.0] * 10)
    cfg_nocom = BacktestConfig(starting_equity=10_000, risk_per_trade=0.01, stop_pct=0.02, commission=0.0)
    cfg_com = BacktestConfig(starting_equity=10_000, risk_per_trade=0.01, stop_pct=0.02, commission=0.01)
    r_nocom = run_backtest(bars, EnterOnFirstExitOnFifth(), config=cfg_nocom)
    r_com = run_backtest(bars, EnterOnFirstExitOnFifth(), config=cfg_com)
    assert r_com.final_equity < r_nocom.final_equity


def test_backtest_empty_bars_rejected() -> None:
    cfg = BacktestConfig()
    with pytest.raises(ValueError):
        run_backtest(make_bars([]), EnterOnFirstExitOnFifth(), config=cfg)


def test_backtest_produces_metrics_with_sma_strategy() -> None:
    # Smoke test: noisy prices with a clear crossover pattern should produce
    # at least one trade and finite metrics.
    prices = [100, 99, 98, 97, 96, 95, 94, 93, 95, 100, 105, 110, 115, 120, 125, 130,
              125, 120, 115, 110, 105, 100, 95, 90, 85, 80]
    bars = make_bars(prices)
    strat = SmaCrossover(fast=3, slow=5, stop_pct=0.05)
    cfg = BacktestConfig(starting_equity=10_000, risk_per_trade=0.01, stop_pct=0.05, commission=0.0)
    result = run_backtest(bars, strat, config=cfg)
    assert not result.equity_curve.empty
    # Final equity must be finite and non-negative.
    assert result.final_equity > 0
