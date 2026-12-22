"""Design checks: mass budget, centre of mass, stability margins, link inertia
and part interference.

Run:  python -m cad.checks [pi5|jetson]
Writes out/report/checks_<compute>.json and logs a summary.
"""
from __future__ import annotations

import json
import logging
import math
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

import cadquery as cq
import numpy as np
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.TopTools import TopTools_ListOfShape

from cad import actuators as act, hip_guard, model as m, params as p, power
from cad.assembly import all_parts, turns_with_torso
from cad.model import Part

LOG = logging.getLogger(__name__)
REPORT_DIR = Path(__file__).resolve().parents[1] / "out" / "report"
G = 9.81
XL430_SIM_ACCEL_TORQUE = act.XL430_SIM_ACCEL_TORQUE      # kept here under the old names for the waivers
XL430_STALL_TORQUE = act.XL430_STALL_TORQUE
# ASSUMPTION until the XC430 torque-speed curve is measured: the XL430 simulation limit scaled by the stall ratio.
XC430_SIM_LIMIT_ASSUMED = XL430_SIM_ACCEL_TORQUE * act.XC430_STALL_TORQUE_11V1 / XL430_STALL_TORQUE
XC430_CURVE_NOTE = ("The XC430 torque-speed curve has to be measured on a bench before the simulation uses a separate "
                    "limit for the XC430 joints (hip roll, ankle pitch); until then the simulation keeps the XL430 "
                    "limit everywhere.")
REPORT_NOTES = (
    f"Actuators: {act.XC430} at the {act.XC430_COUNT} hip-roll and ankle-pitch joints "
    f"({', '.join(act.XC430_JOINTS)}), {act.XL430} at the other {act.XL430_COUNT} lower-body joints "
    f"({', '.join(act.XL430_JOINTS)}); the shoulders keep {act.SHOULDER_SERVO}.",
    "hip_roll_index_vs_sim_limit and hip_roll_index_vs_stall are the worst-case hip-roll index (g x total mass x "
    "half the hip spacing, single support) compared with the XL430 figures, kept for continuity with the earlier "
    "waivers. Both hip-roll joints are XC430 now, so these two ratios describe no XL430 joint; torso yaw carries no "
    "gravity moment and the pitch and ankle-roll joints have other levers.",
    f"hip_roll_index_vs_xc430_stall uses the XC430 stall torque at 11.1 V ({act.XC430_STALL_TORQUE_11V1} N.m); a "
    "lower battery voltage lowers the stall torque.",
    f"hip_roll_index_vs_xc430_sim_limit_assumed is an assumption: the XL430 simulation limit "
    f"{XL430_SIM_ACCEL_TORQUE} N.m scaled by the stall ratio {act.XC430_STALL_TORQUE_11V1}/{XL430_STALL_TORQUE}.",
    XC430_CURVE_NOTE,
    f"XC430 accepts {act.XC430_INPUT_V[0]} to {act.XC430_INPUT_V[1]} V, XL430 is rated to {act.XL430_INPUT_V[1]} V.",
)
HIP_ROLL_INDEX_TARGET = 1.15       # walking requirement from the mass review, as a multiple of the simulated limit
MIN_OVERLAP_MM3 = 1.0
FAILED_TEST_MARK = " (overlap test failed)"
MIN_YAW_GAP_MM = 5.0               # between the lowest rotating new part and the fixed lower body under it
GUARD_FRONT_MOUNT = "hip_guard_front_mount"
# The one written exception to the 5 mm rule, accepted by the owner on 2026-11-16.
GUARD_FRONT_MOUNT_YAW_GAP_WAIVER_MM = 3.0


@dataclass(frozen=True)
class YawGapWaiver:
    """A fixed part allowed a smaller yaw gap than MIN_YAW_GAP_MM, and why."""
    gap_mm: float
    reason: str


YAW_GAP_WAIVERS: Mapping[str, YawGapWaiver] = MappingProxyType({
    GUARD_FRONT_MOUNT: YawGapWaiver(
        GUARD_FRONT_MOUNT_YAW_GAP_WAIVER_MM,
        "owner-accepted: the front mount top (z 297.75) runs 3.10 mm under the turning TorsoBase plate (measured) "
        "and 4.1 mm under battery_stop; a 5 mm gap leaves a jaw at most 0.6 mm thick on the PelvisTop nose, too "
        "thin for the two countersunk heads. Every other guard piece keeps MIN_YAW_GAP_MM"),
})


def yaw_gap_required(piece: str) -> float:
    """Yaw gap a turning part must keep to a fixed piece: MIN_YAW_GAP_MM unless the piece has a written waiver."""
    waiver = YAW_GAP_WAIVERS.get(piece)
    return waiver.gap_mm if waiver else MIN_YAW_GAP_MM


ARM_ANGLE_STEP = 5
ARM_ANGLES = tuple(range(-180 + ARM_ANGLE_STEP, 181, ARM_ANGLE_STEP))    # -180 is the same pose as +180
# side -> (the parts that swing, the servo they are mounted on and may touch)
ARM_SIDES: Mapping[str, tuple[tuple[str, ...], str]] = MappingProxyType({
    "left": (("arm_left", "shoulder_hub_left"), "shoulder_servo_left"),
    "right": (("arm_right", "shoulder_hub_right"), "shoulder_servo_right"),
})
SHELL_NEIGHBOURS = ("head_wheel", "neck_post", "top_deck")
TRAY_PART = "torso_base"           # PhoneBot's battery tray: the lowest part that turns with the torso
TORSO_YAW_LIMIT_DEG = 90           # the torso yaws this far to either side
GUARD_YAW_STEP_DEG = 15            # the gaps to the guard are vertical, so they barely change between steps
GUARD_YAW_STEPS_DEG = tuple(range(-TORSO_YAW_LIMIT_DEG, TORSO_YAW_LIMIT_DEG + 1, GUARD_YAW_STEP_DEG))
GUARD_YAW_SEARCH_MM = 20.0         # turning parts are measured up to this far above the guard top: a reported gap
#   under it is exact; a larger one means "at least this" (4x the 5 mm rule)


@dataclass(frozen=True)
class PointMass:
    """Item without geometry in the model (costume, wiring, fasteners)."""
    name: str
    mass_g: float
    center: tuple[float, float, float]
    turns_with_torso: bool
    note: str = "assumed"


def combined(name: str, masses: tuple[PointMass, ...], note: str) -> PointMass:
    """One point mass with the total mass and the mass centre of several (they must all turn alike)."""
    total = sum(item.mass_g for item in masses)
    if total <= 0 or len({item.turns_with_torso for item in masses}) != 1:
        raise ValueError(f"{name}: cannot combine {masses}")
    centre = tuple(sum(item.mass_g * item.center[i] for item in masses) / total for i in range(3))
    return PointMass(name, total, centre, masses[0].turns_with_torso, note)


# The screws the hip guard adds, each where it sits: the simulation pelvis link carries them one by one.
GUARD_SCREWS = tuple(PointMass(f"hip_guard_screw_{name}", mass, centre, False)
                     for name, mass, centre in hip_guard.screw_masses())
GUARD_SCREWS_ROW = "hip_guard_screws"
# Resettable fuses F2 (RXEF025), F4 and F5 (RUEF250) are leaded parts in the harness, lying flat on top of fuse
# holder F3 (inside p.PPTC_ENVELOPE) under the two stack ties: no solid in the model.
PPTC_SET_G = 3.0
PPTC_SET_CENTER = (-25.0, -35.0, 383.0)     # near the envelope's centre (-25.8, -34.9, 382.75), rounded
PELVIS_GUARD_LINK = "pelvis_hip_guard"
CAP_MASS_G = 35.0                  # yugeon complete: cloth area 0.0996 m2 in fleece, band and flap stiffening, elastic
ROBE_UPPER, ROBE_SKIRT = "robe_upper", "robe_skirt"
# Robe estimate cases from the cloth areas of concept/costume.py (g): the expected case is in EXTRAS.
ROBE_LOW: Mapping[str, float] = MappingProxyType({ROBE_UPPER: 26.1, ROBE_SKIRT: 16.9})
ROBE_HIGH: Mapping[str, float] = MappingProxyType({ROBE_UPPER: 79.3, ROBE_SKIRT: 106.3})
# Assumed masses of things that are not modelled as solids.
EXTRAS = (
    PointMass(ROBE_UPPER, 48.5, (0.0, -16.0, 354.3), True,
              "estimate (low 26.1 / high 79.3 g): satin vest bodice 0.0646 m2 + habotai lining, cotton jacket "
              "0.0788 m2, sleeves 2 x 0.0216 m2, belt, bow, snaps, seams"),
    PointMass(ROBE_SKIRT, 43.3, (0.0, -3.4, 170.9), True,
              "estimate (low 16.9 / high 106.3 g): pleated satin skirt on concept/costume.py SKIRT_RINGS, 0.163 m2 "
              "flat x 2 for pleats, 30 mm hem, seams; hangs from the belt and turns with the torso, the hip-guard hoop "
              "carries none of its weight"),
    PointMass("hat_yugeon", CAP_MASS_G, (0.0, p.HEAD_CENTER_Y, 650.0), True,
              "allowance, not measured; estimate 35 g (range 22-55 g)"),
    PointMass("wiring_and_connectors", 40.0, (0.0, 0.0, 350.0), True,
              "assumed; wire, crimps and sleeves only - fuse holders, terminals, indicator and the tray are "
              "parts with their own mass"),
    PointMass("new_fasteners_inserts", 25.0, (0.0, -5.0, 370.0), True),
    PointMass("pptc_set", PPTC_SET_G, PPTC_SET_CENTER, True,
              "assumed 3 x 1 g with the loose sleeve; RXEF025 x1 (F2), RUEF250 x2 (F4, F5), in the harness on top "
              "of the front stack"),
    PointMass("head_cover", p.HEAD_COVER_MASS_LIMIT, (0.0, p.HEAD_CENTER_Y, p.HEAD_COVER_CENTER_Z), True,
              "allowance, not measured; fabric head cover with foam liner over the head form"),
    combined(GUARD_SCREWS_ROW, GUARD_SCREWS, f"assumed; the {len(GUARD_SCREWS)} screws the hip guard adds, on "
             "the fixed pelvis"),
    # XC430 hip-roll and ankle-pitch servos: the mass they add over XL430, and the hip-roll M2.5 x 4 case screws,
    # at the cases.
    *(PointMass(item.name, item.mass_g, item.center, False, item.note) for item in act.MASS_ITEMS),
)
# Items one compute build adds without a solid: the Pi 5 header socket; the Jetson boost board's tape and the
# carrier's standoffs.
PI_HEADER_SOCKET = "pi5_header_socket"
PI_HEADER_SOCKET_G = 3.0           # assumed: 2.54 mm 2 x 20 female socket header, 8.5 mm body, with solder tails
PI_HEADER_SOCKET_CENTER = (20.0, -46.0, 376.5)   # on the Pi 5 header pins, in the plug zone behind the pin tips
BOOST_INSULATION = "boost_insulation_tape"
BOOST_TUB_GAP_MM = 0.3             # Jetson boost board's rear edge to the tub front face (kept as it is)
BOOST_INSULATION_THICKNESS_MM = 0.07   # polyimide film tape, 25 um film + silicone adhesive (about 0.065 mm)
BOOST_INSULATION_SIZE_MM = (45.0, 20.0)
BOOST_INSULATION_G = 0.1           # 45 x 20 x 0.065 mm at about 1.3 g/cm3 is 0.08 g, rounded up
BOOST_INSULATION_CENTER = (50.8, p.TUB_Y[0] - BOOST_INSULATION_THICKNESS_MM / 2, 354.3)
# Jetson carrier: four printed standoffs on its own holes, placed once a kit is measured (no solid yet).
JETSON_STANDOFFS = "jetson_carrier_standoffs"
JETSON_STANDOFF_COUNT = 4
JETSON_STANDOFF_G = 0.2            # assumed: PETG, 6 mm long, 6 mm across with a 2.2 mm pilot (0.15 cm3)
JETSON_STANDOFF_CENTER = (0.0, -75.0, 358.5)   # between the chest front wall (y -78.0) and the carrier (y -72.0)
BUILD_EXTRAS: Mapping[str, tuple[PointMass, ...]] = MappingProxyType({
    "compute_pi5": (PointMass(PI_HEADER_SOCKET, PI_HEADER_SOCKET_G, PI_HEADER_SOCKET_CENTER, True,
                              "2.54 mm 2 x 20 female socket header (bare, 51 x 5 mm pin field), wires soldered to "
                              "its tails: Pi pins 2, 4 (5 V), 6, 9 (GND) and 17-24 (IMU); mass assumed"),),
    "compute_jetson": (PointMass(BOOST_INSULATION, BOOST_INSULATION_G, BOOST_INSULATION_CENTER, True,
                                 f"polyimide film tape {BOOST_INSULATION_SIZE_MM[0]:.0f} x "
                                 f"{BOOST_INSULATION_SIZE_MM[1]:.0f} mm, {BOOST_INSULATION_THICKNESS_MM} mm, stuck "
                                 "on the tub front face where the boost board's rear edge faces it "
                                 f"({BOOST_TUB_GAP_MM} mm away); fit it before the cartridge goes on"),
                       PointMass(JETSON_STANDOFFS, JETSON_STANDOFF_COUNT * JETSON_STANDOFF_G, JETSON_STANDOFF_CENTER,
                                 True, f"{JETSON_STANDOFF_COUNT} printed standoffs on the carrier's own holes, "
                                 f"{JETSON_STANDOFF_G} g each assumed; placed on the chest front wall once a kit is "
                                 "measured (the hole positions are only in NVIDIA's reference design files)")),
})


def extras_for(parts: list[Part]) -> tuple[PointMass, ...]:
    """The assumed point masses of a build: EXTRAS plus what its compute board adds."""
    names = {part.name for part in parts}
    return EXTRAS + tuple(item for key, items in BUILD_EXTRAS.items() if key in names for item in items)


# What the same design weighs if the soft assumptions go wrong.
PESSIMISTIC: Mapping[str, float] = MappingProxyType(
    {"head_cover": 150.0, "wiring_and_connectors": 100.0, **ROBE_HIGH})


def mass_rows(parts: list[Part], overrides: Mapping[str, float] | None = None) -> list[dict]:
    """One row per mass item: name, mass, centre and whether it turns with the torso."""
    overrides = overrides or {}
    rows = [{"name": part.name, "kind": part.kind, "mass_g": round(overrides.get(part.name, part.mass_g), 1),
             "center": [round(c, 1) for c in part.center()], "turns_with_torso": turns_with_torso(part.name),
             "note": part.note} for part in parts]
    rows += [{"name": e.name, "kind": "extra", "mass_g": overrides.get(e.name, e.mass_g), "center": list(e.center),
              "turns_with_torso": e.turns_with_torso, "note": e.note} for e in extras_for(parts)]
    return rows


SEWN_EXTRAS = frozenset({ROBE_UPPER, ROBE_SKIRT, "hat_yugeon", "head_cover"})
PPTC_LINES = (("pptc_rxef025", 1, "Littelfuse RXEF025 leaded PPTC, control loop fuse F2"),
              ("pptc_ruef250", 2, "Littelfuse RUEF250 leaded PPTC, injection fuses F4 and F5"))
GUARD_FRONT_SCREW_COUNT = 2        # they replace the two M2.5 x 12 that phonebot_fasteners already counts


def _guard_screw_lines(extra: PointMass) -> list[act.LooseItem]:
    """The hip guard's screws by type: four tab screws, one lock screw, and the two front screws that replace
    existing ones (no added mass)."""
    tabs = [item for item in GUARD_SCREWS if item.name.startswith("hip_guard_screw_tab_")]
    lock = [item for item in GUARD_SCREWS if item.name == "hip_guard_screw_rear_lock"]
    return [act.LooseItem("hip_guard_tab_screws", act.LOOSE_PURCHASE, len(tabs), tabs[0].mass_g, extra.center,
                          f"{p.HIP_GUARD_TAB_SCREW}, from below through the hoop tabs into the mount pads"),
            act.LooseItem("hip_guard_lock_screw", act.LOOSE_PURCHASE, len(lock), lock[0].mass_g, lock[0].center,
                          f"{p.HIP_GUARD_LOCK_SCREW}, rear mount into the PelvisTop pilot"),
            act.LooseItem("hip_guard_front_screws", act.LOOSE_PURCHASE, GUARD_FRONT_SCREW_COUNT, 0.0, extra.center,
                          f"{p.HIP_GUARD_FRONT_SCREW}; they replace two screws whose mass phonebot_fasteners "
                          "counts")]


def _list_lines(extra: PointMass) -> list[act.LooseItem]:
    """Parts-list lines of one assumed point mass (its count, mass each and note)."""
    if extra.name == GUARD_SCREWS_ROW:
        return _guard_screw_lines(extra)
    if extra.name == "pptc_set":
        each = PPTC_SET_G / sum(count for _, count, _ in PPTC_LINES)
        return [act.LooseItem(name, act.LOOSE_PURCHASE, count, each, extra.center, f"{note}; {extra.note}")
                for name, count, note in PPTC_LINES]
    if extra.name == JETSON_STANDOFFS:
        return [act.LooseItem(extra.name, act.PRINTED_ALLOWANCE, JETSON_STANDOFF_COUNT, JETSON_STANDOFF_G,
                              extra.center, extra.note)]
    kind = act.SEWN_ALLOWANCE if extra.name in SEWN_EXTRAS else act.LOOSE_PURCHASE
    return [act.LooseItem(extra.name, kind, 1, extra.mass_g, extra.center, extra.note)]


def loose_items(parts: list[Part]) -> tuple[act.LooseItem, ...]:
    """Every parts-list line without a solid: the XC430 items, then each assumed point mass of the build."""
    own = {item.name for item in act.MASS_ITEMS}
    lines = [line for extra in extras_for(parts) if extra.name not in own for line in _list_lines(extra)]
    return (*act.MASS_ITEMS, *lines)


def _centre(rows: list[dict]) -> tuple[float, list[float]]:
    total = sum(r["mass_g"] for r in rows)
    return total, [sum(r["mass_g"] * r["center"][i] for r in rows) / total for i in range(3)]


def _tip_angles(com: list[float]) -> dict[str, float]:
    """Angles (deg) the robot can lean before its centre of mass passes the edge of the
    two-foot support: backward (heels), forward (toes) and sideways (outer foot edges)."""
    foot = p.MEASURED_FOOT
    reach = {"backward": foot.y[1] - com[1], "forward": com[1] - foot.y[0], "sideways": foot.x[1] - abs(com[0])}
    return {direction: round(math.degrees(math.atan(distance / com[2])), 1) for direction, distance in reach.items()}


def torso_yawed(rows: list[dict], angle_deg: float) -> list[dict]:
    """The same mass rows with everything that turns with the torso rotated about the
    yaw axis (the Z axis of the design frame) by the given angle."""
    cos, sin = math.cos(math.radians(angle_deg)), math.sin(math.radians(angle_deg))
    turned = []
    for row in rows:
        x, y, z = row["center"]
        centre = [cos * x - sin * y, sin * x + cos * y, z] if row["turns_with_torso"] else [x, y, z]
        turned.append({**row, "center": centre})
    return turned


def summarize(rows: list[dict]) -> dict:
    """Total mass, centre of mass and the quasi-static margins derived from them.

    The hip-roll index is a worst-case bound: the whole mass on a lever of half
    the hip spacing, as if one hip-roll servo held the robot in single support.
    The yaw overturn value is the horizontal acceleration at which the resultant
    of the upper body leaves the thrust-bearing roller circle.
    """
    total, com = _centre(rows)
    upper_total, upper_com = _centre([r for r in rows if r["turns_with_torso"]])
    mass_kg = total / 1000.0
    tips = _tip_angles(com)
    hip_roll_index = G * mass_kg * p.MEASURED_HIP_HALF_SPACING / 1000.0
    hip_roll_target_g = HIP_ROLL_INDEX_TARGET * XL430_SIM_ACCEL_TORQUE / (G * p.MEASURED_HIP_HALF_SPACING) * 1e6
    upper_offset = math.hypot(upper_com[0], upper_com[1])
    upper_height = upper_com[2] - p.MEASURED_YAW_BEARING_TOP_Z
    return {
        "total_g": round(total, 1),
        "com_mm": [round(c, 1) for c in com],
        "mass_above_yaw_joint_g": round(upper_total, 1),
        "upper_com_mm": [round(c, 1) for c in upper_com],
        "upper_com_offset_from_yaw_axis_mm": round(upper_offset, 1),
        "yaw_bearing_roller_radius_mm": p.MEASURED_YAW_BEARING_RADIUS,
        "yaw_overturn_accel_ms2": round(G * (p.MEASURED_YAW_BEARING_RADIUS - upper_offset) / upper_height, 2),
        "hip_roll_torque_index_nm": round(hip_roll_index, 3),
        "hip_roll_index_vs_sim_limit": round(hip_roll_index / XL430_SIM_ACCEL_TORQUE, 2),
        "hip_roll_index_vs_stall": round(hip_roll_index / XL430_STALL_TORQUE, 2),
        "hip_roll_index_vs_xc430_stall": round(hip_roll_index / act.XC430_STALL_TORQUE_11V1, 2),
        "xc430_sim_limit_assumed_nm": round(XC430_SIM_LIMIT_ASSUMED, 3),
        "hip_roll_index_vs_xc430_sim_limit_assumed": round(hip_roll_index / XC430_SIM_LIMIT_ASSUMED, 2),
        "hip_roll_index_target_vs_sim_limit": HIP_ROLL_INDEX_TARGET,
        "mass_over_hip_roll_target_g": round(total - hip_roll_target_g, 1),
        "ankle_cop_reach_mm": round(XL430_SIM_ACCEL_TORQUE / (mass_kg * G) * 1000.0, 1),
        "com_behind_ankle_pitch_axis_mm": round(com[1] - p.MEASURED_LEG_PITCH_AXIS_Y, 1),
        "tip_angle_backward_deg": tips["backward"],
        "tip_angle_forward_deg": tips["forward"],
        "tip_angle_sideways_both_feet_deg": tips["sideways"],
        "tip_angles_torso_yaw_plus90_deg": _tip_angles(_centre(torso_yawed(rows, TORSO_YAW_LIMIT_DEG))[1]),
        "tip_angles_torso_yaw_minus90_deg": _tip_angles(_centre(torso_yawed(rows, -TORSO_YAW_LIMIT_DEG))[1]),
    }


def robe_mass_range(parts: list[Part]) -> dict[str, dict[str, float]]:
    """Total mass, hip-roll index and distance to the target with the robe at its low and high estimates.

    Only the robe masses change; both pieces keep the centres of the expected case.
    """
    spread = {}
    for case, robe in (("low", ROBE_LOW), ("high", ROBE_HIGH)):
        summary = summarize(mass_rows(parts, robe))
        spread[case] = {"robe_g": round(sum(robe.values()), 1), "total_g": summary["total_g"],
                        "hip_roll_index_vs_sim_limit": summary["hip_roll_index_vs_sim_limit"],
                        "mass_over_hip_roll_target_g": summary["mass_over_hip_roll_target_g"]}
    return spread


def _inertia_about_centroid(shape: cq.Shape) -> np.ndarray:
    """Volume inertia tensor (mm^5) of a shape about its own centroid."""
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape.wrapped, props)
    matrix = props.MatrixOfInertia()
    return np.array([[matrix.Value(r, c) for c in (1, 2, 3)] for r in (1, 2, 3)])


def _parallel_axis(mass_g: float, offset: np.ndarray) -> np.ndarray:
    """Inertia (g*mm^2) of a point mass at `offset` from the reference point."""
    return mass_g * (np.dot(offset, offset) * np.eye(3) - np.outer(offset, offset))


def link_properties(parts: list[Part], names: tuple[str, ...] | None = None,
                    extras: tuple[PointMass, ...] = ()) -> dict:
    """Mass, centre and inertia tensor about the centre (kg, m, kg*m^2) of a set of
    parts treated as one rigid body. Each part's mass is spread over its solid;
    `extras` are point masses on the same body (no inertia of their own)."""
    chosen = [part for part in parts if (names is None or part.name in names) and part.shape.Volume() > 0]
    masses = [(part.mass_g, np.array(part.center())) for part in chosen]
    masses += [(extra.mass_g, np.array(extra.center)) for extra in extras]
    total = sum(mass for mass, _ in masses)
    if total <= 0:
        raise ValueError(f"link has no mass: {names}")
    centre = sum(mass * position for mass, position in masses) / total
    spread = sum((part.mass_g / part.shape.Volume() * _inertia_about_centroid(part.shape) for part in chosen),
                 np.zeros((3, 3)))
    inertia = spread + sum(_parallel_axis(mass, position - centre) for mass, position in masses)
    return {"mass_kg": round(total / 1000.0, 4), "com_m": [round(float(c) / 1000.0, 4) for c in centre],
            "inertia_kgm2": [[round(float(v) * 1e-9, 7) for v in row] for row in inertia]}


def sim_links(parts: list[Part]) -> dict:
    """Rigid bodies the simulation model needs from the new upper body.

    The torso link carries the same items as the summary's mass above the yaw
    joint: every part that turns with the torso except the arms, plus the
    assumed point masses (robe bodice and skirt, hat, wiring, fasteners); the skirt
    hangs from the belt, so it belongs to the turning torso too. The hip guard is
    fixed to the pelvis: its printed pieces and screws form one body to be added
    to the simulation's pelvis link (it does not turn with the torso).
    The leg links are PhoneBot's; which joint has which actuator, and the mass the
    XC430 hip-roll and ankle-pitch servos add to them, is in sim_actuators().
    """
    arm_names = {"arm_left": ("arm_left", "shoulder_hub_left"), "arm_right": ("arm_right", "shoulder_hub_right")}
    moving_arms = tuple(name for names in arm_names.values() for name in names)
    torso = tuple(part.name for part in parts if turns_with_torso(part.name) and part.name not in moving_arms)
    carried = tuple(extra for extra in extras_for(parts) if extra.turns_with_torso)
    links = {"torso_above_yaw": link_properties(parts, torso, carried)}
    links.update({name: link_properties(parts, names) for name, names in arm_names.items()})
    links["shoe_caps_per_foot"] = link_properties(parts, ("shoe_toe_left", "shoe_heel_left"))
    links[PELVIS_GUARD_LINK] = link_properties(parts, tuple(hip_guard.PIECES), GUARD_SCREWS)
    return links


def sim_actuators() -> dict:
    """Which joint uses which actuator, the torque limit the simulation uses, and the XC430 masses to add."""
    added = [{"name": item.name, "mass_kg": round(item.mass_g / 1000.0, 5),
              "com_m": [round(c / 1000.0, 4) for c in item.center]} for item in act.MASS_ITEMS]
    return {
        "joints": {act.XL430: list(act.XL430_JOINTS), act.XC430: list(act.XC430_JOINTS)},
        "sim_torque_limit_nm": {act.XL430: XL430_SIM_ACCEL_TORQUE, act.XC430: XL430_SIM_ACCEL_TORQUE},
        "xc430_sim_limit_assumed_nm": round(XC430_SIM_LIMIT_ASSUMED, 3),
        "add_to_the_link_carrying_each_xc430_case": added,
        "note": XC430_CURVE_NOTE,
    }


def _boxes_overlap(a: cq.BoundBox, b: cq.BoundBox) -> bool:
    return not (a.xmax <= b.xmin or b.xmax <= a.xmin or a.ymax <= b.ymin or b.ymax <= a.ymin
                or a.zmax <= b.zmin or b.zmax <= a.zmin)


class OverlapError(RuntimeError):
    """The boolean kernel could not evaluate the overlap of two shapes."""


def _overlap_volume(a: cq.Shape, b: cq.Shape) -> float:
    """Common volume of two shapes (mm^3).

    The kernel reports most failures by returning an unfinished or invalid
    result rather than by raising, and such a result has no volume. It is turned
    into an OverlapError here so that a failed test never reads as "no overlap".
    """
    arguments, tools = TopTools_ListOfShape(), TopTools_ListOfShape()
    arguments.Append(a.wrapped)
    tools.Append(b.wrapped)
    common = BRepAlgoAPI_Common()
    common.SetArguments(arguments)
    common.SetTools(tools)
    common.SetRunParallel(True)
    common.Build()
    if not common.IsDone() or common.Shape().IsNull():
        raise OverlapError("boolean common did not finish")
    result = cq.Shape.cast(common.Shape())
    if not result.isValid():
        raise OverlapError("boolean common returned an invalid shape")
    return result.Volume()


def interferences(parts: list[Part]) -> dict:
    """Volume overlaps of every new or purchased part with everything else.

    Each pair is tested once, against every solid of the other part, and the
    volumes are added up. The reference head shell is only tested against the
    parts next to it, so a bracket poking through the skin is reported too.
    Pairs the boolean kernel could not evaluate are listed separately instead
    of being hidden.
    """
    movers = [part for part in parts if part.kind in (m.PRINTED, m.PURCHASED)]
    solids = [(part, solid, solid.BoundingBox()) for part in parts for solid in part.shape.Solids()]
    found: dict[tuple[str, str], float] = {}
    failed: set[tuple[str, str]] = set()
    done: set[str] = set()                  # movers already tested against every other part
    for part in movers:
        outline = part.shape.BoundingBox()
        for other, solid, other_box in solids:
            if other.name == part.name or other.name in done or not _boxes_overlap(outline, other_box):
                continue
            if other.kind == m.REFERENCE and part.name not in SHELL_NEIGHBOURS:
                continue
            key = tuple(sorted((part.name, other.name)))
            try:
                found[key] = found.get(key, 0.0) + _overlap_volume(part.shape, solid)
            except OverlapError as error:   # report it, do not hide it
                LOG.warning("overlap test failed for %s vs %s: %s", part.name, other.name, error)
                failed.add(key)
        done.add(part.name)
    overlaps = [{"a": a, "b": b, "overlap_mm3": round(vol, 1)}
                for (a, b), vol in sorted(found.items()) if vol > MIN_OVERLAP_MM3]
    return {"overlaps": overlaps, "failed_pairs": [list(pair) for pair in sorted(failed)]}


def _sheltered_by_tray(part: Part, tray: cq.Shape | None) -> bool:
    """True for a new part that sits in the battery tray and stays above the tray's underside.

    Such a part lies inside the TorsoBase outline, starts below the tray's top and
    has its lowest point above the lowest TorsoBase material over its own
    footprint. Whatever it could meet while the torso yaws, the tray meets first.
    """
    if tray is None:
        return False
    own, outline = part.shape.BoundingBox(), tray.BoundingBox()
    inside = (outline.xmin <= own.xmin and own.xmax <= outline.xmax
              and outline.ymin <= own.ymin and own.ymax <= outline.ymax)
    if not inside or own.zmin >= outline.zmax:
        return False
    column = cq.Workplane("XY").box(own.xlen, own.ylen, outline.zlen + 2.0).translate(
        ((own.xmin + own.xmax) / 2, (own.ymin + own.ymax) / 2, (outline.zmin + outline.zmax) / 2)).val()
    below = tray.intersect(column)
    return below.Volume() > 0 and own.zmin >= below.BoundingBox().zmin


def _radial_range(outline: cq.BoundBox) -> tuple[float, float]:
    """Nearest and farthest distance of a bounding box from the yaw axis (the Z axis)."""
    near_x = 0.0 if outline.xmin <= 0.0 <= outline.xmax else min(abs(outline.xmin), abs(outline.xmax))
    near_y = 0.0 if outline.ymin <= 0.0 <= outline.ymax else min(abs(outline.ymin), abs(outline.ymax))
    far = max(math.hypot(x, y) for x in (outline.xmin, outline.xmax) for y in (outline.ymin, outline.ymax))
    return math.hypot(near_x, near_y), far


def _fixed_top_under(outline: cq.BoundBox, fixed: list[cq.BoundBox]) -> float:
    """Highest point of the fixed solids inside the ring a rotating part sweeps over.

    A fixed solid counts with its full height as soon as its bounding box reaches
    into the ring, which errs on the safe side. Without any fixed solid there (a
    part list that has no lower body) the measured pelvis rim is used.
    """
    near, far = _radial_range(outline)
    reaches = [(_radial_range(other), other.zmax) for other in fixed]
    tops = [top for (other_near, other_far), top in reaches if other_near <= far and near <= other_far]
    return max(tops, default=p.MEASURED_FIXED_TOP_Z)


def yaw_clearance(parts: list[Part]) -> dict:
    """Height gap between everything that turns with the torso and the fixed lower body.

    The torso yaws +-90 deg about the vertical axis. A rotating part can only meet
    fixed material inside the ring it sweeps over, so each new part is compared
    with the highest fixed solid in its own ring, measured on the model (the
    yaw-horn screw heads at radius 10 and the bearing race stand higher than the
    pelvis rim, but only a part that reaches in that far passes over them). The
    part with the smallest gap is reported. PhoneBot's own rotating parts already
    clear the pelvis, and so does a new part that the battery tray shelters from
    below (it is listed, not measured).
    """
    tray = next((part.shape for part in parts if part.name == TRAY_PART), None)
    fixed = [solid.BoundingBox() for part in parts if not turns_with_torso(part.name)
             for solid in part.shape.Solids()]
    moving = [part for part in parts if part.kind in (m.PRINTED, m.PURCHASED) and turns_with_torso(part.name)]
    sheltered = [part.name for part in moving if _sheltered_by_tray(part, tray)]
    gaps = []
    for part in moving:
        if part.name in sheltered:
            continue
        outline = part.shape.BoundingBox()
        top = _fixed_top_under(outline, fixed)
        gaps.append((outline.zmin - top, part.name, outline.zmin, top))
    gap, name, lowest_z, top = min(gaps)
    return {"lowest_rotating_part": name, "lowest_rotating_z": round(lowest_z, 1),
            "highest_fixed_z": round(top, 1), "gap_mm": round(gap, 1),
            "sheltered_by_torso_base": sorted(sheltered)}


def _swept_cylinder(shape: cq.Shape) -> cq.Shape:
    """Solid cylinder about the yaw axis that holds a shape at every torso yaw."""
    outline = shape.BoundingBox()
    _, far = _radial_range(outline)
    return cq.Solid.makeCylinder(far, outline.zlen, cq.Vector(0, 0, outline.zmin))


def _nearest_over_yaw(piece: cq.Shape, turning: list[tuple[str, cq.Shape]]) -> tuple[float, str, int]:
    """Smallest exact distance from a fixed piece to the turning shapes at any torso yaw (gap, part, yaw deg).

    The piece is turned the other way instead of turning every part: the distance is the same. A part whose
    swept cylinder is already farther from the piece than the best gap found cannot be nearer, so it is skipped
    (PhoneBot's TorsoBase takes seconds per distance to a half hoop it never comes near)."""
    origin, up = cq.Vector(0, 0, 0), cq.Vector(0, 0, 1)
    bounds = sorted((piece.distance(_swept_cylinder(shape)), name, shape) for name, shape in turning)
    best = (math.inf, "", 0)
    for bound, name, shape in bounds:
        if bound >= best[0]:
            break
        gaps = [(piece.rotate(origin, up, -yaw).distance(shape), name, yaw) for yaw in GUARD_YAW_STEPS_DEG]
        best = min(best, *gaps)
    return best


def _below(shape: cq.Shape, top_z: float) -> cq.Shape:
    """The part of a shape under a height. Material above it is at least (top_z - guard top) from the guard, so a
    gap under GUARD_YAW_SEARCH_MM measured on the cut shape is the exact gap. PhoneBot's TorsoBase takes seconds
    per distance whole, a fraction of that cut."""
    outline = shape.BoundingBox()
    if outline.zmax <= top_z:
        return shape
    slab = cq.Solid.makeBox(outline.xlen + 2.0, outline.ylen + 2.0, top_z - outline.zmin + 1.0,
                            cq.Vector(outline.xmin - 1.0, outline.ymin - 1.0, outline.zmin - 1.0))
    cut = shape.intersect(slab)
    if not cut.isValid() or cut.Volume() <= 0.0 or cut.Volume() > shape.Volume():   # kernel slip: keep it whole
        LOG.warning("guard yaw check: could not cut the shape at z %.1f, measuring it whole", top_z)
        return shape
    return cut


def guard_yaw_clearance(parts: list[Part]) -> list[dict]:
    """Exact gap from each fixed hip guard piece to everything that turns with the torso, over the yaw range.

    yaw_clearance() compares heights against the highest fixed solid in a ring, and the guard tops stay under the
    pelvis rim, so it cannot see them. Here every turning part that starts low enough to come near the guard is
    measured, PhoneBot's TorsoBase and the tray-sheltered parts included.
    """
    guard = [part for part in parts if part.name in hip_guard.PIECES]
    if not guard:
        return []
    reach = max(part.shape.BoundingBox().zmax for part in guard) + GUARD_YAW_SEARCH_MM
    turning = [(part.name, _below(part.shape, reach)) for part in parts
               if turns_with_torso(part.name) and part.kind != m.REFERENCE and part.shape.BoundingBox().zmin < reach]
    rows = []
    for piece in guard:
        gap, name, yaw = _nearest_over_yaw(piece.shape, turning)
        rows.append({"guard_piece": piece.name, "nearest_part": name, "gap_mm": round(gap, 2), "yaw_deg": yaw,
                     "required_mm": yaw_gap_required(piece.name)})
    return rows


Obstacle = tuple[str, cq.Shape, cq.BoundBox]


def _hits(shape: cq.Shape, others: list[Obstacle]) -> set[str]:
    """Names of the obstacles a shape overlaps. An obstacle whose test the kernel
    could not evaluate is returned with FAILED_TEST_MARK, never silently passed."""
    outline = shape.BoundingBox()
    hits: set[str] = set()
    for name, solid, solid_box in others:
        if name in hits or not _boxes_overlap(outline, solid_box):
            continue
        try:
            if _overlap_volume(shape, solid) > MIN_OVERLAP_MM3:
                hits.add(name)
        except OverlapError as error:
            LOG.warning("arm sweep: overlap test failed against %s: %s", name, error)
            hits.add(name + FAILED_TEST_MARK)
    return hits


def arm_sweep(parts: list[Part], side: str = "left") -> dict[str, list[str]]:
    """Swing one arm about the shoulder axis against everything else, shell included.

    Returns {angle_deg: [parts hit]}; 0 is the hanging pose, positive swings the hand backward.
    """
    if side not in ARM_SIDES:
        raise ValueError(f"unknown arm side: {side}")
    arm_parts, own_servo = ARM_SIDES[side]
    moving = [part for part in parts if part.name in arm_parts]
    others = [(part.name, solid, solid.BoundingBox()) for part in parts
              if part.name not in (*arm_parts, own_servo) for solid in part.shape.Solids()]
    start = cq.Vector(0, p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z)
    end = cq.Vector(1, p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z)
    report: dict[str, list[str]] = {}
    for angle in ARM_ANGLES:
        hits = set().union(*(_hits(part.shape.rotate(start, end, angle), others) for part in moving))
        if hits:
            report[str(angle)] = sorted(hits)
    return report


def failures(report: Mapping) -> list[str]:
    """What a finished report says is wrong, one line each; empty when every check passed.

    An arm contact only counts inside the swing range, from ARM_SWING_LIMIT_FORWARD_DEG
    forward (negative angles) to ARM_SWING_LIMIT_DEG backward: beyond it the raised arm is
    expected to reach the dressed head.
    """
    found = [f"overlap {row['a']} / {row['b']}: {row['overlap_mm3']} mm3"
             for row in report["interferences"]["overlaps"]]
    found += [f"overlap test failed: {a} / {b}" for a, b in report["interferences"]["failed_pairs"]]
    gap = report["yaw_clearance"]["gap_mm"]
    if gap < MIN_YAW_GAP_MM:
        found.append(f"yaw clearance {gap} mm is under {MIN_YAW_GAP_MM} mm")
    found += [f"yaw gap {row['nearest_part']} to {row['guard_piece']} {row['gap_mm']} mm (torso yaw {row['yaw_deg']} "
              f"deg) is under {row['required_mm']} mm" for row in report.get("guard_yaw_clearance", [])
              if row["gap_mm"] < row["required_mm"]]
    for side, hits in report["arm_sweep_collisions"].items():
        found += [f"{side} arm at {angle} deg meets {', '.join(names)}" for angle, names in hits.items()
                  if within_arm_swing(int(angle))]
    if "f1_budget" in report:
        found += power.budget_failures(report["f1_budget"])
    return found


def within_arm_swing(angle_deg: float) -> bool:
    """True for a sweep angle inside the dressed robot's arm range (negative: hand forward)."""
    return -p.ARM_SWING_LIMIT_FORWARD_DEG <= angle_deg <= p.ARM_SWING_LIMIT_DEG


def run(compute: str) -> dict:
    parts = all_parts(compute)
    rows = mass_rows(parts)
    report = {
        "compute": compute,
        "summary": summarize(rows),
        "summary_if_assumptions_slip": summarize(mass_rows(parts, PESSIMISTIC)),
        "robe_mass_range": robe_mass_range(parts),
        "interferences": interferences(parts),
        "yaw_clearance": yaw_clearance(parts),
        "guard_yaw_clearance": guard_yaw_clearance(parts),
        "f1_budget": power.f1_budget(compute),
        "arm_sweep_collisions": {side: arm_sweep(parts, side) for side in ARM_SIDES},
        "sim_links": sim_links(parts),
        "sim_actuators": sim_actuators(),
        "notes": list(REPORT_NOTES),
        "mass_rows": rows,
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, indent=1, ensure_ascii=False)
    (REPORT_DIR / f"checks_{compute}.json").write_text(text, encoding="utf-8")
    return report


def main(arguments: list[str]) -> int:
    """Run the checks for one compute board, log the summary, return the exit status."""
    result = run(arguments[0] if arguments else "pi5")
    for key, value in result["summary"].items():
        LOG.info("%-38s %s", key, value)
    slipped = result["summary_if_assumptions_slip"]
    LOG.info("if assumptions slip: %s g, hip roll index x%s",
             slipped["total_g"], slipped["hip_roll_index_vs_sim_limit"])
    for case, values in result.get("robe_mass_range", {}).items():
        LOG.info("robe %s %s g: %s g, hip roll index x%s, %s g over target", case, values["robe_g"],
                 values["total_g"], values["hip_roll_index_vs_sim_limit"], values["mass_over_hip_roll_target_g"])
    LOG.info("overlaps: %s", result["interferences"]["overlaps"] or "none")
    LOG.info("failed pairs: %s", result["interferences"]["failed_pairs"] or "none")
    LOG.info("yaw_clearance: %s", result["yaw_clearance"])
    LOG.info("guard_yaw_clearance: %s", result.get("guard_yaw_clearance", "not measured"))
    LOG.info("arm_sweep_collisions: %s", result["arm_sweep_collisions"])
    failed = failures(result)
    for line in failed:
        LOG.error("FAILED: %s", line)
    return 1 if failed else 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    sys.exit(main(sys.argv[1:]))
