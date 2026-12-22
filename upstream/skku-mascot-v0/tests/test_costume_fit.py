"""Fit rules of the costume against the CAD body. Each rule has its own named limit in costume.fit / garments."""
from __future__ import annotations

import math

import numpy as np
import pytest

from cad import params as p
from costume import body as bm, fit, garments as g
from costume.geom import convex_hull, ellipse_perimeter, polyline_length

GIRTH_TOLERANCE = 1e-6      # mm, rounding of the offset polygon
SECTION_AGREEMENT = 1.0     # mm, exact OCC section against the 2 mm slab of surface samples
EDGE_SAMPLES = 64
CUFF_STEP = 3.0             # mm of cuff radius


@pytest.fixture(scope="session")
def body() -> bm.Body:
    """The CAD model is built and sampled once per test session (cached in costume.body)."""
    return bm.measure()


def _occ_section_girth(names: tuple[str, ...], z: float) -> float:
    """Convex-hull girth of an exact OCC plane section of the named parts (an independent method: no surface
    samples, no slab)."""
    import cadquery as cq
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
    from OCP.gp import gp_Dir, gp_Pln, gp_Pnt
    points = []
    for part in bm.placed_parts():
        if part.name not in names:
            continue
        section = BRepAlgoAPI_Section(part.shape.wrapped, gp_Pln(gp_Pnt(0, 0, z), gp_Dir(0, 0, 1)))
        section.Build()
        for edge in cq.Shape.cast(section.Shape()).Edges():
            points += [(v.x, v.y) for v in edge.positions(np.linspace(0.0, 1.0, EDGE_SAMPLES))]
    return polyline_length(convex_hull(np.array(points)), closed=True)


def test_section_heights_follow_the_model(body: bm.Body) -> None:
    # Act
    lower, torso = bm.lower_section_heights(), bm.torso_section_heights()
    # Assert: the lower sections end at the hoop, the torso sections run up to just under the lid
    assert lower[-3:] == (body.hoop.z_low, (body.hoop.z_low + body.hoop.z_high) / 2, body.hoop.z_high)
    assert lower[0] == pytest.approx(p.MEASURED_FOOT.z[1])
    assert torso[-1] == pytest.approx(p.FRAME_TOP_Z - bm.LID_SECTION_MARGIN)
    assert bm.leg_top_z() >= body.hoop.z_high


def test_robe_girth_at_every_measured_height_is_body_girth_plus_ease(body: bm.Body) -> None:
    # Act
    rows = fit.girth_rows()
    # Assert
    inside = [z for z in (*bm.lower_section_heights(), *bm.torso_section_heights())
              if g.robe().hem_z <= z <= g.robe().yoke_z]
    assert len(rows) == len(inside)
    short = [r for r in rows if r["robe"] + GIRTH_TOLERANCE < r["body"] + r["ease_needed"]]
    assert not short, short


@pytest.mark.parametrize("z", (345.0, 381.0))
def test_bodice_pieces_hold_the_exact_occ_section_plus_ease(body: bm.Body, z: float) -> None:
    # Arrange: girth by an exact plane section of the torso solids, independent of the sample hull
    from costume.budget import all_pieces
    exact = _occ_section_girth(bm._names(True), z)
    slab = bm.slab_section(bm.torso_points(), z).girth
    # Act: the bodice girth as the sum of the bodice pieces' bottom seam lines
    bodice = sum(edge.length for piece in all_pieces() if piece.key.startswith("bodice_") for edge in piece.edges
                 if edge.seam.startswith("robe.waist_in"))
    # Assert
    assert slab == pytest.approx(exact, abs=SECTION_AGREEMENT)
    assert bodice >= exact + 2 * math.pi * g.BODICE_EASE - SECTION_AGREEMENT


def test_skirt_waist_and_hem_edges_add_up_to_the_hand_derived_circles(body: bm.Body) -> None:
    # Arrange: waist radius = hoop outer radius (params) + air + two cloth layers, by hand
    from costume.budget import all_pieces
    waist_r = p.HIP_GUARD_RING_R[1] + g.WAIST_AIR + 2 * g.CLOTH
    skirts = [piece for piece in all_pieces() if piece.key.startswith("skirt_")]
    # Act
    waist = sum(e.length for s in skirts for e in s.edges if e.seam.startswith("robe.waist_out"))
    hem = sum(s.edges[0].length for s in skirts)          # the first edge of a grid piece is its bottom
    # Assert
    assert waist == pytest.approx(2 * math.pi * waist_r, rel=1e-3)
    assert hem == pytest.approx(2 * math.pi * g.robe().hem_radius, rel=1e-3)


def test_bodice_stands_off_every_torso_sample_by_the_bodice_ease(body: bm.Body) -> None:
    assert fit.torso_clearance() >= g.BODICE_EASE - GIRTH_TOLERANCE


def test_skirt_clears_the_standing_legs_and_the_hoop(body: bm.Body) -> None:
    # Act / Assert: the skirt is round about the yaw axis, so this holds at every torso yaw
    assert fit.skirt_leg_air() >= fit.MIN_LEG_AIR
    assert fit.skirt_hoop_air() >= fit.MIN_HOOP_AIR


def test_no_fixed_part_pokes_through_the_waist_tent(body: bm.Body) -> None:
    inner = min(math.hypot(x, y) for x, y in g.robe().outline)
    assert fit.fixed_parts_under_tent() < inner


def test_unloaded_tent_passes_over_the_hip_guard_mounts(body: bm.Body) -> None:
    assert fit.guard_under_tent_gap() >= 0.0


def test_loaded_tent_stays_above_the_hip_bracket_tops(body: bm.Body) -> None:
    assert fit.loaded_tent_bracket_gap() >= fit.MIN_BRACKET_GAP


def test_walking_legs_reach_the_skirt_only_where_its_panels_are_free_to_swing(body: bm.Body) -> None:
    # Act
    bands = fit.walk_contact_bands()
    # Assert: the legs reach past the skirt low down (all-combinations sweep); every panel is open at its
    # sides up to the top of that contact, and nothing above it is reached
    assert bands, "the walk envelope is expected to exceed the skirt low down"
    assert max(high for _, high, _ in bands) <= g.plus_x_slit_top_z()
    assert g.plus_x_slit_top_z() <= fit.WALK_CONTACT_TOP_Z
    upper = [r for low, high, r in bm.walk_leg_radius() if low >= g.plus_x_slit_top_z()]
    assert max(upper) <= g.robe().waist_radius - fit.MIN_LEG_AIR


def test_hem_ends_at_its_height_and_clears_the_raised_feet(body: bm.Body) -> None:
    robe = g.robe()
    raised_foot_top = body.foot_top_z + g.FOOT_LIFT
    leg_near_hem = max(r for low, high, r in body.standing_leg_radius if low < robe.hem_z <= high)
    assert robe.hem_z == pytest.approx(raised_foot_top + g.HEM_FOOT_MARGIN)
    assert robe.hem_radius >= leg_near_hem + g.HEM_AIR


def test_robe_opens_far_enough_to_be_put_on_with_the_head_in_place(body: bm.Body) -> None:
    from costume.budget import all_pieces
    pieces = {piece.key: piece for piece in all_pieces()}
    front_edges = [pieces["bodice_front_left"].edges[-1], pieces["yoke_left"].edges[-1],
                   pieces["tent_front_left"].edges[-1], pieces["skirt_front_left"].edges[-1]]
    robe = g.robe()
    assert all(edge.seam == "" for edge in front_edges)
    assert robe.neck_radius > body.neck_post_radius + g.NECK_HOLE_EASE
    assert ellipse_perimeter(*robe.armhole_semi) >= math.pi * p.HAND_D + g.DRESSING_EASE


def test_armhole_holds_the_stub_and_the_sleeve_over_the_whole_swing(body: bm.Body) -> None:
    assert fit.stub_circle_margin() > 0.0
    assert fit.sleeve_armhole_margin() >= fit.ARMHOLE_MARGIN


def test_arm_and_hand_touch_the_robe_at_most_lightly_over_the_whole_swing(body: bm.Body) -> None:
    # Act: signed closest approach of the arm (hand included) to the robe cloth (negative: pressed into it)
    approach, angle = fit.arm_cloth_approach()
    # Assert: soft cloth may lie against the hanging arm, but is not pushed in by more than the touch limit
    assert approach >= -g.ARM_TOUCH_LIMIT, f"{approach:.2f} mm at {angle} deg"


def _line_to_point(start: tuple[float, float], end: tuple[float, float], point: tuple[float, float]) -> float:
    """Distance from a point to a segment in a plane (independent of costume.garments)."""
    a, b, q = np.asarray(start), np.asarray(end), np.asarray(point)
    t = float(np.clip((q - a) @ (b - a) / ((b - a) @ (b - a)), 0.0, 1.0))
    return float(np.linalg.norm(a + t * (b - a) - q))


def test_cone_starts_at_the_waist_belt_under_the_microphone_keepout_and_clears_the_hand(body: bm.Body) -> None:
    # Arrange: the belt sits on the bodice just above the cone; nothing stiff within MIC_KEEPOUT of the window
    robe = g.robe()
    mic_low = g.keepouts()["mic_window"][1][0]
    hand_x, _, hand_z = body.hand_centre
    # Act: in the side plane, the cone's generator from the bodice side to the waist circle
    miss = _line_to_point((robe.side_x, robe.bodice_bottom_z), (robe.waist_radius, robe.waist_z), (hand_x, hand_z))
    # Assert
    assert robe.bodice_bottom_z == pytest.approx(mic_low - g.MIC_KEEPOUT - g.BELT[0])
    assert robe.bodice_bottom_z <= g.hand_limit_z()
    assert miss >= body.hand_radius - g.ARM_TOUCH_LIMIT
    assert robe.bodice_bottom_z > body.hand_lowest_z      # the cone passes inside the hand, not under it


def test_robe_widens_smoothly_from_the_chest_to_the_hem_with_no_shelf(body: bm.Body) -> None:
    # Act: half-widths of the robe seen from the front (X) and from the side (front -Y, back +Y), yoke to hem
    rows = fit.silhouette()
    # Assert: never narrower lower down, and nowhere flatter than MAX_FLARE_DEG from the vertical (the old waist
    # tent was a 83 deg shelf)
    for key in ("side", "front", "back"):
        widths = np.array([row[key] for row in rows])
        assert (np.diff(widths) >= -GIRTH_TOLERANCE).all(), key
    assert fit.largest_flare_deg() <= fit.MAX_FLARE_DEG
    assert fit.largest_bend_deg() < fit.MAX_FLARE_DEG


def test_belt_sits_on_the_bodice_at_the_top_of_the_cone(body: bm.Body) -> None:
    # Arrange
    low, high = g.belt_z()
    mic_low = g.keepouts()["mic_window"][1][0]
    # Act / Assert: at the waist (top of the cone, where the robe starts to widen), as on the official doll
    assert low == pytest.approx(g.robe().bodice_bottom_z)
    assert high == pytest.approx(low + g.BELT[0])
    assert high <= mic_low - g.MIC_KEEPOUT + GIRTH_TOLERANCE
    assert g.belt_length() == pytest.approx(g.robe().chest_girth + 4 * math.pi * g.CLOTH + 2 * g.BELT[1])


def test_neck_bow_sits_under_the_chin_above_the_microphone_window(body: bm.Body) -> None:
    # Arrange
    bow, robe = g.neck_bow(), g.robe()
    mic_top = g.keepouts()["mic_window"][1][1]
    a, b, c = body.head.dressed_axes
    cx, cy, cz = body.head.centre
    xs = np.linspace(-bow.half_width, bow.half_width, 41)
    ys = np.linspace(bow.front_y - g.BOW_PUFF, bow.front_y, 7)
    gx, gy = np.meshgrid(xs, ys)
    inside = np.clip(1 - ((gx - cx) / a) ** 2 - ((gy - cy) / b) ** 2, 0, None)
    underside = float((cz - c * np.sqrt(inside)).min())
    # Act / Assert: knot on the robe's top fold (both fronts tie it there), the whole bow including the tails
    # above the window, its top under the dressed head
    assert bow.knot_z[0] <= robe.yoke_z <= bow.knot_z[1]
    assert bow.lowest_z >= mic_top + g.BOW_MIC_AIR - GIRTH_TOLERANCE
    assert bow.loop_z[1] <= underside - g.BOW_HEAD_AIR
    assert bow.tail_length > 0
    assert bow.head_air == pytest.approx(underside - bow.loop_z[1], abs=0.5)


def test_sleeve_holds_the_arm_and_keeps_off_the_head_over_the_swing(body: bm.Body) -> None:
    head_gap, angle = fit.sleeve_head_gap()
    assert fit.arm_in_sleeve_gap() >= fit.MIN_SLEEVE_ARM_GAP
    assert head_gap >= fit.MIN_HEAD_GAP, f"{head_gap:.2f} mm at {angle} deg"


def test_sleeve_cuff_is_as_wide_as_the_head_allows(body: bm.Body, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: the same sleeve with a cuff CUFF_STEP wider in radius
    import dataclasses
    wider = dataclasses.replace(g.sleeve(), radius_cuff=g.sleeve().radius_cuff + CUFF_STEP)
    monkeypatch.setattr(g, "sleeve", lambda: wider)
    # Act
    gap, _ = fit.sleeve_head_gap()
    # Assert
    assert gap < fit.MIN_HEAD_GAP


def test_sleeve_top_passes_over_the_hand_and_elastic_grips_the_stub(body: bm.Body) -> None:
    from cad import limbs
    sleeve = g.sleeve()
    assert sleeve.top_girth >= math.pi * p.HAND_D
    assert sleeve.elastic_length < math.pi * limbs.ARM_STUB_D
    assert 2 * math.pi * sleeve.radius_cuff > math.pi * p.HAND_D


def test_flat_collar_stays_under_the_dressed_head(body: bm.Body) -> None:
    assert fit.collar_head_gap() >= g.MIN_ARM_GAP


def test_white_v_point_stays_out_of_the_microphone_keepout(body: bm.Body) -> None:
    mic_low = g.keepouts()["mic_window"][1][0]
    assert g.v_point_z() == pytest.approx(mic_low - g.MIC_KEEPOUT)


def test_head_hem_girth_equals_the_drawn_cord(body: bm.Body) -> None:
    assert g.head_cover().hem_girth == pytest.approx(math.pi * g.HEM_CORD_D, abs=0.01)


def test_cap_band_sits_on_the_hoop_ring_and_its_cloth_reaches_over_the_head(body: bm.Body) -> None:
    # Arrange
    cap = g.cap()
    need_front_back, need_side_side = fit.cap_cloth_need()
    have_front_back, have_side_side = fit.cap_cloth_available()
    # Act / Assert: the band on the band line, the ridge above the crown, and enough cloth both ways over the
    # head (convex-hull path of the dressed profile with the ridge, an independent method from garments.cap)
    assert cap.band_z == p.HEAD_FORM_HOOP_Z
    assert cap.band_girth == pytest.approx(g.dressed_girth(p.HEAD_FORM_HOOP_Z) + g.CAP_EASE)
    assert cap.ridge_z == pytest.approx(p.HEAD_CENTER_Z + p.HEAD_HEIGHT / 2 + g.CAP_AIR)
    assert need_front_back == pytest.approx(2 * cap.taut_path, abs=0.5)
    assert have_front_back >= need_front_back
    assert have_side_side >= need_side_side
    assert cap.height - cap.fold_depth > 0
    assert cap.ridge_width == pytest.approx(p.HEAD_WIDTH)


def test_side_keepout_and_side_hair_stay_above_the_hand(body: bm.Body) -> None:
    # Act
    highest = fit.hand_highest_z()
    # Assert: the docs copy of the side keep-out still covers the hand's reach, and hair or locks start above it
    assert highest < g.SIDE_KEEPOUT_Z[1]
    assert g.side_hair_z() > g.SIDE_KEEPOUT_Z[1]


def test_hairline_shows_hair_below_the_cap_band_round_the_sides_and_back(body: bm.Body) -> None:
    # Act
    heights = [g.hairline_z(math.radians(a)) for a in range(-180, 180, 5)]
    # Assert
    assert max(heights) == pytest.approx(p.HEAD_FORM_HOOP_Z - g.FRINGE_BELOW_BAND)
    assert min(heights) == pytest.approx(g.side_hair_z() - g.NAPE_DROP)
    assert g.hairline_z(0.0) < p.HEAD_FORM_HOOP_Z - 50.0


def test_back_window_and_roof_mesh_follow_the_cad_parts(body: bm.Body) -> None:
    from cad import frame
    (x0, x1), (z0, z1) = g.back_window()
    (rx0, rx1), _ = g.roof_mesh_zone()
    for centre in (p.SWITCH_CENTER, p.ESTOP_JACK_CENTER, p.LED_CENTER):
        assert x0 < centre[0] < x1 and z0 < centre[1] < z1
    slots = frame.ROOF_SLOTS[bm.COMPUTE]
    assert rx0 == pytest.approx(min(s[0] for s in slots) - g.ROOF_MESH_MARGIN)
    assert rx1 == pytest.approx(max(s[1] for s in slots) + g.ROOF_MESH_MARGIN)
