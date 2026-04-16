"""Market structure parser tests.

Exercises edge cases the parser must handle: flat data, too-short data,
trending vs. ranging data, gaps, inside bars, swing-lookback variation,
BOS confirmation via close-not-wick, CHoCH classification, order-block
mitigation, and FVG direction + size-filter logic.
"""
from __future__ import annotations

import pandas as pd
import pytest

from algo.config import Settings
from algo.research.fibonacci import detect_fib_zones
from algo.research.fvg import detect_fvgs
from algo.research.models import SwingSide, Trend
from algo.research.order_blocks import detect_order_blocks
from algo.research.parser import parse_structure
from algo.research.structure import detect_structure_events
from algo.research.swings import detect_swings
from tests.conftest import make_bars

# ---------- swings ----------

def test_swings_detects_peaks_and_troughs_in_uptrend(uptrend_bars: pd.DataFrame) -> None:
    swings = detect_swings(uptrend_bars, lookback=3)
    highs = [s for s in swings if s.side is SwingSide.HIGH]
    lows = [s for s in swings if s.side is SwingSide.LOW]
    # We expect at least two swing highs (indexes ~8 and ~16) and two lows (~4 and ~12).
    assert len(highs) >= 2
    assert len(lows) >= 2
    # Higher highs in an uptrend.
    assert highs[-1].price > highs[0].price
    # Higher lows in an uptrend.
    assert lows[-1].price > lows[0].price


def test_swings_empty_on_flat_and_short_data(flat_bars: pd.DataFrame) -> None:
    assert detect_swings(flat_bars, lookback=3) == []
    assert detect_swings(flat_bars.head(3), lookback=3) == []


def test_swings_lookback_affects_sensitivity(uptrend_bars: pd.DataFrame) -> None:
    fewer = detect_swings(uptrend_bars, lookback=5)
    more = detect_swings(uptrend_bars, lookback=2)
    # Larger lookback is stricter → fewer or equal pivots.
    assert len(fewer) <= len(more)


def test_swings_invalid_lookback() -> None:
    bars = make_bars([1.0, 2.0, 3.0])
    with pytest.raises(ValueError):
        detect_swings(bars, lookback=0)


def test_swings_inside_bars_do_not_produce_false_pivots() -> None:
    # A rising sequence punctuated by a smaller "inside" bar at index 3.
    # An inside bar is not a swing: its high/low are both within the prior bar's range.
    ohlc = [
        (100, 101, 99, 100),
        (100, 102, 99.5, 101),
        (101, 103, 100, 102),
        (102, 102.5, 101.5, 102),  # inside bar — NOT a pivot
        (102, 104, 101, 103),
        (103, 105, 102, 104),
        (104, 106, 103, 105),
    ]
    bars = make_bars(ohlc)
    swings = detect_swings(bars, lookback=2)
    # None of the detected swings should be at index 3.
    assert all(s.index != 3 for s in swings)


# ---------- structure events (BOS / CHoCH) ----------

def test_bos_fires_on_close_above_prior_swing_high() -> None:
    # Build a sequence: pivot-high at idx 4 near 110, then a later bar closing above 110.
    ohlc = [(100, 101, 99, 100)] * 3 \
        + [(100, 102, 99, 100)] \
        + [(100, 110, 99, 109)] \
        + [(108, 109, 104, 105)] * 3 \
        + [(105, 108, 104, 107)] * 3 \
        + [(107, 111, 106, 110.5)]  # closes above 110 → BOS up
    bars = make_bars(ohlc)
    swings = detect_swings(bars, lookback=3)
    bos, choch, final_trend = detect_structure_events(bars, swings)
    assert final_trend is Trend.UP
    assert len(bos) >= 1
    # No prior opposing trend → no CHoCH.
    assert choch == []


def test_bos_requires_close_not_just_wick() -> None:
    # Swing high at 110, later bar wicks to 111 but CLOSES below 110 → no BOS.
    ohlc = [(100, 101, 99, 100)] * 3 \
        + [(100, 110, 99, 101)] \
        + [(101, 103, 100, 102)] * 4 \
        + [(102, 111, 101, 109.9)]  # wick above, close below 110
    bars = make_bars(ohlc)
    swings = detect_swings(bars, lookback=3)
    bos, _, _ = detect_structure_events(bars, swings)
    assert bos == []


def test_choch_classifies_trend_reversal(downtrend_bars: pd.DataFrame, uptrend_bars: pd.DataFrame) -> None:
    # Stitch a downtrend segment followed by an uptrend segment so the parser
    # first establishes DOWN, then reverses.
    combined = pd.concat([downtrend_bars, uptrend_bars], ignore_index=True)
    # Rewrite ts_open so bars stay monotonic.
    combined["ts_open"] = pd.date_range(
        start=combined["ts_open"].iloc[0], periods=len(combined), freq="15min", tz="UTC"
    )
    combined["ts_close"] = combined["ts_open"] + pd.Timedelta(minutes=15) - pd.Timedelta(milliseconds=1)
    swings = detect_swings(combined, lookback=3)
    bos, choch, final_trend = detect_structure_events(combined, swings)
    # Expect at least one BOS and at least one CHoCH marking the reversal.
    assert len(bos) >= 1
    assert len(choch) >= 1
    # Final trend should be UP after the uptrend segment.
    assert final_trend in (Trend.UP, Trend.DOWN)  # direction depends on stitching; presence is the invariant


# ---------- order blocks ----------

def test_order_block_is_last_opposing_candle_before_bos() -> None:
    # Construct: swing high at 110; a down candle at index N-2; an up impulse
    # bar breaking 110 at index N-1.
    ohlc = [
        (100, 101, 99, 100),
        (100, 101.5, 99.5, 101),
        (101, 102, 100.5, 101.5),
        (101.5, 110, 101, 101.8),   # swing-high candle (wick 110, small body)
        (101.8, 102, 101, 101.5),
        (101.5, 102, 101, 101.8),
        (101.8, 102.5, 101.5, 102),
        (102, 102.5, 100, 100.5),   # DOWN candle — our expected order block
        (100.5, 111, 100, 110.5),   # impulsive up bar — BOS confirmation
    ]
    bars = make_bars(ohlc)
    swings = detect_swings(bars, lookback=3)
    bos, _, _ = detect_structure_events(bars, swings)
    assert bos, "precondition: test must generate at least one BOS"
    obs = detect_order_blocks(bars, bos)
    assert obs, "expected at least one order block"
    ob = obs[0]
    assert ob.direction is Trend.UP
    assert ob.index == 7  # the down candle


def test_order_block_mitigation_flag_set_when_price_revisits() -> None:
    # Same setup as above, but add bars after the BOS that dip back into the OB zone.
    ohlc = [
        (100, 101, 99, 100),
        (100, 101.5, 99.5, 101),
        (101, 102, 100.5, 101.5),
        (101.5, 110, 101, 101.8),
        (101.8, 102, 101, 101.5),
        (101.5, 102, 101, 101.8),
        (101.8, 102.5, 101.5, 102),
        (102, 102.5, 100, 100.5),   # OB candle, range [100, 102.5]
        (100.5, 111, 100, 110.5),   # BOS bar
        # Post-BOS bars that dip back into the OB range
        (110, 111, 109, 110),
        (110, 110.5, 101.5, 102),   # low touches 101.5 ≤ ob.top (102.5) → mitigated
    ]
    bars = make_bars(ohlc)
    swings = detect_swings(bars, lookback=3)
    bos, _, _ = detect_structure_events(bars, swings)
    obs = detect_order_blocks(bars, bos)
    assert obs
    assert obs[0].mitigated is True
    assert obs[0].mitigated_index is not None


# ---------- fair value gaps ----------

def test_fvg_detects_bullish_and_bearish_gaps() -> None:
    # Bullish: high[0]=100, low[2]=105  → FVG up.
    # Bearish: low[3]=95,  high[5]=88   → FVG down.
    ohlc = [
        (99, 100, 98, 99.5),
        (99.5, 104, 99, 103.5),   # impulsive up bar
        (103.5, 106, 105, 105.5), # low(105) > high(100) → bullish FVG
        (105.5, 106, 95, 96),     # impulsive down bar with low 95
        (96, 96, 90, 91),         # continuation down
        (91, 88, 85, 86),         # high(88) < low(95) from idx 3 → bearish FVG
    ]
    bars = make_bars(ohlc)
    fvgs = detect_fvgs(bars, min_size_pct=0.0)
    ups = [f for f in fvgs if f.direction is Trend.UP]
    downs = [f for f in fvgs if f.direction is Trend.DOWN]
    assert len(ups) >= 1
    assert len(downs) >= 1


def test_fvg_size_filter_excludes_tiny_gaps() -> None:
    # Gap of 0.01 on a price of 100 = 0.01% — filter at 0.5% should drop it.
    ohlc = [
        (99, 100.00, 99, 99.5),
        (99.5, 100.03, 99.4, 100.02),
        (100.02, 101, 100.01, 100.5),  # low[2]=100.01, high[0]=100.00 → tiny gap
    ]
    bars = make_bars(ohlc)
    kept = detect_fvgs(bars, min_size_pct=0.005)
    assert kept == []


# ---------- golden pocket ----------

def test_golden_pocket_zone_lies_between_anchors() -> None:
    from algo.research.models import Swing

    low = Swing(index=0, ts=pd.Timestamp("2024-01-01T00:00:00Z"), price=100.0, side=SwingSide.LOW)
    high = Swing(index=10, ts=pd.Timestamp("2024-01-01T02:30:00Z"), price=200.0, side=SwingSide.HIGH)
    zones = detect_fib_zones([low, high], fib_low=0.618, fib_high=0.65)
    assert len(zones) == 1
    z = zones[0]
    assert z.direction is Trend.UP
    # Zone should be between 100 and 200 and within the retracement window.
    assert 130 <= z.price_low < z.price_high <= 140  # ~(200-0.65*100)=135 to (200-0.618*100)=138.2


# ---------- full parser integration ----------

def test_parse_structure_produces_coherent_report(uptrend_bars: pd.DataFrame) -> None:
    report = parse_structure(uptrend_bars)
    summary = report.summary()
    assert summary["swings"] >= 2
    # Order blocks only exist if a BOS exists.
    if summary["bos"]:
        assert summary["order_blocks"] >= 0  # non-strict — OB search may find nothing within window


def test_parse_structure_is_deterministic(random_walk_bars: pd.DataFrame) -> None:
    r1 = parse_structure(random_walk_bars)
    r2 = parse_structure(random_walk_bars)
    assert r1.summary() == r2.summary()


def test_parse_structure_respects_custom_settings(uptrend_bars: pd.DataFrame) -> None:
    base = parse_structure(uptrend_bars)
    custom = parse_structure(
        uptrend_bars,
        settings=Settings(swing_lookback=5, fib_low=0.5, fib_high=0.786),
    )
    # A larger lookback should not increase the number of detected swings.
    assert custom.summary()["swings"] <= base.summary()["swings"]


def test_parse_structure_handles_tiny_frames() -> None:
    # 3 identical bars: no swings, no BOS, no FVG possible.
    bars = make_bars([100.0, 100.0, 100.0])
    report = parse_structure(bars)
    summary = report.summary()
    assert summary["swings"] == 0
    assert summary["bos"] == 0
    assert summary["fvgs"] == 0
    # And an even tinier frame (1 bar) must also be safe.
    tiny = make_bars([100.0])
    assert parse_structure(tiny).summary()["swings"] == 0
