"""Bar-by-bar event-driven backtest engine.

Same loop will be used in live paper trading — the only swap is the broker
implementation. Strategies remain pure and untouched.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from algo.config import get_settings
from algo.execution.broker import BacktestBroker, Broker, Fill
from algo.execution.portfolio import Portfolio, Trade
from algo.logging_setup import get_logger
from algo.strategy.base import Strategy, StrategyState
from algo.strategy.signals import SignalKind

log = get_logger(__name__)


@dataclass(frozen=True)
class BacktestConfig:
    starting_equity: float = 10_000.0
    risk_per_trade: float = 0.01
    stop_pct: float = 0.02
    commission: float = 0.001
    symbol: str = "BTCUSDT"
    timeframe: str = "15m"

    @classmethod
    def from_settings(cls, symbol: str, timeframe: str) -> BacktestConfig:
        s = get_settings()
        return cls(
            starting_equity=s.backtest_starting_equity,
            risk_per_trade=s.backtest_risk_per_trade,
            stop_pct=s.backtest_stop_pct,
            commission=s.backtest_commission,
            symbol=symbol,
            timeframe=timeframe,
        )


@dataclass
class BacktestResult:
    config: BacktestConfig
    strategy_name: str
    equity_curve: pd.DataFrame           # columns: ts, equity
    trades: list[Trade] = field(default_factory=list)
    fills: list[Fill] = field(default_factory=list)

    # derived metrics
    final_equity: float = 0.0
    total_return_pct: float = 0.0
    max_drawdown_pct: float = 0.0
    win_rate: float = 0.0
    num_trades: int = 0
    sharpe: float = 0.0


def _compute_metrics(result: BacktestResult) -> None:
    if result.equity_curve.empty:
        return
    eq = result.equity_curve["equity"].to_numpy()
    result.final_equity = float(eq[-1])
    result.total_return_pct = (result.final_equity / result.config.starting_equity - 1.0) * 100

    # Max drawdown on the equity curve.
    peak = eq[0]
    max_dd = 0.0
    for v in eq:
        peak = max(peak, v)
        dd = (v - peak) / peak if peak > 0 else 0.0
        if dd < max_dd:
            max_dd = dd
    result.max_drawdown_pct = abs(max_dd) * 100

    # Per-trade stats.
    result.num_trades = len(result.trades)
    if result.num_trades:
        wins = sum(1 for t in result.trades if t.pnl > 0)
        result.win_rate = wins / result.num_trades

    # Sharpe — simple bar-to-bar returns, annualized assuming 252*bars_per_day
    # is unknown here; we report raw (non-annualized) Sharpe to avoid lying.
    rets = pd.Series(eq).pct_change().dropna()
    if len(rets) > 1 and rets.std() > 0:
        result.sharpe = float(rets.mean() / rets.std())


def run_backtest(
    bars: pd.DataFrame,
    strategy: Strategy,
    config: BacktestConfig | None = None,
    broker: Broker | None = None,
) -> BacktestResult:
    """Run ``strategy`` over ``bars`` and return a full result object.

    Invariants
    ----------
    * No lookahead: strategies only see bars up to and including the current
      one; fills happen at the NEXT bar's open.
    * Pure strategy: ``strategy.on_bar`` is called with an immutable view of
      history and a mutable ``StrategyState`` owned by the loop.
    """
    if bars.empty:
        raise ValueError("Cannot backtest on empty bars")

    cfg = config or BacktestConfig()
    broker = broker or BacktestBroker(commission=cfg.commission)
    portfolio = Portfolio(
        starting_equity=cfg.starting_equity,
        risk_per_trade=cfg.risk_per_trade,
        stop_pct=cfg.stop_pct,
    )
    state = StrategyState()

    fills: list[Fill] = []
    pending_signals: list[tuple[int, object]] = []  # (emit_index, Signal)

    n = len(bars)
    for i in range(n):
        bar_now = bars.iloc[i]

        # 1) Execute signals queued on the PREVIOUS bar at THIS bar's open.
        if pending_signals:
            still_pending: list[tuple[int, object]] = []
            for emit_idx, signal in pending_signals:
                # Expected execution: any signal emitted strictly before i.
                if emit_idx < i:
                    sig = signal
                    intent = sig.intent  # type: ignore[attr-defined]
                    if intent.kind is SignalKind.ENTER_LONG:
                        qty = portfolio.size_long_entry(float(bar_now["open"]))
                        if qty <= 0:
                            continue
                        fill = broker.submit(intent, bar_now, i, qty)
                        portfolio.apply_fill(fill)
                        fills.append(fill)
                        state.position = portfolio.side
                        state.entry_price = fill.price
                        state.entry_index = i
                    elif intent.kind is SignalKind.EXIT_LONG:
                        if portfolio.position_qty <= 0:
                            continue
                        fill = broker.submit(intent, bar_now, i, portfolio.position_qty)
                        portfolio.apply_fill(fill)
                        fills.append(fill)
                        state.position = portfolio.side
                        state.entry_price = None
                        state.entry_index = None
                else:
                    still_pending.append((emit_idx, signal))
            pending_signals = still_pending

        # 2) Mark equity on this bar's close.
        portfolio.mark(pd.Timestamp(bar_now["ts_open"]), float(bar_now["close"]))

        # 3) Ask the strategy for signals using history up to and including bar i.
        history = bars.iloc[: i + 1]
        new_signals = strategy.on_bar(history, state)
        for s in new_signals:
            pending_signals.append((i, s))

    # 4) If a position is still open at the end, flat-exit at last close for accounting.
    if portfolio.position_qty > 0:
        last = bars.iloc[-1]
        synthetic_intent_kind = SignalKind.EXIT_LONG
        fill = Fill(
            ts=pd.Timestamp(last["ts_open"]),
            bar_index=n - 1,
            kind=synthetic_intent_kind,
            price=float(last["close"]),
            quantity=portfolio.position_qty,
            commission=abs(float(last["close"]) * portfolio.position_qty) * cfg.commission,
        )
        portfolio.apply_fill(fill)
        fills.append(fill)
        log.info("backtest_closed_open_position", bar=n - 1)

    eq_df = pd.DataFrame(portfolio.equity_curve, columns=["ts", "equity"])

    result = BacktestResult(
        config=cfg,
        strategy_name=getattr(strategy, "name", strategy.__class__.__name__),
        equity_curve=eq_df,
        trades=list(portfolio.trades),
        fills=fills,
    )
    _compute_metrics(result)
    log.info(
        "backtest_done",
        strategy=result.strategy_name,
        bars=n,
        trades=result.num_trades,
        final_equity=result.final_equity,
        total_return_pct=result.total_return_pct,
    )
    return result
