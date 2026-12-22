"""Which PhoneBot solid moves with which joint: the lower-body solids split into pelvis and leg links.

Source: the cached PhoneBot STEP groups (cache/base_<group>.brep via cad.base.load_group) in the design frame (mm).
The split follows cad/hip_guard.py (leg_link_solids, link_of_main, _link_of): a main solid (a printed link or a
servo case, at least p.LEG_MAIN_MIN_VOLUME) goes to a link by where it sits, a small solid (horn, screw) joins
the main solid with the smallest box that holds its centre. hip_guard.py stops at the shank; the solids below the
knee are split here the same way into
  shank  LowerLegLink                                   centroid above ANKLE_BLOCK_TOP_Z
  ankle  ankle-pitch and ankle-roll servo cases with    centroid between the two ankle axes
         their two brackets (the mirror of the hip-roll link)
  foot   Foot print                                     centroid below FOOT_TOP_Z
The right leg is classified on its mirror image (x -> -x). Solids with |x| <= SIDE_MIN_X are on the pelvis.

Each solid carries its own volume, centroid and volume inertia about its centroid (mm^5, OCC GProps), so a group
mass can be spread over its solids by volume as cad/checks.py link_properties() does.
"""
from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from types import MappingProxyType

import cadquery as cq
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps

from cad import assembly, params as p
from cad.base import load_group

LOG = logging.getLogger(__name__)

LEG_LINKS = ("hip_yaw", "hip_roll", "thigh", "shank", "ankle", "foot")
PELVIS_LINK = "pelvis"
SIDE_MIN_X = 1.0                 # mm, as cad/hip_guard.py _left_leg_solids(): centroid farther out is on a leg
LEFT, RIGHT = 1, -1
CLASSIFIED_GROUPS = ("printed", "servo", "fastener")
# Below the knee (thresholds between the measured centroids: LowerLegLink z 91.9, ankle block z 43.8..44.7, Foot 5.6).
ANKLE_BLOCK_TOP_Z = p.MEASURED_ANKLE_PITCH_Z + 10.0
FOOT_TOP_Z = p.MEASURED_ANKLE_ROLL_Z - 10.0
KEY_DIGITS_VOLUME, KEY_DIGITS_CENTRE = 1, 2

Box6 = tuple[float, float, float, float, float, float]       # xmin, xmax, ymin, ymax, zmin, zmax
Point3 = tuple[float, float, float]
Matrix3 = tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]


@dataclass(frozen=True)
class SolidInfo:
    """One PhoneBot solid: its group, volume (mm^3), centroid (mm), box (mm) and volume inertia about the
    centroid (mm^5, design axes)."""
    group: str
    volume: float
    centre: Point3
    box: Box6
    inertia: Matrix3

    @property
    def side(self) -> int:
        """+1 left leg, -1 right leg, 0 on the centre line (pelvis)."""
        if self.centre[0] > SIDE_MIN_X:
            return LEFT
        return RIGHT if self.centre[0] < -SIDE_MIN_X else 0

    def as_left(self) -> SolidInfo:
        """The same solid mirrored onto the left leg (x -> -x) when it is on the right."""
        if self.side != RIGHT:
            return self
        x0, x1, y0, y1, z0, z1 = self.box
        return SolidInfo(self.group, self.volume, (-self.centre[0], *self.centre[1:]), (-x1, -x0, y0, y1, z0, z1),
                         self.inertia)


def _gprops(shape: cq.Shape) -> GProp_GProps:
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape.wrapped, props)
    if props.Mass() <= 0.0:
        raise ValueError(f"solid with no volume: {props.Mass()}")
    return props


def _info(group: str, solid: cq.Shape) -> SolidInfo:
    props = _gprops(solid)
    centre, matrix, outline = props.CentreOfMass(), props.MatrixOfInertia(), solid.BoundingBox()
    inertia = tuple(tuple(matrix.Value(r, c) for c in (1, 2, 3)) for r in (1, 2, 3))
    return SolidInfo(group, props.Mass(), (centre.X(), centre.Y(), centre.Z()),
                     (outline.xmin, outline.xmax, outline.ymin, outline.ymax, outline.zmin, outline.zmax), inertia)


def _group_solids(group: str) -> list[cq.Shape]:
    """Solids of a group; the PelvisTop is taken with the hip guard's lock pilot, as cad/assembly.py builds it."""
    solids = load_group(group).Solids()
    if group != "printed":
        return solids
    probe = cq.Vector(*p.MEASURED_PELVIS_TOP_PROBE)
    return [assembly.pelvis_top_with_pilot() if solid.isInside(probe) else solid for solid in solids]


@lru_cache(maxsize=None)
def group_solids(group: str) -> tuple[SolidInfo, ...]:
    """Every solid of a cached PhoneBot group (the open shells the STEP also holds are not solids: left out)."""
    found = tuple(_info(group, solid) for solid in _group_solids(group))
    if not found:
        raise ValueError(f"group {group} has no solids")
    LOG.info("group %s: %d solids, %.1f mm3", group, len(found), sum(item.volume for item in found))
    return found


def link_of_main(info: SolidInfo) -> str:
    """Link of a main solid of the left leg from where it sits (pelvis above p.LEG_FIXED_MIN_Z)."""
    z_low, z_high, z_centre = info.box[4], info.box[5], info.centre[2]
    if z_low >= p.LEG_FIXED_MIN_Z:
        return PELVIS_LINK
    if z_high > p.LEG_FIXED_MIN_Z:
        return "hip_yaw"
    if z_centre > p.LEG_ROLL_LINK_Z:
        return "hip_roll"
    if z_centre > p.LEG_THIGH_MIN_Z:
        return "thigh"
    if z_centre > ANKLE_BLOCK_TOP_Z:
        return "shank"
    return "ankle" if z_centre > FOOT_TOP_Z else "foot"


def _box_volume(box: Box6) -> float:
    return (box[1] - box[0]) * (box[3] - box[2]) * (box[5] - box[4])


def _holds(box: Box6, point: Point3, play: float) -> bool:
    return all(box[2 * i] - play <= point[i] <= box[2 * i + 1] + play for i in range(3))


def _main_outlines(solids: Sequence[SolidInfo]) -> tuple[tuple[str, Box6], ...]:
    """(link, box) of the main solids (already mirrored to the left), smallest box first."""
    mains = sorted((s for s in solids if s.volume >= p.LEG_MAIN_MIN_VOLUME), key=lambda s: _box_volume(s.box))
    return tuple((link_of_main(s), s.box) for s in mains)


def _link_of(info: SolidInfo, outlines: Sequence[tuple[str, Box6]]) -> str:
    if info.volume >= p.LEG_MAIN_MIN_VOLUME:
        return link_of_main(info)
    return next((link for link, box in outlines if _holds(box, info.centre, p.LEG_JOIN_PLAY)), link_of_main(info))


def body_name(side: int, link: str) -> str:
    """Simulation body of a link on a side ('pelvis' for the centre line and the fixed solids)."""
    if link == PELVIS_LINK or side == 0:
        return PELVIS_LINK
    return f"{'l' if side == LEFT else 'r'}_{link}"


@lru_cache(maxsize=None)
def classified(group: str) -> tuple[tuple[str, SolidInfo], ...]:
    """(body name, solid) for every solid of a classified group. Small solids look for their main solid among the
    left-leg solids of all classified groups, as cad/hip_guard.py does."""
    if group not in CLASSIFIED_GROUPS:
        raise ValueError(f"group {group} is not split by link: {CLASSIFIED_GROUPS}")
    outlines = side_outlines()
    return tuple((body_name(s.side, _link_of(s.as_left(), outlines[s.side])) if s.side else PELVIS_LINK, s)
                 for s in group_solids(group))


@lru_cache(maxsize=1)
def side_outlines() -> Mapping[int, tuple[tuple[str, Box6], ...]]:
    """Main-solid boxes of each leg, mirrored onto the left leg."""
    every = [s for group in CLASSIFIED_GROUPS for s in group_solids(group)]
    return MappingProxyType({side: _main_outlines([s.as_left() for s in every if s.side == side])
                             for side in (LEFT, RIGHT)})


def link_holding(point: Point3) -> str:
    """Body whose main solid (smallest box first) holds a point: where a point mass on the lower body rides."""
    side = LEFT if point[0] > SIDE_MIN_X else RIGHT if point[0] < -SIDE_MIN_X else 0
    if side == 0:
        return PELVIS_LINK
    left_point = (side * point[0], point[1], point[2])
    found = next((link for link, box in side_outlines()[side] if _holds(box, left_point, 0.0)), None)
    if found is None:
        raise ValueError(f"no lower-body solid holds the point {point}")
    return body_name(side, found)


def _key(info: SolidInfo) -> tuple[float, ...]:
    return (round(info.volume, KEY_DIGITS_VOLUME), *(round(c, KEY_DIGITS_CENTRE) for c in info.centre))


def left_leg_solid_keys() -> dict[str, list[tuple[float, ...]]]:
    """Sorted (volume, centroid) keys of the left-leg solids by link, to compare with cad/hip_guard.py."""
    pairs = [pair for group in CLASSIFIED_GROUPS for pair in classified(group)]
    return {link: sorted(_key(s) for name, s in pairs if name == body_name(LEFT, link)) for link in LEG_LINKS}


def main_boxes(link: str, side: int = LEFT) -> list[Box6]:
    """Boxes of the main solids of one link (design frame, not mirrored)."""
    pairs = [pair for group in CLASSIFIED_GROUPS for pair in classified(group)]
    return [s.box for name, s in pairs if name == body_name(side, link) and s.volume >= p.LEG_MAIN_MIN_VOLUME]


def main_centres(link: str, side: int = LEFT) -> list[Point3]:
    """Centroids of the main solids of one link (design frame)."""
    pairs = [pair for group in CLASSIFIED_GROUPS for pair in classified(group)]
    return [s.centre for name, s in pairs if name == body_name(side, link) and s.volume >= p.LEG_MAIN_MIN_VOLUME]
