"""The exported files: true-size SVGs (parsed back), A4 tiles, overview, construction sheet, measurements.json."""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from costume import budget, sheet, svg
from costume.fabrics import FABRICS
from costume.geom import polygon_area, polyline_length
from costume.labels import seam_numbers
from costume.patterns import Piece

SIZE_TOLERANCE = 0.01          # mm
COORD_ROUNDING = 0.02          # mm: the SVG writes coordinates to 0.01 mm
SVG_SIZE = re.compile(r'<svg[^>]*width="([\d.]+)mm" height="([\d.]+)mm" viewBox="0 0 ([\d.]+) ([\d.]+)"')
TEST_SQUARE = re.compile(r'<rect x="[\d.]+" y="[\d.]+" width="50.0" height="50.0"')
PATH = re.compile(r'<path d="M ([^"]*?)( Z)?"')
TRANSLATE = re.compile(r'translate\((-?[\d.]+),(-?[\d.]+)\)')
# Fabric weights as cited in the sources of the costume specification (g/m^2, low and high): an independent
# record to check costume.fabrics against
CITED_GSM = {"satin_blue": (75.0, 104.0), "taffeta_lining": (58.0, 63.0), "power_mesh_black": (76.0, 92.0),
             "lawn_white": (55.0, 90.0), "tricot_cream": (180.0, 260.0), "tricot_brown": (180.0, 260.0),
             "tricot_black": (180.0, 260.0), "tricot_white": (180.0, 260.0), "tricot_red": (180.0, 260.0),
             "tricot_pink": (180.0, 260.0), "poplin_black": (105.0, 110.0), "fusible_light": (30.0, 30.0),
             "foam_pu_3mm": (0.003 * 30.0 * 1000, 0.003 * 30.0 * 1000)}


@pytest.fixture(scope="session")
def exported(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict]:
    out = tmp_path_factory.mktemp("costume")
    return out, sheet.main(out)


def _size(text: str) -> tuple[float, float, float, float]:
    match = SVG_SIZE.search(text)
    assert match, "no svg size"
    return tuple(float(v) for v in match.groups())


def _paths(text: str) -> list[np.ndarray]:
    return [np.array([[float(v) for v in pair.split(",")] for pair in m.group(1).split() if "," in pair])
            for m in PATH.finditer(text)]


def test_every_piece_svg_prints_at_true_size_with_a_test_square(exported: tuple[Path, dict]) -> None:
    out, _ = exported
    for piece in budget.all_pieces():
        text = (out / "pieces" / f"{piece.key}.svg").read_text(encoding="utf-8")
        width, height, view_w, view_h = _size(text)
        assert width == pytest.approx(view_w, abs=SIZE_TOLERANCE)
        assert height == pytest.approx(view_h, abs=SIZE_TOLERANCE)
        assert width >= piece.size[0] + 2 * svg.MARGIN - SIZE_TOLERANCE, piece.key
        assert height == pytest.approx(piece.size[1] + svg.HEADER + 2 * svg.MARGIN, abs=SIZE_TOLERANCE), piece.key
        assert TEST_SQUARE.search(text), piece.key
        assert piece.name_ko in text and piece.name_en in text


def test_drawn_cutting_and_seam_lines_equal_the_piece_geometry(exported: tuple[Path, dict]) -> None:
    # Arrange: the first two paths of a piece SVG are its cutting line and its seam line
    out, _ = exported
    for piece in budget.all_pieces():
        cutting, seam = _paths((out / "pieces" / f"{piece.key}.svg").read_text(encoding="utf-8"))[:2]
        # Act / Assert: area and perimeter read back from the drawing
        assert polygon_area(cutting) == pytest.approx(polygon_area(piece.cutting_line), rel=1e-3), piece.key
        assert polyline_length(seam, closed=True) == pytest.approx(sum(e.length for e in piece.edges),
                                                                   abs=COORD_ROUNDING * len(seam)), piece.key


def test_mass_from_the_drawn_pieces_and_the_cited_fabric_weights(exported: tuple[Path, dict]) -> None:
    # Arrange: every fabric weight lies in the range its source gives
    out, _ = exported
    for key, (low, high) in CITED_GSM.items():
        assert low <= FABRICS[key].gsm <= high, key
    # Act: cloth mass of the sheet goods from the drawn cutting lines (holes subtracted)
    drawn = 0.0
    for piece in budget.all_pieces():
        paths = _paths((out / "pieces" / f"{piece.key}.svg").read_text(encoding="utf-8"))
        area = polygon_area(paths[0]) - sum(polygon_area(h) for h in paths[2:2 + len(piece.holes)])
        drawn += sum(n * area / 1e6 * FABRICS[k].gsm for k, n in piece.cuts if not FABRICS[k].by_length)
    by_length = sum(n * piece.size[1] / 1e3 * FABRICS[k].g_per_m for piece in budget.all_pieces()
                    for k, n in piece.cuts if FABRICS[k].by_length)
    # Assert
    cloth = sum(v.cloth_g for v in budget.garment_masses().values())
    assert drawn + by_length == pytest.approx(cloth, rel=2e-3)


def test_canvas_maps_the_cutting_line_inside_the_page(exported: tuple[Path, dict]) -> None:
    for piece in budget.all_pieces():
        canvas = svg.canvas_for(piece)
        mapped = canvas.map(piece.cutting_line)
        assert mapped.min(axis=0)[0] == pytest.approx(svg.MARGIN, abs=SIZE_TOLERANCE)
        assert mapped.min(axis=0)[1] == pytest.approx(svg.HEADER + svg.MARGIN, abs=SIZE_TOLERANCE)
        assert (mapped.max(axis=0) <= [canvas.width, canvas.height]).all()


def test_pieces_larger_than_a4_come_as_overlapping_a4_tiles_that_join(exported: tuple[Path, dict]) -> None:
    out, data = exported
    large = [piece for piece in budget.all_pieces() if svg.needs_tiles(piece)]
    left, top = (svg.A4[0] - svg.PRINTABLE[0]) / 2, (svg.A4[1] - svg.PRINTABLE[1]) / 2
    step = (svg.PRINTABLE[0] - svg.OVERLAP, svg.PRINTABLE[1] - svg.OVERLAP)
    assert {piece.key for piece in large} == set(data["tiles"])
    for piece in large:
        columns, rows = svg.tile_grid(piece)
        canvas = svg.canvas_for(piece)
        assert (columns - 1) * step[0] + svg.PRINTABLE[0] >= canvas.width
        assert (rows - 1) * step[1] + svg.PRINTABLE[1] >= canvas.height
        for row in range(rows):
            for col in range(columns):
                text = (out / "tiles" / f"{piece.key}_r{row + 1}c{col + 1}.svg").read_text(encoding="utf-8")
                assert _size(text)[:2] == svg.A4
                dx, dy = (float(v) for v in TRANSLATE.search(text).groups())
                assert dx == pytest.approx(left - col * step[0], abs=SIZE_TOLERANCE)
                assert dy == pytest.approx(top - row * step[1], abs=SIZE_TOLERANCE)


def test_overview_and_assembled_drawing_are_written(exported: tuple[Path, dict]) -> None:
    out, _ = exported
    with Image.open(out / "pattern_overview.png") as image:
        assert image.width > 2000 and image.height > 2000
    with Image.open(out / "assembled_views.png") as image:
        assert image.width > 1000 and image.height > 900


def test_construction_sheet_lists_every_seam_number_and_the_order_of_sewing(exported: tuple[Path, dict]) -> None:
    # Arrange
    out, _ = exported
    text = (out / "construction.md").read_text(encoding="utf-8")
    numbers = seam_numbers(budget.all_pieces())
    # Act / Assert
    for heading in ("## 바느질 순서 / Order of sewing", "### 조끼 / robe", "### 머리 덮개 / head cover",
                    "## 이음선 표 / Seam table", "## 시접과 마무리 / Seam allowances and finishes"):
        assert heading in text
    for number in numbers.values():
        assert f"\n| {number} |" in text


def test_piece_svg_edge_labels_carry_match_numbers_and_no_code_names(exported: tuple[Path, dict]) -> None:
    out, _ = exported
    text = (out / "pieces" / "bodice_front_left.svg").read_text(encoding="utf-8")
    numbers = seam_numbers(budget.all_pieces())
    assert f"#{numbers['robe.side.front_left']} " in text
    assert "waist_in" not in text and "front_left-" not in text


def test_mark_labels_do_not_overlap(exported: tuple[Path, dict]) -> None:
    # Arrange: the battery slit and vent mesh labels used to sit on top of each other
    taken: list[tuple[float, float, float, float]] = []
    first = svg._free_spot(taken, (10.0, 10.0), "배터리 트임", svg.TEXT_SMALL)
    # Act
    second = svg._free_spot(taken, (12.0, 10.5), "통풍창", svg.TEXT_SMALL)
    # Assert
    assert second[1] - first[1] >= svg.TEXT_SMALL


def test_measurements_json_holds_eases_areas_fabric_use_and_mass_split(exported: tuple[Path, dict]) -> None:
    out, _ = exported
    data = json.loads((out / "measurements.json").read_text(encoding="utf-8"))
    mass = data["mass"]
    assert {"body", "eases", "finished", "pieces", "seams", "fabric_use", "mass", "fit"} <= set(data)
    assert len(data["pieces"]) == len(budget.all_pieces())
    assert all(p["cut_area_mm2"] >= p["finished_area_mm2"] for p in data["pieces"])
    assert mass["carried_by_torso_g"] + mass["resting_on_hip_hoop_g"] == pytest.approx(mass["total_g"], abs=1e-6)
    assert all(row["ok"] for row in data["fit"]["girth_rows"])
    assert all("number" in seam for seam in data["seams"].values())


def test_piece_record_lists_edges_and_marks() -> None:
    piece: Piece = next(p for p in budget.all_pieces() if p.key == "yoke_left")
    record = sheet.piece_record(piece, ["pieces/yoke_left.svg"])
    assert [m["kind"] for m in record["marks"]].count("snap") == 2
    assert record["cuts"] == [{"fabric": "satin_blue", "count": 1}, {"fabric": "taffeta_lining", "count": 1}]
