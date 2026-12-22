"""Small solid-modelling helpers shared by the part modules."""
from __future__ import annotations

from collections.abc import Sequence

import cadquery as cq
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.gp import gp_Trsf

CUT_MARGIN = 1.0                 # a cutter passes this far beyond the faces it goes through
FUSE_OVERLAP = 0.5               # a piece reaches this far into its neighbour so both fuse into one solid
ROTATION_TOLERANCE = 1e-9


class GeometryError(ValueError):
    """Raised when a part does not come out as one valid solid."""


def as_shape(obj: cq.Workplane | cq.Shape) -> cq.Shape:
    return obj.val() if isinstance(obj, cq.Workplane) else obj


def fuse_all(pieces: list[cq.Workplane | cq.Shape], name: str = "part") -> cq.Workplane:
    """Fuse overlapping pieces and insist on exactly one valid solid.

    A silent failure here (a piece left floating, or a self-intersecting
    profile) would otherwise only show up as a missing feature in a render.
    """
    shapes = [as_shape(piece) for piece in pieces]
    for index, shape in enumerate(shapes):
        if not shape.isValid() or shape.Volume() <= 0:
            raise GeometryError(f"{name}: piece {index} is not a valid solid")
    fused = shapes[0].fuse(*shapes[1:], glue=False).clean()
    solids = fused.Solids()
    if len(solids) != 1 or not fused.isValid():
        raise GeometryError(f"{name}: expected one solid after fusing, got {len(solids)}")
    return cq.Workplane(obj=solids[0])


def require_single_solid(obj: cq.Workplane | cq.Shape, name: str) -> cq.Shape:
    """Return the shape if it is exactly one valid solid, else raise."""
    shape = as_shape(obj)
    if len(shape.Solids()) != 1 or not shape.isValid():
        raise GeometryError(f"{name}: expected one valid solid, got {len(shape.Solids())}")
    return shape


Range = tuple[float, float]


def box(x: Range, y: Range, z: Range) -> cq.Workplane:
    """Axis-aligned box from coordinate ranges (design frame, mm)."""
    size = (x[1] - x[0], y[1] - y[0], z[1] - z[0])
    if min(size) <= 0:
        raise GeometryError(f"box has non-positive size: {size}")
    return cq.Workplane("XY").box(*size, centered=False).translate((x[0], y[0], z[0]))


def rod(axis: str, start: tuple[float, float, float], length: float, diameter: float) -> cq.Workplane:
    """Cylinder starting at `start` and running `length` along +X, +Y or +Z."""
    plane = {"X": "YZ", "Y": "ZX", "Z": "XY"}[axis]
    return cq.Workplane(plane).circle(diameter / 2).extrude(length).translate(start)


def cut_all(body: cq.Workplane, cutters: list[cq.Workplane]) -> cq.Workplane:
    """Subtract every cutter from the body."""
    for cutter in cutters:
        body = body.cut(cutter)
    return body


Point2 = tuple[float, float]


def _is_proper_rotation(rows: Sequence[Sequence[float]]) -> bool:
    """True for a 3 x 3 matrix with orthonormal rows and determinant +1."""
    if len(rows) != 3 or any(len(row) != 3 for row in rows):
        return False
    a, b, c = rows
    pairs = ((a, a), (b, b), (c, c), (a, b), (a, c), (b, c))
    dots = [sum(u * w for u, w in zip(first, second)) for first, second in pairs]
    determinant = (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                   + a[2] * (b[0] * c[1] - b[1] * c[0]))
    expected = (1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 1.0)
    return all(abs(value - target) < ROTATION_TOLERANCE for value, target in zip([*dots, determinant], expected))


def turned(obj: cq.Workplane | cq.Shape, rotation: Sequence[Sequence[float]]) -> cq.Workplane:
    """Turn geometry about the origin with a 3 x 3 rotation matrix given by rows
    (it maps coordinates in the part's own frame to the frame it is placed in)."""
    if not _is_proper_rotation(rotation):
        raise GeometryError(f"not a proper rotation (orthonormal rows, determinant +1): {rotation}")
    a, b, c = rotation
    trsf = gp_Trsf()
    trsf.SetValues(a[0], a[1], a[2], 0.0, b[0], b[1], b[2], 0.0, c[0], c[1], c[2], 0.0)
    return cq.Workplane(obj=cq.Shape.cast(BRepBuilderAPI_Transform(as_shape(obj).wrapped, trsf, True).Shape()))


def prism_x(profile_yz: list[Point2], x: Range) -> cq.Workplane:
    """Prism with a (y, z) polygon cross-section spanning the given X range."""
    if x[1] <= x[0]:
        raise GeometryError(f"prism has non-positive length: {x}")
    return cq.Workplane("YZ").workplane(offset=x[0]).polyline(profile_yz).close().extrude(x[1] - x[0])


def prism_y(profile_xz: list[Point2], y: Range) -> cq.Workplane:
    """Prism with an (x, z) polygon cross-section spanning the given Y range."""
    if y[1] <= y[0]:
        raise GeometryError(f"prism has non-positive length: {y}")
    return cq.Workplane("XZ").workplane(offset=-y[1]).polyline(profile_xz).close().extrude(y[1] - y[0])


def prism_z(profile_xy: list[Point2], z: Range) -> cq.Workplane:
    """Prism with an (x, y) polygon cross-section spanning the given Z range."""
    if z[1] <= z[0]:
        raise GeometryError(f"prism has non-positive length: {z}")
    return cq.Workplane("XY").workplane(offset=z[0]).polyline(profile_xy).close().extrude(z[1] - z[0])
