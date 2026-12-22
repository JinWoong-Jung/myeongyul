"""Tests of the MuJoCo model in sim/: bodies from the mass model, the joint table and the compiled model.

Reference values come from out/report/checks_<config>.json (cad/checks.py) and the measured axes in cad/params.py.
"""
from __future__ import annotations

import dataclasses
import math

import mujoco
import numpy as np
import pytest

from cad import actuators as act, hip_guard, params as p
from sim import geometry, joints, links, mjcf

CONFIGS = ("pi5", "jetson")
MASS_TOLERANCE_G = 0.5
COM_TOLERANCE_MM = 1.0
MIRROR_MASS_G = 0.05
MIRROR_COM_MM = 0.1
MIRROR_INERTIA_REL = 0.01
ANCHOR_TOLERANCE_M = 1e-9
SMALL_ANGLE_RAD = 0.05
DIRECTION_MATCH = 0.99            # cosine between the probe's motion and the documented direction
SETTLE_TIME_S = 2.0
MAX_SETTLE_DROP_M = 0.01          # the pelvis may sink this much into the soft contact and joint compliance
MAX_SETTLE_TILT_DEG = 5.0
MAX_SETTLE_SLIDE_M = 0.001        # the soles must not slide
MAX_SETTLE_SPEED = 0.05           # norm of the generalized velocity after the settling time
STANDING_STUDY_KP = 8.0           # N m/rad, twice the paper's gain: a study value, not a hardware figure
VARIANT_KG = 0.1
G_PER_KG = 1000.0
MM_PER_M = 1000.0
PAPER_RANGE_DEG = 90.0
PAPER_HIP_FLEXION_DEG = 123.0


@pytest.fixture(scope="module", params=CONFIGS)
def config(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(scope="module")
def bodies(config: str) -> links.Bodies:
    return links.robot_bodies(config)


@pytest.fixture(scope="module")
def report(config: str) -> dict:
    return links.load_report(config)


def _whole(bodies: links.Bodies) -> tuple[float, np.ndarray]:
    total = sum(body.mass_kg for body in bodies.values())
    com = sum(body.mass_kg * np.array(body.com_m) for body in bodies.values()) / total
    return total, com


# ---------------------------------------------------------------------------------------------------------------
# links
# ---------------------------------------------------------------------------------------------------------------
def test_bodies_sum_to_the_mass_model_total(bodies: links.Bodies, report: dict) -> None:
    # Arrange
    expected_g = report["summary"]["total_g"]
    # Act
    total_kg, _ = _whole(bodies)
    # Assert
    assert abs(total_kg * G_PER_KG - expected_g) < MASS_TOLERANCE_G


def test_whole_robot_centre_of_mass_matches_the_summary(bodies: links.Bodies, report: dict) -> None:
    # Arrange
    expected_mm = np.array(report["summary"]["com_mm"])
    # Act
    _, com_m = _whole(bodies)
    # Assert
    assert np.all(np.abs(com_m * MM_PER_M - expected_mm) < COM_TOLERANCE_MM)


def test_torso_body_matches_the_mass_above_the_yaw_joint(bodies: links.Bodies, report: dict) -> None:
    # Arrange
    expected_g = report["summary"]["mass_above_yaw_joint_g"]
    # Act
    torso_g = bodies[links.TORSO].mass_kg * G_PER_KG
    # Assert
    assert abs(torso_g - expected_g) < MASS_TOLERANCE_G


def test_there_is_a_pelvis_a_torso_and_six_bodies_per_leg(bodies: links.Bodies) -> None:
    # Arrange
    expected = {links.PELVIS, links.TORSO, *(f"{side}_{link}" for side in links.SIDES for link in geometry.LEG_LINKS)}
    # Act
    names = set(bodies)
    # Assert
    assert names == expected and len(geometry.LEG_LINKS) == 6


def test_every_mass_row_is_assigned_to_exactly_one_body(config: str, report: dict) -> None:
    # Arrange
    row_names = [row["name"] for row in report["mass_rows"]]
    # Act
    assignment = links.row_assignment(config)
    # Assert
    assert sorted(assignment) == sorted(row_names)
    assert all(target in (*links.robot_bodies(config), links.SPLIT_BY_SOLID) for target in assignment.values())


def test_split_rows_keep_their_mass_model_mass(config: str, report: dict) -> None:
    # Arrange
    rows = {row["name"]: row["mass_g"] for row in report["mass_rows"]}
    # Act
    pieces = links.split_row_masses(config)
    # Assert
    for name, by_body in pieces.items():
        assert abs(sum(by_body.values()) - rows[name]) < 1e-6, name


def test_left_and_right_legs_mirror_each_other(bodies: links.Bodies) -> None:
    # Arrange
    mirror = np.diag([-1.0, 1.0, 1.0])
    for link in geometry.LEG_LINKS:
        left, right = bodies[f"l_{link}"], bodies[f"r_{link}"]
        # Act
        mirrored_inertia = mirror @ np.array(left.inertia_kgm2) @ mirror
        # Assert
        assert abs(left.mass_kg - right.mass_kg) * G_PER_KG < MIRROR_MASS_G, link
        assert np.allclose(mirror @ np.array(left.com_m) * MM_PER_M, np.array(right.com_m) * MM_PER_M,
                           atol=MIRROR_COM_MM), link
        scale = np.abs(mirrored_inertia).max()
        assert np.allclose(mirrored_inertia, np.array(right.inertia_kgm2), atol=MIRROR_INERTIA_REL * scale), link


def test_every_inertia_tensor_is_symmetric_and_positive_definite(bodies: links.Bodies) -> None:
    for name, body in bodies.items():
        # Arrange
        inertia = np.array(body.inertia_kgm2)
        # Act
        eigenvalues = np.linalg.eigvalsh(inertia)
        # Assert
        assert np.allclose(inertia, inertia.T, rtol=0.0, atol=1e-15), name
        assert eigenvalues.min() > 0.0, name
        assert eigenvalues.max() <= eigenvalues.sum() - eigenvalues.max() + 1e-12, name   # triangle inequality


def test_left_leg_split_agrees_with_the_hip_guard_split() -> None:
    # Arrange
    def key(solid: object) -> tuple[float, ...]:
        centre = solid.Center()
        return round(solid.Volume(), 1), round(centre.x, 2), round(centre.y, 2), round(centre.z, 2)

    guard = {link: sorted(key(s) for s in solids) for link, solids in hip_guard.leg_link_solids().items()}
    # Act
    ours = geometry.left_leg_solid_keys()
    # Assert
    assert ours["hip_yaw"] == guard["yaw"]
    assert ours["hip_roll"] == guard["roll"]
    assert ours["thigh"] == guard["thigh"]
    assert sorted(ours["shank"] + ours["ankle"] + ours["foot"]) == guard["shank"]


def test_foot_link_holds_the_measured_foot_plate() -> None:
    # Arrange
    foot = p.MEASURED_FOOT
    # Act
    boxes = geometry.main_boxes("foot")
    # Assert
    assert any(np.allclose(box, (*foot.x, *foot.y, *foot.z), atol=0.1) for box in boxes)


def test_ankle_link_lies_between_the_ankle_axes() -> None:
    # Arrange
    low, high = p.MEASURED_ANKLE_ROLL_Z, p.MEASURED_ANKLE_PITCH_Z
    # Act
    centres = geometry.main_centres("ankle")
    # Assert
    assert centres and all(low < centre[2] < high for centre in centres)


def test_hip_roll_servo_extra_mass_rides_on_the_hip_roll_link(config: str) -> None:
    # Arrange
    names = {item.name: item for item in act.MASS_ITEMS}
    # Act
    assignment = links.row_assignment(config)
    # Assert
    assert assignment["hip_roll_xc430_extra_left"] == "l_hip_roll"
    assert assignment["hip_roll_xc430_extra_right"] == "r_hip_roll"
    assert set(names) <= set(assignment)


def test_ankle_pitch_servo_extra_mass_rides_on_the_ankle_link(config: str, bodies: links.Bodies) -> None:
    # Arrange
    rows = {row["name"]: row for row in links.load_report(config)["mass_rows"]}
    # Act
    assignment = links.row_assignment(config)
    # Assert
    assert assignment["ankle_pitch_xc430_extra_left"] == "l_ankle"
    assert assignment["ankle_pitch_xc430_extra_right"] == "r_ankle"
    assert rows["ankle_pitch_xc430_extra_left"]["mass_g"] == pytest.approx(7.8)
    assert bodies["l_ankle"].mass_kg == pytest.approx(bodies["r_ankle"].mass_kg, abs=MIRROR_MASS_G / G_PER_KG)


def test_ankle_pitch_joints_are_xc430_and_knee_and_ankle_roll_xl430() -> None:
    # Arrange
    by_name = {joint.name: joint for joint in joints.JOINTS}
    # Act / Assert
    for side in links.SIDES:
        assert by_name[f"{side}_ankle_pitch"].actuator == act.XC430
        assert by_name[f"{side}_knee"].actuator == act.XL430
        assert by_name[f"{side}_ankle_roll"].actuator == act.XL430
        assert by_name[f"{side}_ankle_pitch"].actuator != by_name[f"{side}_knee"].actuator
    assert all(joint.actuator in (act.XC430, act.XL430) for joint in joints.JOINTS)
    assert sum(joint.actuator == act.XC430 for joint in joints.JOINTS) == 4


def test_unknown_configuration_is_refused() -> None:
    with pytest.raises(ValueError):
        links.robot_bodies("phone")


# ---------------------------------------------------------------------------------------------------------------
# joints
# ---------------------------------------------------------------------------------------------------------------
def test_there_are_the_thirteen_actuated_joints_of_the_project() -> None:
    # Arrange
    expected = set(act.XL430_JOINTS) | set(act.XC430_JOINTS)
    # Act
    names = [joint.name for joint in joints.JOINTS]
    # Assert
    assert len(names) == 13 and set(names) == expected


def test_each_joint_has_the_project_actuator_type() -> None:
    for joint in joints.JOINTS:
        # Arrange
        expected = act.XC430 if joint.name in act.XC430_JOINTS else act.XL430
        # Act / Assert
        assert joint.actuator == expected, joint.name


def test_joint_tree_runs_pelvis_to_foot_and_pelvis_to_torso() -> None:
    # Arrange
    chain = ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")
    by_name = {joint.name: joint for joint in joints.JOINTS}
    # Act / Assert
    assert (by_name["torso_yaw"].parent, by_name["torso_yaw"].child) == (links.PELVIS, links.TORSO)
    for side in links.SIDES:
        parents = [by_name[f"{side}_{name}"].parent for name in chain]
        children = [by_name[f"{side}_{name}"].child for name in chain]
        assert parents == [links.PELVIS, *children[:-1]]
        assert children == [f"{side}_{link}" for link in geometry.LEG_LINKS]


def test_joint_ranges_are_the_paper_table_ranges() -> None:
    for joint in joints.JOINTS:
        # Arrange
        low, high = (math.degrees(value) for value in joint.range_rad)
        # Act
        expected = (-PAPER_HIP_FLEXION_DEG, PAPER_RANGE_DEG) if joint.name.endswith("hip_pitch") else (
            -PAPER_RANGE_DEG, PAPER_RANGE_DEG)
        # Assert
        assert (round(low, 6), round(high, 6)) == expected, joint.name


def test_torque_speed_curve_follows_the_paper() -> None:
    # Arrange
    servo = joints.SERVO
    # Act
    values = [joints.torque_limit_at_speed(speed) for speed in (0.0, -1.0, 2.0, 5.97, 8.0)]
    mid = joints.torque_limit_at_speed((servo.knee_speed + servo.no_load_speed) / 2)
    # Assert
    assert values == pytest.approx([0.93, 0.93, 0.93, 0.08, 0.08])
    assert mid == pytest.approx((0.93 + 0.08) / 2)


# ---------------------------------------------------------------------------------------------------------------
# compiled model
# ---------------------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def free_model(config: str) -> mujoco.MjModel:
    return mjcf.build_model(mjcf.ModelOptions(config=config))


@pytest.fixture(scope="module")
def fixed_model(config: str) -> mujoco.MjModel:
    return mjcf.build_model(mjcf.ModelOptions(config=config, fixed_base=True))


def test_model_compiles_with_every_joint_and_actuator(free_model: mujoco.MjModel) -> None:
    # Arrange / Act
    names = {mujoco.mj_id2name(free_model, mujoco.mjtObj.mjOBJ_ACTUATOR, i) for i in range(free_model.nu)}
    # Assert
    assert free_model.nu == 13 and names == {joint.name for joint in joints.JOINTS}
    assert free_model.nq == 7 + 13


def test_total_mass_in_mujoco_equals_the_link_sum(free_model: mujoco.MjModel, bodies: links.Bodies) -> None:
    # Arrange
    expected, _ = _whole(bodies)
    # Act
    total = mujoco.mj_getTotalmass(free_model)
    # Assert
    assert total == pytest.approx(expected, abs=1e-9)


def test_joint_anchors_sit_at_the_measured_positions(fixed_model: mujoco.MjModel) -> None:
    # Arrange
    data = mujoco.MjData(fixed_model)
    # Act
    mujoco.mj_forward(fixed_model, data)
    # Assert
    for joint in joints.JOINTS:
        index = mujoco.mj_name2id(fixed_model, mujoco.mjtObj.mjOBJ_JOINT, joint.name)
        assert np.allclose(data.xanchor[index], joint.anchor_m, atol=ANCHOR_TOLERANCE_M), joint.name
        assert np.allclose(data.xaxis[index], joint.axis, atol=1e-12), joint.name


def test_measured_axes_pass_through_the_joint_anchors() -> None:
    # Arrange
    checks = joints.measured_axis_points()
    # Act / Assert
    for name, point in checks.items():
        joint = next(j for j in joints.JOINTS if j.name == name)
        offset = np.array(point) - np.array(joint.anchor_m)
        assert np.linalg.norm(np.cross(offset, joint.axis)) < ANCHOR_TOLERANCE_M, name


def _probe_local(model: mujoco.MjModel, data: mujoco.MjData, joint: joints.Joint) -> np.ndarray:
    body = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, joint.child)
    local = data.xmat[body].reshape(3, 3).T @ (np.array(joint.probe_m) - data.xpos[body])
    return local


def test_small_positive_angle_moves_the_probe_in_the_documented_direction(fixed_model: mujoco.MjModel) -> None:
    for joint in joints.JOINTS:
        # Arrange
        data = mujoco.MjData(fixed_model)
        mujoco.mj_forward(fixed_model, data)
        body = mujoco.mj_name2id(fixed_model, mujoco.mjtObj.mjOBJ_BODY, joint.child)
        local = _probe_local(fixed_model, data, joint)
        address = fixed_model.jnt_qposadr[mujoco.mj_name2id(fixed_model, mujoco.mjtObj.mjOBJ_JOINT, joint.name)]
        # Act
        data.qpos[address] = SMALL_ANGLE_RAD
        mujoco.mj_forward(fixed_model, data)
        moved = data.xpos[body] + data.xmat[body].reshape(3, 3) @ local
        motion = moved - np.array(joint.probe_m)
        # Assert
        assert np.dot(motion / np.linalg.norm(motion), joint.probe_motion) > DIRECTION_MATCH, joint.name


def _settle(model: mujoco.MjModel) -> dict[str, float]:
    """Stand the robot on both soles, hold the standing pose with the position actuators for SETTLE_TIME_S and
    report how far it sank, how far the soles slid, how far the torso tilted and how fast it still moves."""
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    torso = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, links.TORSO)
    soles = [mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, f"{side}_sole") for side in links.SIDES]
    start_com, start_soles = data.subtree_com[0].copy(), data.geom_xpos[soles].copy()
    data.ctrl[:] = 0.0
    for _ in range(round(SETTLE_TIME_S / model.opt.timestep)):
        mujoco.mj_step(model, data)
    up = data.xmat[torso].reshape(3, 3)[:, 2]
    return {"drop_m": float(start_com[2] - data.subtree_com[0][2]),
            "slide_m": float(np.linalg.norm(data.geom_xpos[soles][:, :2] - start_soles[:, :2], axis=1).max()),
            "tilt_deg": math.degrees(math.acos(min(1.0, float(up[2])))), "speed": float(np.linalg.norm(data.qvel))}


def _stands(result: dict[str, float]) -> bool:
    return (result["drop_m"] < MAX_SETTLE_DROP_M and result["slide_m"] < MAX_SETTLE_SLIDE_M
            and result["tilt_deg"] < MAX_SETTLE_TILT_DEG and result["speed"] < MAX_SETTLE_SPEED)


@pytest.mark.xfail(strict=True, reason=(
    "requirement NOT met with the paper gains: at kp 4.0 N m/rad the three pitch joints in series are softer than "
    "gravity in the whole-body backward lean, and the straight-legged robot falls backward after about 1 s (pi5 "
    "and jetson). strict: this test turns red the day the model stands"))
def test_robot_standing_on_both_soles_settles_without_falling(free_model: mujoco.MjModel) -> None:
    # Arrange / Act
    result = _settle(free_model)
    # Assert
    assert _stands(result), result


def test_robot_stands_when_the_position_gain_is_doubled(config: str) -> None:
    # Arrange
    servo = dataclasses.replace(joints.SERVO, kp=STANDING_STUDY_KP)
    model = mjcf.build_model(mjcf.ModelOptions(config=config, servo=servo))
    # Act
    result = _settle(model)
    # Assert
    assert _stands(result), result


def test_fixed_base_welds_the_pelvis_to_the_world(fixed_model: mujoco.MjModel) -> None:
    # Arrange / Act
    kinds = set(fixed_model.jnt_type)
    # Assert
    assert fixed_model.nq == 13 and int(mujoco.mjtJoint.mjJNT_FREE) not in kinds


def test_torque_limits_can_be_switched_off(config: str) -> None:
    # Arrange
    limited = mjcf.build_model(mjcf.ModelOptions(config=config, fixed_base=True))
    # Act
    free = mjcf.build_model(mjcf.ModelOptions(config=config, fixed_base=True, torque_limits=False))
    # Assert
    assert np.all(limited.actuator_forcelimited == 1) and np.allclose(limited.actuator_forcerange[:, 1], 0.93)
    assert np.all(free.actuator_forcelimited == 0)


def test_actuators_and_joints_carry_the_paper_gains(fixed_model: mujoco.MjModel) -> None:
    # Arrange
    servo = joints.SERVO
    # Act / Assert
    assert np.allclose(fixed_model.actuator_gainprm[:, 0], servo.kp)
    assert np.allclose(fixed_model.actuator_biasprm[:, 1], -servo.kp)
    assert np.allclose(fixed_model.actuator_biasprm[:, 2], -servo.powered_damping)
    assert np.allclose(fixed_model.dof_damping, servo.passive_damping)
    assert np.allclose(fixed_model.dof_armature, servo.armature)
    assert np.allclose(fixed_model.dof_frictionloss, servo.friction_loss)


def test_mass_variant_adds_its_mass_at_the_named_point(config: str, bodies: links.Bodies) -> None:
    # Arrange
    variant = mjcf.MassVariant(body=links.TORSO, mass_kg=VARIANT_KG, pos_m=(0.0, -0.018, 0.5195))
    base_total, _ = _whole(bodies)
    # Act
    model = mjcf.build_model(mjcf.ModelOptions(config=config, fixed_base=True,
                                               mass_variants={"heavy_head_cover": variant}))
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    index = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "variant_heavy_head_cover")
    # Assert
    assert mujoco.mj_getTotalmass(model) == pytest.approx(base_total + VARIANT_KG, abs=1e-9)
    assert np.allclose(data.xipos[index], variant.pos_m, atol=1e-12)


def test_mass_variant_on_an_unknown_body_is_refused() -> None:
    # Arrange
    variant = mjcf.MassVariant(body="tail", mass_kg=VARIANT_KG, pos_m=(0.0, 0.0, 0.3))
    # Act / Assert
    with pytest.raises(ValueError):
        mjcf.build_mjcf(mjcf.ModelOptions(mass_variants={"tail": variant}))


def test_mass_variant_with_no_mass_is_refused() -> None:
    with pytest.raises(ValueError):
        mjcf.MassVariant(body=links.TORSO, mass_kg=0.0, pos_m=(0.0, 0.0, 0.3))


def test_only_the_soles_collide_with_the_ground(free_model: mujoco.MjModel) -> None:
    # Arrange
    colliding = [i for i in range(free_model.ngeom) if free_model.geom_contype[i] or free_model.geom_conaffinity[i]]
    # Act
    names = sorted(mujoco.mj_id2name(free_model, mujoco.mjtObj.mjOBJ_GEOM, i) for i in colliding)
    # Assert
    assert names == sorted([mjcf.FLOOR, *(f"{side}_sole" for side in links.SIDES)])


def test_sole_box_matches_the_foot_plate(free_model: mujoco.MjModel) -> None:
    # Arrange
    index = mujoco.mj_name2id(free_model, mujoco.mjtObj.mjOBJ_GEOM, "l_sole")
    data = mujoco.MjData(free_model)
    mujoco.mj_forward(free_model, data)
    foot = p.MEASURED_FOOT
    # Act
    half = free_model.geom_size[index] * MM_PER_M
    centre = data.geom_xpos[index] * MM_PER_M
    # Assert
    assert np.allclose(2 * half[:2], (foot.x[1] - foot.x[0], foot.y[1] - foot.y[0]), atol=1e-6)
    assert np.allclose(centre[:2], (sum(foot.x) / 2, sum(foot.y) / 2), atol=1e-6)
    assert centre[2] - half[2] == pytest.approx(0.0, abs=1e-6)
