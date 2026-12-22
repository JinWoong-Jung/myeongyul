"""The gait clock: one phase per foot in [-pi, pi), half a cycle apart, and the foot height it asks for.

The clock and the height curve are those of the public MuJoCo Playground joystick environments (gait.py get_rz,
docs/research/playground_joystick_facts.md), which the reward names of the PhoneBot paper follow: with
x = (phase + pi) / 2 pi and B(s) = s^3 + 3 s^2 (1 - s) the height is peak B(2x) up to x = 0.5 and
peak (1 - B(2x - 1)) after it: zero at phase -pi, the peak at phase 0, zero again at phase pi. The left foot starts at
phase 0 and the right foot at pi. The actor sees (cos left, cos right, sin left, sin right). With a command below the
deadzone the phase is (pi, pi): both heights are zero, both feet stay on the ground (paper, item 7).
"""
from __future__ import annotations

import math

import numpy as np

TWO_PI = 2.0 * math.pi


def start_phase(left: np.ndarray) -> np.ndarray:
    """Phases (robots x 2) with the left foot at the given phase and the right foot half a cycle later."""
    left = np.asarray(left, dtype=float)
    return wrap(np.stack((left, left + math.pi), axis=-1))


def wrap(phase: np.ndarray) -> np.ndarray:
    """Phase folded into [-pi, pi)."""
    return np.mod(phase + math.pi, TWO_PI) - math.pi


def advance(phase: np.ndarray, frequency_hz: np.ndarray, dt_s: float) -> np.ndarray:
    """Phases one control step later."""
    return wrap(phase + (TWO_PI * dt_s) * np.asarray(frequency_hz, dtype=float)[..., None])


def standing_phase(robots: int) -> np.ndarray:
    """The phase shown while standing: both feet at the end of swing, on the ground."""
    return np.full((robots, 2), math.pi)


def _smooth_step(share: np.ndarray) -> np.ndarray:
    return share ** 3 + 3.0 * share ** 2 * (1.0 - share)


def swing_height(phase: np.ndarray, peak_m: float) -> np.ndarray:
    """Height of the foot above the ground asked for at a phase in [-pi, pi] (module text)."""
    share = (np.asarray(phase, dtype=float) + math.pi) / TWO_PI               # 0 .. 1 over the cycle
    rising = _smooth_step(np.clip(2.0 * share, 0.0, 1.0))
    falling = _smooth_step(np.clip(2.0 * share - 1.0, 0.0, 1.0))
    return peak_m * (rising - falling)


def clock(phase: np.ndarray) -> np.ndarray:
    """What the actor sees of the phase: cos left, cos right, sin left, sin right."""
    return np.concatenate((np.cos(phase), np.sin(phase)), axis=-1)
