"""Break of Structure (BOS) and Change of Character (CHoCH) detection."""
from __future__ import annotations

import pandas as pd

from algo.research.models import BOS, CHoCH, Swing, SwingSide, Trend


def detect_structure_events(
    bars: pd.DataFrame,
    swings: list[Swing],
) -> tuple[list[BOS], list[CHoCH], Trend]:
    """Walk forward through ``swings`` and detect BOS / CHoCH events.

    BOS rule
    --------
    In an up-trend, a BOS is confirmed when any bar CLOSES above the most-recent
    (still-unbroken) swing high. In a down-trend, a BOS is confirmed when any
    bar CLOSES below the most-recent unbroken swing low. Closes, not wicks —
    this matches the standard "confirmed structure" convention.

    CHoCH rule
    ----------
    A CHoCH is the FIRST BOS that runs against the prior trend. The trend
    after a CHoCH flips to the opposite direction. Subsequent same-direction
    BOS events are plain BOS (continuation).

    Returns ``(bos_list, choch_list, final_trend)``.
    """
    if bars.empty or not swings:
        return [], [], Trend.UNDEFINED

    closes = bars["close"].to_numpy()
    ts = bars["ts_open"].to_numpy()

    trend = Trend.UNDEFINED
    bos_events: list[BOS] = []
    choch_events: list[CHoCH] = []

    # A running list of "levels we could still break" by side.
    pending_high: Swing | None = None
    pending_low: Swing | None = None

    # Merge swings with bar indices in chronological order, scanning bars.
    swing_by_index: dict[int, list[Swing]] = {}
    for s in swings:
        swing_by_index.setdefault(s.index, []).append(s)

    for i in range(len(bars)):
        # 1) Check whether this bar's close breaks any pending level.
        close_i = float(closes[i])
        ts_i = pd.Timestamp(ts[i])

        if pending_high is not None and close_i > pending_high.price:
            new_trend = Trend.UP
            prior = trend
            bos = BOS(
                break_index=i,
                break_ts=ts_i,
                broken_swing=pending_high,
                trend_after=new_trend,
            )
            bos_events.append(bos)
            if prior == Trend.DOWN:
                choch_events.append(CHoCH(bos=bos, prior_trend=prior, new_trend=new_trend))
            trend = new_trend
            pending_high = None  # consumed

        elif pending_low is not None and close_i < pending_low.price:
            new_trend = Trend.DOWN
            prior = trend
            bos = BOS(
                break_index=i,
                break_ts=ts_i,
                broken_swing=pending_low,
                trend_after=new_trend,
            )
            bos_events.append(bos)
            if prior == Trend.UP:
                choch_events.append(CHoCH(bos=bos, prior_trend=prior, new_trend=new_trend))
            trend = new_trend
            pending_low = None

        # 2) Register new swings confirmed at bar i as "pending" levels.
        #    A swing sits at index == s.index (the pivot bar); it can only be
        #    counted as pending AFTER the lookback window confirms it. The
        #    swings list is already the confirmed set, so simply register
        #    when we pass the pivot index. We use the most recent pivot of
        #    each side as the active break level.
        for s in swing_by_index.get(i, ()):
            if s.side is SwingSide.HIGH:
                pending_high = s
            else:
                pending_low = s

    return bos_events, choch_events, trend
