"""Hip guard: a light hoop fixed to the PhoneBot pelvis that keeps the turning skirt off the hip-yaw brackets.

The long skirt hangs from the torso and turns +-90 deg with it, so its narrow front and back panels can come
over either hip. A round hoop just outside the swept hip brackets, carried by two short spokes from the
pelvis centre line, lets the cloth slide over a fixed, smooth edge instead of lying on the moving brackets.

Parts (all fixed to the pelvis, none on a leg link; dimensions in cad/params.py):
  front mount  clamps on the PelvisTop front nose with the two front torso-yaw servo screws (M2.5 x 12
               countersunk, replaced by M2.5 x 14); spoke forward to the hoop
  rear mount   slides into the pocket behind the torso-yaw servo (on the PelvisBottom rear tab, under the
               PelvisTop boss); spoke backward to the hoop. Locked by one M2.5 x 10 countersunk tapping
               screw from behind through the riser into the solid rear of the PelvisTop boss (without it,
               3.85 mm of backward slide, rear_shoe_engagement(), would take it off the tab)
  ring halves  left and right half hoops, each screwed to both mount pads with M2.5 countersunk screws

What the hoop protects, and what it does not:
  * It keeps cloth off the SIDES of the hip-yaw brackets (z 289..297, r 99..101.4) at every torso yaw.
  * Only if the waist of the costume is centred on the yaw axis and its inner surface stays at least
    p.CLOTH_MIN_GAP (1 mm, so r 102.4) outside the hoop from z 289 up to z 299 (skirt AND belt / bodice).
    concept/costume.py draws such a waist (SKIRT_RINGS[0], BODICE_SECTIONS[0] and [1]): near-round, a 215 mm
    rounded square for the bodice and belt and a superellipse for the skirt; the jacket starts above it.
  * It does not cover the bracket tops (z 296.3): cloth that comes in above the hoop top can still reach them.
  * It does not reach the hip roll / pitch joints or the lower bracket arm (z 190..255): a skirt that hangs
    at r 101..127 touches the thigh and the knee servo in walking. Accept that contact, or shorten and widen
    the skirt.
  * Leg poses with the shank above horizontal (|flexion - knee| > SHANK_RULE_DEG, e.g. knee folded forward
    at moderate flexion) reach the hoop front inside the mechanical joint ranges: the simulation must either
    forbid them or carry the guard as collision geometry on the fixed pelvis link (see guard_contacts()).

Leg clearance is checked on the real link geometry: the left-leg solids of the cached PhoneBot groups are
sampled on their surfaces, moved through hip yaw / roll / pitch (and the knee) and measured against the
guard's clearance primitives (an annulus and boxes that contain every guard solid); posed_link_shape() gives
the same poses as exact solids for OCC cross-checks.
"""
from __future__ import annotations

import logging
import math
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
from types import MappingProxyType

import cadquery as cq
import numpy as np
from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
from OCP.gp import gp_Dir, gp_Pln, gp_Pnt

from cad import model as m, params as p
from cad.base import load_group
from cad.solid import GeometryError, as_shape, box, fuse_all, require_single_solid

LOG = logging.getLogger(__name__)

# Dimensions live in cad/params.py. These three names are also read from this module by the costume code
# (costume/body.py), so they stay importable here; they are the same objects, not copies.
HIP_GUARD_RING_R = p.HIP_GUARD_RING_R
HIP_GUARD_RING_Z = p.HIP_GUARD_RING_Z
MEASURED_HIP_BRACKET_BOX = p.MEASURED_HIP_BRACKET_BOX
HIP_GUARD_ASSEMBLY = (
    "lift the upper body off the torso-yaw horn: the two front torso-yaw servo screws lie under TorsoBase, "
    "the battery and the deck at every torso yaw",
    "check on the robot that those two screws are M2.5 countersunk machine screws into the servo case and that "
    "the M2.5 x 14 replacements still engage the full thread (the tip ends 1.2 mm shallower)",
    "slide the rear mount from behind into the pocket behind the torso-yaw servo",
    "lock the rear mount: the PelvisTop printed from out/printables (phonebot_pelvis_top) has the 2.1 mm pilot, "
    "6 mm deep from the boss rear face at x 0, z 286; on a PelvisTop printed from the PhoneBot files, drill it "
    "there (2.1 mm, 6 mm deep, centre-punched through the 2.7 mm riser hole). Fit "
    f"{p.HIP_GUARD_LOCK_SCREW} from behind; stop when the head is flush (it draws "
    "the pad 0.2 mm onto the boss)",
    "take out the two front screws, lay the front mount on the nose and refit them through the jaw "
    f"as {p.HIP_GUARD_FRONT_SCREW}",
    "bring each half hoop in sideways at hoop height (tabs slide under the pads)",
    f"fit 4 x {p.HIP_GUARD_TAB_SCREW} from below into the pads",
    "refit the upper body",
)


DEG = math.pi / 180.0
HALF_TURN = 180.0
VOLUME_TOLERANCE = 1e-6                      # relative: a cut must remove material, a box keeps its own volume
OUTLINE_TOLERANCE = 1e-3                     # mm: a fused body spans exactly the boxes of its pieces
LEFT, RIGHT = 1, -1
LEG_LINKS = ("yaw", "roll", "thigh", "shank")
# joints that move each link, from the knee outward (the serial chain yaw -> roll -> pitch -> knee)
LINK_JOINTS = MappingProxyType({"yaw": ("yaw",), "roll": ("roll", "yaw"), "thigh": ("pitch", "roll", "yaw"),
                                "shank": ("knee", "pitch", "roll", "yaw")})
JOINT_LINES = MappingProxyType({   # joint -> (axis letter, a point on the axis)
    "knee": ("x", (0.0, *p.KNEE_AXIS)), "pitch": ("x", (0.0, *p.HIP_PITCH_AXIS)),
    "roll": ("y", (p.HIP_ROLL_AXIS[0], 0.0, p.HIP_ROLL_AXIS[1])), "yaw": ("z", (*p.HIP_YAW_AXIS, 0.0)),
})
AXIS_VECTORS = MappingProxyType({"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)})
Range = tuple[float, float]
Point3 = tuple[float, float, float]
Pose = tuple[float, float, float, float]     # hip yaw, hip roll, hip flexion, knee (deg)


@dataclass(frozen=True)
class Sweep:
    """Joint ranges of one leg (deg) and the clearance the guard must keep over them (mm).

    Flexion > 0 swings the knee forward; the knee folds the shank backward (> 0). With `shank_limit_deg`
    set, poses whose shank points above horizontal (|flexion - knee| greater than it) are left out."""
    name: str
    yaw: tuple[float, float, float]          # low, high, step
    roll: tuple[float, float, float]
    flex: tuple[float, float, float]
    knee: tuple[float, float, float]
    margin_mm: float
    shank_limit_deg: float | None = p.SHANK_RULE_DEG
    reason: str = ""


SWEEPS = MappingProxyType({
    "hip_yaw_full": Sweep("hip_yaw_full", (-90, 90, 2), (0, 0, 1), (0, 0, 1), (0, 0, 1), 4.0,
                          reason="mechanical hip-yaw limit (paper Table II); the HipBracket alone moves"),
    "walk": Sweep("walk", (-30, 30, 10), (-25, 25, 12.5), (-45, 60, 15), (0, 90, 30), 4.0,
                  reason="assumed walking and turning envelope (|v| <= 0.5 m/s, |w| <= 1 rad/s)"),
    "crouch_recovery": Sweep("crouch_recovery", (-15, 15, 15), (-15, 15, 15), (0, 123, 6), (0, 90, 15), 4.0,
                             reason="stand-up from sitting / prone: full extended hip flexion, knee folded"),
    "hip_roll_full": Sweep("hip_roll_full", (-30, 30, 30), (-90, 90, 10), (0, 0, 1), (0, 0, 1), 4.0,
                           reason="mechanical hip-roll limit, leg straight"),
    "hip_pitch_full": Sweep("hip_pitch_full", (0, 0, 1), (0, 0, 1), (-90, 123, 6), (0, 90, 15), 4.0,
                            reason="mechanical hip-pitch limit (J3 -90..123), shank at or below horizontal"),
})
# Inside the mechanical ranges but NOT covered by the guard: the knee both ways (paper: -90..90) with no shank
# rule. Poses here reach the hoop front; every one of them has the shank above horizontal.
SHANK_RULE_SWEEP = Sweep("pitch_knee_mechanical", (0, 0, 1), (0, 0, 1), (-90, 123, 6), (-90, 90, 15), 4.0,
                         shank_limit_deg=None, reason="mechanical hip pitch and knee, no shank rule")


# ---------------------------------------------------------------------------------------------------------------
# Kernel helpers (every boolean that matters is checked: kernel trap in this project)
# ---------------------------------------------------------------------------------------------------------------
def _outlines_overlap(a: cq.BoundBox, b: cq.BoundBox) -> bool:
    return not (a.xmax <= b.xmin or b.xmax <= a.xmin or a.ymax <= b.ymin or b.ymax <= a.ymin
                or a.zmax <= b.zmin or b.zmax <= a.zmin)


def common_volume(a: cq.Shape, b: cq.Shape) -> float:
    """Volume (mm^3) the two shapes share; 0 when their boxes do not overlap. An invalid result raises."""
    if not _outlines_overlap(a.BoundingBox(), b.BoundingBox()):
        return 0.0
    shared = a.intersect(b)
    if not shared.isValid():
        raise GeometryError("common of two shapes came out invalid")
    return shared.Volume()


def fuse_checked(pieces: Sequence[cq.Workplane | cq.Shape], name: str) -> cq.Shape:
    """fuse_all, then insist that the volume lies between the largest piece and the sum of the pieces and that
    the body spans exactly the pieces' outline (a wrong solid from the kernel fails one of the two)."""
    shapes = [as_shape(piece) for piece in pieces]
    body = as_shape(fuse_all(shapes, name))
    volumes = [shape.Volume() for shape in shapes]
    if not max(volumes) * (1 - VOLUME_TOLERANCE) <= body.Volume() <= sum(volumes) * (1 + VOLUME_TOLERANCE):
        raise GeometryError(f"{name}: fused volume {body.Volume():.1f} outside {max(volumes):.1f}..{sum(volumes):.1f}")
    outlines = [shape.BoundingBox() for shape in shapes]
    expected = (min(o.xmin for o in outlines), max(o.xmax for o in outlines), min(o.ymin for o in outlines),
                max(o.ymax for o in outlines), min(o.zmin for o in outlines), max(o.zmax for o in outlines))
    found = body.BoundingBox()
    if not np.allclose((found.xmin, found.xmax, found.ymin, found.ymax, found.zmin, found.zmax), expected,
                       atol=OUTLINE_TOLERANCE):
        raise GeometryError(f"{name}: fused outline differs from its pieces")
    return body


def cut_checked(body: cq.Workplane | cq.Shape, cutters: Sequence[cq.Shape], name: str) -> cq.Shape:
    """Subtract each cutter and insist that every cut removes material and keeps one valid solid."""
    shape = as_shape(body)
    for index, cutter in enumerate(cutters):
        before = shape.Volume()
        shape = require_single_solid(shape.cut(cutter).clean(), name)
        removed = before - shape.Volume()
        if removed <= before * VOLUME_TOLERANCE or removed > cutter.Volume() * (1 + VOLUME_TOLERANCE):
            raise GeometryError(f"{name}: cutter {index} removed {removed:.3f} mm3 of {cutter.Volume():.3f}")
    return shape


# ---------------------------------------------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------------------------------------------
def ring_profile() -> cq.Workplane:
    """(r, z) profile of the hoop on the XZ plane: flat bottom with an outer chamfer, full-round top."""
    r_in, r_out = p.HIP_GUARD_RING_R
    z_low, z_top = p.HIP_GUARD_RING_Z
    half = (r_out - r_in) / 2.0
    if half <= 0 or z_top - z_low <= 2 * half + p.HIP_GUARD_RING_CHAMFER:
        raise GeometryError(f"hoop profile does not close: radii {p.HIP_GUARD_RING_R}, heights {p.HIP_GUARD_RING_Z}")
    return (cq.Workplane("XZ").moveTo(r_in, z_low).lineTo(r_out - p.HIP_GUARD_RING_CHAMFER, z_low)
            .lineTo(r_out, z_low + p.HIP_GUARD_RING_CHAMFER).lineTo(r_out, z_top - half)
            .threePointArc((r_in + half, z_top), (r_in, z_top - half)).close())


def _half_hoop(side: int) -> cq.Shape:
    """Revolved half of the hoop on the +X (side 1) or -X (side -1) side of the centre line."""
    swept = as_shape(ring_profile().revolve(HALF_TURN, (0, 0, 0), (0, 1, 0)))
    toward_plus_y = swept.BoundingBox().ymax > -swept.BoundingBox().ymin
    turn = -90.0 if toward_plus_y == (side == LEFT) else 90.0
    turned = swept.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), turn)
    outline = turned.BoundingBox()
    if (outline.xmin < -1e-3) if side == LEFT else (outline.xmax > 1e-3):
        raise GeometryError(f"half hoop on side {side} came out on the wrong side: x {outline.xmin}..{outline.xmax}")
    return turned


def tab_boxes(side: int) -> list[p.Box]:
    """The two end tabs of one ring half (front, rear)."""
    x0, x1 = (p.HIP_GUARD_TAB_X if side == LEFT else (-p.HIP_GUARD_TAB_X[1], -p.HIP_GUARD_TAB_X[0]))
    y0, y1 = p.HIP_GUARD_TAB_ABS_Y
    return [p.Box(x=(x0, x1), y=(-y1, -y0), z=p.HIP_GUARD_TAB_Z), p.Box(x=(x0, x1), y=(y0, y1), z=p.HIP_GUARD_TAB_Z)]


def _box_solid(spec: p.Box) -> cq.Workplane:
    return box(spec.x, spec.y, spec.z)


def _countersunk_hole(x: float, y: float, face_z: float, depth: float, downward: bool) -> cq.Shape:
    """Clearance hole for an M2.5 flat head whose head sits flush with the face at `face_z`;
    the hole runs `depth` into the part (down from the face if `downward`)."""
    return _countersunk_bore(cq.Vector(x, y, face_z), cq.Vector(0, 0, -1 if downward else 1), depth)


def _countersunk_bore(face: cq.Vector, direction: cq.Vector, depth: float) -> cq.Shape:
    """Clearance hole for an M2.5 flat head flush with the face at `face`, running `depth` along `direction`."""
    start = face - direction * 1.0
    bore = cq.Solid.makeCylinder(p.M25_CLEARANCE / 2, depth + 2.0, start, direction)
    cone_depth = p.HIP_GUARD_CSK_RADIUS - p.M25_CLEARANCE / 2
    cone = cq.Solid.makeCone(p.HIP_GUARD_CSK_RADIUS + 1.0, p.M25_CLEARANCE / 2, cone_depth + 1.0, start, direction)
    return bore.fuse(cone).clean()


def ring_half(side: int) -> cq.Shape:
    """One half hoop with its two end tabs; countersunk screw holes from below in the tabs."""
    if side not in (LEFT, RIGHT):
        raise GeometryError(f"side must be {LEFT} or {RIGHT}, got {side}")
    pieces = [_half_hoop(side), *(_box_solid(tab) for tab in tab_boxes(side))]
    body = fuse_checked(pieces, f"ring_half_{side}")
    tab_height = p.HIP_GUARD_TAB_Z[1] - p.HIP_GUARD_TAB_Z[0]
    holes = [_countersunk_hole(side * p.HIP_GUARD_PAD_HOLE_X[end], sign * p.HIP_GUARD_PAD_HOLE_ABS_Y,
                               p.HIP_GUARD_TAB_Z[0], tab_height, downward=False)
             for end, sign in (("front", -1), ("rear", 1))]
    return cut_checked(body, holes, f"ring_half_{side}")


def _pilot(x: float, y: float) -> cq.Shape:
    diameter, depth = p.HIP_GUARD_PILOT
    return cq.Solid.makeCylinder(diameter / 2, depth + 1.0, cq.Vector(x, y, p.HIP_GUARD_TAB_Z[1] - 1.0),
                                 cq.Vector(0, 0, 1))


def front_mount_boxes() -> list[p.Box]:
    return [p.HIP_GUARD_JAW, p.HIP_GUARD_FRONT_SPOKE, p.HIP_GUARD_FRONT_PAD]


def front_mount() -> cq.Shape:
    """Jaw on the PelvisTop nose (two countersunk screws into the torso-yaw servo), spoke and pad."""
    body = fuse_checked([_box_solid(spec) for spec in front_mount_boxes()], "hip_guard_front_mount")
    jaw_height = p.HIP_GUARD_JAW.z[1] - p.HIP_GUARD_JAW.z[0]
    cutters = [_countersunk_hole(x, y, p.HIP_GUARD_JAW.z[1], jaw_height, downward=True)
               for x, y in p.MEASURED_TORSO_YAW_FRONT_SCREWS]
    hole_x = p.HIP_GUARD_PAD_HOLE_X["front"]
    pilots = [_pilot(x, -p.HIP_GUARD_PAD_HOLE_ABS_Y) for x in (-hole_x, hole_x)]
    return cut_checked(body, [*cutters, *pilots], "hip_guard_front_mount")


def rear_mount_boxes() -> list[p.Box]:
    half = p.HIP_GUARD_REAR_HALF_WIDTH
    return [p.Box(x=(-half, half), y=y, z=z) for y, z in p.HIP_GUARD_REAR_PROFILE.values()]


def rear_mount() -> cq.Shape:
    """Shoe in the pocket behind the torso-yaw servo, riser behind the boss, spoke and pad."""
    body = fuse_checked([_box_solid(spec) for spec in rear_mount_boxes()], "hip_guard_rear_mount")
    hole_x = p.HIP_GUARD_PAD_HOLE_X["rear"]
    pilots = [_pilot(x, p.HIP_GUARD_PAD_HOLE_ABS_Y) for x in (-hole_x, hole_x)]
    return cut_checked(body, [*pilots, lock_hole()], "hip_guard_rear_mount")


def lock_hole() -> cq.Shape:
    """Countersunk clearance hole for the lock screw: from the riser's rear face forward through riser and pad."""
    face_y = p.HIP_GUARD_RISER_Y[1]
    depth = face_y - p.HIP_GUARD_LOCK_PAD_Y[0]
    return _countersunk_bore(cq.Vector(0.0, face_y, p.HIP_GUARD_LOCK_Z), cq.Vector(0, -1, 0), depth)


def lock_pilot() -> cq.Shape:
    """Blind pilot of the lock screw in the PelvisTop boss: from the boss rear face forward on the lock axis."""
    diameter, depth = p.PELVIS_TOP_LOCK_PILOT
    face_y = p.MEASURED_PELVIS_BOSS_RADIUS
    return cq.Solid.makeCylinder(diameter / 2, depth + 1.0, cq.Vector(0.0, face_y + 1.0, p.HIP_GUARD_LOCK_Z),
                                 cq.Vector(0, -1, 0))


def rear_shoe_engagement() -> float:
    """How far (mm) the rear shoe would have to slide backward before its bottom plate leaves the PelvisBottom
    rear tab. The lock screw (lock_hole()) stops that slide; this is the travel it guards."""
    return p.MEASURED_PELVIS_BOTTOM_REAR_END_Y - p.HIP_GUARD_REAR_PROFILE["bottom_plate"][0][0]


# ---------------------------------------------------------------------------------------------------------------
# Parts and mass
# ---------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Piece:
    """A printed piece: name, material, density (g/mm^3), effective fill, how it lies on the bed (a turn
    about a design axis in deg that brings it into print orientation, bed = lowest point, then a turn about
    the bed normal)."""
    name: str
    material: str
    density: float
    fill: float
    print_turn: tuple[str, float]
    orientation: str
    bed_turn_deg: float = 0.0


_RING_ORIENTATION = "flat on its bottom face (tabs on the bed), laid diagonally: 173 x 173 mm"
PIECES = MappingProxyType({
    "hip_guard_ring_left": Piece("hip_guard_ring_left", "LW-PLA", p.DENSITY_LW_PLA, p.HIP_GUARD_RING_FILL,
                                 ("x", 0.0), _RING_ORIENTATION, p.HIP_GUARD_RING_BED_TURN_DEG),
    "hip_guard_ring_right": Piece("hip_guard_ring_right", "LW-PLA", p.DENSITY_LW_PLA, p.HIP_GUARD_RING_FILL,
                                  ("x", 0.0), _RING_ORIENTATION, p.HIP_GUARD_RING_BED_TURN_DEG),
    "hip_guard_front_mount": Piece("hip_guard_front_mount", "PLA", p.DENSITY_PLA, p.PRINT_FILL_FACTOR,
                                   ("x", 180.0), "upside down: jaw, spoke and pad tops share z 297.75"),
    "hip_guard_rear_mount": Piece("hip_guard_rear_mount", "PLA", p.DENSITY_PLA, p.PRINT_FILL_FACTOR,
                                  ("y", 90.0), "on its side (x = -6 face): it is one extruded (y, z) profile"),
})
NOTES = MappingProxyType({
    "hip_guard_front_mount": ("lies on the PelvisTop nose; the two front torso-yaw servo screws (M2.5 x 12 "
                              f"countersunk) come out and go back through the jaw as {p.HIP_GUARD_FRONT_SCREW}; "
                              "the upper body must be off to reach them"),
    "hip_guard_rear_mount": ("slid from behind into the pocket behind the torso-yaw servo: rests on the "
                             "PelvisBottom rear tab, the PelvisTop boss above it; locked by "
                             f"1 x {p.HIP_GUARD_LOCK_SCREW} from behind through the riser into the boss"),
    "hip_guard_ring_left": f"2 x {p.HIP_GUARD_TAB_SCREW} from below into the mount pads",
    "hip_guard_ring_right": f"2 x {p.HIP_GUARD_TAB_SCREW} from below into the mount pads",
})


@lru_cache(maxsize=1)
def guard_shapes() -> MappingProxyType:
    """Every guard solid by part name (built once)."""
    return MappingProxyType({"hip_guard_ring_left": ring_half(LEFT), "hip_guard_ring_right": ring_half(RIGHT),
                             "hip_guard_front_mount": front_mount(), "hip_guard_rear_mount": rear_mount()})


def piece_mass(name: str) -> float:
    """Solid volume x density x effective fill (g)."""
    piece = PIECES[name]
    return guard_shapes()[name].Volume() * piece.density * piece.fill


def screw_masses() -> tuple[tuple[str, float, Point3], ...]:
    """(name, mass g, centre mm) of every screw the guard adds; the two front screws replace existing ones.
    The four tab screws go up from the tab bottoms into the pad pilots; the lock screw runs forward into the boss."""
    centre_z = p.HIP_GUARD_TAB_Z[0] + p.HIP_GUARD_TAB_SCREW_LENGTH / 2
    tab = tuple((f"tab_{end}_{'left' if side == LEFT else 'right'}", p.HIP_GUARD_SCREW_MASS,
                 (side * p.HIP_GUARD_PAD_HOLE_X[end], sign * p.HIP_GUARD_PAD_HOLE_ABS_Y, centre_z))
                for end, sign in (("front", -1), ("rear", 1)) for side in (LEFT, RIGHT))
    lock_y = p.HIP_GUARD_RISER_Y[1] - p.HIP_GUARD_LOCK_SCREW_LENGTH / 2
    return (*tab, ("rear_lock", p.HIP_GUARD_SCREW_MASS, (0.0, lock_y, p.HIP_GUARD_LOCK_Z)))


def total_mass() -> float:
    """Printed pieces plus every screw the guard adds (g); the two front screws replace existing ones."""
    return sum(piece_mass(name) for name in PIECES) + sum(mass for _, mass, _ in screw_masses())


def parts() -> list[m.Part]:
    """The guard as project parts. They belong to the fixed lower body (pelvis link in the simulation)."""
    shapes = guard_shapes()
    return [m.printed_part(name, shapes[name], m.COLOR_NEW_ACCENT, piece.density, piece.fill, piece.material,
                           f"{NOTES[name]}; print {piece.orientation}")
            for name, piece in PIECES.items()]


def clearance_boxes() -> list[p.Box]:
    """Boxes that, with the hoop annulus, contain every guard solid (holes only remove material)."""
    return [*front_mount_boxes(), *rear_mount_boxes(), *tab_boxes(LEFT), *tab_boxes(RIGHT)]


def clearance_solids() -> list[cq.Shape]:
    """The clearance primitives as solids: the full hoop annulus and every box (for containment checks)."""
    r_in, r_out = p.HIP_GUARD_RING_R
    z_low, z_top = p.HIP_GUARD_RING_Z
    annulus = (cq.Workplane("XY").workplane(offset=z_low).circle(r_out).circle(r_in).extrude(z_top - z_low))
    return [as_shape(annulus), *(as_shape(_box_solid(spec)) for spec in clearance_boxes())]


def guard_distance(points: np.ndarray) -> np.ndarray:
    """Distance (mm) from each point to the guard's clearance primitives; 0 inside them."""
    points = np.asarray(points, dtype=float).reshape(-1, 3)
    radius = np.hypot(points[:, 0], points[:, 1])
    out_r = np.maximum(np.maximum(p.HIP_GUARD_RING_R[0] - radius, radius - p.HIP_GUARD_RING_R[1]), 0.0)
    out_z = np.maximum(np.maximum(p.HIP_GUARD_RING_Z[0] - points[:, 2], points[:, 2] - p.HIP_GUARD_RING_Z[1]), 0.0)
    to_boxes = [np.linalg.norm(np.maximum(np.maximum(np.array([s.x[0], s.y[0], s.z[0]]) - points,
                                                     points - np.array([s.x[1], s.y[1], s.z[1]])), 0.0), axis=1)
                for s in clearance_boxes()]
    return np.min([np.hypot(out_r, out_z), *to_boxes], axis=0)


# ---------------------------------------------------------------------------------------------------------------
# Leg geometry and sweep
# ---------------------------------------------------------------------------------------------------------------
def _fill_triangles(corners: np.ndarray, count: int) -> np.ndarray:
    """Barycentric grid of `count` steps on each triangle (corners: triangles x 3 x 3)."""
    a, b = np.meshgrid(np.arange(count + 1), np.arange(count + 1), indexing="ij")
    keep = a + b <= count
    weights = np.stack([a[keep], b[keep], count - a[keep] - b[keep]], axis=1) / count
    return np.einsum("wk,tkc->twc", weights, corners).reshape(-1, 3)


def surface_samples(shape: cq.Shape, spacing: float = p.LEG_SAMPLE_SPACING) -> np.ndarray:
    """Points on the surface of a shape, no two neighbours farther apart than `spacing` along a triangle.

    The mesh is made on a copy: a triangulation stored on the shape itself (often a cached part shared by
    the whole session) would make every later BoundingBox() of it, or of a shape cut from it, use the mesh."""
    if spacing <= 0:
        raise ValueError(f"sample spacing must be positive, got {spacing}")
    vertices, triangles = shape.copy().tessellate(spacing / 10.0, 0.3)
    if not triangles:
        return np.empty((0, 3))
    corners = np.array([[v.x, v.y, v.z] for v in vertices])[np.array(triangles)]
    edges = np.linalg.norm(corners - np.roll(corners, 1, axis=1), axis=2).max(axis=1)
    splits = np.maximum(np.ceil(edges / spacing).astype(int), 1)
    return np.vstack([corners.reshape(-1, 3),
                      *(_fill_triangles(corners[splits == count], int(count)) for count in np.unique(splits))])


def thin(points: np.ndarray, cell: float = p.LEG_SAMPLE_CELL) -> np.ndarray:
    """Keep one point per cubic cell (the first one found)."""
    if len(points) == 0:
        return points
    _, keep = np.unique(np.floor(points / cell).astype(np.int64), axis=0, return_index=True)
    return points[np.sort(keep)]


def _inside(point: cq.Vector, outline: cq.BoundBox, play: float) -> bool:
    return (outline.xmin - play <= point.x <= outline.xmax + play and outline.ymin - play <= point.y
            <= outline.ymax + play and outline.zmin - play <= point.z <= outline.zmax + play)


def link_of_main(solid: cq.Shape) -> str:
    """Leg link of a main solid of the left leg from where it sits ('fixed' for the pelvis)."""
    outline, centre = solid.BoundingBox(), solid.Center()
    if outline.zmin >= p.LEG_FIXED_MIN_Z:
        return "fixed"
    if outline.zmax > p.LEG_FIXED_MIN_Z:
        return "yaw"
    if centre.z > p.LEG_ROLL_LINK_Z:
        return "roll"
    return "thigh" if centre.z > p.LEG_THIGH_MIN_Z else "shank"


def _box_volume(solid: cq.Shape) -> float:
    outline = solid.BoundingBox()
    return outline.xlen * outline.ylen * outline.zlen


def _left_leg_solids() -> list[cq.Shape]:
    solids = [solid for group in ("printed", "servo", "fastener") for solid in load_group(group).Solids()]
    return [solid for solid in solids if solid.Center().x > 1.0]


def _link_of(solid: cq.Shape, mains: Sequence[tuple[str, cq.BoundBox]]) -> str:
    """A main solid by its height; a small one moves with the main solid with the smallest box around it."""
    if solid.Volume() >= p.LEG_MAIN_MIN_VOLUME:
        return link_of_main(solid)
    centre = solid.Center()
    return next((name for name, outline in mains if _inside(centre, outline, p.LEG_JOIN_PLAY)), link_of_main(solid))


@lru_cache(maxsize=1)
def leg_link_solids() -> MappingProxyType:
    """Solids of the left leg by moving link ('yaw', 'roll', 'thigh', 'shank') in the straight-leg pose."""
    solids = _left_leg_solids()
    mains = sorted((s for s in solids if s.Volume() >= p.LEG_MAIN_MIN_VOLUME), key=_box_volume)
    outlines = [(link_of_main(s), s.BoundingBox()) for s in mains]
    linked = [(_link_of(solid, outlines), solid) for solid in solids]
    links = MappingProxyType({name: tuple(s for link, s in linked if link == name) for name in LEG_LINKS})
    if any(not found for found in links.values()):
        raise GeometryError(f"a leg link has no geometry: { {k: len(v) for k, v in links.items()} }")
    return links


@lru_cache(maxsize=1)
def leg_link_points() -> MappingProxyType:
    """Surface samples of the left leg by link in the straight-leg pose."""
    links = MappingProxyType({link: thin(np.vstack([surface_samples(solid) for solid in solids]))
                              for link, solids in leg_link_solids().items()})
    LOG.info("leg samples per link: %s", {link: len(points) for link, points in links.items()})
    return links


def turn_points(points: np.ndarray, axis: str, centre: Sequence[float], angle_deg: float) -> np.ndarray:
    """Rotate points (right hand) about a line parallel to X, Y or Z through `centre` (3 coordinates)."""
    c, s = math.cos(angle_deg * DEG), math.sin(angle_deg * DEG)
    first, second = {"x": (1, 2), "y": (2, 0), "z": (0, 1)}[axis]
    u, v = points[:, first] - centre[first], points[:, second] - centre[second]
    turned = {first: centre[first] + c * u - s * v, second: centre[second] + s * u + c * v}
    return np.column_stack([turned.get(index, points[:, index]) for index in range(3)])


def _joint_angles(pose: Pose) -> dict[str, float]:
    yaw, roll, flex, knee = pose
    return {"knee": knee, "pitch": -flex, "roll": roll, "yaw": yaw}


def posed_leg(links: Mapping[str, np.ndarray], yaw: float, roll: float, flex: float, knee: float) -> np.ndarray:
    """Left-leg samples in a pose (deg): knee folds backward (> 0), flexion swings the knee forward (> 0),
    roll about the Y axis through the hip-roll joint, yaw about the hip-yaw axis."""
    angles = _joint_angles((yaw, roll, flex, knee))

    def moved(link: str) -> np.ndarray:
        points = links[link]
        for joint in LINK_JOINTS[link]:
            axis, centre = JOINT_LINES[joint]
            points = turn_points(points, axis, centre, angles[joint])
        return points
    return np.vstack([moved(link) for link in LEG_LINKS])


def posed_link_shape(link: str, pose: Pose) -> cq.Shape:
    """The exact solids of one left-leg link in a pose, as one compound (for OCC distance checks)."""
    angles = _joint_angles(pose)
    shape: cq.Shape = cq.Compound.makeCompound(list(leg_link_solids()[link]))
    for joint in LINK_JOINTS[link]:
        axis, centre = JOINT_LINES[joint]
        start = cq.Vector(*centre)
        shape = shape.rotate(start, start + cq.Vector(*AXIS_VECTORS[axis]), angles[joint])
    return shape


def joint_steps(low: float, high: float, step: float) -> list[float]:
    """Joint angles from `low` to `high` in `step`s, always ending on `high`."""
    if high < low or step <= 0:
        raise ValueError(f"bad joint range: {low}..{high} step {step}")
    count = int(math.floor((high - low) / step + 1e-9))
    values = [low + i * step for i in range(count + 1)]
    return values if math.isclose(values[-1], high) else [*values, high]


def shank_above_horizontal(pose: Pose, limit_deg: float = p.SHANK_RULE_DEG) -> bool:
    """True when the shank points above horizontal (|flexion - knee| over the limit)."""
    return abs(pose[2] - pose[3]) > limit_deg


def poses(sweep: Sweep) -> Iterator[Pose]:
    """Every (yaw, roll, flexion, knee) of a sweep, without poses whose shank points above horizontal."""
    for pose in product(joint_steps(*sweep.yaw), joint_steps(*sweep.roll), joint_steps(*sweep.flex),
                        joint_steps(*sweep.knee)):
        if sweep.shank_limit_deg is None or not shank_above_horizontal(pose, sweep.shank_limit_deg):
            yield pose


def near_guard(points: np.ndarray) -> np.ndarray:
    """Mask of the points that may lie within p.LEG_FAR_FROM_GUARD of the guard; the others lie farther."""
    radius = np.hypot(points[:, 0], points[:, 1])
    lateral = (radius >= p.LEG_NEAR_GUARD["r_min"]) | (np.abs(points[:, 0]) <= p.LEG_NEAR_GUARD["abs_x_max"])
    return (points[:, 2] >= p.LEG_NEAR_GUARD["z_min"]) & lateral


def _pose_gaps(sweep: Sweep, links: Mapping[str, np.ndarray]) -> Iterator[tuple[float, Pose]]:
    """(gap capped at p.LEG_FAR_FROM_GUARD, pose) for every pose of the sweep."""
    for pose in poses(sweep):
        leg = posed_leg(links, *pose)
        close = leg[near_guard(leg)]
        yield (float(guard_distance(close).min()) if len(close) else p.LEG_FAR_FROM_GUARD), pose


def leg_clearance(sweep: Sweep, links: Mapping[str, np.ndarray] | None = None) -> tuple[float, Pose]:
    """Smallest distance (mm) between the swept leg and the guard, capped at p.LEG_FAR_FROM_GUARD, and the pose
    where it occurs. The guard is mirror-symmetric about x = 0 and the ranges are symmetric, so the left leg
    stands for both legs."""
    links = leg_link_points() if links is None else links
    return min(_pose_gaps(sweep, links), key=lambda found: found[0], default=(p.LEG_FAR_FROM_GUARD, (0.0,) * 4))


def guard_contacts(sweep: Sweep, links: Mapping[str, np.ndarray] | None = None) -> tuple[tuple[float, Pose], ...]:
    """Every (gap, pose) of the sweep that comes closer to the guard than the sweep's margin."""
    links = leg_link_points() if links is None else links
    return tuple(found for found in _pose_gaps(sweep, links) if found[0] < sweep.margin_mm)


def _band_reach(leg: np.ndarray, bands: Sequence[Range]) -> list[float]:
    radius = np.hypot(leg[:, 0], leg[:, 1])
    return [float(radius[(leg[:, 2] >= low) & (leg[:, 2] < high)].max(initial=0.0)) for low, high in bands]


def swept_radius_by_band(sweep: Sweep, bands: Sequence[Range]) -> dict[Range, float]:
    """Largest distance from the torso-yaw axis that the leg reaches in each height band (both legs)."""
    links = leg_link_points()
    reach = np.max([_band_reach(posed_leg(links, *pose), bands) for pose in poses(sweep)], axis=0)
    return {band: float(value) for band, value in zip(bands, reach)}


# ---------------------------------------------------------------------------------------------------------------
# Cloth
# ---------------------------------------------------------------------------------------------------------------
def section_radii(shape: cq.Shape, z: float, samples_per_edge: int = p.CLOTH_EDGE_SAMPLES) -> np.ndarray:
    """Distances from the torso-yaw axis of points along the outline of the shape's section at height z."""
    section = BRepAlgoAPI_Section(shape.wrapped, gp_Pln(gp_Pnt(0.0, 0.0, z), gp_Dir(0.0, 0.0, 1.0)), False)
    section.ComputePCurveOn1(True)
    section.Build()
    if not section.IsDone():
        raise GeometryError(f"section at z {z} did not finish")
    edges = cq.Shape.cast(section.Shape()).Edges()
    points = [edge.positionAt(t) for edge in edges for t in np.linspace(0.0, 1.0, samples_per_edge)]
    return np.array([math.hypot(point.x, point.y) for point in points])


def cloth_clearance(cloth: cq.Shape, heights: Sequence[float]) -> float:
    """How far (mm) the cloth's inner surface stays outside the hoop at the given heights. The hoop is round
    and centred on the yaw axis, so the result holds at every torso yaw. Negative: the cloth cuts into it."""
    radii = [section_radii(cloth, z) for z in heights]
    found = [values.min() for values in radii if len(values)]
    if not found:
        raise GeometryError("no cloth found around the guard")
    return float(min(found)) - p.HIP_GUARD_RING_R[1]


def garment_clearances(garments: Mapping[str, cq.Shape], yaws: Sequence[float] = p.GARMENT_CHECK_YAWS
                       ) -> dict[tuple[str, str, float], tuple[float, float]]:
    """(garment, guard piece, torso yaw) -> (common volume mm^3, distance mm) for garments that turn with the
    torso. Every garment must share no volume with the guard and stay p.CLOTH_MIN_GAP away."""
    shapes = guard_shapes()
    origin, up = cq.Vector(0, 0, 0), cq.Vector(0, 0, 1)
    turned = {(name, yaw): cloth.rotate(origin, up, yaw) for name, cloth in garments.items() for yaw in yaws}
    return {(name, piece, yaw): (common_volume(cloth, shape), cloth.distance(shape))
            for (name, yaw), cloth in turned.items() for piece, shape in shapes.items()}
