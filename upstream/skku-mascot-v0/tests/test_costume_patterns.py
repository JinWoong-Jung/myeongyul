"""Pattern pieces: seams, flattening, marks mapped back onto the robot, face, openings, immutability."""
from __future__ import annotations

import math

import numpy as np
import pytest

from cad import anchors, params as p
from costume import budget, face, fit, flatten as fl, garments as g, surfaces as sf
from costume.geom import points_in_polygon, polyline_length, signed_area
from costume.labels import seam_numbers, seam_words
from costume.patterns import KIND_HEM, Piece, seam_lengths

SEAM_MATCH = 1.0                   # mm, two edges sewn together
MARK_MATCH = 1.0                   # mm, a mark mapped back onto the robot
HEAD_GIRTH_TOLERANCE = 0.015       # relative: flattened gores against the dressed girth x stretch
DEVELOPABLE_STRAIN = 2e-3          # prism, plane and cone pieces (chord against arc only)
SEAM_STRAIN = 2e-3                 # doubly curved pieces: seams stay true
KNIT_STRAIN_LIMIT = 0.15           # head gores: largest interior edge strain of the flattening (4-way tricot)
TENT_STRAIN_LIMIT = 0.06           # satin waist tent (woven): small shear only
SKIN_HEIGHTS = (425.0, 450.0, 465.0)        # below the lowest hairline: only skin pieces
HAIR_HEIGHTS = (560.0, 580.0, 600.0)        # above the highest hairline: only hair pieces
OPEN_LENGTH_TOLERANCE = 2.0        # mm, along a slanted cone edge


@pytest.fixture(scope="session")
def pieces() -> tuple[Piece, ...]:
    return budget.all_pieces()


@pytest.fixture(scope="session")
def by_key(pieces: tuple[Piece, ...]) -> dict[str, Piece]:
    return {piece.key: piece for piece in pieces}


def test_every_pair_of_sewn_edges_has_the_same_length(pieces: tuple[Piece, ...]) -> None:
    seams = seam_lengths(pieces)
    unmatched = {k: v for k, v in seams.items() if len(v) < 2}
    assert not unmatched, unmatched
    uneven = {k: v for k, v in seams.items() if max(x for _, x in v) - min(x for _, x in v) > SEAM_MATCH}
    assert not uneven, uneven


def test_every_outline_runs_counter_clockwise_inside_its_cutting_line(pieces: tuple[Piece, ...]) -> None:
    for piece in pieces:
        assert signed_area(piece.seam_line) > 0, piece.key
        assert piece.cut_area >= piece.finished_area - 1e-6, piece.key
        if min(edge.allowance for edge in piece.edges) > 0:
            assert points_in_polygon(piece.seam_line[::7], piece.cutting_line).all(), piece.key


def test_developable_pieces_flatten_without_strain(by_key: dict[str, Piece]) -> None:
    exact = [k for k in by_key if k.startswith(("bodice", "yoke", "skirt", "collar", "sleeve"))]
    assert len(exact) == 14
    for key in exact:
        assert by_key[key].mesh.max_strain < DEVELOPABLE_STRAIN, key


def test_skirt_development_agrees_with_the_relaxed_flattening() -> None:
    grid, analytic = sf.skirt_grid(-90.0, 0.0)
    relaxed = fl.flatten(grid)
    assert polyline_length(relaxed.flat[0]) == pytest.approx(polyline_length(analytic[0]), abs=0.05)
    assert polyline_length(analytic[0]) == pytest.approx(math.pi / 2 * g.robe().hem_radius, rel=1e-3)


def test_doubly_curved_pieces_keep_their_seams_true_and_their_inside_bounded(pieces: tuple[Piece, ...]) -> None:
    curved = [piece for piece in pieces if piece.key.startswith(("head_", "foam_", "tent_")) and piece.mesh]
    assert len(curved) == 14 + 1 + 12 + 4
    for piece in curved:
        assert piece.mesh.boundary_strain < SEAM_STRAIN, piece.key
        limit = TENT_STRAIN_LIMIT if piece.key.startswith("tent_") else KNIT_STRAIN_LIMIT
        assert piece.mesh.max_strain < limit, piece.key


def test_relaxation_converges_on_every_doubly_curved_panel_without_folds() -> None:
    # Arrange: the face gore is the hardest panel (126 deg of a doubly curved head before the split)
    from costume import pieces_head as ph
    index = ph.GORE_NAMES.index("face")
    strip = ph.gore(index)
    grid = sf.gore_grid(strip, g.head_cover().hem_z, lambda f: sf.hairline_height(strip, f), ph.GORE_ROWS)
    # Act
    relaxed = fl.relax(grid, fl.station_layout(grid), "face")
    # Assert
    assert relaxed.last_step < fl.STEP_TOLERANCE
    assert relaxed.iterations < fl.MAX_ITERATIONS
    assert fl.folded_triangles(relaxed.flat) == 0


def test_relaxation_raises_when_it_cannot_converge(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: one iteration is not enough for a doubly curved panel
    from costume import pieces_head as ph
    strip = ph.gore(ph.GORE_NAMES.index("face"))
    grid = sf.gore_grid(strip, 430.0, 530.0, ph.GORE_ROWS)
    monkeypatch.setattr(fl, "MAX_ITERATIONS", 1)
    # Act / Assert
    with pytest.raises(ValueError, match="did not converge"):
        fl.relax(grid, fl.station_layout(grid), "face test")


@pytest.mark.parametrize("z", SKIN_HEIGHTS + HAIR_HEIGHTS)
def test_head_gores_add_up_to_the_head_girth_at_every_sampled_height(pieces: tuple[Piece, ...], z: float) -> None:
    flat = fit.head_flat_girth(pieces, z)
    assert flat == pytest.approx(fit.dressed_girth(z) * g.HEAD_STRETCH, rel=HEAD_GIRTH_TOLERANCE)


def test_snap_marks_land_on_the_studs(by_key: dict[str, Piece]) -> None:
    studs = np.array(anchors.snap_stud_points())[:, :2]
    marks = [(piece, mark) for key in ("yoke_left", "yoke_right") for piece in [by_key[key]]
             for mark in piece.marks if mark.kind == "snap"]
    found = np.array([piece.to_body(mark.points[0])[:2] for piece, mark in marks])
    assert len(found) == len(studs) == 4
    for stud in studs:
        assert np.linalg.norm(found - stud, axis=1).min() < MARK_MATCH


def test_microphone_window_is_marked_on_both_fronts_where_the_board_is(by_key: dict[str, Piece]) -> None:
    (x0, x1), (z0, z1) = g.keepouts()["mic_window"]
    for key in ("bodice_front_left", "bodice_front_right"):
        piece = by_key[key]
        mark = next(m for m in piece.marks if m.kind == "keepout")
        back = np.array([piece.to_body(q) for q in mark.points])
        assert back[:, 2].min() == pytest.approx(z0, abs=MARK_MATCH)
        assert back[:, 2].max() == pytest.approx(z1, abs=MARK_MATCH)
        assert np.abs(back[:, 0]).max() == pytest.approx(x1, abs=MARK_MATCH)
        assert np.abs(back[:, 0]).min() < MARK_MATCH


def test_white_v_front_runs_from_the_collar_to_the_bow_and_is_one_lawn_layer(by_key: dict[str, Piece]) -> None:
    # Arrange
    (x_top, z_top), (_, z_low) = g.git_line()
    git = by_key["git_front"]
    for key in ("bodice_front_left", "bodice_front_right"):
        piece = by_key[key]
        mark = next(m for m in piece.marks if m.kind == "git")
        # Act
        back = np.array([piece.to_body(q) for q in mark.points])
        # Assert: from the yoke at the collar's outer edge down to centre front at the V point
        assert back[:, 2].max() == pytest.approx(z_top, abs=MARK_MATCH)
        assert back[:, 2].min() < z_low
        assert np.abs(back[:, 0]).max() > x_top
        assert np.abs(back[:, 0]).min() < MARK_MATCH
    assert git.cuts == (("lawn_white", 2),) and git.mirror
    assert x_top == pytest.approx(g.robe().neck_radius + g.COLLAR[0])
    assert z_low == pytest.approx(g.v_point_z())
    # the lawn ends at the bodice bottom (the waist seam under the belt), it does not hang onto the cone
    from costume import pieces_robe as pr
    region, _ = pr.git_region()
    assert region[:, 1].min() == pytest.approx(g.robe().bodice_bottom_z)


def test_service_openings_are_marked_at_their_places(by_key: dict[str, Piece]) -> None:
    zones = g.keepouts()
    window = next(m for m in by_key["bodice_back"].marks if m.kind == "opening")
    vent = next(m for m in by_key["bodice_side_right"].marks if m.kind == "mesh")
    slit = next(m for m in by_key["bodice_side_right"].marks if m.kind == "slit")
    window_back = np.array([by_key["bodice_back"].to_body(q) for q in window.points])
    vent_back = np.array([by_key["bodice_side_right"].to_body(q) for q in vent.points])
    slit_back = np.array([by_key["bodice_side_right"].to_body(q) for q in slit.points])
    assert window_back[:, 0].min() == pytest.approx(zones["back_window"][0][0], abs=MARK_MATCH)
    assert window_back[:, 2].max() == pytest.approx(zones["back_window"][1][1], abs=MARK_MATCH)
    assert vent_back[:, 1].min() == pytest.approx(zones["vent_minus_x"][0][0], abs=MARK_MATCH)
    assert vent_back[:, 0].max() < 0
    assert slit_back[:, 2].max() == pytest.approx(g.BATTERY_SLIT_TOP_Z, abs=MARK_MATCH)


def _open_length(piece: Piece, side: int) -> float:
    """Length of the unsewn (hem) edges on one long side of a skirt quarter (1: right, 3: left in edge order)."""
    right_or_left = [e for e in piece.edges[1:] if np.ptp(e.points[:, 1]) > np.ptp(e.points[:, 0])]
    xs = [e.points[:, 0].mean() for e in right_or_left]
    middle = (max(xs) + min(xs)) / 2
    chosen = [e for e, x in zip(right_or_left, xs) if (x > middle) == (side == 1)]
    return sum(e.length for e in chosen if e.kind == KIND_HEM)


def test_robe_opens_exactly_where_intended(by_key: dict[str, Piece]) -> None:
    # Arrange: open lengths along the slanted cone, from the hem up to each opening's top
    robe = g.robe()
    slant = math.hypot(robe.hem_radius - robe.waist_radius, robe.waist_z - robe.hem_z)

    def along(z: float) -> float:
        return slant * (z - robe.hem_z) / (robe.waist_z - robe.hem_z)
    # Act
    found = {"cf_left": _open_length(by_key["skirt_front_left"], 3),
             "plus_x": _open_length(by_key["skirt_front_left"], 1),
             "cb_left": _open_length(by_key["skirt_back_left"], 1),
             "cb_right": _open_length(by_key["skirt_back_right"], 3),
             "minus_x": _open_length(by_key["skirt_back_right"], 1),
             "cf_right": _open_length(by_key["skirt_front_right"], 1)}
    # Assert: CF, CB and -X open over the whole skirt, +X up to the walking-contact top
    for key in ("cf_left", "cb_left", "cb_right", "minus_x", "cf_right"):
        assert found[key] == pytest.approx(slant, abs=OPEN_LENGTH_TOLERANCE), key
    assert found["plus_x"] == pytest.approx(along(g.plus_x_slit_top_z()), abs=OPEN_LENGTH_TOLERANCE)
    assert g.cb_vent_top_z() == robe.waist_z
    assert any("open" in note for note in by_key["skirt_back_left"].notes)


def test_camera_pupils_and_crown_buttonhole_map_back_onto_the_head(by_key: dict[str, Piece]) -> None:
    face_skin, crown = by_key["head_face_skin"], by_key["head_crown"]
    pupils = [m for m in face_skin.marks if m.kind == "pupil"]
    hole = next(m for m in crown.marks if m.kind == "buttonhole")
    centres = [face_skin.to_body(m.points.mean(axis=0)) for m in pupils]
    hole_back = crown.to_body(hole.points[0])
    assert len(pupils) == 2
    for mark, centre in zip(pupils, centres):
        assert np.linalg.norm(centre - np.mean(mark.body, axis=0)) < MARK_MATCH
    assert hole_back[:2] == pytest.approx((0.0, p.HEAD_CENTER_Y), abs=MARK_MATCH)


def test_face_features_lie_on_the_face_skin_inside_its_seams_and_under_the_hairline(by_key: dict[str, Piece]) -> None:
    # Arrange
    face_skin = by_key["head_face_skin"]
    marks = [m for m in face_skin.marks if m.kind == "feature"]
    # Act / Assert: every feature is on the piece, maps back onto the head where it was drawn, and stays
    # below the hairline (so it is on skin, not under the fringe or the cap)
    assert {m.name_en for m in marks} == {f.name_en for f in face.features()}
    for mark in marks:
        assert points_in_polygon(mark.points, face_skin.seam_line).all(), mark.name_en
        back = np.array([face_skin.to_body(q) for q in mark.points])
        assert np.abs(back - np.array(mark.body)).max() < MARK_MATCH, mark.name_en
        for x, y, z in mark.body:
            assert z < g.hairline_z(math.atan2(y - p.HEAD_CENTER_Y, x)), mark.name_en


def test_eyes_hold_the_camera_pupils_and_highlights_keep_off_them() -> None:
    # Arrange
    layout = face.layout()
    pupil_r = g.PUPIL_D / 2
    pu, pz = layout.pupil
    highlight = next(f for f in face.features() if f.key == "highlight_left")
    centre = np.array([face.face_u(q) for q in highlight.loop]).mean(), np.mean([q[2] for q in highlight.loop])
    # Act
    from_pupil = math.hypot(centre[0] - pu, centre[1] - pz)
    in_eye = ((centre[0] - pu) / layout.eye_semi[0]) ** 2 + ((centre[1] - pz) / layout.eye_semi[1]) ** 2
    # Assert
    assert layout.eye_semi[0] > pupil_r and layout.eye_semi[1] > pupil_r
    assert from_pupil > pupil_r + face.HIGHLIGHT_R
    assert in_eye < 1.0
    assert layout.brow_low_z + face.BROW_WIDTH + face.BROW_ARCH < p.HEAD_FORM_HOOP_Z - g.FRINGE_BELOW_BAND


def test_appliques_are_cut_to_their_shapes_on_the_skin(by_key: dict[str, Piece]) -> None:
    # Arrange
    face_skin = by_key["head_face_skin"]
    eye_mark = next(m for m in face_skin.marks if m.name_en == "left eye")
    eye = by_key["face_eye"]
    # Act / Assert: same area as its placement line, with the pupil hole; mirror pairs where there are two
    from costume.geom import polygon_area
    assert eye.finished_area == pytest.approx(polygon_area(eye_mark.points) - polygon_area(eye.holes[0]), rel=1e-3)
    assert eye.mirror and eye.cuts == (("tricot_black", 2),)
    assert by_key["face_mouth"].cuts == (("tricot_red", 1),)
    assert by_key["face_pupil_mesh"].cuts == (("power_mesh_black", 2),)


def test_head_cover_and_cap_stay_within_their_mass_limits(pieces: tuple[Piece, ...]) -> None:
    garments = budget.garment_masses(pieces)
    assert garments["head"].total_g <= p.HEAD_COVER_MASS_LIMIT
    assert garments["cap"].total_g <= g.CAP_MASS_LIMIT


def test_snap_notion_count_follows_the_studs() -> None:
    from costume.fabrics import notions
    snaps = next(n for n in notions() if n.key == "snap_socket")
    assert snaps.count == len(anchors.snap_stud_points())


def test_fabric_use_reports_area_and_length_of_110_cm_cloth(pieces: tuple[Piece, ...]) -> None:
    use = budget.fabric_use(pieces)
    satin = use["satin_blue"]
    assert satin["metres_of_110cm"] == pytest.approx(satin["cut_area_m2"] / 1.1 * (1 + satin["waste_factor"]),
                                                     abs=1e-3)
    assert satin["shelf_layout_metres"] > 0
    assert use["grosgrain_black_12"]["length_m"] == pytest.approx(g.belt_length() / 1e3, abs=1e-3)


def test_shelf_layout_refuses_a_piece_wider_than_the_cloth() -> None:
    with pytest.raises(ValueError, match="does not fit"):
        budget._pack_length([(2000.0, 10.0)])


def test_cached_pieces_and_loop_cannot_be_changed_by_a_caller(by_key: dict[str, Piece]) -> None:
    # Arrange
    loop = sf.robe_loop()
    piece = by_key["bodice_back"]
    # Act / Assert
    with pytest.raises(ValueError):
        loop.points[0, 0] = 0.0
    with pytest.raises(TypeError):
        loop.breaks["cf"] = 1.0             # type: ignore[index]
    for array in (piece.edges[0].points, piece.mesh.flat, piece.mesh.points3, piece.marks[0].points):
        assert not array.flags.writeable


def test_seam_labels_are_plain_words_with_match_numbers(pieces: tuple[Piece, ...]) -> None:
    numbers = seam_numbers(pieces)
    assert sorted(numbers.values()) == list(range(1, len(seam_lengths(pieces)) + 1))
    for seam in numbers:
        ko, en = seam_words(seam)
        assert "." not in ko and "_" not in ko and "_" not in en, seam
    assert seam_words("robe.waist_in.cf-front_left") == ("조끼 허리 안쪽 앞중심-왼앞",
                                                         "robe, waist, bodice to cone, centre front to left front")


def test_neck_bow_ribbon_is_long_enough_to_tie_the_drawn_bow(by_key: dict[str, Piece]) -> None:
    # Arrange: each half is sewn into its front edge at the fold and makes one loop, half the knot and one tail
    bow = g.neck_bow()
    need = g.BOW_SEW_IN + 2 * g.BOW_LOOP[0] + g.BOW_KNOT_WRAP + bow.tail_length
    # Act
    piece = by_key["neck_bow"]
    # Assert
    assert piece.cuts == (("ribbon_satin_black_10", 2),)
    assert piece.size[1] == pytest.approx(need, abs=0.5)
    assert "chest_tie" not in by_key
