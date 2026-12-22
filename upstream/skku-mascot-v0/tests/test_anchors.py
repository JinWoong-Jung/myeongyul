"""Costume anchors (snap studs on the lid screws) and the arm range of the dressed robot."""
from __future__ import annotations

import math

import cadquery as cq
import pytest
from probes import NO_VOLUME_MM3, common, parts_hit

from cad import anchors, assembly, frame, limbs, model as m, params as p
from cad.solid import box, rod

STUD_D, STUD_HEIGHT, STUD_MASS_G = 10.5, 6.0, 0.9
MIN_FINGER_ROOM_MM = 20.0            # lid top to the dressed head, straight above each stud
MIN_ROOM_ABOVE_STUD_MM = 14.0        # what is left of it above a 6 mm stud
MIN_HAND_TO_DRESSED_HEAD_MM = 9.0
FORWARD_LIMIT_DEG, BACKWARD_LIMIT_DEG = 135.0, 150.0
ARM_VOLUME_MM3 = 39_934.20           # the arm as built (no sleeve seat)
ARM_VOLUME_TOLERANCE_MM3 = 0.5


def _dressed_head() -> cq.Shape:
    """The dressed head as a solid: the 232 x 206 x 208 envelope."""
    sphere = cq.Solid.makeSphere(1.0, angleDegrees1=-90, angleDegrees2=90, angleDegrees3=360)
    semi = (p.HEAD_WIDTH / 2, p.HEAD_DEPTH / 2, p.HEAD_HEIGHT / 2)
    scaled = sphere.transformGeometry(cq.Matrix([[semi[0], 0, 0, 0], [0, semi[1], 0, 0], [0, 0, semi[2], 0]]))
    return scaled.translate(cq.Vector(0, p.HEAD_CENTER_Y, p.HEAD_CENTER_Z))


def _envelope_underside(x: float, y: float) -> float:
    a, b, c = p.HEAD_WIDTH / 2, p.HEAD_DEPTH / 2, p.HEAD_HEIGHT / 2
    return p.HEAD_CENTER_Z - c * math.sqrt(1.0 - (x / a) ** 2 - ((y - p.HEAD_CENTER_Y) / b) ** 2)


# --- snap studs --------------------------------------------------------------------------------

def test_snap_studs_sit_on_the_four_lid_screws() -> None:
    studs = anchors.snap_studs()
    outlines = [solid.BoundingBox() for solid in studs.shape.Solids()]

    centres = sorted(((box_.xmin + box_.xmax) / 2, (box_.ymin + box_.ymax) / 2) for box_ in outlines)
    flat_centres = [value for centre in centres for value in centre]

    assert flat_centres == pytest.approx([value for point in sorted(frame.lid_screw_points()) for value in point])
    assert flat_centres == pytest.approx([-48.5, -33.5, -48.5, 16.5, 48.5, -33.5, 48.5, 16.5])
    assert all(box_.zmin == pytest.approx(p.FRAME_TOP_Z) and box_.zlen == pytest.approx(STUD_HEIGHT)
               for box_ in outlines)
    assert all(box_.xlen == pytest.approx(STUD_D, abs=1e-6) for box_ in outlines)
    assert studs.kind == m.PURCHASED and studs.mass_g == pytest.approx(4 * STUD_MASS_G)


def test_snap_studs_touch_nothing_on_the_robot_or_the_head_form(parts: list[m.Part]) -> None:
    studs = anchors.snap_studs().shape
    screw_pins = [rod("Z", (x, y, p.FRAME_TOP_Z - 3.0), STUD_HEIGHT + 4.0, 2.9) for x, y in frame.lid_screw_points()]

    hits = parts_hit(studs, parts, ignore=("head_shell", "shoulder_snaps"))
    screw_blocked = [common(studs, pin) > NO_VOLUME_MM3 for pin in screw_pins]

    assert "shoulder_snaps" in {part.name for part in parts}   # the assembly carries them
    assert {part.name for part in parts} >= {"head_wheel", "head_form_chin_ring", "arm_left", "arm_right"}
    assert hits == []
    assert screw_blocked == [False] * 4                       # the lid screw still passes through each stud


def test_snap_studs_leave_finger_room_under_the_dressed_head() -> None:
    points = frame.lid_screw_points()

    above_lid = [_envelope_underside(x, y) - p.FRAME_TOP_Z for x, y in points]
    above_stud = [room - STUD_HEIGHT for room in above_lid]

    assert min(above_lid) >= MIN_FINGER_ROOM_MM               # spec: 20.8 mm front pair, 26.2 mm rear pair
    assert min(above_stud) >= MIN_ROOM_ABOVE_STUD_MM
    assert sorted(round(room, 1) for room in above_lid) == [20.8, 20.8, 26.2, 26.2]


# --- the arms of the dressed robot ----------------------------------------------------------------

@pytest.fixture(scope="module")
def arms() -> dict[int, cq.Shape]:
    return {side: limbs.arm(side).val() for side in (assembly.LEFT, assembly.RIGHT)}


def test_arm_is_one_solid_of_the_known_volume_mirrored_left_to_right(arms: dict[int, cq.Shape]) -> None:
    left, right = arms[assembly.LEFT], arms[assembly.RIGHT]

    assert all(len(arm.Solids()) == 1 and arm.isValid() for arm in arms.values())
    # Absolute volume: the fuse of the lofted limb and the hand sphere neither lost nor added material.
    assert left.Volume() == pytest.approx(ARM_VOLUME_MM3, abs=ARM_VOLUME_TOLERANCE_MM3)
    assert left.Volume() == pytest.approx(right.Volume(), rel=1e-6)
    assert left.BoundingBox().xmin == pytest.approx(-right.BoundingBox().xmax, abs=1e-6)


def test_raised_arm_keeps_its_distance_from_the_dressed_head(arms: dict[int, cq.Shape]) -> None:
    envelope = _dressed_head()
    start = cq.Vector(0, p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z)
    end = cq.Vector(1, p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z)

    forward = arms[assembly.LEFT].rotate(start, end, -p.ARM_SWING_LIMIT_FORWARD_DEG).distance(envelope)
    backward = arms[assembly.LEFT].rotate(start, end, p.ARM_SWING_LIMIT_DEG).distance(envelope)

    assert p.ARM_SWING_LIMIT_FORWARD_DEG == FORWARD_LIMIT_DEG and p.ARM_SWING_LIMIT_DEG == BACKWARD_LIMIT_DEG
    assert forward >= MIN_HAND_TO_DRESSED_HEAD_MM             # spec: 11.4 mm
    assert backward >= MIN_HAND_TO_DRESSED_HEAD_MM            # spec: 9.5 mm


def test_snap_studs_are_bored_cylinders_of_the_stated_size() -> None:
    studs = anchors.snap_studs().shape
    probe = box((-60, 60), (-45, 25), (p.FRAME_TOP_Z, p.FRAME_TOP_Z + STUD_HEIGHT))
    ring_area = math.pi * ((STUD_D / 2) ** 2 - (p.M3_CLEARANCE / 2) ** 2)

    volume = common(studs, probe)

    assert volume == pytest.approx(4 * ring_area * STUD_HEIGHT, rel=1e-4)
    assert studs.Volume() == pytest.approx(volume, rel=1e-6)
