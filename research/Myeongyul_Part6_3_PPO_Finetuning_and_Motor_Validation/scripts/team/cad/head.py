"""Neck post and head wheel.

The dressed head is a fabric cover (foam liner + fabric, made separately) over the
printed rib lantern of cad/head_form.py. head_shell() stays as the reference dressed
envelope: the outer surface of the dressed head, without mass of its own. The robot provides:
  * neck_post  - tube with a bottom flange, bolted to the lid from above. The flange is
                 D-shaped: flat at the lid's front edge, so it does not hang over the
                 chest cartridge. A fillet joins tube and flange, the flange rim is
                 rounded, and the spare cable slot sits high on the tube with rounded
                 corners: in a fall the bending moment is largest at the flange (the
                 shape analysed in the 2026-11 structural review). Print flange-down;
                 the slot's 4 mm roof is the only bridge
  * head_wheel - flat spoked wheel whose rim carries the head form on four of its six
                 M3 stations: bolt ribs at 30/150/210/330 deg; the plain ribs clip on the
                 rim at the other angles, 90 and 270 included (print top-face-down; ribs
                 and sleeve grow upward)
The wheel's sleeve slides over the neck tube and is held by three radial screws,
so the whole head comes off without opening the torso.
"""
from __future__ import annotations

import math

import cadquery as cq

from cad import params as p
from cad.solid import CUT_MARGIN, box, cut_all, fuse_all, rod

NECK_FLANGE_D = 56.0
NECK_FLANGE_THICKNESS = 6.0
CABLE_SLOT = (10.0, 16.0)        # width, height. Spare side exit for head wiring; no V0 wire uses it
CABLE_SLOT_CENTER_Z = 440.0      # was 419, right above the flange, where a fall bends the tube hardest
CABLE_SLOT_CORNER_R = 3.0
NECK_FLANGE_FILLET_R = 2.5       # tube-to-flange corner and the rim's top edge. The corner fillet's foot is at r 19.5.
#   A 5.5 mm socket head on the r 22 bolt circle reaches r 19.25, where the fillet stands 0.01 mm, so it sits
#   flat; a 7 mm washer would rock. The four flange screws are socket heads of 5.5 mm or less without washers.
#   The rim round takes off what the corner fillet adds: the mass stays 36.6 g
SLEEVE_OUTER_D = 44.0
SLEEVE_FIT_GAP = 0.2
SLEEVE_LENGTH = 12.0
SLEEVE_SCREW_ANGLES = (45.0, 165.0, 285.0)   # between the ribs (0/90/180/270): head and driver stay clear of them
HUB_D = 56.0
SPOKE_WIDTH = 10.0
RIB = (3.0, 6.0)                 # width, height of the stiffening rib under each spoke
RIM_WIDTH = 7.0
SHELL_TAB_ANGLES = (30.0, 90.0, 150.0, 210.0, 270.0, 330.0)   # rim stations; head-form bolt ribs on four of them
CAMERA_HOLE_SPACING = 21.0       # Raspberry Pi Camera Module 3 pattern, reserved for Phase 2


def _ellipsoid(a: float, b: float, c: float) -> cq.Shape:
    sphere = cq.Solid.makeSphere(1.0, angleDegrees1=-90, angleDegrees2=90, angleDegrees3=360)
    return sphere.transformGeometry(cq.Matrix([[a, 0, 0, 0], [0, b, 0, 0], [0, 0, c, 0]]))


def _at_head(wp: cq.Workplane) -> cq.Workplane:
    """Move geometry built around the Z axis to the head's centre line."""
    return wp.translate((0, p.HEAD_CENTER_Y, 0))


def head_shell() -> cq.Workplane:
    """Reference dressed envelope (not printed by us): thin ellipsoid with a neck opening."""
    a, b, c = p.HEAD_WIDTH / 2, p.HEAD_DEPTH / 2, p.HEAD_HEIGHT / 2
    t = p.HEAD_SHELL_THICKNESS
    outer = cq.Workplane(obj=_ellipsoid(a, b, c))
    inner = cq.Workplane(obj=_ellipsoid(a - t, b - t, c - t))
    opening = cq.Workplane("XY").workplane(offset=-c - 5).circle(p.NECK_OPENING_DIAMETER / 2).extrude(45)
    return outer.cut(inner).cut(opening).translate((0, p.HEAD_CENTER_Y, p.HEAD_CENTER_Z))


def rim_semi_axes() -> tuple[float, float]:
    """Outer semi-axes of the wheel rim: the head form's section at the wheel's underside
    (the dressed envelope less the skin allowance), less the rib web of the head form."""
    drop = (p.HEAD_CENTER_Z - p.HEAD_WHEEL_Z) / (p.HEAD_HEIGHT / 2 - p.HEAD_SKIN_ALLOWANCE)
    scale = math.sqrt(1.0 - drop * drop)
    return ((p.HEAD_WIDTH / 2 - p.HEAD_SKIN_ALLOWANCE) * scale - p.HEAD_FORM_RIM_WEB,
            (p.HEAD_DEPTH / 2 - p.HEAD_SKIN_ALLOWANCE) * scale - p.HEAD_FORM_RIM_WEB)


def _on_ellipse(a: float, b: float, angle_deg: float) -> tuple[float, float]:
    angle = math.radians(angle_deg)
    return a * math.cos(angle), b * math.sin(angle)


def _neck_blank() -> cq.Workplane:
    """Solid tube on its flange: fillet in the corner between them, flange rim rounded on top."""
    z0 = p.FRAME_TOP_Z
    tube = rod("Z", (0, 0, z0), p.HEAD_WHEEL_Z - z0, p.NECK_TUBE_OUTER_D)
    flange = rod("Z", (0, 0, z0), NECK_FLANGE_THICKNESS, NECK_FLANGE_D)
    top_z = z0 + NECK_FLANGE_THICKNESS
    reach = NECK_FLANGE_D / 2 + 0.5  # the two circles at the flange's top face: tube root and rim
    both = cq.selectors.BoxSelector((-reach, -reach, top_z - 0.05), (reach, reach, top_z + 0.05), boundingbox=True)
    return fuse_all([tube, flange], "neck_post").edges(both).fillet(NECK_FLANGE_FILLET_R)


def _neck_cable_slot() -> cq.Workplane:
    """Cutter for the side slot in the +Y wall: upright rounded rectangle."""
    width, height = CABLE_SLOT
    outer_r, inner_r = p.NECK_TUBE_OUTER_D / 2, p.NECK_TUBE_INNER_D / 2
    bottom = CABLE_SLOT_CENTER_Z - height / 2
    slot = box((-width / 2, width / 2), (inner_r - 1, outer_r + 1), (bottom, bottom + height))
    return slot.edges("|Y").fillet(CABLE_SLOT_CORNER_R)


def neck_post() -> cq.Workplane:
    """Neck tube with a bolt flange; three radial inserts near the top hold the head wheel.

    The flange is cut flat where the lid ends, 2.7 mm in front of the front bolt holes.
    """
    z0, z1 = p.FRAME_TOP_Z, p.HEAD_WHEEL_Z
    outer_r, inner_r = p.NECK_TUBE_OUTER_D / 2, p.NECK_TUBE_INNER_D / 2
    flange_r = NECK_FLANGE_D / 2
    lid_edge = p.TUB_Y[0] - p.HEAD_CENTER_Y                 # the lid's front edge, seen from the post axis
    body = _neck_blank()
    cutters = [rod("Z", (0, 0, z0 - CUT_MARGIN), z1 - z0 + 2 * CUT_MARGIN, p.NECK_TUBE_INNER_D)]
    cutters.append(box((-flange_r - CUT_MARGIN, flange_r + CUT_MARGIN), (-flange_r - CUT_MARGIN, lid_edge),
                       (z0 - CUT_MARGIN, z0 + NECK_FLANGE_THICKNESS + CUT_MARGIN)))        # the flat of the D
    for x, y in p.neck_bolt_points():                       # the post is built on the Z axis, then moved to the head
        start = (x, y - p.HEAD_CENTER_Y, z0 - CUT_MARGIN)
        cutters.append(rod("Z", start, NECK_FLANGE_THICKNESS + 2 * CUT_MARGIN, p.M3_CLEARANCE))
    cutters.append(_neck_cable_slot())
    screw_z = z1 - SLEEVE_LENGTH / 2
    for angle in SLEEVE_SCREW_ANGLES:
        hole = rod("X", (inner_r - 1, 0, screw_z), outer_r - inner_r + 2, p.M3_INSERT_BORE)
        cutters.append(hole.rotate((0, 0, 0), (0, 0, 1), angle))
    return _at_head(cut_all(body, cutters))


def head_wheel() -> cq.Workplane:
    """Flat wheel on the neck tube: hub + four ribbed spokes + elliptical rim for the head form.

    The spoke ribs under the wheel stop HEAD_WHEEL_SPOKE_RIB_SETBACK before the rim's inner
    edge, so the head-form ribs that clip under the rim find it clear.
    """
    z0 = p.HEAD_WHEEL_Z
    top = z0 + p.HEAD_WHEEL_THICKNESS
    a, b = rim_semi_axes()
    rib_w, rib_h = RIB
    sleeve_r = SLEEVE_OUTER_D / 2
    rib_a = a - RIM_WIDTH - p.HEAD_WHEEL_SPOKE_RIB_SETBACK
    rib_b = b - RIM_WIDTH - p.HEAD_WHEEL_SPOKE_RIB_SETBACK
    plate = cq.Workplane("XY").workplane(offset=z0)
    pieces = [
        plate.ellipse(a, b).ellipse(a - RIM_WIDTH, b - RIM_WIDTH).extrude(p.HEAD_WHEEL_THICKNESS),
        rod("Z", (0, 0, z0), p.HEAD_WHEEL_THICKNESS, HUB_D),
        rod("Z", (0, 0, z0 - SLEEVE_LENGTH), SLEEVE_LENGTH + 0.5, SLEEVE_OUTER_D),
        box((-a + 1, a - 1), (-SPOKE_WIDTH / 2, SPOKE_WIDTH / 2), (z0, top)),
        box((-SPOKE_WIDTH / 2, SPOKE_WIDTH / 2), (-b + 1, b - 1), (z0, top)),
        box((sleeve_r - 1, rib_a), (-rib_w / 2, rib_w / 2), (z0 - rib_h, z0 + 0.5)),
        box((-rib_a, -sleeve_r + 1), (-rib_w / 2, rib_w / 2), (z0 - rib_h, z0 + 0.5)),
        box((-rib_w / 2, rib_w / 2), (sleeve_r - 1, rib_b), (z0 - rib_h, z0 + 0.5)),
        box((-rib_w / 2, rib_w / 2), (-rib_b, -sleeve_r + 1), (z0 - rib_h, z0 + 0.5)),
    ]
    body = fuse_all(pieces, "head_wheel")

    bore = p.NECK_TUBE_OUTER_D + 2 * SLEEVE_FIT_GAP
    cutters = [
        rod("Z", (0, 0, z0 - SLEEVE_LENGTH - 1), SLEEVE_LENGTH + 1, bore),                  # socket for the neck tube
        rod("Z", (0, 0, z0 - 1), p.HEAD_WHEEL_THICKNESS + 2, p.NECK_TUBE_INNER_D),          # cable passage
    ]
    screw_z = z0 - SLEEVE_LENGTH / 2
    for angle in SLEEVE_SCREW_ANGLES:
        hole = rod("X", (bore / 2 - 1, 0, screw_z), sleeve_r - bore / 2 + 2, p.M3_CLEARANCE)
        cutters.append(hole.rotate((0, 0, 0), (0, 0, 1), angle))
    mid_a, mid_b = a - RIM_WIDTH / 2, b - RIM_WIDTH / 2
    for angle in SHELL_TAB_ANGLES:                          # stations: four carry bolt ribs, 90 and 270 plain ribs
        x, y = _on_ellipse(mid_a, mid_b, angle)
        cutters.append(rod("Z", (x, y, z0 - 1), p.HEAD_WHEEL_THICKNESS + 2, p.M3_CLEARANCE))
    for sx in (1, -1):                                      # camera bracket holes at the front of the rim
        x = sx * CAMERA_HOLE_SPACING / 2
        y = -mid_b * math.sqrt(1.0 - (x / mid_a) ** 2)
        cutters.append(rod("Z", (x, y, z0 - 1), p.HEAD_WHEEL_THICKNESS + 2, p.M2_CLEARANCE))
    return _at_head(cut_all(body, cutters))
