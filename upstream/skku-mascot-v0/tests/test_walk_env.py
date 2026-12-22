"""Tests of sim/walk/env.py, sense.py and randomize.py: the batched environment behaves as its module text says
and agrees with the scripted-motion runner of the torque study."""
from __future__ import annotations

import dataclasses
import math

import mujoco
import numpy as np
import pytest

from sim import joints, mjcf, motions
from sim.walk import env as we, model as wm, randomize, rewards, sense, servo

NAMES = tuple(joint.name for joint in joints.JOINTS)
STANDING_CLOCK = (-1.0, -1.0, 0.0, 0.0)


def nominal(robots: int = 2, **changes: object) -> we.WalkEnv:
    return we.WalkEnv(dataclasses.replace(we.nominal_config(robots=robots), **changes))


@pytest.fixture()
def env() -> we.WalkEnv:
    environment = nominal()
    yield environment
    environment.close()


def zeros(environment: we.WalkEnv) -> np.ndarray:
    return np.zeros((environment.config.robots, len(NAMES)))


def test_reset_gives_the_paper_sizes_and_a_robot_at_rest_in_its_home_pose(env: we.WalkEnv) -> None:
    # Act
    actor, critic = env.reset()
    # Assert
    assert actor.shape == (2, sense.ACTOR_SIZE) and critic.shape == (2, sense.CRITIC_SIZE)
    assert actor[0, :3] == pytest.approx(0.0, abs=1e-9)                     # gyro
    assert actor[0, 3:6] == pytest.approx((0.0, 0.0, -1.0), abs=1e-9)       # gravity
    assert actor[0, 6:48] == pytest.approx(0.0, abs=1e-9)                   # command, joints, speeds, last action
    assert actor[0, 48:52] == pytest.approx(STANDING_CLOCK, abs=1e-12)
    assert critic[0, :52] == pytest.approx(actor[0])


def test_critic_carries_the_privileged_quantities_in_the_documented_order(env: we.WalkEnv) -> None:
    env.reset()
    result = env.step(zeros(env))
    reading = env.reading()
    critic = result.critic[0]
    assert critic[52:55] == pytest.approx(reading.linvel[0]) and critic[55:58] == pytest.approx(reading.gyro[0])
    assert critic[58:61] == pytest.approx(reading.accelerometer[0])
    assert critic[61:64] == pytest.approx(reading.gravity[0])
    assert critic[70:83] == pytest.approx(reading.joint_pos[0] - env.home)
    assert critic[96] == pytest.approx(reading.base_height[0])
    assert critic[110:112] == pytest.approx((1.0, 1.0))                      # both feet on the ground
    assert critic[112:118] == pytest.approx(reading.foot_vel[0].ravel())
    assert critic[118:120] == pytest.approx(0.0)                             # air time


def test_zero_action_keeps_the_nominal_robot_standing_and_paid(env: we.WalkEnv) -> None:
    env.reset()
    results = [env.step(zeros(env)) for _ in range(100)]
    assert not any(result.terminated.any() or result.truncated.any() for result in results)
    assert results[-1].reward[0] > 0.9 * 0.02 * 11.2                         # close to the pay of standing still
    assert env.reading().feet_lateral[0] == pytest.approx(0.105, abs=2e-3)


def test_same_seed_gives_the_same_run() -> None:
    def run() -> np.ndarray:
        environment = we.WalkEnv(we.EnvConfig(robots=4, threads=2, seed=3))
        rng = np.random.default_rng(0)
        environment.reset()
        rewards_ = [environment.step(rng.uniform(-0.1, 0.1, (4, 13))).reward for _ in range(15)]
        environment.close()
        return np.array(rewards_)
    assert np.array_equal(run(), run())


def test_holding_the_home_pose_matches_the_scripted_motion_runner(env: we.WalkEnv) -> None:
    """The batched servo with torque motors and the per-robot position actuator of sim/motions.py are one model."""
    # Arrange: the same hold in the torque-study runner
    study = mjcf.build_model(mjcf.ModelOptions("pi5"))
    home = wm.home_pose("pi5")
    row = tuple(float(home.angles.get(name, 0.0)) for name in NAMES)
    spec = motions.MotionSpec("hold home", NAMES, motions.Track((0.0,), (row,)), (home,), 0.0, 1.0)
    trace = motions.run_motion(study, spec, record=True).trace
    # Act
    env.reset()
    for _ in range(50):
        env.step(zeros(env))
    # Assert: joint positions after 1 s
    expected = np.array(row) - trace["error"][-1]
    assert env.reading().joint_pos[0] == pytest.approx(expected, abs=2e-3)


def test_episode_ends_at_the_time_limit_and_starts_again() -> None:
    environment = nominal(episode_steps=5)
    environment.reset()
    results = [environment.step(zeros(environment)) for _ in range(5)]
    environment.close()
    assert [bool(result.truncated[0]) for result in results] == [False, False, False, False, True]
    assert not results[-1].terminated.any()
    assert results[-1].actor[0, 22:35] == pytest.approx(0.0, abs=1e-9)       # at rest again after the reset


def test_a_robot_that_throws_itself_over_is_terminated_and_reset(env: we.WalkEnv) -> None:
    env.reset()
    action = zeros(env)
    action[:, [NAMES.index("l_hip_pitch"), NAMES.index("r_hip_pitch")]] = 1.0
    fell, paid = False, []
    for _ in range(400):
        result = env.step(action)
        paid.append(float(result.reward[0]))
        if result.terminated[0]:
            fell = True
            break
    assert fell and not result.truncated[0]
    assert min(paid) < -0.1                                   # lying tilted is expensive until the episode ends
    assert abs(env.reading().base_height[0] - wm.home_pose("pi5").qpos[2]) < 1e-6


def test_broken_state_ends_the_episode_with_zero_reward_and_finite_observations(env: we.WalkEnv) -> None:
    env.reset()
    env._states[0][0, 0, 5] = np.nan
    result = env.step(zeros(env))
    assert result.terminated[0] and result.reward[0] == 0.0 and not result.terminated[1]
    assert np.all(np.isfinite(result.actor)) and np.all(np.isfinite(result.critic))


def test_torque_use_stays_within_the_servo_limit_through_reversals() -> None:
    worst_use, worst_term = 0.0, 0.0
    with we.WalkEnv(we.EnvConfig(robots=32, threads=2, seed=4)) as environment:
        rng = np.random.default_rng(4)
        for _ in range(30):
            result = environment.step(rng.uniform(-0.5, 0.5, (32, 13)))
            worst_use = max(worst_use, float(environment.torque_use.max()))
            worst_term = max(worst_term, float(result.terms["torque_use"].max()))
    assert 0.99 < worst_use <= 1.0 + 1e-9                    # joints do saturate, and never read more than 100 %
    assert worst_term <= (1.0 - rewards.USE_FROM) * 13 + 1e-9


def test_thread_count_does_not_change_the_result() -> None:
    def run(threads: int) -> np.ndarray:
        with we.WalkEnv(we.EnvConfig(robots=6, threads=threads, seed=7)) as environment:
            rng = np.random.default_rng(7)
            for _ in range(12):
                environment.step(rng.uniform(-0.2, 0.2, (6, 13)))
            return environment.state
    assert np.array_equal(run(1), run(3))


def test_the_leading_foot_of_the_gait_can_be_chosen() -> None:
    clocks = []
    for lead in (0, 1):
        with we.WalkEnv(we.nominal_config(robots=1, lead=lead)) as environment:
            environment.set_command(np.array([[0.3, 0.0, 0.0]]))
            clocks.append(environment.step(np.zeros((1, 13))).actor[0, 48:52])
    assert clocks[0][0] > 0.9 and clocks[0][1] < -0.9        # left foot at phase 0, right at pi
    assert clocks[1][:2] == pytest.approx(clocks[0][1::-1])


def test_xc430_scale_lets_the_hip_roll_push_harder_than_the_xl430_limit() -> None:
    peaks = []
    for scale in (1.0, servo.XC430_STALL_RATIO):
        with we.WalkEnv(we.nominal_config(robots=1, xc430_torque_scale=scale)) as environment:
            action = np.zeros((1, 13))
            action[0, NAMES.index("l_hip_roll")] = 1.0
            environment.step(action)
            peaks.append(float(environment.torque[0, NAMES.index("l_hip_roll")]))
    assert peaks[0] == pytest.approx(0.93, abs=1e-9) and peaks[1] == pytest.approx(0.93 * 1.7 / 1.4, abs=1e-9)


def test_commands_are_drawn_inside_the_paper_ranges_with_a_share_of_zeros() -> None:
    environment = we.WalkEnv(we.EnvConfig(robots=400, threads=2, seed=1))
    command = environment.command
    environment.close()
    still = np.all(command == 0.0, axis=1)
    assert np.all(np.abs(command) <= (0.5, 0.5, 1.0))
    assert 0.04 < still.mean() < 0.18
    assert np.ptp(command[~still], axis=0) == pytest.approx((1.0, 1.0, 2.0), rel=0.1)


def test_a_new_command_comes_after_the_command_interval() -> None:
    environment = we.WalkEnv(dataclasses.replace(we.nominal_config(robots=3), command_steps=4, zero_command_share=0.0))
    first = environment.command
    for _ in range(4):
        environment.step(np.zeros((3, 13)))
    kept = environment.command
    environment.step(np.zeros((3, 13)))
    changed = environment.command
    environment.close()
    assert np.array_equal(first, kept) and not np.array_equal(kept, changed)


def test_clock_runs_only_while_a_command_above_the_deadzone_is_given(env: we.WalkEnv) -> None:
    env.reset()
    env.set_command(np.array([[0.3, 0.0, 0.0], [0.03, 0.0, 0.0]]))
    result = env.step(zeros(env))
    moving, standing = result.actor[0, 48:52], result.actor[1, 48:52]
    assert standing == pytest.approx(STANDING_CLOCK)
    assert moving[:2] == pytest.approx((math.cos(0.06 * math.pi), -math.cos(0.06 * math.pi)))   # 1.5 Hz, one step


def test_delayed_robot_moves_later_than_a_prompt_one() -> None:
    environment = nominal(robots=2)
    environment.reset()
    environment._delay[:] = (0, environment._substeps)
    action = np.full((2, 13), 0.2)
    environment.step(action)
    moved = np.abs(environment.reading().joint_pos - environment.home).max(axis=1)
    environment.close()
    assert moved[0] > 0.01 and moved[1] < 0.25 * moved[0]          # the late one only sags under its weight


def test_push_changes_the_horizontal_base_velocity_by_the_documented_amount() -> None:
    environment = nominal(robots=1, push=True)
    environment.reset()
    environment._push_every[:] = 1
    before = environment.state[0, 21:23]
    environment._push()
    kick = np.linalg.norm(environment.state[0, 21:23] - before)
    environment.close()
    assert we.PUSH_SPEED_M_S[0] <= kick <= we.PUSH_SPEED_M_S[1]


def test_randomised_robots_differ_and_leave_the_shared_model_alone() -> None:
    shared = wm.build_model("pi5")
    mass_before = shared.body_mass.copy()
    environment = we.WalkEnv(we.EnvConfig(robots=6, threads=2, seed=5))
    masses = np.array([mujoco.mj_getTotalmass(model) for model in environment._models])
    friction = np.array([model.geom_friction[model.geom("l_sole").id, 0] for model in environment._models])
    actor, _ = environment.reset()
    environment.close()
    nominal_mass = mujoco.mj_getTotalmass(shared)
    assert np.array_equal(shared.body_mass, mass_before)
    assert np.ptp(masses) > 0.01 and np.all(np.abs(masses / nominal_mass - 1.0) < 0.2)
    assert np.all((friction >= randomize.FRICTION[0]) & (friction <= randomize.FRICTION[1]))
    assert np.ptp(actor[:, 9:22], axis=0).max() > 0.01                       # joints start jittered


def test_randomised_start_stands_on_the_ground() -> None:
    environment = we.WalkEnv(we.EnvConfig(robots=8, threads=2, seed=2))
    lowest = environment.reading().corner_z.min(axis=(1, 2))
    environment.close()
    assert lowest == pytest.approx(0.0, abs=1e-6)


# --- sense ----------------------------------------------------------------------------------------------------

def _episode(robots: int, **changes: np.ndarray) -> sense.Episode:
    base = sense.Episode(np.zeros((robots, 3)), np.zeros((robots, 13)), np.full((robots, 2), math.pi),
                         np.zeros((robots, 13)), np.ones((robots, 2), dtype=bool), np.zeros((robots, 2)),
                         np.zeros(robots))
    return dataclasses.replace(base, **changes)


def test_noise_stays_inside_its_scales_and_spares_command_action_and_clock(env: we.WalkEnv) -> None:
    reading = env.reading()
    episode = _episode(2, command=np.full((2, 3), 0.2), last_action=np.full((2, 13), 0.1))
    clean = sense.actor_observation(reading, episode, env.home, None)
    noisy = sense.actor_observation(reading, episode, env.home, np.random.default_rng(0))
    difference = np.abs(noisy - clean)
    assert difference[:, :3].max() <= sense.NOISE["gyro"] and difference[:, 3:6].max() <= sense.NOISE["gravity"]
    assert difference[:, 9:22].max() <= sense.NOISE["joint_pos"]
    assert sense.NOISE["joint_pos"] < difference[:, 22:35].max() <= sense.NOISE["joint_vel"]
    assert np.array_equal(noisy[:, 6:9], clean[:, 6:9]) and np.array_equal(noisy[:, 35:], clean[:, 35:])


def test_backlash_shifts_the_joint_reading_toward_the_load(env: we.WalkEnv) -> None:
    reading = env.reading()
    torque = np.zeros((2, 13))
    torque[:, 0], torque[:, 1] = 5.0, -5.0
    loaded = sense.actor_observation(reading, _episode(2, torque=torque, backlash=np.full(2, 0.1)), env.home, None)
    free = sense.actor_observation(reading, _episode(2), env.home, None)
    assert (loaded - free)[0, 9:11] == pytest.approx((0.05, -0.05), abs=1e-6)


def test_gravity_and_heading_follow_the_imu_orientation(env: we.WalkEnv) -> None:
    # Arrange: the robot pitched 0.2 rad nose-down (about the design +X... the body's left axis) and turned 0.5 rad
    model, layout = wm.build_model("pi5"), env.layout
    data = mujoco.MjData(model)
    for angle, axis, expect in ((0.2, (1.0, 0.0, 0.0), "pitch"), (0.5, (0.0, 0.0, 1.0), "yaw")):
        quat = np.zeros(4)
        mujoco.mju_axisAngle2Quat(quat, np.array(axis), angle)
        data.qpos[:] = wm.home_pose("pi5").qpos
        data.qpos[3:7] = quat
        mujoco.mj_forward(model, data)
        state = np.zeros((1, layout.nstate))
        mujoco.mj_getState(model, data, state[0], mujoco.mjtState.mjSTATE_FULLPHYSICS)
        reading = sense.read(layout, state, data.sensordata[None, :])
        if expect == "pitch":
            assert reading.gravity[0] == pytest.approx((math.sin(0.2), 0.0, -math.cos(0.2)), abs=1e-9)
        else:
            assert reading.yaw[0] == pytest.approx(0.5 - math.pi / 2.0, abs=1e-9)   # body x is design -Y
            assert reading.gravity[0] == pytest.approx((0.0, 0.0, -1.0), abs=1e-9)


# --- servo use and randomisation --------------------------------------------------------------------------------

def test_torque_use_is_measured_against_the_limit_in_the_torque_direction() -> None:
    batch = servo.nominal(1, 3)
    use = servo.utilisation(np.array([[0.93, -0.7, 0.465]]), np.array([[1.0, 1.0, 0.0]]), batch)
    assert use == pytest.approx(np.array([[1.0, 0.5, 0.5]]))                 # accelerating, braking, at rest


def test_model_randomisation_stays_inside_its_ranges() -> None:
    model = mujoco.MjModel.from_xml_string(wm.build_mjcf("pi5"))
    base = randomize.nominal(model)
    randomize.apply(model, base, np.random.default_rng(0), mujoco.MjData(model))
    ratio = model.body_mass[1:] / base.body_mass[1:]
    others = np.delete(np.arange(1, model.nbody), base.torso - 1)
    assert np.all((ratio[others - 1] >= randomize.MASS[0]) & (ratio[others - 1] <= randomize.MASS[1]))
    loss = model.dof_frictionloss[6:] / base.dof_frictionloss[6:]
    armature = model.dof_armature[6:] / base.dof_armature[6:]
    assert np.all((loss >= randomize.FRICTION_LOSS[0]) & (loss <= randomize.FRICTION_LOSS[1]))
    assert np.all((armature >= randomize.ARMATURE[0]) & (armature <= randomize.ARMATURE[1]))
    assert rewards.DEADZONE == 0.05
