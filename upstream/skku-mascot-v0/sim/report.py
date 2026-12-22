"""The joint-torque report: per-case JSON (out/report/sim_torque_<config>.json) and a compact Markdown summary per
joint group (out/report/sim_torque_<config>.md).

Ratios: |torque| / 0.93 N m (the simulation limit of every joint, PhoneBot paper Table IV) and |torque| / stall
torque of the joint's servo at 11.1 V (XL430-W250-T 1.4 N m; XC430-W240-T 1.7 N m at hip roll and ankle pitch;
cad/actuators.py).
Verdict of a torque: within limit (<= 0.93 N m), over the simulation limit but under stall, or over stall.
Two verdicts per group: over every static case (CoP up to the sole edge, the tipping point itself) and over the
static cases whose centres of pressure stay at least COP_MARGIN_MM inside every sole edge. Reference-only cases
(the hand-number definition, group H) are in neither.
"""
from __future__ import annotations

import json
import logging
import math
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from types import MappingProxyType

from cad import actuators as act
from sim import joints as jt, static_cases as sc, statics

LOG = logging.getLogger(__name__)

LIMIT_NM = jt.SERVO.torque_limit
WITHIN = "within limit"
OVER_LIMIT = "over the simulation limit but under stall"
OVER_STALL = "over stall"
GROUPS = ("knee", "hip pitch", "ankle pitch", "ankle roll", "hip roll", "hip yaw", "torso yaw")
PAPER, STUDY = "paper", "study"
DIGITS = 3
JSON_DIGITS = 6
G_PER_KG = 1000.0
MM_PER_M = 1000.0
PERCENT = 100.0
COP_MARGIN_MM = 10.0
MARGIN_TOLERANCE_M = 1e-6
HAND = (
    ("hip roll, left foot, level pelvis, straight legs", "l", "l_hip_roll", 1.243, "external check"),
    ("hip roll, right foot, level pelvis, straight legs", "r", "r_hip_roll", 1.276, "our recheck"),
)
HAND_TORSO_TURNED_NM = 1.42
HAND_KNEE_HALF_ANGLE_DEG = (14.0, 15.0)
HAND_TOE_ANKLE_NM = (1.52, 1.56)
HAND_BASIS = ("The hand numbers in N m were worked out on the Pi 5 mass model of 2440.2 g, before the two ankle-pitch "
              "XC430 (+15.6 g); the column 'simulation, hand definition' applies the same definition to the current "
              "mass rows, so part of the gap to the hand number is that mass.")
PLUMB_NOTE = ("the simulation leans the swing leg parallel to the stance leg (the feet stay 105 mm apart); the hand "
              "number keeps the swing leg plumb, a reference pose in which the swing sole overlaps the stance foot")
KNEE_NOTE = ("the hand formula is not in the project documents; an inverted-pendulum lever (CoM height above the "
             "knee x sin half-angle) is not comparable with these equilibrium statics, where the knee torque depends "
             "on the CoP position as much as on the bend (see the D heel and toe crouch sweeps)")


def joint_group(name: str) -> str:
    """Summary group of a joint name (side prefix dropped)."""
    base = name[2:] if name[:2] in ("l_", "r_") else name
    group = base.replace("_", " ")
    if group not in GROUPS:
        raise ValueError(f"joint {name} has no summary group")
    return group


def stall_torque(name: str) -> float:
    """Stall torque (N m, 11.1 V) of the joint's servo."""
    return act.XC430_STALL_TORQUE_11V1 if name in act.XC430_JOINTS else act.XL430_STALL_TORQUE


def verdict(torque_nm: float, stall_nm: float, limit_nm: float = LIMIT_NM) -> str:
    """Within the simulation limit, over it but under stall, or over stall."""
    size = abs(torque_nm)
    if size <= limit_nm:
        return WITHIN
    return OVER_LIMIT if size <= stall_nm else OVER_STALL


def joint_rows(torques: Mapping[str, float]) -> dict[str, dict]:
    """Torque, both ratios and the servo of each joint."""
    return {name: {"torque_nm": round(value, JSON_DIGITS), "ratio_to_sim_limit": abs(value) / LIMIT_NM,
                   "ratio_to_stall": abs(value) / stall_torque(name),
                   "servo": act.XC430 if name in act.XC430_JOINTS else act.XL430} for name, value in torques.items()}


def cop_margin_m(case: sc.StaticCase) -> float:
    """Smallest distance (m) of the case's centres of pressure to a sole edge."""
    return min(statics.sole_margin(side, cop) for side, cop in case.cops_m.items())


def case_record(case: sc.StaticCase) -> dict:
    """One static case as plain data."""
    return {"name": case.name, "group": case.group, "series": case.series, "variant": case.variant,
            "load": case.load, "stance": list(case.stance), "knee_deg": case.knee_deg, "tilt_deg": case.tilt_deg,
            "torso_yaw_deg": case.torso_yaw_deg, "cop_at": case.cop_at, "cop_offset_mm": case.cop_offset_mm,
            "cop_margin_mm": MM_PER_M * cop_margin_m(case), "reference_only": case.reference_only,
            "lean_deg": case.lean_deg, "swing_mode": case.swing_mode, "com_m": list(case.com_m),
            "support_forces_n": dict(case.forces_n), "cops_m": {k: list(v) for k, v in case.cops_m.items()},
            "cop_on_sole": dict(case.cop_inside), "balance_residual": case.residual,
            "swing_clearance_m": case.swing_clearance_m, "joints": joint_rows(case.torques)}


def _worst_static(cases: Iterable[sc.StaticCase], group: str) -> dict | None:
    best = None
    for case in cases:
        for joint, value in case.torques.items():
            if joint_group(joint) == group and (best is None or abs(value) > best["torque_nm"]):
                best = {"case": case.name, "load": case.load, "joint": joint, "torque_nm": abs(value),
                        "ratio_to_sim_limit": abs(value) / LIMIT_NM, "ratio_to_stall": abs(value) / stall_torque(joint)}
    return best


def _worst_motion(motions: Iterable[dict], group: str) -> dict | None:
    best = None
    for run in motions:
        for joint, stats in run["joints"].items():
            if joint_group(joint) == group and (best is None or stats["peak_torque_nm"] > best["peak_torque_nm"]):
                best = {"motion": run["name"], "servo": run["servo"], "fell": run["fell"],
                        "fell_in": run.get("fell_in"), "joint": joint, "peak_torque_nm": stats["peak_torque_nm"],
                        "time_at_limit": stats["time_at_limit"],
                        "ratio_to_stall": stats["peak_torque_nm"] / stall_torque(joint)}
    return best


def _required(item: dict | None, group: str, what: str) -> dict:
    if item is None:
        raise ValueError(f"no static case for joint group {group} ({what})")
    return item


def _group_row(group: str, cases: Sequence[sc.StaticCase], motions: Sequence[dict]) -> dict:
    nominal = [case for case in cases if case.variant == sc.NOMINAL and case.load == 1.0]
    inside = [case for case in cases if cop_margin_m(case) >= COP_MARGIN_MM / MM_PER_M - MARGIN_TOLERANCE_M]
    static_all = _required(_worst_static(cases, group), group, "all cases")
    static_nominal = _required(_worst_static(nominal, group), group, "nominal mass, 1.0 x")
    static_inside = _required(_worst_static(inside, group), group, f"CoP {COP_MARGIN_MM:g} mm inside the sole")
    paper = _worst_motion((run for run in motions if run["servo"] == PAPER), group)
    study = _worst_motion((run for run in motions if run["servo"] == STUDY and not run["fell"]), group)
    stood = [item["peak_torque_nm"] for item in (paper, study) if item and not item["fell"]]
    stall = stall_torque(static_all["joint"])
    return {"group": group, "static_nominal": static_nominal, "static_worst": static_all,
            "static_with_cop_margin": static_inside, "motion_paper_servo": paper,
            "motion_study_servo_standing": study,
            "verdict_nominal_static": verdict(static_nominal["torque_nm"], stall),
            "verdict": verdict(max([static_all["torque_nm"], *stood]), stall),
            "verdict_with_cop_margin": verdict(max([static_inside["torque_nm"], *stood]), stall)}


def summary(cases: Sequence[sc.StaticCase], motions: Sequence[dict]) -> list[dict]:
    """Per joint group: worst nominal static case, worst static case of all variants and loads, the same with the
    CoP kept COP_MARGIN_MM inside the soles, worst motion of the paper servo, worst motion of the study servo that
    stayed up, and the verdicts. Reference-only cases and fallen runs set no verdict."""
    real = [case for case in cases if not case.reference_only]
    if not real:
        raise ValueError("no static case to summarise")
    return [_group_row(group, real, motions) for group in GROUPS]


def _case_of(cases: Sequence[sc.StaticCase], joint: str, **fields: object) -> sc.StaticCase | None:
    found = [case for case in cases if all(getattr(case, key) == value for key, value in fields.items())]
    return max(found, key=lambda case: abs(case.torques[joint]), default=None)


def _size(case: sc.StaticCase | None, joint: str) -> float | None:
    return None if case is None else abs(case.torques[joint])


def _difference(value: float | None, hand: float) -> float | None:
    return None if value is None else value - hand


KNEE_OF_SERIES: Mapping[str, tuple[str, ...]] = MappingProxyType({
    sc.MID_CROUCH_SERIES[0]: ("l_knee", "r_knee"), sc.MID_CROUCH_SERIES[1]: ("l_knee",),
    sc.MID_CROUCH_SERIES[2]: ("r_knee",)})          # the supporting knees of each mid-foot crouch sweep


def _knee_row(row: dict) -> dict:
    half = row["half_angle_deg"]
    note = None if half is not None else (f"not reached up to knee {row['swept_to_knee_deg']:g} deg "
                                          f"(max {row['max_abs_torque_nm']:.3f} N m)")
    return {"item": f"knee reaches 0.93 N m, {row['series']}, 1.3 x load ({row['joint']})", "sim": half,
            "hand": list(HAND_KNEE_HALF_ANGLE_DEG), "hand_source": "design review",
            "unit": "deg crouch half-angle (knee bend / 2)", "note": note, "why": KNEE_NOTE,
            "difference": None if half is None else half - sum(HAND_KNEE_HALF_ANGLE_DEG) / 2.0}


def _hip_roll_rows(cases: Sequence[sc.StaticCase], design_index_nm: float) -> list[dict]:
    base = {"variant": sc.NOMINAL, "load": 1.0}
    rows = []
    for item, side, joint, hand, source in HAND:
        case = _case_of(cases, joint, series=f"B {sc.SIDE_WORD[side]}", knee_deg=0.0, **base)
        plumb = _size(_case_of(cases, joint, series=f"H {sc.SIDE_WORD[side]} swing plumb", torso_yaw_deg=0.0,
                               **base), joint)
        rows.append({"item": item, "sim": _size(case, joint), "sim_hand_definition": plumb, "hand": hand,
                     "hand_source": source, "unit": "N m", "difference": _difference(_size(case, joint), hand),
                     "design_index_nm": design_index_nm, "case": None if case is None else case.name,
                     "why": PLUMB_NOTE, "hand_basis": HAND_BASIS})
    turned = [(_size(_case_of(cases, f"{s}_hip_roll", group=group, stance=(s,), **base), f"{s}_hip_roll"))
              for group in ("C", "H") for s in sc.SIDE_WORD]
    value = max((v for v in turned[:2] if v is not None), default=None)
    plumb = max((v for v in turned[2:] if v is not None), default=None)
    rows.append({"item": "hip roll, one foot, torso turned +-90 deg", "sim": value, "sim_hand_definition": plumb,
                 "hand": HAND_TORSO_TURNED_NM, "hand_source": "our recheck", "unit": "N m",
                 "difference": _difference(value, HAND_TORSO_TURNED_NM), "why": PLUMB_NOTE, "hand_basis": HAND_BASIS})
    return rows


def _toe_rows(cases: Sequence[sc.StaticCase]) -> list[dict]:
    rows = []
    for side, word in sc.SIDE_WORD.items():
        joint = f"{side}_ankle_pitch"
        case = _case_of(cases, joint, series=f"D {word} toe", knee_deg=0.0, variant=sc.NOMINAL, load=1.0)
        value = _size(case, joint)
        upright = None if case is None or case.lean_deg is None else value / math.cos(math.radians(case.lean_deg))
        why = None if upright is None else (f"the one-foot pose leans the legs {case.lean_deg:.1f} deg in roll, which "
                                            f"tilts the ankle-pitch axis; |torque| / cos(lean) = {upright:.3f} N m")
        rows.append({"item": f"ankle pitch, CoP at the toe edge, {word} only", "sim": value,
                     "sim_hand_definition": upright, "hand": list(HAND_TOE_ANKLE_NM), "hand_source": "external check",
                     "unit": "N m", "difference": _difference(value, sum(HAND_TOE_ANKLE_NM) / 2.0),
                     "case": None if case is None else case.name, "why": why, "hand_basis": HAND_BASIS})
    return rows


def hand_comparison(cases: Sequence[sc.StaticCase], crossings: Sequence[dict],
                    design_index_nm: float) -> list[dict]:
    """The simulation against the earlier hand numbers (for comparison only; the model is not tuned to them), with
    the simulation also under the hand number's definition where that definition can be stated. design_index_nm:
    the hip-roll torque index of the mass report (checks_<config>.json summary), shown beside the hip-roll rows."""
    knees = [_knee_row(row) for row in crossings if row["joint"] in KNEE_OF_SERIES.get(row["series"], ())
             and row["load"] == sc.WALKING_LOAD and row["variant"] == sc.NOMINAL]
    return [*_hip_roll_rows(cases, design_index_nm), *knees, *_toe_rows(cases)]


def _fmt(value: float | None, digits: int = DIGITS) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def _static_cell(item: dict | None) -> str:
    if not item:
        return "-"
    return (f"{item['torque_nm']:.3f} N m ({item['ratio_to_sim_limit']:.2f} x limit, {item['ratio_to_stall']:.2f} x "
            f"stall) {item['joint']}, {item['case']}, {item['load']:g} x")


def _motion_cell(item: dict | None) -> str:
    if not item:
        return "-"
    state = f"FELL in {item['fell_in']}: fall data" if item["fell"] else "stayed up"
    at_clamp = PERCENT * item["time_at_limit"]
    return (f"{item['peak_torque_nm']:.3f} N m peak, {at_clamp:.0f} % at clamp, {item['joint']}, "
            f"{item['motion']} ({state})")


def _summary_table(rows: Sequence[dict]) -> list[str]:
    lines = ["| joint group | worst static, nominal mass, 1.0 x | worst static, all variants and loads | "
             f"worst static, CoP at least {COP_MARGIN_MM:g} mm inside the soles | "
             "worst motion, paper servo (kp 4.0, rho 3.0) | worst motion, study servo (kp 8.0), runs that stayed up | "
             "verdict, nominal static | verdict | verdict with the CoP margin |", "|---" * 9 + "|"]
    for row in rows:
        lines.append(f"| {row['group']} | {_static_cell(row['static_nominal'])} | {_static_cell(row['static_worst'])} "
                     f"| {_static_cell(row['static_with_cop_margin'])} | {_motion_cell(row['motion_paper_servo'])} "
                     f"| {_motion_cell(row['motion_study_servo_standing'])} | {row['verdict_nominal_static']} "
                     f"| {row['verdict']} | {row['verdict_with_cop_margin']} |")
    return lines


def _motion_table(motions: Sequence[dict]) -> list[str]:
    lines = ["| motion | servo | result | max sole height l / r mm | knee peak / at clamp | hip roll peak / at clamp |",
             "|---|---|---|---|---|---|"]
    for run in motions:
        state = (f"fell at {run['fell_at_s']:.2f} s in {run.get('fell_in')}" if run["fell"]
                 else f"stayed up {run['duration_s']:.2f} s")
        heights = " / ".join(f"{MM_PER_M * run['max_sole_height_m'][side]:.1f}" for side in ("l", "r"))
        cells = []
        for name in ("knee", "hip_roll"):
            stats = max((run["joints"][f"{side}_{name}"] for side in ("l", "r")), key=lambda s: s["peak_torque_nm"])
            cells.append(f"{stats['peak_torque_nm']:.3f} N m / {PERCENT * stats['time_at_limit']:.0f} %")
        rho = run.get("backdrive_ratio", 1.0)
        lines.append(f"| {run['name']} | {run['servo']} kp {run['kp']:g} rho {rho:g} | {state} | {heights} | "
                     f"{cells[0]} | {cells[1]} |")
    return lines


def _crossing_table(crossings: Sequence[dict]) -> list[str]:
    lines = ["| crouch series | mass | load | joint | knee bend deg | half-angle deg |", "|---|---|---|---|---|---|"]
    lines += [f"| {row['series']} | {row['variant']} | {row['load']:g} x | {row['joint']} | {row['knee_deg']:.1f} | "
              f"{row['half_angle_deg']:.1f} |" for row in crossings if row["knee_deg"] is not None]
    return lines


def _reach_table(rows: Sequence[dict]) -> list[str]:
    lines = ["| CoP sweep (one foot, straight legs) | mass | load | joint | at sole centre N m | at the edge N m | "
             "edge mm | CoP margin to the edge at 0.93 N m, mm | at stall, mm |", "|---" * 9 + "|"]
    shown = [row for row in rows if (row["variant"], row["load"]) in ((sc.NOMINAL, 1.0), (sc.HEAVY, sc.WALKING_LOAD))]
    lines += [f"| {row['series']} | {row['variant']} | {row['load']:g} x | {row['joint']} | "
              f"{row['torque_at_centre_nm']:.3f} | {row['torque_at_edge_nm']:.3f} | {row['edge_distance_mm']:g} | "
              f"{_fmt(row['margin_mm_at_limit'], 1)} | {_fmt(row['margin_mm_at_stall'], 1)} |" for row in shown]
    return lines


def _hand_table(rows: Sequence[dict]) -> list[str]:
    lines = ["| item | simulation | simulation, hand definition | hand number | difference | unit | why they differ |",
             "|---|---|---|---|---|---|---|"]
    for row in rows:
        hand = row["hand"] if not isinstance(row["hand"], list) else " to ".join(f"{v:g}" for v in row["hand"])
        sim = row.get("note") or _fmt(row["sim"])
        lines.append(f"| {row['item']} | {sim} | {_fmt(row.get('sim_hand_definition'))} | {hand} "
                     f"({row['hand_source']}) | {_fmt(row['difference'])} | {row['unit']} | {row.get('why') or '-'} |")
    return lines


def _model_line(model: Mapping) -> str:
    com = ", ".join(f"{MM_PER_M * v:.1f}" for v in model["com_m"])
    heavy = model["heavy_total_mass_kg"] * G_PER_KG
    return (f"Model: {model['total_mass_kg'] * G_PER_KG:.1f} g (heavy costume {heavy:.1f} g), centre of mass at the "
            f"CAD stand {com} mm. Simulation limit {LIMIT_NM} N m for every joint; stall 1.4 N m (XL430), 1.7 N m "
            "(XC430 hip roll and ankle pitch).")


def render_markdown(report: Mapping) -> str:
    """Compact English summary of one configuration."""
    lines = [f"# Joint torques with the upper body on: {report['config']}", "", _model_line(report["model"]), "",
             "## Per joint group", "", *_summary_table(report["summary"]), "",
             "## Scripted motions (nominal mass)", "", *_motion_table(report["motions"]), "",
             "## Crouch at which a joint first reaches 0.93 N m", "", *_crossing_table(report["crossings"]), "",
             "## How near a sole edge the centre of pressure can go", "", *_reach_table(report["cop_reach"]), "",
             "## Against the earlier hand numbers", "", HAND_BASIS, "",
             *_hand_table(report["hand_comparison"]), ""]
    if report["unreachable"]:
        lines += ["## Postures that could not be built", ""]
        lines += [f"- {item['case']}: {item['reason']}" for item in report["unreachable"]]
        lines.append("")
    lines += ["## Method", ""] + [f"- {note}" for note in report["method"]] + [""]
    return "\n".join(lines)


def write_outputs(report: Mapping, out_dir: Path) -> tuple[Path, Path]:
    """Write sim_torque_<config>.json and .md into out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = out_dir / f"sim_torque_{report['config']}"
    json_path, md_path = stem.with_suffix(".json"), stem.with_suffix(".md")
    json_path.write_text(json.dumps(report, indent=1), encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    LOG.info("wrote %s and %s", json_path, md_path)
    return json_path, md_path
