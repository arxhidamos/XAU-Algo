"""Plotly rendering for the validation harness.

Produces a single interactive HTML chart containing candlesticks plus every
detected market-structure overlay. Designed for visual side-by-side review
against mentor-annotated examples.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

from algo.research.models import StructureReport, SwingSide, Trend

_BULL_COLOR = "#26a69a"
_BEAR_COLOR = "#ef5350"
_OB_BULL_COLOR = "rgba(38, 166, 154, 0.18)"
_OB_BEAR_COLOR = "rgba(239, 83, 80, 0.18)"
_FVG_BULL_COLOR = "rgba(38, 166, 154, 0.10)"
_FVG_BEAR_COLOR = "rgba(239, 83, 80, 0.10)"
_FIB_COLOR = "rgba(255, 193, 7, 0.25)"


def render_structure_chart(
    bars: pd.DataFrame,
    report: StructureReport,
    out_path: Path,
    title: str = "Market structure",
) -> Path:
    """Render ``bars`` + ``report`` overlays to an interactive HTML file."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fig = go.Figure()

    fig.add_trace(
        go.Candlestick(
            x=bars["ts_open"],
            open=bars["open"],
            high=bars["high"],
            low=bars["low"],
            close=bars["close"],
            name="OHLC",
            increasing_line_color=_BULL_COLOR,
            decreasing_line_color=_BEAR_COLOR,
            showlegend=False,
        )
    )

    # --- Swings ---
    sh_x, sh_y, sl_x, sl_y = [], [], [], []
    for s in report.swings:
        if s.side is SwingSide.HIGH:
            sh_x.append(s.ts)
            sh_y.append(s.price)
        else:
            sl_x.append(s.ts)
            sl_y.append(s.price)
    if sh_x:
        fig.add_trace(
            go.Scatter(
                x=sh_x, y=sh_y, mode="markers", name="Swing High",
                marker={"symbol": "triangle-down", "color": _BEAR_COLOR, "size": 10},
            )
        )
    if sl_x:
        fig.add_trace(
            go.Scatter(
                x=sl_x, y=sl_y, mode="markers", name="Swing Low",
                marker={"symbol": "triangle-up", "color": _BULL_COLOR, "size": 10},
            )
        )

    # --- BOS / CHoCH — horizontal line at broken swing level spanning swing→break ---
    choch_indices = {c.bos.break_index for c in report.choch_events}
    bar_ts = bars["ts_open"].reset_index(drop=True)

    for bos in report.bos_events:
        is_choch = bos.break_index in choch_indices
        dash = "dash" if is_choch else "solid"
        name = "CHoCH" if is_choch else "BOS"
        color = _BULL_COLOR if bos.trend_after is Trend.UP else _BEAR_COLOR
        x0 = bos.broken_swing.ts
        try:
            x1 = bar_ts.iloc[bos.break_index]
        except IndexError:  # pragma: no cover - defensive
            continue
        fig.add_shape(
            type="line",
            x0=x0, x1=x1,
            y0=bos.broken_swing.price, y1=bos.broken_swing.price,
            line={"color": color, "width": 1.5, "dash": dash},
            layer="above",
        )
        fig.add_annotation(
            x=x1, y=bos.broken_swing.price,
            text=name, showarrow=False,
            font={"size": 10, "color": color},
            xanchor="left", yanchor="middle",
        )

    # --- Order blocks ---
    for ob in report.order_blocks:
        color = _OB_BULL_COLOR if ob.direction is Trend.UP else _OB_BEAR_COLOR
        try:
            x1 = bar_ts.iloc[min(ob.bos.break_index + 20, len(bars) - 1)]
        except IndexError:  # pragma: no cover
            x1 = bar_ts.iloc[-1]
        fig.add_shape(
            type="rect",
            x0=ob.ts, x1=x1,
            y0=ob.bottom, y1=ob.top,
            fillcolor=color,
            line={"width": 0},
            layer="below",
        )

    # --- Fair Value Gaps ---
    for fvg in report.fvgs:
        color = _FVG_BULL_COLOR if fvg.direction is Trend.UP else _FVG_BEAR_COLOR
        try:
            x1 = bar_ts.iloc[min(fvg.end_index + 15, len(bars) - 1)]
        except IndexError:  # pragma: no cover
            x1 = bar_ts.iloc[-1]
        fig.add_shape(
            type="rect",
            x0=fvg.start_ts, x1=x1,
            y0=fvg.bottom, y1=fvg.top,
            fillcolor=color,
            line={"width": 0},
            layer="below",
        )

    # --- Golden pocket zones ---
    if not bars.empty:
        x_start_default = bars["ts_open"].iloc[0]
        x_end_default = bars["ts_open"].iloc[-1]
        for fz in report.fib_zones:
            # Anchor the zone from the *later* anchor swing forward.
            later_ts = max(fz.anchor_low.ts, fz.anchor_high.ts)
            fig.add_shape(
                type="rect",
                x0=later_ts,
                x1=x_end_default,
                y0=fz.price_low,
                y1=fz.price_high,
                fillcolor=_FIB_COLOR,
                line={"width": 0},
                layer="below",
            )
        # Suppress unused name warnings for the default range we exposed for future tweaks.
        del x_start_default

    fig.update_layout(
        title=f"{title} — trend: {report.final_trend.value}",
        xaxis_rangeslider_visible=False,
        template="plotly_white",
        height=800,
        margin={"l": 40, "r": 20, "t": 60, "b": 40},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1},
    )

    # --- Legend / summary box ---
    summary = report.summary()
    summary_lines = "<br>".join(f"{k}: <b>{v}</b>" for k, v in summary.items())
    fig.add_annotation(
        xref="paper", yref="paper",
        x=0.01, y=0.99,
        text=summary_lines,
        showarrow=False,
        bgcolor="rgba(255,255,255,0.85)",
        bordercolor="#ccc", borderwidth=1,
        align="left",
        font={"size": 11},
    )

    fig.write_html(str(out_path), include_plotlyjs="cdn", full_html=True)
    return out_path
