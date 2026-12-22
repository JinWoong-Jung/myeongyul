"""Exercise the exact M3 plant, onboard observation and frozen actor in a local copy."""
import argparse
import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys


def make_video(output, rows, speed, method):
    from PIL import ImageDraw
    import numpy as np
    from videos import bones, frame, label

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError("Put FFmpeg on PATH to generate a video.")
    codecs = subprocess.check_output([ffmpeg, "-hide_banner", "-encoders"], text=True)
    encoder = next((name for name in ("libx264", "libopenh264") if name in codecs), None)
    if encoder is None:
        raise RuntimeError("Install an FFmpeg build with libx264 or libopenh264.")
    tracks = []
    for row in rows:
        with np.load(output / "traces" / f"{row['id']}.npz", allow_pickle=False) as source:
            tracks.append(bones(source, "M3"))
    video = output / "M3_gait.mp4"
    arguments = [ffmpeg, "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
                 "-s", "1280x720", "-r", "25", "-i", "-", "-an", "-c:v", encoder,
                 "-pix_fmt", "yuv420p", "-threads", "2", "-movflags", "+faststart", str(video)]
    with subprocess.Popen(arguments, stdin=subprocess.PIPE) as process:
        assert process.stdin is not None
        for index in range(1, min(map(len, tracks)), 2):
            picture = frame(tracks, index)
            draw = ImageDraw.Draw(picture)
            label(draw, 46, 50, f"M3 / {method} / command {speed:.2f} m/s", 32, bold=True)
            label(draw, 46, 99, f"Lead 0 and lead 1   |   seed 61003   |   {(index + 1) / 50:.2f} s")
            process.stdin.write(picture.tobytes())
        process.stdin.close()
        if process.wait():
            raise RuntimeError("FFmpeg could not encode the gait video.")
    subprocess.run([ffmpeg, "-v", "error", "-i", str(video), "-f", "null", "-"], check=True)
    print(video)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("study", type=Path)
    cli.add_argument("operation", choices=("inspect", "walk"))
    cli.add_argument("speed", type=float, nargs="?", default=.35)
    cli.add_argument("mode", choices=("std", "cycle"), nargs="?", default="std")
    cli.add_argument("method", choices=("D2", "F3"), nargs="?", default="F3")
    cli.add_argument("--video", action="store_true")
    args = cli.parse_args()
    sys.path.insert(0, str(args.study / "Source"))
    import mujoco
    import numpy as np
    import torch

    model = mujoco.MjModel.from_xml_path(str(args.study / "Models/M3.xml"))
    actor = torch.jit.load(str(args.study / "Inputs/pathB_5000k_actor.pt"), map_location="cpu").eval()
    with torch.inference_mode():
        action = actor(torch.zeros((1, 52), dtype=torch.float32))
    if tuple(action.shape) != (1, 13) or not torch.isfinite(action).all():
        raise RuntimeError("Actor fails the published observation/action contract.")
    print(json.dumps({"model": "M3", "mass_kg": float(model.body_mass.sum()),
                      "nq": model.nq, "nv": model.nv, "nu": model.nu, "timestep": model.opt.timestep,
                      "actor_input": 52, "actor_output": 13, "mujoco": mujoco.__version__,
                      "torch": torch.__version__, "numpy": np.__version__}))
    if args.operation == "inspect":
        import experiment

        engine = experiment.SensorEngine("B", [experiment.model("M3")], [0])
        engine.advance(np.zeros((1, 39), dtype=np.float64), trace=False)
        if not np.isfinite(engine.states).all() or not np.isfinite(engine.f).all():
            raise RuntimeError("Native MuJoCo step produced a nonfinite state.")
        print(json.dumps({"native_loaded": True, "native_steps": 10,
                          "native_library": str(engine.lib._name)}))
        return

    walk(args.study, args.speed, args.mode, args.method, args.video)


def walk(target, speed, mode, method, video, driver=None, output_dir=None):
    import numpy as np
    import experiment
    import study

    out = Path(output_dir) if output_dir is not None else target / "Repository_Output"
    if out.exists():
        raise ValueError("Use a new work directory for a new M3 result.")
    (out / "traces").mkdir(parents=True)
    experiment.L = out
    study.L = out
    rows = study.batch("shared", ["M3"], mode, speed, [61003], alg=method, driver=driver or study.Study)
    summary = []
    for row in rows:
        trace = out / "traces" / f"{row['id']}.npz"
        if not trace.is_file():
            raise RuntimeError(f"Missing rollout trace: {trace.name}")
        with np.load(trace, allow_pickle=False) as data:
            if not len(data["pose"]) or not np.isfinite(data["pose"]).all():
                raise RuntimeError(f"Invalid rollout trace: {trace.name}")
        item = {key: row[key] for key in ("id", "duration", "actual", "complete", "passed", "gate")}
        if not np.isfinite(item["actual"]):
            item["actual"] = None
        summary.append(item)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False,
                                               default=lambda v: v.item()), encoding="utf-8")
    with (out / "metrics.csv").open("w", encoding="utf-8", newline="") as output:
        fields = dict.fromkeys(key for row in rows for key in row)
        table = csv.DictWriter(output, fieldnames=list(fields))
        table.writeheader()
        table.writerows(rows)
    print(json.dumps(summary, default=lambda v: v.item()))
    if video:
        make_video(out, rows, speed, method)


if __name__ == "__main__":
    main()
