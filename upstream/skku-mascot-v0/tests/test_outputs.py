"""Image, export and motion-range code, exercised on small stand-in geometry."""
from __future__ import annotations

import json
import math
from pathlib import Path

import cadquery as cq
import pytest
from PIL import Image

from cad import base, checks, export, model as m, params as p, views
from cad.annotate import Callout, Dimension, annotate
from cad.render import Layer, render


@pytest.fixture()
def small_parts() -> list[m.Part]:
    cube = cq.Workplane("XY").box(10, 10, 10)
    return [
        m.printed_part("bracket", cube),
        m.purchased_part("board", cube.translate((20, 0, 0)), 5.0, m.COLOR_BOARD, note="test board"),
        m.reference_part("skin", cube.translate((40, 0, 0)), 1.0, m.COLOR_SHELL),
    ]


def test_render_writes_a_png_and_returns_the_scale(tmp_path: Path, small_parts: list[m.Part]) -> None:
    out = tmp_path / "view.png"
    layers = [Layer(part.shape, part.color, part.opacity, edges=part.kind != m.REFERENCE) for part in small_parts]

    proj = render(layers, "front", out, size=(240, 200))

    assert Image.open(out).size == (240, 200)
    assert proj.mm_per_px > 0
    assert proj.to_px(proj.center) == (120.0, 100.0)


def test_annotate_draws_on_a_copy_of_the_render(tmp_path: Path, small_parts: list[m.Part]) -> None:
    src, dst = tmp_path / "plain.png", tmp_path / "marked.png"
    proj = render([Layer(small_parts[0].shape, small_parts[0].color)], "front", src, size=(300, 300))

    annotate(src, dst, proj, [Dimension((-5, 0, -5), (-5, 0, 5), "높이 10", (-40, 0))],
             [Callout((0, 0, 0), "부품", (220, 60))], "제목", "부제")

    assert Image.open(dst).size == (300, 300)
    assert Image.open(src).tobytes() != Image.open(dst).tobytes()


def test_bill_of_materials_lists_every_part(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                            small_parts: list[m.Part]) -> None:
    monkeypatch.setattr(export, "OUT", tmp_path)

    rows = json.loads(export.export_bom(small_parts, "pi5").read_text(encoding="utf-8"))

    assert [row["name"] for row in rows] == ["bracket", "board", "skin"]
    assert rows[0]["volume_cm3"] == pytest.approx(1.0)
    assert rows[1]["mass_g"] == 5.0


def test_only_printed_parts_are_exported_for_printing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                      small_parts: list[m.Part]) -> None:
    monkeypatch.setattr(export, "OUT", tmp_path)

    written = export.export_printables(small_parts, "pi5")

    assert sorted(path.name for path in written) == ["bracket.step", "bracket.stl"]
    assert all(path.stat().st_size > 0 for path in written)


def test_printables_of_removed_parts_are_deleted_but_other_variants_are_kept(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, small_parts: list[m.Part]) -> None:
    monkeypatch.setattr(export, "OUT", tmp_path)
    folder = tmp_path / "printables" / "stl"
    folder.mkdir(parents=True)
    for name in ("head_cage.stl", "chest_box_jetson.stl", "notes.txt"):
        (folder / name).write_text("old", encoding="utf-8")

    export.export_printables(small_parts, "pi5")

    assert sorted(path.name for path in folder.iterdir()) == ["bracket.stl", "chest_box_jetson.stl", "notes.txt"]


def test_viewer_page_names_the_board_and_keeps_the_title_bar_off_the_model(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, small_parts: list[m.Part]) -> None:
    monkeypatch.setattr(export, "OUT", tmp_path)

    page = export.export_viewer(small_parts, "jetson").read_text(encoding="utf-8")

    assert "Jetson Orin Nano 카트리지" in page
    assert "(jetson" not in page
    assert "position: fixed" not in page      # a fixed bar used to cover the top of the head


def test_assembly_step_and_viewer_page_are_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                   small_parts: list[m.Part]) -> None:
    monkeypatch.setattr(export, "OUT", tmp_path)

    step = export.export_step(small_parts, "pi5")
    page = export.export_viewer(small_parts, "pi5").read_text(encoding="utf-8")

    assert step.stat().st_size > 0
    assert "<model-viewer" in page
    assert "data:model/gltf-binary;base64," in page


def test_rotating_torso_parts_clear_the_lower_body(parts: list[m.Part]) -> None:
    clearance = checks.yaw_clearance(parts)

    assert clearance["gap_mm"] > 0
    assert clearance["lowest_rotating_part"].startswith("arm_")


def test_arm_only_touches_the_head_shell_when_raised_overhead(parts: list[m.Part],
                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(checks, "ARM_ANGLES", (0, 90, -90, 180))

    hits = checks.arm_sweep(parts)

    assert set(hits) <= {"180"}
    assert hits.get("180", ["head_shell"]) == ["head_shell"]


def _refuse(a: cq.Shape, b: cq.Shape) -> float:
    raise checks.OverlapError("stand-in kernel failure")


def _plate_with_posts() -> list[m.Part]:
    """A printed plate and a purchased set of three posts that each dip 1 mm into it."""
    plate = cq.Workplane("XY").box(30, 10, 2, centered=False)
    posts = [cq.Workplane("XY").circle(2).extrude(5).translate((x, 5, 1)).val() for x in (5, 15, 25)]
    return [m.printed_part("plate", plate),
            m.purchased_part("posts", cq.Compound.makeCompound(posts), 1.0, m.COLOR_METAL)]


def test_overlap_is_added_up_over_every_solid_of_a_part() -> None:
    result = checks.interferences(_plate_with_posts())

    assert [(row["a"], row["b"]) for row in result["overlaps"]] == [("plate", "posts")]
    assert result["overlaps"][0]["overlap_mm3"] == pytest.approx(3 * math.pi * 2 ** 2 * 1, abs=0.1)
    assert result["failed_pairs"] == []


def test_parts_that_only_touch_are_not_reported_as_overlapping(small_parts: list[m.Part]) -> None:
    neighbour = small_parts[0].shape.translate((10, 0, 0))
    touching = [small_parts[0], m.purchased_part("neighbour", neighbour, 1.0, m.COLOR_BOARD)]

    result = checks.interferences(touching)

    assert result == {"overlaps": [], "failed_pairs": []}


def test_a_boolean_the_kernel_cannot_evaluate_is_listed_not_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(checks, "_overlap_volume", _refuse)

    result = checks.interferences(_plate_with_posts())

    assert result["overlaps"] == []
    assert result["failed_pairs"] == [["plate", "posts"]]


def test_an_invalid_boolean_result_is_an_error_not_zero_overlap(monkeypatch: pytest.MonkeyPatch,
                                                                small_parts: list[m.Part]) -> None:
    cube = small_parts[0].shape
    monkeypatch.setattr(cq.Shape, "isValid", lambda self: False)

    with pytest.raises(checks.OverlapError, match="invalid"):
        checks._overlap_volume(cube, cube.translate((5, 0, 0)))


def test_overlap_volume_of_two_shifted_cubes() -> None:
    cube = cq.Workplane("XY").box(10, 10, 10).val()

    assert checks._overlap_volume(cube, cube.translate((5, 0, 0))) == pytest.approx(500.0)
    assert checks._overlap_volume(cube, cube.translate((50, 0, 0))) == 0.0


def test_arm_sweep_flags_a_boolean_it_could_not_evaluate(monkeypatch: pytest.MonkeyPatch) -> None:
    cube = cq.Workplane("XY").box(10, 10, 10).translate((70, p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z))
    obstacle = m.purchased_part("obstacle", cube.translate((2, 0, 0)), 1.0, m.COLOR_BOARD)
    stand_ins = [m.printed_part("arm_left", cube), obstacle]
    monkeypatch.setattr(checks, "ARM_ANGLES", (0,))
    monkeypatch.setattr(checks, "_overlap_volume", _refuse)

    hits = checks.arm_sweep(stand_ins)

    assert hits == {"0": ["obstacle (overlap test failed)"]}


def test_dimension_sheet_labels_carry_the_design_numbers() -> None:
    front = [dim.label for dim in views._front_dimensions()]
    side = [dim.label for dim in views._side_dimensions("pi5", [0.0, -17.6, 260.9])]
    notes = [note.text for note in views._iso_callouts("jetson")]

    assert any("620" in label for label in front)
    assert any("261" in label for label in side)
    assert any("Jetson" in text for text in notes)


def test_loading_a_group_without_a_cache_explains_what_to_run(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="cad.base"):
        base.load_group("printed", cache_dir=tmp_path)
