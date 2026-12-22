"""Arithmetic for flat-printed pieces that follow an ellipsoid: plane sections and stepped edges.

No CAD kernel in here. A flat piece is a prism: a 2D outline in its own plane, extruded
through its thickness. The outline is written as two edge curves (for a rib: outer and
inner radius against height) that follow a section of the ellipsoid, with bands in which
a notch, lip or seat replaces the curve.

A plane is vertical and is given in the head's own frame: `s` runs along the plane's
horizontal direction e from the head axis, `w` is the distance from the head axis along
n = e turned 90 deg counter-clockwise seen from above.
"""
from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from cad.solid import GeometryError

Point2 = tuple[float, float]
Range = tuple[float, float]
Curve = Callable[[float], float]

MERGE_TOLERANCE = 1e-9           # two edge points closer than this are one point
EDGE_ROUNDING = 1e-9             # a point this far outside an ellipsoid still counts as on its edge
SAGITTA_SAMPLES = 64


@dataclass(frozen=True)
class Plane:
    """Vertical plane beside the head axis: azimuth of its direction e (0 = +X, 90 = +Y)
    and the offset w of its mid-plane from the axis."""
    azimuth_deg: float
    offset: float = 0.0

    def faces(self, thickness: float) -> Range:
        """Offsets of the two faces of a slab of this thickness centred on the plane."""
        return self.offset - thickness / 2, self.offset + thickness / 2


@dataclass(frozen=True)
class Band:
    """A stretch of an edge where `curve` replaces the base curve (a notch, a lip, a seat)."""
    span: Range
    curve: Curve


def constant(value: float) -> Curve:
    """Curve with the same value everywhere (a straight notch floor or seat)."""
    return lambda _u: value


def on_ellipse(semi_axes: Point2, angle_deg: float) -> Point2:
    """Point of an ellipse about the origin at a parametric angle."""
    angle = math.radians(angle_deg)
    return semi_axes[0] * math.cos(angle), semi_axes[1] * math.sin(angle)


def _quadratic(semi_axes: Point2, azimuth_deg: float) -> tuple[float, float, float]:
    """A, B, C of (x/a)^2 + (y/b)^2 = A s^2 + 2 B s w + C w^2 for a point s e + w n."""
    a, b = semi_axes
    angle = math.radians(azimuth_deg)
    ex, ey = math.cos(angle), math.sin(angle)
    nx, ny = -ey, ex
    return ex * ex / a ** 2 + ey * ey / b ** 2, ex * nx / a ** 2 + ey * ny / b ** 2, nx * nx / a ** 2 + ny * ny / b ** 2


def section_edge(semi_axes: Point2, azimuth_deg: float, offset: float = 0.0, drop: float = 0.0) -> float:
    """Distance s at which a plane leaves an ellipse (a, b), on the side its direction points to.

    `drop` = (height / c)^2 turns the ellipse into the section of the ellipsoid (a, b, c)
    at that height above or below its centre.
    """
    qa, qb, qc = _quadratic(semi_axes, azimuth_deg)
    discriminant = (qb * offset) ** 2 - qa * (qc * offset ** 2 + drop - 1.0)
    if discriminant <= 0.0:
        raise GeometryError(f"plane at azimuth {azimuth_deg}, offset {offset} misses the section (drop {drop:.4f})")
    return (-qb * offset + math.sqrt(discriminant)) / qa


def section_height(semi_axes: tuple[float, float, float], azimuth_deg: float, offset: float, s: float) -> float:
    """Height above the centre at which the vertical line through (s, offset) leaves the ellipsoid."""
    a, b, c = semi_axes
    qa, qb, qc = _quadratic((a, b), azimuth_deg)
    inside = 1.0 - qa * s * s - 2.0 * qb * offset * s - qc * offset ** 2
    if inside < -EDGE_ROUNDING:
        raise GeometryError(f"point s {s:.3f}, offset {offset} is outside the ellipsoid")
    return c * math.sqrt(max(inside, 0.0))


def piecewise_value(u: float, base: Curve, bands: Sequence[Band]) -> float:
    """Value of the stepped edge at `u`: the first band that contains it, else the base curve."""
    for band in bands:
        if band.span[0] < u < band.span[1]:
            return band.curve(u)
    return base(u)


def _rule_at(u: float, base: Curve, bands: Sequence[Band]) -> Curve:
    for band in bands:
        if band.span[0] < u < band.span[1]:
            return band.curve
    return base


def piecewise_edge(span: Range, base: Curve, bands: Sequence[Band], step: float) -> list[Point2]:
    """Points (u, value) along a stepped edge, at most `step` apart in u.

    Each stretch between two band ends follows one rule, so a step in the edge comes out
    as two points with the same u: the two corners of the notch or shoulder.
    """
    if span[1] <= span[0] or step <= 0.0:
        raise GeometryError(f"edge needs a rising span and a positive step, got {span}, {step}")
    ends = {u for band in bands for u in band.span if span[0] < u < span[1]}
    breaks = sorted({span[0], span[1], *ends})
    points: list[Point2] = []
    for low, high in zip(breaks, breaks[1:]):
        rule = _rule_at((low + high) / 2, base, bands)
        count = max(1, math.ceil((high - low) / step))
        for index in range(count + 1):
            u = low + (high - low) * index / count
            point = (u, rule(u))
            if not points or math.dist(points[-1], point) > MERGE_TOLERANCE:
                points.append(point)
    return points


def polygon_area(points: Sequence[Point2]) -> float:
    """Area enclosed by a closed polygon (shoelace formula), whichever way round it runs."""
    twice = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, [*points[1:], points[0]]))
    return abs(twice) / 2


def chord_sagitta(semi_axes: Point2, first: Point2, second: Point2) -> float:
    """Greatest distance between the chord first-second and the arc of the ellipse it spans
    (the short way round): how deep a cloth stretched between two ribs cuts the true section."""
    a, b = semi_axes
    start = math.atan2(first[1] / b, first[0] / a)
    sweep = (math.atan2(second[1] / b, second[0] / a) - start + math.pi) % (2 * math.pi) - math.pi
    length = math.dist(first, second)
    if length <= MERGE_TOLERANCE:
        raise GeometryError("chord between two ribs has no length")
    depth = 0.0
    for index in range(SAGITTA_SAMPLES + 1):
        angle = start + sweep * index / SAGITTA_SAMPLES
        x, y = a * math.cos(angle), b * math.sin(angle)
        cross = (second[0] - first[0]) * (y - first[1]) - (second[1] - first[1]) * (x - first[0])
        depth = max(depth, abs(cross) / length)
    return depth
