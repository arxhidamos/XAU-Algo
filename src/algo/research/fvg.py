"""Fair Value Gap (3-candle imbalance) detection."""
from __future__ import annotations

import pandas as pd

from algo.research.models import FVG, Trend


def detect_fvgs(bars: pd.DataFrame, min_size_pct: float = 0.0) -> list[FVG]:
    """Detect FVGs across ``bars``.

    Bullish FVG
        ``high[i-1] < low[i+1]``. The gap is the range (high[i-1], low[i+1]).
    Bearish FVG
        ``low[i-1] > high[i+1]``. The gap is the range (high[i+1], low[i-1]).

    ``min_size_pct`` filters out gaps smaller than a percentage of the middle
    candle's close (0.0 = keep everything).
    """
    if bars.empty or len(bars) < 3:
        return []
    if min_size_pct < 0:
        raise ValueError("min_size_pct must be >= 0")

    highs = bars["high"].to_numpy()
    lows = bars["low"].to_numpy()
    closes = bars["close"].to_numpy()
    ts = bars["ts_open"].to_numpy()

    fvgs: list[FVG] = []
    for i in range(1, len(bars) - 1):
        # Bullish
        if highs[i - 1] < lows[i + 1]:
            top = float(lows[i + 1])
            bottom = float(highs[i - 1])
            size = top - bottom
            if size / max(float(closes[i]), 1e-12) >= min_size_pct:
                fvgs.append(
                    FVG(
                        start_index=i - 1,
                        mid_index=i,
                        end_index=i + 1,
                        start_ts=pd.Timestamp(ts[i - 1]),
                        end_ts=pd.Timestamp(ts[i + 1]),
                        top=top,
                        bottom=bottom,
                        direction=Trend.UP,
                    )
                )
        # Bearish
        elif lows[i - 1] > highs[i + 1]:
            top = float(lows[i - 1])
            bottom = float(highs[i + 1])
            size = top - bottom
            if size / max(float(closes[i]), 1e-12) >= min_size_pct:
                fvgs.append(
                    FVG(
                        start_index=i - 1,
                        mid_index=i,
                        end_index=i + 1,
                        start_ts=pd.Timestamp(ts[i - 1]),
                        end_ts=pd.Timestamp(ts[i + 1]),
                        top=top,
                        bottom=bottom,
                        direction=Trend.DOWN,
                    )
                )
    return fvgs
