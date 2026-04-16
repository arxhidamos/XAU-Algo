"""Research layer — market structure primitives.

Public surface:
    - Structure types: Swing, BOS, CHoCH, OrderBlock, FVG, FibZone, StructureReport
    - Detectors: detect_swings, detect_structure_events, detect_order_blocks,
                 detect_fvgs, detect_fib_zones
    - Top-level parser: parse_structure
"""
from __future__ import annotations

from algo.research.fibonacci import detect_fib_zones
from algo.research.fvg import detect_fvgs
from algo.research.models import (
    BOS,
    FVG,
    CHoCH,
    FibZone,
    OrderBlock,
    StructureReport,
    Swing,
    SwingSide,
    Trend,
)
from algo.research.order_blocks import detect_order_blocks
from algo.research.parser import parse_structure
from algo.research.structure import detect_structure_events
from algo.research.swings import detect_swings

__all__ = [
    "BOS",
    "FVG",
    "CHoCH",
    "FibZone",
    "OrderBlock",
    "StructureReport",
    "Swing",
    "SwingSide",
    "Trend",
    "detect_fib_zones",
    "detect_fvgs",
    "detect_order_blocks",
    "detect_structure_events",
    "detect_swings",
    "parse_structure",
]
