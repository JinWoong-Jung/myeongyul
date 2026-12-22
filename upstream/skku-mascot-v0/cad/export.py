"""Export the design: full-assembly STEP, per-part STEP/STL for printing, a GLB
for the browser viewer, and the bill of materials.

Run:  python -m cad.export [pi5|jetson]
"""
from __future__ import annotations

import base64
import json
import logging
import sys
from pathlib import Path

import cadquery as cq

from cad import actuators as act, checks, model as m
from cad.assembly import all_parts, pelvis_top_with_pilot
from cad.model import Part
from cad.views import BOARD_NAME

LOG = logging.getLogger(__name__)
OUT = Path(__file__).resolve().parents[1] / "out"
VIEWER_TOLERANCE_MM = 0.4
VIEWER_ANGLE_RAD = 0.7
VIEWER_SKIP = frozenset({"phonebot_fasteners"})   # hundreds of tiny screws: not worth the download size
MODEL_VIEWER_SRC = "https://ajax.googleapis.com/ajax/libs/model-viewer/4.0.0/model-viewer.min.js"
PRINTABLE_SUFFIXES = ("step", "stl")
PELVIS_TOP_PRINTABLE = "phonebot_pelvis_top"   # PhoneBot PelvisTop with the hip guard's lock pilot
PHONEBOT_PRINTED = "phonebot_printed"

VIEWER_HTML = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SKKU 마스코트 로봇 V0 - 3D 보기 ({board})</title>
<script type="module" src="{script}"></script>
<style>
  html, body {{ margin: 0; height: 100%; }}
  body {{ display: flex; flex-direction: column; background: #f4f5f7; font-family: "Malgun Gothic", sans-serif; }}
  header {{ flex: none; padding: 12px 18px; background: #ffffff; border-bottom: 1px solid #d9dde3; }}
  header h1 {{ margin: 0; font-size: 17px; color: #20242c; }}
  header p {{ margin: 4px 0 0; font-size: 13px; color: #5b6472; }}
  model-viewer {{ flex: 1 1 auto; min-height: 0; width: 100%; }}
</style>
</head>
<body>
<header>
  <h1>SKKU 마스코트 로봇 V0 뼈대 ({board} 카트리지)</h1>
  <p>끌어서 회전, 휠로 확대, 두 손가락 또는 오른쪽 버튼으로 이동. 머리 외피는 반투명 참고 형상입니다. 나사류는 표시에서 뺐습니다.</p>
</header>
<model-viewer src="data:model/gltf-binary;base64,{glb}" camera-controls touch-action="pan-y"
  camera-orbit="35deg 75deg auto" shadow-intensity="0.6" exposure="1.05" interaction-prompt="none"
  alt="SKKU 마스코트 로봇 뼈대 3D 모델"></model-viewer>
</body>
</html>
"""


def _assembly(parts: list[Part], name: str) -> cq.Assembly:
    assy = cq.Assembly(name=name)
    for part in parts:
        assy.add(part.shape, name=part.name, color=cq.Color(*part.color, part.opacity))
    return assy


def export_step(parts: list[Part], compute: str) -> Path:
    """Full assembly with part names and colours (opens in any CAD package)."""
    path = OUT / "step" / f"skku_mascot_v0_{compute}.step"
    path.parent.mkdir(parents=True, exist_ok=True)
    _assembly(parts, f"skku_mascot_v0_{compute}").export(str(path))
    return path


def _is_stale(stem: str, current: set[str], compute: str) -> bool:
    """A printable left over from an older design: not made now, and not a part of another cartridge variant."""
    other_variant = any(stem.endswith(f"_{other}") for other in BOARD_NAME if other != compute)
    return stem not in current and not other_variant


def export_printables(parts: list[Part], compute: str) -> list[Path]:
    """One STEP and one STL per new printed part and, when the build has PhoneBot's printed parts, the PelvisTop
    with the hip guard's lock pilot; files of parts that no longer exist are removed."""
    printed = [part for part in parts if part.kind == m.PRINTED]
    if any(part.name == PHONEBOT_PRINTED for part in parts):
        printed.append(m.printed_part(PELVIS_TOP_PRINTABLE, pelvis_top_with_pilot()))
    current = {part.name for part in printed}
    written = []
    for suffix in PRINTABLE_SUFFIXES:
        folder = OUT / "printables" / suffix
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob(f"*.{suffix}"):
            if _is_stale(old.stem, current, compute):
                old.unlink()
                LOG.info("removed stale printable %s", old.name)
        for part in printed:
            path = folder / f"{part.name}.{suffix}"
            cq.exporters.export(cq.Workplane(obj=part.shape), str(path))
            written.append(path)
    return written


def export_viewer(parts: list[Part], compute: str) -> Path:
    """Self-contained HTML page with the model embedded (needs internet only for the viewer script)."""
    glb = OUT / "viewer" / f"model_{compute}.glb"
    glb.parent.mkdir(parents=True, exist_ok=True)
    shown = [part for part in parts if part.name not in VIEWER_SKIP]
    _assembly(shown, "viewer").export(str(glb), tolerance=VIEWER_TOLERANCE_MM, angularTolerance=VIEWER_ANGLE_RAD)
    html = OUT / "viewer" / f"viewer_{compute}.html"
    encoded = base64.b64encode(glb.read_bytes()).decode("ascii")
    html.write_text(VIEWER_HTML.format(board=BOARD_NAME[compute], script=MODEL_VIEWER_SRC, glb=encoded),
                    encoding="utf-8")
    return html


def export_bom(parts: list[Part], compute: str, loose: tuple[act.LooseItem, ...] = ()) -> Path:
    """Bill of materials with volumes and estimated masses, then the items without a solid (bought hardware
    and mass corrections, with their count)."""
    rows = [{
        "name": part.name, "kind": part.kind, "material": part.material,
        "volume_cm3": round(part.shape.Volume() / 1000.0, 1), "mass_g": round(part.mass_g, 1), "note": part.note,
    } for part in parts]
    rows += [{"name": item.name, "kind": item.kind, "count": item.count, "mass_each_g": round(item.mass_each_g, 2),
              "mass_g": round(item.mass_g, 2), "note": item.note} for item in loose]
    path = OUT / "report" / f"bom_{compute}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    return path


def run(compute: str) -> list[Path]:
    """Write every export for one cartridge variant and return the paths."""
    parts = all_parts(compute)
    return [export_step(parts, compute), *export_printables(parts, compute),
            export_viewer(parts, compute), export_bom(parts, compute, checks.loose_items(parts))]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for written in run(sys.argv[1] if len(sys.argv) > 1 else "pi5"):
        LOG.info("%9.1f kB  %s", written.stat().st_size / 1024, written.relative_to(OUT))
