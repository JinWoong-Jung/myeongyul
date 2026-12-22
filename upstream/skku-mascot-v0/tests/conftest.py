"""Fixtures shared by the design tests: each compute variant is built once per run, and so are the hip
guard and the fixed PhoneBot solids it is checked against."""
from __future__ import annotations

from functools import lru_cache

import cadquery as cq
import pytest

from cad import assembly, hip_guard, model as m, params as p
from cad.base import load_group

FIXED_GROUPS = ("printed", "servo", "fastener", "bearing")
GUARD_PREFIX = "hip_guard_"
OUTLINE_MATCH_MM = 0.1                 # the measured tops in cad/params.py are rounded to 0.1 mm (the boss
#   rim is 299.85 on the STEP solid, MEASURED_FIXED_TOP_Z 299.9)
CENTRED_MM = 1.0


@lru_cache(maxsize=None)
def _built(compute: str) -> tuple[m.Part, ...]:
    return tuple(assembly.all_parts(compute))


@pytest.fixture(scope="session", params=list(assembly.COMPUTE_BOARDS))
def build(request: pytest.FixtureRequest) -> tuple[str, list[m.Part]]:
    """(compute name, parts) for every compute variant in turn."""
    return request.param, list(_built(request.param))


@pytest.fixture(scope="session")
def parts() -> list[m.Part]:
    return list(_built("pi5"))


@pytest.fixture(scope="session")
def by_name(parts: list[m.Part]) -> dict[str, m.Part]:
    return {part.name: part for part in parts}


@pytest.fixture(scope="session")
def jetson_by_name() -> dict[str, m.Part]:
    return {part.name: part for part in _built("jetson")}


@pytest.fixture(scope="session")
def builds() -> dict[str, dict[str, m.Part]]:
    """Both compute variants by part name, for tests that expect one variant to differ from the other."""
    return {compute: {part.name: part for part in _built(compute)} for compute in assembly.COMPUTE_BOARDS}


@pytest.fixture(scope="session")
def guard() -> dict[str, m.Part]:
    """Hip guard parts by name."""
    return {part.name: part for part in hip_guard.parts()}


@pytest.fixture(scope="session")
def robot() -> list[m.Part]:
    """Every part of the V0 robot (Pi 5 build) except the hip guard: what the guard is checked against."""
    return [part for part in _built("pi5") if not part.name.startswith(GUARD_PREFIX)]


@pytest.fixture(scope="session")
def phonebot_solids() -> list[tuple[str, cq.Shape, cq.BoundBox]]:
    """(group, solid, outline) of every PhoneBot solid in the straight-leg home pose."""
    return [(group, solid, solid.BoundingBox()) for group in FIXED_GROUPS for solid in load_group(group).Solids()]


@pytest.fixture(scope="session")
def pelvis_top() -> cq.Shape:
    return _printed_by_outline(z_max=p.MEASURED_FIXED_TOP_Z)


@pytest.fixture(scope="session")
def pelvis_bottom() -> cq.Shape:
    return _printed_by_outline(z_max=p.MEASURED_PELVIS_BOTTOM_REAR_TOP_Z)


def _printed_by_outline(z_max: float) -> cq.Shape:
    """The centred pelvis plate whose top is at z_max."""
    found = [solid for solid in load_group("printed").Solids()
             if abs(solid.BoundingBox().zmax - z_max) < OUTLINE_MATCH_MM and abs(solid.Center().x) < CENTRED_MM]
    if len(found) != 1:
        raise LookupError(f"expected one pelvis plate with top {z_max}, found {len(found)}")
    return found[0]
