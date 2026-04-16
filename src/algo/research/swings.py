"""Fractal swing high/low detection."""
from __future__ import annotations

import pandas as pd

from algo.research.models import Swing, SwingSide


def detect_swings(bars: pd.DataFrame, lookback: int = 3) -> list[Swing]:
    """Detect fractal swing highs and lows.

    A bar at index ``i`` is a swing high iff its ``high`` is strictly greater
    than the highs of the ``lookback`` bars on each side. Swing lows are the
    mirror condition on ``low``. Endpoints (first and last ``lookback`` bars)
    can never be swings — we cannot see the required context.

    Ties are broken strictly (``>`` and ``<``), so plateaus do not produce
    redundant adjacent pivots.
    """
    if lookback < 1:
        raise ValueError("lookback must be >= 1")
    if bars.empty or len(bars) < 2 * lookback + 1:
        return []

    highs = bars["high"].to_numpy()
    lows = bars["low"].to_numpy()
    ts = bars["ts_open"].to_numpy()

    swings: list[Swing] = []
    for i in range(lookback, len(bars) - lookback):
        left = slice(i - lookback, i)
        right = slice(i + 1, i + 1 + lookback)
        if highs[i] > highs[left].max() and highs[i] > highs[right].max():
            swings.append(
                Swing(
                    index=i,
                    ts=pd.Timestamp(ts[i]),
                    price=float(highs[i]),
                    side=SwingSide.HIGH,
                )
            )
        if lows[i] < lows[left].min() and lows[i] < lows[right].min():
            swings.append(
                Swing(
                    index=i,
                    ts=pd.Timestamp(ts[i]),
                    price=float(lows[i]),
                    side=SwingSide.LOW,
                )
            )
    swings.sort(key=lambda s: (s.index, 0 if s.side is SwingSide.LOW else 1))
    return swings
