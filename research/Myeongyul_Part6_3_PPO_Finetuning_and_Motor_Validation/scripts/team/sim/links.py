"""Rigid bodies of the robot for the simulation: mass (kg), centre of mass (m) and inertia about the centre of mass
(kg m^2, design-frame axes), for the configuration 'pi5' or 'jetson'.

Where the numbers come from:
  * masses and centres of every mass row: out/report/checks_<config>.json "mass_rows" (cad/checks.py mass_rows(),
    the mass model the summary is computed from); the reference totals are its "summary".
  * PhoneBot printed parts, servos and fasteners: each group's row mass spread over the group's solids by volume
    (as cad/checks.py link_properties() spreads a part's mass), the solids split into links by sim/geometry.py.
  * thrust bearing: its row mass spread over the cached bearing solids, all on the pelvis.
  * inertia of the new parts about their own centre: the report's "sim_links" (torso_above_yaw, arm_left, arm_right,
    pelvis_hip_guard, shoe_caps_per_foot), moved to the body centre with the parallel-axis rule.
  * point masses without a solid (XC430 mass difference, case screws) ride on the link whose main solid holds them.

Bodies: pelvis (fixed between the hip-yaw joints and under the torso-yaw joint, hip guard and bearing included),
torso (everything that turns with the torso, arms held at their CAD pose, costume allowances included) and per leg
hip_yaw, hip_roll, thigh, shank, ankle (the five moving links between the six joints) and foot (with its shoe caps).
"""
from __future__ import annotations

import json
import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType

import numpy as np

from cad import assembly, checks, hip_guard
from sim import geometry

LOG = logging.getLogger(__name__)

REPORT_DIR = Path(__file__).resolve().parents[1] / "out" / "report"
PELVIS, TORSO = geometry.PELVIS_LINK, "torso"
SIDES = ("l", "r")
SPLIT_BY_SOLID = "split_by_solid"
SPLIT_ROWS: Mapping[str, str] = MappingProxyType({"phonebot_printed": "printed", "phonebot_servos": "servo",
                                                  "phonebot_fasteners": "fastener"})
BEARING_ROW, BEARING_GROUP = "yaw_thrust_bearing", "bearing"
SHOE_PREFIX = "shoe_"
EXTRA_KIND = "extra"               # cad/checks.py mass_rows(): a point mass without a solid
GUARD_ROWS = frozenset({*hip_guard.PIECES, checks.GUARD_SCREWS_ROW})
TORSO_SUB_LINKS = ("torso_above_yaw", "arm_left", "arm_right")
GUARD_SUB_LINK, SHOE_SUB_LINK = checks.PELVIS_GUARD_LINK, "shoe_caps_per_foot"
SIDE_SUFFIX: Mapping[str, int] = MappingProxyType({"_left": geometry.LEFT, "_right": geometry.RIGHT})
G_PER_KG = 1000.0
MM_PER_M = 1000.0
GMM2_PER_KGM2 = 1e9
MIRROR_X = np.diag([-1.0, 1.0, 1.0])
REQUIRED_KEYS = ("summary", "mass_rows", "sim_links")

Matrix3 = tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]


@dataclass(frozen=True)
class Body:
    """A rigid body: mass (kg), centre of mass (m) and inertia about it (kg m^2), design-frame axes."""
    name: str
    mass_kg: float
    com_m: tuple[float, float, float]
    inertia_kgm2: Matrix3


Bodies = Mapping[str, Body]


@dataclass(frozen=True)
class Piece:
    """Mass (g) at a centre (mm) with an inertia about that centre (g mm^2)."""
    mass_g: float
    centre: tuple[float, float, float]
    inertia: Matrix3 = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))


def load_report(config: str) -> dict:
    """The mass-model report of one configuration (out/report/checks_<config>.json)."""
    if config not in assembly.COMPUTE_BOARDS:
        raise ValueError(f"unknown configuration {config!r}: use one of {assembly.COMPUTE_BOARDS}")
    path = REPORT_DIR / f"checks_{config}.json"
    if not path.exists():
        raise FileNotFoundError(f"{path} missing - run `python -m cad.checks {config}` first")
    report = json.loads(path.read_text(encoding="utf-8"))
    missing = [key for key in REQUIRED_KEYS if key not in report]
    if missing:
        raise KeyError(f"{path} has no {missing}")
    return report


def _parallel_axis(mass: float, offset: np.ndarray) -> np.ndarray:
    return mass * (np.dot(offset, offset) * np.eye(3) - np.outer(offset, offset))


def combine(pieces: Iterable[Piece]) -> Piece:
    """One piece with the total mass, the mass centre and the inertia about it of several pieces."""
    items = [item for item in pieces if item.mass_g > 0.0]
    total = sum(item.mass_g for item in items)
    if total <= 0.0:
        raise ValueError("a body needs mass")
    centre = sum(item.mass_g * np.array(item.centre) for item in items) / total
    inertia = sum((np.array(item.inertia) + _parallel_axis(item.mass_g, np.array(item.centre) - centre)
                   for item in items), np.zeros((3, 3)))
    return Piece(total, _point(centre), _matrix(inertia))


def _point(values: np.ndarray) -> tuple[float, float, float]:
    return float(values[0]), float(values[1]), float(values[2])


def _matrix(values: np.ndarray) -> Matrix3:
    symmetric = (values + values.T) / 2.0
    return tuple(_point(row) for row in symmetric)


def _sub_link(report: dict, name: str, mirror: bool = False) -> Piece:
    """A report sim_links entry as a piece in g and mm (optionally mirrored in X)."""
    link = report["sim_links"][name]
    centre = np.array(link["com_m"]) * MM_PER_M
    inertia = np.array(link["inertia_kgm2"]) * GMM2_PER_KGM2
    if mirror:
        centre, inertia = MIRROR_X @ centre, MIRROR_X @ inertia @ MIRROR_X
    return Piece(link["mass_kg"] * G_PER_KG, _point(centre), _matrix(inertia))


def _rows_piece(rows: list[dict], inertia_source: Iterable[Piece]) -> Piece:
    """Mass and centre of the rows, inertia of the sub-links that model them moved to that centre."""
    point = combine(Piece(row["mass_g"], tuple(row["center"])) for row in rows)
    sources = list(inertia_source)
    inertia = sum((np.array(item.inertia) + _parallel_axis(item.mass_g, np.array(item.centre) - point.centre)
                   for item in sources), np.zeros((3, 3)))
    return Piece(point.mass_g, point.centre, _matrix(inertia))


def _side_of(name: str) -> str:
    for suffix, side in SIDE_SUFFIX.items():
        if name.endswith(suffix):
            return geometry.body_name(side, "foot")
    raise ValueError(f"cannot tell the side of {name}")


def _target(row: dict) -> str:
    """Body (or SPLIT_BY_SOLID) that carries one mass row."""
    name = row["name"]
    if row["turns_with_torso"]:
        return TORSO
    if name in SPLIT_ROWS:
        return SPLIT_BY_SOLID
    if name == BEARING_ROW or name in GUARD_ROWS:
        return PELVIS
    if name.startswith(SHOE_PREFIX):
        return _side_of(name)
    if row.get("kind") == EXTRA_KIND:
        return geometry.link_holding(tuple(row["center"]))
    raise ValueError(f"mass row {name} has no body")


@lru_cache(maxsize=None)
def row_assignment(config: str) -> Mapping[str, str]:
    """Mass-row name -> the body that carries it (SPLIT_BY_SOLID: spread over several bodies by solid)."""
    rows = load_report(config)["mass_rows"]
    names = [row["name"] for row in rows]
    if len(set(names)) != len(names):
        raise ValueError(f"{config}: duplicate mass rows")
    return MappingProxyType({row["name"]: _target(row) for row in rows})


def _solid_pieces(row: dict, solids: Iterable[tuple[str, geometry.SolidInfo]]) -> list[tuple[str, Piece]]:
    """(body, piece) of each solid of a group with the group's row mass spread by volume."""
    pairs = list(solids)
    density = row["mass_g"] / sum(info.volume for _, info in pairs)
    return [(body, Piece(density * info.volume, info.centre, _matrix(density * np.array(info.inertia))))
            for body, info in pairs]


def _row_pieces(config: str) -> list[tuple[str, Piece]]:
    """(body, piece) for every mass row; grouped rows that share one inertia source come as one piece."""
    report = load_report(config)
    rows, assignment = report["mass_rows"], row_assignment(config)
    pieces: list[tuple[str, Piece]] = []
    for row in rows:
        target = assignment[row["name"]]
        if target == SPLIT_BY_SOLID:
            pieces += _solid_pieces(row, geometry.classified(SPLIT_ROWS[row["name"]]))
        elif row["name"] == BEARING_ROW:
            pieces += _solid_pieces(row, ((PELVIS, info) for info in geometry.group_solids(BEARING_GROUP)))
    torso = [row for row in rows if assignment[row["name"]] == TORSO]
    pieces.append((TORSO, _rows_piece(torso, (_sub_link(report, name) for name in TORSO_SUB_LINKS))))
    guard = [row for row in rows if row["name"] in GUARD_ROWS]
    pieces.append((PELVIS, _rows_piece(guard, (_sub_link(report, GUARD_SUB_LINK),))))
    for side in SIDES:
        foot = f"{side}_foot"
        shoes = [row for row in rows if row["name"].startswith(SHOE_PREFIX) and assignment[row["name"]] == foot]
        pieces.append((foot, _rows_piece(shoes, (_sub_link(report, SHOE_SUB_LINK, side == "r"),))))
    handled = {*SPLIT_ROWS, BEARING_ROW, *GUARD_ROWS}
    pieces += [(assignment[row["name"]], Piece(row["mass_g"], tuple(row["center"]))) for row in rows
               if assignment[row["name"]] not in (TORSO, SPLIT_BY_SOLID) and row["name"] not in handled
               and not row["name"].startswith(SHOE_PREFIX)]
    return pieces


def split_row_masses(config: str) -> dict[str, dict[str, float]]:
    """Row name -> {body: mass g} for the rows spread over several bodies by solid."""
    rows = {row["name"]: row for row in load_report(config)["mass_rows"]}
    split: dict[str, dict[str, float]] = {}
    for name, group in SPLIT_ROWS.items():
        by_body: dict[str, float] = {}
        for body, piece in _solid_pieces(rows[name], geometry.classified(group)):
            by_body = {**by_body, body: by_body.get(body, 0.0) + piece.mass_g}
        split[name] = by_body
    return split


def _body(name: str, piece: Piece) -> Body:
    return Body(name, piece.mass_g / G_PER_KG, _point(np.array(piece.centre) / MM_PER_M),
                _matrix(np.array(piece.inertia) / GMM2_PER_KGM2))


def body_names() -> tuple[str, ...]:
    """Every body of the robot: pelvis, torso and six per leg (left first)."""
    return (PELVIS, TORSO, *(f"{side}_{link}" for side in SIDES for link in geometry.LEG_LINKS))


@lru_cache(maxsize=None)
def robot_bodies(config: str) -> Bodies:
    """The rigid bodies of one configuration ('pi5' or 'jetson')."""
    pieces = _row_pieces(config)
    names = body_names()
    unknown = {body for body, _ in pieces} - set(names)
    if unknown:
        raise ValueError(f"pieces on unknown bodies: {unknown}")
    bodies = {name: _body(name, combine(piece for body, piece in pieces if body == name)) for name in names}
    LOG.info("%s: %d bodies, %.1f g", config, len(bodies), sum(b.mass_kg for b in bodies.values()) * G_PER_KG)
    return MappingProxyType(bodies)
