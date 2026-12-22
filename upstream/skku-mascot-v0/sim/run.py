"""Command line: the joint-torque study of one configuration.

    python -m sim.run pi5|jetson [--out-dir DIR] [--quick]

Writes sim_torque_<config>.json and sim_torque_<config>.md (default folder out/report/). --quick runs a reduced set
(three knee angles, two tilts, one fast squat and one fast step cycle) for the tests.
"""
from __future__ import annotations

import argparse
import dataclasses
import logging
import sys
import time
from collections.abc import Sequence
from pathlib import Path

import mujoco

from cad import assembly
from sim import joints as jt, links, motions, poses, report, static_cases as sc

LOG = logging.getLogger(__name__)

STUDY_KP = 8.0                         # N m/rad, twice the paper's gain: a study value, not a hardware figure
SERVOS = ((report.PAPER, jt.SERVO), (report.STUDY, dataclasses.replace(jt.SERVO, kp=STUDY_KP)))
QUICK_KNEES_DEG = (0.0, 45.0, 90.0)
QUICK_TILTS_DEG = (0.0, 15.0)
QUICK_CYCLES = 1
DESIGN_INDEX_KEY = "hip_roll_torque_index_nm"      # checks_<config>.json summary
METHOD = (
    "Statics: generalized-force balance on the free-base MuJoCo model at zero velocity (sim/statics.py): gravity "
    "(qfrc_bias) = actuator torques + sum of J^T f over the supports, with vertical support forces at the centres of "
    "pressure; the six free-base rows give the support forces, the joint rows the torques. Proved on a point mass "
    "on one hinged link (m g L cos angle) and on the robot against the gravity moment of the bodies beyond each joint "
    "(tests/test_sim_statics.py); an independent hand-statics script of a reviewer agrees to 1e-4 N m.",
    "One foot: the CoP is the ground projection of the CoM (static). Two feet: CoPs on the sole centre lines "
    "(x +-52.5 mm) at the mid-foot (y -34.6 mm), the toe edge (y -89.6 mm) or the heel edge (y 20.4 mm). On two flat "
    "feet the split is statically indeterminate: hip roll and ankle roll follow from the chosen lateral CoP (centre "
    "line about 0 N m; inner and outer edges in the D both feet lateral cases; a lateral friction push between the "
    "feet, not modelled, raises them further), the pitch torques barely change.",
    "Poses (sim/poses.py): pelvis level unless tilted, feet flat, ankle pitch = -(hip pitch + knee); the hip pitch "
    "(both feet) or the hip pitch and the parallel lean of both legs by hip and ankle roll (one foot) put the CoM "
    "over the target; the swing sole is lifted 15 mm by extra flexion of the swing leg, knee and hip first, the hip "
    "alone (bent leg swung forward) when the swing knee has no range left in deep crouches.",
    "C (torso yaw): legs of the unturned one-foot pose, CoP follows the turned torso (still on the sole).",
    "D (CoP off the sole centre): crouch sweeps with the CoM over the toe or the heel edge; one-foot straight-leg "
    "sweeps of the CoP toward the toe, the heel, outward and inward in 5 mm steps (the CoP reach table); both feet "
    "with the CoPs on the inner or outer edges. A CoP on an edge is the tipping point itself (no balance margin), so "
    "a second verdict uses only cases whose CoPs stay at least 10 mm inside every sole edge.",
    "H (reference only, no verdict): the swing leg plumb in roll, the definition of the earlier hand numbers; the "
    "swing sole then overlaps the stance foot, so the pose cannot be built.",
    "E: 1.3 x gravity scales every static force and torque.",
    "Heavy costume: head cover 150 g, robe 79.3 + 106.3 g, wiring 100 g (cad/checks.py PESSIMISTIC), the excess "
    "over the nominal rows as point masses at the rows' mass-model points on the torso.",
    "Motions (sim/motions.py): free base, soles on the ground, MuJoCo position actuators (kp, kv 0.162, armature, "
    "friction loss, passive damping of the paper); before every step the gain is rho kp (rho 3.0) on the joints "
    "where qacc (target - q) < 0 in the previous step (backdriven, the paper's condition), kp elsewhere, and the "
    "clamp is set from the joint speed and the commanded torque: accelerating 0.93 N m to 2.0 rad/s, linear to "
    "0.08 N m at 5.97 rad/s, an accelerating command past it turned into full braking; braking 1.4 N m; below "
    "0.024 rad/s (one XL430 velocity unit, assumed) 0.93 N m both ways. Open-loop targets from the poses, no "
    "balance feedback. Fell: pelvis 80 mm below its start or tilted more than 30 deg; the statistics end at the "
    "fall, and the phase of the motion in which it fell is recorded. Peaks of fallen runs are fall data and set no "
    "verdict.",
    "Paper servo kp 4.0 N m/rad with rho 3.0 is the actuator model; the study servo kp 8.0 is a comparison value only.",
    "Verdict of a group: the larger of its worst static torque (all variants and loads, reference cases excluded) "
    "and its worst motion peak in runs that stayed up, against 0.93 N m and the stall torque. Motion peaks are "
    "bounded by the clamp (0.93 N m accelerating, 1.4 N m braking), so a motion can never show more than 1.4 N m. "
    "The clamp is the XL430 curve at every joint, the XC430 joints included, until the XC430 curve is measured: a "
    "motion peak of an XC430 joint at the braking clamp shows as 1.4 / 1.7 = 0.82 x stall, a bound of the clamp "
    "and not a load.",
    "Centre of mass: the simulation spreads each PhoneBot group over its solids by solid volume; the mass model in "
    "out/report/checks_*.json takes the servo row centre from the whole compound (open shells), so the whole-robot "
    "CoM differs by up to 0.9 mm in z (simulation: model com_m; mass model: checks_*.json summary).",
    "Small solids go to the link whose box holds their centroid: servo horns ride with the servo case, not the driven "
    "link (about 1 g each, on the joint axis, so no lever).",
    "Crossing table, one-foot series (B): the swing foot is lifted by knee and hip up to a knee bend of 65 to 70 deg "
    "and by the hip alone beyond it, which lowers the stance knee torque by about 0.03 N m at the change; a knee "
    "crossing listed between 65 and 75 deg therefore reads as a range of a few degrees that depends on the swing "
    "posture (pi5, nominal, 1.3 x: about 65 to 73 deg).",
    "JSON: the 1.0 x and 1.3 x copies of a static case share one name; a case is identified by name, variant and "
    "load together.",
    "Not modelled: torque-speed curve of the XC430 (0.93 N m is used for every joint), voltage, temperature, "
    "backlash, costume rubbing, collisions other than soles and ground.",
)


def _com(model: mujoco.MjModel) -> list[float]:
    return [float(v) for v in poses.com_of(model, poses.cad_stand(model).qpos)]


def model_info(config: str) -> dict:
    """Totals of the nominal and heavy models and the servo values used."""
    nominal, heavy = (sc.variant_model(config, variant) for variant in sc.VARIANTS)
    bodies = links.robot_bodies(config)
    return {"total_mass_kg": mujoco.mj_getTotalmass(nominal), "com_m": _com(nominal),
            "heavy_total_mass_kg": mujoco.mj_getTotalmass(heavy), "heavy_com_m": _com(heavy),
            "body_mass_kg": {name: body.mass_kg for name, body in bodies.items()},
            "heavy_costume_extra_kg": {name: v.mass_kg for name, v in sc.costume_variants(config).items()},
            "timestep_s": nominal.opt.timestep, "servo": dataclasses.asdict(jt.SERVO), "study_kp": STUDY_KP}


def motion_specs(model: mujoco.MjModel, quick: bool) -> list[tuple[str, motions.MotionSpec]]:
    """(group, spec) of the scripted motions F (squats) and G (steps in place)."""
    if quick:
        return [("F", motions.squat_spec(model, motions.SQUAT_PERIODS_S["fast"], cycles=QUICK_CYCLES)),
                ("G", motions.step_spec(model, motions.STEP_SEGMENTS_S["fast"], cycles=QUICK_CYCLES))]
    specs = [("F", motions.squat_spec(model, period)) for period in motions.SQUAT_PERIODS_S.values()]
    return specs + [("G", motions.step_spec(model, segment)) for segment in motions.STEP_SEGMENTS_S.values()]


def motion_runs(config: str, quick: bool) -> list[dict]:
    """Every scripted motion with both servos (nominal mass)."""
    model = sc.variant_model(config, sc.NOMINAL)
    runs = []
    for group, spec in motion_specs(model, quick):
        for label, servo in SERVOS:
            result = motions.run_motion(model, spec, servo)
            runs.append({**result.as_dict(), "group": group, "servo": label})
    return runs


def design_index(config: str) -> float:
    """Hip-roll torque index (N m) of the mass report checks_<config>.json."""
    return float(links.load_report(config)["summary"][DESIGN_INDEX_KEY])


def run_all(config: str, quick: bool = False) -> dict:
    """The whole study of one configuration as the report dictionary."""
    started = time.perf_counter()
    knees, tilts = (QUICK_KNEES_DEG, QUICK_TILTS_DEG) if quick else (sc.KNEES_DEG, sc.TILTS_DEG)
    static = sc.run_static_cases(config, knees_deg=knees, tilts_deg=tilts)
    crossings = sc.crossings(static.cases, report.LIMIT_NM)
    runs = motion_runs(config, quick)
    return {"config": config, "quick": quick, "model": model_info(config), "method": list(METHOD),
            "summary": report.summary(static.cases, runs),
            "hand_comparison": report.hand_comparison(static.cases, crossings, design_index(config)),
            "crossings": crossings, "cop_reach": sc.cop_reach(static.cases, report.LIMIT_NM, report.stall_torque),
            "motions": runs,
            "unreachable": [{"case": name, "reason": reason} for name, reason in static.unreachable],
            "static_cases": [report.case_record(case) for case in static.cases],
            "runtime_s": time.perf_counter() - started}


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the command line, run the study and write the two report files."""
    parser = argparse.ArgumentParser(prog="python -m sim.run", description=__doc__.splitlines()[0])
    parser.add_argument("config", choices=assembly.COMPUTE_BOARDS)
    parser.add_argument("--out-dir", type=Path, default=links.REPORT_DIR)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args(argv)
    try:
        data = run_all(args.config, args.quick)
        report.write_outputs(data, args.out_dir)
    except (OSError, RuntimeError, ValueError, KeyError):
        LOG.exception("sim.run %s failed", args.config)
        return 1
    LOG.info("sim.run %s finished in %.1f s", args.config, data["runtime_s"])
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    sys.exit(main())
