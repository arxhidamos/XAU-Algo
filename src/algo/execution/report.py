"""Backtest report rendering — HTML with equity curve, trades, and metrics."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from algo.execution.backtest import BacktestResult


@dataclass(frozen=True)
class BacktestReport:
    path: Path
    summary: dict[str, object]


def _summary_table(result: BacktestResult) -> dict[str, object]:
    cfg = result.config
    return {
        "strategy": result.strategy_name,
        "symbol": cfg.symbol,
        "timeframe": cfg.timeframe,
        "starting_equity": f"${cfg.starting_equity:,.2f}",
        "final_equity": f"${result.final_equity:,.2f}",
        "total_return_pct": f"{result.total_return_pct:.2f}%",
        "max_drawdown_pct": f"{result.max_drawdown_pct:.2f}%",
        "num_trades": result.num_trades,
        "win_rate": f"{result.win_rate * 100:.1f}%",
        "sharpe_raw": f"{result.sharpe:.3f}",
        "commission": f"{cfg.commission * 100:.3f}% per side",
        "risk_per_trade": f"{cfg.risk_per_trade * 100:.2f}% of equity",
        "stop_pct": f"{cfg.stop_pct * 100:.2f}%",
    }


def write_html_report(
    result: BacktestResult,
    out_dir: Path,
    filename: str | None = None,
) -> BacktestReport:
    out_dir.mkdir(parents=True, exist_ok=True)
    if filename is None:
        stamp = datetime.now(tz=UTC).strftime("%Y%m%d_%H%M%S")
        filename = f"backtest_{result.strategy_name}_{result.config.symbol}_{result.config.timeframe}_{stamp}.html"
    out_path = out_dir / filename

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        row_heights=[0.7, 0.3],
        subplot_titles=("Equity curve", "Per-trade PnL"),
        vertical_spacing=0.08,
    )

    # Equity curve.
    eq = result.equity_curve
    if not eq.empty:
        fig.add_trace(
            go.Scatter(
                x=eq["ts"],
                y=eq["equity"],
                mode="lines",
                name="Equity",
                line={"color": "#1f77b4", "width": 2},
            ),
            row=1,
            col=1,
        )

    # Per-trade PnL bars.
    if result.trades:
        trade_df = pd.DataFrame(
            [
                {
                    "exit_ts": t.exit_ts,
                    "pnl": t.pnl,
                    "return_pct": t.return_pct * 100,
                    "entry_price": t.entry_price,
                    "exit_price": t.exit_price,
                }
                for t in result.trades
            ]
        )
        colors = ["#2ca02c" if p >= 0 else "#d62728" for p in trade_df["pnl"]]
        fig.add_trace(
            go.Bar(
                x=trade_df["exit_ts"],
                y=trade_df["pnl"],
                name="Trade PnL",
                marker_color=colors,
                hovertemplate=(
                    "exit: %{x}<br>pnl: $%{y:.2f}<br>"
                    "return: %{customdata:.2f}%<extra></extra>"
                ),
                customdata=trade_df["return_pct"],
            ),
            row=2,
            col=1,
        )

    summary = _summary_table(result)
    summary_rows = "".join(
        f"<tr><td style='padding:2px 12px'>{k}</td>"
        f"<td style='padding:2px 12px'><b>{v}</b></td></tr>"
        for k, v in summary.items()
    )

    trade_rows = "".join(
        f"<tr>"
        f"<td>{i + 1}</td>"
        f"<td>{t.entry_ts}</td>"
        f"<td>{t.exit_ts}</td>"
        f"<td>${t.entry_price:,.2f}</td>"
        f"<td>${t.exit_price:,.2f}</td>"
        f"<td>{t.quantity:.6f}</td>"
        f"<td style='color:{'green' if t.pnl >= 0 else 'red'}'>${t.pnl:,.2f}</td>"
        f"<td style='color:{'green' if t.return_pct >= 0 else 'red'}'>{t.return_pct * 100:.2f}%</td>"
        f"</tr>"
        for i, t in enumerate(result.trades)
    )

    html_parts = [
        "<!doctype html>",
        "<html><head><meta charset='utf-8'>",
        f"<title>Backtest — {result.strategy_name}</title>",
        "<style>",
        "body{font-family:system-ui,sans-serif;margin:24px;color:#222;}",
        "table{border-collapse:collapse;margin:8px 0;}",
        "th,td{padding:4px 10px;border-bottom:1px solid #eee;text-align:left;}",
        "h1,h2{margin:8px 0;}",
        "</style>",
        "</head><body>",
        f"<h1>Backtest — {result.strategy_name}</h1>",
        "<h2>Summary</h2>",
        f"<table>{summary_rows}</table>",
        "<h2>Equity curve &amp; per-trade PnL</h2>",
        fig.to_html(full_html=False, include_plotlyjs="cdn"),
    ]
    if trade_rows:
        html_parts.extend(
            [
                "<h2>Trades</h2>",
                "<table><thead><tr>",
                "<th>#</th><th>entry_ts</th><th>exit_ts</th>",
                "<th>entry_px</th><th>exit_px</th><th>qty</th>",
                "<th>pnl</th><th>return</th>",
                "</tr></thead><tbody>",
                trade_rows,
                "</tbody></table>",
            ]
        )
    html_parts.append("</body></html>")

    out_path.write_text("\n".join(html_parts), encoding="utf-8")
    return BacktestReport(path=out_path, summary=summary)
