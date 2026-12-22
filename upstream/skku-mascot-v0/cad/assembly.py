"""Build the complete part list of the robot in the design frame."""
from __future__ import annotations

from functools import lru_cache

import cadquery as cq

from cad import actuators as act, anchors, frame, head, head_form, hip_guard, limbs
from cad import model as m, params as p, vitamins as v
from cad.base import load_group
from cad.model import Part
from cad.solid import CUT_MARGIN, box, rod, turned

# Masses of the reused PhoneBot groups (g). Servo mass is the datasheet value;
# the rest follow the mass model fitted to the paper's 1.8 kg total.
# 9 x XL430 + 4 x XC430 (hip roll, ankle pitch) + their cables: what the lower-body servos weigh.
SERVO_GROUP_MASS = act.XL430_COUNT * act.XL430_MASS_G + act.XC430_COUNT * act.XC430_MASS_G + act.SERVO_CABLE_MASS_G
# The group shape spreads its mass evenly over 13 equal cases, so it carries 13 x XL430; the XC430 differences sit
# at the hip-roll and ankle-pitch cases as point masses (cad.actuators.MASS_ITEMS, counted by cad.checks).
SERVO_GROUP_SHAPE_MASS = SERVO_GROUP_MASS - act.XC430_COUNT * act.XC430_EXTRA_G
BASE_PRINT_DENSITY = 0.991e-3                # effective g/mm^3 of the original printed parts
STEEL_DENSITY = 7.85e-3
BEARING_MASS = 21.7
TORSO_BASE_MASS = 57.5
BATTERY_MASS = 137.0
PHB_MASS = 17.0
U2D2_MASS = 9.0
STANDOFF_SET_MASS = 4.0
IMU_SPACER_SET_MASS = 1.2                    # 4 brass M2.5 spacers (assumed 0.3 g each)
IMU_SPACER_D = 5.0
HEAD_SHELL_TARGET_MASS = 150.0               # budget line of the dressed head: head form + fasteners + fabric cover
#   (the cover is the checks.EXTRAS point mass 'head_cover'; the reference head_shell carries no mass)
ARM_FILL = 0.25
SHELL_FILL = 1.0
STANDOFF_D = 5.5
COMPUTE_BOARDS = ("pi5", "jetson")
CHEST_NOTE = ("compute cartridge, PETG for heat; set the three pad screws with a 3 mm gauge (+0.1 / -0.0 mm: a "
              "screw that sits lower stops the cartridge short of home) and thread-lock them before the cartridge "
              "slides on")
BUCK_RIB_NOTE = "; converter ribs are provisional: bosses replace them once the board's hole positions are measured"
BATTERY_STOP_NOTE = ("closes the open (-X) end of the battery tray; one M3x16 screw (no longer: it ends 0.15 mm above "
                     "the tray's underside) into an M3 heat-set insert of the type the TorsoBase already uses in its "
                     "4.8 mm holes (5.6 x 3.8 mm), pressed into the spare tray hole before the tub goes on; pin in "
                     "the next hole; 2.5 mm L-key with the right arm raised; print top-face-down. The stop does not "
                     "hold the pack toward +X: fill the 11.5 mm at the tray's +X end with a foam block")
RELAY_FROM_SIDE_PLATE = 11.5                 # relay centre from the inside of the left (+X) side plate: 0.5 mm of air
RELAY_CENTER_Y = -24.0
RELAY_ABOVE_DECK = 12.6                      # relay centre above the deck: its underside is 0.1 mm off the deck
MIC_BLOCK_HEIGHT = 6.0                       # component block of each simple board stand-in, above its PCB
IMU_BLOCK_HEIGHT = 2.0
BUCK_BLOCK_HEIGHT = 7.0
HUB_NOTE = "arm fixed with an M3 self-tapping screw in a 2.5 mm pilot (no insert)"
IMU_SPACER_NOTE = ("4 x M2.5 male-female threaded spacer, 3 mm body, fitted to the board on the bench (nut on the "
                   "component side); M2.5x6 screws from outside the side plate, right arm raised")
TRAY_STANDOFF_SET_MASS = 3.0                 # 2 brass M3 x 16 hex standoffs (assumed 1.5 g each)
TRAY_NOTE = ("carries terminals J0, J1, J2 and its left apron backs fuse holders F1 and F3 (the front-left stack); "
             "no fuse is tied to the tray. Wire it on the bench, lower it straight in and fix it with two M3 screws "
             "on M3x16 standoffs on the power hub; the lid holds its rear end. To take it out: lid off, the two "
             "screws out, then straight up; the chest cartridge stays and so do the fuse holders. Wires leave the "
             "terminals sideways and rise only in the centre between the aprons (x -7.8..8): the lid is about 2 mm "
             "above the servos. Print as modelled with the J0 cradle on the bed: the plate, 3.05 mm up, the rear "
             "foot and the back wall stand on supports")
TRAY_STANDOFF_NOTE = "2 x M3 male-female, 16 mm body, on the power hub's two front corner holes"
# Fixed lower body: the PhoneBot legs and pelvis, the thrust bearing, the shoe pieces and the hip guard (it is
# screwed to the pelvis and does not turn with the torso).
LOWER_BODY_PREFIXES = ("phonebot_printed", "phonebot_servos", "phonebot_fasteners", "yaw_thrust_bearing", "shoe_",
                       "hip_guard_")

LEFT, RIGHT = 1, -1


def turns_with_torso(part_name: str) -> bool:
    """True for everything carried above the yaw joint (rotates with the torso)."""
    return not part_name.startswith(LOWER_BODY_PREFIXES)


def _toward_plus_x(wp: cq.Workplane) -> cq.Workplane:
    return wp.rotate((0, 0, 0), (0, 1, 0), 90)


def _toward_minus_x(wp: cq.Workplane) -> cq.Workplane:
    return wp.rotate((0, 0, 0), (0, 1, 0), -90)


def _toward_plus_y(wp: cq.Workplane) -> cq.Workplane:
    return wp.rotate((0, 0, 0), (1, 0, 0), -90).rotate((0, 0, 0), (0, 1, 0), 180)


def _toward_minus_z(wp: cq.Workplane) -> cq.Workplane:
    return wp.rotate((0, 0, 0), (1, 0, 0), 180)


def _is_pelvis_top(solid: cq.Shape) -> bool:
    return solid.isInside(cq.Vector(*p.MEASURED_PELVIS_TOP_PROBE))


@lru_cache(maxsize=1)
def pelvis_top_with_pilot() -> cq.Shape:
    """PhoneBot's PelvisTop as we print it: with the hip guard's lock pilot in the rear of its boss."""
    found = [solid for solid in load_group("printed").Solids() if _is_pelvis_top(solid)]
    if len(found) != 1:
        raise LookupError(f"expected one PelvisTop solid at {p.MEASURED_PELVIS_TOP_PROBE}, found {len(found)}")
    return hip_guard.cut_checked(found[0], [hip_guard.lock_pilot()], "pelvis_top")


def _phonebot_printed() -> cq.Shape:
    """PhoneBot's printed parts, the PelvisTop with its lock pilot."""
    solids = [pelvis_top_with_pilot() if _is_pelvis_top(solid) else solid
              for solid in load_group("printed").Solids()]
    return cq.Compound.makeCompound(solids)


def base_parts() -> list[Part]:
    """PhoneBot geometry reused (lower body, battery tray, power hub); the PelvisTop gets the lock pilot."""
    printed, fastener = _phonebot_printed(), load_group("fastener")
    pivot_x, pivot_y = p.MEASURED_U2D2_PIVOT
    u2d2 = load_group("u2d2").rotate(cq.Vector(pivot_x, pivot_y, 0), cq.Vector(pivot_x, pivot_y, 1), 180)
    return [
        Part("phonebot_printed", printed, m.BASE, m.COLOR_BASE_PRINT, printed.Volume() * BASE_PRINT_DENSITY,
             material="PLA", note="feet, leg links, hip brackets, pelvis; the PelvisTop carries the hip guard's "
                                  "lock pilot (2.1 mm, 6 mm deep, printable phonebot_pelvis_top)"),
        Part("phonebot_servos", load_group("servo"), m.BASE, m.COLOR_SERVO, SERVO_GROUP_SHAPE_MASS,
             note=act.SERVO_GROUP_NOTE),
        Part("phonebot_fasteners", fastener, m.BASE, m.COLOR_METAL, fastener.Volume() * STEEL_DENSITY),
        Part("yaw_thrust_bearing", load_group("bearing"), m.BASE, m.COLOR_METAL, BEARING_MASS),
        Part("torso_base", load_group("torso_base"), m.BASE, m.COLOR_BASE_PRINT, TORSO_BASE_MASS, material="PLA"),
        Part("battery_3s", load_group("battery"), m.BASE, m.COLOR_BATTERY, BATTERY_MASS, note="3S LiPo, original tray"),
        Part("u2d2_power_hub", load_group("phb"), m.BASE, m.COLOR_BOARD, PHB_MASS, note="original position"),
        Part("u2d2", u2d2, m.BASE, m.COLOR_BOARD, U2D2_MASS,
             note="turned 180 deg on the hub so its USB faces forward; cable needs a 90 deg plug at most 12 mm deep"),
    ]


def frame_parts(compute: str) -> list[Part]:
    chest_note = CHEST_NOTE + (BUCK_RIB_NOTE if compute == "pi5" else "")
    return [
        m.printed_part("torso_tub", frame.torso_tub()),
        m.printed_part("top_deck", frame.top_deck()),
        m.printed_part(f"chest_box_{compute}", frame.chest_box(compute), density=p.DENSITY_PETG, material="PETG",
                       note=chest_note),
        m.printed_part("speaker_clip", frame.speaker_clip()),
        m.printed_part("battery_stop", frame.battery_stop(), m.COLOR_NEW_ACCENT, note=BATTERY_STOP_NOTE),
        m.printed_part("wiring_tray", frame.wiring_tray(), m.COLOR_NEW_ACCENT, note=TRAY_NOTE),
        m.printed_part("neck_post", head.neck_post()),
        m.printed_part("head_wheel", head.head_wheel()),
    ]


def limb_parts() -> list[Part]:
    parts = []
    for side, tag in ((LEFT, "left"), (RIGHT, "right")):
        parts.append(m.printed_part(f"shoulder_hub_{tag}", limbs.shoulder_hub(side), note=HUB_NOTE))
        parts.append(m.printed_part(f"arm_{tag}", limbs.arm(side), m.COLOR_SHELL, p.DENSITY_LW_PLA, ARM_FILL, "LW-PLA"))
        for front, name in ((True, "toe"), (False, "heel")):
            parts.append(m.printed_part(f"shoe_{name}_{tag}", limbs.shoe_cap(side, front), m.COLOR_SOFT,
                                        p.DENSITY_TPU, SHELL_FILL, "TPU"))
    return parts


def _purchased(key: str, name: str, obj: cq.Workplane | cq.Shape, color: m.Color = m.COLOR_BOARD) -> Part:
    spec = v.SPEC[key]
    return m.purchased_part(name, obj, spec.mass_g, color, note=spec.source)


def _centered_box(key: str, center: tuple[float, float, float]) -> cq.Workplane:
    sx, sy, sz = v.SPEC[key].size
    cx, cy, cz = center
    return box((cx - sx / 2, cx + sx / 2), (cy - sy / 2, cy + sy / 2), (cz - sz / 2, cz + sz / 2))


def _hub_standoffs() -> cq.Shape:
    """Four M3 male-female hex standoffs between the tub deck and the power hub."""
    deck_top = p.MEASURED_TB_TOP_Z + p.DECK_THICKNESS
    posts = [rod("Z", (x, y, deck_top), p.PHB_STANDOFF, STANDOFF_D).val() for x, y in p.MEASURED_TB_TOP_HOLES]
    return cq.Compound.makeCompound(posts)


def _tray_standoffs() -> cq.Shape:
    """The M3 x 16 standoffs between the power hub's PCB and the wiring tray."""
    posts = [rod("Z", (x, y, p.MEASURED_PHB_PCB_TOP_Z), p.TRAY_STANDOFF, STANDOFF_D).val()
             for x, y in frame.tray_standoff_points()]
    return cq.Compound.makeCompound(posts)


def seat_box(seat: p.Seat) -> cq.Workplane:
    """Box stand-in of a circuit part on its seat."""
    sx, sy, sz = v.oriented_size(seat.key, seat.order)
    cx, cy, cz = seat.center
    return box((cx - sx / 2, cx + sx / 2), (cy - sy / 2, cy + sy / 2), (cz - sz / 2, cz + sz / 2))


def circuit_parts(compute: str) -> list[Part]:
    """Fuse holders, distribution terminals and the indicator that the circuit needs.
    F6 exists only with the Pi 5: the Jetson takes 15 V from the boost converter boost_15v on the
    cartridge's +X wall."""
    seats = {**p.CIRCUIT_SEATS, **(p.PI5_ONLY_SEATS if compute == "pi5" else p.JETSON_ONLY_SEATS)}
    led_x, led_z = p.LED_CENTER
    led = _toward_plus_y(v.panel_led()).translate((led_x, p.TUB_Y[1], led_z))
    parts = [m.purchased_part(name, seat_box(seat), v.SPEC[seat.key].mass_g, m.COLOR_NEW_ACCENT,
                              note=f"{v.SPEC[seat.key].source}; held by: {seat.anchor}")
             for name, seat in seats.items()]
    parts.append(m.purchased_part("tray_standoffs", _tray_standoffs(), TRAY_STANDOFF_SET_MASS, m.COLOR_METAL,
                                  note=TRAY_STANDOFF_NOTE))
    parts.append(_purchased("panel_led", "motor_rail_led", led, m.COLOR_NEW_ACCENT))
    return parts


def place_imu(board: cq.Workplane) -> cq.Workplane:
    """Move geometry given in the IMU board's own frame to where the board sits: on
    spacers on the inside of the right (-X) side plate, turned by IMU_BOARD_TO_DESIGN."""
    inner = p.TUB_HALF_WIDTH - p.SIDE_PLATE_THICKNESS
    y, z = p.IMU_CENTER
    return turned(board, p.IMU_BOARD_TO_DESIGN).translate((-inner + p.IMU_STANDOFF, y, z))


def _imu_spacers() -> cq.Shape:
    """Four M2.5 threaded spacers between the side plate and the IMU board."""
    inner = p.TUB_HALF_WIDTH - p.SIDE_PLATE_THICKNESS
    posts = []
    for y, z in frame.imu_hole_points():
        bore = rod("X", (-inner - CUT_MARGIN, y, z), p.IMU_STANDOFF + 2 * CUT_MARGIN, v.SPEC["imu"].hole_d)
        posts.append(rod("X", (-inner, y, z), p.IMU_STANDOFF, IMU_SPACER_D).cut(bore).val())
    return cq.Compound.makeCompound(posts)


def _buck_converter(chest_inner: float) -> Part:
    """5 V converter under the Pi cartridge's roof: board up against the two ribs, 1 mm off the front wall."""
    roof = p.CHEST_Z[1] - p.CHEST_WALL
    y = chest_inner + frame.BUCK_WALL_GAP + v.SPEC["buck_5v5a"].size[1] / 2
    board = _toward_minus_z(v.simple_board("buck_5v5a", BUCK_BLOCK_HEIGHT)).translate(
        (0, y, roof - frame.BUCK_AIR_GAP))
    return _purchased("buck_5v5a", "buck_5v5a", board)


def electronics_parts(compute: str) -> list[Part]:
    """Purchased components placed where the frame expects them."""
    inner = p.TUB_HALF_WIDTH - p.SIDE_PLATE_THICKNESS
    shoulder = (p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z)
    deck_top = p.MEASURED_TB_TOP_Z + p.DECK_THICKNESS
    chest_front = frame.chest_front_y(compute)
    chest_inner = chest_front + p.CHEST_WALL
    board = v.pi5() if compute == "pi5" else v.jetson()
    mic_y = chest_front - p.MIC_STANDOFF - v.PCB_THICKNESS
    speaker_y = p.TUB_Y[1] + frame.CLIP_FOAM_GAP + v.SPEC["speaker"].size[1] / 2
    sw_x, sw_z = p.SWITCH_CENTER
    parts = [
        m.purchased_part("hub_standoffs", _hub_standoffs(), STANDOFF_SET_MASS, m.COLOR_METAL,
                         note="4 x M3 male-female, 6 mm body"),
        _purchased("shoulder_servo", "shoulder_servo_left",
                   _toward_plus_x(v.shoulder_servo()).translate((inner, *shoulder)), m.COLOR_SERVO),
        _purchased("shoulder_servo", "shoulder_servo_right",
                   _toward_minus_x(v.shoulder_servo()).translate((-inner, *shoulder)), m.COLOR_SERVO),
        _purchased(compute, f"compute_{compute}",
                   _toward_plus_y(board).translate((p.COMPUTE_OFFSET_X[compute], chest_inner + p.COMPUTE_STANDOFF,
                                                    p.COMPUTE_CENTER_Z[compute]))),
        _purchased("mic_board", "mic_board", _toward_plus_y(v.simple_board("mic_board", MIC_BLOCK_HEIGHT)).translate(
            (0, mic_y, p.MIC_BOARD_CENTER_Z))),
        _purchased("imu", "imu_bno085", place_imu(v.simple_board("imu", IMU_BLOCK_HEIGHT))),
        m.purchased_part("imu_spacers", _imu_spacers(), IMU_SPACER_SET_MASS, m.COLOR_METAL, note=IMU_SPACER_NOTE),
        _purchased("speaker", "speaker", _centered_box("speaker", (0, speaker_y, p.SPEAKER_CENTER_Z)), m.COLOR_SERVO),
        _purchased("relay", "estop_relay", _centered_box(
            "relay", (inner - RELAY_FROM_SIDE_PLATE, RELAY_CENTER_Y, deck_top + RELAY_ABOVE_DECK)), m.COLOR_NEW_ACCENT),
        _purchased("toggle", "main_switch",
                   _toward_plus_y(v.toggle(p.SWITCH_PANEL_THICKNESS)).translate(
                       (sw_x, p.TUB_Y[1] - p.SWITCH_PANEL_THICKNESS, sw_z)),
                   m.COLOR_NEW_ACCENT),
    ]
    if compute == "pi5":                                    # the Jetson takes 15 V from boost_15v instead
        parts.append(_buck_converter(chest_inner))
    return parts


def costume_support_parts() -> list[Part]:
    """What the costume hangs on: the head form (rib lantern) with its fasteners, and the snap studs."""
    return [*head_form.parts(), anchors.snap_studs()]


def reference_parts() -> list[Part]:
    return [m.reference_part("head_shell", head.head_shell(), 0.0, m.COLOR_SHELL,
                             note="dressed head envelope (fabric cover over the head form), no mass of its own: "
                                  "the cover is counted as the point mass head_cover")]


def all_parts(compute: str = "pi5") -> list[Part]:
    """Every part of the V0 robot with the chosen compute cartridge ('pi5' or 'jetson')."""
    if compute not in COMPUTE_BOARDS:
        raise ValueError(f"unknown compute board: {compute}")
    return [*base_parts(), *frame_parts(compute), *limb_parts(), *hip_guard.parts(), *electronics_parts(compute),
            *circuit_parts(compute), *costume_support_parts(), *reference_parts()]
