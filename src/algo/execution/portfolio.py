"""Portfolio accounting: position, equity, trade log."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from algo.execution.broker import Fill
from algo.strategy.signals import Side, SignalKind


@dataclass(frozen=True, slots=True)
class Trade:
    """A closed round-trip: entry fill → exit fill."""
    entry_ts: pd.Timestamp
    exit_ts: pd.Timestamp
    entry_price: float
    exit_price: float
    quantity: float
    pnl: float           # net of commissions
    return_pct: float    # on notional at entry
    commission: float


@dataclass
class Portfolio:
    """Equity-based portfolio. Long-only on Day 1.

    The portfolio owns:
      - ``cash`` — available capital
      - ``position_qty`` — currently held asset units
      - ``entry_price`` — average entry (for a single-unit model)
      - ``equity_curve`` — timestamped equity samples (one per bar)
      - ``trades`` — closed round-trips
    """
    starting_equity: float
    risk_per_trade: float
    stop_pct: float
    cash: float = field(init=False)
    position_qty: float = 0.0
    entry_price: float | None = None
    entry_ts: pd.Timestamp | None = None
    entry_commission: float = 0.0
    equity_curve: list[tuple[pd.Timestamp, float]] = field(default_factory=list)
    trades: list[Trade] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.cash = self.starting_equity

    # --- sizing ---
    def size_long_entry(self, entry_price: float) -> float:
        """Fixed-fractional sizing: risk ``risk_per_trade`` * equity on a ``stop_pct`` stop."""
        if entry_price <= 0:
            return 0.0
        equity = self.equity(entry_price)
        risk_dollars = equity * self.risk_per_trade
        stop_distance = entry_price * self.stop_pct
        if stop_distance <= 0:
            return 0.0
        qty = risk_dollars / stop_distance
        # Cap at 100% of cash (no margin).
        max_qty = self.cash / entry_price
        return max(0.0, min(qty, max_qty))

    # --- valuation ---
    def equity(self, mark_price: float) -> float:
        return self.cash + self.position_qty * mark_price

    def mark(self, ts: pd.Timestamp, price: float) -> None:
        self.equity_curve.append((ts, self.equity(price)))

    @property
    def side(self) -> Side:
        return Side.LONG if self.position_qty > 0 else Side.FLAT

    # --- fills ---
    def apply_fill(self, fill: Fill) -> None:
        if fill.kind is SignalKind.ENTER_LONG:
            if self.position_qty > 0:
                raise RuntimeError("Already long; pyramiding not supported in Day 1")
            self.cash -= fill.price * fill.quantity + fill.commission
            self.position_qty = fill.quantity
            self.entry_price = fill.price
            self.entry_ts = fill.ts
            self.entry_commission = fill.commission
        elif fill.kind is SignalKind.EXIT_LONG:
            if self.position_qty <= 0:
                raise RuntimeError("No long position to exit")
            self.cash += fill.price * fill.quantity - fill.commission
            assert self.entry_price is not None
            assert self.entry_ts is not None
            entry_notional = self.entry_price * fill.quantity
            pnl = (fill.price - self.entry_price) * fill.quantity - fill.commission - self.entry_commission
            self.trades.append(
                Trade(
                    entry_ts=self.entry_ts,
                    exit_ts=fill.ts,
                    entry_price=self.entry_price,
                    exit_price=fill.price,
                    quantity=fill.quantity,
                    pnl=pnl,
                    return_pct=(pnl / entry_notional) if entry_notional else 0.0,
                    commission=self.entry_commission + fill.commission,
                )
            )
            self.position_qty = 0.0
            self.entry_price = None
            self.entry_ts = None
            self.entry_commission = 0.0
        else:  # pragma: no cover - enum exhausted
            raise ValueError(f"Unknown fill kind: {fill.kind}")
