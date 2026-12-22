"""Head form (rib lantern) and its wheel, checked against the built CAD model.

Every number below is a requirement of the head-form spec, written as its own
constant so that the tests do not simply read back the code under test.
"""
from __future__ import annotations

import math

import cadquery as cq
import numpy as np
import pytest
from probes import DOWNWARD, NO_VOLUME_MM3, common, flat_overhangs, is_solid_there

from cad import actuators, assembly, checks, frame, head, head_form, model as m, params as p
from cad.form_profile import section_edge
from cad.solid import GeometryError, box, rod

FORM_SEMI_AXES = (111.0, 98.0, 99.0)
RIM_SEMI_AXES = (95.08, 83.71)
SECTION_TOLERANCE_MM = 0.02
RING_SECTIONS = {"chin": (43.71, 38.59), "hoop": (106.27, 93.82), "crown": (53.79, 47.49)}
RING_Z = {"chin": (425.0, 426.6), "hoop": (543.0, 544.6), "crown": (601.0, 602.6)}
BOLT_STATIONS = {30: (79.31, 22.11), 150: (-79.31, 22.11), 210: (-79.31, -58.11), 330: (79.31, -58.11)}
FREE_STATIONS = {90: (0.0, 62.21), 270: (0.0, -98.21)}
CAMERA_HOLES = ((10.5, -97.68), (-10.5, -97.68))
PIECE_COUNT = 18
BED_LIMIT_MM = p.PRINT_BED_SAFE_MM   # 220 mm bed less a 10 mm margin all round (one value for every print)
MAX_RIB_FOOTPRINT_MM = (75.0, 178.0)
MAX_HOOP_HALF_FOOTPRINT_MM = (112.5, 188.0)
RIB_HEIGHT_ON_BED_MM = 1.6
BOSS_HEIGHT_ON_BED_MM = 8.0
MAX_OVERHANG_NORMAL_Z = -0.5         # a face may lean at most 30 deg past vertical without supports
MAX_PIECE_OVERLAP_MM3 = 0.2
FIT_GAP_MM = 0.15
# Waiver, an ACCEPTED DEVIATION from the spec's 2.0 mm (lead's decision at the merge): the spec states
# 2.0 mm of rib web outside the rim at the wheel underside. That is 1.85 mm once the 0.15 mm fit gap is
# taken off and 1.79 mm at the bottom of the notch, 0.1 mm lower. A flat-printed rib is a prism, so its
# edge and its notch are square to the slab while form and rim cross it at up to 8 deg: measured 1.79-1.80
# mm on ribs 0/90/180/270, 1.63 mm on ribs 60/120/240/300, and on the slabs of the bolt ribs 1.68 mm
# (30/210) and 1.569 mm (150/330), where the 8 mm boss beside the slab carries the bolt. Set to the
# measured value less 0.02 mm, so any further thinning fails.
MIN_RIM_WEB_MM = 1.55
FORM_FUNCTION_LIMIT = 1.0005
POLE_Z = 615.0
TOGGLE_PROUD_MM = 2.5                # the crown toggle may stand this far above the dressed head
FACET_HEIGHTS = (440.0, 455.0, 490.0, 516.0, 543.0, 580.0)
MAX_FACET_DEPTH_MM = 4.0             # spec limit; it was worked out for evenly spaced ribs
# Waiver, an ACCEPTED DEVIATION from the spec's 4.0 mm (lead's decision at the merge): a bolt rib stands
# 3.2 mm clockwise of its station, which widens the bay on its other side. Measured 4.215 mm at the
# equator in the bays after ribs 150 and 330, 4.11 mm after ribs 30 and 210. Set to the measured value
# plus 0.02 mm, so any further widening fails.
FACET_DEPTH_WAIVER_MM = 4.23
MIN_NECK_ROOM_MM = 30.0              # chin opening less the neck tube, on both axes
MIN_SCREW_TO_RIB_MM = 12.0
DRIVER_SHAFT_D = 4.5
DRIVER_LENGTH_MM = 100.0
M3_SHANK_D = 3.0
MASS_RANGE_G = (33.0, 38.0)          # printed pieces; the spec states 35.4 g
MAX_MASS_WITH_FASTENERS_G = 40.0
WHEEL_MASS_G = 42.5
WHEEL_VOLUME_MM3 = 42_792.9          # the wheel the head-form spec asks for (smaller rim, spoke ribs set back)
PRE_MERGE_WHEEL_VOLUME_MM3 = 44_997.5
HEAD_BUDGET_G = 150.0                # head form + fasteners + fabric cover: the old head-shell target
# Whole robot before the head form was merged (cad.checks, reference head shell at its 150 g target).
PRE_MERGE_TOTAL_G = {"pi5": 2481.1, "jetson": 2564.7}
# Servo mass added after the merge (ankle pitch to XC430, owner decision 2026-11-22): the pre-merge totals had
# XL430 there, so the saving of the head form is measured with this added to them.
SERVO_MASS_ADDED_SINCE_MERGE_G = len(actuators.ANKLE_PITCH_JOINTS) * actuators.XC430_EXTRA_G
MIN_ROBOT_SAVING_G = 30.0
SPOKE_RIB_SETBACK_MM = 2.0
SLOT_KEEP_MM = 2.0                   # rib material that passes through a ring slot
HOOP_LAP_MM = 12.0
TESSELLATION_MM = 0.05

Range = tuple[float, float]


@pytest.fixture(scope="module")
def pieces() -> dict[str, head_form.Piece]:
    return {piece.name: piece for piece in head_form.pieces()}


@pytest.fixture(scope="module")
def ribs(pieces: dict[str, head_form.Piece]) -> dict[int, cq.Shape]:
    return {angle: pieces[head_form.rib_name(angle)].shape for angle in p.HEAD_FORM_RIB_ANGLES}


@pytest.fixture(scope="module")
def wheel() -> cq.Shape:
    return head.head_wheel().val()


def _on_plane(angle_deg: float, s: Range, half_width: float, z: Range) -> cq.Shape:
    """Box given in a rib plane's own frame (s along the plane, w across it), in the design frame."""
    plane = head_form.rib_plane(angle_deg)
    local = box(s, (plane.offset - half_width, plane.offset + half_width), z)
    return local.rotate((0, 0, 0), (0, 0, 1), plane.azimuth_deg).translate((0, p.HEAD_CENTER_Y, 0)).val()


def _ring_radius(name: str, angle_deg: float) -> float:
    plane = head_form.rib_plane(angle_deg)
    return section_edge(RING_SECTIONS[name], plane.azimuth_deg, plane.offset)


def _vertices(shape: cq.Shape) -> np.ndarray:
    points, _ = shape.tessellate(TESSELLATION_MM)
    return np.array([[point.x, point.y, point.z] for point in points])


def _ellipsoid_function(points: np.ndarray, semi_axes: tuple[float, float, float]) -> np.ndarray:
    centre = np.array([0.0, p.HEAD_CENTER_Y, p.HEAD_CENTER_Z])
    return (((points - centre) / np.array(semi_axes)) ** 2).sum(axis=1)


def _bed_area(shape: cq.Shape) -> float:
    return sum(face.Area() for face in shape.Faces()
               if face.geomType() == "PLANE" and face.normalAt().z < DOWNWARD and face.BoundingBox().zmax < 0.01)


def _rim_station(angle_deg: float) -> tuple[float, float]:
    """Hole position on the rim mid-line, worked out from the spec's rim size."""
    mid_a, mid_b = (axis - head.RIM_WIDTH / 2 for axis in RIM_SEMI_AXES)
    angle = math.radians(angle_deg)
    return mid_a * math.cos(angle), p.HEAD_CENTER_Y + mid_b * math.sin(angle)


# --- the form ------------------------------------------------------------------------------

def test_form_plus_skin_allowance_is_the_head_envelope() -> None:
    envelope = (p.HEAD_WIDTH / 2, p.HEAD_DEPTH / 2, p.HEAD_HEIGHT / 2)

    form = head_form.form_axes()

    assert form == pytest.approx(FORM_SEMI_AXES)
    assert tuple(axis + p.HEAD_SKIN_ALLOWANCE for axis in form) == pytest.approx(envelope)


def test_lantern_has_eighteen_printed_pieces_each_one_valid_solid(pieces: dict[str, head_form.Piece]) -> None:
    broken = [name for name, piece in pieces.items()
              if len(piece.shape.Solids()) != 1 or not piece.shape.isValid() or piece.shape.Volume() <= 0]

    assert len(pieces) == PIECE_COUNT
    assert broken == []


def test_plain_ribs_stand_on_meridian_planes_and_bolt_ribs_beside_their_station() -> None:
    a, b, _ = FORM_SEMI_AXES
    plain = [angle for angle in p.HEAD_FORM_RIB_ANGLES if angle not in p.HEAD_FORM_BOLT_ANGLES]

    plain_planes = {angle: head_form.rib_plane(angle) for angle in plain}
    bolt_planes = {angle: head_form.rib_plane(angle) for angle in BOLT_STATIONS}

    for angle, plane in plain_planes.items():
        meridian = math.degrees(math.atan2(b * math.sin(math.radians(angle)), a * math.cos(math.radians(angle))))
        assert plane.offset == 0.0
        assert math.cos(math.radians(plane.azimuth_deg - meridian)) == pytest.approx(1.0)
    for angle, plane in bolt_planes.items():
        x, y = BOLT_STATIONS[angle]
        toward_station = math.degrees(math.atan2(y - p.HEAD_CENTER_Y, x))
        assert plane.offset == pytest.approx(-3.2)            # 3.2 mm clockwise of the hole, seen from above
        assert math.cos(math.radians(plane.azimuth_deg - toward_station)) == pytest.approx(1.0, abs=1e-7)
    assert len(plain) == 8 and set(BOLT_STATIONS) == set(p.HEAD_FORM_BOLT_ANGLES)


def test_rib_is_refused_at_an_angle_without_a_rib() -> None:
    with pytest.raises(GeometryError, match="no rib"):
        head_form.rib(15)
    with pytest.raises(GeometryError, match="no rib"):
        head_form.rib_plane(45)


def test_outline_that_gets_too_thin_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(head_form, "MIN_SECTION", 3.0)        # more than the web the rim notch leaves

    with pytest.raises(GeometryError, match="of section"):
        head_form.rib(0)


def test_bolt_ribs_come_in_two_profiles_that_repeat_across_the_head(ribs: dict[int, cq.Shape]) -> None:
    volumes = {angle: ribs[angle].Volume() for angle in BOLT_STATIONS}

    # The spec calls all four identical. 30/210 and 150/330 are each a half-turn copy of the other, but
    # the two pairs differ: the same clockwise offset is the mirror image on the other side of the head.
    assert volumes[30] == pytest.approx(volumes[210], rel=1e-6)
    assert volumes[150] == pytest.approx(volumes[330], rel=1e-6)
    assert abs(volumes[30] - volumes[150]) > 1.0


def test_rings_have_the_form_section_at_their_seat(pieces: dict[str, head_form.Piece]) -> None:
    outlines = {"chin": pieces["head_form_chin_ring"].shape.BoundingBox(),
                "crown": pieces["head_form_crown_ring"].shape.BoundingBox(),
                "hoop": cq.Compound.makeCompound([pieces["head_form_hoop_minus_x"].shape,
                                                  pieces["head_form_hoop_plus_x"].shape]).BoundingBox()}

    for name, outline in outlines.items():
        a, b = RING_SECTIONS[name]
        assert (outline.xlen / 2, outline.ylen / 2) == pytest.approx((a, b), abs=SECTION_TOLERANCE_MM)
        assert (outline.zmin, outline.zmax) == pytest.approx(RING_Z[name], abs=1e-6)
        assert (outline.ymin + outline.ymax) / 2 == pytest.approx(p.HEAD_CENTER_Y, abs=1e-6)


# --- printing --------------------------------------------------------------------------------

def test_every_piece_fits_the_print_bed_laid_flat(pieces: dict[str, head_form.Piece]) -> None:
    laid = {name: head_form.flat(piece).BoundingBox() for name, piece in pieces.items()}

    footprints = {name: tuple(sorted((outline.xlen, outline.ylen))) for name, outline in laid.items()}
    largest = max(footprints, key=lambda name: footprints[name][0] * footprints[name][1])

    assert all(outline.zmin == pytest.approx(0.0, abs=1e-6) for outline in laid.values())
    assert all(long_side <= BED_LIMIT_MM for _, long_side in footprints.values())
    assert "hoop" in largest
    assert all(size <= limit for size, limit in zip(footprints[largest], MAX_HOOP_HALF_FOOTPRINT_MM))
    for name, footprint in footprints.items():
        if "rib" in name:
            assert all(size <= limit for size, limit in zip(footprint, MAX_RIB_FOOTPRINT_MM)), name


def test_every_piece_prints_flat_without_supports(pieces: dict[str, head_form.Piece]) -> None:
    bolt_ribs = {head_form.rib_name(angle) for angle in BOLT_STATIONS}
    stepped = bolt_ribs | {"head_form_hoop_minus_x", "head_form_hoop_plus_x"}

    for name, piece in pieces.items():
        laid = head_form.flat(piece)
        height = laid.BoundingBox().zlen
        leaning = [face.normalAt().z for face in laid.Faces()
                   if face.geomType() == "PLANE" and DOWNWARD < face.normalAt().z < MAX_OVERHANG_NORMAL_Z]

        assert flat_overhangs(laid) == [], name
        assert leaning == [], name
        assert piece.is_prism == (name not in stepped), name
        if piece.is_prism:                       # the same section from the bed to the top
            assert _bed_area(laid) * height == pytest.approx(laid.Volume(), rel=1e-6), name
        if "rib" in name:
            expected = BOSS_HEIGHT_ON_BED_MM if name in bolt_ribs else RIB_HEIGHT_ON_BED_MM
            assert height == pytest.approx(expected, abs=1e-6), name


# --- fit on the robot ------------------------------------------------------------------------

def test_pieces_stay_clear_of_wheel_neck_post_and_lid(pieces: dict[str, head_form.Piece], wheel: cq.Shape) -> None:
    neighbours = {"head_wheel": wheel, "neck_post": head.neck_post().val(), "top_deck": frame.top_deck().val()}

    overlaps = {(name, other): common(shape, piece.shape)
                for name, piece in pieces.items() for other, shape in neighbours.items()}

    assert {pair: volume for pair, volume in overlaps.items() if volume > NO_VOLUME_MM3} == {}
    assert len(overlaps) == PIECE_COUNT * len(neighbours)


def test_pieces_do_not_overlap_each_other(pieces: dict[str, head_form.Piece]) -> None:
    names = sorted(pieces)

    overlaps = {(a, b): common(pieces[a].shape, pieces[b].shape) for i, a in enumerate(names) for b in names[i + 1:]}

    assert {pair: volume for pair, volume in overlaps.items() if volume > MAX_PIECE_OVERLAP_MM3} == {}
    assert len(overlaps) == PIECE_COUNT * (PIECE_COUNT - 1) // 2


def test_wheel_rim_is_the_form_section_less_the_rib_web(wheel: cq.Shape) -> None:
    drop = (p.HEAD_CENTER_Z - p.HEAD_WHEEL_Z) / FORM_SEMI_AXES[2]
    scale = math.sqrt(1.0 - drop * drop)
    expected = tuple(axis * scale - p.HEAD_FORM_RIM_WEB for axis in FORM_SEMI_AXES[:2])

    rim = head_form.form_rim_semi_axes()
    outline = wheel.BoundingBox()

    assert rim == pytest.approx(expected)
    assert rim == pytest.approx(RIM_SEMI_AXES, abs=SECTION_TOLERANCE_MM)
    assert (outline.xlen / 2, outline.ylen / 2) == pytest.approx(RIM_SEMI_AXES, abs=SECTION_TOLERANCE_MM)
    assert (outline.zmin, outline.zmax) == pytest.approx((p.HEAD_WHEEL_Z - head.SLEEVE_LENGTH,
                                                          p.HEAD_WHEEL_Z + p.HEAD_WHEEL_THICKNESS))


def test_wheel_rim_clears_every_rib_notch_by_the_fit_gap(ribs: dict[int, cq.Shape]) -> None:
    a, b = (axis + FIT_GAP_MM - 0.01 for axis in RIM_SEMI_AXES)
    z = (p.HEAD_WHEEL_Z - 0.09, p.HEAD_WHEEL_Z + p.HEAD_WHEEL_THICKNESS + 0.09)
    grown_rim = (cq.Workplane("XY").workplane(offset=z[0]).ellipse(a, b).ellipse(a - head.RIM_WIDTH, b - head.RIM_WIDTH)
                 .extrude(z[1] - z[0]).translate((0, p.HEAD_CENTER_Y, 0)))

    touched = [angle for angle, rib in ribs.items() if common(rib, grown_rim) > NO_VOLUME_MM3]

    assert touched == []


def test_every_rib_grips_the_rim_with_a_lip_below_and_above(ribs: dict[int, cq.Shape]) -> None:
    for angle, rib in ribs.items():
        plane = head_form.rib_plane(angle)
        rim = section_edge(RIM_SEMI_AXES, plane.azimuth_deg, plane.offset)
        lower = _on_plane(angle, (rim - 3.5, rim - 0.5), 0.6, (p.HEAD_WHEEL_Z - 2.4, p.HEAD_WHEEL_Z - 0.2))
        upper = _on_plane(angle, (rim - 3.5, rim - 0.5), 0.6, (p.HEAD_WHEEL_Z + 4.2, p.HEAD_WHEEL_Z + 6.4))

        assert is_solid_there(rib, lower), angle
        assert is_solid_there(rib, upper), angle


def test_rib_web_outside_the_rim_notch_is_solid_and_thick_enough(ribs: dict[int, cq.Shape]) -> None:
    grown = tuple(axis + FIT_GAP_MM for axis in RIM_SEMI_AXES)
    z = (p.HEAD_WHEEL_Z - 0.05, p.HEAD_WHEEL_Z + 0.3)

    webs = {angle: head_form.rim_web(angle) for angle in ribs}

    for angle, rib in ribs.items():
        plane = head_form.rib_plane(angle)
        back = max(section_edge(grown, plane.azimuth_deg, w) for w in plane.faces(RIB_HEIGHT_ON_BED_MM))
        web = _on_plane(angle, (back + 0.1, back + webs[angle] - 0.15), 0.7, z)
        assert is_solid_there(rib, web), angle
    assert min(webs.values()) >= MIN_RIM_WEB_MM
    assert max(webs.values()) <= p.HEAD_FORM_RIM_WEB


def test_wheel_spoke_ribs_stop_before_the_rim(wheel: cq.Shape) -> None:
    far = 150.0
    stop_x, stop_y = (axis - head.RIM_WIDTH - SPOKE_RIB_SETBACK_MM + SECTION_TOLERANCE_MM for axis in RIM_SEMI_AXES)
    below = (p.HEAD_WHEEL_Z - head.SLEEVE_LENGTH - 1.0, p.HEAD_WHEEL_Z - 0.01)
    cy = p.HEAD_CENTER_Y
    outside = box((-far, far), (cy - far, cy + far), below).cut(
        box((-stop_x, stop_x), (cy - stop_y, cy + stop_y), (below[0] - 1.0, below[1] + 1.0)))
    under_spoke = box((stop_x - 3.0, stop_x - 0.2), (cy - 1.0, cy + 1.0), (p.HEAD_WHEEL_Z - 5.0, p.HEAD_WHEEL_Z - 0.2))

    beyond = common(wheel, outside)

    assert beyond == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert is_solid_there(wheel, under_spoke)                 # the ribs are still there, up to the setback


def test_wheel_is_one_solid_with_its_holes_and_weighs_less(wheel: cq.Shape) -> None:
    density = p.DENSITY_PLA * p.PRINT_FILL_FACTOR
    through = (p.HEAD_WHEEL_Z - 1.0, p.HEAD_WHEEL_THICKNESS + 2.0)
    holes = [*(_rim_station(angle) for angle in head.SHELL_TAB_ANGLES), *CAMERA_HOLES]

    blocked = [point for point in holes
               if common(wheel, rod("Z", (*point, through[0]), through[1], 2.0)) > NO_VOLUME_MM3]

    assert len(wheel.Solids()) == 1 and wheel.isValid()
    assert blocked == []
    assert wheel.Volume() * density == pytest.approx(WHEEL_MASS_G, abs=0.3)
    assert wheel.Volume() == pytest.approx(WHEEL_VOLUME_MM3, abs=0.5)
    assert wheel.Volume() < PRE_MERGE_WHEEL_VOLUME_MM3


def test_form_bolts_pass_through_rib_lips_and_rim_holes(ribs: dict[int, cq.Shape], wheel: cq.Shape) -> None:
    z = (p.HEAD_WHEEL_Z - 8.0, p.HEAD_WHEEL_THICKNESS + 16.0)
    lips = ((p.HEAD_WHEEL_Z - 2.4, 2.2), (p.HEAD_WHEEL_Z + p.HEAD_WHEEL_THICKNESS + 0.2, 2.2))

    for angle, expected in BOLT_STATIONS.items():
        station = _rim_station(angle)
        pin = rod("Z", (*station, z[0]), z[1], M3_SHANK_D)
        collars = [rod("Z", (*station, start), length, 6.0).cut(rod("Z", (*station, start - 1.0), length + 2.0, 3.6))
                   for start, length in lips]

        assert station == pytest.approx(expected, abs=SECTION_TOLERANCE_MM)
        assert common(ribs[angle], pin) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
        assert common(wheel, pin) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
        assert all(is_solid_there(ribs[angle], collar) for collar in collars), angle
    assert set(BOLT_STATIONS) <= set(head.SHELL_TAB_ANGLES)


def test_camera_holes_stay_free_and_a_free_station_meets_only_its_own_rib(pieces: dict[str, head_form.Piece]) -> None:
    z = (p.HEAD_WHEEL_Z + p.HEAD_WHEEL_THICKNESS / 2 - 15.0, 30.0)
    station_pins = {angle: rod("Z", (*point, z[0]), z[1], 6.0) for angle, point in FREE_STATIONS.items()}
    camera_pins = [rod("Z", (*point, z[0]), z[1], 4.0) for point in CAMERA_HOLES]

    on_camera = [name for name, piece in pieces.items() for pin in camera_pins
                 if common(piece.shape, pin) > NO_VOLUME_MM3]
    on_station = {angle: sorted(name for name, piece in pieces.items() if common(piece.shape, pin) > NO_VOLUME_MM3)
                  for angle, pin in station_pins.items()}

    assert on_camera == []
    # The spec wants stations 90 and 270 untouched, but it also puts a plain rib on each of them: the
    # rib's two clip lips lie over the hole. Nothing else may be there.
    assert on_station == {angle: [head_form.rib_name(angle)] for angle in FREE_STATIONS}


def test_pieces_lie_on_or_inside_the_form_surface(pieces: dict[str, head_form.Piece]) -> None:
    worst = {}
    for name, piece in pieces.items():
        points = _vertices(piece.shape)
        below_pole = points[points[:, 2] < POLE_Z]
        worst[name] = float(_ellipsoid_function(below_pole, FORM_SEMI_AXES).max())

    assert {name: value for name, value in worst.items() if value > FORM_FUNCTION_LIMIT} == {}
    assert max(worst.values()) > 0.999                        # and the lantern does reach the form surface


def test_only_the_crown_toggle_stands_outside_the_dressed_envelope(pieces: dict[str, head_form.Piece]) -> None:
    envelope = (p.HEAD_WIDTH / 2, p.HEAD_DEPTH / 2, p.HEAD_HEIGHT / 2)

    outside = sorted(name for name, piece in pieces.items()
                     if _ellipsoid_function(_vertices(piece.shape), envelope).max() > 1.0)
    top = pieces["head_form_crown_arc_a"].shape.BoundingBox().zmax

    assert outside == ["head_form_crown_arc_a"]
    assert top == pytest.approx(p.TOTAL_HEIGHT + TOGGLE_PROUD_MM, abs=1e-6)


def test_chin_ring_opening_passes_neck_tube_sleeve_and_flange(pieces: dict[str, head_form.Piece]) -> None:
    outline = pieces["head_form_chin_ring"].shape.BoundingBox()
    width = p.HEAD_FORM_RING_WIDTH["chin"]
    opening = (outline.xlen - 2 * width, outline.ylen - 2 * width)
    flange = rod("Z", (0, p.HEAD_CENTER_Y, outline.zmin - 5.0), 12.0, head.NECK_FLANGE_D + 2.0)
    sleeve_path = rod("Z", (0, p.HEAD_CENTER_Y, outline.zmin - 5.0), 60.0, head.SLEEVE_OUTER_D + 10.0)

    in_the_way = [name for name, piece in pieces.items()
                  if common(piece.shape, flange) + common(piece.shape, sleeve_path) > NO_VOLUME_MM3]

    assert opening == pytest.approx((79.4, 69.2), abs=0.05)
    assert min(opening) - p.NECK_TUBE_OUTER_D >= MIN_NECK_ROOM_MM
    assert in_the_way == []


def test_sleeve_screws_stay_reachable_between_the_ribs(pieces: dict[str, head_form.Piece], wheel: cq.Shape) -> None:
    z = p.HEAD_WHEEL_Z - head.SLEEVE_LENGTH / 2
    start = head.SLEEVE_OUTER_D / 2 + 0.5
    gaps, blocked = {}, []
    for angle in head.SLEEVE_SCREW_ANGLES:
        turn = math.radians(angle)
        along = cq.Vector(math.cos(turn), math.sin(turn), 0)
        origin = cq.Vector(0, p.HEAD_CENTER_Y, z)
        axis = cq.Edge.makeLine(origin + along * start, origin + along * (start + DRIVER_LENGTH_MM))
        driver = (rod("X", (start, 0, z), DRIVER_LENGTH_MM, DRIVER_SHAFT_D)
                  .rotate((0, 0, 0), (0, 0, 1), angle).translate((0, p.HEAD_CENTER_Y, 0)))
        blocked += [name for name, piece in pieces.items() if common(piece.shape, driver) > NO_VOLUME_MM3]
        blocked += ["head_wheel"] if common(wheel, driver) > NO_VOLUME_MM3 else []
        gaps[angle] = min(piece.shape.distance(axis) for name, piece in pieces.items() if "rib" in name)

    assert blocked == []
    assert min(gaps.values()) >= MIN_SCREW_TO_RIB_MM
    assert len(gaps) == 3


# --- the skin ----------------------------------------------------------------------------------

def test_facets_between_neighbouring_ribs_stay_shallow() -> None:
    bays = {z: head_form.facet_depths(z) for z in FACET_HEIGHTS}

    over_limit = {angle for depths in bays.values() for angle, depth in depths.items() if depth > MAX_FACET_DEPTH_MM}
    worst = max(head_form.facet_depth(z) for z in FACET_HEIGHTS)

    assert all(len(depths) == len(p.HEAD_FORM_RIB_ANGLES) for depths in bays.values())
    assert worst <= FACET_DEPTH_WAIVER_MM
    assert over_limit <= set(BOLT_STATIONS)                   # only the bays widened by a bolt rib's offset
    assert min(min(depths.values()) for depths in bays.values()) > 1.0   # twelve ribs are not a smooth ellipse


def test_skin_points_used_for_the_facets_lie_on_the_rib_edges(ribs: dict[int, cq.Shape]) -> None:
    z = p.HEAD_CENTER_Z
    for angle, rib in ribs.items():
        x, y = head_form.skin_point(angle, z)
        plane = head_form.rib_plane(angle)
        s = math.hypot(x, y - p.HEAD_CENTER_Y)
        inside = _on_plane(angle, (s - 1.0, s - 0.2), 0.3, (z - 0.4, z + 0.4))
        outside = _on_plane(angle, (s + 0.2, s + 1.0), 0.3, (z - 0.4, z + 0.4))

        assert is_solid_there(rib, inside), angle
        assert common(rib, outside) == pytest.approx(0.0, abs=NO_VOLUME_MM3), angle
        assert abs(plane.offset) <= 3.2


# --- how the pieces join -------------------------------------------------------------------------

def test_every_rib_passes_through_its_slot_in_each_ring(pieces: dict[str, head_form.Piece],
                                                        ribs: dict[int, cq.Shape]) -> None:
    hoop = cq.Compound.makeCompound([pieces["head_form_hoop_minus_x"].shape, pieces["head_form_hoop_plus_x"].shape])
    rings = {"chin": pieces["head_form_chin_ring"].shape, "crown": pieces["head_form_crown_ring"].shape, "hoop": hoop}
    hoop_width = p.HEAD_FORM_RING_WIDTH["hoop"]

    for angle, rib in ribs.items():
        for name in ("chin", "crown"):                        # slots from the outer edge: the rib's outer 2 mm
            edge, (z0, z1) = _ring_radius(name, angle), RING_Z[name]
            tongue = _on_plane(angle, (edge - SLOT_KEEP_MM + 0.2, edge - 0.3), 0.6, (z0 + 0.1, z1 - 0.1))
            assert is_solid_there(rib, tongue), (name, angle)
            assert common(rings[name], tongue) == pytest.approx(0.0, abs=NO_VOLUME_MM3), (name, angle)
        edge, (z0, z1) = _ring_radius("hoop", angle), RING_Z["hoop"]
        web = _on_plane(angle, (edge - hoop_width - 1.5, edge - hoop_width + 1.5), 0.6, (z0 + 0.1, z1 - 0.1))
        band = _on_plane(angle, (edge - 1.6, edge - 0.3), 0.6, (z0 + 0.1, z1 - 0.1))
        assert is_solid_there(rib, web), angle                # the rib crosses the hoop through its inner slot
        assert common(hoop, web) == pytest.approx(0.0, abs=NO_VOLUME_MM3), angle
        assert is_solid_there(hoop, band), angle              # the hoop's outer strip lies in the rib's notch
        assert common(rib, band) == pytest.approx(0.0, abs=NO_VOLUME_MM3), angle


def test_hoop_halves_lap_into_one_closed_ring(pieces: dict[str, head_form.Piece]) -> None:
    minus, plus = pieces["head_form_hoop_minus_x"].shape, pieces["head_form_hoop_plus_x"].shape
    a, b = RING_SECTIONS["hoop"]
    z0, z1 = RING_Z["hoop"]
    middle = (z0 + z1) / 2
    y = p.HEAD_CENTER_Y + b - 2.0
    lower = box((1.5, HOOP_LAP_MM / 2 - 0.5), (y - 1.0, y + 1.0), (z0 + 0.1, middle - 0.1))
    upper = box((1.5, HOOP_LAP_MM / 2 - 0.5), (y - 1.0, y + 1.0), (middle + 0.1, z1 - 0.1))

    reach = (max(vertex.X for vertex in minus.Vertices()), min(vertex.X for vertex in plus.Vertices()))

    assert reach == pytest.approx((HOOP_LAP_MM / 2, -HOOP_LAP_MM / 2), abs=1e-6)
    assert is_solid_there(minus, lower) and is_solid_there(plus, upper)   # lower tongues on -X, upper on +X
    assert common(minus, plus) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert minus.Volume() == pytest.approx(plus.Volume(), rel=0.02)
    assert head_form.flat(pieces["head_form_hoop_minus_x"]).BoundingBox().xlen == pytest.approx(
        a + HOOP_LAP_MM / 2, abs=SECTION_TOLERANCE_MM)


def test_crown_arcs_cross_in_a_halving_joint_and_carry_the_toggle(pieces: dict[str, head_form.Piece]) -> None:
    arc_a, arc_b = pieces["head_form_crown_arc_a"].shape, pieces["head_form_crown_arc_b"].shape
    crown = pieces["head_form_crown_ring"].shape
    cy = p.HEAD_CENTER_Y
    bar = box((-0.3, 0.3), (cy - 0.3, cy + 0.3), (p.TOTAL_HEIGHT + 0.6, p.TOTAL_HEIGHT + 2.4))
    a_at_pole = box((-0.3, 0.3), (cy - 0.3, cy + 0.3), (POLE_Z - 2.4, POLE_Z - 0.1))
    b_at_pole = box((-0.3, 0.3), (cy - 0.3, cy + 0.3), (POLE_Z - 4.9, POLE_Z - 2.6))
    long_side = [max(piece.BoundingBox().xlen, piece.BoundingBox().ylen)
                 for piece in (head_form.flat(pieces["head_form_crown_arc_a"]),
                               head_form.flat(pieces["head_form_crown_arc_b"]))]

    assert is_solid_there(arc_a, bar) and is_solid_there(arc_a, a_at_pole) and is_solid_there(arc_b, b_at_pole)
    assert common(arc_a, arc_b) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert arc_b.BoundingBox().zmax <= POLE_Z + 1e-6
    assert arc_a.BoundingBox().zmin == pytest.approx(RING_Z["crown"][0], abs=1e-6)     # tabs reach into the ring
    assert common(crown, arc_a) + common(crown, arc_b) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert long_side == pytest.approx([101.5, 101.5], abs=0.3)


# --- mass and bill of materials ----------------------------------------------------------------

def test_head_form_mass_is_what_the_spec_states() -> None:
    parts = head_form.parts()
    printed = [part for part in parts if part.kind == m.PRINTED]

    printed_mass = sum(part.mass_g for part in printed)
    total = sum(part.mass_g for part in parts)

    assert MASS_RANGE_G[0] <= printed_mass <= MASS_RANGE_G[1]
    assert total <= MAX_MASS_WITH_FASTENERS_G
    assert total + p.HEAD_COVER_MASS_LIMIT <= assembly.HEAD_SHELL_TARGET_MASS


def test_head_form_saves_mass_on_the_head_and_on_the_whole_robot(build: tuple[str, list[m.Part]]) -> None:
    compute, built = build
    form = [part for part in built if part.name.startswith("head_form_")]
    cover = next(extra for extra in checks.EXTRAS if extra.name == "head_cover")
    shell = next(part for part in built if part.name == "head_shell")

    dressed_head = sum(part.mass_g for part in form) + cover.mass_g
    total = checks.summarize(checks.mass_rows(built))["total_g"]

    assert len(form) == PIECE_COUNT + 1                        # eighteen prints and the fastener set
    assert cover.mass_g == p.HEAD_COVER_MASS_LIMIT and cover.turns_with_torso
    assert shell.mass_g == 0.0                                 # the reference envelope is no longer counted
    assert dressed_head <= HEAD_BUDGET_G == assembly.HEAD_SHELL_TARGET_MASS
    assert total <= PRE_MERGE_TOTAL_G[compute] + SERVO_MASS_ADDED_SINCE_MERGE_G - MIN_ROBOT_SAVING_G


def test_parts_are_solid_petg_prints_plus_one_purchased_fastener_set() -> None:
    parts = head_form.parts()
    printed = [part for part in parts if part.kind == m.PRINTED]
    bought = [part for part in parts if part.kind == m.PURCHASED]

    assert len(printed) == PIECE_COUNT and len(bought) == 1
    assert all(part.material == "PETG" for part in printed)
    assert all(part.mass_g == pytest.approx(part.shape.Volume() * p.DENSITY_PETG) for part in printed)
    assert bought[0].mass_g == pytest.approx(1.2)
    assert len({part.name for part in parts}) == len(parts)


def test_fastener_set_fits_the_bolt_ribs_and_the_wheel(pieces: dict[str, head_form.Piece], wheel: cq.Shape) -> None:
    fasteners = head_form.fasteners().shape
    lip_bottom = p.HEAD_WHEEL_Z - 2.6
    envelope = (p.HEAD_WIDTH / 2, p.HEAD_DEPTH / 2, p.HEAD_HEIGHT / 2)

    hits = [name for name, piece in pieces.items() if common(piece.shape, fasteners) > NO_VOLUME_MM3]
    on_wheel = common(wheel, fasteners)
    heads_under_lips = [fasteners.BoundingBox().zmax > p.HEAD_WHEEL_Z + 6.6, fasteners.BoundingBox().zmin < lip_bottom]

    assert len(fasteners.Solids()) == 2 * len(BOLT_STATIONS)   # a screw and a nut per station
    assert hits == []                                          # the pan head needs the pocket in the rib face
    assert _ellipsoid_function(_vertices(fasteners), envelope).max() < 1.0
    assert on_wheel == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert all(heads_under_lips)


# --- guards ---------------------------------------------------------------------------------------

def test_wrong_volume_or_a_stray_solid_is_refused() -> None:
    block = box((0, 2), (0, 3), (0, 4)).val()
    elsewhere = box((10, 12), (0, 3), (0, 4)).val()
    two = cq.Compound.makeCompound([block, elsewhere])

    accepted = head_form.require_solid(block, "block", 24.0, 0.01, inside=block)

    assert accepted.Volume() == pytest.approx(24.0)
    with pytest.raises(GeometryError, match="volume"):
        head_form.require_solid(block, "block", 20.0, 0.5)
    with pytest.raises(GeometryError, match="outside"):
        head_form.require_solid(block, "block", 24.0, 0.01, inside=elsewhere)
    with pytest.raises(GeometryError):
        head_form.require_solid(two, "two blocks", 48.0, 0.01)


def test_hoop_halves_of_the_wrong_extent_are_refused(pieces: dict[str, head_form.Piece]) -> None:
    minus, plus = pieces["head_form_hoop_minus_x"].shape, pieces["head_form_hoop_plus_x"].shape
    whole = cq.Compound.makeCompound([minus, plus])
    shifted = minus.translate((1.0, 0.0, 0.0))                # right volume, wrong place
    lifted = plus.translate((0.0, 0.0, 1.0))
    outline = head_form.geometry_box(whole)
    slab = box((outline.xmin, outline.xmax), (outline.ymin, outline.ymax), (outline.zmin, outline.zmax)).val()

    head_form.require_hoop_halves(minus, plus, whole)

    with pytest.raises(GeometryError, match="spans x"):
        head_form.require_hoop_halves(plus, minus, whole)     # each half on the other side
    with pytest.raises(GeometryError, match="spans x"):
        head_form.require_hoop_halves(shifted, plus, whole)
    with pytest.raises(GeometryError, match="outside the hoop"):
        head_form.require_hoop_halves(minus, lifted, whole)
    with pytest.raises(GeometryError, match="hold"):
        head_form.require_hoop_halves(minus, plus, slab)        # same extent, but not what the halves hold


def test_unknown_ring_name_is_refused() -> None:
    with pytest.raises(GeometryError, match="no ring"):
        head_form.ring("waist")
