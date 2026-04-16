"""Golden-pocket Fibonacci zone detection between consecutive opposing swings."""
from __future__ import annotations

from itertools import pairwise

from algo.research.models import FibZone, Swing, SwingSide, Trend


def detect_fib_zones(
    swings: list[Swing],
    fib_low: float = 0.618,
    fib_high: float = 0.65,
) -> list[FibZone]:
    """For each swing-low → swing-high pair, produce the golden-pocket zone.

    The convention matches typical ICT / retail usage:
        - In an uptrend leg (swing low → swing high), the retracement is
          measured from the high back toward the low. A 0.618 retracement
          sits at ``high - 0.618 * (high - low)``.
        - In a downtrend leg (swing high → swing low), a retracement upward
          sits at ``low + 0.618 * (high - low)``.

    We emit a zone for every consecutive opposing swing pair. Downstream
    consumers can filter by recency or overlap with order blocks.
    """
    if fib_low <= 0 or fib_high <= 0 or fib_low >= 1 or fib_high >= 1:
        raise ValueError("fib_low and fib_high must be in (0, 1)")
    if fib_low > fib_high:
        fib_low, fib_high = fib_high, fib_low
    if not swings:
        return []

    zones: list[FibZone] = []
    for a, b in pairwise(swings):
        if a.side == b.side:
            continue
        if a.side is SwingSide.LOW and b.side is SwingSide.HIGH:
            leg_low, leg_high = a, b
            direction = Trend.UP
        else:
            leg_high, leg_low = a, b
            direction = Trend.DOWN

        leg_range = leg_high.price - leg_low.price
        if leg_range <= 0:
            continue

        if direction is Trend.UP:
            # Retrace down from the high.
            price_shallow = leg_high.price - fib_low * leg_range
            price_deep = leg_high.price - fib_high * leg_range
            price_high = max(price_shallow, price_deep)
            price_low = min(price_shallow, price_deep)
        else:
            # Retrace up from the low.
            price_shallow = leg_low.price + fib_low * leg_range
            price_deep = leg_low.price + fib_high * leg_range
            price_high = max(price_shallow, price_deep)
            price_low = min(price_shallow, price_deep)

        zones.append(
            FibZone(
                anchor_low=leg_low,
                anchor_high=leg_high,
                fib_low=fib_low,
                fib_high=fib_high,
                price_low=float(price_low),
                price_high=float(price_high),
                direction=direction,
            )
        )
    return zones
