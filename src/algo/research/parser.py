"""Top-level market structure parser composing all primitive detectors."""
from __future__ import annotations

import pandas as pd

from algo.config import Settings, get_settings
from algo.research.fibonacci import detect_fib_zones
from algo.research.fvg import detect_fvgs
from algo.research.models import StructureReport
from algo.research.order_blocks import detect_order_blocks
from algo.research.structure import detect_structure_events
from algo.research.swings import detect_swings


def parse_structure(
    bars: pd.DataFrame,
    settings: Settings | None = None,
) -> StructureReport:
    """Run every structure detector and return a unified report.

    Parameters come from ``settings`` (defaults to ``get_settings()``) so a
    caller can override by passing a mutated ``Settings`` instance — used in
    tests and parameter sweeps.
    """
    cfg = settings or get_settings()
    swings = detect_swings(bars, lookback=cfg.swing_lookback)
    bos_events, choch_events, final_trend = detect_structure_events(bars, swings)
    order_blocks = detect_order_blocks(bars, bos_events, max_age_bars=cfg.max_ob_age_bars)
    fvgs = detect_fvgs(bars, min_size_pct=cfg.min_fvg_size_pct)
    fib_zones = detect_fib_zones(swings, fib_low=cfg.fib_low, fib_high=cfg.fib_high)

    return StructureReport(
        swings=swings,
        bos_events=bos_events,
        choch_events=choch_events,
        order_blocks=order_blocks,
        fvgs=fvgs,
        fib_zones=fib_zones,
        final_trend=final_trend,
    )
