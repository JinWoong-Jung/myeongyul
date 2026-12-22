"""Part record shared by the assembly, mass and render code."""
from __future__ import annotations

from dataclasses import dataclass

import cadquery as cq

from cad import params as p
from cad.solid import as_shape

Color = tuple[float, float, float]

# Kinds of part in the bill of materials.
BASE = "base"              # PhoneBot geometry reused as-is
PRINTED = "printed"        # new 3D-printed part designed here
PURCHASED = "purchased"    # bought component, modelled as a simple stand-in
REFERENCE = "reference"    # shown for context only (outer shell, costume line)

COLOR_BASE_PRINT: Color = (0.86, 0.87, 0.89)
COLOR_SERVO: Color = (0.20, 0.21, 0.24)
COLOR_METAL: Color = (0.56, 0.58, 0.61)
COLOR_NEW_FRAME: Color = (0.13, 0.43, 0.71)
COLOR_NEW_ACCENT: Color = (0.93, 0.49, 0.13)
COLOR_BOARD: Color = (0.16, 0.50, 0.36)
COLOR_BATTERY: Color = (0.92, 0.74, 0.25)
COLOR_SHELL: Color = (0.95, 0.86, 0.74)
COLOR_SOFT: Color = (0.24, 0.26, 0.30)


@dataclass(frozen=True)
class Part:
    """One item of the robot: geometry plus what it is and what it weighs."""
    name: str
    shape: cq.Shape
    kind: str
    color: Color
    mass_g: float
    opacity: float = 1.0
    material: str = ""
    note: str = ""

    def center(self) -> tuple[float, float, float]:
        """Volume centroid (mm), used as the point mass location."""
        c = cq.Shape.centerOfMass(self.shape)
        return c.x, c.y, c.z


def printed_part(name: str, obj: cq.Workplane | cq.Shape, color: Color = COLOR_NEW_FRAME,
                 density: float = p.DENSITY_PLA, fill: float = p.PRINT_FILL_FACTOR,
                 material: str = "PLA", note: str = "") -> Part:
    """A new printed part; mass is solid volume x density x effective fill."""
    shape = as_shape(obj)
    return Part(name, shape, PRINTED, color, shape.Volume() * density * fill, material=material, note=note)


def purchased_part(name: str, obj: cq.Workplane | cq.Shape, mass_g: float, color: Color,
                   note: str = "") -> Part:
    """A bought component with a known (datasheet or assumed) mass."""
    return Part(name, as_shape(obj), PURCHASED, color, mass_g, note=note)


def reference_part(name: str, obj: cq.Workplane | cq.Shape, mass_g: float, color: Color,
                   opacity: float = 0.2, note: str = "") -> Part:
    """Context geometry that is not built by this project (e.g. the outer head shell)."""
    return Part(name, as_shape(obj), REFERENCE, color, mass_g, opacity=opacity, note=note)
