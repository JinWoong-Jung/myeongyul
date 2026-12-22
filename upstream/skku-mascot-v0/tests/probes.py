"""Small geometric probes shared by the design tests: pins, overlap volumes, overhang survey."""
from __future__ import annotations

import math
from functools import lru_cache

import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Plane

from cad import checks, model as m
from cad.solid import rod

PIN_D = 1.4
NO_VOLUME_MM3 = 0.01
BBOX_TOLERANCE_MM = 0.01
DOWNWARD = -0.999              # Z component of the normal of a face that looks straight down
CACHED_SHAPES = 512            # outlines kept: every part of both builds, plus the copies a test moves about

Probe = cq.Workplane | cq.Shape


def as_shape(probe: Probe) -> cq.Shape:
    return probe.val() if isinstance(probe, cq.Workplane) else probe


def pin_through(x: float, z: float, y: tuple[float, float]) -> cq.Shape:
    """Thin pin along Y: it only fits where there is a hole."""
    return rod("Y", (x, y[0], z), y[1] - y[0], PIN_D).val()


@lru_cache(maxsize=CACHED_SHAPES)
def _outline(shape: cq.Shape) -> cq.BoundBox:
    return shape.BoundingBox()


@lru_cache(maxsize=CACHED_SHAPES)
def _solid_outlines(shape: cq.Shape) -> tuple[tuple[cq.Shape, cq.BoundBox], ...]:
    """Every solid of a shape with its bounding box. PhoneBot's fastener group alone has
    hundreds of solids, so this is worked out once per shape, not once per probe."""
    return tuple((solid, solid.BoundingBox()) for solid in shape.Solids())


def solids_near(shape: cq.Shape, probe: cq.Shape) -> list[cq.Shape]:
    """The solids of a shape whose bounding box overlaps the probe's."""
    reach = probe.BoundingBox()
    if not checks._boxes_overlap(reach, _outline(shape)):
        return []
    return [solid for solid, outline in _solid_outlines(shape) if checks._boxes_overlap(reach, outline)]


def common(shape: cq.Shape, probe: Probe) -> float:
    """Volume a probe shares with a shape; only the solids near the probe are tested.

    The boolean runs through checks._overlap_volume, which raises OverlapError when the
    kernel does not finish or returns an invalid shape: most assertions here expect
    zero volume, and a failed boolean has zero volume too.
    """
    probe = as_shape(probe)
    return sum(checks._overlap_volume(solid, probe) for solid in solids_near(shape, probe))


def is_solid_there(shape: cq.Shape, probe: Probe) -> bool:
    """True when the whole probe lies inside the shape's material."""
    return common(shape, probe) >= as_shape(probe).Volume() - NO_VOLUME_MM3


def parts_hit(probe: Probe, parts: list[m.Part], ignore: tuple[str, ...] = ()) -> list[str]:
    """Names of the parts that share volume with a probe."""
    probe = as_shape(probe)
    return sorted(part.name for part in parts
                  if part.name not in ignore and common(part.shape, probe) > NO_VOLUME_MM3)


def highest_point_inside(parts: list[m.Part], probe: Probe) -> float:
    """Top (Z) of whatever the parts have inside a probe volume; -inf if they have nothing there."""
    probe = as_shape(probe)
    top = float("-inf")
    for part in parts:
        for solid in solids_near(part.shape, probe):
            inside = solid.intersect(probe)
            if not inside.isValid():
                raise checks.OverlapError(f"boolean common with {part.name} returned an invalid shape")
            if inside.Volume() > NO_VOLUME_MM3:
                top = max(top, inside.BoundingBox().zmax)
    return top


def flat_overhangs(shape: cq.Shape) -> list[tuple[float, float]]:
    """(height above the lowest point, area) of every flat face that looks straight down
    and is not on the bed, for a part printed in the orientation it is modelled in."""
    bed = shape.BoundingBox().zmin
    found = []
    for face in shape.Faces():
        if BRepAdaptor_Surface(face.wrapped).GetType() != GeomAbs_Plane or face.normalAt().z > DOWNWARD:
            continue
        height = face.BoundingBox().zmin - bed
        if height > BBOX_TOLERANCE_MM:
            found.append((round(height, 2), face.Area()))
    return sorted(found)


BAND_MARGIN_MM = 1.0           # a yaw band reaches this far past the part's outline on both sides


def yaw_band_under(outline: cq.BoundBox, depth: float) -> cq.Shape:
    """Ring band round the yaw axis, ``depth`` deep right under a part beside the axis: every point the part's
    underside passes over as the torso turns."""
    corners = [(x, y) for x in (outline.xmin, outline.xmax) for y in (outline.ymin, outline.ymax)]
    r_far = max(math.hypot(x, y) for x, y in corners) + BAND_MARGIN_MM
    r_near = min(abs(x) for x, _ in corners) - BAND_MARGIN_MM   # the part lies beside the axis, not around it
    return (cq.Workplane("XY").workplane(offset=outline.zmin - depth).circle(r_far).circle(r_near)
            .extrude(depth).val())
