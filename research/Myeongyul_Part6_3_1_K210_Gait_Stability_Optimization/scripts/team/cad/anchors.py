"""Costume anchors on the frame: snap studs on the lid screws.

  * snap studs  - four screw-on studs under the existing lid screws (which become M3x12
                  countersunk). The garment's yoke carries the sockets. No new holes.
                  Finger room: 20.8 mm (front pair) and 26.2 mm (rear pair) from the lid to
                  the dressed head; above the 6 mm stud itself 14.8 and 20.2 mm.
The head-form spec's other anchor, a sleeve seat (d36 guard flange + d27 retaining rib) on
each arm stub, is NOT built: the flange stands in the driver path of the two upper IMU
screws, which are driven from outside with the right arm raised.
"""
from __future__ import annotations

import cadquery as cq

from cad import frame, model as m, params as p
from cad.solid import CUT_MARGIN, rod

SNAP_NOTE = ("4 x screw-on snap stud under the lid screws, which become M3x12 countersunk; sockets are sewn into "
             "the garment yoke; unit mass assumed, weigh one")


def snap_stud_points() -> list[tuple[float, float, float]]:
    """Foot of each snap stud: on the lid's top face, on the four lid screws."""
    return [(x, y, p.FRAME_TOP_Z) for x, y in frame.lid_screw_points()]


def snap_studs() -> m.Part:
    """The four snap studs as one purchased part (cylinders with the lid screw's clearance bore)."""
    diameter, height, unit_mass = p.SNAP_STUD
    studs = []
    for x, y, z in snap_stud_points():
        bore = rod("Z", (x, y, z - CUT_MARGIN), height + 2 * CUT_MARGIN, p.M3_CLEARANCE)
        studs.append(rod("Z", (x, y, z), height, diameter).cut(bore).val())
    return m.purchased_part("shoulder_snaps", cq.Compound.makeCompound(studs), len(studs) * unit_mass,
                            m.COLOR_METAL, note=SNAP_NOTE)
