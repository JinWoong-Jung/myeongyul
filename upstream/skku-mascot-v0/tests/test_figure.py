"""Detail figure: part categories, panel contents, label layout and the composed sheet."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from cad import actuators, model as m, solid
from cad.render import Layer, Projection, Shading, render
from cad import params as p
from figure import expected, fabric, panels, sheet, style

CUBE = solid.box((0, 10), (0, 10), (0, 10))


def _part(name: str, kind: str = m.PURCHASED) -> m.Part:
    return m.Part(name, solid.as_shape(CUBE), kind, (0.5, 0.5, 0.5), 1.0)


def _projection(size: tuple[int, int] = (400, 300)) -> Projection:
    return Projection(np.zeros(3), np.array([1.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0]), 1.0, size)


@pytest.mark.parametrize(("name", "kind", "expected"), [
    ("phonebot_servos", m.BASE, style.ACTUATOR), ("shoulder_servo_left", m.PURCHASED, style.ACTUATOR),
    ("compute_pi5", m.PURCHASED, style.COMPUTE), ("shoe_toe_left", m.PRINTED, style.SOFT),
    ("phonebot_printed", m.BASE, style.STRUCTURE), ("torso_tub", m.PRINTED, style.STRUCTURE),
    ("battery_3s", m.BASE, style.MODULE), ("a_part_added_later", m.PURCHASED, style.MODULE),
])
def test_every_part_falls_into_one_category(name: str, kind: str, expected: style.Category) -> None:
    assert style.category(_part(name, kind)) is expected


def test_one_leg_has_six_joint_axes_and_the_sticks_have_no_outline() -> None:
    sticks = style.leg_axes(-1)

    assert len(sticks) == 6
    assert all(stick.color == style.AXIS_COLOR and not stick.edges for stick in sticks)


def test_main_view_cuts_the_covers_open_and_never_draws_the_reference_head_shell() -> None:
    cover = m.Part("torso_tub", solid.as_shape(solid.box((-20, 20), (-20, 20), (350, 360))), m.PRINTED,
                   (0.5, 0.5, 0.5), 1.0)
    parts = [cover, _part("battery_3s", m.BASE), _part("head_shell", m.REFERENCE)]

    drawn = panels.layers(panels.MAIN, parts)

    assert len(drawn) == 2                                   # the reference shell is skipped
    assert drawn[0].shape.Volume() < cover.shape.Volume()    # the front-right corner of the cover is gone
    assert drawn[0].shape.BoundingBox().xmax == pytest.approx(20.0)
    assert drawn[1].shape.Volume() == pytest.approx(1000.0)  # modules are never cut


def test_inset_shows_only_its_own_parts_plus_the_axis() -> None:
    parts = [_part("shoulder_servo_right"), _part("shoulder_servo_left"), _part("battery_3s", m.BASE)]

    drawn = panels.layers(panels.SHOULDER, parts)

    assert len(drawn) == 2                                   # the right servo and the red axis stick
    assert drawn[-1].color == style.AXIS_COLOR


def test_main_view_names_every_xc430_case_of_the_left_leg_and_the_hip_guard() -> None:
    # Arrange
    cases = [actuators.hip_roll_case_centre(1), actuators.ankle_pitch_case_centre(1)]
    # Act
    notes = panels.MAIN.notes
    # Assert
    xc430 = [note for note in notes if "XC430" in note.text]
    assert [note.point for note in xc430] == [pytest.approx(case) for case in cases]
    assert len(xc430) * 2 == len(actuators.XC430_JOINTS)        # the main view labels the left leg only
    assert any(note.part.startswith("hip_guard_") for note in notes if note.part)


def test_labels_keep_their_distance_and_stay_inside_the_rows() -> None:
    notes = tuple(panels.Note(f"n{i}", panels.RIGHT, point=(0.0, 0.0, float(i))) for i in range(4))
    panel = panels.Panel("p", "", "front", None, (panels.EVERYTHING,), notes=notes)

    placed = panels.callouts(panel, [], "pi5", _projection(), (50.0, 350.0), (40.0, 280.0))

    rows = [note.label_px[1] for note in placed]
    assert all(later - earlier >= panels.LABEL_GAP_PX for earlier, later in zip(rows, rows[1:]))
    assert max(rows) <= 280.0
    assert {note.anchor for note in placed} == {"lm"} and {note.label_px[0] for note in placed} == {350.0}


def test_label_of_a_missing_part_is_left_out_with_a_warning(caplog: pytest.LogCaptureFixture) -> None:
    panel = panels.Panel("p", "", "front", None, (panels.EVERYTHING,),
                         notes=(panels.Note("gone", panels.LEFT, "no_such_part"),))

    with caplog.at_level("WARNING"):
        placed = panels.callouts(panel, [_part("battery_3s")], "pi5", _projection(), (50.0, 350.0), (40.0, 280.0))

    assert placed == []
    assert "no_such_part" in caplog.text


def test_default_shading_is_the_shaded_cad_look_and_line_art_is_flatter(tmp_path: Path) -> None:
    layer = Layer(solid.as_shape(CUBE), (0.2, 0.4, 0.8))
    shaded, flat = tmp_path / "shaded.png", tmp_path / "flat.png"

    render([layer], "iso", shaded, (160, 160))
    render([layer], "iso", flat, (160, 160), shading=style.LINE_ART)

    assert Shading() == Shading(0.32, 0.68, 0.08, 1.0)
    with Image.open(shaded) as a, Image.open(flat) as b:
        assert sum(a.convert("L").getextrema()) < sum(b.convert("L").getextrema()) + 255   # flat fill is not darker
        assert a.tobytes() != b.tobytes()


def test_ring_cut_leaves_the_corners_white_and_keeps_the_middle() -> None:
    picture = Image.new("RGB", (200, 200), (10, 120, 200))

    cut = sheet._in_ring(picture)

    assert cut.getpixel((2, 2)) == (255, 255, 255)
    assert cut.getpixel((100, 100)) == (10, 120, 200)


def test_sheet_places_every_panel_and_draws_the_legend(tmp_path: Path) -> None:
    parts = [_part("torso_tub", m.PRINTED), _part("shoulder_servo_right"), _part("compute_pi5")]
    small = sheet.Slot((0, 0), (300, 240), (200, 200), (60.0, 240.0), (40.0, 220.0), round=True)

    area = sheet.draw_panel(panels.SHOULDER, small, parts, "pi5", tmp_path)
    page = sheet.assemble([(small, area)])

    assert area.size == (300, 240)
    assert page.size == sheet.SHEET_SIZE
    swatch = page.getpixel((sheet.LEGEND_AT[0] + 5, sheet.LEGEND_AT[1] + 5))
    assert swatch == tuple(round(channel * 255) for channel in style.ACTUATOR.color)


def test_mask_marks_only_the_asked_fabric() -> None:
    cloth = Layer(solid.as_shape(CUBE), (0.1, 0.2, 0.7), edges=False)
    scene = [(cloth, fabric.SATIN), (Layer(solid.as_shape(CUBE), (0.9, 0.9, 0.9)), "")]

    satin, fleece = fabric.mask_layers(scene, fabric.SATIN), fabric.mask_layers(scene, fabric.FLEECE)

    assert [layer.color for layer in satin] == [fabric.MARK, fabric.BLACK]
    assert [layer.color for layer in fleece] == [fabric.BLACK, fabric.BLACK]
    assert all(layer.shading == fabric.UNLIT for layer in satin)


def test_grain_changes_the_picture_only_where_the_fabric_shows() -> None:
    picture = Image.new("RGB", (60, 40), (120, 120, 120))
    mask = Image.new("RGB", (60, 40), (255, 255, 255))            # white background: not cloth
    mask.paste((255, 0, 0), (0, 0, 30, 40))                        # left half shows the fabric

    grained = np.asarray(fabric.grain(picture, {fabric.FLEECE: mask}), dtype=int)

    assert (grained[:, 30:] == 120).all()
    assert grained[:, :30].std() > 1.0
    assert np.array_equal(grained, np.asarray(fabric.grain(picture, {fabric.FLEECE: mask}), dtype=int))


@pytest.mark.parametrize("kind", fabric.KINDS)
def test_every_fabric_has_a_small_zero_centred_grain(kind: str) -> None:
    field = fabric.texture(kind, (80, 60))

    assert field.shape == (60, 80)
    assert abs(field.mean()) < 0.02 and 0.005 < np.abs(field).max() < 0.25


def test_main_view_is_a_front_view_with_the_expected_look_and_the_insets_have_none() -> None:
    assert panels.MAIN.view == "front" and panels.MAIN.expected_look
    assert not any(panel.expected_look for panel in panels.INSETS)


FRONT_MM_PER_PX = 0.5                # scale of the made-up front view used below
SEAM_TOLERANCE_PX = 1
MARK = (10, 200, 30, 255)            # colour of the stand-in picture
CLEAR_BAND_PX = 200                  # transparent strip at the stand-in's left edge
STAND_IN_SIZE = (expected.CENTRE_X + 300, expected.SOLE_Y + 100)


def _front_view(size: tuple[int, int] = (800, 1500)) -> Projection:
    centre = np.array([0.0, p.HEAD_CENTER_Y, p.TOTAL_HEIGHT / 2])
    return Projection(centre, np.array([1.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0]), FRONT_MM_PER_PX, size)


def test_expected_look_asset_is_a_cut_out_with_its_landmarks_inside() -> None:
    with Image.open(expected.ASSET) as asset:
        size, bands = asset.size, asset.getbands()
        corner = asset.getpixel((2, 2))[3]
        middle = asset.getpixel((expected.CENTRE_X - 100, expected.CHIN_Y - 250))[3]

    assert bands == ("R", "G", "B", "A")
    assert 0 < expected.CENTRE_X < size[0] and 0 < expected.CHIN_Y < expected.SOLE_Y < size[1]
    assert corner == 0 and middle == 255        # clear around the figure, opaque on the face


def test_expected_look_is_scaled_from_chin_to_sole_and_set_on_the_centre_plane() -> None:
    proj = _front_view()

    scale, (left, top) = expected.placement(proj)

    chin_to_sole_px = p.HEAD_BOTTOM_Z / FRONT_MM_PER_PX
    assert scale == pytest.approx(chin_to_sole_px / (expected.SOLE_Y - expected.CHIN_Y))
    assert left + expected.CENTRE_X * scale == pytest.approx(proj.to_px((0.0, 0.0, 0.0))[0], abs=SEAM_TOLERANCE_PX)
    assert top + expected.SOLE_Y * scale == pytest.approx(proj.to_px((0.0, 0.0, 0.0))[1], abs=SEAM_TOLERANCE_PX)
    assert top + expected.CHIN_Y * scale == pytest.approx(proj.to_px((0.0, 0.0, p.HEAD_BOTTOM_Z))[1],
                                                          abs=SEAM_TOLERANCE_PX)


def test_overlay_covers_only_the_robots_right_half_and_keeps_the_render() -> None:
    # Arrange
    proj = _front_view()
    render_grey = (90, 90, 90)
    picture = Image.new("RGB", proj.size, render_grey)
    stand_in = Image.new("RGBA", STAND_IN_SIZE, MARK)
    stand_in.paste((0, 0, 0, 0), (0, 0, CLEAR_BAND_PX, STAND_IN_SIZE[1]))
    seam = round(proj.to_px((0.0, 0.0, 0.0))[0])
    chin_row = round(proj.to_px((0.0, 0.0, p.HEAD_BOTTOM_Z))[1])
    scale, (left, _) = expected.placement(proj)
    in_clear_band = (left + round(CLEAR_BAND_PX * scale / 2), chin_row)

    # Act
    result = expected.overlay(picture, proj, stand_in)

    # Assert
    assert picture.getpixel((seam - 40, chin_row)) == render_grey          # the input is left as it was
    assert result.getpixel((seam + 5, chin_row)) == render_grey             # the robot's left half is untouched
    assert result.getpixel((seam - 40, chin_row)) == MARK[:3]               # the picture lies on the right half
    assert result.getpixel(in_clear_band) == expected.WHITE                 # clear parts show the cleared sheet


def test_caption_sits_under_the_pictured_half() -> None:
    # Arrange
    proj = _front_view()
    middle_of_half = proj.to_px((-p.HEAD_WIDTH / 4, 0.0, 0.0))[0]

    # Act
    x, y = expected.caption_at(proj)

    # Assert
    assert x == pytest.approx(middle_of_half, abs=SEAM_TOLERANCE_PX)
    assert proj.to_px((0.0, 0.0, 0.0))[1] < y < proj.size[1]
