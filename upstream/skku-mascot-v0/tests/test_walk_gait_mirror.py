"""Tests of sim/walk/gait.py (gait clock and swing height) and sim/walk/mirror.py (left-right mirroring)."""
from __future__ import annotations

import math

import mujoco
import numpy as np
import pytest

from sim.walk import gait, mirror, model as wm

PEAK_M = 0.03


def test_swing_height_is_zero_at_the_ends_of_the_cycle_and_peaks_at_phase_zero() -> None:
    # Arrange / Act
    heights = gait.swing_height(np.array([-math.pi, 0.0, math.pi]), PEAK_M)
    # Assert
    assert heights == pytest.approx([0.0, PEAK_M, 0.0], abs=1e-12)


def test_swing_height_follows_the_playground_curve() -> None:
    # x = 0.25 -> B(0.5) = 0.5; x = 0.625 -> 1 - B(0.25) = 1 - 0.15625
    heights = gait.swing_height(np.array([-math.pi / 2.0, math.pi / 4.0]), 1.0)
    assert heights == pytest.approx([0.5, 0.84375])


def test_swing_height_rises_then_falls_smoothly() -> None:
    up = gait.swing_height(np.linspace(-math.pi, 0.0, 20), PEAK_M)
    down = gait.swing_height(np.linspace(0.0, math.pi, 20), PEAK_M)
    assert np.all(np.diff(up) >= 0.0) and np.all(np.diff(down) <= 0.0)
    assert up[1] - up[0] < 0.02 * PEAK_M                    # starts flat: no jump off the ground


def test_the_two_feet_are_never_both_above_half_the_peak() -> None:
    phase = gait.start_phase(np.linspace(-math.pi, math.pi, 50, endpoint=False))
    heights = gait.swing_height(phase, PEAK_M)
    assert np.all(heights.min(axis=1) <= 0.5 * PEAK_M + 1e-12)


def test_advance_wraps_into_minus_pi_to_pi_and_keeps_the_feet_half_a_cycle_apart() -> None:
    # Arrange
    phase = gait.start_phase(np.array([0.0, 1.0, 2.0]))
    # Act
    for _ in range(200):
        phase = gait.advance(phase, np.full(3, 1.5), 0.02)
    # Assert
    assert np.all(phase >= -math.pi) and np.all(phase < math.pi)
    apart = np.abs(np.angle(np.exp(1j * (phase[:, 0] - phase[:, 1]))))
    assert apart == pytest.approx(np.full(3, math.pi))


def test_one_gait_cycle_takes_one_period() -> None:
    start = gait.start_phase(np.array([0.3]))
    phase = start
    for _ in range(50):                                      # 1 s at 50 Hz with a 1 Hz gait
        phase = gait.advance(phase, np.array([1.0]), 0.02)
    assert np.exp(1j * phase) == pytest.approx(np.exp(1j * start), abs=1e-9)


def test_standing_phase_puts_both_feet_on_the_ground() -> None:
    phase = gait.standing_phase(4)
    assert gait.swing_height(phase, PEAK_M) == pytest.approx(np.zeros((4, 2)), abs=1e-12)
    assert gait.clock(phase) == pytest.approx(np.tile([-1.0, -1.0, 0.0, 0.0], (4, 1)), abs=1e-12)


def test_clock_is_cos_left_cos_right_sin_left_sin_right() -> None:
    phase = np.array([[0.0, math.pi / 2.0]])
    assert gait.clock(phase) == pytest.approx(np.array([[1.0, 0.0, 0.0, 1.0]]), abs=1e-12)


# --- mirror ---------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def model() -> mujoco.MjModel:
    return wm.build_model("pi5")


def test_mirroring_twice_gives_the_original() -> None:
    rng = np.random.default_rng(0)
    observation, action = rng.normal(size=(5, mirror.ACTOR_SIZE)), rng.normal(size=(5, 13))
    assert mirror.observation(mirror.observation(observation)) == pytest.approx(observation)
    assert mirror.action(mirror.action(action)) == pytest.approx(action)


def test_action_mirror_swaps_the_legs_and_turns_the_torso_the_other_way() -> None:
    action = np.arange(13.0)[None, :]                        # torso yaw, six left joints, six right joints
    assert mirror.action(action)[0] == pytest.approx([-0.0, 7, 8, 9, 10, 11, 12, 1, 2, 3, 4, 5, 6])


def test_observation_mirror_matches_the_physically_mirrored_robot(model: mujoco.MjModel) -> None:
    """A random state and its mirror image (x -> -x) must read mirrored joints, rates and gravity."""
    # Arrange
    rng = np.random.default_rng(1)
    layout = wm.layout(model)
    data, twin = mujoco.MjData(model), mujoco.MjData(model)
    data.qpos[:] = wm.home_pose("pi5").qpos
    data.qpos[layout.qpos] += rng.uniform(-0.3, 0.3, 13)
    quat = rng.normal(size=4)
    data.qpos[3:7] = quat / np.linalg.norm(quat)
    data.qvel[:] = rng.normal(0.0, 0.5, model.nv)
    # Act: the mirror image in the world, joint by joint
    twin.qpos[:3] = data.qpos[:3] * (-1.0, 1.0, 1.0)
    twin.qpos[3:7] = data.qpos[3:7] * (1.0, 1.0, -1.0, -1.0)
    twin.qvel[:3] = data.qvel[:3] * (-1.0, 1.0, 1.0)
    twin.qvel[3:6] = data.qvel[3:6] * (1.0, -1.0, -1.0)
    twin.qpos[layout.qpos] = mirror.action(data.qpos[layout.qpos][None, :])[0]
    twin.qvel[layout.dofs] = mirror.action(data.qvel[layout.dofs][None, :])[0]
    mujoco.mj_forward(model, data)
    mujoco.mj_forward(model, twin)
    # Assert: body-frame rates and the world's up direction seen from the IMU
    def reading(d: mujoco.MjData) -> tuple[np.ndarray, np.ndarray]:
        site = model.site(wm.IMU_SITE).id
        return d.sensordata[layout.sensor["gyro"]].copy(), d.site_xmat[site].reshape(3, 3)[2].copy()
    gyro, up = reading(data)
    twin_gyro, twin_up = reading(twin)
    assert twin_gyro == pytest.approx(gyro * mirror.AXIAL, abs=1e-9)
    assert twin_up == pytest.approx(up * mirror.POLAR, abs=1e-9)
    for side, other in (("l", "r"), ("r", "l")):
        mine = data.sensordata[layout.sensor[f"{side}_pos"]]
        theirs = twin.sensordata[layout.sensor[f"{other}_pos"]]
        assert theirs == pytest.approx(mine * (-1.0, 1.0, 1.0), abs=1e-9)


def test_observation_mirror_flips_each_block_as_documented() -> None:
    # Arrange: gyro, gravity, command, joints, joint speeds, last action, clock
    observation = np.zeros((1, mirror.ACTOR_SIZE))
    observation[0, :9] = (1, 2, 3, 4, 5, 6, 7, 8, 9)
    observation[0, 48:52] = (0.1, 0.2, 0.3, 0.4)
    # Act
    mirrored = mirror.observation(observation)[0]
    # Assert
    assert mirrored[:9] == pytest.approx((-1, 2, -3, 4, -5, 6, 7, -8, -9))
    assert mirrored[48:52] == pytest.approx((0.2, 0.1, 0.4, 0.3))
