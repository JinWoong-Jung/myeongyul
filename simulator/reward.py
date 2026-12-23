"""M3 reward uses simulator truth only during learning."""

import numpy as np


def reward_terms_v1(env, command, velocity, reading, action, previous, terminal):
    c = env.config["reward"]
    dt = 0.02
    f = env.e.f
    trace = env.last_trace
    x = f[:, 82] - env.start[:, 0]
    yaw = env.root_yaw() - env.start_yaw
    yaw_error = np.arctan2(np.sin(yaw), np.cos(yaw))
    forward = -velocity[:, 1]
    moving = command > 0.04
    load = trace["grf"].mean(1) / (env.mass * 9.81)
    contacts = load > 0.05
    swing = (~contacts) & moving[:, None]
    foot_height = reading.foot_pos[:, :, 2]
    peak = trace["grf"].max((1, 2)) / (env.mass * 9.81)
    terms = {
        "tracking": np.exp(-(((forward - command) / 0.10) ** 2)),
        "progress": np.where(
            moving, np.clip(forward / np.maximum(command, 0.05), -1, 1), 0
        ),
        "lateral": -np.abs(velocity[:, 0]) / 0.2,
        "path": -np.minimum(np.abs(x) / 0.10, 3),
        "heading": -np.minimum(np.abs(yaw_error) / 0.35, 3),
        "upright": np.clip(-reading.gravity[:, 2], 0, 1),
        "clearance": -np.mean(
            np.maximum(0.025 - foot_height, 0) / 0.025 * swing, axis=1
        ),
        "slip": -np.mean(trace["slip"].mean(1) * contacts, axis=1),
        "action_rate": -np.square(action - previous).mean(1),
        "energy": -f[:, 26:39].sum(1),
        "saturation": -f[:, 13:26].mean(1),
        "impact": -np.maximum(peak - 1.8, 0),
        "collision": -(f[:, 81] > 0.1).astype(float),
        "termination": -terminal.astype(float),
    }
    return {k: v * c[k] * (1 if k == "termination" else dt) for k, v in terms.items()}


def reward_terms(env, command, velocity, reading, action, previous, terminal):
    if env.reward_version not in (2, 3, 4, 5, 6, 7, 8, 9, 10):
        return reward_terms_v1(
            env, command, velocity, reading, action, previous, terminal
        )

    c = getattr(env, "reward_weights", None) or env.config["reward"]
    dt = 0.02
    # Version 3 keeps the v2 terms but targets the gate criteria the v2 gait missed:
    # tighter speed tracking, longer swing per paid step (no shuffling cadence),
    # landing impact above 1.5 BW and the most saturated joint.
    v3 = env.reward_version >= 3
    # Version 4 additionally pays less for walking faster than commanded, so the policy
    # must read the speed command instead of settling on one preferred gait speed.
    v4 = env.reward_version == 4
    # Version 5 fixes the v4 overshoot term (v4 computed it from an already clipped
    # ratio, so it was always zero; kept as-is for reproducibility) and pays each
    # alternating touchdown by its step length instead of its swing time.
    v5 = env.reward_version >= 5
    # Version 6 judges speed on a stride time scale (EMA, tau 0.6 s) so that the
    # within-stride speed swing of a longer step is not punished by the concave
    # quality/tracking terms, and charges touchdowns that come faster than the
    # target cadence (v5 showed the overshoot term driving shorter, faster steps).
    # It also penalises a persistent left/right difference of the leg joint angles:
    # v4/v5 gaits drifted into a lopsided posture (both feet placed toward +x).
    v6 = env.reward_version >= 6
    # Version 7 = v6 with the v3/v4 swing-time touchdown credit restored. The v5/v6
    # squared step-length credit paid almost nothing for the first short steps, so a
    # scratch v6 run never discovered stepping and settled on standing still.
    v7 = env.reward_version >= 7
    # Version 8 adds a stance-width / leg-gap margin (v7 walked with both legs pulled
    # in, failing the geometry gate) and lets path/heading costs keep growing past
    # 30 cm / 1 rad so a large drift still has a gradient back to the line.
    v8 = env.reward_version >= 8
    drift_cap = 10.0 if v8 else 3.0
    # Version 9 changes no term list, only targets: the cadence target rises with the
    # commanded speed (v8's fixed 3.5/s pushed 0.35 m/s into long, saturating steps),
    # too-slow touchdowns are charged as well, the swing credit saturates at 60% of
    # the target step period, the stance width threshold moves to 9.5 cm (home 10.5)
    # and the balance cost includes the trunk roll rate.
    v9 = env.reward_version >= 9
    # Version 10 widens what the existing stance term covers instead of adding terms:
    # toe-in/out (hip yaw beyond 4 deg) and a crouched support knee (beyond 40 deg; home
    # 30 deg), with a 10 cm width threshold; the clearance target rises to 4 cm. v9d
    # walked with 53 deg knees, 8-12 deg toe-in and 1-1.7 cm swing clearance.
    v10 = env.reward_version >= 10
    # Optional switches (defaults keep the plain v6/v7 behaviour):
    #   speed_judge: "ema" (tau 0.6 s, default) or "smoothed" (the 0.1 s v2-v5 signal)
    #   overshoot_after_ramp: apply the overshoot penalty only once the start/restart
    #   command ramp has reached the goal speed.
    options = getattr(env, "reward_options", None)
    if options is None:
        options = env.config.get("reward_options", {})
    tracking_width = 0.05 if v3 else 0.075
    # tracking_width option: narrower speed tracking. Every added cost pulled the gait
    # 3-6 % below the command, where the 0.05 width loses only ~13 % of the term.
    tracking_width = options.get("tracking_width", tracking_width)
    step_time = 0.35 if v3 else 0.25
    impact_limit = 1.5 if v3 else 1.8
    f, trace = env.e.f, env.last_trace
    x = f[:, 82] - env.start[:, 0]
    yaw = env.root_yaw() - env.start_yaw
    yaw_error = np.arctan2(np.sin(yaw), np.cos(yaw))
    forward = -velocity[:, 1]
    env.smoothed_forward[:] = 0.8 * env.smoothed_forward + 0.2 * forward
    if v6:
        env.stride_forward[:] += (dt / 0.6) * (forward - env.stride_forward)
    judged = (
        env.stride_forward
        if v6 and options.get("speed_judge", "ema") == "ema"
        else env.smoothed_forward
    )
    moving = command > 0.04
    # Startup ramp belongs to the walking task. Give a stationary tracking reward
    # only for an explicit stop command, never for restarting a failed walking trial.
    local = (env.age - 1) * dt % 10
    standing = (env.goal <= 0.04) | (env.cycle & (local >= 7.35))
    progress = np.clip(env.smoothed_forward / np.maximum(command, 0.05), -1, 1)
    quality = np.clip(progress, 0, 1)
    if v6:
        quality = np.clip(judged / np.maximum(command, 0.05), 0, 1)
    if v4:
        quality = quality - np.clip((progress - 1) / 0.5, 0, 1)  # no-op, see v5 note
    if v5:
        # Gate tolerance is absolute (+-0.02 m/s), so the overshoot ramp is absolute too:
        # 0.02 m/s too fast costs 20% of every quality-weighted term, 0.10 m/s costs all.
        overshoot = np.maximum(judged - command, 0)
        if options.get("overshoot_after_ramp", False):
            overshoot = np.where(command >= 0.99 * env.goal, overshoot, 0.0)
        quality = quality - np.where(moving, np.clip(overshoot / 0.10, 0, 1), 0)
    tracking = np.exp(-(((judged - command) / tracking_width) ** 2))
    upright = np.clip(-reading.gravity[:, 2], 0, 1)
    tilt = np.degrees(np.arccos(upright))
    stability = np.clip((25 - tilt) / 15, 0, 1)
    contacts = trace["grf"].mean(1) / (env.mass * 9.81) > 0.05
    single_support = contacts.sum(1) == 1
    # Accumulate actual swing duration and pay only once at a real alternating touchdown.
    landing = contacts & ~env.previous_contact & (env.air_time >= 0.08)
    one_landing = landing.sum(1) == 1
    side = landing.argmax(1)
    alternate = one_landing & (env.last_landing != side) & contacts.all(1)
    env.alternating_landing[:] = alternate & moving
    if v9:
        points = np.asarray(env.config["gait_cadence_points"], dtype=float)
        period = 1.0 / np.interp(command, points[:, 0], points[:, 1])
    elif v6:
        period = 1.0 / env.config["gait_cadence_hz"]
    # Reward a real touchdown even before the policy has discovered forward locomotion.
    # Discourage using a rigid forward fall as a shortcut to high velocity reward.
    if v5 and not v7:
        # Forward distance from the trailing foot to the landing foot at touchdown.
        # Squared credit makes reward per second fall with cadence at a given speed
        # (rate ~ speed^2 / (cadence * target^2)), so short shuffling steps lose to
        # longer steps until the target length command / gait_cadence_hz is reached.
        ahead = -reading.foot_pos[:, :, 1]
        rows = np.arange(len(side))
        step_length = ahead[rows, side] - ahead[rows, 1 - side]
        target = np.maximum(command, 0.10) / env.config["gait_cadence_hz"]
        stride = np.square(np.clip(step_length / target, 0, 1))
    else:
        swing_reference = 0.6 * period if v9 else step_time
        stride = np.minimum(env.air_time.max(1) / swing_reference, 1)
    step_quality = stride * (0.35 + 0.65 * quality) * stability
    if v6:
        # v2's 4%-per-step decay made every quality-weighted term favour frequent
        # touchdowns. Hold activity at 1 for one target step period after an
        # alternating touchdown, then fade it out linearly over one more period.
        since_alternate = np.where(env.alternating_landing > 0, 0.0, env.since_alternate + dt)
        env.since_alternate[:] = since_alternate
        env.gait_activity[:] = np.clip(2 - since_alternate / period, 0, 1)
    else:
        env.gait_activity[:] = np.where(
            env.alternating_landing > 0, 1.0, 0.96 * env.gait_activity
        )
    # Linear cost for a touchdown arriving sooner than 1 / gait_cadence_hz after the
    # previous one (0 at or below the target cadence, 1 for an instant re-step).
    if v6:
        interval = env.since_landing + dt  # time since the previous touchdown
        if v9:
            # No cost within +-15% of the target period; linear outside the band.
            fast = np.clip((0.85 * period - interval) / (0.85 * period), 0, 1)
            slow = np.clip((interval - 1.15 * period) / period, 0, 1)
            quick_step = env.alternating_landing * (fast + slow)
        else:
            quick_step = env.alternating_landing * np.clip(1 - interval / period, 0, 1)
        env.since_landing_prev[:] = env.since_landing
        env.since_landing[:] = np.where(one_landing, 0.0, interval)
    else:
        quick_step = np.zeros_like(command)
    env.last_landing[one_landing] = side[one_landing]
    env.air_time[:] = np.where(contacts, 0, env.air_time + dt)
    env.previous_contact[:] = contacts
    swing_window = single_support * np.clip(1 - env.air_time.max(1) / 0.60, 0, 1)
    # Lead-leg cue (config "lead_cue"): the first swing after a (re)start keeps its
    # single-support credit only with the cued foot; the other foot is charged the
    # same amount. Without this the exploration noise picks the leading foot, both
    # choices pay alike and the deterministic policy averages them into standing still.
    lead_sign = np.ones_like(command)
    if env.lead_cue:
        env.lead_pending[:] |= standing
        cued = (env.lead < 0).astype(int)  # foot index: 0 left, 1 right
        swing_side = np.argmin(contacts, axis=1)
        begin = env.lead_pending & moving & single_support & (env.first_swing < 0)
        env.first_swing[:] = np.where(begin, swing_side, env.first_swing)
        first = env.lead_pending & (env.first_swing >= 0)
        lead_sign = np.where(first & (env.first_swing != cued), -1.0, 1.0)
        finished = first & contacts.all(1)
        env.lead[:] = np.where(finished, -env.lead, env.lead)
        env.lead_pending[:] &= ~finished
        env.first_swing[:] = np.where(finished, -1, env.first_swing)
    locomotion = stability * (0.15 + 0.85 * np.maximum(swing_window, env.gait_activity))
    locomotion *= ~terminal
    walking_quality = quality * locomotion
    foot_height = reading.foot_pos[:, :, 2]
    swing = (~contacts) & moving[:, None]
    peak = trace["grf"].max((1, 2)) / (env.mass * 9.81)
    drop = np.maximum(0, env.plant.db["start"][2] - reading.base_height) / 0.05
    saturation = f[:, 13:26]
    lift = 0.04 if v10 else 0.025
    if v8:
        # Lateral foot spacing along the robot's left axis (home stance: 10.5 cm) and the
        # minimum clearance of the 25 self-collision sensor pairs (gate: >= -0.05 mm).
        heading = env.root_yaw()
        d = reading.foot_pos[:, 0, :2] - reading.foot_pos[:, 1, :2]
        width = d[:, 0] * np.cos(heading) + d[:, 1] * np.sin(heading)
        narrow = np.clip(((0.10 if v10 else 0.095 if v9 else 0.08) - width) / 0.03, 0, 1)
        tight = np.clip((0.004 - f[:, 80]) / 0.004, 0, 1)
        stance_cost = narrow + tight
        # wide_threshold option: feet wider than this (m) cost like "narrow" does. The
        # v11/v12 gaits stood 11-12 cm wide (home 10.5) and rocked +-8 deg to shift weight.
        if options.get("wide_threshold"):
            stance_cost = stance_cost + np.clip((width - options["wide_threshold"]) / 0.03, 0, 1)
        if v10:
            # Joint order: torso_yaw, L hip yaw/roll/pitch, knee, ankle pitch/roll, R ...
            # Mirror signs are +1, so the same value means the same toe direction.
            hip_yaw = reading.joint_pos[:, [1, 7]]
            knee = reading.joint_pos[:, [4, 10]]
            # toe_cap (default 1): v10i-v11a planted the last decelerating steps 14-16 deg
            # toe-in, past the 12.6 deg cap, so the stop pose stayed pigeon-toed.
            toe_cap = options.get("toe_cap", 1.0)
            toe = np.mean(np.clip((np.abs(hip_yaw) - 0.07) / 0.15, 0, toe_cap), axis=1)
            crouch = np.sum(np.clip((knee - 0.70) / 0.35, 0, 1) * contacts, axis=1) / np.maximum(
                contacts.sum(1), 1
            )
            stance_cost = stance_cost + toe + crouch
        home_weight = options.get("stand_home_weight", 0.0)
        if home_weight:
            # Stand in the reset (home) pose while stopped: a deterministic policy starts
            # walking reliably from home, but not from its own crouched, staggered stop
            # pose. Per joint: free within 0.05 rad, 1 at 0.25 rad, linear up to
            # stand_home_cap (default 1 = v10h; v10h's knees sat past the cap with no
            # gradient back toward home); joint mean.
            deviation = np.abs(reading.joint_pos - env.e.home)
            cap = options.get("stand_home_cap", 1.0)
            per_joint = np.clip((deviation - 0.05) / 0.20, 0, cap)
            # stand_home_yaw (default 1) scales the hip-yaw joints: v11c stood 16-18 deg
            # toe-in and leaned on that pose for balance despite the toe/home costs.
            per_joint[:, [1, 7]] *= options.get("stand_home_yaw", 1.0)
            off_home = np.mean(per_joint, axis=1)
            stance_cost = stance_cost + home_weight * off_home * standing
    if v6:
        # Joint order: torso_yaw, left hip yaw/roll/pitch, knee, ankle pitch/roll, right ...
        # A symmetric gait alternates within a stride, so the 1 s average difference ~ 0.
        lr = reading.joint_pos[:, 1:7] - reading.joint_pos[:, 7:13]
        env.symmetry_ema[:] += (dt / 1.0) * (lr - env.symmetry_ema)
        asymmetry = np.mean(np.minimum(np.square(env.symmetry_ema / 0.10), 4.0), axis=1)
        if options.get("step_symmetry", False):
            # Left/right step-length balance (stop/restart training drifted into a limp: one
            # step 20-50 % shorter). At each alternating touchdown in steady walking, the
            # forward distance from the trailing to the landing foot updates that side's
            # EMA (~5 steps); the relative difference costs (diff/10 %)^2, capped at 4.
            steady = alternate & moving & (command >= 0.9 * env.goal)
            yaw_now = env.root_yaw()
            fwd = np.column_stack((np.sin(yaw_now), -np.cos(yaw_now)))
            rows = np.arange(len(side))
            gap = reading.foot_pos[rows, side, :2] - reading.foot_pos[rows, 1 - side, :2]
            length = np.sum(gap * fwd, axis=1)
            for k in (0, 1):
                hit = steady & (side == k)
                first = hit & (env.step_length_ema[:, k] == 0)
                env.step_length_ema[first, k] = length[first]
                upd = hit & ~first
                env.step_length_ema[upd, k] += 0.2 * (length[upd] - env.step_length_ema[upd, k])
            both = (env.step_length_ema > 0).all(1) & moving
            mean_step = np.maximum(env.step_length_ema.mean(1), 0.02)
            diff = np.abs(env.step_length_ema[:, 0] - env.step_length_ema[:, 1]) / mean_step
            # "linear": min(diff/10 %, 6) keeps a gradient up to 60 % (the squared form is
            # flat past 20 %, where v11c's 0.20-0.30 m/s gaits sat at 20-56 %).
            if options["step_symmetry"] == "linear":
                step_cost = np.minimum(diff / 0.10, 6.0)
            else:
                step_cost = np.minimum(np.square(diff / 0.10), 4.0)
            asymmetry = asymmetry + np.where(both, step_cost, 0.0)
            if options.get("step_time_symmetry", False):
                # Same for the step time (time from the previous touchdown to this
                # alternating touchdown): slow walks kept a 20 ms left/right timing gap.
                step_time_now = env.since_landing_prev + dt
                for k in (0, 1):
                    hit = steady & (side == k)
                    first = hit & (env.step_time_ema[:, k] == 0)
                    env.step_time_ema[first, k] = step_time_now[first]
                    upd = hit & ~first
                    env.step_time_ema[upd, k] += 0.2 * (step_time_now[upd] - env.step_time_ema[upd, k])
                both_t = (env.step_time_ema > 0).all(1) & moving
                mean_t = np.maximum(env.step_time_ema.mean(1), 0.05)
                diff_t = np.abs(env.step_time_ema[:, 0] - env.step_time_ema[:, 1]) / mean_t
                asymmetry = asymmetry + np.where(both_t, np.minimum(diff_t / 0.10, 6.0), 0.0)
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
        "balance": -(
            np.square(tilt / 20)
            + np.square(drop)
            + (np.minimum(np.square(reading.gyro[:, 0] / 1.5), 4.0) if v9 else 0.0)
            # roll_weight option: trunk roll angle itself (body-frame lateral gravity;
            # 0.10 ~ 5.7 deg). v11 gaits rock about +-8 deg and the roll-rate cost alone
            # (even doubled) did not reduce it.
            + options.get("roll_weight", 0.0)
            * np.minimum(np.square(reading.gravity[:, 1] / 0.10), 4.0)
            # roll_steady: charge the roll angle only in steady walking; starting from a
            # stop needs a lateral weight shift and a strong roll cost broke restarts.
            * np.where(
                options.get("roll_steady", False),
                moving & (command >= 0.99 * env.goal),
                True,
            )
        ),
        "single_support": lead_sign
        * swing_window
        * moving
        * stability
        * (0.3 + 0.7 * quality),
        "alternating_step": env.alternating_landing * step_quality,
        **({"cadence": -quick_step, "symmetry": -asymmetry} if v6 else {}),
        **({"stance": -stance_cost} if v8 else {}),
        "flight": -(~contacts.any(1)).astype(float),
        "clearance": -np.mean(
            np.maximum(lift - foot_height, 0) / lift * swing, axis=1
        ),
        "slip": -np.mean(trace["slip"].mean(1) * contacts, axis=1),
        "action_rate": -np.square(action - previous).mean(1),
        "energy": -f[:, 26:39].sum(1),
        "saturation": -(
            0.25 * saturation.mean(1) + 0.75 * saturation.max(1)
            if v3
            else 0.5 * saturation.mean(1) + 0.5 * saturation.max(1)
        ),
        "impact": -np.maximum(peak - impact_limit, 0),
        "collision": -(f[:, 81] > 0.1).astype(float),
        "termination": -terminal.astype(float),
    }
    return {
        k: v * c[k] * (1 if k in ("termination", "alternating_step", "cadence") else dt)
        for k, v in terms.items()
    }
