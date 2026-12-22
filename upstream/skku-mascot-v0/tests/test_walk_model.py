"""Tests of sim/walk/model.py and sim/walk/servo.py: the walking model is the torque-study robot, its sensors read
what they are named for, and the batched servo equals the scalar servo of sim/motions.py."""
from __future__ import annotations

import dataclasses
import math

import mujoco
import numpy as np
import pytest

from cad import params as p
from sim import joints, mjcf, motions, poses
from sim.walk import model as wm, servo as ws

SAME_PHYSICS = ("body_mass", "body_inertia", "body_ipos", "body_iquat", "body_pos", "jnt_range", "jnt_axis",
                "dof_armature", "dof_damping", "dof_frictionloss", "geom_friction")
SERVO = joints.SERVO


@pytest.fixture(scope="module")
def model() -> mujoco.MjModel:
    return wm.build_model("pi5")


@pytest.fixture(scope="module")
def study() -> mujoco.MjModel:
    return mjcf.build_model(mjcf.ModelOptions("pi5"))


def _standing(model: mujoco.MjModel) -> mujoco.MjData:
    data = mujoco.MjData(model)
    data.qpos[:] = wm.home_pose("pi5").qpos
    mujoco.mj_forward(model, data)
    return data


@pytest.mark.parametrize("name", SAME_PHYSICS)
def test_walking_model_keeps_the_physics_of_the_study_model(model: mujoco.MjModel, study: mujoco.MjModel,
                                                            name: str) -> None:
    assert np.array_equal(getattr(model, name)[:study.nbody if name.startswith("body") else None],
                          getattr(study, name))


def test_walking_model_has_one_unlimited_torque_motor_per_joint(model: mujoco.MjModel) -> None:
    layout = wm.layout(model)
    assert layout.joint_names == tuple(joint.name for joint in joints.JOINTS)
    assert np.all(model.actuator_gainprm[:, 0] == 1.0) and not np.any(model.actuator_biasprm)
    assert not np.any(model.actuator_forcelimited) and not np.any(model.actuator_ctrllimited)
    assert (layout.nq, layout.nv, layout.nstate) == (20, 19, 40)
    assert model.opt.disableflags & mujoco.mjtDisableBit.mjDSBL_AUTORESET


def test_imu_site_sits_on_the_design_position_with_body_axes(model: mujoco.MjModel) -> None:
    # Arrange: the straight CAD pose, where the world frame is the design frame
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    site = model.site(wm.IMU_SITE).id
    # Act
    position_mm = data.site_xpos[site] * 1000.0
    axes = data.site_xmat[site].reshape(3, 3)
    # Assert: columns are forward (-Y), left (+X), up (+Z)
    assert position_mm == pytest.approx((-48.6, p.IMU_CENTER[0], p.IMU_CENTER[1]), abs=1e-6)
    assert axes.T == pytest.approx(np.array(p.DESIGN_TO_BODY, dtype=float), abs=1e-12)


def test_imu_x_matches_the_board_in_the_cad(by_name: dict) -> None:
    board = next(part for name, part in by_name.items() if "imu" in name.lower() and "spacer" not in name.lower())
    box = board.shape.BoundingBox()
    assert box.xmin - 1.0 <= wm.IMU_X_MM <= box.xmax + 1.0


def test_sole_sites_lie_on_the_ground_in_the_home_pose(model: mujoco.MjModel) -> None:
    data = _standing(model)
    layout = wm.layout(model)
    for side in wm.SIDES:
        corners = np.array([data.sensordata[layout.sensor[f"{side}_corner_{i}"]] for i in range(wm.CORNERS)])
        centre = data.sensordata[layout.sensor[f"{side}_pos"]]
        assert corners[:, 2] == pytest.approx(0.0, abs=1e-6) and centre[2] == pytest.approx(0.0, abs=1e-6)
        assert np.ptp(corners[:, 0]) == pytest.approx(0.060, abs=1e-6)
        assert np.ptp(corners[:, 1]) == pytest.approx(0.110, abs=1e-6)
        assert data.sensordata[layout.sensor[f"{side}_up"]] == pytest.approx((0.0, 0.0, 1.0), abs=1e-6)


def test_corner_order_is_toe_first_and_the_toe_is_forward(model: mujoco.MjModel) -> None:
    data = _standing(model)
    layout = wm.layout(model)
    for side in wm.SIDES:
        ys = [data.sensordata[layout.sensor[f"{side}_corner_{i}"]][1] for i in range(wm.CORNERS)]
        assert max(ys[:2]) < min(ys[2:])                    # -Y is the front: the first two corners are the toe


def test_floor_contact_sensors_see_the_soles_on_the_ground_and_a_lifted_robot_off_it(model: mujoco.MjModel) -> None:
    # Arrange
    data = _standing(model)
    layout = wm.layout(model)
    standing = [float(data.sensordata[layout.sensor[wm.floor_contact(side)]][0]) for side in wm.SIDES]
    # Act: the whole robot 5 cm above the ground
    data.qpos[2] += 0.05
    mujoco.mj_forward(model, data)
    lifted = [float(data.sensordata[layout.sensor[wm.floor_contact(side)]][0]) for side in wm.SIDES]
    forces = [abs(float(data.sensordata[layout.sensor[wm.floor_force(side)]][2])) for side in wm.SIDES]
    # Assert
    assert min(standing) >= 1.0 and lifted == [0.0, 0.0] and forces == [0.0, 0.0]


def test_floor_force_sensors_carry_the_weight_when_standing(model: mujoco.MjModel) -> None:
    # Arrange: let the robot settle on its soles with the joints held by stiff position feedback
    data = _standing(model)
    layout = wm.layout(model)
    home = np.array(wm.home_pose("pi5").qpos)[layout.qpos]
    # Act
    for _ in range(500):
        data.ctrl[:] = np.clip(20.0 * (home - data.qpos[layout.qpos]) - 0.5 * data.qvel[layout.dofs], -2.0, 2.0)
        mujoco.mj_step(model, data)
    force = sum(abs(float(data.sensordata[layout.sensor[wm.floor_force(side)]][2])) for side in wm.SIDES)
    # Assert
    assert force == pytest.approx(mujoco.mj_getTotalmass(model) * 9.81, rel=0.03)


def test_floor_contact_sensors_ignore_a_touch_between_the_two_soles(model: mujoco.MjModel) -> None:
    # Arrange: the robot in the air with both hips rolled inward until the soles overlap
    data = mujoco.MjData(model)
    layout = wm.layout(model)
    data.qpos[2] = 0.1
    for name in ("l_hip_roll", "r_hip_roll"):
        data.qpos[layout.qpos[layout.joint_names.index(name)]] = 0.25
    # Act
    mujoco.mj_forward(model, data)
    # Assert
    assert data.ncon >= 1
    assert all(data.sensordata[layout.sensor[wm.floor_contact(side)]][0] == 0.0 for side in wm.SIDES)


def test_tracked_velocity_is_taken_on_the_centre_plane(model: mujoco.MjModel) -> None:
    """Turning on the spot reads no forward speed at the trunk site, unlike at the off-centre IMU."""
    data = mujoco.MjData(model)
    data.qpos[:] = wm.home_pose("pi5").qpos
    data.qvel[5] = 1.0                                   # 1 rad/s about the vertical axis through the pelvis origin
    mujoco.mj_forward(model, data)
    layout = wm.layout(model)
    velocity = np.zeros(6)
    mujoco.mj_objectVelocity(model, data, mujoco.mjtObj.mjOBJ_SITE, model.site(wm.IMU_SITE).id, velocity, 1)
    assert data.sensordata[layout.sensor[wm.LOCAL_LINVEL]][0] == pytest.approx(0.0, abs=1e-9)
    assert abs(velocity[3]) == pytest.approx(0.0486, abs=1e-6)       # forward speed at the IMU itself


def test_imu_sensors_read_gravity_and_rest_when_standing(model: mujoco.MjModel) -> None:
    data = _standing(model)
    layout = wm.layout(model)
    assert data.sensordata[layout.sensor["gyro"]] == pytest.approx((0.0, 0.0, 0.0), abs=1e-9)
    assert data.sensordata[layout.sensor["local_linvel"]] == pytest.approx((0.0, 0.0, 0.0), abs=1e-9)
    assert len(data.sensordata) == 73


def test_sole_gap_sensor_reads_the_gap_between_the_feet(model: mujoco.MjModel) -> None:
    data = _standing(model)
    gap = float(data.sensordata[wm.layout(model).sensor[wm.SOLE_GAP]][0])
    assert gap == pytest.approx(2.0 * p.MEASURED_FOOT.x[0] / 1000.0, abs=1e-6)       # inner edges at x +-22.5 mm


def test_the_two_soles_collide_with_each_other(model: mujoco.MjModel) -> None:
    # Arrange: both hips rolled inward until the soles overlap
    data = mujoco.MjData(model)
    layout = wm.layout(model)
    for name in ("l_hip_roll", "r_hip_roll"):
        data.qpos[layout.qpos[layout.joint_names.index(name)]] = 0.25
    # Act
    mujoco.mj_forward(model, data)
    pairs = {tuple(sorted((model.geom(c.geom1).name, model.geom(c.geom2).name))) for c in data.contact}
    # Assert
    assert ("l_sole", "r_sole") in pairs


def test_velocimeter_reads_forward_speed_on_the_x_axis(model: mujoco.MjModel) -> None:
    # Arrange: the whole robot moving toward the design front (-Y) at 0.3 m/s
    data = mujoco.MjData(model)
    data.qpos[:] = wm.home_pose("pi5").qpos
    data.qvel[1] = -0.3
    # Act
    mujoco.mj_forward(model, data)
    # Assert
    assert data.sensordata[wm.layout(model).sensor[wm.LOCAL_LINVEL]] == pytest.approx((0.3, 0.0, 0.0), abs=1e-9)


def test_home_pose_bends_the_knees_and_keeps_the_feet_flat(model: mujoco.MjModel) -> None:
    home = wm.home_pose("pi5")
    assert home.angles["l_knee"] == pytest.approx(math.radians(wm.HOME_KNEE_DEG))
    assert home.com_m[1] == pytest.approx(poses.FOOT_CENTRE_Y_M, abs=1e-5)
    assert all(poses.sole_bottom_z(model, home.qpos, side) == pytest.approx(0.0, abs=1e-6) for side in wm.SIDES)


# --- servo ----------------------------------------------------------------------------------------------------

def _scalar_torque(target: float, q: float, v: float, qacc: float, servo: joints.ServoModel) -> float:
    gain = float(motions.effective_kp(np.array([qacc]), np.array([target - q]), servo)[0])
    command = gain * (target - q) - servo.powered_damping * v
    low, high = motions.torque_bounds(v, servo, command)
    return min(max(command, low), high)


def test_batched_servo_equals_the_scalar_servo_of_the_torque_study() -> None:
    # Arrange: speeds on both sides of the deadband, the knee speed and the no-load speed
    rng = np.random.default_rng(0)
    shape = (400, 13)
    target, q = rng.uniform(-1.0, 1.0, shape), rng.uniform(-1.0, 1.0, shape)
    speeds = rng.choice([0.0, 0.01, 1.0, 3.0, 5.0, 6.5], shape)
    v = speeds * rng.choice([-1.0, 1.0], shape) * rng.uniform(0.9, 1.1, shape)
    qacc = rng.normal(0.0, 5.0, shape)
    # Act
    batch = ws.torque(target, q, v, qacc, ws.nominal(*shape))
    # Assert
    expected = np.array([[_scalar_torque(target[i, j], q[i, j], v[i, j], qacc[i, j], SERVO) for j in range(shape[1])]
                         for i in range(shape[0])])
    assert batch == pytest.approx(expected, abs=1e-12)


def test_batched_servo_brakes_fully_past_the_no_load_speed() -> None:
    batch = ws.nominal(1, 2)
    torque = ws.torque(np.array([[1.0, -1.0]]), np.zeros((1, 2)), np.array([[7.0, -7.0]]), np.zeros((1, 2)), batch)
    assert torque == pytest.approx(np.array([[-SERVO.braking_torque, SERVO.braking_torque]]))


def test_randomized_servo_stays_inside_the_paper_ranges() -> None:
    batch = ws.randomized(200, 13, np.random.default_rng(1))
    for name, (low, high) in ws.MULTIPLIERS.items():
        ratio = getattr(batch, name) / getattr(SERVO, name)
        assert ratio.min() >= low and ratio.max() <= high and np.ptp(ratio) > 0.5 * (high - low)


def test_torque_scale_raises_the_three_torque_values_of_the_xc430_joints_only() -> None:
    names = tuple(joint.name for joint in joints.JOINTS)
    scale = ws.torque_scale(names, ws.XC430_STALL_RATIO)
    batch = ws.nominal(2, 13, scale=scale)
    xc430 = [names.index(name) for name in ("l_hip_roll", "r_hip_roll", "l_ankle_pitch", "r_ankle_pitch")]
    others = [index for index in range(13) if index not in xc430]
    assert ws.XC430_STALL_RATIO == pytest.approx(1.7 / 1.4)
    assert batch.torque_limit[0, xc430] == pytest.approx(0.93 * 1.7 / 1.4)
    assert batch.braking_torque[0, xc430] == pytest.approx(1.7) and batch.no_load_torque[0, xc430] == pytest.approx(
        0.08 * 1.7 / 1.4)
    assert np.all(batch.torque_limit[:, others] == SERVO.torque_limit) and np.all(batch.kp == SERVO.kp)
    assert np.all(batch.no_load_speed == SERVO.no_load_speed)
    assert np.all(ws.torque_scale(names, 1.0) == 1.0)


def test_replace_rows_changes_only_the_named_robots() -> None:
    base = ws.nominal(4, 13)
    other = ws.randomized(2, 13, np.random.default_rng(2))
    mixed = base.replace_rows(np.array([1, 3]), other)
    assert np.array_equal(mixed.kp[[0, 2]], base.kp[[0, 2]]) and np.array_equal(mixed.kp[[1, 3]], other.kp)
    assert np.all(base.kp == SERVO.kp)                      # the original batch is untouched


def test_servo_batch_is_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        ws.nominal(1, 1).kp = np.zeros((1, 1))
