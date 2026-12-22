"""Electrical side of the ankle-pitch XC430 decision (owner, 2026-11-22): netlist, wiring diagram, electrical document.

The servo split comes from cad/actuators.py and the masses from out/report/checks_<c>.json, so these tests follow
the CAD model instead of pinning their own copy of the numbers."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from cad import actuators as a

ROOT = Path(__file__).resolve().parents[1]
WIRING = ROOT / "electrical" / "wiring.json"
DIAGRAM = ROOT / "electrical" / "wiring_diagram.png"
ELECTRICAL_DOC = ROOT / "electrical" / "electrical_design.md"
REPORT = ROOT / "out" / "report"
COMPUTES = ("pi5", "jetson")
STALE_SPLIT_PHRASES = ("이 관절 2개만", "나머지 하체 11개", "XL430 11개", "XL430 × 11", "XC430 2개",
                       "XL430 × 5 + XC430 × 1", "나머지 13개", "11 XL430", "the other 11")


def _servos() -> dict[str, dict]:
    components = json.loads(WIRING.read_text(encoding="utf-8"))["components"]
    return {item["id"]: item for item in components if item.get("group") == "motor" and "ID " in item["label"]}


def _summary(compute: str) -> dict:
    return json.loads((REPORT / f"checks_{compute}.json").read_text(encoding="utf-8"))["summary"]


def _doc() -> str:
    return ELECTRICAL_DOC.read_text(encoding="utf-8")


# --- netlist ----------------------------------------------------------------------------------------

def test_netlist_servo_labels_follow_the_actuator_split() -> None:
    # Act
    servos = _servos()
    # Assert
    assert sorted(key for key, item in servos.items() if "XC430" in item["label"]) == sorted(a.XC430_JOINTS)
    assert sorted(key for key, item in servos.items() if "XL430" in item["label"]) == sorted(a.XL430_JOINTS)


@pytest.mark.parametrize("key", a.ANKLE_PITCH_JOINTS)
def test_ankle_pitch_node_gives_the_xc430_ratings_and_the_measured_case_screws(key: str) -> None:
    # Arrange
    entries = a.ankle_pitch_screw_entries_mm()
    expected = ("XC430-W240-T", "모델 번호 1080", "6.5~14.8 V", "80 °C", f"{a.XC430_MASS_G:.0f} g",
                "1.7 N m / 1.3 A(11.1 V)", "1.4 A(12.0 V)", "M2.5 × 12", f"{min(entries):.2f}~{max(entries):.2f} mm",
                f"한계 {a.XC430_SIDE_HOLE_DEPTH_MAX} mm", "미확인")
    # Act
    note = _servos()[key]["note"]
    # Assert
    assert [text for text in expected if text not in note] == []


@pytest.mark.parametrize("key", a.HIP_ROLL_JOINTS)
def test_hip_roll_node_quotes_both_load_ratios_from_the_mass_report(key: str) -> None:
    # Arrange
    pi5, jetson = (_summary(compute)["hip_roll_index_vs_xc430_stall"] for compute in COMPUTES)
    # Act
    note = _servos()[key]["note"]
    # Assert
    assert f"{pi5:.2f}(Pi 5), {jetson:.2f}(Jetson)" in note


def test_netlist_keeps_no_sentence_of_the_two_xc430_split() -> None:
    # Act
    text = WIRING.read_text(encoding="utf-8")
    # Assert
    assert [phrase for phrase in STALE_SPLIT_PHRASES if phrase in text] == []


def test_wiring_diagram_was_drawn_after_the_last_netlist_change() -> None:
    assert DIAGRAM.stat().st_mtime >= WIRING.stat().st_mtime


# --- electrical document ----------------------------------------------------------------------------

def test_electrical_document_counts_nine_xl430_and_four_xc430() -> None:
    # Act
    text = _doc()
    rows = {line.split("|")[1].strip(): line for line in text.splitlines() if line.startswith("| 13")}
    # Assert
    assert [phrase for phrase in STALE_SPLIT_PHRASES if phrase in text] == []
    assert "XL430 9개와 XC330 2개" in text
    assert "XL430 × 9 + XC430 × 4" in text and "XL430 × 4 + XC430 × 2" in text
    assert rows["13"].rstrip().split("|")[-3].strip() == str(a.XL430_COUNT)
    assert rows["13a"].rstrip().split("|")[-3].strip().startswith(str(a.XC430_COUNT))


def test_electrical_document_quotes_the_current_mass_report() -> None:
    # Act
    text = _doc()
    # Assert
    for compute in COMPUTES:
        assert f"{_summary(compute)['total_g']:,.1f} g" in text
    assert f"Z {_summary('pi5')['com_mm'][2]:.1f} mm" in text
    assert "2,440.2" not in text and "2,524.9" not in text and "260.1" not in text


def test_stall_sums_take_the_xc430_11_1_v_current_from_r2_33_and_drop_the_what_if_sums() -> None:
    # Arrange: R2 #33 gives the XC430 1.3 A at 11.1 V, the XL430 value, so the 11.1 V column counts all 13 at 1.3 A
    what_if = (f"{18.50 + 4 * 0.1:.2f} A", f"{20.728 + 4 * 0.1:.2f} A", f"다리 체인 스톨은 {4 * 1.3 + 2 * 1.4:.2f} A")
    # Act
    text = _doc()
    # Assert
    assert "XC430 4개를 R2 #33의 1.3 A(11.1 V)로 셈했다" in text
    assert [phrase for phrase in what_if if phrase in text] == []
    assert "18.70 A" not in text and "20.93 A" not in text


def test_ankle_pitch_row_gives_the_case_screws_as_the_cad_measured_them() -> None:
    # Arrange
    entries = a.ankle_pitch_screw_entries_mm()
    # Act
    row = next(line for line in _doc().splitlines() if line.startswith("| B2. ankle pitch 2개를 XC430"))
    # Assert
    assert "M2.5 × 12" in row and f"{min(entries):.2f}~{max(entries):.2f} mm" in row and "미확인" in row


def test_heat_table_gives_the_xc430_temperature_limit() -> None:
    assert "| XC430 온도 한계 | 80 °C" in _doc()
