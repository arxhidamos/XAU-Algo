"""`algo` CLI entrypoint (typer-based).

Three commands:
    algo data pull ...
    algo backtest run ...
    algo validate structure ...
"""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import typer
from rich.console import Console
from rich.table import Table

from algo.config import get_settings
from algo.data.pipeline import run_pipeline, run_pipeline_all
from algo.data.storage import ParquetStorage
from algo.execution.backtest import BacktestConfig, run_backtest
from algo.execution.report import write_html_report
from algo.logging_setup import configure_logging
from algo.research.parser import parse_structure
from algo.strategy.sma_cross import SmaCrossover
from algo.viz.charts import render_structure_chart

app = typer.Typer(help="Algo — pattern-based systematic trading bot.", no_args_is_help=True)
data_app = typer.Typer(help="Historical data pipeline.", no_args_is_help=True)
backtest_app = typer.Typer(help="Backtest runners.", no_args_is_help=True)
validate_app = typer.Typer(help="Validation harnesses.", no_args_is_help=True)
app.add_typer(data_app, name="data")
app.add_typer(backtest_app, name="backtest")
app.add_typer(validate_app, name="validate")

console = Console()


# ---------- data ----------
@data_app.command("pull")
def data_pull(
    symbol: str = typer.Option(..., "--symbol", "-s", help="Binance symbol, e.g. BTCUSDT"),
    timeframe: str = typer.Option(..., "--timeframe", "-t", help="e.g. 15m, 1h, 4h, 1d"),
    years: float = typer.Option(3.0, "--years", "-y", help="Years of history to pull."),
) -> None:
    """Pull historical OHLCV and merge into local storage. Idempotent."""
    configure_logging()
    result = run_pipeline(symbol=symbol, timeframe=timeframe, years=years)
    table = Table(title=f"Data pipeline — {symbol} {timeframe}")
    table.add_column("field")
    table.add_column("value")
    table.add_row("new bars", str(result.new_bars))
    table.add_row("total bars", str(result.total_bars))
    table.add_row("fetch start (ms)", str(result.start_ms))
    table.add_row("fetch end (ms)", str(result.end_ms))
    console.print(table)


@data_app.command("pull-all")
def data_pull_all(
    years: float = typer.Option(3.0, "--years", "-y"),
) -> None:
    """Pull every configured symbol-timeframe combination."""
    configure_logging()
    results = run_pipeline_all(years=years)
    table = Table(title="Data pipeline - all symbols and timeframes")
    table.add_column("symbol")
    table.add_column("tf")
    table.add_column("new")
    table.add_column("total")
    for r in results:
        table.add_row(r.symbol, r.timeframe, str(r.new_bars), str(r.total_bars))
    console.print(table)


@data_app.command("status")
def data_status() -> None:
    """Summarize what is currently in local storage."""
    configure_logging()
    s = get_settings()
    storage = ParquetStorage(s.ohlcv_dir)
    table = Table(title=f"Storage @ {s.ohlcv_dir}")
    table.add_column("symbol")
    table.add_column("tf")
    table.add_column("bars")
    table.add_column("first")
    table.add_column("last")
    for symbol in s.symbols:
        for tf in s.timeframes:
            df = storage.load(symbol, tf)
            first = str(df["ts_open"].iloc[0]) if not df.empty else "—"
            last = str(df["ts_open"].iloc[-1]) if not df.empty else "—"
            table.add_row(symbol, tf, str(len(df)), first, last)
    console.print(table)


# ---------- backtest ----------
@backtest_app.command("run")
def backtest_run(
    strategy: str = typer.Option("sma_cross", "--strategy"),
    symbol: str = typer.Option("BTCUSDT", "--symbol", "-s"),
    timeframe: str = typer.Option("15m", "--timeframe", "-t"),
    fast: int = typer.Option(20, "--fast"),
    slow: int = typer.Option(50, "--slow"),
    start: str | None = typer.Option(None, "--start", help="ISO timestamp, optional"),
    end: str | None = typer.Option(None, "--end", help="ISO timestamp, optional"),
    out_dir: Path = typer.Option(Path("reports"), "--out-dir"),
) -> None:
    """Run a backtest and write an HTML report."""
    configure_logging()
    s = get_settings()
    storage = ParquetStorage(s.ohlcv_dir)
    start_ts = pd.Timestamp(start, tz="UTC") if start else None
    end_ts = pd.Timestamp(end, tz="UTC") if end else None
    bars = storage.load(symbol, timeframe, start=start_ts, end=end_ts)
    if bars.empty:
        raise typer.BadParameter(
            f"No bars stored for {symbol} {timeframe}. Run `algo data pull` first."
        )

    if strategy == "sma_cross":
        strat = SmaCrossover(fast=fast, slow=slow, stop_pct=s.backtest_stop_pct)
    else:
        raise typer.BadParameter(f"Unknown strategy: {strategy}")

    cfg = BacktestConfig.from_settings(symbol=symbol, timeframe=timeframe)
    result = run_backtest(bars=bars, strategy=strat, config=cfg)
    report = write_html_report(result, out_dir=out_dir)

    table = Table(title=f"Backtest — {result.strategy_name} {symbol} {timeframe}")
    table.add_column("metric")
    table.add_column("value")
    for k, v in report.summary.items():
        table.add_row(str(k), str(v))
    console.print(table)
    console.print(f"[green]Report written:[/green] {report.path}")


# ---------- validate ----------
@validate_app.command("structure")
def validate_structure(
    symbol: str = typer.Option("BTCUSDT", "--symbol", "-s"),
    timeframe: str = typer.Option("15m", "--timeframe", "-t"),
    start: str = typer.Option(..., "--start", help="ISO timestamp"),
    end: str = typer.Option(..., "--end", help="ISO timestamp"),
    out: Path = typer.Option(Path("validation.html"), "--out"),
) -> None:
    """Render detected market structures overlaid on OHLCV for visual review."""
    configure_logging()
    s = get_settings()
    storage = ParquetStorage(s.ohlcv_dir)
    start_ts = pd.Timestamp(start, tz="UTC")
    end_ts = pd.Timestamp(end, tz="UTC")
    bars = storage.load(symbol, timeframe, start=start_ts, end=end_ts)
    if bars.empty:
        raise typer.BadParameter(
            f"No bars stored for {symbol} {timeframe} in [{start}, {end}]. "
            "Run `algo data pull` first."
        )
    report = parse_structure(bars)
    out_path = render_structure_chart(
        bars=bars,
        report=report,
        out_path=out,
        title=f"{symbol} {timeframe}  {start} → {end}",
    )

    table = Table(title=f"Structure — {symbol} {timeframe}")
    table.add_column("metric")
    table.add_column("value")
    for k, v in report.summary().items():
        table.add_row(str(k), str(v))
    console.print(table)
    console.print(f"[green]Chart written:[/green] {out_path}")


@app.command("version")
def version() -> None:
    """Print version and config root."""
    from algo import __version__
    s = get_settings()
    console.print(f"algo {__version__}  data_dir={s.data_dir}  utc={datetime.now(UTC).isoformat()}")


if __name__ == "__main__":  # pragma: no cover
    app()
