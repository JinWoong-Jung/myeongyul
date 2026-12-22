"""The twelve owner-delegated decisions of 2026-11-16, as tests.

F1 in an HHM holder, the guard front-mount yaw waiver, the Pi header socket, the PPTC reason, the boost board's
insulating tape, the PelvisTop lock pilot, the M2.5 x 4 hip-roll case screws, a parts-list line for every
assumed extra, the figure label per variant and the Jetson carrier on printed standoffs.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from probes import NO_VOLUME_MM3, common, highest_point_inside, is_solid_there, parts_hit, yaw_band_under

from cad import actuators as a, assembly, checks, export, frame, model as m, params as p, vitamins as v
from cad.solid import rod
from figure import panels, sheet

ROOT = Path(__file__).resolve().parents[1]
WIRING = ROOT / "electrical" / "wiring.json"
ELECTRICAL_DOC = ROOT / "electrical" / "electrical_design.md"
DESIGN_DOC = ROOT / "docs" / "design.md"
README = ROOT / "README.md"
F1_WORST_LOAD_A = {"pi5": 13.2, "jetson": 15.4}     # F3 at its 10 A limit + logic input + relay coil
F1_FUSE_A = 20.0
LOAD_SHARE_FLOOR = 1.0                              # the holder carries the worst load continuously
HHM_LEAD_D = 4.5                                    # one 12 AWG lead with its insulation (upper bound)
LEAD_16_AWG_D = 3.5
LEAD_STRAIGHT_MM = 5.0
UNDER_F1_ONLY = ("W09", "W19", "W10")               # wires whose only fuse is F1
UNDER_F1_ONLY_JETSON = ("W09J", "W19J")
TORSO_BASE_TO_FRONT_MOUNT_MM = 3.10                 # measured: the nearest turning part to the guard front mount
BATTERY_STOP_TO_FRONT_MOUNT_MM = 4.1
STOP_BAND_DEPTH_MM = 30.0
PILOT_RING_MM = 1.5                                 # boss wall left round the pilot
BOM_KINDS = (a.LOOSE_PURCHASE, a.SEWN_ALLOWANCE, a.PRINTED_ALLOWANCE)


def _wiring() -> dict:
    return json.loads(WIRING.read_text(encoding="utf-8"))


def _links(netlist: dict) -> dict[str, dict]:
    return {link["label"].split()[0]: link for link in netlist["links"]}


def _bom(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, built: list[m.Part], compute: str) -> dict[str, dict]:
    monkeypatch.setattr(export, "OUT", tmp_path)
    rows = json.loads(export.export_bom(built, compute, checks.loose_items(built)).read_text(encoding="utf-8"))
    return {row["name"]: row for row in rows}


# --- 1. F1 main fuse holder ------------------------------------------------------------------------

def test_f1_sits_in_an_hhm_holder_whose_continuous_limit_covers_the_worst_f1_load() -> None:
    # Arrange
    seat = p.CIRCUIT_SEATS["fuse_f1_main"]
    # Act
    limit = v.holder_continuous_a(seat.key, p.F1_FUSE_A)
    # Assert
    assert seat.key == "fuse_hhm" and "HHM" in v.SPEC[seat.key].source
    assert p.F1_FUSE_A == F1_FUSE_A
    assert limit == pytest.approx(min(v.HOLDER_MAX_CONTINUOUS_A["fuse_hhm"], v.HOLDER_FUSE_SHARE * F1_FUSE_A))
    assert all(limit / load >= LOAD_SHARE_FLOOR for load in F1_WORST_LOAD_A.values())
    assert v.holder_continuous_a("fuse", 15.0) == pytest.approx(12.0)         # the HHL figure it replaces


def test_hhm_stand_in_keeps_the_shared_drawing_body_and_weighs_its_heavier_leads() -> None:
    # Arrange
    hhl, hhm = v.SPEC["fuse"], v.SPEC["fuse_hhm"]
    extra_copper = 2 * v.HOLDER_LEAD_MM * (v.AWG_AREA_MM2[12] - v.AWG_AREA_MM2[16]) * v.COPPER_DENSITY
    # Act / Assert
    assert hhm.size == hhl.size
    assert hhm.mass_g == pytest.approx(hhl.mass_g + extra_copper, abs=0.05)
    assert hhm.mass_g > hhl.mass_g


def test_f1_is_the_only_hhm_and_f3_f6_keep_their_hhl_holders(build: tuple[str, list[m.Part]]) -> None:
    compute, built = build
    by_name = {part.name: part for part in built}

    seats = {**p.CIRCUIT_SEATS, **p.PI5_ONLY_SEATS}

    assert by_name["fuse_f1_main"].mass_g == v.SPEC["fuse_hhm"].mass_g
    assert by_name["fuse_f3_motor"].mass_g == v.SPEC["fuse"].mass_g
    assert [name for name, seat in seats.items() if seat.key == "fuse_hhm"] == ["fuse_f1_main"]
    assert "HHM" in by_name["fuse_f1_main"].note
    if compute == "pi5":
        assert by_name["fuse_f6_5v"].mass_g == v.SPEC["fuse"].mass_g


def test_netlist_names_the_hhm_holder_its_20_a_fuse_and_12_awg_leads() -> None:
    # Arrange
    netlist = _wiring()
    components = {item["id"]: item for item in netlist["components"]}
    links = _links(netlist)
    # Act
    f1 = components["fuse_main"]
    # Assert
    assert "HHM" in f1["label"] and "20 A" in f1["label"] and "HHL" not in f1["label"]
    assert "24 A" in f1["note"] and "16 A" in f1["note"]
    assert all("12 AWG" in links[wire]["label"] for wire in ("W01", "W02"))
    assert links["W01"]["max_amps"] == links["W02"]["max_amps"] == links["W03"]["max_amps"] == F1_FUSE_A


def test_wires_whose_only_fuse_is_f1_are_16_awg_for_the_20_a_fuse() -> None:
    # Arrange
    netlist = _wiring()
    links, jetson = _links(netlist), _links(netlist["phase2_jetson"])
    # Act
    labels = [links[wire]["label"] for wire in UNDER_F1_ONLY] + [jetson[wire]["label"]
                                                                 for wire in UNDER_F1_ONLY_JETSON]
    # Assert
    assert all("16 AWG" in label and "18 AWG" not in label for label in labels), labels
    assert all("F1 15 A" not in label for label in labels)


def test_battery_lead_slot_passes_the_12_awg_hhm_lead_beside_the_16_awg_return(by_name: dict[str, m.Part]) -> None:
    # Arrange
    (x0, x1), (y0, y1) = frame.BATTERY_LEAD_SLOT
    deck = (p.MEASURED_TB_TOP_Z - 1.0, p.MEASURED_TB_TOP_Z + p.DECK_THICKNESS + 1.0)
    centre_x = (x0 + x1) / 2
    # Act: W01 against the front end of the slot, W17 behind it
    w01 = rod("Z", (centre_x, y0 + HHM_LEAD_D / 2, deck[0]), deck[1] - deck[0], HHM_LEAD_D)
    w17 = rod("Z", (centre_x, y0 + HHM_LEAD_D + LEAD_16_AWG_D / 2, deck[0]), deck[1] - deck[0], LEAD_16_AWG_D)
    # Assert
    assert x1 - x0 >= HHM_LEAD_D and y1 - y0 >= HHM_LEAD_D + LEAD_16_AWG_D
    assert common(by_name["torso_tub"].shape, w01) + common(by_name["torso_tub"].shape, w17) == pytest.approx(
        0.0, abs=NO_VOLUME_MM3)


@pytest.mark.parametrize("compute", list(assembly.COMPUTE_BOARDS))
def test_f1_12_awg_lead_has_its_straight_run_at_the_lead_end(builds: dict[str, dict[str, m.Part]],
                                                            compute: str) -> None:
    built = builds[compute]
    outline = built["fuse_f1_main"].shape.BoundingBox()

    lead = rod("X", (outline.xmin - LEAD_STRAIGHT_MM, outline.center.y, outline.center.z), LEAD_STRAIGHT_MM,
               HHM_LEAD_D)

    assert parts_hit(lead, list(built.values()), ignore=("fuse_f1_main",)) == []


# --- 2. guard front mount: the written yaw-gap waiver ----------------------------------------------

def test_front_mount_waiver_is_a_named_constant_next_to_the_5_mm_rule_with_its_reason() -> None:
    # Act
    waiver = checks.YAW_GAP_WAIVERS[checks.GUARD_FRONT_MOUNT]
    # Assert
    assert checks.MIN_YAW_GAP_MM == 5.0
    assert waiver.gap_mm == checks.GUARD_FRONT_MOUNT_YAW_GAP_WAIVER_MM == 3.0
    assert "3.10" in waiver.reason and "4.1" in waiver.reason and "owner" in waiver.reason
    assert set(checks.YAW_GAP_WAIVERS) == {checks.GUARD_FRONT_MOUNT}
    assert checks.yaw_gap_required(checks.GUARD_FRONT_MOUNT) == 3.0
    assert checks.yaw_gap_required("hip_guard_rear_mount") == checks.yaw_gap_required("battery_stop") == 5.0


def test_battery_stop_is_sheltered_by_the_tray_and_never_the_lowest_rotating_part(parts: list[m.Part]) -> None:
    clearance = checks.yaw_clearance(parts)

    assert clearance["sheltered_by_torso_base"] == ["battery_stop"]
    assert clearance["lowest_rotating_part"] != "battery_stop"
    assert clearance["gap_mm"] >= checks.MIN_YAW_GAP_MM


def test_under_the_battery_stop_only_the_waived_front_mount_comes_nearer_than_5_mm(
        parts: list[m.Part], by_name: dict[str, m.Part]) -> None:
    # Arrange
    outline = by_name["battery_stop"].shape.BoundingBox()
    band = yaw_band_under(outline, STOP_BAND_DEPTH_MM)
    fixed = [part for part in parts if not assembly.turns_with_torso(part.name)]
    # Act
    tops = {part.name: highest_point_inside([part], band) for part in fixed}
    near = {name: round(outline.zmin - top, 2) for name, top in tops.items()
            if outline.zmin - top < checks.MIN_YAW_GAP_MM}
    # Assert: the documented exception, and no other fixed part inside 5 mm
    assert list(near) == [checks.GUARD_FRONT_MOUNT]
    assert near[checks.GUARD_FRONT_MOUNT] == pytest.approx(BATTERY_STOP_TO_FRONT_MOUNT_MM, abs=0.05)
    assert near[checks.GUARD_FRONT_MOUNT] >= checks.GUARD_FRONT_MOUNT_YAW_GAP_WAIVER_MM


def test_front_mount_report_row_holds_the_waiver_and_every_other_piece_the_5_mm_rule(parts: list[m.Part]) -> None:
    rows = {row["guard_piece"]: row for row in checks.guard_yaw_clearance(parts)}

    front = rows.pop(checks.GUARD_FRONT_MOUNT)

    assert front["nearest_part"] == "torso_base"
    assert front["gap_mm"] == pytest.approx(TORSO_BASE_TO_FRONT_MOUNT_MM, abs=0.01)
    assert front["required_mm"] == checks.GUARD_FRONT_MOUNT_YAW_GAP_WAIVER_MM <= front["gap_mm"]
    assert all(row["required_mm"] == checks.MIN_YAW_GAP_MM <= row["gap_mm"] for row in rows.values())


# --- 3. Pi 5 header socket, 5. boost board tape, 8. case screws, 9. extras on the parts list -------

def test_pi_header_socket_is_in_the_netlist_and_only_on_the_pi5_parts_list(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, builds: dict[str, dict[str, m.Part]]) -> None:
    # Arrange
    netlist = _wiring()
    pi5 = {item["id"]: item for item in netlist["components"]}["pi5"]
    links = _links(netlist)
    # Act
    boms = {compute: _bom(tmp_path, monkeypatch, list(built.values()), compute) for compute, built in builds.items()}
    # Assert
    assert "2×20 암 소켓 헤더" in pi5["note"] and "51 × 5 mm" in pi5["note"]
    assert all("2×20 암 소켓 헤더" in links[wire]["label"] for wire in ("W48", "W49", "W43"))
    row = boms["pi5"][checks.PI_HEADER_SOCKET]
    assert row["kind"] == a.LOOSE_PURCHASE and row["count"] == 1 and row["mass_g"] > 0
    assert checks.PI_HEADER_SOCKET not in boms["jetson"]


def test_boost_board_tape_is_a_jetson_parts_list_line_with_its_mass_and_step(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, builds: dict[str, dict[str, m.Part]]) -> None:
    boms = {compute: _bom(tmp_path, monkeypatch, list(built.values()), compute) for compute, built in builds.items()}

    row = boms["jetson"][checks.BOOST_INSULATION]

    assert row["kind"] == a.LOOSE_PURCHASE and 0 < row["mass_g"] < 1.0
    assert "polyimide" in row["note"] and "tub front face" in row["note"]
    assert checks.BOOST_INSULATION_THICKNESS_MM < checks.BOOST_TUB_GAP_MM
    assert checks.BOOST_INSULATION not in boms["pi5"]
    assert "polyimide" in p.JETSON_ONLY_SEATS["boost_15v"].anchor


def test_boost_board_keeps_its_0_3_mm_from_the_tub_front_face(jetson_by_name: dict[str, m.Part]) -> None:
    board = jetson_by_name["boost_15v"].shape.BoundingBox()

    assert p.TUB_Y[0] - board.ymax == pytest.approx(checks.BOOST_TUB_GAP_MM, abs=0.01)


def test_hip_roll_case_screws_are_m2_5_x_4_without_washers_and_enter_2_45_mm() -> None:
    # Act
    entry = a.hip_roll_screw_entry_mm()
    # Assert
    assert a.HIP_ROLL_CASE_SCREW_LENGTH == 4.0 and a.MODELLED_CASE_SCREW_LENGTH == 5.0
    assert entry == pytest.approx(2.45)
    assert a.SCREW_ENTRY_MARGIN_MM == pytest.approx(0.55)
    assert entry <= a.XC430_SIDE_HOLE_DEPTH_MAX
    assert not hasattr(a, "WASHER_THICKNESS") and not hasattr(a, "WASHER_MASS_G")
    assert "washer" not in a.SERVO_GROUP_NOTE and "M2.5 x 4" in a.SERVO_GROUP_NOTE


def test_sixteen_case_screws_are_a_parts_list_line_and_no_washer_is_counted(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, parts: list[m.Part]) -> None:
    # Act
    bom = _bom(tmp_path, monkeypatch, parts, "pi5")
    rows = {row["name"] for row in checks.mass_rows(parts)}
    # Assert
    screws = [bom[f"hip_roll_case_screws_{tag}"] for tag in ("left", "right")]
    assert sum(row["count"] for row in screws) == 16
    assert all(row["kind"] == a.LOOSE_PURCHASE and "M2.5 x 4" in row["note"] for row in screws)
    assert not any("washer" in name for name in [*bom, *rows])


def test_every_assumed_extra_with_mass_has_a_parts_list_line(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                            build: tuple[str, list[m.Part]]) -> None:
    # Arrange
    compute, built = build
    bom = _bom(tmp_path, monkeypatch, built, compute)
    extras = [row for row in checks.mass_rows(built) if row["kind"] == "extra" and row["mass_g"] > 0]
    # Act
    listed = sum(row["mass_g"] for row in bom.values() if row["kind"] in (*BOM_KINDS, a.MASS_CORRECTION))
    # Assert
    assert listed == pytest.approx(sum(row["mass_g"] for row in extras), abs=0.05)
    assert {"hip_guard_tab_screws", "hip_guard_lock_screw", "hip_guard_front_screws", "pptc_rxef025",
            "pptc_ruef250", "new_fasteners_inserts", "wiring_and_connectors"} <= set(bom)
    assert bom["hip_guard_tab_screws"]["count"] == 4 and bom["pptc_ruef250"]["count"] == 2
    assert all(row["kind"] in (*BOM_KINDS, a.MASS_CORRECTION) for row in bom.values() if "count" in row)


# --- 6. PelvisTop lock pilot ----------------------------------------------------------------------

def test_pelvis_top_carries_the_lock_pilot_on_the_lock_screw_axis(by_name: dict[str, m.Part]) -> None:
    # Arrange
    diameter, depth = p.PELVIS_TOP_LOCK_PILOT
    face = p.MEASURED_PELVIS_BOSS_RADIUS
    tip_y = p.HIP_GUARD_RISER_Y[1] - p.HIP_GUARD_LOCK_SCREW_LENGTH
    core = rod("Y", (0.0, face - depth + 0.2, p.HIP_GUARD_LOCK_Z), depth - 0.4, diameter - 0.2)
    wall = rod("Y", (diameter / 2 + PILOT_RING_MM / 2, face - depth + 0.5, p.HIP_GUARD_LOCK_Z), depth - 1.0, 0.6)
    # Act
    pelvis = assembly.pelvis_top_with_pilot()
    # Assert
    assert face - depth < tip_y                                    # the pilot reaches past the screw tip
    assert common(pelvis, core) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert is_solid_there(pelvis, wall)
    assert common(by_name["phonebot_printed"].shape, core) == pytest.approx(0.0, abs=NO_VOLUME_MM3)


def test_pelvis_top_with_the_pilot_is_written_as_a_printable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                            parts: list[m.Part]) -> None:
    monkeypatch.setattr(export, "OUT", tmp_path)

    written = export.export_printables([part for part in parts if part.name in ("battery_stop", "phonebot_printed")],
                                       "pi5")

    names = {path.name for path in written}
    assert {f"{export.PELVIS_TOP_PRINTABLE}.step", f"{export.PELVIS_TOP_PRINTABLE}.stl"} <= names


# --- 10. figure label, 11. Jetson carrier, 4. and 7. documents ------------------------------------

@pytest.mark.parametrize(("compute", "label"), [("pi5", "Raspberry Pi 5"), ("jetson", "Jetson Orin Nano")])
def test_compute_board_label_follows_the_variant(compute: str, label: str) -> None:
    texts = [panels.note_text(note, compute) for panel in (panels.MAIN, panels.CHEST) for note in panel.notes
             if note.part == "compute_{c}"]

    assert texts == [label, label]


def test_documents_say_the_jetson_carrier_stands_on_printed_standoffs_without_an_adapter_plate() -> None:
    texts = [path.read_text(encoding="utf-8") for path in (DESIGN_DOC, ELECTRICAL_DOC, README)]

    assert all("어댑터 판" not in text for text in texts)
    assert all("출력 스탠드오프" in text for text in texts[:2])


def test_electrical_document_gives_the_reasons_for_the_pptcs_and_the_right_apron() -> None:
    text = ELECTRICAL_DOC.read_text(encoding="utf-8")
    design = DESIGN_DOC.read_text(encoding="utf-8")

    assert "F4, F5를 RUEF250으로 두는 이유" in text and "분기 부하" in text
    apron = next(line for line in design.splitlines() if "오른쪽 에이프런" in line)
    assert "대칭" in apron and "출력" in apron
    assert "symmetric" in frame.wiring_tray.__doc__ and "print" in frame.wiring_tray.__doc__


@pytest.mark.parametrize("compute", ["pi5", "jetson"])
def test_right_column_labels_end_inside_their_slot_for_both_boards(compute: str) -> None:
    # Arrange
    font = sheet._font(sheet.LABEL_PX)
    pairs = [(panels.MAIN, sheet.MAIN_SLOT), *zip(panels.INSETS, sheet.INSET_SLOTS)]
    # Act
    overflow = {(panel.key, note.text): slot.columns[1] + font.getlength(panels.note_text(note, compute)) - slot.size[0]
                for panel, slot in pairs for note in panel.notes if note.side == panels.RIGHT}
    # Assert
    assert {key: px for key, px in overflow.items() if px > 0} == {}


# --- ankle-pitch XC430 (owner decision 2026-11-22) in the documents --------------------------------

PAPER_DOC = ROOT / "docs" / "paper" / "main.tex"
SITE_DOC = ROOT / "docs" / "site" / "index.html"
ORDER_DOC = ROOT / "docs" / "order_list.md"
OLD_SPLIT_PHRASES = ("XL430 11", "11 XL430", "11개와 XC330", "나머지 하체 11", "Eleven joints", "other eleven",
                     "XL430 57.2 g × 11", "XC430 65.0 g × 2")
OLD_TOTALS = ("2,440.2", "2440.2", "2,524.9", "2524.9")


def _totals_g() -> dict[str, float]:
    return {c: json.loads((ROOT / "out" / "report" / f"checks_{c}.json").read_text(encoding="utf-8"))["summary"]
            ["total_g"] for c in ("pi5", "jetson")}


@pytest.mark.parametrize("path", [DESIGN_DOC, README, PAPER_DOC])
def test_documents_give_the_totals_of_the_mass_report_with_four_xc430(path: Path) -> None:
    # Arrange
    text = path.read_text(encoding="utf-8")
    # Act / Assert
    assert all(f"{total:,.1f}" in text for total in _totals_g().values())
    assert [old for old in OLD_TOTALS if old in text] == []
    assert [phrase for phrase in OLD_SPLIT_PHRASES if phrase in text] == []


def test_design_document_counts_nine_xl430_and_four_xc430() -> None:
    # Arrange
    text = DESIGN_DOC.read_text(encoding="utf-8")
    # Act / Assert
    assert "XL430 9개 + XC430 4개" in text
    assert "발목 앞뒤축" in next(line for line in text.splitlines() if line.startswith("| 하체 서보 |"))


def test_site_states_the_rounded_pi5_mass_and_the_four_xc430() -> None:
    # Arrange
    text = SITE_DOC.read_text(encoding="utf-8")
    # Act / Assert
    assert f"{_totals_g()['pi5'] / 1000:.2f} <span" in text
    assert "9 XL430, 4 XC430" in text
    assert [phrase for phrase in OLD_SPLIT_PHRASES if phrase in text] == []


def test_order_list_no_longer_says_the_parts_list_has_the_old_servo_split() -> None:
    # Arrange
    text = ORDER_DOC.read_text(encoding="utf-8")
    entries = a.ankle_pitch_screw_entries_mm()
    # Act / Assert
    assert "이전 구성(XC430 2개)" not in text
    assert f"{min(entries):.2f}" in text and f"{max(entries):.2f}" in text


def test_order_list_compares_against_the_current_budget_document() -> None:
    # Arrange
    text = ORDER_DOC.read_text(encoding="utf-8")
    section = text[text.index("## 10."):]
    # Act / Assert: the 2026-11-22 budget is the current one; 249,273 won is the difference without the button row
    assert "소요예산안_2026-11-22.docx" in section and "400.3만 원" in section
    assert "약 24.9만 원" in section and "24.7" not in section


ELECTRICAL_DOC = ROOT / "electrical" / "electrical_design.md"
WIRING_DOC = ROOT / "electrical" / "wiring.json"
YAWED_TIP_KEYS = ("tip_angles_torso_yaw_plus90_deg", "tip_angles_torso_yaw_minus90_deg")


def _yawed_backward_range() -> tuple[float, float]:
    values = [json.loads((ROOT / "out" / "report" / f"checks_{c}.json").read_text(encoding="utf-8"))["summary"]
              [key]["backward"] for c in ("pi5", "jetson") for key in YAWED_TIP_KEYS]
    return min(values), max(values)


def test_paper_gives_one_yawed_backward_tip_range_from_the_mass_report() -> None:
    # Arrange
    text = PAPER_DOC.read_text(encoding="utf-8")
    low, high = _yawed_backward_range()
    # Act
    line = next(line for line in text.splitlines() if line.startswith("The tip-margin term"))
    # Assert
    assert f"{low:.1f} to {high:.1f}$^\\circ$" in line and "6.6 to 7.0" not in text


def test_paper_labels_the_test_count_as_the_last_full_run() -> None:
    # Arrange
    text = PAPER_DOC.read_text(encoding="utf-8")
    # Act
    line = next(line for line in text.splitlines() if "design-rule tests" in line)
    # Assert
    assert "last full run" in line


@pytest.mark.parametrize("path", [DESIGN_DOC, ELECTRICAL_DOC])
def test_xl430_ratio_row_is_read_as_the_hip_roll_lever_as_the_checks_notes_say(path: Path) -> None:
    # Arrange
    text = path.read_text(encoding="utf-8")
    # Act / Assert: checks_<c>.json notes: the two XL430 ratios describe no XL430 joint
    assert "XL430을 그대로 쓰는 9개 관절이 받는 몸무게" not in text
    assert "XL430을 그대로 쓰는 나머지 관절의 부담으로 읽는다" not in text
    assert "XL430 관절의 부담이 아니다" in text


def test_electrical_documents_take_the_xc430_11_1_v_stall_current_from_r2_33() -> None:
    # Arrange
    text = ELECTRICAL_DOC.read_text(encoding="utf-8")
    notes = [item["note"] for item in json.loads(WIRING_DOC.read_text(encoding="utf-8"))["components"]
             if "XC430" in item.get("label", "")]
    # Act / Assert: docs/research/finder_r2.md #33 gives 1.7 N m / 1.3 A at 11.1 V
    assert "1.7 N m / 1.3 A(11.1 V)" in text and "R2 #33" in text
    assert "11.1 V 스톨 전류는 실측으로 정함" not in text and "11.1 V 스톨 전류와 무부하 전류는" not in text
    assert len(notes) == 4 and all("1.7 N m / 1.3 A(11.1 V)" in note for note in notes)
    assert not any("스톨 전류 미확인" in note for note in notes)


def test_electrical_ankle_torque_sentence_names_the_limit_it_compares_with() -> None:
    # Arrange
    text = ELECTRICAL_DOC.read_text(encoding="utf-8")
    # Act / Assert
    assert "발끝 쪽으로 가면 1.4 N m를 넘는다" not in text
    assert "시뮬레이션 한도 0.93 N m를 넘고" in text

