"""Head form: a flat-printed PETG rib lantern that gives the fabric head cover its shape.

The form surface is the head envelope less the skin allowance (foam liner + fabric).
The lantern is built round the head wheel and never has to pass over it:
  * twelve meridian ribs  - 1.6 mm slabs from the chin ring past the wheel rim to the
                            crown ring. Eight clip on the rim with two lips; four are
                            bolted to rim stations through a boss beside the rib.
  * hoop (two halves)     - ring above the equator, egg-crate slots on its inner edge
  * crown ring, chin ring - rings with slots on their outer edge; the rib tips pass through
  * two crown arcs        - cross over the pole in a halving joint; arc a carries the toggle
                            for the cover's buttonhole and the cap's loop
Every piece is a prism along its print axis (the bolt boss and the hoop laps start on the
bed too), so everything prints flat without supports. A rib's outer edge is the form's
section on the slab face that lies further in: on the form along one face, up to 0.23 mm
inside it along the other.

All solids are built from polygons, boxes and cylinders, and every boolean result is
checked against the volume that the arithmetic gives. The wheel the lantern sits on is
cad.head.head_wheel(); its rim size comes from the same form (cad.head.rim_semi_axes()).
Known deviations from the head-form spec, accepted by the lead: each bolt rib has a relief
pocket for the screw head; bolt ribs come in two profiles (30/210 and 150/330); the deepest
facet is 4.21 mm (spec 4.0) and the thinnest rib web at the rim 1.57 mm (spec 2.0).
"""
from __future__ import annotations

import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache

import cadquery as cq
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib

from cad import head, model as m, params as p
from cad.form_profile import (Band, Curve, Plane, Point2, Range, chord_sagitta, constant, on_ellipse,
                              piecewise_edge, piecewise_value, polygon_area, section_edge, section_height)
from cad.solid import (CUT_MARGIN, FUSE_OVERLAP, GeometryError, box, cut_all, fuse_all, prism_y, require_single_solid,
                       rod)

LOG = logging.getLogger(__name__)

# Build detail of this module; the design parameters of the head form are in cad/params.py.
RIM_NOTCH_PLAY = 0.1                   # the rib notch is this much higher than the wheel, below and above
BOSS_INSET = 0.6                       # the bolt boss stays this far inside the form
HOOP_NODE = (2.0, 5.0)                 # rib thickened on its inner edge at the hoop: extra depth, reach beyond it
HOOP_NOTCH_DEPTH = 2.1                 # rib notch for the hoop, measured from the hoop's outer edge
SEAT_KEEP = 2.0                        # rib (and arc tab) material that passes through a ring slot
SEAT_PLAY = 0.05                       # height play between a rib seat or notch and its ring
SLOT_REACH = 3.0                       # a slot cutter runs this far past the ring edge it starts from
HOOP_LAP = 12.0                        # length of the half-lap that joins the two hoop halves
CROWN_ARC_ANGLES = (45.0, 135.0)       # parametric angles of arc a and arc b; each also spans the angle + 180
ARC_SLOT_WIDTH = 2.0                   # halving joint: the arcs cross at 97 deg and need 1.82 mm
ARC_POLE = (5.0, 6.0)                  # arc depth at the pole, half length of the deeper stretch
ARC_JOINT_DEPTH = 2.5                  # arc a keeps this much at the pole, arc b the rest below it
TOGGLE_ROOT = 0.5                      # the toggle stem starts this far under the pole
EDGE_STEP = 2.0                        # spacing of outline points along a curved edge (0.005 mm of sagitta)
MIN_SECTION = 1.0                      # an outline thinner than this anywhere is refused
PRISM_VOLUME_TOLERANCE = 1e-6          # relative; a prism's volume is outline area x thickness
SLOT_VOLUME_TOLERANCE = 0.15           # relative; a ring edge is not square to its slot
BOSS_FUSE_TOLERANCE = 0.05             # of the boss volume; boss and rib slab do not overlap exactly
RIM_CUT_TOLERANCE = 0.15
BORE_VOLUME_TOLERANCE = 0.02
RELIEF_COVER = 0.9                     # the rib covers 80 to 100 % of the chord the head pocket cuts from its face
BOX_TOLERANCE = 1e-3                   # mm, slack when one bounding box has to contain another
NYLON_SCREW = (5.6, 2.4, 3.0, 12.0)    # pan head diameter, head height, shank diameter, length
HEAD_RELIEF = (6.2, 0.4)               # pocket in the bolt rib beside the screw head: diameter, depth below the head
NYLON_NUT = (6.0, 2.4)                 # stand-in diameter, height
FASTENER_SET_MASS = 1.2                # g: 4 x (0.13 screw + 0.05 nut) + 0.5 g glue, assumed in the spec
FASTENER_NOTE = "4 x nylon M3x12 pan-head screw from below + nylon M3 nut on the upper lip; CA glue for the slots"
PIECE_NOTE = "head form (rib lantern): print flat, 0.2 mm layers, solid, no supports"

ORIGIN, X_AXIS, Z_AXIS = (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)


@dataclass(frozen=True)
class Ring:
    """One of the three flat rings: height range, outer semi-axes, width, side its slots open to."""
    name: str
    z: Range
    outer: Point2
    width: float
    slots_outside: bool

    @property
    def inner(self) -> Point2:
        return self.outer[0] - self.width, self.outer[1] - self.width


@dataclass(frozen=True)
class Piece:
    """A printed piece in the design frame and how it lies on the print bed."""
    name: str
    shape: cq.Shape
    slab_azimuth_deg: float | None = None    # a vertical slab lies down on the face it shows clockwise
    upside_down: bool = False
    is_prism: bool = True                    # one section from the bed to the top


def require_solid(shape: cq.Workplane | cq.Shape, name: str, volume: float, tolerance: float,
                  inside: cq.Shape | None = None) -> cq.Shape:
    """Return the shape if it is one valid solid of the volume the arithmetic gives.

    `inside` is geometry whose bounding box must contain the result (the body a cut was
    made in). The kernel can hand back a wrong solid without an error; this is where it
    gets caught.
    """
    solid = require_single_solid(shape, name).Solids()[0]
    if abs(solid.Volume() - volume) > tolerance:
        raise GeometryError(f"{name}: volume {solid.Volume():.2f} mm3, arithmetic says {volume:.2f} +- {tolerance:.2f}")
    if inside is not None:
        own, limit = solid.BoundingBox(), inside.BoundingBox()
        low = (limit.xmin - own.xmin, limit.ymin - own.ymin, limit.zmin - own.zmin)
        high = (own.xmax - limit.xmax, own.ymax - limit.ymax, own.zmax - limit.zmax)
        if max(*low, *high) > BOX_TOLERANCE:
            raise GeometryError(f"{name}: result reaches outside the body it was made from")
    return solid


# --- the form surface -------------------------------------------------------------------------

def form_axes() -> tuple[float, float, float]:
    """Semi-axes of the form ellipsoid: the head envelope less the skin allowance."""
    return (p.HEAD_WIDTH / 2 - p.HEAD_SKIN_ALLOWANCE, p.HEAD_DEPTH / 2 - p.HEAD_SKIN_ALLOWANCE,
            p.HEAD_HEIGHT / 2 - p.HEAD_SKIN_ALLOWANCE)


def _shrunk(depth: float) -> tuple[float, float, float]:
    """Semi-axes of the form made `depth` smaller on every axis."""
    a, b, c = form_axes()
    return a - depth, b - depth, c - depth


def _drop(z: float, semi_height: float) -> float:
    return ((z - p.HEAD_CENTER_Z) / semi_height) ** 2


def form_section(z: float) -> Point2:
    """Semi-axes of the form's horizontal section at a height."""
    a, b, c = form_axes()
    scale = math.sqrt(1.0 - _drop(z, c))
    return a * scale, b * scale


def form_rim_semi_axes() -> Point2:
    """Outer semi-axes of the wheel rim: the form section at the wheel's underside less the rib
    web. The wheel is built from the same numbers in cad.head.rim_semi_axes()."""
    return head.rim_semi_axes()


def station(angle_deg: float) -> Point2:
    """XY of a rim station hole (rim mid-line), in the design frame."""
    a, b = form_rim_semi_axes()
    x, y = on_ellipse((a - head.RIM_WIDTH / 2, b - head.RIM_WIDTH / 2), angle_deg)
    return x, y + p.HEAD_CENTER_Y


def _meridian(angle_deg: float) -> Plane:
    """Plane through the head axis and the form's equator point at a parametric angle."""
    a, b, _ = form_axes()
    x, y = on_ellipse((a, b), angle_deg)
    return Plane(math.degrees(math.atan2(y, x)))


def rib_plane(angle_deg: float) -> Plane:
    """Mid-plane of the rib at a parametric angle. A bolt rib runs parallel to the line from
    the head axis to its station hole, p.HEAD_FORM_BOSS_OFFSET clockwise of the hole."""
    if angle_deg not in p.HEAD_FORM_RIB_ANGLES:
        raise GeometryError(f"no rib at {angle_deg} deg; ribs stand at {p.HEAD_FORM_RIB_ANGLES}")
    if angle_deg not in p.HEAD_FORM_BOLT_ANGLES:
        return _meridian(angle_deg)
    x, y = station(angle_deg)
    return Plane(math.degrees(math.atan2(y - p.HEAD_CENTER_Y, x)), -p.HEAD_FORM_BOSS_OFFSET)


def rib_name(angle_deg: float) -> str:
    return f"head_form_rib_{int(angle_deg):03d}"


def ring(name: str) -> Ring:
    """The chin ring, hoop or crown ring. Each has the form's section at the face where the
    form is smaller, so the whole ring is inside the form."""
    t = p.HEAD_FORM_RING_THICKNESS
    if name == "chin":
        z = (p.HEAD_FORM_CHIN_Z, p.HEAD_FORM_CHIN_Z + t)
        return Ring(name, z, form_section(z[0]), p.HEAD_FORM_RING_WIDTH[name], True)
    if name == "hoop":
        z = (p.HEAD_FORM_HOOP_Z, p.HEAD_FORM_HOOP_Z + t)
        return Ring(name, z, form_section(z[1]), p.HEAD_FORM_RING_WIDTH[name], False)
    if name == "crown":
        z = (p.HEAD_FORM_CROWN_Z, p.HEAD_FORM_CROWN_Z + t)
        return Ring(name, z, form_section(z[1]), p.HEAD_FORM_RING_WIDTH[name], True)
    raise GeometryError(f"no ring called {name!r}")


def _edge_on(semi_axes: Point2, plane: Plane) -> float:
    """Where an ellipse about the head axis crosses a plane's mid-line."""
    return section_edge(semi_axes, plane.azimuth_deg, plane.offset)


def _form_edge(plane: Plane) -> Curve:
    """Outer edge s(z) of a slab on a plane: the form's section on the slab face further in."""
    a, b, c = form_axes()
    faces = plane.faces(p.HEAD_FORM_RIB_THICKNESS)
    return lambda z: min(section_edge((a, b), plane.azimuth_deg, w, _drop(z, c)) for w in faces)


def _inner_edge(plane: Plane, depth: float) -> Curve:
    """Inner edge s(z): section of the form shrunk by `depth`, on the mid-plane."""
    a, b, c = _shrunk(depth)
    return lambda z: section_edge((a, b), plane.azimuth_deg, plane.offset, _drop(z, c))


def _placed(shape: cq.Shape, plane: Plane) -> cq.Shape:
    """Move a solid from a plane's own frame (s along X, w along Y) to the design frame."""
    return shape.rotate(ORIGIN, Z_AXIS, plane.azimuth_deg).translate((0.0, p.HEAD_CENTER_Y, 0.0))


def _require_section(span: Range, outer: tuple[Curve, Sequence[Band]], inner: tuple[Curve, Sequence[Band]],
                     name: str) -> None:
    """Refuse an outline whose outer and inner edge come closer than MIN_SECTION."""
    count = math.ceil((span[1] - span[0]) / (EDGE_STEP / 4))
    for index in range(1, count):
        u = span[0] + (span[1] - span[0]) * index / count
        width = piecewise_value(u, *outer) - piecewise_value(u, *inner)
        if width < MIN_SECTION:
            raise GeometryError(f"{name}: only {width:.2f} mm of section at {u:.1f}")


def _slab(outline: list[Point2], faces: Range, name: str) -> cq.Shape:
    """Prism of an (s, z) outline between two slab faces, in the plane's own frame."""
    volume = polygon_area(outline) * (faces[1] - faces[0])
    return require_solid(prism_y(outline, faces), name, volume, PRISM_VOLUME_TOLERANCE * volume)


# --- ribs ----------------------------------------------------------------------------------------

def rim_notch_z() -> Range:
    """Height range of the notch that takes the wheel rim."""
    return p.HEAD_WHEEL_Z - RIM_NOTCH_PLAY, p.HEAD_WHEEL_Z + p.HEAD_WHEEL_THICKNESS + RIM_NOTCH_PLAY


def _lip_z() -> Range:
    notch = rim_notch_z()
    return notch[0] - p.HEAD_FORM_LIP[1], notch[1] + p.HEAD_FORM_LIP[1]


def _notch_back(plane: Plane) -> float:
    """Back wall of a plain rib's rim notch: the rim plus the fit gap on the slab face where
    the rim reaches further out, so the gap is kept across the whole thickness."""
    a, b = form_rim_semi_axes()
    grown = (a + p.HEAD_FORM_FIT_GAP, b + p.HEAD_FORM_FIT_GAP)
    return max(section_edge(grown, plane.azimuth_deg, w) for w in plane.faces(p.HEAD_FORM_RIB_THICKNESS))


def _rib_inner_bands(plane: Plane, is_bolt: bool) -> list[Band]:
    """Where a rib's inner edge leaves the plain 4 mm strip, bottom to top: chin seat, rim
    notch (plain ribs; a bolt rib gets the true rim cut later), lips, hoop node, crown seat."""
    t, body = p.HEAD_FORM_RING_THICKNESS, _inner_edge(plane, p.HEAD_FORM_RIB_DEPTH)
    node_depth, node_reach = HOOP_NODE
    lip_length = head.RIM_WIDTH if is_bolt else p.HEAD_FORM_LIP[0]
    lip_edge = _edge_on(form_rim_semi_axes(), plane) - lip_length
    chin_keep = _edge_on(ring("chin").outer, plane) - SEAT_KEEP
    crown_keep = _edge_on(ring("crown").outer, plane) - SEAT_KEEP
    bands = [Band((p.HEAD_FORM_CHIN_Z - CUT_MARGIN, p.HEAD_FORM_CHIN_Z + t + SEAT_PLAY), constant(chin_keep))]
    if not is_bolt:
        bands.append(Band(rim_notch_z(), constant(_notch_back(plane))))
    return [
        *bands,
        Band(_lip_z(), lambda z: min(body(z), lip_edge)),
        Band((p.HEAD_FORM_HOOP_Z - node_reach, p.HEAD_FORM_HOOP_Z + t + node_reach), lambda z: body(z) - node_depth),
        Band((p.HEAD_FORM_CROWN_Z - SEAT_PLAY, p.HEAD_FORM_CROWN_Z + t + CUT_MARGIN), constant(crown_keep)),
    ]


def _rib_outline(plane: Plane, is_bolt: bool, name: str) -> list[Point2]:
    """(s, z) outline of a rib: up the outer edge, down the inner edge."""
    span = (p.HEAD_FORM_CHIN_Z, p.HEAD_FORM_CROWN_Z + p.HEAD_FORM_RING_THICKNESS)
    hoop = ring("hoop")
    notch_floor = _edge_on(hoop.outer, plane) - HOOP_NOTCH_DEPTH
    outer = (_form_edge(plane), [Band((hoop.z[0] - SEAT_PLAY, hoop.z[1] + SEAT_PLAY), constant(notch_floor))])
    inner = (_inner_edge(plane, p.HEAD_FORM_RIB_DEPTH), _rib_inner_bands(plane, is_bolt))
    _require_section(span, outer, inner, name)
    up = piecewise_edge(span, *outer, EDGE_STEP)
    down = reversed(piecewise_edge(span, *inner, EDGE_STEP))
    return [*((s, z) for z, s in up), *((s, z) for z, s in down)]


def _boss(plane: Plane) -> cq.Shape:
    """Bolt boss in the rib plane's own frame, from the rib's clockwise face across the station
    hole. It is sheared along the rim, so its ends follow the rim and the form instead of
    standing square to the rib; all its faces are flat."""
    azimuth = plane.azimuth_deg
    w0 = plane.faces(p.HEAD_FORM_RIB_THICKNESS)[0]
    w1 = w0 + p.HEAD_FORM_BOSS_WIDTH
    rim = form_rim_semi_axes()
    shear = (section_edge(rim, azimuth, w1) - section_edge(rim, azimuth, w0)) / p.HEAD_FORM_BOSS_WIDTH
    inner = section_edge(rim, azimuth) - head.RIM_WIDTH
    a, b, c = _shrunk(BOSS_INSET)

    def outer(z: float) -> float:              # at w = 0, so that both ends stay inside the inset form
        return min(section_edge((a, b), azimuth, w, _drop(z, c)) - shear * w for w in (w0, w1))

    z0, z1 = _lip_z()
    outline = [(inner, z0), (outer(z0), z0), (outer(z1), z1), (inner, z1)]
    wire = cq.Wire.makePolygon([cq.Vector(s + shear * w0, w0, z) for s, z in outline], close=True)
    sweep = cq.Vector(shear * p.HEAD_FORM_BOSS_WIDTH, p.HEAD_FORM_BOSS_WIDTH, 0.0)
    solid = cq.Solid.extrudeLinear(cq.Face.makeFromWires(wire), sweep)
    volume = polygon_area(outline) * p.HEAD_FORM_BOSS_WIDTH
    return require_solid(solid, "bolt boss", volume, PRISM_VOLUME_TOLERANCE * volume)


def _rim_clearance() -> cq.Workplane:
    """Everything inside the rim plus the fit gap, over the height of the rib notch."""
    a, b = form_rim_semi_axes()
    z = rim_notch_z()
    prism = (cq.Workplane("XY").workplane(offset=z[0]).ellipse(a + p.HEAD_FORM_FIT_GAP, b + p.HEAD_FORM_FIT_GAP)
             .extrude(z[1] - z[0]))
    return prism.translate((0.0, p.HEAD_CENTER_Y, 0.0))


def _bolt_rib(angle_deg: float) -> cq.Shape:
    """Rib with a boss on a rim station: slab + boss, then the true rim clearance and the bolt hole."""
    plane, name = rib_plane(angle_deg), rib_name(angle_deg)
    slab = _slab(_rib_outline(plane, True, name), plane.faces(p.HEAD_FORM_RIB_THICKNESS), name)
    boss = _boss(plane)
    beside = boss.Volume() * (1.0 - p.HEAD_FORM_RIB_THICKNESS / p.HEAD_FORM_BOSS_WIDTH)
    body = require_solid(fuse_all([slab, boss], name), name, slab.Volume() + beside,
                         BOSS_FUSE_TOLERANCE * boss.Volume(), inside=cq.Compound.makeCompound([slab, boss]))
    placed = _placed(body, plane)

    notch = rim_notch_z()
    notch_volume = p.HEAD_FORM_BOSS_WIDTH * (notch[1] - notch[0]) * (head.RIM_WIDTH + p.HEAD_FORM_FIT_GAP)
    notched = require_solid(placed.cut(_rim_clearance().val()), name, placed.Volume() - notch_volume,
                            RIM_CUT_TOLERANCE * notch_volume, inside=placed)

    return _bored_for_the_screw(notched, angle_deg, name)


def _bored_for_the_screw(body: cq.Shape, angle_deg: float, name: str) -> cq.Shape:
    """Bolt hole through both lips, and a shallow pocket in the rib face under the lower lip:
    the pan head (d 5.6) reaches 2.8 mm from the hole axis, the rib face stands 2.4 mm from it."""
    x, y = station(angle_deg)
    lips = _lip_z()
    bore = rod("Z", (x, y, lips[0] - CUT_MARGIN), lips[1] - lips[0] + 2 * CUT_MARGIN, p.M3_CLEARANCE).val()
    bore_volume = math.pi * (p.M3_CLEARANCE / 2) ** 2 * 2 * p.HEAD_FORM_LIP[1]
    bored = require_solid(body.cut(bore), name, body.Volume() - bore_volume, BORE_VOLUME_TOLERANCE * bore_volume,
                          inside=body)

    relief_d, relief_extra = HEAD_RELIEF
    depth = NYLON_SCREW[1] + relief_extra
    radius, face = relief_d / 2, p.HEAD_FORM_BOSS_OFFSET - p.HEAD_FORM_RIB_THICKNESS / 2
    segment = radius ** 2 * math.acos(face / radius) - face * math.sqrt(radius ** 2 - face ** 2)
    most = segment * depth                                # if the rib covered the whole chord of the pocket
    pocket = rod("Z", (x, y, lips[0] - depth), depth, relief_d).val()
    return require_solid(bored.cut(pocket), name, bored.Volume() - RELIEF_COVER * most,
                         (1.0 - RELIEF_COVER) * most, inside=body)


def _plain_rib(angle_deg: float) -> cq.Shape:
    """Rib that clips on the rim: one prism, no booleans."""
    plane, name = rib_plane(angle_deg), rib_name(angle_deg)
    return _placed(_slab(_rib_outline(plane, False, name), plane.faces(p.HEAD_FORM_RIB_THICKNESS), name), plane)


def rib(angle_deg: float) -> cq.Workplane:
    """Meridian rib at a parametric angle of p.HEAD_FORM_RIB_ANGLES, in the design frame
    (rib_plane() refuses any other angle)."""
    solid = _bolt_rib(angle_deg) if angle_deg in p.HEAD_FORM_BOLT_ANGLES else _plain_rib(angle_deg)
    return cq.Workplane(obj=solid)


def rim_web(angle_deg: float) -> float:
    """Thinnest rib slab material outside the rim clearance: at the bottom of the rim notch, on the
    slab face where the rim reaches further out (a bolt rib's true rim cut ends there too)."""
    plane = rib_plane(angle_deg)
    return _form_edge(plane)(rim_notch_z()[0]) - _notch_back(plane)


# --- the skin between the ribs ---------------------------------------------------------------------

def skin_point(angle_deg: float, z: float) -> Point2:
    """XY (design frame) of a rib's outer edge at a height: where the cover touches the rib."""
    plane = rib_plane(angle_deg)
    s = _form_edge(plane)(z)
    turn = math.radians(plane.azimuth_deg)
    return (s * math.cos(turn) - plane.offset * math.sin(turn),
            p.HEAD_CENTER_Y + s * math.sin(turn) + plane.offset * math.cos(turn))


def facet_depths(z: float) -> dict[int, float]:
    """Depth of the flat in each bay at a height: the chord between two neighbouring ribs against
    the form's true section. Keyed by the angle of the rib at the bay's clockwise end."""
    section = form_section(z)
    angles = sorted(p.HEAD_FORM_RIB_ANGLES)
    points = [(x, y - p.HEAD_CENTER_Y) for x, y in (skin_point(angle, z) for angle in angles)]
    return {angle: chord_sagitta(section, first, second)
            for angle, first, second in zip(angles, points, [*points[1:], points[0]])}


def facet_depth(z: float) -> float:
    """Deepest flat between neighbouring ribs at a height."""
    return max(facet_depths(z).values())


# --- rings ----------------------------------------------------------------------------------------

def _ring_slot(spec: Ring, plane: Plane) -> cq.Workplane:
    """Egg-crate slot cutter for one rib or arc plane, in the design frame."""
    width, depth = p.HEAD_FORM_SLOT
    if spec.slots_outside:
        edge = _edge_on(spec.outer, plane)
        s = (edge - depth, edge + SLOT_REACH)
    else:
        edge = _edge_on(spec.inner, plane)
        s = (edge - SLOT_REACH, edge + depth)
    local = box(s, (plane.offset - width / 2, plane.offset + width / 2),
                (spec.z[0] - CUT_MARGIN, spec.z[1] + CUT_MARGIN))
    return local.rotate(ORIGIN, Z_AXIS, plane.azimuth_deg).translate((0.0, p.HEAD_CENTER_Y, 0.0))


def _slotted_ring(spec: Ring, planes: Sequence[Plane]) -> cq.Shape:
    """Flat elliptical ring with one slot per plane; the blank and the slots are checked by volume."""
    name = f"head_form_{spec.name}_ring"
    (a, b), (inner_a, inner_b), thickness = spec.outer, spec.inner, spec.z[1] - spec.z[0]
    ring_volume = math.pi * (a * b - inner_a * inner_b) * thickness
    blank = (cq.Workplane("XY").workplane(offset=spec.z[0]).ellipse(a, b).ellipse(inner_a, inner_b)
             .extrude(thickness).translate((0.0, p.HEAD_CENTER_Y, 0.0)))
    require_solid(blank, name, ring_volume, PRISM_VOLUME_TOLERANCE * ring_volume)
    slots = len(planes) * p.HEAD_FORM_SLOT[0] * p.HEAD_FORM_SLOT[1] * thickness
    slotted = cut_all(blank, [_ring_slot(spec, plane) for plane in planes])
    return require_solid(slotted, name, ring_volume - slots, SLOT_VOLUME_TOLERANCE * slots, inside=blank.val())


def _rib_planes() -> list[Plane]:
    return [rib_plane(angle) for angle in p.HEAD_FORM_RIB_ANGLES]


def _arc_planes() -> tuple[Plane, Plane]:
    """Planes of crown arc a and crown arc b (through the head axis)."""
    first, second = (_meridian(angle) for angle in CROWN_ARC_ANGLES)
    return first, second


def chin_ring() -> cq.Workplane:
    """Ring at the lower end of the ribs; its underside is the seat of the cover's hem cord."""
    return cq.Workplane(obj=_slotted_ring(ring("chin"), _rib_planes()))


def crown_ring() -> cq.Workplane:
    """Ring at the upper end of the ribs (the cap seat), with four more slots for the crown arcs."""
    arc_ends = [Plane(plane.azimuth_deg + turn) for plane in _arc_planes() for turn in (0.0, 180.0)]
    return cq.Workplane(obj=_slotted_ring(ring("crown"), [*_rib_planes(), *arc_ends]))


def hoop_halves() -> tuple[cq.Workplane, cq.Workplane]:
    """The hoop as its -X and +X halves. They meet in half-laps on the ribs at 90 and 270 deg:
    the -X half carries the lower tongues, the +X half the upper ones."""
    spec = ring("hoop")
    whole = _slotted_ring(spec, _rib_planes())
    far = spec.outer[0] + CUT_MARGIN
    y = (p.HEAD_CENTER_Y - spec.outer[1] - CUT_MARGIN, p.HEAD_CENTER_Y + spec.outer[1] + CUT_MARGIN)
    all_z = (spec.z[0] - CUT_MARGIN, spec.z[1] + CUT_MARGIN)
    middle = (spec.z[0] + spec.z[1]) / 2
    lap = HOOP_LAP / 2
    minus = cut_all(cq.Workplane(obj=whole), [box((lap, far), y, all_z), box((-lap, far), y, (middle, all_z[1]))])
    plus = cut_all(cq.Workplane(obj=whole), [box((-far, -lap), y, all_z), box((-far, lap), y, (all_z[0], middle))])
    require_hoop_halves(minus.val(), plus.val(), whole)
    return minus, plus


def geometry_box(shape: cq.Shape | cq.Workplane) -> cq.BoundBox:
    """Bounding box of the exact geometry. Shape.BoundingBox() uses a triangulation when the
    shape has one (any shape that was tessellated before), and that box can be 0.04 mm larger."""
    found = Bnd_Box()
    solid = shape.val() if isinstance(shape, cq.Workplane) else shape
    BRepBndLib.AddOptimal_s(solid.wrapped, found, False, False)
    return cq.BoundBox(found)


def require_hoop_halves(minus: cq.Shape, plus: cq.Shape, whole: cq.Shape) -> None:
    """Raise unless each half is one solid inside the whole hoop that spans from its own end
    of the hoop to the far end of the lap, and the two together hold the whole hoop."""
    lap, limit = HOOP_LAP / 2, geometry_box(whole)
    for half, tag, x_range in ((minus, "minus_x", (limit.xmin, lap)), (plus, "plus_x", (-lap, limit.xmax))):
        name = f"head_form_hoop_{tag}"
        own = geometry_box(require_single_solid(half, name))
        inside_y = limit.ymin - BOX_TOLERANCE <= own.ymin and own.ymax <= limit.ymax + BOX_TOLERANCE
        inside_z = limit.zmin - BOX_TOLERANCE <= own.zmin and own.zmax <= limit.zmax + BOX_TOLERANCE
        if abs(own.xmin - x_range[0]) > BOX_TOLERANCE or abs(own.xmax - x_range[1]) > BOX_TOLERANCE:
            raise GeometryError(f"{name}: spans x {own.xmin:.3f}..{own.xmax:.3f}, should span "
                                f"{x_range[0]:.3f}..{x_range[1]:.3f}")
        if not (inside_y and inside_z):
            raise GeometryError(f"{name}: reaches outside the hoop it was cut from")
    together = minus.Volume() + plus.Volume()
    if abs(together - whole.Volume()) > PRISM_VOLUME_TOLERANCE * whole.Volume():
        raise GeometryError(f"hoop halves hold {together:.2f} mm3, the whole hoop {whole.Volume():.2f}")


# --- crown arcs ------------------------------------------------------------------------------------

def _arc_bottom_bands(plane: Plane, foot: float, slotted_below: bool) -> list[Band]:
    """Underside of a crown arc, outside in: tabs in the crown ring slots, flat feet on the
    ring, the halving slot (arc a) and the deeper stretch at the pole."""
    crown = ring("crown")
    keep = _edge_on(crown.outer, plane) - SEAT_KEEP
    far = crown.outer[0] + CUT_MARGIN
    pole = p.HEAD_CENTER_Z + form_axes()[2]
    pole_depth, pole_reach = ARC_POLE
    bands = [Band((keep, far), constant(crown.z[0])), Band((-far, -keep), constant(crown.z[0])),
             Band((foot, keep), constant(crown.z[1])), Band((-keep, -foot), constant(crown.z[1]))]
    if slotted_below:
        bands.append(Band((-ARC_SLOT_WIDTH / 2, ARC_SLOT_WIDTH / 2), constant(pole - ARC_JOINT_DEPTH)))
    return [*bands, Band((-pole_reach, pole_reach), constant(pole - pole_depth))]


def _toggle_outline() -> list[Point2]:
    """Stem and bar of the crown toggle, left to right; the stem grows out of the arc's top edge."""
    stem, stem_height, bar, bar_height = p.HEAD_FORM_TOGGLE
    under = p.HEAD_CENTER_Z + form_axes()[2] - TOGGLE_ROOT + stem_height
    return [(-stem / 2, under), (-bar / 2, under), (-bar / 2, under + bar_height),
            (bar / 2, under + bar_height), (bar / 2, under), (stem / 2, under)]


def _arc_outline(plane: Plane, with_toggle: bool, name: str) -> list[Point2]:
    """(s, z) outline of a crown arc: along the top edge, back along the underside.
    Arc a (with the toggle) is slotted from below, arc b from above."""
    form, faces = form_axes(), plane.faces(p.HEAD_FORM_RIB_THICKNESS)
    inner = _shrunk(p.HEAD_FORM_CROWN_ARC_DEPTH)
    crown_top = ring("crown").z[1]
    end = _form_edge(plane)(crown_top)
    foot = section_edge(inner[:2], plane.azimuth_deg, plane.offset, _drop(crown_top, inner[2]))
    pole = p.HEAD_CENTER_Z + form[2]

    def top(s: float) -> float:
        return p.HEAD_CENTER_Z + min(section_height(form, plane.azimuth_deg, w, s) for w in faces)

    def underside(s: float) -> float:
        return p.HEAD_CENTER_Z + section_height(inner, plane.azimuth_deg, plane.offset, s)

    top_bands = [] if with_toggle else [Band((-ARC_SLOT_WIDTH / 2, ARC_SLOT_WIDTH / 2),
                                             constant(pole - ARC_JOINT_DEPTH))]
    bottom_bands = _arc_bottom_bands(plane, foot, with_toggle)
    _require_section((-end, end), (top, top_bands), (underside, bottom_bands), name)
    bottom = list(reversed(piecewise_edge((-end, end), underside, bottom_bands, EDGE_STEP)))
    if not with_toggle:
        return [*piecewise_edge((-end, end), top, top_bands, EDGE_STEP), *bottom]
    stem = p.HEAD_FORM_TOGGLE[0] / 2
    return [*piecewise_edge((-end, -stem), top, [], EDGE_STEP), *_toggle_outline(),
            *piecewise_edge((stem, end), top, [], EDGE_STEP), *bottom]


def crown_arcs() -> tuple[cq.Workplane, cq.Workplane]:
    """Arc a (with the crown toggle) and arc b: flat arches from the crown ring over the pole."""
    faces = Plane(0.0).faces(p.HEAD_FORM_RIB_THICKNESS)
    arcs = []
    for plane, tag in zip(_arc_planes(), ("a", "b")):
        name = f"head_form_crown_arc_{tag}"
        slab = _slab(_arc_outline(plane, tag == "a", name), faces, name)
        arcs.append(cq.Workplane(obj=_placed(slab, plane)))
    return arcs[0], arcs[1]


# --- part list -------------------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def pieces() -> tuple[Piece, ...]:
    """The eighteen printed pieces in the design frame, each with its print pose."""
    bolts = p.HEAD_FORM_BOLT_ANGLES
    built = [Piece(rib_name(angle), rib(angle).val(), rib_plane(angle).azimuth_deg, is_prism=angle not in bolts)
             for angle in p.HEAD_FORM_RIB_ANGLES]
    minus, plus = hoop_halves()
    built.append(Piece("head_form_hoop_minus_x", minus.val(), is_prism=False))
    built.append(Piece("head_form_hoop_plus_x", plus.val(), upside_down=True, is_prism=False))
    built.append(Piece("head_form_crown_ring", crown_ring().val()))
    built.append(Piece("head_form_chin_ring", chin_ring().val()))
    for arc, plane, tag in zip(crown_arcs(), _arc_planes(), ("a", "b")):
        built.append(Piece(f"head_form_crown_arc_{tag}", arc.val(), plane.azimuth_deg))
    LOG.info("head form: %d pieces, %.0f mm3", len(built), sum(piece.shape.Volume() for piece in built))
    return tuple(built)


def flat(piece: Piece) -> cq.Shape:
    """The piece as it lies on the print bed: bed face on Z = 0, one corner of its box at the origin."""
    shape = piece.shape
    if piece.slab_azimuth_deg is not None:
        shape = shape.rotate(ORIGIN, Z_AXIS, -piece.slab_azimuth_deg).rotate(ORIGIN, X_AXIS, 90.0)
    if piece.upside_down:
        shape = shape.rotate(ORIGIN, X_AXIS, 180.0)
    outline = shape.BoundingBox()
    return shape.translate((-outline.xmin, -outline.ymin, -outline.zmin))


def fasteners() -> m.Part:
    """Stand-ins for the four nylon screws (head under the lower lip) and their nuts (on the upper lip)."""
    head_d, head_h, shank_d, length = NYLON_SCREW
    nut_d, nut_h = NYLON_NUT
    low, high = _lip_z()
    solids = []
    for angle in p.HEAD_FORM_BOLT_ANGLES:
        x, y = station(angle)
        screw_head = rod("Z", (x, y, low - head_h), head_h, head_d)
        shank = rod("Z", (x, y, low - FUSE_OVERLAP), length + FUSE_OVERLAP, shank_d)
        thread = rod("Z", (x, y, high - CUT_MARGIN), nut_h + 2 * CUT_MARGIN, shank_d)
        screw = fuse_all([screw_head, shank], "head form screw")
        nut = rod("Z", (x, y, high), nut_h, nut_d).cut(thread)
        solids += [screw.val(), nut.val()]
    return m.purchased_part("head_form_fasteners", cq.Compound.makeCompound(solids), FASTENER_SET_MASS,
                            m.COLOR_METAL, note=FASTENER_NOTE)


def parts() -> list[m.Part]:
    """Head-form parts for the assembly: eighteen solid PETG prints and the purchased fastener set."""
    printed = [m.printed_part(piece.name, piece.shape, m.COLOR_SHELL, p.DENSITY_PETG, p.HEAD_FORM_FILL, "PETG",
                              PIECE_NOTE) for piece in pieces()]
    return [*printed, fasteners()]
