"""M3 walking reward (simulator truth, training only).

One reward definition (config "reward_version": 10). The v1-v9 variants and the unused
experiment switches were removed on 2026-12-23; the code before that cleanup is kept in
myeongyul_runs/code_snapshot_before_reward_cleanup/ for reproducing old runs.

Weights come from env.reward_weights (config "reward" + stage "reward" overrides) and
options from env.reward_options (config "reward_options" + stage overrides). Options:

    tracking_width      speed tracking Gaussian width, m/s (default 0.05)
    stand_home_weight   cost of leaving the reset pose while stopped (default 0 = off)
    stand_home_cap      per-joint cap of that cost (default 1)
    stand_home_yaw      extra factor on the hip-yaw joints of that cost (default 1)
    toe_cap             cap of the toe-in/out stance cost (default 1)
    wide_threshold      stance width (m) above which a width cost starts (default off)
    step_symmetry       left/right step length cost: False, True (squared) or "linear"
    step_time_symmetry  left/right step time cost, needs step_symmetry (default False)
    roll_weight         trunk roll angle cost added to "balance" (default 0)
    roll_steady         charge the roll angle only in steady walking (default False)
    saturation_barrier  per-joint saturation EMA threshold above which a squared cost is
                        added to the saturation term (default off)
    saturation_joint_weights  13 per-joint factors on the saturation cost, action order
                        (0 torso yaw, 1-6 left hip yaw/roll/pitch, knee, ankle pitch/roll,
                        7-12 right); default off = all 1

Legacy keys accepted only with their fixed value: speed_judge "smoothed",
overshoot_after_ramp true.

The functions below update per-environment gait state on env (contact history, EMAs);
their call order inside reward_terms matters and must not change.
"""

import numpy as np

DT = 0.02
# Terms paid once per event instead of per second.
EVENT_TERMS = ("termination", "alternating_step", "cadence")


def _speed(env, command, velocity, options):
    """Speed judgement: 0.1 s smoothed forward speed against the command."""
    forward = -velocity[:, 1]
    env.smoothed_forward[:] = 0.8 * env.smoothed_forward + 0.2 * forward
    judged = env.smoothed_forward
    moving = command > 0.04
    # Startup ramp belongs to the walking task. Give a stationary tracking reward only
    # for an explicit stop command, never for restarting a failed walking trial.
    local = (env.age - 1) * DT % 10
    standing = (env.goal <= 0.04) | (env.cycle & (local >= 7.35))
    progress = np.clip(judged / np.maximum(command, 0.05), -1, 1)
    quality = np.clip(judged / np.maximum(command, 0.05), 0, 1)
    # Overshoot (after the start/restart ramp reached the goal): the gate tolerance is
    # absolute (+-0.02 m/s), so 0.02 m/s too fast costs 20 % of every quality-weighted
    # term and 0.10 m/s costs all of it.
    overshoot = np.maximum(judged - command, 0)
    overshoot = np.where(command >= 0.99 * env.goal, overshoot, 0.0)
    quality = quality - np.where(moving, np.clip(overshoot / 0.10, 0, 1), 0)
    width = options.get("tracking_width", 0.05)
    tracking = np.exp(-(((judged - command) / width) ** 2))
    return moving, standing, progress, quality, tracking


def _gait_events(env, command, contacts, moving, quality, stability):
    """Touchdown bookkeeping, swing credit and the cadence cost."""
    single_support = contacts.sum(1) == 1
    # Pay only once at a real alternating touchdown after an actual swing.
    landing = contacts & ~env.previous_contact & (env.air_time >= 0.08)
    one_landing = landing.sum(1) == 1
    side = landing.argmax(1)
    alternate = one_landing & (env.last_landing != side) & contacts.all(1)
    env.alternating_landing[:] = alternate & moving
    # Target step period rises with the commanded speed (gait_cadence_points).
    points = np.asarray(env.config["gait_cadence_points"], dtype=float)
    period = 1.0 / np.interp(command, points[:, 0], points[:, 1])
    # Swing-time touchdown credit, saturating at 60 % of the target step period.
    stride = np.minimum(env.air_time.max(1) / (0.6 * period), 1)
    step_quality = stride * (0.35 + 0.65 * quality) * stability
    # Gait activity: 1 for one target period after an alternating touchdown, then fades
    # out linearly over one more period (a per-step decay favoured frequent touchdowns).
    since_alternate = np.where(env.alternating_landing > 0, 0.0, env.since_alternate + DT)
    env.since_alternate[:] = since_alternate
    env.gait_activity[:] = np.clip(2 - since_alternate / period, 0, 1)
    # Cadence: no cost within +-15 % of the target period, linear outside the band.
    interval = env.since_landing + DT  # time since the previous touchdown
    fast = np.clip((0.85 * period - interval) / (0.85 * period), 0, 1)
    slow = np.clip((interval - 1.15 * period) / period, 0, 1)
    quick_step = env.alternating_landing * (fast + slow)
    env.since_landing_prev[:] = env.since_landing
    env.since_landing[:] = np.where(one_landing, 0.0, interval)
    env.last_landing[one_landing] = side[one_landing]
    env.air_time[:] = np.where(contacts, 0, env.air_time + DT)
    env.previous_contact[:] = contacts
    swing_window = single_support * np.clip(1 - env.air_time.max(1) / 0.60, 0, 1)
    return dict(
        alternate=alternate,
        side=side,
        step_quality=step_quality,
        quick_step=quick_step,
        swing_window=swing_window,
    )


def _stance_cost(env, reading, contacts, standing, options):
    """Stance width, self-collision margin, toe angle, crouch and stop pose."""
    f = env.e.f
    # Lateral foot spacing along the robot's left axis (home stance 10.5 cm) and the
    # minimum clearance of the 25 self-collision sensor pairs (gate: >= -0.05 mm).
    heading = env.root_yaw()
    d = reading.foot_pos[:, 0, :2] - reading.foot_pos[:, 1, :2]
    width = d[:, 0] * np.cos(heading) + d[:, 1] * np.sin(heading)
    narrow = np.clip((0.10 - width) / 0.03, 0, 1)
    tight = np.clip((0.004 - f[:, 80]) / 0.004, 0, 1)
    cost = narrow + tight
    # wide_threshold: v11/v12 gaits stood 11-12 cm wide and rocked to shift weight.
    if options.get("wide_threshold"):
        cost = cost + np.clip((width - options["wide_threshold"]) / 0.03, 0, 1)
    # Joint order: torso_yaw, L hip yaw/roll/pitch, knee, ankle pitch/roll, R ...
    # Mirror signs are +1, so the same value means the same toe direction.
    hip_yaw = reading.joint_pos[:, [1, 7]]
    knee = reading.joint_pos[:, [4, 10]]
    # Toe-in/out beyond 4 deg; toe_cap lets a large toe angle keep its gradient.
    toe_cap = options.get("toe_cap", 1.0)
    toe = np.mean(np.clip((np.abs(hip_yaw) - 0.07) / 0.15, 0, toe_cap), axis=1)
    # Crouched support knee beyond 40 deg (home 30 deg).
    crouch = np.sum(np.clip((knee - 0.70) / 0.35, 0, 1) * contacts, axis=1) / np.maximum(
        contacts.sum(1), 1
    )
    cost = cost + toe + crouch
    home_weight = options.get("stand_home_weight", 0.0)
    if home_weight:
        # Stand in the reset (home) pose while stopped: a deterministic policy restarts
        # reliably from home, not from its own crouched, staggered stop pose. Per joint:
        # free within 0.05 rad, 1 at 0.25 rad, linear up to stand_home_cap; joint mean.
        deviation = np.abs(reading.joint_pos - env.e.home)
        cap = options.get("stand_home_cap", 1.0)
        per_joint = np.clip((deviation - 0.05) / 0.20, 0, cap)
        per_joint[:, [1, 7]] *= options.get("stand_home_yaw", 1.0)
        off_home = np.mean(per_joint, axis=1)
        cost = cost + home_weight * off_home * standing
    return cost


def _side_ema(ema, value, steady, side):
    """Per-side EMA (0.2 per steady alternating touchdown); 0 means not yet seen."""
    for k in (0, 1):
        hit = steady & (side == k)
        first = hit & (ema[:, k] == 0)
        ema[first, k] = value[first]
        upd = hit & ~first
        ema[upd, k] += 0.2 * (value[upd] - ema[upd, k])


def _symmetry_cost(env, reading, command, moving, gait, options):
    """Left/right joint posture balance, plus optional step length/time balance."""
    # A symmetric gait alternates within a stride, so the 1 s average difference ~ 0.
    lr = reading.joint_pos[:, 1:7] - reading.joint_pos[:, 7:13]
    env.symmetry_ema[:] += (DT / 1.0) * (lr - env.symmetry_ema)
    cost = np.mean(np.minimum(np.square(env.symmetry_ema / 0.10), 4.0), axis=1)
    mode = options.get("step_symmetry", False)
    if not mode:
        return cost
    # Step length per side, updated at each alternating touchdown in steady walking
    # (stop/restart training drifted into a limp with one step 20-50 % shorter).
    alternate, side = gait["alternate"], gait["side"]
    steady = alternate & moving & (command >= 0.9 * env.goal)
    yaw = env.root_yaw()
    fwd = np.column_stack((np.sin(yaw), -np.cos(yaw)))
    rows = np.arange(len(side))
    gap = reading.foot_pos[rows, side, :2] - reading.foot_pos[rows, 1 - side, :2]
    _side_ema(env.step_length_ema, np.sum(gap * fwd, axis=1), steady, side)
    both = (env.step_length_ema > 0).all(1) & moving
    mean_step = np.maximum(env.step_length_ema.mean(1), 0.02)
    diff = np.abs(env.step_length_ema[:, 0] - env.step_length_ema[:, 1]) / mean_step
    # "linear" keeps a gradient up to a 60 % difference; the squared form is flat past 20 %.
    if mode == "linear":
        step_cost = np.minimum(diff / 0.10, 6.0)
    else:
        step_cost = np.minimum(np.square(diff / 0.10), 4.0)
    cost = cost + np.where(both, step_cost, 0.0)
    if options.get("step_time_symmetry", False):
        # Time from the previous touchdown to this alternating touchdown, per side.
        _side_ema(env.step_time_ema, env.since_landing_prev + DT, steady, side)
        both_t = (env.step_time_ema > 0).all(1) & moving
        mean_t = np.maximum(env.step_time_ema.mean(1), 0.05)
        diff_t = np.abs(env.step_time_ema[:, 0] - env.step_time_ema[:, 1]) / mean_t
        cost = cost + np.where(both_t, np.minimum(diff_t / 0.10, 6.0), 0.0)
    return cost


def _balance_cost(env, reading, command, moving, tilt, options):
    """Tilt, height drop, roll rate and the optional roll angle cost."""
    drop = np.maximum(0, env.plant.db["start"][2] - reading.base_height) / 0.05
    cost = (
        np.square(tilt / 20)
        + np.square(drop)
        + np.minimum(np.square(reading.gyro[:, 0] / 1.5), 4.0)
        # roll_weight: body-frame lateral gravity, 0.10 ~ 5.7 deg. roll_steady charges it
        # only in steady walking: a restart needs a lateral weight shift.
        + options.get("roll_weight", 0.0)
        * np.minimum(np.square(reading.gravity[:, 1] / 0.10), 4.0)
        * np.where(
            options.get("roll_steady", False),
            moving & (command >= 0.99 * env.goal),
            True,
        )
    )
    return cost


def _saturation_barrier(env, saturation, options):
    """saturation_barrier (threshold, e.g. 0.15): per-joint saturation EMA (tau 2 s) and a
    cost ((ema - threshold) / 0.10)^2 summed over joints above the threshold. The gate judges
    the per-joint mean over a walk (<= 20 %); every fine-tune drifted past it at 0.40 m/s and
    under the weak-drive profile while the linear cost hardly changed."""
    threshold = options.get("saturation_barrier")
    if not threshold:
        return 0.0
    env.saturation_ema[:] += (DT / 2.0) * (saturation - env.saturation_ema)
    excess = np.maximum(env.saturation_ema - threshold, 0) / 0.10
    return np.sum(np.square(excess), axis=1)


def reward_terms(env, command, velocity, reading, action, previous, terminal):
    c = env.reward_weights
    options = env.reward_options
    f, trace = env.e.f, env.last_trace
    x = f[:, 82] - env.start[:, 0]
    yaw = env.root_yaw() - env.start_yaw
    yaw_error = np.arctan2(np.sin(yaw), np.cos(yaw))
    moving, standing, progress, quality, tracking = _speed(env, command, velocity, options)
    upright = np.clip(-reading.gravity[:, 2], 0, 1)
    tilt = np.degrees(np.arccos(upright))
    stability = np.clip((25 - tilt) / 15, 0, 1)
    contacts = trace["grf"].mean(1) / (env.mass * 9.81) > 0.05
    gait =_gait_events(env, command, contacts, moving, quality, stability)
    swing_window = gait["swing_window"]
    locomotion = stability * (0.15 + 0.85 * np.maximum(swing_window, env.gait_activity))
    locomotion *= ~terminal
    walking_quality = quality * locomotion
    foot_height = reading.foot_pos[:, :, 2]
    swing = (~contacts) & moving[:, None]
    peak = trace["grf"].max((1, 2)) / (env.mass * 9.81)
    saturation = f[:, 13:26]  # per joint, same order as the actions (0 = torso yaw)
    joint_weights = options.get("saturation_joint_weights")
    if joint_weights is not None:
        # A weak motor (torso yaw XL430) saturates first at 0.40 m/s: weight it higher so the
        # mean and the max-joint parts of the cost both see it.
        saturation = saturation * np.asarray(joint_weights, dtype=float)
    lift = 0.04
    stance_cost = _stance_cost(env, reading, contacts, standing, options)
    asymmetry = _symmetry_cost(env, reading, command, moving, gait, options)
    drift_cap = 10.0
    terms = {
        "tracking": tracking
        * np.where(standing, 1.0, np.where(moving, walking_quality, 0.0)),
        "progress": np.where(moving, np.minimum(progress, 0) + walking_quality, 0),
        "stall": -np.where(moving, 1 - walking_quality, 0),
        "lateral": -np.abs(velocity[:, 0]) / 0.2,
        "path": -np.minimum(np.abs(x) / 0.10, drift_cap),
        "heading": -np.minimum(np.abs(yaw_error) / 0.35, drift_cap),
        "upright": upright
        * np.where(standing, 1.0, 0.2 + 0.8 * np.where(moving, walking_quality, 0)),
        "balance": -_balance_cost(env, reading, command, moving, tilt, options),
        "single_support": swing_window
        * moving
        * stability
        * (0.3 + 0.7 * quality),
        "alternating_step": env.alternating_landing * gait["step_quality"],
        "cadence": -gait["quick_step"],
        "symmetry": -asymmetry,
        "stance": -stance_cost,
        "flight": -(~contacts.any(1)).astype(float),
        "clearance": -np.mean(np.maximum(lift - foot_height, 0) / lift * swing, axis=1),
        "slip": -np.mean(trace["slip"].mean(1) * contacts, axis=1),
        "action_rate": -np.square(action - previous).mean(1),
        "energy": -f[:, 26:39].sum(1),
        "saturation": -(0.25 * saturation.mean(1) + 0.75 * saturation.max(1))
        - _saturation_barrier(env, f[:, 13:26], options),
        "impact": -np.maximum(peak - 1.5, 0),
        "collision": -(f[:, 81] > 0.1).astype(float),
        "termination": -terminal.astype(float),
    }
    return {k: v * c[k] * (1 if k in EVENT_TERMS else DT) for k, v in terms.items()}
