"""Stand-in models of purchased components ("vitamins").

Each function returns simplified geometry in the component's own frame:
origin at the centre of its mounting face / board, mounting face on Z = 0,
body extending toward +Z. Dimensions live in the SPEC table so they can be
checked against datasheets in one place.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

import cadquery as cq


@dataclass(frozen=True)
class Spec:
    """Envelope, mass and mounting pattern of a purchased component."""
    size: tuple[float, float, float]            # X, Y, Z envelope (mm)
    mass_g: float
    holes: tuple[tuple[float, float], ...] = ()  # mounting hole XY positions (mm)
    hole_d: float = 0.0
    source: str = ""


def _grid(dx: float, dy: float) -> tuple[tuple[float, float], ...]:
    return ((-dx / 2, -dy / 2), (dx / 2, -dy / 2), (dx / 2, dy / 2), (-dx / 2, dy / 2))


# Inline MINI blade fuse holders (Eaton Bussmann data sheet 2128, finder_r2 #11-#13). HHL has #16 leads, HHM #12;
# both are 4 3/4" (121 mm) long and share one body drawing. Continuous current: the holder's own maximum or 80 %
# of the fuse rating, whichever is less.
HHL_CATALOGUE_G = 18.0                    # 0.04 lb, rounded, leads included
HOLDER_LEAD_MM = 121.0
HOLDER_LEADS = 2
AWG_AREA_MM2 = MappingProxyType({12: 3.309, 16: 1.309})
COPPER_DENSITY = 8.96e-3                  # g / mm^3
# HHM: the HHL mass plus the extra copper of its two #12 leads (the catalogue gives 0.04 lb for both, rounded).
HHM_MASS_G = round(HHL_CATALOGUE_G + HOLDER_LEADS * HOLDER_LEAD_MM * (AWG_AREA_MM2[12] - AWG_AREA_MM2[16])
                   * COPPER_DENSITY, 1)
HOLDER_MAX_CONTINUOUS_A = MappingProxyType({"fuse": 16.0, "fuse_hhm": 24.0})
HOLDER_FUSE_SHARE = 0.8


def holder_continuous_a(key: str, fuse_a: float) -> float:
    """Current a fuse holder may carry continuously with a fuse of the given rating (A)."""
    if key not in HOLDER_MAX_CONTINUOUS_A:
        raise ValueError(f"no holder rating for {key}")
    return min(HOLDER_MAX_CONTINUOUS_A[key], HOLDER_FUSE_SHARE * fuse_a)


SPEC: Mapping[str, Spec] = MappingProxyType({
    # XC330-T288-T (11.1 V, 23 g). XL330-M288-T shares the case (5 V, 18 g).
    "shoulder_servo": Spec((20.0, 34.0, 23.0), 23.0, source="ROBOTIS e-Manual XC330-T288-T (case 23 mm + horn 3 mm)"),
    "pi5": Spec((85.0, 56.0, 19.0), 70.0, ((-39.0, -24.5), (19.0, -24.5), (19.0, 24.5), (-39.0, 24.5)), 2.7,
                "Raspberry Pi 5 mechanical drawing; mass assumed incl. Active Cooler"),
    "jetson": Spec((100.0, 79.0, 31.0), 175.0,
                   source="Jetson Orin Nano Super dev kit; carrier PCB 100.00 +-0.13 x 79.00 +-0.13 x 1.57 "
                          "(SP-11324-001 drawing); top-side parts max 16.70 mm, underside max 4.30 mm; holes "
                          "only in NVIDIA reference design files - measure"),
    "boost_15v": Spec((40.6, 15.2, 4.6), 3.5,
                      source="Pololu U3V70F15 #2896: 2.9-15 V in, 15 V +-4 %, 7 A in typ, 80-95 % eff."),
    "buck_5v5a": Spec((25.4, 25.4, 9.5), 7.0, source="Pololu D36V50F5 (5 V, about 8 A at 12 V in)"),
    "imu": Spec((25.4, 22.86, 4.6), 2.5, _grid(20.32, 17.78), 2.5, "Adafruit BNO085 breakout #4754"),
    "mic_board": Spec((83.6, 34.0, 10.9), 12.0, ((-38.5, 14.6), (19.2, -14.3)), 2.2,
                      "Seeed ReSpeaker Lite (from its STEP model); mass assumed"),
    "speaker": Spec((50.0, 22.0, 45.0), 35.0, source="Seeed Mono Enclosed Speaker 4 ohm 5 W; mass assumed"),
    "toggle": Spec((13.0, 13.0, 22.0), 12.0, source="NKK S1A toggle (DC 30 V 20 A, M12 bushing); body size assumed"),
    # Body from the Eaton Bussmann HHL data sheet drawing (1.56 x 0.59 x 0.41 in), read from the drawing text
    # (medium confidence). The fuse goes in at one end under a strapped cover and both leads leave the other
    # end: ASSUMED from the product family, not stated in the research. Mass is the catalogue 0.04 lb, rounded,
    # leads included; a body-volume estimate gives about 10 g, so weigh one before trusting the budget.
    "fuse": Spec((39.6, 15.0, 10.4), HHL_CATALOGUE_G,
                 source="Eaton Bussmann HHL inline MINI holder (finder_r2 #11, #13)"),
    # F1: Eaton Bussmann HHM, the same body drawing with #12 leads; 2-30 A fuses, 32 V, 24 A continuous or 80 % of
    # the fuse, whichever is less. The Eaton SKU page lists 1.75 x 1 x 0.563 in for it: measure one on arrival.
    "fuse_hhm": Spec((39.6, 15.0, 10.4), HHM_MASS_G,
                     source="Eaton Bussmann HHM inline MINI holder, 12 AWG leads, 24 A (finder_r2 #12, #13)"),
    "wago_5way": Spec((30.0, 18.6, 8.4), 4.0, source="WAGO 221-415 lever connector, 5 ports (finder_r2 #4)"),
    # Bezel 9.5 x 1.0 and 26.6 mm behind the panel face from the Q8 drawing (medium confidence); mass ASSUMED.
    "panel_led": Spec((9.5, 9.5, 27.6), 3.0,
                      source="APEM Q8F1CXXR12E 8 mm panel LED (finder_r2 #16, #17); mass assumed"),
    "relay": Spec((22.0, 26.0, 25.0), 33.0, source="Panasonic CB1a-M-12V (40 A contact); size assumed"),
})

SERVO_AXIS_FROM_END = 9.5
SERVO_HORN_D = 16.0
SERVO_HORN_T = 3.0
SERVO_HORN_BOLT_CIRCLE = 12.0
SERVO_CASE_HOLES = (16.0, 30.0)          # M2 tapping holes at the case corners (width, length)
MIC_SPACING = 71.0
# Top-entry JST-PH speaker header on the microphone board's connector side, from the
# vendor STEP model: (centre x, centre y, size x, size y) in the board frame. It
# stands 6.8 mm above the PCB, so its plug has to pass through the wall behind it.
MIC_HEADER = (36.4, 0.0, 7.0, 8.0)
PCB_THICKNESS = 1.6
JETSON_PORT_ROW = (0.0, 32.0, 92.0, 14.0, 16.7)   # block of the carrier's connectors: top-side maximum 16.70 mm
JETSON_HEATSINK = (0.0, -4.0, 70.0, 46.0, 29.0)   # module, heatsink and fan (not from a drawing)


def _board(spec: Spec, blocks: tuple[tuple[float, float, float, float, float], ...] = ()) -> cq.Workplane:
    """PCB with mounting holes plus rectangular blocks (cx, cy, sx, sy, height)."""
    sx, sy, _ = spec.size
    board = cq.Workplane("XY").box(sx, sy, PCB_THICKNESS, centered=(True, True, False))
    if spec.holes:
        board = board.faces(">Z").workplane().pushPoints(list(spec.holes)).hole(spec.hole_d)
    for cx, cy, bx, by, height in blocks:
        block = cq.Workplane("XY").box(bx, by, height, centered=(True, True, False))
        board = board.union(block.translate((cx, cy, PCB_THICKNESS)))
    return board


def shoulder_servo() -> cq.Workplane:
    """Servo body with its output horn. Origin on the output axis at the horn-side face;
    body extends toward -Z, horn toward +Z; the long side runs along Y."""
    sx, sy, sz = SPEC["shoulder_servo"].size
    body = (
        cq.Workplane("XY").box(sx, sy, sz, centered=(True, True, False))
        .translate((0, SERVO_AXIS_FROM_END - sy / 2, -sz))
    )
    horn = cq.Workplane("XY").circle(SERVO_HORN_D / 2).extrude(SERVO_HORN_T)
    return body.union(horn)


def pi5() -> cq.Workplane:
    """Raspberry Pi 5 with Active Cooler, USB/Ethernet block and header."""
    blocks = ((6.0, 1.0, 56.0, 36.0, 12.0), (33.0, 0.0, 19.0, 52.0, 15.5), (-10.0, 24.5, 51.0, 5.0, 8.5))
    return _board(SPEC["pi5"], blocks)


def jetson() -> cq.Workplane:
    """Jetson Orin Nano developer kit: carrier, module with heatsink and fan, port row."""
    return _board(SPEC["jetson"], (JETSON_HEATSINK, JETSON_PORT_ROW))


def simple_board(key: str, block_height: float) -> cq.Workplane:
    """Generic module: PCB with one component block covering most of it."""
    sx, sy, _ = SPEC[key].size
    return _board(SPEC[key], ((0.0, 0.0, sx * 0.7, sy * 0.6, block_height),))


def block(key: str) -> cq.Workplane:
    """Plain box stand-in (switch, fuse holder, connector)."""
    sx, sy, sz = SPEC[key].size
    return cq.Workplane("XY").box(sx, sy, sz, centered=(True, True, False))


TOGGLE_BUSHING = (11.8, 9.0)       # diameter, length in front of the panel
TOGGLE_LEVER = (3.0, 11.0)
# M12 hex nut, 14 mm across flats and 16.2 across corners: (diameter of the circle a wrench needs, thickness).
TOGGLE_NUT = (17.0, 3.0)


PANEL_LED_HOLE_D = 8.0             # mounting hole of the Q8 indicator
PANEL_LED_BEZEL = (9.5, 1.0)       # flush bezel in front of the panel (diameter, height)
FUSE_PULL_MM = 12.0                # travel that takes a MINI blade fuse out of its holder
SIZE_ORDERS = ("xyz", "xzy", "yxz", "yzx", "zxy", "zyx")


def oriented_size(key: str, order: str) -> tuple[float, float, float]:
    """Envelope of a stand-in with its own X, Y, Z sizes laid along the design axes in
    the given order: 'xzy' puts the part's own Z size along design Y, and so on."""
    if order not in SIZE_ORDERS:
        raise ValueError(f"unknown axis order: {order}")
    size = dict(zip("xyz", SPEC[key].size))
    return size[order[0]], size[order[1]], size[order[2]]


def panel_led() -> cq.Workplane:
    """Panel indicator: panel face on Z = 0, bezel toward +Z, body and solder lugs behind."""
    bezel_d, bezel_h = PANEL_LED_BEZEL
    behind = SPEC["panel_led"].size[2] - bezel_h
    body = cq.Workplane("XY").circle(PANEL_LED_HOLE_D / 2).extrude(-behind)
    return body.union(cq.Workplane("XY").circle(bezel_d / 2).extrude(bezel_h))


def toggle(panel_thickness: float) -> cq.Workplane:
    """Panel toggle switch: panel plane on Z = 0, bushing and lever toward +Z, body behind.

    The panel nut sits on the far side of a panel of the given thickness. It is
    modelled as the circle a wrench sweeps, so the overlap check keeps that room free.
    """
    if not 0 < panel_thickness < TOGGLE_BUSHING[1] - TOGGLE_NUT[1]:
        raise ValueError(f"panel of {panel_thickness} mm leaves no thread for the toggle nut")
    sx, sy, sz = SPEC["toggle"].size
    body = cq.Workplane("XY").box(sx, sy, sz, centered=(True, True, False)).translate((0, 0, -sz))
    bushing = cq.Workplane("XY").circle(TOGGLE_BUSHING[0] / 2).extrude(TOGGLE_BUSHING[1])
    lever = cq.Workplane("XY").workplane(offset=TOGGLE_BUSHING[1]).circle(TOGGLE_LEVER[0] / 2).extrude(TOGGLE_LEVER[1])
    nut = cq.Workplane("XY").workplane(offset=panel_thickness).circle(TOGGLE_NUT[0] / 2).extrude(TOGGLE_NUT[1])
    return body.union(bushing).union(lever).union(nut)
