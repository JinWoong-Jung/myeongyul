"""Concept picture: costume shapes, 3D shot, backdrop and the composed image."""
from __future__ import annotations

from pathlib import Path

import cadquery as cq
import pytest
from PIL import Image, ImageChops

from cad import frame, model as m, params as p, solid
from concept import backdrop, compose, costume, fonts, poster
from concept.scene import Camera, Figure, Skin, shoot

SMALL = (300, 200)
MIC_BOARD_FRONT_CORNER = (41.8, -76.5, 397.0)      # front top corner of the microphone board (pi5)


@pytest.fixture(scope="module")
def myeongnyun() -> list[costume.Surface]:
    return costume.character(pigtails=True)


def test_face_point_lies_on_the_head_surface() -> None:
    (x, y, z), turn = costume.face_point(41.0, -2.0)
    a, b, c = costume.HEAD_AXES

    on_surface = (x / a) ** 2 + ((y - p.HEAD_CENTER_Y) / b) ** 2 + ((z - p.HEAD_CENTER_Z) / c) ** 2

    assert on_surface == pytest.approx(1.0)
    assert y < p.HEAD_CENTER_Y            # on the front half
    assert 0.0 < turn < 45.0              # a patch on the robot's left cheek turns toward +X


def test_face_point_outside_the_head_outline_is_rejected() -> None:
    with pytest.raises(ValueError, match="outside the head"):
        costume.face_point(p.HEAD_WIDTH, 0.0)


def test_every_costume_piece_is_a_valid_solid(myeongnyun: list[costume.Surface]) -> None:
    assert all(piece.shape.isValid() and piece.shape.Volume() > 0 for piece in myeongnyun)


def test_only_myeongnyun_wears_pigtails(myeongnyun: list[costume.Surface]) -> None:
    yuljeon = costume.character(pigtails=False)

    assert [piece.name for piece in myeongnyun].count("pigtail") == 2
    assert "pigtail" not in [piece.name for piece in yuljeon]


def test_clothes_cover_the_frame_corners_that_stick_out_most() -> None:
    cloth = cq.Workplane(obj=costume.body_volume()).union(cq.Workplane(obj=costume.shirt())).val()
    lid_z = p.FRAME_TOP_Z - 1.0
    chest_front = frame.chest_front_y("pi5")
    corners = [MIC_BOARD_FRONT_CORNER, (48.0, chest_front, lid_z), (-48.0, chest_front, lid_z),
               (p.TUB_HALF_WIDTH, p.BUMPER_REACH, p.TUB_TOP_Z - 1.0), (p.TUB_HALF_WIDTH, p.TUB_Y[0], lid_z)]

    assert all(cloth.isInside(cq.Vector(*corner)) for corner in corners)


def test_sleeve_has_a_full_ball_at_the_shoulder_not_only_its_upper_half() -> None:
    below_and_inside = cq.Vector(p.SHOULDER_HALF_SPAN - 25.0, p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z - 5.0)

    assert costume.sleeve(costume.LEFT).isInside(below_and_inside)


def test_missing_fonts_are_reported_with_every_path_tried(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="a.ttf.*b.ttf"):
        fonts.find((tmp_path / "a.ttf", tmp_path / "b.ttf"))


def test_vest_skirt_hangs_in_pleats_below_the_belt() -> None:
    skirt = costume.skirt().BoundingBox()

    assert skirt.zmax <= costume.BELT_Z[1] and skirt.zmin < p.MEASURED_KNEE_Z           # covers hips and knees
    lifted_foot_top = p.MEASURED_FOOT.z[1] + 30.0                                       # 30 mm step height
    assert skirt.zmin > lifted_foot_top                                                 # cannot be trodden on
    waist, hem = costume.SKIRT_RINGS[0], costume.SKIRT_RINGS[-1]
    assert hem[4] > waist[4] and hem[1] > waist[1]                                      # deeper, wider folds


def test_every_piece_names_a_known_fabric(myeongnyun: list[costume.Surface]) -> None:
    assert {piece.fabric for piece in myeongnyun} == {costume.FLEECE, costume.SATIN, costume.COTTON}


def test_cap_sits_over_the_whole_top_of_the_head() -> None:
    cap = costume.cap().BoundingBox()

    assert cap.zmin < p.TOTAL_HEIGHT < cap.zmax
    assert cap.xmin < -p.HEAD_WIDTH / 2 + 10 and cap.xmax > p.HEAD_WIDTH / 2 - 10


def test_backdrop_has_the_requested_size_and_is_repeatable() -> None:
    first, second = backdrop.draw(SMALL, 90.0), backdrop.draw(SMALL, 90.0)

    assert first.size == SMALL
    assert ImageChops.difference(first, second).getbbox() is None
    assert first.getpixel((150, 5)) != first.getpixel((150, 195))      # sky and ground differ


def test_shot_keeps_the_background_clear_and_places_anchors() -> None:
    block = Skin(solid.as_shape(solid.box((-50, 50), (-50, 50), (0, 100))), (0.2, 0.3, 0.8))
    camera = Camera(position=(0.0, -1500.0, 50.0), target=(0.0, 0.0, 50.0))

    shot = shoot([Figure((block,))], camera, SMALL, {"middle": (0.0, 0.0, 50.0), "right": (50.0, 0.0, 50.0)})

    assert shot.image.size == SMALL
    assert shot.image.getpixel((2, 2))[3] == 0                         # corner is transparent
    assert shot.image.getpixel((150, 100))[3] == 255                   # the block covers the middle
    assert shot.anchors["middle"] == pytest.approx((150.0, 100.0), abs=0.6)
    assert shot.anchors["right"][0] > shot.anchors["middle"][0]


def test_frame_skins_leave_out_the_reference_shell_and_colour_the_arms_as_skin() -> None:
    cube = solid.box((0, 10), (0, 10), (0, 10))
    parts = [m.printed_part("bracket", cube), m.printed_part("arm_left", cube),
             m.reference_part("head_shell", cube, 10.0, m.COLOR_SHELL)]

    skins = compose.frame_skins(parts)

    assert len(skins) == 2
    assert skins[1].color == costume.CREAM and skins[1].smooth


def test_composed_picture_carries_the_not_a_photo_caption_strip() -> None:
    parts = [m.printed_part("bracket", solid.box((-40, 40), (-30, 30), (0, 300)))]

    picture = compose.compose(parts, SMALL)

    assert picture.size == (SMALL[0], SMALL[1] + compose.CAPTION_HEIGHT)
    strip = picture.crop((0, SMALL[1], SMALL[0], picture.height))
    assert picture.getpixel((2, SMALL[1] + 2)) == compose.CAPTION_BACKGROUND
    assert strip.getextrema()[0][1] > compose.CAPTION_BACKGROUND[0] + 100       # the caption text was drawn


def test_poster_numbers_come_from_the_design_check() -> None:
    height, mass, joints, board = poster.facts("pi5")

    assert (height.figure, height.unit) == (f"{p.TOTAL_HEIGHT / 10:.0f}", "cm")
    assert mass.unit == "kg" and 2.0 < float(mass.figure) < 3.0
    assert joints.figure == "15"                                  # 12 leg joints, 1 waist, 2 shoulders
    assert board.figure == "Pi 5"


def test_poster_keeps_the_hero_whole_and_says_it_is_a_concept_image(tmp_path: Path) -> None:
    hero, cutaway = tmp_path / "hero.jpg", tmp_path / "cutaway.png"
    Image.new("RGB", (1024, 765), (200, 60, 60)).save(hero)
    Image.new("RGB", (2100, 2600), (255, 255, 255)).save(cutaway)

    picture = poster.compose(hero, cutaway, poster.facts("pi5"))

    assert picture.size == poster.SIZE
    assert picture.getpixel((700, 500)) == pytest.approx((200, 60, 60), abs=6)           # hero not covered
    assert picture.getpixel((700, poster.HERO_HEIGHT + 40)) == poster.GREEN              # title band below it
    assert "아직 제작 전" in poster.FOOTER and poster.HERO_TAG == "완성 예상 이미지"
