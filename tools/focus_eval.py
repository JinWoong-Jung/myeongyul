"""Run two archived K210 evaluations and save paired MuJoCo videos and traces."""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import sys
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("policy")
    parser.add_argument("--output-dir", type=Path, help="Directory for metrics, traces, MP4, and frame CSV")
    args = parser.parse_args()
    if Path(args.policy).name != args.policy:
        parser.error("Pass a policy label without a path.")
    out = args.output_dir.resolve() if args.output_dir else args.study / "Repository_Output"
    if not args.output_dir and out.exists():
        parser.error("Use a separate work directory to preserve previous evaluation results.")
    sys.path.insert(0, str(args.study / "scripts"))
    from common631 import read_calibration, write
    from rollout import case, runs_one

    calibration = args.study / "configs/calibration" / (args.policy + ".json")
    mapping = read_calibration(calibration)["mapping"]
    cases = [case(seed=631403, lead=lead, goal=.2, mass="rep", trace=True) for lead in (0, 1)]
    records = runs_one(args.policy, cases, mapping, "focus_video", full=True)
    if len(records) != 2:
        raise RuntimeError("The archived evaluator did not return both trials.")
    out.mkdir(parents=True, exist_ok=True)
    # Keep any previously saved metrics.csv intact when adding videos to an existing evaluation.
    metrics_path = out / ("metrics.csv" if not (out / "metrics.csv").exists() else f"metrics_{args.policy}_with_video.csv")
    write(metrics_path, records)
    trace_paths = [args.study / "traces" / (record["case_id"] + ".npz") for record in records]
    if not all(path.is_file() for path in trace_paths):
        raise FileNotFoundError("The rollout did not save both high-rate traces.")
    video_path, frame_csv = render_video(args.policy, records, trace_paths, out)
    trace_dir = out / "traces"
    trace_dir.mkdir(exist_ok=True)
    copied_traces = []
    for record, source in zip(records, trace_paths):
        destination = trace_dir / f"{args.policy}_lead{record['lead']}.npz"
        if source.resolve() != destination.resolve():
            shutil.copy2(source, destination)
        copied_traces.append(str(destination))
    print(json.dumps({"policy": args.policy, "trials": len(records), "metrics": str(metrics_path),
                      "video": str(video_path), "frame_csv": str(frame_csv), "traces": copied_traces}))


def render_video(policy, records, trace_paths, out):
    """Render a headless MuJoCo kinematic view from the recorded 500 Hz poses."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    from engine import mj, model

    fps, width, height, chart, footer = 20, 480, 350, 88, 54
    panel_data = []
    for record, path in zip(records, trace_paths):
        with np.load(path, allow_pickle=False) as data:
            qpos = data["qpos"].copy()
            com = data["com"].copy()
            grf = data["grf"].copy()
            mode = data["mode"].copy()
            info_value = data["info"].item()
        info = json.loads(str(info_value))
        m = model(dict(pack=info["pack"], mass=info["mass"]))
        d = mj.MjData(m)
        body_ids = {name: m.body(name).id for name in
                    ("torso", "l_hip_yaw", "l_thigh", "l_shank", "l_ankle", "l_foot",
                     "r_hip_yaw", "r_thigh", "r_shank", "r_ankle", "r_foot")}
        panel_data.append((record, m, d, body_ids, qpos, com, grf, mode))

    font_paths = (
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Helvetica.ttf",
    )
    font_path = next((path for path in font_paths if Path(path).is_file()), None)
    font = ImageFont.truetype(font_path, 17) if font_path else ImageFont.load_default()
    heading = ImageFont.truetype(font_path, 19) if font_path else font
    destination = out / f"{policy}_K210_020_leads.mp4"
    temporary = out / f"{policy}_K210_020_leads_encoding.mp4"
    frame_csv = out / f"{policy}_K210_020_leads_frames.csv"
    ffmpeg = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError("ffmpeg is required to encode the evaluation video.")
    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
               "-pixel_format", "rgb24", "-video_size", f"{2 * width}x{height + chart + footer}",
               "-framerate", str(fps), "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast",
               "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(temporary)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    frame_rows = []
    lateral_extent = max(.25, max(float(np.max(np.abs(panel[5][:, 0]))) for panel in panel_data) * 1.08)
    try:
        for frame_no in range(20 * fps):
            t = frame_no / fps
            frame = Image.new("RGB", (2 * width, height + chart + footer), "#F4F6F8")
            draw = ImageDraw.Draw(frame)
            for panel, (record, m, d, body_ids, qpos, com, grf, mode) in enumerate(panel_data):
                i = min(round(t / .002), len(qpos) - 1)
                d.qpos[:] = qpos[i]
                mj.mj_forward(m, d)
                # A front-facing orthographic projection keeps the real lateral motion visible.
                center_x, floor_y, scale = panel * width + width // 2, height - 56, 360
                for offset in np.arange(-.5, .51, .1):
                    x = round(center_x + offset * scale)
                    if panel * width <= x < (panel + 1) * width:
                        draw.line((x, 24, x, floor_y), fill="#E1E7EB", width=1)
                draw.line((panel * width + 20, floor_y, (panel + 1) * width - 20, floor_y),
                          fill="#536A76", width=3)

                def point(name):
                    xyz = d.xpos[body_ids[name]]
                    return (round(center_x + (xyz[0] - com[i, 0]) * scale),
                            round(floor_y - xyz[2] * scale))

                # Draw torso and the actual MuJoCo body-joint chain, with separate leg colors.
                torso = point("torso")
                draw.rounded_rectangle((torso[0] - 23, torso[1] - 35, torso[0] + 23, torso[1] + 38),
                                       radius=13, fill="#24384A", outline="#152839", width=2)
                draw.ellipse((torso[0] - 11, torso[1] - 60, torso[0] + 11, torso[1] - 38),
                             fill="#DCE4E9", outline="#24384A", width=3)
                for side, color in (("l", "#168A9A"), ("r", "#D66A32")):
                    chain = ["torso", side + "_hip_yaw", side + "_thigh", side + "_shank",
                             side + "_ankle", side + "_foot"]
                    points = [point(name) for name in chain]
                    widths = (12, 13, 16, 13, 10)
                    for start, end, line_width in zip(points, points[1:], widths):
                        draw.line((*start, *end), fill=color, width=line_width)
                        for joint in (start, end):
                            radius = max(5, line_width // 2)
                            draw.ellipse((joint[0] - radius, joint[1] - radius,
                                          joint[0] + radius, joint[1] + radius),
                                         fill="#F8FAFB", outline=color, width=3)
                previous = max(0, i - 500)
                speed = -(com[i, 1] - com[previous, 1]) / max(.002, (i - previous) * .002)
                state = {0: "walking", 1: "slowing", 2: "stop command", 3: "recovery"}.get(int(mode[i]), "unknown")
                lead = int(record["lead"])
                graph_top = height + 8
                graph_left, graph_right = panel * width + 48, (panel + 1) * width - 18
                graph_mid = graph_top + chart // 2
                draw.rectangle((graph_left, graph_top, graph_right, height + chart - 8),
                               fill="#FFFFFF", outline="#D5DEE4", width=1)
                draw.line((graph_left, graph_mid, graph_right, graph_mid), fill="#AEBBC4", width=1)
                history_end = min(i + 1, len(com))
                plot_x = [graph_left + (j * .002 / 20.) * (graph_right - graph_left)
                          for j in range(history_end)]
                plot_y = [graph_mid - (com[j, 0] / lateral_extent) * (chart * .39)
                          for j in range(history_end)]
                if len(plot_x) > 1:
                    draw.line(list(zip(plot_x, plot_y)), fill="#168A9A", width=3)
                if history_end:
                    draw.ellipse((plot_x[-1] - 5, plot_y[-1] - 5, plot_x[-1] + 5, plot_y[-1] + 5),
                                 fill="#D66A32", outline="#FFFFFF", width=1)
                draw.text((graph_left + 4, graph_top + 3), "lateral COM (m)", font=font, fill="#455E68")
                draw.text((graph_left + 4, height + chart - 26), "0 s", font=font, fill="#455E68")
                draw.text((graph_right - 39, height + chart - 26), "20 s", font=font, fill="#455E68")
                draw.text((panel * width + 10, height + chart + 2),
                          f"lead {lead} | {i * .002:.2f}s | {speed:+.3f} m/s | {state}",
                          font=heading, fill="#142C42")
                draw.text((panel * width + 10, height + chart + 28),
                          f"target 0.20 m/s | lateral {com[i, 0]:+.3f} m | L/R {grf[i, 0]:.0f}/{grf[i, 1]:.0f} N",
                          font=font, fill="#455E68")
                frame_rows.append({"frame": frame_no, "lead": lead, "time_s": t, "physics_index": i,
                                   "physics_time_s": i * .002, "speed_m_s": speed,
                                   "lateral_position_m": com[i, 0], "mode": int(mode[i]),
                                   "left_load_N": grf[i, 0], "right_load_N": grf[i, 1]})
            process.stdin.write(frame.tobytes())
    finally:
        process.stdin.close()
        error = process.stderr.read()
        return_code = process.wait()
    if return_code:
        temporary.unlink(missing_ok=True)
        raise RuntimeError("ffmpeg failed to encode the evaluation video: " + error.decode(errors="replace"))
    temporary.replace(destination)
    with frame_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(frame_rows[0]))
        writer.writeheader()
        writer.writerows(frame_rows)
    return destination, frame_csv


if __name__ == "__main__":
    main()
