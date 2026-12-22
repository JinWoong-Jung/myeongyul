"""Main fuse F1 budget: the largest battery-side loads on F1 against its holder's continuous limit.

The motor rail runs through F3 (a 10 A fuse in an HHL holder). Its holder may carry 80 % of that, 8 A, so 8 A is
the continuous motor figure; the fuse's own 10 A is the short peak before F3 or the Power Hub Board limit acts.
"""
from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from cad import params as p, vitamins as v

F3_FUSE_A = 10.0
RELAY_COIL_MAX_A = 0.12               # 12.6 V / 103 ohm = 0.122 A
LOGIC_INPUT_MAX_A: Mapping[str, float] = MappingProxyType({
    "pi5": 3.1,                       # D36V50F5 buck input at the 5 V rail's worst load
    "jetson": 5.3,                    # 15 V boost input at the 40 W design figure
})
F1_CONTINUOUS_SHARE_MAX = 0.85        # continuous F1 load at most this share of the holder's continuous limit
PEAK_SHARE_MAX = 1.0
DIGITS = 2


def motor_continuous_a() -> float:
    """Motor-rail current F3's holder may carry continuously (A)."""
    return v.holder_continuous_a(p.CIRCUIT_SEATS["fuse_f3_motor"].key, F3_FUSE_A)


def f1_load_a(compute: str, motor_a: float) -> float:
    """Battery current through F1 with the motor rail at ``motor_a`` (A)."""
    if compute not in LOGIC_INPUT_MAX_A:
        raise ValueError(f"no logic input figure for {compute}")
    return motor_a + LOGIC_INPUT_MAX_A[compute] + RELAY_COIL_MAX_A


def f1_budget(compute: str) -> dict[str, float]:
    """F1's continuous and peak loads, their shares of the holder limit and the headroom left (A)."""
    limit = v.holder_continuous_a(p.CIRCUIT_SEATS["fuse_f1_main"].key, p.F1_FUSE_A)
    continuous = f1_load_a(compute, motor_continuous_a())
    peak = f1_load_a(compute, F3_FUSE_A)
    return {
        "holder_limit_a": limit,
        "continuous_load_a": round(continuous, DIGITS),
        "continuous_share": round(continuous / limit, DIGITS),
        "continuous_headroom_a": round(limit - continuous, DIGITS),
        "continuous_share_max": F1_CONTINUOUS_SHARE_MAX,
        "peak_load_a": round(peak, DIGITS),
        "peak_share": round(peak / limit, DIGITS),
        "peak_headroom_a": round(limit - peak, DIGITS),
    }


def budget_failures(budget: Mapping[str, float]) -> list[str]:
    """What an F1 budget says is wrong, one line each."""
    found = []
    if budget["continuous_share"] > budget["continuous_share_max"]:
        found.append(f"F1 continuous load is {budget['continuous_share']:.0%} of its holder limit "
                     f"(at most {budget['continuous_share_max']:.0%})")
    if budget["peak_share"] > PEAK_SHARE_MAX:
        found.append(f"F1 peak load is {budget['peak_share']:.0%} of its holder limit")
    return found
