"""Tests of sim/walk/evaluate.py: the run recorder, the figures of a run and the report files."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("torch")

from sim.walk import env as we, evaluate, ppo, train  # noqa: E402

SMALL = ppo.PPOConfig(hidden=(16,))
STEPS = 75                                   # 1.5 s


@pytest.fixture(scope="module")
def trace() -> evaluate.Trace:
    """An untrained policy (mean action near zero): it holds the home pose whatever the command."""
    commands = np.array([[0.0, 0.0, 0.0], [0.3, 0.0, 0.0]])
    return evaluate.record(ppo.Learner(SMALL, seed=0), "pi5", commands, seconds=STEPS * 0.02)


def test_record_keeps_one_row_per_control_step_and_robot(trace: evaluate.Trace) -> None:
    assert trace.qpos.shape == (STEPS, 2, 20) and trace.torque.shape == (STEPS, 2, 13)
    assert trace.sole_height.shape == (STEPS, 2, 2) and trace.alive.shape == (STEPS, 2)
    assert trace.alive.all()


def test_a_standing_robot_is_summarised_as_standing(trace: evaluate.Trace) -> None:
    run = evaluate.summarise("stand", (0.0, 0.0, 0.0), trace, 0)
    assert run.stayed_up and run.fell_at_s is None
    assert np.abs(run.mean_velocity).max() < 0.02
    assert run.smallest_sole_gap_m == pytest.approx(0.045, abs=0.003) and run.feet_kept_their_sides
    assert run.highest_sole_lift_m < 0.002
    assert set(run.peak_torque_nm) == {"torso_yaw", *evaluate.GROUPS}
    assert 0.05 < run.peak_torque_nm["knee"] < 0.93 and run.time_at_limit["knee"] == 0.0
    assert run.torque_imbalance < 0.1 and run.angle_asymmetry_rad < 0.02


def test_a_fall_is_timed_and_left_out_of_the_averages(trace: evaluate.Trace) -> None:
    # Arrange: the same recording, marked as fallen from step 60 on, with a wild torque after the fall
    alive = trace.alive.copy()
    alive[60:, 0] = False
    torque = trace.torque.copy()
    torque[60:, 0] = 9.0
    fallen = evaluate.Trace(**{**vars(trace), "alive": alive, "torque": torque})
    # Act
    run = evaluate.summarise("stand", (0.0, 0.0, 0.0), fallen, 0)
    # Assert
    assert not run.stayed_up and run.fell_at_s == pytest.approx(61 * 0.02)
    assert max(run.peak_torque_nm.values()) < 1.5


def test_an_early_fall_is_averaged_over_the_time_before_it_only(trace: evaluate.Trace) -> None:
    # Arrange: fallen from step 20 (0.4 s, inside the first second) with a wild torque afterwards
    alive = trace.alive.copy()
    alive[20:, 0] = False
    torque = trace.torque.copy()
    torque[20:, 0] = 9.0
    early = evaluate.Trace(**{**vars(trace), "alive": alive, "torque": torque})
    # Act
    run = evaluate.summarise("stand", (0.0, 0.0, 0.0), early, 0)
    # Assert
    assert run.fell_at_s == pytest.approx(21 * 0.02) and max(run.peak_torque_nm.values()) < 1.5


def test_a_fall_in_the_first_step_uses_that_step_only(trace: evaluate.Trace) -> None:
    alive = trace.alive.copy()
    alive[:, 0] = False
    torque = trace.torque.copy()
    torque[1:, 0] = 9.0
    torque[0, 0] = 0.0
    gone = evaluate.Trace(**{**vars(trace), "alive": alive, "torque": torque})
    run = evaluate.summarise("stand", (0.0, 0.0, 0.0), gone, 0)
    assert run.fell_at_s == pytest.approx(0.02)
    assert max(run.peak_torque_nm.values()) == 0.0 and run.torque_imbalance == 0.0


def test_merge_keeps_the_worse_of_the_two_leading_feet(trace: evaluate.Trace) -> None:
    up = evaluate.summarise("stand", (0.0, 0.0, 0.0), trace, 0)
    alive = trace.alive.copy()
    alive[60:, 0] = False
    down = evaluate.summarise("stand", (0.0, 0.0, 0.0), evaluate.Trace(**{**vars(trace), "alive": alive}), 0)
    merged = evaluate.merge(up, down)
    assert not merged.stayed_up and merged.fell_at_s == down.fell_at_s
    assert merged.peak_torque_nm["knee"] == max(up.peak_torque_nm["knee"], down.peak_torque_nm["knee"])
    assert merged.mean_velocity[0] == pytest.approx((up.mean_velocity[0] + down.mean_velocity[0]) / 2.0)
    assert merged.smallest_sole_gap_m == min(up.smallest_sole_gap_m, down.smallest_sole_gap_m)


def test_main_evaluates_a_checkpoint_and_refuses_another_robot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: an untrained policy saved as a pi5 checkpoint in <out>/pi5/
    folder = tmp_path / "walk" / "pi5"
    folder.mkdir(parents=True)
    train.save(folder / "checkpoint.pt", ppo.Learner(SMALL, seed=0), 4321,
               we.EnvConfig(xc430_torque_scale=1.214))
    monkeypatch.setattr(evaluate, "SECONDS", 0.4)
    report = tmp_path / "report"
    # Act
    monkeypatch.setattr("sys.argv", ["evaluate", "pi5", str(folder / "checkpoint.pt"), "--report-dir", str(report)])
    evaluate.main()
    monkeypatch.setattr("sys.argv", ["evaluate", "jetson", str(folder / "checkpoint.pt"), "--report-dir", str(report)])
    with pytest.raises(SystemExit, match="trained for pi5"):
        evaluate.main()
    # Assert
    data = json.loads((report / "walk_policy_pi5.json").read_text(encoding="utf-8"))
    stored = np.load(tmp_path / "walk" / "walk_policy_pi5_runs.npz")
    assert data["training_steps"] == 4321 and len(data["runs"]) == len(evaluate.COMMANDS)
    assert data["xc430_torque_scale"] == 1.214
    assert "at 1.214 times" in (report / "walk_policy_pi5.md").read_text(encoding="utf-8")
    assert [str(name) for name in stored["names"]] == [name for name, _ in evaluate.COMMANDS]
    assert stored["qpos"].shape[1] == len(evaluate.COMMANDS)


def test_report_files_list_every_run(trace: evaluate.Trace, tmp_path: Path) -> None:
    runs = [evaluate.summarise(name, command, trace, robot)
            for robot, (name, command) in enumerate((("stand", (0.0, 0.0, 0.0)), ("forward", (0.3, 0.0, 0.0))))]
    path = evaluate.write(runs, trace, "pi5", 1234, tmp_path, tmp_path / "runs" / "pi5_runs.npz", seconds=1.5)
    text = path.read_text(encoding="utf-8")
    data = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    stored = np.load(tmp_path / "runs" / "pi5_runs.npz")
    assert "| stand | yes |" in text and "| forward | yes |" in text and "1,234 training steps" in text
    assert data["training_steps"] == 1234 and [run["name"] for run in data["runs"]] == ["stand", "forward"]
    assert data["runs"][0]["stayed_up"] is True
    assert stored["qpos"].shape == (STEPS, 2, 20) and [str(name) for name in stored["names"]] == ["stand", "forward"]
    assert data["seconds"] == 1.5 and "two 1.5 s runs" in text


def test_commands_cover_standing_walking_sideways_and_turning() -> None:
    commands = np.array([command for _, command in evaluate.COMMANDS])
    assert np.all(np.abs(commands) <= (0.5, 0.5, 1.0))
    assert (commands == 0.0).all(axis=1).any()
    assert all((commands[:, axis] != 0.0).any() for axis in range(3))
