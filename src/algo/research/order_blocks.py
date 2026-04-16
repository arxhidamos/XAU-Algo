"""ICT order-block detection.

An order block is the LAST opposite-colored candle before the impulsive move
that caused a Break of Structure. For a bullish BOS (uptrend continuation or
CHoCH to up), the OB is the last down candle before the impulse. For a
bearish BOS, it's the last up candle.
"""
from __future__ import annotations

import pandas as pd

from algo.research.models import BOS, OrderBlock, Trend


def detect_order_blocks(
    bars: pd.DataFrame,
    bos_events: list[BOS],
    max_age_bars: int = 500,
) -> list[OrderBlock]:
    """Derive an order block per BOS, walking back from the break.

    Parameters
    ----------
    bars : canonical OHLCV dataframe.
    bos_events : BOS list produced by ``detect_structure_events``.
    max_age_bars : cap how far back we search for the last opposing candle.
        Prevents scanning the entire history in pathological cases.

    Mitigation (``mitigated`` flag) is true if, after the BOS, price revisits
    the OB zone. This is the simplest mitigation rule — future work can add
    "closed-through" vs. "touched" distinctions.
    """
    if not bos_events or bars.empty:
        return []

    opens = bars["open"].to_numpy()
    highs = bars["high"].to_numpy()
    lows = bars["low"].to_numpy()
    closes = bars["close"].to_numpy()
    ts = bars["ts_open"].to_numpy()

    order_blocks: list[OrderBlock] = []

    for bos in bos_events:
        direction = bos.trend_after
        break_idx = bos.break_index
        search_start = max(0, break_idx - max_age_bars)

        ob_idx: int | None = None
        for j in range(break_idx - 1, search_start - 1, -1):
            is_up_candle = closes[j] > opens[j]
            is_down_candle = closes[j] < opens[j]
            if direction is Trend.UP and is_down_candle:
                ob_idx = j
                break
            if direction is Trend.DOWN and is_up_candle:
                ob_idx = j
                break

        if ob_idx is None:
            continue

        top = float(highs[ob_idx])
        bottom = float(lows[ob_idx])

        mitigated = False
        mitigated_index: int | None = None
        for k in range(break_idx + 1, len(bars)):
            # UP OB mitigated if price trades back into the zone from above.
            # DOWN OB mitigated if price trades back into the zone from below.
            if lows[k] <= top and highs[k] >= bottom:
                mitigated = True
                mitigated_index = k
                break

        order_blocks.append(
            OrderBlock(
                index=ob_idx,
                ts=pd.Timestamp(ts[ob_idx]),
                top=top,
                bottom=bottom,
                direction=direction,
                bos=bos,
                mitigated=mitigated,
                mitigated_index=mitigated_index,
            )
        )
    return order_blocks
