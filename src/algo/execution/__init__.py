"""Execution layer — broker, portfolio, backtest loop, reporting.

Public surface:
    - Broker (Protocol), BacktestBroker, Fill
    - Portfolio, Trade
    - BacktestConfig, BacktestResult, run_backtest
    - BacktestReport, write_html_report
"""
from __future__ import annotations

from algo.execution.backtest import BacktestConfig, BacktestResult, run_backtest
from algo.execution.broker import BacktestBroker, Broker, Fill
from algo.execution.portfolio import Portfolio, Trade
from algo.execution.report import BacktestReport, write_html_report

__all__ = [
    "BacktestBroker",
    "BacktestConfig",
    "BacktestReport",
    "BacktestResult",
    "Broker",
    "Fill",
    "Portfolio",
    "Trade",
    "run_backtest",
    "write_html_report",
]
