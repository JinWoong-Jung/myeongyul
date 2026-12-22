"""Arms (Phase 1: one shoulder-pitch joint each) and shoe pieces for the feet.

Both are cosmetic, low-mass parts. The arm bolts to the shoulder servo horn
through the side-plate window; the shoe pieces sit around the front and rear
ends of the unmodified PhoneBot foot plate and stay clear of the ground.
"""
from __future__ import annotations

import math

import cadquery as cq

from cad import params as p
from cad import vitamins as v
from cad.solid import box, cut_all, fuse_all, prism_x, rod

HUB_DISC_D = 16.0            # same as the horn, so the hub turns inside the side-plate window
HUB_DISC_T = 3.0             # ROBOTIS: 3 mm on the horn takes the M2x6 tapping screws
HUB_INSET_DEPTH = 1.0        # the horn face sits 1 mm inside the side-plate window
HUB_KEY = 7.6                # square key: drives the arm; clears the horn screw heads on the axes
HUB_KEY_LENGTH = 6.0
HUB_GAP = 0.3
ARM_STUB_D = 22.0
ARM_STUB_START = 3.3         # stub floats above the servo case-screw heads on the plate
ARM_STUB_LENGTH = 12.0       # stand-off so the splayed arm clears the side plate
HORN_SCREW_CLEARANCE = p.M2_CLEARANCE
HORN_SCREW_HEAD_POCKET = (4.6, 2.2)   # diameter, depth of the pockets in the arm over the horn screw heads
TOE_CORNER_R = 18.0
HEEL_CORNER_R = 14.0
TRIM_MARGIN = 4.0
SHOE_TAB = (8.0, 2.0)        # width, thickness of each fixing tab on the foot wall
SHOE_TAB_Z = (24.5, 30.0)    # hangs from the hood roof, around the empty wall holes at z = 26.3
SHOE_DRIVER_BORE = 4.5       # screwdriver hole through the hood on each tab-screw axis


def _horn_points() -> list[tuple[float, float]]:
    """(y, z) of the four horn screws, on the axes so they miss the square key."""
    r = v.SERVO_HORN_BOLT_CIRCLE / 2
    return [(r, 0.0), (-r, 0.0), (0.0, r), (0.0, -r)]


def _place(part: cq.Workplane, side: int) -> cq.Workplane:
    """Mirror a left-side (+X) part if needed and move it to the shoulder."""
    if side < 0:
        part = part.mirror("YZ")
    return part.translate((side * p.SHOULDER_HALF_SPAN, p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z))


def shoulder_hub(side: int) -> cq.Workplane:
    """Disc screwed to the servo horn; the arm slides onto its square key and is
    held by one M3 self-tapping screw, so a hard knock breaks the cheap arm, not
    the servo. The key has a plain pilot, not an insert: that leaves 2.55 mm of wall."""
    face = -HUB_INSET_DEPTH                                   # horn face, in plate-outer-face coordinates
    top = face + HUB_DISC_T
    disc = rod("X", (face, 0, 0), HUB_DISC_T, HUB_DISC_D)
    key = box((top - 0.5, top + HUB_KEY_LENGTH), (-HUB_KEY / 2, HUB_KEY / 2), (-HUB_KEY / 2, HUB_KEY / 2))
    body = fuse_all([disc, key], "shoulder_hub")
    cutters = [rod("X", (face - 1, y, z), HUB_DISC_T + 2, HORN_SCREW_CLEARANCE) for y, z in _horn_points()]
    cutters.append(rod("X", (top + 0.5, 0, 0), HUB_KEY_LENGTH, p.M3_TAPPING_PILOT))
    return _place(cut_all(body, cutters), side)


def arm(side: int) -> cq.Workplane:
    """Arm for the left (+1, +X) or right (-1) shoulder, in the design frame."""
    key_top = HUB_DISC_T - HUB_INSET_DEPTH + HUB_KEY_LENGTH
    root = ARM_STUB_START + ARM_STUB_LENGTH
    stub = rod("X", (ARM_STUB_START, 0, 0), ARM_STUB_LENGTH, ARM_STUB_D)
    limb = (
        cq.Workplane("XY").circle(p.ARM_ROOT_D / 2)
        .workplane(offset=p.ARM_LENGTH).circle(p.ARM_TIP_D / 2).loft()
    )
    hand = cq.Workplane("XY").sphere(p.HAND_D / 2).translate((0, 0, p.ARM_LENGTH))
    hanging = limb.union(hand).rotate((0, 0, 0), (1, 0, 0), 180)        # point down
    splayed = hanging.rotate((0, 0, 0), (0, 1, 0), -p.ARM_SPLAY_DEG)     # lean toward +X
    body = fuse_all([stub, splayed.translate((root, 0, 0))], "arm")
    socket = HUB_KEY / 2 + HUB_GAP
    pocket_d, pocket_depth = HORN_SCREW_HEAD_POCKET
    cutters = [
        box((ARM_STUB_START - 1, key_top + 0.6), (-socket, socket), (-socket, socket)),
        rod("X", (key_top, 0, 0), 4.0, p.M3_CLEARANCE),
        rod("X", (key_top + 3.0, 0, 0), 60.0, p.DRIVER_ACCESS_BORE),
        *[rod("X", (ARM_STUB_START - 1, y, z), pocket_depth + 1, pocket_d) for y, z in _horn_points()],
    ]
    return _place(cut_all(body, cutters), side)


def hand_center(side: int) -> tuple[float, float, float]:
    """Centre of the hand sphere in the hanging pose (for clearance checks)."""
    splay = math.radians(p.ARM_SPLAY_DEG)
    x = p.SHOULDER_HALF_SPAN + ARM_STUB_START + ARM_STUB_LENGTH + p.ARM_LENGTH * math.sin(splay)
    return side * x, p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z - p.ARM_LENGTH * math.cos(splay)


def _rounded_block(x: tuple[float, float], y: tuple[float, float], radius: float,
                   z: tuple[float, float]) -> cq.Workplane:
    block = (
        cq.Workplane("XY").workplane(offset=z[0]).center((x[0] + x[1]) / 2, (y[0] + y[1]) / 2)
        .rect(x[1] - x[0], y[1] - y[0]).extrude(z[1] - z[0])
    )
    return block.edges("|Z").fillet(radius)


def _with_wall_tabs(hood: cq.Workplane, wall_y: float, direction: float, far: float,
                    above_roof: cq.Workplane) -> cq.Workplane:
    """Add the two tabs that screw to the empty M2 holes in the foot wall.

    The tabs hang from the hood roof against the wall, so each screw gets a
    driver hole through the hood on its axis (from the tab face out to `far`).
    `above_roof` trims the tab corners that would stand proud of the roof.
    """
    tab_w, tab_t = SHOE_TAB
    spare = p.MEASURED_FOOT_WALL_SPARE_HOLES
    tab_y = tuple(sorted((wall_y, wall_y + direction * tab_t)))
    driver_y = tuple(sorted((wall_y + direction * tab_t, far)))
    tabs = [box((x - tab_w / 2, x + tab_w / 2), tab_y, SHOE_TAB_Z) for x, _ in spare]
    cutters = [rod("Y", (x, tab_y[0] - 1, z), tab_t + 2, p.M2_CLEARANCE) for x, z in spare]
    cutters += [rod("Y", (x, driver_y[0], z), driver_y[1] - driver_y[0], SHOE_DRIVER_BORE) for x, z in spare]
    return cut_all(fuse_all([hood, *tabs], "shoe_cap"), [*cutters, above_roof])


def _cap(toward_front: bool) -> cq.Workplane:
    """Toe (front) or heel (rear) shoe piece for the left foot.

    A thin hood that starts at the foot's wall plane, covers the gusset and the
    plate end, and overhangs the plate edge. Its underside rises at
    SHOE_RISE_ANGLE_DEG from a step at the plate edge, so it cannot touch the
    ground before the plate corner does.
    """
    foot, wall, gap = p.MEASURED_FOOT, p.SHOE_WALL, p.SHOE_FIT_GAP
    overhang = p.SHOE_TOE_OVERHANG if toward_front else p.SHOE_HEEL_OVERHANG
    tip_top = p.SHOE_TOE_TIP_TOP if toward_front else p.SHOE_HEEL_TIP_TOP
    radius = TOE_CORNER_R if toward_front else HEEL_CORNER_R
    edge = foot.y[0] if toward_front else foot.y[1]
    wall_y = p.MEASURED_FOOT_FRONT_WALL_Y if toward_front else p.MEASURED_FOOT_REAR_WALL_Y
    direction = -1.0 if toward_front else 1.0
    tip = edge + direction * overhang
    top = p.SHOE_TOP_AT_WALL
    slope = (top - tip_top) / abs(tip - wall_y)
    far = tip + direction * TRIM_MARGIN
    far_top = tip_top - TRIM_MARGIN * slope
    rise = math.tan(math.radians(p.SHOE_RISE_ANGLE_DEG))

    back = wall_y - direction * 3 * radius            # long tail so only the tip end gets rounded
    x_out = (foot.x[0], foot.x[1] + gap + wall)      # no wall on the inner side: keeps the 45 mm gap between feet
    x_in = (x_out[0] - 10.0, x_out[1] - wall)
    span = (x_out[0] - 2, x_out[1] + 2)
    y_out = tuple(sorted((tip, back)))
    y_in = tuple(sorted((tip - direction * wall, back)))

    roof = [(back, top), (wall_y, top), (far, far_top), (far, top + 8), (back, top + 8)]   # flat, then down to the tip
    roof_inner = [(y, z - wall) for y, z in roof[:3]] + roof[3:]
    under = [(edge, -8.0), (edge, p.SHOE_EDGE_STEP), (far, p.SHOE_EDGE_STEP + abs(far - edge) * rise), (far, -8.0)]

    outer = _rounded_block(x_out, y_out, radius, (p.SHOE_COLLAR_BOTTOM, top + 2)).cut(prism_x(roof, span))
    inner = _rounded_block(x_in, y_in, radius - wall, (-8.0, top + 2)).cut(prism_x(roof_inner, span))
    hood = outer.cut(inner).cut(prism_x(under, span))
    behind_wall = tuple(sorted((wall_y, back - direction * 2)))
    hood = cut_all(hood, [box((span[0] - 12, span[1]), behind_wall, (-8.0, top + 10))])
    return _with_wall_tabs(hood, wall_y, direction, far, prism_x(roof, span))


def shoe_cap(side: int, toward_front: bool) -> cq.Workplane:
    """Shoe piece for the left (+1) or right (-1) foot."""
    cap = _cap(toward_front)
    return cap if side > 0 else cap.mirror("YZ")
