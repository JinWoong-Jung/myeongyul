"""Final images: dimensioned front/side sheet and labelled isometric views.

Run:  python -m cad.views [pi5|jetson]
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from types import MappingProxyType

from PIL import Image

from cad import frame, model as m, params as p
from cad.annotate import Callout, Dimension, annotate
from cad.assembly import all_parts
from cad.checks import REPORT_DIR
from cad.model import Part
from cad.render import Layer, Projection, render

LOG = logging.getLogger(__name__)
OUT = Path(__file__).resolve().parents[1] / "out" / "renders"
VIEW_SIZE = (1500, 1900)
FRONT_BOUNDS = (-270.0, 270.0, -120.0, 120.0, -30.0, 660.0)
SIDE_BOUNDS = (-120.0, 120.0, -270.0, 270.0, -30.0, 660.0)
GREEN = (20, 130, 80)


def _layers(parts: list[Part], with_shell: bool = True) -> list[Layer]:
    return [Layer(part.shape, part.color, part.opacity, edges=part.kind != m.REFERENCE)
            for part in parts if with_shell or part.kind != m.REFERENCE]


def _vertical(x: float, y: float, z0: float, z1: float, label: str, shift: float) -> Dimension:
    return Dimension((x, y, z0), (x, y, z1), label, offset_px=(shift, 0.0))


def _front_dimensions() -> list[Dimension]:
    yaw, top = p.MEASURED_YAW_BEARING_TOP_Z, p.FRAME_TOP_Z
    chin = p.HEAD_BOTTOM_Z
    head_half = p.HEAD_WIDTH / 2
    return [
        _vertical(-head_half, 0, 0, p.TOTAL_HEIGHT, f"전체 {p.TOTAL_HEIGHT:.0f} (모자 제외)", -150),
        _vertical(-100, 0, 0, yaw, f"하체 {yaw:.0f}", -60),
        _vertical(-100, 0, yaw, top, f"몸통 {top - yaw:.0f}", -60),
        _vertical(-100, 0, top, chin, f"목 {chin - top:.0f}", -60),
        _vertical(-100, 0, chin, p.TOTAL_HEIGHT, f"머리 {p.HEAD_HEIGHT:.0f}", -60),
        Dimension((-head_half, 0, p.TOTAL_HEIGHT), (head_half, 0, p.TOTAL_HEIGHT), f"머리 폭 {p.HEAD_WIDTH:.0f}",
                  (0, -45)),
        Dimension((-91.5, 0, 0), (91.5, 0, 0), "골반 폭 183", (0, 95)),
        Dimension((-82.5, 0, 0), (82.5, 0, 0), "발 바깥 폭 165", (0, 50)),
        Dimension((-p.TUB_HALF_WIDTH, 0, top), (p.TUB_HALF_WIDTH, 0, top), f"몸통 폭 {2 * p.TUB_HALF_WIDTH:.0f}",
                  (0, -22)),
    ]


JOINT_LEVELS = (
    (p.MEASURED_ANKLE_ROLL_Z, "발목 좌우축 32"), (p.MEASURED_ANKLE_PITCH_Z, "발목 앞뒤축 56"),
    (p.MEASURED_KNEE_Z, "무릎 126.5"), (p.MEASURED_HIP_PITCH_Z, "고관절 앞뒤축 204"),
    (p.MEASURED_HIP_ROLL_Z, "고관절 좌우축 228"), (p.MEASURED_YAW_BEARING_TOP_Z, "몸통 회전면 300"),
    (p.SHOULDER_AXIS_Z, f"어깨축 {p.SHOULDER_AXIS_Z:.0f}"), (p.FRAME_TOP_Z, f"몸통 윗면 {p.FRAME_TOP_Z:.0f}"),
)
LEVEL_LABEL_X_PX = 1010
BOARD_NAME = MappingProxyType({"pi5": "Raspberry Pi 5", "jetson": "Jetson Orin Nano"})


def _side_dimensions(compute: str, com: list[float]) -> list[Dimension]:
    rear = p.BUMPER_REACH
    front = frame.chest_front_y(compute)
    return [
        Dimension((0, front, p.FRAME_TOP_Z), (0, rear, p.FRAME_TOP_Z), f"몸통 깊이 {rear - front:.0f}", (0, -24)),
        Dimension((0, p.HEAD_CENTER_Y - p.HEAD_DEPTH / 2, p.TOTAL_HEIGHT),
                  (0, p.HEAD_CENTER_Y + p.HEAD_DEPTH / 2, p.TOTAL_HEIGHT),
                  f"머리 깊이 {p.HEAD_DEPTH:.0f}", (0, -45)),
        Dimension((0, -104.6, 0), (0, 30.4, 0), "신발 조각 포함 발 길이 135", (0, 55)),
        Dimension((0, com[1], 0), (0, com[1], com[2]), f"무게중심 높이 {com[2]:.0f}", (-120, 0), GREEN),
    ]


def _level_callouts(proj: Projection) -> list[Callout]:
    """Joint-axis heights as labels on the right of the side view, each at its own height."""
    notes = []
    for z, label in JOINT_LEVELS:
        target = (0.0, p.MEASURED_LEG_PITCH_AXIS_Y if z < p.MEASURED_YAW_BEARING_TOP_Z else 0.0, z)
        notes.append(Callout(target, label, (LEVEL_LABEL_X_PX, proj.to_px(target)[1])))
    return notes


def _iso_callouts(compute: str) -> list[Callout]:
    board = BOARD_NAME[compute]
    front = frame.chest_front_y(compute)
    return [
        Callout((0, p.HEAD_CENTER_Y - 85, p.HEAD_WHEEL_Z + 2), "머리 받침 휠(외피 고정 6점, 앞에 카메라 자리)", (930, 250)),
        Callout((0, p.HEAD_CENTER_Y, 440), "목 기둥(속 빈 관, 배선 통로)", (1010, 560)),
        Callout((0, front - 10, p.MIC_BOARD_CENTER_Z), "마이크 보드(ReSpeaker Lite)", (1010, 760)),
        Callout((-50, front + 10, 345), f"가슴 카트리지: {board}", (1010, 860)),
        Callout((-70, p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z), "어깨 서보 + 분리형 팔", (120, 700), "lm"),
        Callout((-45, -10, 320), "배터리(3S)와 전원 허브: 원본 위치", (1010, 960)),
        Callout((-52, -6, 270), "PhoneBot 하체 13관절 그대로", (1010, 1120)),
        Callout((-52, -95, 12), "신발 조각(지면에 닿지 않음)", (1010, 1750)),
    ]


def _sheet(front: Path, side: Path, out: Path) -> None:
    images = [Image.open(path) for path in (front, side)]
    width = sum(image.width for image in images)
    sheet = Image.new("RGB", (width, images[0].height), "white")
    x = 0
    for image in images:
        sheet.paste(image, (x, 0))
        x += image.width
    sheet.save(out)


def make(compute: str) -> list[Path]:
    """Render every final image for the given compute cartridge and return the paths."""
    parts = all_parts(compute)
    summary = json.loads((REPORT_DIR / f"checks_{compute}.json").read_text(encoding="utf-8"))["summary"]
    com = summary["com_mm"]
    tag = f"SKKU 마스코트 로봇 V0 뼈대 — {BOARD_NAME[compute]} 카트리지"
    note = f"총 {summary['total_g'] / 1000:.2f} kg (의상과 모자 가정 포함), 단위 mm, 모자 제외"
    layers, raw = _layers(parts), OUT / "_raw"
    produced = []

    front_png, side_png = raw / "front.png", raw / "side.png"
    proj = render(layers, "front", front_png, VIEW_SIZE, FRONT_BOUNDS)
    annotate(front_png, front_png, proj, _front_dimensions(), [], "정면", "")
    proj = render(layers, "left", side_png, VIEW_SIZE, SIDE_BOUNDS)
    annotate(side_png, side_png, proj, _side_dimensions(compute, com),
             [Callout((0, com[1], com[2]), "무게중심", (330, 1010), "rm"), *_level_callouts(proj)],
             "왼쪽 측면 (앞이 왼쪽)", "")
    sheet = OUT / f"01_dimension_sheet_{compute}.png"
    _sheet(front_png, side_png, sheet)
    annotate(sheet, sheet, proj, [], [], "", "")
    produced.append(sheet)

    iso = OUT / f"02_overview_front_{compute}.png"
    proj = render(layers, "iso", iso, (1500, 1900))
    annotate(iso, iso, proj, [], _iso_callouts(compute), tag, note)
    produced.append(iso)

    back = OUT / f"03_overview_back_{compute}.png"
    proj = render(layers, "iso_back", back, (1500, 1900))
    annotate(back, back, proj, [], [
        Callout((0, p.TUB_Y[1] + 24, p.SPEAKER_CENTER_Z + 15), "밀폐형 스피커", (470, 640), "rm"),
        Callout((p.SWITCH_CENTER[0], p.TUB_Y[1] + 14, p.SWITCH_CENTER[1]), "주 전원 스위치", (470, 760), "rm"),
        Callout((p.ESTOP_JACK_CENTER[0], p.TUB_Y[1], p.ESTOP_JACK_CENTER[1]), "E-stop 잭 구멍", (470, 880), "rm"),
        Callout((-p.TUB_HALF_WIDTH + 2, p.BUMPER_REACH, p.SPEAKER_CENTER_Z + 10),
                "뒤 범퍼 리브(넘어질 때 먼저 닿음)", (1010, 700)),
        Callout((-p.TUB_HALF_WIDTH, p.IMU_CENTER[0], p.IMU_CENTER[1]), "IMU: 이 옆판 안쪽", (1010, 960)),
    ], f"{tag} (뒤)", note)
    produced.append(back)

    bare = OUT / f"04_skeleton_no_shell_{compute}.png"
    proj = render(_layers(parts, with_shell=False), "iso", bare, (1500, 1900))
    annotate(bare, bare, proj, [], [], "머리 외피를 뺀 뼈대", note)
    produced.append(bare)
    return produced


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for path in make(sys.argv[1] if len(sys.argv) > 1 else "pi5"):
        LOG.info("wrote %s", path)
