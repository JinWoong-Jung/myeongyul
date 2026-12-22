"""Torso frame that replaces PhoneBot's phone mount.

Printed parts, all bolted (no glue) so each can be reprinted alone:
  torso_tub     - deck on the four TorsoBase top inserts + side plates + rear plate
                  (print deck-down; corner blocks are chamfered and the bumper ribs
                  start on the bed, so no supports are needed)
  top_deck      - 6 mm lid carrying the neck post
  chest_box     - front cartridge: compute board inside, microphone board outside
                  (one variant per compute board; PETG; print front-wall-down)
  speaker_clip  - strap holding the enclosed speaker on the rear plate
  battery_stop  - block that closes the open end of the battery tray
  wiring_tray   - removable carrier for the distribution terminals and the front fuse holders
"""
from __future__ import annotations

import math
from types import MappingProxyType

import cadquery as cq

from cad import params as p
from cad import vitamins as v
from cad.solid import (CUT_MARGIN, FUSE_OVERLAP, Point2, Range, box, cut_all, fuse_all, prism_x, prism_y, prism_z,
                       rod)

CORNER_BLOCK = 9.0
CORNER_BLOCK_HEIGHT = 16.0
LID_INSERT_DEPTH = 8.0                    # insert bores in the top of the four corner blocks
CHEST_INSERT_DEPTH = 7.0                  # insert bores in the front of the two front corner blocks: 1 mm of bore
#   beyond the tip of the M3 x 12 lock screw (at 6.0 the tip met the bore bottom before the head clamped)
CHEST_SCREW_Z = p.TUB_TOP_Z - 12.0        # chest-to-tub screws, below the lid insert bores
HORN_WINDOW_D = 17.0                      # horn is 16 mm; leaves 1.4 mm of wall to the case screws
NECK_CABLE_BORE = 24.0
NECK_BOSS = (9.0, 4.0)                    # under-lid boss (diameter, height): 9 mm of insert depth
NECK_BOSS_FLOOR = 1.0                     # closed bottom left under each neck insert bore
INSERT_BOSS = (8.0, 3.0)
COMPUTE_STANDOFF_D = 6.0
LUG_DEPTH = 6.0
LUG_HALF_WIDTH = 4.5                      # chest lug around its screw (X)
LUG_HALF_HEIGHT = 5.0                     # chest lug around its screw (Z)
LOCK_HEAD_POCKET_D = 6.0                  # bore for the M3 socket head (5.5 mm) from the cartridge's inner front face
#   to the lug seat: the captive screw slides in along it before the board goes in; 1.0 mm of side wall outside it
ORING_COUNTERBORE = (5.0, 1.0)            # (diameter, depth) on the lug's back face: an O-ring on the shank (2.5 x 1
#   mm assumed) keeps the lock screw captive in the lug
CLIP_FOOT_X = 32.5                        # clip screws; with the 3.5 mm foot tail this leaves 9 mm to the toggle axis
CLIP_FOOT_TAIL = 3.5                      # foot length beyond the screw axis
CLIP_BAND = 12.0
CLIP_WALL = 3.0
CLIP_FOAM_GAP = 1.3                       # room for a 1 mm foam pad between speaker and plate
GROMMET_D = 8.0
BUMPER_WIDTH = 3.0                        # ribs on the plate edges; their inner faces are 9 mm from the toggle axis
SWITCH_SEAT_GAP = 0.5                     # clearance around the toggle body where the rear plate is thinned
MIC_SLOT_MARGIN = 1.5                     # opening around the microphone board's speaker header
MIC_SLOT_FROM_SIDE_WALL = 2.0             # the opening starts here so the board's USB-C cable can turn in
TIE_SLOT = (1.5, 3.5)
LEFT_CABLE_SLOT_Y = (-10.0, 2.0)          # +X side: in front of the toggle body
RIGHT_CABLE_SLOT_Y = (10.0, 20.0)         # -X side: behind the battery's exit path
RELAY_TIE_Y = (-33.0, -15.0)
RELAY_TIE_Z = 354.0
LEG_CABLE_SLOT_X = (34.0, 46.0)           # distance from the centre plane, both sides
VENT_WINDOW_Y = (-34.0, -12.0)            # opening in the -X side plate
VENT_WINDOW_SILL = 4.0                    # its lower edge above the deck
VENT_WINDOW_TOP_Z = 368.0
PORT_WINDOW_HALF_HEIGHT = 27.0            # -X chest wall, open to the back: the board's plugs slide in with it
PORT_WINDOW_TOP_MAX_Z = CHEST_SCREW_Z - LUG_HALF_HEIGHT   # the window stops under the -X lock lug: on the Jetson
#   (centre z 358.5) it reached z 385.5 and cut through the lug, its head seat and the wall outside the head bore
SD_WINDOW_Y = (-3.0, 4.0)                 # +X chest wall, measured from the board's mounting plane
SD_WINDOW_HALF_HEIGHT = 8.0
ROOF_SLOTS = MappingProxyType({           # X ranges of the openings in the chest roof
    "pi5": ((-30.0, -16.0), (16.0, 30.0)),   # the cable tie that holds the 5 V converter goes through them
    "jetson": ((-48.0, -3.0), (3.0, 48.0)),  # the Jetson's connector row faces up; the 6 mm web keeps the
})                                           # roof strip behind the slots to two 45 mm bridges
ROOF_SLOT_END_MARGIN = 4.0                # roof left in front of and behind the slots
FLOOR_VENT_HALF_WIDTH = 30.0              # bottom vent, also the cable exit
FLOOR_VENT_MARGINS = (4.0, 6.0)           # floor left in front of / behind the vent
FOOT_HALF_WIDTH = 6.0                     # chest feet on the TorsoBase front pads
FOOT_REACH = 4.5                          # how far a foot reaches behind the cartridge
FORK_OPEN_BEYOND = 5.0                    # the fork slot runs past the foot tip, so its mouth is open
FOOT_SEAT_Y = (-3.4, 2.8)                 # raised seat under the pad-screw head: from / to, seen from the screw axis
BUCK_AIR_GAP = 3.0                        # 5 V converter: free height between its board and the chest roof
BUCK_WALL_GAP = 1.0                       # ... and between its board and the chest front wall
BUCK_RIB_X = (9.5, 11.5)                  # each roof rib, distance from the centre plane: on the board's edge strips
BUCK_RIB_REAR_MARGIN = 2.0                # the ribs end this far before the cartridge's open back
BUCK_STOP_DROP = 2.1                      # the end stop reaches this far below the ribs: past the 1.6 mm board
BUCK_LID_RELIEF = (0.5, 1.0, 1.0)         # notch in the lid's front edge behind the converter board: margin beside
#   the board, depth, height above the board. Without it the board's rear edge is 0.1 mm from the lid and its bosses.
BATTERY_STOP_GAP = 0.5                    # between the pack's end face and the stop (foam pad if the pack is short)
BATTERY_STOP_DEPTH = 14.9                 # X size of the block: out to 0.1 mm inside the tray edge, so the screw
#   stands 6.9 mm from the edge the block tips about and sees less than the pack force (it was 12.0 / 4.0 mm / x1.5)
BATTERY_STOP_Y = (-25.5, -0.5)            # leaves the rear 10 mm of the pack's end face open for its leads
BATTERY_STOP_TOP_Z = 317.0                # higher than the pack can lift under the tub deck
BATTERY_STOP_PIN = (4.6, 3.0)             # locating pin in a 4.8 mm tray hole (diameter, length)
BATTERY_STOP_TIE_X = (-42.5, -39.0)       # tie slot through the stop (along Y) for the XT60 pigtail and the alarm:
#   1.8 mm of print to the screw hole (it was 0.4 mm) and 1.0 mm to the face the pack meets
BATTERY_STOP_TIE_Z = 313.5
STACK_TIE_X = (-42.75, -34.75)            # deck slots: one tie each round the front-left stack (F1, F3 and the
#   harness PPTCs on top)
STACK_TIE_Y = -29.6                       # just behind the holders' backs; nothing of the TorsoBase is under it
BATTERY_LEAD_SLOT = ((-53.0, -47.3), (-38.5, -29.8))   # deck slot (x, y ranges) right at F1's lead end: the
#   battery leads W01 (12 AWG HHM lead, 4.5 mm at most) and W17 (16 AWG, 3.5 mm) come straight up from the XT60
#   side by side; the slot opens through the deck's front edge (y -38.0) and reaches the side plate's inner face,
#   so no thin deck strip is left; 1.2 mm round W01 across, 0.2 mm along; 4.55 mm of deck to the nearer tie slot
F6_TIE_Y = (-53.1, -40.8)                 # +X wall of the Pi cartridge, in front of and behind fuse holder F6
F6_TIE_Z = (331.0, 351.0)
BOOST_RIB_LENGTH = 1.5                    # Jetson boost board: ribs under its two short ends (assumed free strips)
BOOST_TIE_GAP = 0.5                       # its tie slots start this far beyond the board's ends
TRAY_REACH_X = 29.5                       # plate edges stay 0.5 mm inside the shoulder servos' backs
TRAY_FRONT_Y = -21.5                      # rear edge of the two standoff pads, outside the neck cable column
TRAY_PAD_INNER_X = 12.5                   # the pads and strips keep this far from the centre plane
TRAY_APRON = MappingProxyType({           # x range, front face y, top z; the left one backs the F1 / F3 stack
    "left": ((-19.5, -7.8), -29.7, 391.5),
    "right": ((8.0, 19.5), -29.3, 390.5),
})
TRAY_APRON_THICKNESS = 1.5
TRAY_J0_X = (-29.5, 0.6)                  # cradle of the two J0 connectors, lower than the plate. It starts 0.5 mm
#   inside the right shoulder servo's back (x -30): nothing of the tray is under that servo, so the tray lifts out
TRAY_J0_LINK_WIDTH = 1.5                  # rib under the -X end of J0 a that ties the ledge to the back wall
TRAY_J0_Z = (365.5, 367.0)                # its front ledge; the connectors clear the hub's switch rocker (366.9)
TRAY_J0_LEDGE_Y = (-4.3, -1.3)
TRAY_J0_WEB = 1.2                         # web that hangs the ledge from the left strip
TRAY_J0_WEB_X = (-23.5, -16.5)            # web and left strip: between the hub's screw terminal and its TTL ports
TRAY_J0_BACK_Y = (14.5, 16.0)
TRAY_J0_BACK_TOP_Z = 383.8
TRAY_LANE_X = 11.4                        # inner edge of the J1 / J2 pocket floor
TRAY_LANE_Y = (-13.9, 17.8)
TRAY_LANE_FLOOR_TOP_Z = 372.75
TRAY_LANE_STOP_X = (12.5, 19.9)           # front stop and keeper lip: short of the servo plug zone
TRAY_LANE_STOP_TOP_Z = 391.3
TRAY_LANE_LIP = (2.0, 1.1)                # keeper lip over the upper connector (reach, thickness)
TRAY_LANE_REAR_STOP = ((12.5, 19.5), 380.0)   # stop behind the connectors (x range, top): beside the screw head
TRAY_REAR_FOOT = ((12.0, 18.0), (0.0, 10.0))   # rests on the flat top of the U2D2 case (x, y ranges)
TRAY_FOOT_GAP = 0.05
TRAY_LID_POST = ((8.0, 10.9), (14.6, 17.8))    # the closed lid holds the tray's rear end down (x, y ranges)
TRAY_LID_POST_GAP = 0.4
TRAY_STOP_THICKNESS = 1.1


def _inner_half_width() -> float:
    return p.TUB_HALF_WIDTH - p.SIDE_PLATE_THICKNESS


def lid_screw_points() -> list[tuple[float, float]]:
    """XY centres of the four lid screws (middle of each tub corner block)."""
    x = _inner_half_width() - CORNER_BLOCK / 2
    y_front = p.TUB_Y[0] + CORNER_BLOCK / 2
    y_rear = p.TUB_Y[1] - p.SIDE_PLATE_THICKNESS - CORNER_BLOCK / 2
    return [(sx * x, y) for sx in (1, -1) for y in (y_front, y_rear)]


def servo_screw_offsets() -> list[tuple[float, float]]:
    """(dz, dy) of the four servo case screws relative to the shoulder axis."""
    width, length = v.SERVO_CASE_HOLES
    near = v.SERVO_AXIS_FROM_END - (v.SPEC["shoulder_servo"].size[1] - length) / 2
    return [(dz, dy) for dz in (width / 2, -width / 2) for dy in (near, near - length)]


def imu_hole_points() -> list[tuple[float, float]]:
    """(y, z) of the IMU mounting holes on the right (-X) side plate."""
    (ax, ay), *_ = v.SPEC["imu"].holes
    cy, cz = p.IMU_CENTER
    return [(cy + sy * abs(ay), cz + sz * abs(ax)) for sy in (1, -1) for sz in (1, -1)]


def _corner_blocks() -> list[cq.Workplane]:
    """Lid/chest screw blocks in the four top corners, with a 45 deg chamfer underneath."""
    inner = _inner_half_width()
    y_front, y_rear = p.TUB_Y[0], p.TUB_Y[1] - p.SIDE_PLATE_THICKNESS
    top, low = p.TUB_TOP_Z, p.TUB_TOP_Z - CORNER_BLOCK_HEIGHT
    blocks = []
    for sign in (1, -1):
        wall = sign * (inner + FUSE_OVERLAP)
        tip = sign * (inner - CORNER_BLOCK)
        profile = [(wall, low - CORNER_BLOCK), (wall, top), (tip, top), (tip, low)]
        blocks.append(prism_y(profile, (y_front, y_front + CORNER_BLOCK)))
        blocks.append(prism_y(profile, (y_rear - CORNER_BLOCK, y_rear + FUSE_OVERLAP)))
    return blocks


def _tub_pieces() -> list[cq.Workplane]:
    """Deck, side and rear plates, corner blocks, bumper ribs and clip-insert bosses."""
    hw, t = p.TUB_HALF_WIDTH, p.SIDE_PLATE_THICKNESS
    z0, z1 = p.MEASURED_TB_TOP_Z, p.TUB_TOP_Z
    y0, y1 = p.TUB_Y
    deck_top = z0 + p.DECK_THICKNESS
    boss_d, boss_h = INSERT_BOSS
    return [
        box((-hw, hw), (y0, y1), (z0, deck_top)),
        box((hw - t, hw), (y0, y1), (z0, z1)),
        box((-hw, -hw + t), (y0, y1), (z0, z1)),
        box((-hw, hw), (y1 - t, y1), (z0, z1)),
        *_corner_blocks(),
        *[box(tuple(sorted((sx * hw, sx * (hw - BUMPER_WIDTH)))), (y1 - FUSE_OVERLAP, p.BUMPER_REACH), (z0, z1))
          for sx in (1, -1)],                              # bumper ribs: from the print bed up, so nothing overhangs
        *[rod("Y", (x, y1 - t - boss_h, p.SPEAKER_CENTER_Z), boss_h + FUSE_OVERLAP, boss_d)
          for x in (CLIP_FOOT_X, -CLIP_FOOT_X)],
    ]


def _side_plate_cutters() -> list[cq.Workplane]:
    """Shoulder horn windows and case screws, IMU screw holes, vent window, relay tie slots."""
    hw, t = p.TUB_HALF_WIDTH, p.SIDE_PLATE_THICKNESS
    deck_top = p.MEASURED_TB_TOP_Z + p.DECK_THICKNESS
    through_plate = t + 2 * CUT_MARGIN
    left_plate = (hw - t - CUT_MARGIN, hw + CUT_MARGIN)
    right_plate = (-hw - CUT_MARGIN, -hw + t + CUT_MARGIN)
    cutters = []
    for x_start in (left_plate[0], right_plate[0]):
        cutters.append(rod("X", (x_start, p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z), through_plate, HORN_WINDOW_D))
        for dz, dy in servo_screw_offsets():
            centre = (x_start, p.SHOULDER_AXIS_Y + dy, p.SHOULDER_AXIS_Z + dz)
            cutters.append(rod("X", centre, through_plate, p.M2_CLEARANCE))
    for y, z in imu_hole_points():                         # IMU: M2.5 screws from outside into threaded spacers
        cutters.append(rod("X", (right_plate[0], y, z), through_plate, p.M25_CLEARANCE))
    cutters.append(box(right_plate, VENT_WINDOW_Y, (deck_top + VENT_WINDOW_SILL, VENT_WINDOW_TOP_Z)))
    for y in RELAY_TIE_Y:                                  # cable-tie slots for the relay
        cutters.append(box(left_plate, (y, y + TIE_SLOT[0]), (RELAY_TIE_Z, RELAY_TIE_Z + TIE_SLOT[1])))
    return cutters


def switch_seat() -> tuple[Range, Range]:
    """(x, z) ranges of the pocket on the inside of the rear plate that thins it to
    SWITCH_PANEL_THICKNESS for the toggle. It follows the toggle body, so it stays
    clear of the clip insert and of the E-stop jack hole."""
    body_x, body_z, _ = v.SPEC["toggle"].size
    sw_x, sw_z = p.SWITCH_CENTER
    half_x, half_z = body_x / 2 + SWITCH_SEAT_GAP, body_z / 2 + SWITCH_SEAT_GAP
    return (sw_x - half_x, sw_x + half_x), (sw_z - half_z, sw_z + half_z)


def _rear_plate_cutters() -> list[cq.Workplane]:
    """Toggle hole and seat, E-stop jack, speaker lead, indicator, clip inserts."""
    t = p.SIDE_PLATE_THICKNESS
    y1 = p.TUB_Y[1]
    inside = y1 - t - CUT_MARGIN
    through_plate = t + 2 * CUT_MARGIN
    _, boss_h = INSERT_BOSS
    sw_x, sw_z = p.SWITCH_CENTER
    seat_x, seat_z = switch_seat()
    jack_x, jack_z = p.ESTOP_JACK_CENTER
    lead_x, lead_z = p.SPEAKER_LEAD_HOLE
    cutters = [
        rod("Y", (sw_x, inside, sw_z), through_plate, p.SWITCH_HOLE_D),
        box(seat_x, (inside, y1 - p.SWITCH_PANEL_THICKNESS), seat_z),
        rod("Y", (jack_x, inside, jack_z), through_plate, p.ESTOP_JACK_D),
        rod("Y", (lead_x, inside, lead_z), through_plate, GROMMET_D),
        rod("Y", (p.LED_CENTER[0], inside, p.LED_CENTER[1]), through_plate, v.PANEL_LED_HOLE_D),
    ]
    for x in (CLIP_FOOT_X, -CLIP_FOOT_X):
        cutters.append(rod("Y", (x, y1 - t - boss_h + FUSE_OVERLAP, p.SPEAKER_CENTER_Z), t + boss_h, p.M3_INSERT_BORE))
    return cutters


def _deck_and_block_cutters() -> list[cq.Workplane]:
    """TorsoBase screws, lid and chest inserts in the corner blocks, leg-cable, stack-tie and battery-lead slots."""
    z0, z1 = p.MEASURED_TB_TOP_Z, p.TUB_TOP_Z
    y0 = p.TUB_Y[0]
    deck_top = z0 + p.DECK_THICKNESS
    through_deck = (z0 - CUT_MARGIN, deck_top + CUT_MARGIN)
    slot_near, slot_far = LEG_CABLE_SLOT_X
    cutters = [rod("Z", (x, y, through_deck[0]), p.DECK_THICKNESS + 2 * CUT_MARGIN, p.M3_CLEARANCE)
               for x, y in p.MEASURED_TB_TOP_HOLES]
    for x, y in lid_screw_points():
        cutters.append(rod("Z", (x, y, z1 - LID_INSERT_DEPTH), LID_INSERT_DEPTH + CUT_MARGIN, p.M3_INSERT_BORE))
        if y < 0:                                          # chest cartridge screws enter from the front, on
            start = (math.copysign(p.CHEST_LOCK_X, x), y0 - CUT_MARGIN, CHEST_SCREW_Z)   # their own axis
            cutters.append(rod("Y", start, CHEST_INSERT_DEPTH + CUT_MARGIN, p.M3_INSERT_BORE))
    cutters.append(box((slot_near, slot_far), LEFT_CABLE_SLOT_Y, through_deck))             # leg-cable slots
    cutters.append(box((-slot_far, -slot_near), RIGHT_CABLE_SLOT_Y, through_deck))
    for x in STACK_TIE_X:                                  # tie slots for the front-left fuse holders
        cutters.append(box((x, x + TIE_SLOT[1]), (STACK_TIE_Y, STACK_TIE_Y + TIE_SLOT[0]), through_deck))
    cutters.append(box(*BATTERY_LEAD_SLOT, through_deck))
    return cutters


def torso_tub() -> cq.Workplane:
    """Deck + side plates + rear plate, open to the front and the top."""
    body = fuse_all(_tub_pieces(), "torso_tub")
    return cut_all(body, [*_deck_and_block_cutters(), *_side_plate_cutters(), *_rear_plate_cutters()])


def _lid_front_edge_cutters() -> list[cq.Workplane]:
    """Trim of the lid's front edge. Nothing may stand in front of it (the two front
    insert bosses would, by 0.06 mm), and a shallow notch keeps the lid and those
    bosses 1.1 mm off the rear edge of the Pi cartridge's 5 V converter."""
    hw, y_front = p.TUB_HALF_WIDTH, p.TUB_Y[0]
    boss_d, boss_h = NECK_BOSS
    below_bosses = p.TUB_TOP_Z - boss_h - CUT_MARGIN
    beside, depth, above = BUCK_LID_RELIEF
    half = v.SPEC["buck_5v5a"].size[0] / 2 + beside
    relief_top = p.CHEST_Z[1] - p.CHEST_WALL - BUCK_AIR_GAP + above
    full_width, full_height = (-hw - CUT_MARGIN, hw + CUT_MARGIN), (below_bosses, p.FRAME_TOP_Z + CUT_MARGIN)
    return [
        box(full_width, (y_front - boss_d, y_front), full_height),
        box((-half, half), (y_front - CUT_MARGIN, y_front + depth), (below_bosses, relief_top)),
    ]


def top_deck() -> cq.Workplane:
    """Lid of the tub: carries the neck flange on four deep inserts."""
    hw = p.TUB_HALF_WIDTH
    z = (p.TUB_TOP_Z, p.FRAME_TOP_Z)
    boss_d, boss_h = NECK_BOSS
    pieces = [box((-hw, hw), p.TUB_Y, z)]
    pieces += [rod("Z", (x, y, z[0] - boss_h), boss_h + FUSE_OVERLAP, boss_d) for x, y in p.neck_bolt_points()]
    plate = fuse_all(pieces, "top_deck")
    through = p.LID_THICKNESS + 2 * CUT_MARGIN
    cutters = [rod("Z", (x, y, z[0] - CUT_MARGIN), through, p.M3_CLEARANCE) for x, y in lid_screw_points()]
    cutters.append(rod("Z", (0, p.HEAD_CENTER_Y, z[0] - CUT_MARGIN), through, NECK_CABLE_BORE))
    cutters += [rod("Z", (x, y, z[0] - boss_h + NECK_BOSS_FLOOR), p.LID_THICKNESS + boss_h, p.M3_INSERT_BORE)
                for x, y in p.neck_bolt_points()]
    return cut_all(plate, [*cutters, *_lid_front_edge_cutters()])


def chest_front_y(kind: str) -> float:
    """Outer face (Y) of the chest cartridge front wall for the given compute board."""
    return p.TUB_Y[0] - p.CHEST_INNER_DEPTH[kind] - p.CHEST_WALL


def compute_hole_points(kind: str) -> list[tuple[float, float]]:
    """(x, z) of the compute board's mounting holes as seen on the chest front wall."""
    return [(p.COMPUTE_OFFSET_X[kind] - hx, p.COMPUTE_CENTER_Z[kind] + hy) for hx, hy in v.SPEC[kind].holes]


def mic_hole_points() -> list[tuple[float, float]]:
    """(x, z) of the microphone board's two mounting holes on the chest front wall.

    The board is mounted with its microphones forward and its connector side
    toward the wall (checked against the vendor STEP model), so seen from the
    front its own X axis is mirrored.
    """
    return [(-hx, p.MIC_BOARD_CENTER_Z + hy) for hx, hy in v.SPEC["mic_board"].holes]


def mic_cable_slot() -> tuple[Range, Range]:
    """(x, z) ranges of the cable opening in the chest front wall.

    It runs from just inside the -X side wall, where the board's USB-C cable turns
    in, to past the top-entry speaker header, whose plug passes through the wall.
    """
    cx, cy, sx, sy = v.MIC_HEADER
    x_wall = -p.TUB_HALF_WIDTH + p.CHEST_WALL + MIC_SLOT_FROM_SIDE_WALL
    x_header = -(cx - sx / 2) + MIC_SLOT_MARGIN            # mirrored X, see mic_hole_points
    half_z = sy / 2 + MIC_SLOT_MARGIN
    centre_z = p.MIC_BOARD_CENTER_Z + cy
    return (x_wall, x_header), (centre_z - half_z, centre_z + half_z)


def _foot_seat(x: float, boss_y: float, y_tip: float) -> cq.Workplane:
    """Raised seat on top of a chest foot. Under the pad-screw head it is as thick as
    the gap the screw is set to (line-to-line when the cartridge is home); toward the
    fork mouth it falls to the plain floor thickness, so the head enters with 0.6 mm to
    spare. The front edge is a 45 deg lead-in: no ledge when printed front-wall-down."""
    floor_top = p.CHEST_Z[0] + p.CHEST_WALL
    seat_top = p.CHEST_Z[0] + p.PAD_SCREW_PROUD
    y_front, y_rear = boss_y + FOOT_SEAT_Y[0], boss_y + FOOT_SEAT_Y[1]
    lead_in = seat_top - floor_top
    profile = [(y_front - lead_in, floor_top - FUSE_OVERLAP), (y_front - lead_in, floor_top), (y_front, seat_top),
               (y_rear, seat_top), (y_tip, floor_top), (y_tip, floor_top - FUSE_OVERLAP)]
    return prism_x(profile, (x - FOOT_HALF_WIDTH, x + FOOT_HALF_WIDTH))


def _buck_ribs(kind: str) -> list[cq.Workplane]:
    """Two ribs under the Pi cartridge's roof that keep the 5 V converter 3 mm off it.

    Each rib has a foot on the front wall that stops the board 1 mm short of the
    wall; a cable tie through the roof slots pulls the board up against the ribs.
    The ribs run along Y, so they print as vertical walls (cartridge front-wall-down).
    Bosses replace them once the board's three hole positions have been measured.
    """
    if kind != "pi5":
        return []
    roof = p.CHEST_Z[1] - p.CHEST_WALL
    seat = roof - BUCK_AIR_GAP
    wall = chest_front_y(kind) + p.CHEST_WALL
    y_rear = p.TUB_Y[0] - BUCK_RIB_REAR_MARGIN
    profile = [(wall - FUSE_OVERLAP, roof + FUSE_OVERLAP), (y_rear, roof + FUSE_OVERLAP), (y_rear, seat),
               (wall + BUCK_WALL_GAP, seat), (wall + BUCK_WALL_GAP, seat - BUCK_STOP_DROP),
               (wall - FUSE_OVERLAP, seat - BUCK_STOP_DROP)]
    near, far = BUCK_RIB_X
    return [prism_x(profile, x_range) for x_range in ((near, far), (-far, -near))]


def boost_outline() -> tuple[Range, Range, Range]:
    """(x, y, z) ranges of the Jetson build's 15 V boost board, from its seat and its stand-in's size."""
    seat = p.JETSON_ONLY_SEATS["boost_15v"]
    own = dict(zip("xyz", v.SPEC[seat.key].size))
    sizes = [own[axis] for axis in seat.order]
    return tuple((c - s / 2, c + s / 2) for c, s in zip(seat.center, sizes))


def _boost_ribs(kind: str) -> list[cq.Workplane]:
    """Temporary cradle of the Jetson's boost board until its hole positions are known: two ribs on the +X wall
    under the board's short ends hold it 1.5 mm off the wall; one cable tie round it (boost_tie_slots) holds it
    on them. The ribs run along Y, so they print as walls (cartridge front-wall-down)."""
    if kind != "jetson":
        return []
    (_, board_x), board_y, (z_low, z_high) = boost_outline()
    wall_x = (board_x, p.TUB_HALF_WIDTH - p.CHEST_WALL + FUSE_OVERLAP)
    return [box(wall_x, board_y, z) for z in ((z_low, z_low + BOOST_RIB_LENGTH), (z_high - BOOST_RIB_LENGTH, z_high))]


def _boost_tie_slots(kind: str) -> list[cq.Workplane]:
    """Two tie slots through the +X wall, just beyond the boost board's ends, on its centre line."""
    if kind != "jetson":
        return []
    _, (y0, y1), (z_low, z_high) = boost_outline()
    hw, w = p.TUB_HALF_WIDTH, p.CHEST_WALL
    wall = (hw - w - CUT_MARGIN, hw + CUT_MARGIN)
    narrow, wide = TIE_SLOT
    y = ((y0 + y1) / 2 - wide / 2, (y0 + y1) / 2 + wide / 2)
    return [box(wall, y, (z_low - BOOST_TIE_GAP - narrow, z_low - BOOST_TIE_GAP)),
            box(wall, y, (z_high + BOOST_TIE_GAP, z_high + BOOST_TIE_GAP + narrow))]


def _chest_pieces(kind: str) -> list[cq.Workplane]:
    """Tray open to the back, feet for the TorsoBase pads, lugs for the tub, standoffs."""
    hw, w = p.TUB_HALF_WIDTH, p.CHEST_WALL
    y_front, y_back = chest_front_y(kind), p.TUB_Y[0]
    z0, z1 = p.CHEST_Z
    inner_front = y_front + w
    lug_x = _inner_half_width() - CORNER_BLOCK / 2
    lug_z = (CHEST_SCREW_Z - LUG_HALF_HEIGHT, CHEST_SCREW_Z + LUG_HALF_HEIGHT)
    pieces = [box((-hw, hw), (y_front, y_back), (z0, z1)).cut(
        box((-hw + w, hw - w), (inner_front, y_back + CUT_MARGIN), (z0 + w, z1 - w)))]
    for x, boss_y in p.MEASURED_TB_FRONT_BOSSES:            # feet reaching back onto the TorsoBase pads
        pieces.append(box((x - FOOT_HALF_WIDTH, x + FOOT_HALF_WIDTH), (y_back - FUSE_OVERLAP, y_back + FOOT_REACH),
                          (z0, z0 + w)))
        pieces.append(_foot_seat(x, boss_y, y_back + FOOT_REACH))
    for sx in (1, -1):                                      # lugs into the tub corner blocks, chamfered for printing
        wall, tip = sx * (hw - w + FUSE_OVERLAP), sx * (lug_x - LUG_HALF_WIDTH)
        seat_y = y_back - LUG_DEPTH
        profile = [(wall, seat_y - abs(wall - tip)), (wall, y_back), (tip, y_back), (tip, seat_y)]
        pieces.append(prism_z(profile, lug_z))
    board_holes = compute_hole_points(kind)
    for x, z in board_holes:
        pieces.append(rod("Y", (x, inner_front - FUSE_OVERLAP, z), p.COMPUTE_STANDOFF + FUSE_OVERLAP,
                          COMPUTE_STANDOFF_D))
    return pieces + _buck_ribs(kind) + _boost_ribs(kind)


def _chest_mount_cutters(kind: str) -> list[cq.Workplane]:
    """Board pilots in the standoffs, microphone spacers and cables, forked feet, lug screws."""
    w = p.CHEST_WALL
    y_front, y_back = chest_front_y(kind), p.TUB_Y[0]
    z0 = p.CHEST_Z[0]
    inner_front = y_front + w
    board_holes = compute_hole_points(kind)
    slot_x, slot_z = mic_cable_slot()
    through_wall = (y_front - CUT_MARGIN, inner_front + CUT_MARGIN)
    through_foot = (z0 - CUT_MARGIN, z0 + p.PAD_SCREW_PROUD + CUT_MARGIN)
    half_slot = p.M3_CLEARANCE / 2
    cutters = [rod("Y", (x, inner_front - CUT_MARGIN, z), p.COMPUTE_STANDOFF + 2 * CUT_MARGIN, p.M25_TAPPING_PILOT)
               for x, z in board_holes]
    cutters += [rod("Y", (x, through_wall[0], z), w + 2 * CUT_MARGIN, p.M2_CLEARANCE) for x, z in mic_hole_points()]
    cutters.append(box(slot_x, through_wall, slot_z))                                       # microphone cables
    for x, y in p.MEASURED_TB_FRONT_BOSSES:                 # forked feet: open toward the back
        cutters.append(rod("Z", (x, y, through_foot[0]), through_foot[1] - through_foot[0], p.M3_CLEARANCE))
        cutters.append(box((x - half_slot, x + half_slot), (y, y_back + FORK_OPEN_BEYOND), through_foot))
    return cutters + _lock_cutters(kind)


def _lock_cutters(kind: str) -> list[cq.Workplane]:
    """Captive M3 lock screw in each lug, on the axis x = +-CHEST_LOCK_X: clearance hole and O-ring counterbore
    in the lug, a head bore from the inner front face to the flat seat, and a hex-key channel through the wall."""
    y_front, y_back = chest_front_y(kind), p.TUB_Y[0]
    inner_front = y_front + p.CHEST_WALL
    seat_y = y_back - LUG_DEPTH
    oring_d, oring_depth = ORING_COUNTERBORE
    cutters = []
    for sx in (1, -1):
        x = sx * p.CHEST_LOCK_X
        cutters += [
            rod("Y", (x, seat_y - CUT_MARGIN, CHEST_SCREW_Z), LUG_DEPTH + 2 * CUT_MARGIN, p.M3_CLEARANCE),
            rod("Y", (x, y_back - oring_depth, CHEST_SCREW_Z), oring_depth + CUT_MARGIN, oring_d),
            rod("Y", (x, inner_front, CHEST_SCREW_Z), seat_y - inner_front, LOCK_HEAD_POCKET_D),
            rod("Y", (x, y_front - CUT_MARGIN, CHEST_SCREW_Z), p.CHEST_WALL + 2 * CUT_MARGIN, p.LOCK_KEY_BORE),
        ]
    return cutters


def _chest_opening_cutters(kind: str) -> list[cq.Workplane]:
    """Port window, SD-card window, roof slots and the bottom vent."""
    hw, w = p.TUB_HALF_WIDTH, p.CHEST_WALL
    y_back = p.TUB_Y[0]
    z0, z1 = p.CHEST_Z
    inner_front = chest_front_y(kind) + w
    center_z = p.COMPUTE_CENTER_Z[kind]
    board_y = inner_front + p.COMPUTE_STANDOFF
    right_wall = (-hw - CUT_MARGIN, -hw + w + CUT_MARGIN)
    left_wall = (hw - w - CUT_MARGIN, hw + CUT_MARGIN)
    port_top = min(center_z + PORT_WINDOW_HALF_HEIGHT, PORT_WINDOW_TOP_MAX_Z)
    port_z = (center_z - PORT_WINDOW_HALF_HEIGHT, port_top)
    cutters = [box(right_wall, (board_y, y_back + CUT_MARGIN), port_z)]                     # port window
    if kind == "pi5":
        sd_z = (center_z - SD_WINDOW_HALF_HEIGHT, center_z + SD_WINDOW_HALF_HEIGHT)
        cutters.append(box(left_wall, (board_y + SD_WINDOW_Y[0], board_y + SD_WINDOW_Y[1]), sd_z))   # SD card
    slot_y = (inner_front + ROOF_SLOT_END_MARGIN, y_back - ROOF_SLOT_END_MARGIN)
    for slot_x in ROOF_SLOTS[kind]:
        cutters.append(box(slot_x, slot_y, (z1 - w - CUT_MARGIN, z1 + CUT_MARGIN)))
    if kind == "pi5":                                       # cable ties of the 5 V fuse holder F6
        cutters += [box(left_wall, (y, y + TIE_SLOT[0]), (z, z + TIE_SLOT[1]))
                    for y in F6_TIE_Y for z in F6_TIE_Z]
    cutters += _boost_tie_slots(kind)
    vent_y = (inner_front + FLOOR_VENT_MARGINS[0], y_back - FLOOR_VENT_MARGINS[1])
    cutters.append(box((-FLOOR_VENT_HALF_WIDTH, FLOOR_VENT_HALF_WIDTH), vent_y,
                       (z0 - CUT_MARGIN, z0 + w + CUT_MARGIN)))                             # bottom vent / cables
    return cutters


def chest_box(kind: str) -> cq.Workplane:
    """Front cartridge: tray open to the back, compute board on the inside of the
    front wall, microphone board on M2 spacers outside it. Print in PETG.

    Fitting: set the three TorsoBase pad screws 3 mm proud with a gauge
    (+0.1 / -0.0 mm: a screw that sits lower stops the cartridge short of home) and
    thread-lock them (they cannot be reached afterwards). Slide the forked feet
    under their heads from the front: the feet rise to the heads over the last
    millimetres, so the cartridge is held down without play. Fit the two M3 lock
    screws into the lugs (captive, O-ring) before the board goes in; after the
    cartridge is home, tighten them with a 2.5 mm hex key through the two 3.5 mm
    channels in the front wall.
    """
    body = fuse_all(_chest_pieces(kind), f"chest_box_{kind}")
    return cut_all(body, [*_chest_mount_cutters(kind), *_chest_opening_cutters(kind)])


def speaker_clip() -> cq.Workplane:
    """U-strap that clamps the enclosed speaker (on a foam pad) against the rear plate."""
    sx, sy, _ = v.SPEC["speaker"].size
    y0 = p.TUB_Y[1]
    z = (p.SPEAKER_CENTER_Z - CLIP_BAND / 2, p.SPEAKER_CENTER_Z + CLIP_BAND / 2)
    half = sx / 2 + 0.3
    depth = sy + CLIP_FOAM_GAP
    foot_end = CLIP_FOOT_X + CLIP_FOOT_TAIL
    pieces = [
        box((-half - CLIP_WALL, half + CLIP_WALL), (y0, y0 + depth + CLIP_WALL), z),
        box((-foot_end, -half), (y0, y0 + CLIP_WALL), z),
        box((half, foot_end), (y0, y0 + CLIP_WALL), z),
    ]
    body = fuse_all(pieces, "speaker_clip").cut(
        box((-half, half), (y0 - CUT_MARGIN, y0 + depth), (z[0] - CUT_MARGIN, z[1] + CUT_MARGIN)))
    cutters = [rod("Y", (x, y0 - CUT_MARGIN, p.SPEAKER_CENTER_Z), CLIP_WALL + 2 * CUT_MARGIN, p.M3_CLEARANCE)
               for x in (CLIP_FOOT_X, -CLIP_FOOT_X)]
    return cut_all(body, cutters)


def battery_stop() -> cq.Workplane:
    """Block that closes the open (-X) end of the battery tray.

    It stands on the tray floor in front of the pack's end face. A pin in the
    front spare tray hole locates it. One M3x16 screw goes down through the
    block into an M3 heat-set insert pressed into the middle spare hole, so
    vibration cannot lift it out. The insert is the type the TorsoBase already
    uses in its 4.8 mm holes (5.6 mm outside, 3.8 mm long). To change the pack:
    raise the right arm, undo the screw, lift the block 3 mm and take it out
    sideways. Print top-face-down (pin up): only the roof of the tie slot
    bridges, over 3.5 mm.
    """
    floor_top = p.MEASURED_TB_TRAY_FLOOR_Z[1]
    pin_hole, screw_hole, _ = p.MEASURED_TB_TRAY_SPARE_HOLES
    face = p.MEASURED_BATTERY.x[0] - BATTERY_STOP_GAP
    pin_d, pin_length = BATTERY_STOP_PIN
    block = box((face - BATTERY_STOP_DEPTH, face), BATTERY_STOP_Y, (floor_top, BATTERY_STOP_TOP_Z))
    pin = rod("Z", (*pin_hole, floor_top - pin_length), pin_length + FUSE_OVERLAP, pin_d)
    body = fuse_all([block, pin], "battery_stop")
    screw_start = (*screw_hole, floor_top - CUT_MARGIN)
    tie = box(BATTERY_STOP_TIE_X, (BATTERY_STOP_Y[0] - CUT_MARGIN, BATTERY_STOP_Y[1] + CUT_MARGIN),
              (BATTERY_STOP_TIE_Z, BATTERY_STOP_TIE_Z + TIE_SLOT[0]))   # for the XT60 pigtail and the alarm
    body = body.cut(rod("Z", screw_start, BATTERY_STOP_TOP_Z - floor_top + 2 * CUT_MARGIN, p.M3_CLEARANCE))
    return body.cut(tie)


def tray_plate_z() -> Range:
    """Bottom and top of the tray plate: it stands on M3 x 16 standoffs on the power hub."""
    bottom = p.MEASURED_PHB_PCB_TOP_Z + p.TRAY_STANDOFF
    return bottom, bottom + p.TRAY_PLATE_THICKNESS


def tray_standoff_points() -> tuple[Point2, ...]:
    """Hub corner holes that carry the tray: the two front ones. The rear ones keep
    their plain screws; the tray's rear end rests on the U2D2 and is held by the lid."""
    return tuple(hole for hole in p.MEASURED_TB_TOP_HOLES if hole[1] < 0)


def _tray_plates() -> list[cq.Workplane]:
    """Flat parts: two front pads, the strips beside the neck cable column, the J1/J2
    pocket floor and the rear strip. All of it stays below the shoulder servos."""
    z = tray_plate_z()
    reach, front, inner = TRAY_REACH_X, TRAY_FRONT_Y, TRAY_PAD_INNER_X
    lane_y = TRAY_LANE_Y
    thick = (z[0], TRAY_LANE_FLOOR_TOP_Z)
    (foot_x, foot_y), back_y = TRAY_REAR_FOOT, TRAY_J0_BACK_Y
    pieces = []
    for (x0, x1), face, _ in TRAY_APRON.values():           # apron feet, then the standoff pad behind each
        outer = -reach if x0 < 0 else reach
        pieces.append(box(tuple(sorted((x0 if x0 > 0 else x1, outer))), (face, face + TRAY_APRON_THICKNESS), z))
        pad = tuple(sorted((inner if x0 > 0 else -inner, outer)))
        pieces.append(box(pad, (face + TRAY_APRON_THICKNESS - FUSE_OVERLAP, front), z))
    pieces += [
        box(TRAY_J0_WEB_X, (front - FUSE_OVERLAP, TRAY_J0_LEDGE_Y[0] - TRAY_J0_WEB / 2), z),
        box((inner, reach), (front - FUSE_OVERLAP, lane_y[0] + FUSE_OVERLAP), z),
        box((TRAY_LANE_X, reach), lane_y, thick),                                           # J1/J2 pocket floor
        box(foot_x, foot_y, (p.MEASURED_U2D2_TOP_Z + TRAY_FOOT_GAP, z[0] + FUSE_OVERLAP)),  # foot on the U2D2
        box((TRAY_J0_X[0] + FUSE_OVERLAP, TRAY_LANE_X + FUSE_OVERLAP), (back_y[0], lane_y[1]), z),   # rear strip
    ]
    return pieces


def _tray_uprights() -> list[cq.Workplane]:
    """Aprons behind the front fuse holders, the J0 cradle and the stops of the J1/J2 pocket."""
    z = tray_plate_z()
    j0_x, ledge_z, ledge_y = TRAY_J0_X, TRAY_J0_Z, TRAY_J0_LEDGE_Y
    stop_x, lane_y, stop = TRAY_LANE_STOP_X, TRAY_LANE_Y, TRAY_STOP_THICKNESS
    lip_reach, lip_t = TRAY_LANE_LIP
    rear_x, rear_top = TRAY_LANE_REAR_STOP
    post_x, post_y = TRAY_LID_POST
    web_y = (ledge_y[0] - TRAY_J0_WEB, ledge_y[0])
    link_x = (j0_x[0], j0_x[0] + TRAY_J0_LINK_WIDTH)
    pieces = [box((x0, x1), (face, face + TRAY_APRON_THICKNESS), (z[1] - FUSE_OVERLAP, top))
              for (x0, x1), face, top in TRAY_APRON.values()]
    pieces += [
        box(j0_x, ledge_y, ledge_z),                                                            # front ledge
        box(TRAY_J0_WEB_X, (web_y[0], web_y[1] + FUSE_OVERLAP), ledge_z),                       # web foot on the ledge
        box(TRAY_J0_WEB_X, web_y, (ledge_z[1] - FUSE_OVERLAP, z[1])),                           # web to the left strip
        box(link_x, (ledge_y[0], TRAY_J0_BACK_Y[1]), ledge_z),                                  # link rib under J0 a
        box(link_x, TRAY_J0_BACK_Y, (ledge_z[1] - FUSE_OVERLAP, ledge_z[1] + FUSE_OVERLAP)),    # ... into the back wall
        box(j0_x, TRAY_J0_BACK_Y, (ledge_z[1], TRAY_J0_BACK_TOP_Z)),                            # back wall
        box(stop_x, (lane_y[0] - stop, lane_y[0] + FUSE_OVERLAP), (z[1] - FUSE_OVERLAP, TRAY_LANE_STOP_TOP_Z)),
        box(stop_x, (lane_y[0], lane_y[0] + lip_reach + FUSE_OVERLAP),
            (TRAY_LANE_STOP_TOP_Z - lip_t, TRAY_LANE_STOP_TOP_Z)),                              # keeper lip
        box(rear_x, (lane_y[1] - stop, lane_y[1]), (TRAY_LANE_FLOOR_TOP_Z - FUSE_OVERLAP, rear_top)),
        box(post_x, post_y, (z[1] - FUSE_OVERLAP, p.TUB_TOP_Z - TRAY_LID_POST_GAP)),             # lid post
    ]
    return pieces


def _tray_cutters() -> list[cq.Workplane]:
    """Standoff screw holes."""
    z = tray_plate_z()
    return [rod("Z", (x, y, z[0] - CUT_MARGIN), p.TRAY_PLATE_THICKNESS + 2 * CUT_MARGIN, p.M3_CLEARANCE)
            for x, y in tray_standoff_points()]


def wiring_tray() -> cq.Workplane:
    """Removable carrier above the power hub, wired on the bench and lowered in.

    It is screwed onto two M3 x 16 standoffs on the hub's front corner holes (the
    stack that carried the original robot's electronics frame); its rear end rests
    on the U2D2 and a post under the closed lid holds it down. The J0 pair sits in a
    cradle behind the hub's ports, J2 and J1 in a pocket on the +X side, and the
    left apron backs fuse holders F1 and F3 at the tub's open front. The right
    apron backs no fuse; it stays as the front rib of its standoff pad, so the two
    pads are symmetric in stiffness and the plate prints with the same rib on both
    sides (it keeps the print flat and steady). The
    neck cable column, the hub's ports and the U2D2 port stay open. Nothing of it
    lies under a shoulder servo, so it goes in and comes out straight up; the J0
    pair is stopped toward -X by the right servo's back (0.5 mm), not by the tray.
    No fuse is tied to the tray, so the chest cartridge can stay on. Print as
    modelled, the J0 cradle on the bed: the plate is then 3.05 mm up and it, the
    rear foot and the back wall stand on supports.
    """
    body = fuse_all([*_tray_plates(), *_tray_uprights()], "wiring_tray")
    return cut_all(body, _tray_cutters())
