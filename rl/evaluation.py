"""Deterministic seeded evaluation using the same direct M3 control path as training."""

import csv
import json
from pathlib import Path
import shutil
import subprocess
import numpy as np
import torch
from simulator.m3_env import M3Env


def evaluate(target, config, actor, speed, mode, profiles, seeds, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    (out / "traces").mkdir()
    seconds = 36 if mode == "cycle" else 20
    results = []
    for profile in profiles:
        for seed in seeds:
            c = dict(
                config,
                environments=2,
                episode_steps=seconds * 50,
                evaluation_profiles=[profile],
            )
            env = M3Env(target, c, int(seed), evaluation=True)
            env.set_stage(
                dict(
                    speeds=[speed],
                    profiles=[profile],
                    cycle_probability=float(mode == "cycle"),
                )
            )
            env.reset()
            alive = np.ones(2, bool)
            records = [[], []]
            for _ in range(c["episode_steps"]):
                obs, _ = env.observations()
                with torch.inference_mode():
                    action = (
                        actor(
                            torch.as_tensor(obs, device=next(actor.parameters()).device)
                        )
                        .cpu()
                        .numpy()
                    )
                _, _, terminal, timeout, _, info = env.step(action)
                for i in np.flatnonzero(alive):
                    records[i].append(
                        {
                            k: np.array(info[k][i], copy=True)
                            for k in (
                                "pose",
                                "com",
                                "tilt",
                                "speed",
                                "grf",
                                "saturation",
                                "gap",
                                "hit",
                                "rom",
                                "status",
                                "command",
                                "terminal",
                            )
                        }
                    )
                alive &= ~(terminal | timeout)
                if not alive.any():
                    break
            for i, record in enumerate(records):
                trace = {k: np.stack([r[k] for r in record]) for k in record[0]}
                name = f"{profile}_{seed}_{i}"
                np.savez_compressed(out / "traces" / f"{name}.npz", **trace)
                row = score(trace, speed, mode, seconds, env.mass)
                results.append(
                    dict(id=name, seed=int(seed), trial=i, profile=profile, **row)
                )
    with (out / "metrics.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    summary = dict(
        speed=speed,
        mode=mode,
        passed=sum(r["passed"] for r in results),
        trials=len(results),
        rows=results,
    )
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False))
    return summary


def score(t, speed, mode, seconds, mass):
    n = len(t["pose"])
    complete = n == seconds * 50 and not t["terminal"][-1]
    start = 150 if n > 155 else 0
    com = t["com"]
    xy = com[-1, :2] - com[start, :2]
    actual = float(-xy[1] / max(0.02, (n - start - 1) * 0.02))
    lateral = float(np.max(np.abs(com[:, 0])))
    course = float(np.degrees(np.arctan2(xy[0], -xy[1])))
    tilt = float(t["tilt"].max())
    tilt_rms = float(np.sqrt(np.mean(t["tilt"][start:] ** 2)))
    sat = float(t["saturation"][start:].mean(0).max() * 100)
    grf = t["grf"].reshape(-1, 2) / (mass * 9.81)
    peaks = []
    late = []
    landing_events = []
    for side in range(2):
        active = grf[:, side] >= 0.05
        edges = np.diff(np.r_[False, active, False].astype(int))
        events = []
        for a, b in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)):
            if b - a < 20:
                continue
            if events and a - events[-1][1] < 20:
                events[-1] = (events[-1][0], b)
            else:
                events.append((a, b))
        for a, b in events:
            if not a:
                continue
            peak = float(grf[a : min(a + 15, b), side].max())
            peaks.append(peak)
            landing_events.append((a, side))
            if a >= 1500 and (mode != "cycle" or a % 5000 < 3000):
                late.append(peak)
    landing_events.sort()
    alternating_landings = sum(
        a[1] != b[1] for a, b in zip(landing_events, landing_events[1:])
    )
    double_support_pct = 100 * float(np.mean((grf >= 0.05).all(1)))
    # Gait-quality monitoring (not a pass criterion): touchdowns after the 3 s start window.
    steps = [(a, s) for a, s in landing_events if a >= start * 10]
    step_times = np.diff([a for a, _ in steps]) / 500.0
    walked = max(0.02, (n - start - 1) * 0.02)
    cadence = len(steps) / walked
    side_times = [
        step_times[[s == k for _, s in steps[1:]]] for k in (0, 1)
    ] if len(step_times) else []
    gait = dict(
        cadence_hz=float(cadence),
        step_length_cm=float(100 * actual / cadence) if cadence else None,
        step_time_cv_pct=float(100 * step_times.std() / step_times.mean())
        if len(step_times) > 1
        else None,
        step_lr_asymmetry_pct=float(
            100
            * abs(side_times[0].mean() - side_times[1].mean())
            / np.mean([side_times[0].mean(), side_times[1].mean()])
        )
        if len(side_times) == 2 and all(len(t) for t in side_times)
        else None,
    )
    p95 = float(np.percentile(peaks, 95)) if peaks else None
    impact = float(np.percentile(late, 95)) if late else None
    geom = t["gap"].min() >= -0.00005 and t["hit"].max() <= 0.1 and t["rom"].max() <= 2
    safety = (
        complete
        and geom
        and p95 is not None
        and p95 <= 1.8
        and (mode == "cycle" or (impact is not None and impact <= 1.8))
    )
    if mode == "std":
        passed = (
            safety
            and lateral <= 0.1
            and tilt <= 20
            and tilt_rms <= 12
            and sat <= 20
            and abs(course) <= 5
            and abs(actual - speed) <= 0.02
            and len(late) >= seconds
        )
        stop_max = None
        segment_speeds = []
    else:
        segment_speeds = []
        stops = []
        directions = []
        saturations = []
        for i in range(4):
            a = i * 500 + 150
            b = i * 500 + 299
            if n > b:
                d = com[b, :2] - com[a, :2]
                segment_speeds.append(float(-d[1] / 2.98))
                directions.append(float(np.degrees(np.arctan2(d[0], -d[1]))))
                saturations.append(
                    float(t["saturation"][a : b + 1].mean(0).max() * 100)
                )
            if i < 3 and n > i * 500 + 499:
                stops.append(
                    float(
                        np.linalg.norm(com[i * 500 + 499, :2] - com[i * 500 + 400, :2])
                    )
                )
        stop_max = max(stops) if stops else None
        if segment_speeds:
            actual = float(np.mean(segment_speeds))
        passed = (
            safety
            and lateral <= 0.1
            and tilt <= 20
            and tilt_rms <= 12
            and len(segment_speeds) == 4
            and len(stops) == 3
            and stop_max <= 0.03
            and all(abs(v - speed) <= 0.02 for v in segment_speeds)
            and all(abs(v) <= 5 for v in directions)
            and all(v <= 20 for v in saturations)
        )
    return dict(
        duration=n * 0.02,
        complete=bool(complete),
        passed=bool(passed),
        actual_m_s=actual,
        max_lateral_m=lateral,
        course_deg=course,
        max_tilt_deg=tilt,
        rms_tilt_deg=tilt_rms,
        max_saturation_pct=sat,
        impact_p95_bw=impact,
        whole_impact_p95_bw=p95,
        landings=len(late),
        total_landings=len(landing_events),
        alternating_landings=alternating_landings,
        double_support_pct=double_support_pct,
        geometry_ok=bool(geom),
        stop_max_m=stop_max,
        segment_speeds=segment_speeds,
        **gait,
    )


def rank(summary):
    rows = summary["rows"]
    speed = summary["speed"]
    cost = np.mean(
        [
            abs(r["actual_m_s"] - speed) / 0.02
            + r["max_lateral_m"] / 0.1
            + r["max_tilt_deg"] / 20
            + max(0, 20 - r["duration"])
            for r in rows
        ]
    )
    return summary["passed"], sum(r["complete"] for r in rows), -float(cost)


def gait_rank(summary):
    """Prefer sustained progress over motionless survival among non-passing candidates."""
    rows = summary["rows"]
    speed = summary["speed"]
    seconds = 36 if summary["mode"] == "cycle" else 20
    useful_progress = np.mean(
        [
            min(r["duration"] / seconds, 1)
            * np.clip(r["actual_m_s"] / speed, 0, 1)
            * np.exp(-((r["course_deg"] / 30) ** 2))
            * min(1.0, r["alternating_landings"] / max(r["duration"], 0.02))
            for r in rows
        ]
    )
    original = rank(summary)
    return original[0], float(useful_progress), original[1], original[2]


def criteria_rank(summary):
    """Version 3: count satisfied gate criteria so saturation and impact also decide best."""
    rows = summary["rows"]
    speed = summary["speed"]

    def met(r):
        impact = r["impact_p95_bw"] if r["impact_p95_bw"] is not None else 9.0
        whole = r["whole_impact_p95_bw"] if r["whole_impact_p95_bw"] is not None else 9.0
        return [
            r["complete"],
            r["geometry_ok"],
            max(impact, whole) <= 1.8,
            r["max_lateral_m"] <= 0.1,
            r["max_tilt_deg"] <= 20 and r["rms_tilt_deg"] <= 12,
            r["max_saturation_pct"] <= 20,
            abs(r["course_deg"]) <= 5,
            abs(r["actual_m_s"] - speed) <= 0.02,
        ]

    satisfied = np.mean([np.mean(met(r)) for r in rows])
    cost = np.mean(
        [
            abs(r["actual_m_s"] - speed) / 0.02
            + r["max_lateral_m"] / 0.1
            + r["max_tilt_deg"] / 20
            + max(0, 20 - r["duration"])
            + max(0, r["max_saturation_pct"] - 20) / 10
            + max(0, (r["whole_impact_p95_bw"] or 9.0) - 1.8) / 0.2
            for r in rows
        ]
    )
    return summary["passed"], float(satisfied), gait_rank(summary)[1], -float(cost)


# Video-only floor look per ground surface (the physics model is not changed):
# (checker colour 1, checker colour 2, label). Other profiles use the default floor.
FLOOR_LOOK = {
    "nominal": ((0.58, 0.62, 0.68), (0.50, 0.54, 0.60), "default floor"),
    "wood": ((0.72, 0.52, 0.32), (0.62, 0.43, 0.25), "wood"),
    "marble": ((1.0, 1.0, 0.98), (0.90, 0.88, 0.84), "marble"),
    "grass": ((0.42, 0.66, 0.30), (0.35, 0.57, 0.24), "grass"),
    "grass_rough": ((0.38, 0.58, 0.26), (0.30, 0.48, 0.20), "rough grass"),
    "slippery": ((0.78, 0.88, 0.95), (0.68, 0.80, 0.90), "slippery floor"),
}


def video_model(target, profile, arm_mass=None):
    """Render copy of the M3 model: bright sky, large floor with a 0.25 m checker whose
    colour shows the ground surface of the trial."""
    import mujoco

    spec = mujoco.MjSpec.from_file(str(Path(target) / "Models/M3.xml"))
    if isinstance(arm_mass, str):
        from simulator.m3_env import apply_arm_cad

        apply_arm_cad(spec, arm_mass)  # v14 CAD arm case name ("A", "B", "low", "high")
    elif arm_mass:
        from simulator.m3_env import apply_arm_model

        apply_arm_model(spec, arm_mass)
    sky = spec.add_texture()
    sky.name, sky.type = "video_sky", mujoco.mjtTexture.mjTEXTURE_SKYBOX
    sky.builtin = mujoco.mjtBuiltin.mjBUILTIN_GRADIENT
    sky.rgb1, sky.rgb2 = [0.93, 0.96, 1.0], [0.72, 0.83, 0.95]
    sky.width = sky.height = 256
    rgb1, rgb2, label = FLOOR_LOOK.get(profile, FLOOR_LOOK["nominal"])
    grid = spec.add_texture()
    grid.name, grid.type = "video_floor", mujoco.mjtTexture.mjTEXTURE_2D
    grid.builtin = mujoco.mjtBuiltin.mjBUILTIN_CHECKER
    grid.rgb1, grid.rgb2 = list(rgb1), list(rgb2)
    grid.width = grid.height = 64
    mat = spec.add_material()
    mat.name = "video_floor"
    textures = list(mat.textures)
    textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "video_floor"
    mat.textures = textures
    mat.texrepeat, mat.texuniform = [2, 2], True  # one checker square = 0.25 m
    mat.reflectance = 0.0
    mat.emission = 0.3
    for g in spec.geoms:
        if g.name == "floor":
            g.material, g.size = "video_floor", [30, 30, 0.1]
            g.rgba = [1, 1, 1, 1]
    m = spec.compile()
    m.vis.headlight.ambient[:] = 0.45
    m.vis.headlight.diffuse[:] = 0.65
    m.vis.headlight.specular[:] = 0.1
    m.vis.map.zfar = 60
    return m, label


def video(target, out, arm_mass=None):
    """Render native meshes when an offscreen context is available; otherwise rasterize the same model geometry on the CPU."""
    import mujoco
    from PIL import Image, ImageDraw, ImageFont

    out = Path(out)
    rows = json.loads((out / "summary.json").read_text())["rows"][:2]
    traces = [dict(np.load(out / "traces" / f"{row['id']}.npz")) for row in rows]
    m, floor_label = video_model(target, rows[0].get("profile", "nominal"), arm_mass)
    d = mujoco.MjData(m)
    font = ImageFont.load_default(size=18)
    renderer = None
    try:
        renderer = mujoco.Renderer(m, height=400, width=640)
    except Exception as exc:
        print(f"MuJoCo offscreen rendering unavailable: {exc}", flush=True)
    software = None
    if renderer is None:
        from simulator.render import SoftwareRenderer

        software = SoftwareRenderer(m, width=640, height=400)
        kind = "cpu_mujoco_geometry"
    else:
        kind = "mujoco_mesh"
    width, height = 1280, 480
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for evaluation video")
    encoders = subprocess.check_output([ffmpeg, "-hide_banner", "-encoders"], text=True)
    encoder = next((x for x in ("libx264", "libopenh264") if x in encoders), None)
    if encoder is None:
        raise RuntimeError("FFmpeg requires an H.264 encoder")
    path = out / "M3_gait.mp4"
    temp = out / "M3_gait_encoding.mp4"
    args = [
        ffmpeg,
        "-v",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        "25",
        "-i",
        "-",
        "-an",
        "-c:v",
        encoder,
        "-pix_fmt",
        "yuv420p",
        "-threads",
        "2",
        str(temp),
    ]
    proc = subprocess.Popen(args, stdin=subprocess.PIPE)
    try:
        for j in range(0, max(len(z["pose"]) for z in traces), 2):
            pic = Image.new("RGB", (width, height), "#f4f6f8")
            for i, z in enumerate(traces):
                k = min(j, len(z["pose"]) - 1)
                d.qpos[:] = z["pose"][k]
                mujoco.mj_forward(m, d)
                if renderer is None:
                    panel = software.render(d)
                else:
                    camera = mujoco.MjvCamera()
                    camera.lookat[:] = [0, d.qpos[1], 0.28]
                    camera.distance = 1.35
                    camera.azimuth = 90
                    camera.elevation = -12
                    option = mujoco.MjvOption()
                    option.geomgroup[3] = 1
                    renderer.update_scene(d, camera=camera, scene_option=option)
                    panel = renderer.render()
                pic.paste(Image.fromarray(panel), (i * 640, 70))
            draw = ImageDraw.Draw(pic)
            draw.rectangle((0, 0, width, 65), fill="#f4f6f8")
            for i, z in enumerate(traces):
                k = min(j, len(z["pose"]) - 1)
                status = "ended" if j >= len(z["pose"]) else "running"
                draw.text(
                    (i * 640 + 20, 8),
                    f"M3 PPO | trial {i+1} | {k*.02:.2f}s | {status} | {floor_label}",
                    font=font,
                    fill="#142c42",
                )
                draw.text(
                    (i * 640 + 20, 35),
                    f'v {z["speed"][k]:+.3f} m/s | x {z["com"][k,0]:+.3f} m | tilt {z["tilt"][k]:.1f} deg',
                    font=font,
                    fill="#142c42",
                )
            proc.stdin.write(pic.convert("RGB").tobytes())
    finally:
        proc.stdin.close()
        rc = proc.wait()
        if renderer is not None:
            renderer.close()
    if rc:
        raise RuntimeError("FFmpeg failed")
    temp.replace(path)
    (out / "video.json").write_text(
        json.dumps({"type": kind, "file": path.name}, indent=2)
    )
    return kind
