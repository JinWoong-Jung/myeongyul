"""Tests of sim/static_cases.py: the static cases A to E, the heavy-costume variant and the crouch crossing angles."""
from __future__ import annotations

import math

import mujoco
import pytest

from cad import checks
from sim import links, mjcf, poses, static_cases as sc

KNEES_DEG = (0.0, 45.0, 90.0)
TILTS_DEG = (0.0, 15.0)
G_PER_KG = 1000.0
MASS_TOLERANCE_G = 1e-6


@pytest.fixture(scope="module")
def run() -> sc.StaticRun:
    return sc.run_static_cases("pi5", knees_deg=KNEES_DEG, tilts_deg=TILTS_DEG)


@pytest.fixture(scope="module")
def cases(run: sc.StaticRun) -> tuple[sc.StaticCase, ...]:
    return run.cases


def test_one_foot_at_full_knee_bend_is_built_with_the_hip_only_swing_lift(run: sc.StaticRun) -> None:
    # Arrange: at 90 deg knee bend the swing knee has no range left, so the swing hip alone lifts the foot
    # Act
    deep = [case for case in run.cases if case.series == "B left foot" and case.knee_deg == 90.0]
    # Assert
    assert deep and all(case.swing_mode == poses.HIP_ONLY for case in deep)


def test_postures_that_cannot_be_built_are_listed_with_the_failed_constraint(run: sc.StaticRun) -> None:
    # Arrange / Act
    reasons = dict(run.unreachable)
    # Assert
    assert reasons, "the toe-edge crouch at 90 deg cannot be built"
    assert all("[constraint: " in reason for reason in reasons.values())
    assert not any(case.name in reasons for case in run.cases)


def _find(cases: tuple[sc.StaticCase, ...], **fields: object) -> list[sc.StaticCase]:
    return [case for case in cases if all(getattr(case, key) == value for key, value in fields.items())]


def test_heavy_costume_adds_the_pessimistic_allowances_at_the_mass_model_points() -> None:
    # Arrange
    rows = {row["name"]: row for row in links.load_report("pi5")["mass_rows"]}
    expected_g = sum(value - rows[name]["mass_g"] for name, value in checks.PESSIMISTIC.items())
    # Act
    variants = sc.costume_variants("pi5")
    nominal = mujoco.mj_getTotalmass(mjcf.build_model(mjcf.ModelOptions("pi5")))
    heavy = mujoco.mj_getTotalmass(mjcf.build_model(mjcf.ModelOptions("pi5", mass_variants=variants)))
    # Assert
    assert (heavy - nominal) * G_PER_KG == pytest.approx(expected_g, abs=MASS_TOLERANCE_G)
    for name, variant in variants.items():
        assert variant.body == "torso"
        assert variant.pos_m == pytest.approx(tuple(value / G_PER_KG for value in rows[name]["center"]))


def test_every_group_of_cases_is_present_for_both_variants_and_loads(cases: tuple[sc.StaticCase, ...]) -> None:
    # Arrange
    groups = {"A", "B", "C", "D"}
    # Act
    found = {(case.group, case.variant, case.load) for case in cases}
    # Assert
    for group in groups:
        for variant in sc.VARIANTS:
            for load in sc.LOADS:
                assert (group, variant, load) in found


def test_every_case_has_all_thirteen_joint_torques(cases: tuple[sc.StaticCase, ...]) -> None:
    # Arrange / Act / Assert
    assert all(len(case.torques) == 13 for case in cases)


def test_walking_load_case_is_the_nominal_case_scaled(cases: tuple[sc.StaticCase, ...]) -> None:
    # Arrange
    nominal = {case.name: case for case in _find(cases, load=1.0)}
    # Act
    walking = _find(cases, load=sc.WALKING_LOAD)
    # Assert
    for case in walking:
        base = nominal[case.name]
        for joint, value in case.torques.items():
            assert value == pytest.approx(sc.WALKING_LOAD * base.torques[joint], abs=1e-12)


def test_static_cases_are_in_equilibrium_with_the_centre_of_pressure_on_the_sole(
        cases: tuple[sc.StaticCase, ...]) -> None:
    # Arrange / Act / Assert
    for case in cases:
        assert case.residual < 1e-3, case.name      # weight x the pose solver tolerance (1e-5 m)
        assert all(case.cop_inside.values()), case.name


def test_pelvis_tilt_toward_the_supporting_leg_lowers_the_hip_roll_torque(cases: tuple[sc.StaticCase, ...]) -> None:
    # Arrange
    series = sorted(_find(cases, series="B left foot tilt", variant="nominal", load=1.0),
                    key=lambda case: case.tilt_deg)
    # Act
    torques = [abs(case.torques["l_hip_roll"]) for case in series]
    # Assert
    assert [case.tilt_deg for case in series] == list(TILTS_DEG)
    assert torques[-1] < torques[0]


def test_crouch_raises_the_knee_torque(cases: tuple[sc.StaticCase, ...]) -> None:
    # Arrange
    sweep = sorted(_find(cases, group="A", variant="nominal", load=1.0), key=lambda case: case.knee_deg)
    # Act
    knee = [abs(case.torques["l_knee"]) for case in sweep]
    # Assert
    assert knee == sorted(knee)
    assert knee[-1] > knee[0]


def test_first_crossing_interpolates_between_sweep_steps() -> None:
    # Arrange
    xs, ys = (0.0, 10.0, 20.0), (0.5, 0.8, 1.1)
    # Act
    crossing = sc.first_crossing(xs, ys, 0.93)
    # Assert
    assert crossing == pytest.approx(10.0 + 10.0 * (0.93 - 0.8) / 0.3)


def test_first_crossing_is_none_below_the_limit_and_zero_when_already_over() -> None:
    # Arrange / Act / Assert
    assert sc.first_crossing((0.0, 10.0), (0.1, 0.2), 0.93) is None
    assert sc.first_crossing((0.0, 10.0), (1.0, 1.2), 0.93) == 0.0


def test_crossings_report_every_sweep_and_joint(cases: tuple[sc.StaticCase, ...]) -> None:
    # Arrange / Act
    table = sc.crossings(cases, 0.93)
    # Assert
    series = {(row["series"], row["variant"], row["load"]) for row in table}
    assert ("A both feet", "nominal", 1.0) in series
    assert ("B left foot", "heavy", sc.WALKING_LOAD) in series
    assert all(math.isclose(row["half_angle_deg"], row["knee_deg"] / 2.0) for row in table
               if row["knee_deg"] is not None)


def test_unknown_variant_is_refused() -> None:
    # Arrange / Act / Assert
    with pytest.raises(ValueError):
        sc.run_static_cases("pi5", knees_deg=(0.0,), tilts_deg=(0.0,), variants=("feather",))
