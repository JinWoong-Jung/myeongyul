"""Neck post after the 2026-11 structural review: the cable slot sits high on the tube with rounded
corners, a fillet joins the tube to the flange, and the flange rim is rounded by the same radius, which
keeps the mass where it was.

Every limit below is a requirement from that review, written as its own constant so that the tests
do not simply read back the dimensions of the code under test.
"""
from __future__ import annotations

import cadquery as cq
import pytest
from probes import BBOX_TOLERANCE_MM, NO_VOLUME_MM3, common, is_solid_there

from cad import head, params as p
from cad.solid import box, rod

FLANGE_TOP_Z = 408.0                 # lid top 402 + flange 6
TUBE_R = (12.0, 17.0)                # bore and outer radius of the neck tube
FLANGE_R = 28.0
SLOT_Z = (432.0, 448.0)              # review: slot centre at Z 440, 16 mm tall
SLOT_HALF_WIDTH = 5.0
SLOT_CORNER_R = 3.0
ROOT_FILLET_R = 2.5
RIM_ROUND_R = 2.5                    # top edge of the flange rim
SLEEVE_BOTTOM_Z = 456.0              # the head wheel's sleeve covers the tube above this height
MIN_WALL_BELOW_SLEEVE_MM = 6.0
PROBE_MM = 0.4                       # edge of the small cubes that test for material
SOCKET_HEAD_D = 5.5                  # M3 socket head cap screw; the flange screws take no washer
WASHER_D = 7.0                       # M3 flat washer: it would ride up the fillet
SEAT_FOUL_LIMIT_MM3 = 0.005          # fillet under one screw head: a 5.5 mm head has 0.001, a 6 mm head 0.012
SEAT_CHECK_HEIGHT_MM = 3.0
WALL_PROBE_Y = (12.5, 16.0)          # a 10 mm wide block between these radii stays inside the tube wall
OLD_VOLUME_MM3 = 36877.0             # the post before the review (36.6 g)
VOLUME_TOLERANCE_MM3 = 50.0          # 0.05 g: the total mass of the robot keeps its 0.1 g figure


@pytest.fixture(scope="module")
def post() -> cq.Shape:
    """The post on its own axis: the head offset is taken out so that probes read in tube coordinates."""
    return head.neck_post().translate((0, -p.HEAD_CENTER_Y, 0)).val()


def _cube(x: float, y: float, z: float) -> cq.Workplane:
    half = PROBE_MM / 2
    return box((x - half, x + half), (y - half, y + half), (z - half, z + half))


def _wall_y() -> float:
    """Middle of the tube wall on the slot side (+Y)."""
    return sum(TUBE_R) / 2


def test_cable_slot_opens_between_z_432_and_448(post: cq.Shape) -> None:
    inside = box((-SLOT_HALF_WIDTH + 1.0, SLOT_HALF_WIDTH - 1.0), (TUBE_R[0] + 0.5, TUBE_R[1] - 0.5),
                 (SLOT_Z[0] + SLOT_CORNER_R, SLOT_Z[1] - SLOT_CORNER_R))
    below = _cube(0.0, _wall_y(), SLOT_Z[0] - 1.0)
    above = _cube(0.0, _wall_y(), SLOT_Z[1] + 1.0)

    assert common(post, inside) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert is_solid_there(post, below)
    assert is_solid_there(post, above)


def test_tube_wall_is_whole_where_the_slot_used_to_be(post: cq.Shape) -> None:
    old_slot = box((-SLOT_HALF_WIDTH, SLOT_HALF_WIDTH), WALL_PROBE_Y,
                   (FLANGE_TOP_Z + ROOT_FILLET_R + 0.5, SLOT_Z[0] - 1.0))

    assert is_solid_there(post, old_slot)


def test_cable_slot_corners_are_rounded(post: cq.Shape) -> None:
    inset = 0.5                      # a point this far inside a sharp corner lies outside an R3 arc
    corners = [_cube(sx * (SLOT_HALF_WIDTH - inset), _wall_y(), z)
               for sx in (1, -1) for z in (SLOT_Z[0] + inset, SLOT_Z[1] - inset)]

    assert all(is_solid_there(post, corner) for corner in corners)


def test_slot_leaves_wall_below_the_head_wheel_sleeve(post: cq.Shape) -> None:
    ligament = box((-SLOT_HALF_WIDTH, SLOT_HALF_WIDTH), WALL_PROBE_Y,
                   (SLEEVE_BOTTOM_Z - MIN_WALL_BELOW_SLEEVE_MM, SLEEVE_BOTTOM_Z))

    assert SLOT_Z[1] <= p.HEAD_WHEEL_Z - head.SLEEVE_LENGTH - MIN_WALL_BELOW_SLEEVE_MM
    assert is_solid_there(post, ligament)


def test_fillet_fills_the_corner_between_tube_and_flange(post: cq.Shape) -> None:
    in_fillet = _cube(0.0, TUBE_R[1] + 0.5, FLANGE_TOP_Z + 0.5)        # 2.8 mm from the arc centre: material
    beyond = _cube(0.0, TUBE_R[1] + ROOT_FILLET_R + 0.5, FLANGE_TOP_Z + 0.5)
    over_arc = _cube(0.0, TUBE_R[1] + 1.5, FLANGE_TOP_Z + 2.0)         # 1.1 mm from the arc centre: air

    assert is_solid_there(post, in_fillet)
    assert common(post, beyond) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert common(post, over_arc) == pytest.approx(0.0, abs=NO_VOLUME_MM3)


def test_flange_rim_top_edge_is_rounded(post: cq.Shape) -> None:
    under_arc = _cube(0.0, FLANGE_R - 1.2, FLANGE_TOP_Z - 1.2)         # 1.8 mm from the arc centre: material
    corner = _cube(0.0, FLANGE_R - 0.3, FLANGE_TOP_Z - 0.3)            # 3.1 mm from the arc centre: air
    flat_top = _cube(0.0, FLANGE_R - RIM_ROUND_R - 0.5, FLANGE_TOP_Z - 0.3)

    assert is_solid_there(post, under_arc)
    assert common(post, corner) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert is_solid_there(post, flat_top)


def _seat_overlap(post: cq.Shape, head_d: float) -> float:
    """Largest volume of the post found under a screw head of this diameter resting on the flange."""
    seats = [rod("Z", (x, y - p.HEAD_CENTER_Y, FLANGE_TOP_Z), SEAT_CHECK_HEIGHT_MM, head_d)
             for x, y in p.neck_bolt_points()]
    return max(common(post, seat) for seat in seats)


def test_socket_heads_sit_flat_on_the_flange(post: cq.Shape) -> None:
    fouled = _seat_overlap(post, SOCKET_HEAD_D)

    assert len(p.neck_bolt_points()) == 4
    assert fouled < SEAT_FOUL_LIMIT_MM3


def test_washers_would_ride_up_the_fillet(post: cq.Shape) -> None:
    fouled = _seat_overlap(post, WASHER_D)

    assert fouled > SEAT_FOUL_LIMIT_MM3


def test_interface_and_volume_stay_as_before(post: cq.Shape) -> None:
    outline = post.BoundingBox()

    assert (outline.zmin, outline.zmax) == pytest.approx((p.FRAME_TOP_Z, p.HEAD_WHEEL_Z), abs=BBOX_TOLERANCE_MM)
    assert (outline.xmin, outline.xmax) == pytest.approx((-FLANGE_R, FLANGE_R), abs=BBOX_TOLERANCE_MM)
    assert outline.ymax == pytest.approx(FLANGE_R, abs=BBOX_TOLERANCE_MM)
    assert post.Volume() == pytest.approx(OLD_VOLUME_MM3, abs=VOLUME_TOLERANCE_MM3)
