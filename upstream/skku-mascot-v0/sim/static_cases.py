"""The static cases A to E of the torque question, for the nominal mass model and the heavy costume.

  A  both feet, pelvis level, torso upright, CoM over the mid-foot: knee bend 0 to 90 deg (plus the CAD stand)
  B  one foot (left, right), pelvis level, CoM over the supporting sole centre by hip and ankle roll, the same crouch
     sweep; then, straight legs, the pelvis rolled toward the supporting leg 0 to 15 deg
  C  one foot, straight legs, pelvis level, torso yawed -90, 0, +90 deg (legs of the unturned pose, CoP follows)
  D  the centre of pressure away from the sole centre:
       crouch sweeps (knee 0 to 90 deg) with the CoP on the toe edge and on the heel edge (both feet, each foot)
       one foot, straight legs: the CoP moved from the sole centre toward the toe, the heel, outward and inward in
       REACH_STEP_MM steps up to the edge (for the CoP reach: how near an edge each joint still holds the pose)
       both feet, knee 0: both CoPs on the inner edges and on the outer edges (on two flat feet the lateral split is
       statically indeterminate; the roll torques follow from the chosen split)
  E  every case above also at 1.3 x gravity (the walking upper bound of the design review)
  H  reference only, not in the verdicts: one foot with the swing leg plumb in roll (the definition of the earlier
     hand numbers; the swing sole then overlaps the stance foot, so the pose cannot be built), torso yaw -90, 0, +90
Heavy costume (docs/design.md section 11, cad/checks.py PESSIMISTIC): head cover 150 g, robe 79.3 + 106.3 g, wiring
100 g; the difference to the nominal rows is added as point masses at the mass model's points of those rows, on the
body that carries the row (the torso).
"""
from __future__ import annotations

import logging
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

import mujoco

from cad import checks
from sim import joints as jt, links, mjcf, poses, statics

LOG = logging.getLogger(__name__)

NOMINAL, HEAVY = "nominal", "heavy"
VARIANTS = (NOMINAL, HEAVY)
WALKING_LOAD = 1.3
LOADS = (1.0, WALKING_LOAD)
KNEE_STEP_DEG = 5.0
KNEE_MAX_DEG = 90.0
KNEES_DEG = tuple(float(i * KNEE_STEP_DEG) for i in range(int(KNEE_MAX_DEG / KNEE_STEP_DEG) + 1))
TILT_STEP_DEG = 2.5
TILT_MAX_DEG = 15.0
TILTS_DEG = tuple(float(i * TILT_STEP_DEG) for i in range(int(TILT_MAX_DEG / TILT_STEP_DEG) + 1))
YAWS_DEG = (-90.0, 0.0, 90.0)
EDGES_M: Mapping[str, float] = MappingProxyType({"toe": poses.TOE_Y_M, "heel": poses.HEEL_Y_M})
SIDE_WORD: Mapping[str, str] = MappingProxyType({"l": "left foot", "r": "right foot"})
BOTH = "both feet"
M_PER_MM = 1e-3
MM_PER_M = 1000.0
G_PER_KG = 1000.0
REACH_STEP_MM = 5.0
FOOT_HALF_LENGTH_MM = (poses.FOOT.y[1] - poses.FOOT.y[0]) / 2.0
FOOT_HALF_WIDTH_MM = (poses.FOOT.x[1] - poses.FOOT.x[0]) / 2.0
# direction of a CoP sweep: (axis, sign of the offset in y, or outward sign in x, edge distance mm, joints it loads)
REACH_DIRECTIONS: Mapping[str, tuple[str, float, float, tuple[str, ...]]] = MappingProxyType({
    "toward toe": ("y", -1.0, FOOT_HALF_LENGTH_MM, ("ankle_pitch", "knee", "hip_pitch")),
    "toward heel": ("y", 1.0, FOOT_HALF_LENGTH_MM, ("ankle_pitch", "knee", "hip_pitch")),
    "outward": ("x", 1.0, FOOT_HALF_WIDTH_MM, ("ankle_roll", "hip_roll")),
    "inward": ("x", -1.0, FOOT_HALF_WIDTH_MM, ("ankle_roll", "hip_roll")),
})
STANCE_WORDS = (BOTH, *SIDE_WORD.values())
MID_CROUCH_SERIES = (f"A {BOTH}", f"B {SIDE_WORD['l']}", f"B {SIDE_WORD['r']}")
CROSSING_SERIES = (*MID_CROUCH_SERIES, *(f"D {word} {edge}" for word in STANCE_WORDS for edge in EDGES_M))

PoseBuilder = Callable[[mujoco.MjModel], poses.Pose]


@dataclass(frozen=True)
class CaseSpec:
    """One static posture: how to build its pose and where its feet push."""
    group: str
    series: str
    stance: tuple[str, ...]
    knee_deg: float
    tilt_deg: float
    torso_yaw_deg: float
    cop_at: str
    build: PoseBuilder
    cop_y_m: float | None = None        # both feet: the y of both centres of pressure (None: under the CoM)
    cop_outward_m: float = 0.0          # both feet: both centres of pressure moved outward from the centre lines
    cop_offset_mm: float | None = None  # CoP sweeps: distance of the CoP target from the sole centre
    reference_only: bool = False


@dataclass(frozen=True)
class StaticCase:
    """Result of one static posture at one mass variant and load factor (lean_deg: roll lean of the legs, one foot)."""
    name: str
    group: str
    series: str
    variant: str
    load: float
    stance: tuple[str, ...]
    knee_deg: float
    tilt_deg: float
    torso_yaw_deg: float
    cop_at: str
    com_m: tuple[float, float, float]
    torques: Mapping[str, float]
    forces_n: Mapping[str, float]
    cops_m: Mapping[str, tuple[float, float]]
    cop_inside: Mapping[str, bool]
    residual: float
    swing_clearance_m: float | None
    cop_offset_mm: float | None = None
    reference_only: bool = False
    lean_deg: float | None = None
    swing_mode: str | None = None


def costume_variants(config: str) -> Mapping[str, mjcf.MassVariant]:
    """The heavy-costume additions as mass variants at the mass model's points of the rows they enlarge."""
    rows = {row["name"]: row for row in links.load_report(config)["mass_rows"]}
    assignment = links.row_assignment(config)
    variants = {}
    for name, heavy_g in checks.PESSIMISTIC.items():
        if name not in rows:
            raise KeyError(f"{config}: no mass row {name} for the heavy costume")
        extra_g = heavy_g - rows[name]["mass_g"]
        position = tuple(value * M_PER_MM for value in rows[name]["center"])
        variants[name] = mjcf.MassVariant(assignment[name], extra_g / G_PER_KG, position)
    return MappingProxyType(variants)


def _rad(degrees: float) -> float:
    return math.radians(degrees)


def _crouch_specs(knees: Sequence[float]) -> list[CaseSpec]:
    specs = [CaseSpec("A", f"A {BOTH}", ("l", "r"), k, 0.0, 0.0, "mid",
                      lambda m, k=k: poses.double_support(m, _rad(k)), poses.FOOT_CENTRE_Y_M) for k in knees]
    for side, word in SIDE_WORD.items():
        specs += [CaseSpec("B", f"B {word}", (side,), k, 0.0, 0.0, "CoM",
                           lambda m, k=k, s=side: poses.single_support(m, s, _rad(k))) for k in knees]
    return specs


def _one_foot_specs(tilts: Sequence[float]) -> list[CaseSpec]:
    specs = []
    for side, word in SIDE_WORD.items():
        specs += [CaseSpec("B", f"B {word} tilt", (side,), 0.0, t, 0.0, "CoM",
                           lambda m, t=t, s=side: poses.single_support(m, s, 0.0, tilt_rad=_rad(t))) for t in tilts]
        specs += [CaseSpec("C", f"C {word} torso yaw", (side,), 0.0, 0.0, y, "CoM",
                           lambda m, y=y, s=side: poses.single_support(m, s, 0.0, torso_yaw_rad=_rad(y)))
                  for y in YAWS_DEG]
        specs += [CaseSpec("H", f"H {word} swing plumb", (side,), 0.0, 0.0, y, "CoM",
                           lambda m, y=y, s=side: poses.single_support(m, s, 0.0, torso_yaw_rad=_rad(y),
                                                                       swing_plumb=True), reference_only=True)
                  for y in YAWS_DEG]
    return specs


def _edge_specs(knees: Sequence[float]) -> list[CaseSpec]:
    """The CAD stand and the crouch sweeps with the CoP on the toe and on the heel edge."""
    specs = [CaseSpec("A", "A CAD stand", ("l", "r"), 0.0, 0.0, 0.0, "CoM", poses.cad_stand)]
    for edge, y in EDGES_M.items():
        specs += [CaseSpec("D", f"D {BOTH} {edge}", ("l", "r"), k, 0.0, 0.0, edge,
                           lambda m, k=k, y=y: poses.double_support(m, _rad(k), target_y_m=y), y) for k in knees]
        specs += [CaseSpec("D", f"D {word} {edge}", (side,), k, 0.0, 0.0, edge,
                           lambda m, k=k, y=y, s=side: poses.single_support(m, s, _rad(k), target_y_m=y))
                  for side, word in SIDE_WORD.items() for k in knees]
    return specs


def sweep_offsets_mm(edge_mm: float, step_mm: float = REACH_STEP_MM) -> tuple[float, ...]:
    """0, step, 2 step, ... and the edge itself."""
    count = math.ceil(edge_mm / step_mm - 1e-9)
    return (*(i * step_mm for i in range(count)), edge_mm)


def _cop_target(side: str, direction: str, offset_mm: float) -> tuple[float, float]:
    axis, sign, _, _ = REACH_DIRECTIONS[direction]
    if axis == "y":
        return poses.foot_centre_x(side), poses.FOOT_CENTRE_Y_M + sign * offset_mm * M_PER_MM
    return poses.foot_centre_x(side) + jt.SIDE_SIGN[side] * sign * offset_mm * M_PER_MM, poses.FOOT_CENTRE_Y_M


def _sweep_spec(side: str, direction: str, offset: float) -> CaseSpec:
    x, y = _cop_target(side, direction, offset)
    return CaseSpec("D", f"D {SIDE_WORD[side]} {direction}", (side,), 0.0, 0.0, 0.0, f"{direction} {offset:g} mm",
                    lambda m: poses.single_support(m, side, 0.0, target_x_m=x, target_y_m=y), cop_offset_mm=offset)


def _reach_specs() -> list[CaseSpec]:
    """One foot, straight legs: the CoP moved from the sole centre to each edge; both feet: lateral CoP split."""
    specs = [_sweep_spec(side, direction, offset) for side in SIDE_WORD
             for direction, (_, _, edge_mm, _) in REACH_DIRECTIONS.items() for offset in sweep_offsets_mm(edge_mm)]
    for offset in (-FOOT_HALF_WIDTH_MM, FOOT_HALF_WIDTH_MM):
        word = "outer" if offset > 0.0 else "inner"
        specs.append(CaseSpec("D", f"D {BOTH} lateral", ("l", "r"), 0.0, 0.0, 0.0, f"{word} edges",
                              lambda m: poses.double_support(m, 0.0), poses.FOOT_CENTRE_Y_M,
                              offset * M_PER_MM, offset))
    return specs


def case_specs(knees_deg: Sequence[float] = KNEES_DEG, tilts_deg: Sequence[float] = TILTS_DEG) -> list[CaseSpec]:
    """Every static posture of groups A to D and H (E is the load factor applied to each)."""
    return [*_crouch_specs(knees_deg), *_one_foot_specs(tilts_deg), *_edge_specs(knees_deg), *_reach_specs()]


def _supports(spec: CaseSpec, pose: poses.Pose) -> tuple[statics.Support, ...]:
    if len(spec.stance) == 1:
        return (statics.Support(spec.stance[0]),)
    return statics.feet_at(pose.com_m[1] if spec.cop_y_m is None else spec.cop_y_m, spec.cop_outward_m)


def _case_name(spec: CaseSpec, variant: str) -> str:
    return (f"{spec.series} knee {spec.knee_deg:g} tilt {spec.tilt_deg:g} yaw {spec.torso_yaw_deg:g} "
            f"cop {spec.cop_at} [{variant}]")


def _lean_deg(spec: CaseSpec, pose: poses.Pose) -> float | None:
    if len(spec.stance) != 1:
        return None
    return math.degrees(abs(pose.angles[f"{spec.stance[0]}_ankle_roll"]))


def _cases_of(spec: CaseSpec, pose: poses.Pose, model: mujoco.MjModel, variant: str,
              loads: Iterable[float]) -> list[StaticCase]:
    cases = []
    for load in loads:
        result = statics.static_torques(model, pose.qpos, _supports(spec, pose), load)
        cases.append(StaticCase(_case_name(spec, variant), spec.group, spec.series, variant, load, spec.stance,
                                spec.knee_deg, spec.tilt_deg, spec.torso_yaw_deg, spec.cop_at, pose.com_m,
                                result.torques, result.forces_n, result.cops_m, result.cop_inside, result.residual,
                                pose.swing_clearance_m, spec.cop_offset_mm, spec.reference_only,
                                _lean_deg(spec, pose), pose.swing_mode))
    return cases


def variant_model(config: str, variant: str) -> mujoco.MjModel:
    """The free-base model of one mass variant."""
    if variant not in VARIANTS:
        raise ValueError(f"unknown mass variant {variant!r}: use one of {VARIANTS}")
    extra = costume_variants(config) if variant == HEAVY else MappingProxyType({})
    return mjcf.build_model(mjcf.ModelOptions(config, mass_variants=extra))


@dataclass(frozen=True)
class StaticRun:
    """All static cases, and the postures that could not be built (name and reason)."""
    cases: tuple[StaticCase, ...]
    unreachable: tuple[tuple[str, str], ...]


def run_static_cases(config: str, knees_deg: Sequence[float] = KNEES_DEG, tilts_deg: Sequence[float] = TILTS_DEG,
                     variants: Sequence[str] = VARIANTS, loads: Sequence[float] = LOADS) -> StaticRun:
    """Every static case for every mass variant and load factor; unreachable postures are listed, not dropped."""
    for variant in variants:
        if variant not in VARIANTS:
            raise ValueError(f"unknown mass variant {variant!r}: use one of {VARIANTS}")
    cases: list[StaticCase] = []
    unreachable: list[tuple[str, str]] = []
    for variant in variants:
        model = variant_model(config, variant)
        for spec in case_specs(knees_deg, tilts_deg):
            try:
                pose = spec.build(model)
            except poses.PoseUnreachable as error:
                LOG.warning("%s: %s", _case_name(spec, variant), error)
                unreachable.append((_case_name(spec, variant), f"{error} [constraint: {error.constraint}]"))
                continue
            cases += _cases_of(spec, pose, model, variant, loads)
        LOG.info("%s %s: %d static cases so far", config, variant, len(cases))
    return StaticRun(tuple(cases), tuple(unreachable))


def first_crossing(xs: Sequence[float], ys: Sequence[float], limit: float) -> float | None:
    """First x at which y reaches the limit, by linear interpolation between samples (None if it never does)."""
    if ys[0] >= limit:
        return float(xs[0])
    for (x0, y0), (x1, y1) in zip(zip(xs, ys), zip(xs[1:], ys[1:])):
        if y0 < limit <= y1:
            return float(x0 + (x1 - x0) * (limit - y0) / (y1 - y0))
    return None


def _sweeps(cases: Sequence[StaticCase], series_names: Iterable[str],
            key: Callable[[StaticCase], float]) -> list[tuple[str, str, float, list[StaticCase]]]:
    """(series, variant, load, cases sorted by key) of every sweep among the given series."""
    wanted = set(series_names)
    keys = sorted({(case.series, case.variant, case.load) for case in cases if case.series in wanted})
    return [(series, variant, load, sorted((case for case in cases
                                            if (case.series, case.variant, case.load) == (series, variant, load)),
                                           key=key)) for series, variant, load in keys]


def crossings(cases: Sequence[StaticCase], limit: float) -> list[dict]:
    """Per crouch sweep, variant, load and joint: the knee bend (and half of it) at which |torque| reaches the limit."""
    rows = []
    for series, variant, load, sweep in _sweeps(cases, CROSSING_SERIES, lambda case: case.knee_deg):
        knees = [case.knee_deg for case in sweep]
        for joint in sweep[0].torques:
            sizes = [abs(case.torques[joint]) for case in sweep]
            knee = first_crossing(knees, sizes, limit)
            rows.append({"series": series, "variant": variant, "load": load, "joint": joint, "knee_deg": knee,
                         "half_angle_deg": None if knee is None else knee / 2.0, "max_abs_torque_nm": max(sizes),
                         "swept_to_knee_deg": knees[-1]})
    return rows


def _reach_row(series: str, variant: str, load: float, joint: str, sweep: Sequence[StaticCase], edge_mm: float,
               limit: float, stall: float) -> dict:
    offsets = [case.cop_offset_mm for case in sweep]
    sizes = [abs(case.torques[joint]) for case in sweep]
    row = {"series": series, "variant": variant, "load": load, "joint": joint, "edge_distance_mm": edge_mm,
           "torque_at_centre_nm": sizes[0], "torque_at_edge_nm": sizes[-1], "stall_nm": stall}
    for label, level in (("limit", limit), ("stall", stall)):
        offset = first_crossing(offsets, sizes, level)
        row[f"offset_mm_at_{label}"] = offset
        row[f"margin_mm_at_{label}"] = None if offset is None else edge_mm - offset
    return row


def cop_reach(cases: Sequence[StaticCase], limit: float, stall_of: Callable[[str], float]) -> list[dict]:
    """Per one-foot CoP sweep and loaded joint: how far from the sole centre (and how near the edge) the CoP can go
    before |torque| reaches the limit and the stall torque (None: not reached at the edge)."""
    rows = []
    names = {f"D {word} {direction}": (side, direction) for side, word in SIDE_WORD.items()
             for direction in REACH_DIRECTIONS}
    for series, variant, load, sweep in _sweeps(cases, names, lambda case: case.cop_offset_mm):
        side, direction = names[series]
        _, _, edge_mm, groups = REACH_DIRECTIONS[direction]
        for group in groups:
            joint = f"{side}_{group}"
            rows.append(_reach_row(series, variant, load, joint, sweep, edge_mm, limit, stall_of(joint)))
    return rows
