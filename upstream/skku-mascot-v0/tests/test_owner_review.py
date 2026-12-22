"""Review of the owner-decision round (2026-11-16): the F1 budget, the lead slot clearance, the case-screw
engagement, the Jetson carrier standoffs and the document wording, as tests.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from cad import actuators as a, assembly, checks, export, frame, model as m, power, vitamins as v

ROOT = Path(__file__).resolve().parents[1]
ELECTRICAL_DOC = ROOT / "electrical" / "electrical_design.md"
DESIGN_DOC = ROOT / "docs" / "design.md"
README = ROOT / "README.md"
F1_CONTINUOUS_LOAD_A = {"pi5": 11.2, "jetson": 13.4}    # F3 at its holder's 8 A + logic input + relay coil
F1_PEAK_LOAD_A = {"pi5": 13.2, "jetson": 15.4}          # F3 at its 10 A fuse rating
F1_HOLDER_LIMIT_A = 16.0
COMFORT_SHARE = 0.85                                    # continuous F1 load at most this share of the holder limit
MIN_CASE_SCREW_ENGAGEMENT_MM = 2.0                      # about 4.4 pitches of M2.5 x 0.45
SLOT_CLEARANCE_MM = 0.2                                 # free room round the leads in the battery-lead slot
HHM_LEAD_D = 4.5
LEAD_16_AWG_D = 3.5
FLOAT_SLACK_MM = 1e-9


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# --- F1 budget --------------------------------------------------------------------------------------

@pytest.mark.parametrize("compute", list(assembly.COMPUTE_BOARDS))
def test_f1_continuous_load_stays_within_the_comfort_share_of_the_holder_limit(compute: str) -> None:
    # Act
    budget = power.f1_budget(compute)
    # Assert
    assert budget["holder_limit_a"] == pytest.approx(F1_HOLDER_LIMIT_A)
    assert budget["continuous_load_a"] == pytest.approx(F1_CONTINUOUS_LOAD_A[compute], abs=0.05)
    assert budget["peak_load_a"] == pytest.approx(F1_PEAK_LOAD_A[compute], abs=0.05)
    assert power.F1_CONTINUOUS_SHARE_MAX == COMFORT_SHARE
    assert budget["continuous_share"] <= COMFORT_SHARE
    assert budget["peak_share"] <= 1.0


def test_f1_peak_headroom_is_reported_for_the_jetson_build() -> None:
    budget = power.f1_budget("jetson")

    assert budget["peak_headroom_a"] == pytest.approx(0.6, abs=0.05)
    assert budget["continuous_headroom_a"] == pytest.approx(2.6, abs=0.05)


def test_f3_holder_limit_is_the_continuous_motor_rail_figure() -> None:
    assert power.motor_continuous_a() == pytest.approx(v.holder_continuous_a("fuse", power.F3_FUSE_A))
    assert power.motor_continuous_a() == pytest.approx(8.0)


def test_a_report_with_f1_past_its_comfort_share_fails() -> None:
    # Arrange
    report = {"interferences": {"overlaps": [], "failed_pairs": []}, "yaw_clearance": {"gap_mm": 6.0},
              "arm_sweep_collisions": {}, "f1_budget": {"continuous_share": 0.9, "peak_share": 1.01,
                                                         "continuous_share_max": COMFORT_SHARE}}
    # Act
    found = checks.failures(report)
    # Assert
    assert any("F1 continuous" in line for line in found)
    assert any("F1 peak" in line for line in found)


def test_electrical_document_states_the_f1_headroom_plainly() -> None:
    text = _text(ELECTRICAL_DOC)
    section = text[text.index("- **F1 = MINI 블레이드 20 A"):text.index("정격이 실제 부하에 맞는지는")]

    assert "0.6 A" in section and "2.6 A" in section and "85%" in section
    assert "감당한다" not in _text(README) and "감당합니다" not in _text(README)


# --- battery-lead slot ------------------------------------------------------------------------------

def test_battery_lead_slot_leaves_room_round_both_leads() -> None:
    # Arrange
    (x0, x1), (y0, y1) = frame.BATTERY_LEAD_SLOT
    y_front = max(y0, frame.p.TUB_Y[0])                    # the deck ends at its front edge
    # Act
    room_x = (x1 - x0) - HHM_LEAD_D
    room_y = (y1 - y_front) - (HHM_LEAD_D + LEAD_16_AWG_D)
    # Assert
    assert min(room_x, room_y) >= SLOT_CLEARANCE_MM - FLOAT_SLACK_MM


def _dash(value: float) -> str:
    text = f"{value:g}"
    return text.replace("-", "−")


def test_documents_give_the_battery_lead_slot_as_the_model_cuts_it() -> None:
    # Arrange
    (x0, x1), (y0, y1) = frame.BATTERY_LEAD_SLOT
    span_x, span_y = f"X {_dash(x0)}~{_dash(x1)}", f"Y {_dash(y0)}~{_dash(y1)}"
    # Act
    mentions = [line for path in (ELECTRICAL_DOC, DESIGN_DOC) for line in _text(path).splitlines()
                if "배터리 리드 슬롯(" in line]
    # Assert
    assert mentions
    assert all(span_y in line for line in mentions), mentions
    assert all(span_x in line for line in mentions if "X −" in line), mentions
    assert "−37~−30" not in _text(ELECTRICAL_DOC)


# --- hip-roll case screws ---------------------------------------------------------------------------

def test_case_screws_engage_at_least_the_minimum_thread_length() -> None:
    assert a.MIN_CASE_SCREW_ENGAGEMENT_MM == MIN_CASE_SCREW_ENGAGEMENT_MM
    assert a.hip_roll_screw_entry_mm() >= a.MIN_CASE_SCREW_ENGAGEMENT_MM
    assert "pull" in a.HIP_ROLL_CASE_SCREW_NOTE and "first leg" in a.HIP_ROLL_CASE_SCREW_NOTE


def test_electrical_document_keeps_no_washer_trace() -> None:
    text = _text(ELECTRICAL_DOC)
    row = next(line for line in text.splitlines() if line.startswith("| B. hip roll 2개를 XC430"))

    assert "와셔를 끼운다" not in text and "2.95 mm" not in text
    assert "M2.5 × 4" in row and "2.45 mm" in row
    assert "당겨" in _text(DESIGN_DOC)


def test_electrical_document_names_the_20_a_fuse_to_buy() -> None:
    text = _text(ELECTRICAL_DOC)

    assert "일반형 10 A, 20 A" in text and "일반형 10 A, 15 A" not in text


# --- Jetson carrier standoffs -----------------------------------------------------------------------

def test_jetson_carrier_standoffs_carry_a_placeholder_mass_and_parts_list_line(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, builds: dict[str, dict[str, m.Part]]) -> None:
    # Arrange
    monkeypatch.setattr(export, "OUT", tmp_path)
    # Act
    rows = {compute: {row["name"]: row for row in json.loads(
        export.export_bom(list(built.values()), compute, checks.loose_items(list(built.values())))
        .read_text(encoding="utf-8"))} for compute, built in builds.items()}
    # Assert
    line = rows["jetson"][checks.JETSON_STANDOFFS]
    assert line["kind"] == a.PRINTED_ALLOWANCE and line["count"] == 4 and line["mass_g"] > 0
    assert checks.JETSON_STANDOFFS not in rows["pi5"]


def test_chest_cartridge_has_no_adapter_plate_and_no_two_part_mount_helper() -> None:
    assert not hasattr(frame, "_chest_mount_points")
    assert not hasattr(frame, "ADAPTER_INSERT_X")


@pytest.mark.xfail(strict=True, reason="the Jetson carrier's hole positions are measured on a kit first")
def test_jetson_carrier_standoffs_are_modelled_on_the_carrier_holes() -> None:
    assert frame.compute_hole_points("jetson") != []


def test_documents_say_the_jetson_standoffs_are_placed_after_the_carrier_is_measured() -> None:
    lines = [line for path in (DESIGN_DOC, README) for line in _text(path).splitlines()
             if "Jetson 캐리어" in line and "스탠드오프" in line]

    assert lines
    assert all("실측" in line or "잰 뒤" in line or "재서" in line for line in lines), lines


# --- wording ----------------------------------------------------------------------------------------

NEGATIVE_PHRASES = ("커넥터를 지켜 줄 퓨즈는 없다", "커넥터 보호가 더 약해진다", "이번 검토의 제조사 페이지에 없음",
                    "트레이에 묶는 퓨즈는 없다", "받치는 퓨즈 없이")


@pytest.mark.parametrize("path", [ELECTRICAL_DOC, DESIGN_DOC])
def test_rewritten_passages_use_positive_phrasing(path: Path) -> None:
    text = _text(path)

    assert [phrase for phrase in NEGATIVE_PHRASES if phrase in text] == []
    assert not re.search(r"\S·\S", text)


# --- wire table against the netlist -----------------------------------------------------------------

WIRE_ROW = re.compile(r"\| (W\d+J?) \| [^|]+\| [^|]+\| ([\d.]+) \| ([^|]+)\|")
GAUGE = re.compile(r"(\d+)(?:~\d+)? AWG")


def _netlist_links() -> dict[str, dict]:
    netlist = json.loads((ROOT / "electrical" / "wiring.json").read_text(encoding="utf-8"))
    links = [*netlist["links"], *netlist["phase2_jetson"]["links"]]
    return {link["label"].split()[0]: link for link in links}


def test_electrical_wire_table_gives_the_netlist_current_and_gauge() -> None:
    # Arrange
    links = _netlist_links()
    rows = [match for line in _text(ELECTRICAL_DOC).splitlines() if (match := WIRE_ROW.match(line))
            and match.group(1) in links]
    # Act
    wrong = []
    for row in rows:
        link = links[row.group(1)]
        doc_gauge, net_gauge = GAUGE.search(row.group(3)), GAUGE.search(link["label"])
        if float(row.group(2)) != float(link["max_amps"]) or (
                doc_gauge and net_gauge and doc_gauge.group(1) != net_gauge.group(1)):
            wrong.append(row.group(1))
    # Assert
    assert rows and wrong == []
