"""Single source of truth for dimensions (mm) in the design frame.

Design frame: origin on the ground under the torso-yaw axis, +Z up,
X lateral (robot's left is +X), robot front is -Y.

MEASURED_* values come from the PhoneBot STEP assembly (straight-leg CAD pose).
Everything else is a V0 design choice and can be tuned here.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from types import MappingProxyType


Rotation = tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]   # 3 x 3, by rows


@dataclass(frozen=True)
class Box:
    """Axis-aligned box given by its extents."""
    x: tuple[float, float]
    y: tuple[float, float]
    z: tuple[float, float]

    @property
    def size(self) -> tuple[float, float, float]:
        return self.x[1] - self.x[0], self.y[1] - self.y[0], self.z[1] - self.z[0]

    @property
    def center(self) -> tuple[float, float, float]:
        return (self.x[0] + self.x[1]) / 2, (self.y[0] + self.y[1]) / 2, (self.z[0] + self.z[1]) / 2


def _compose(first: Rotation, second: Rotation) -> Rotation:
    """Matrix product first @ second of two rotations given by rows."""
    return tuple(tuple(sum(first[i][k] * second[k][j] for k in range(3)) for j in range(3)) for i in range(3))


# --- Measured: PhoneBot lower body (joint axes above the sole plane) -------------
MEASURED_ANKLE_ROLL_Z = 32.0
MEASURED_ANKLE_PITCH_Z = 56.0
MEASURED_KNEE_Z = 126.5
MEASURED_HIP_PITCH_Z = 204.0
MEASURED_HIP_ROLL_Z = 228.0
MEASURED_HIP_HALF_SPACING = 52.5          # hip yaw / hip roll axes at X = +-52.5
MEASURED_LEG_PITCH_AXIS_Y = -22.8         # ankle pitch, knee, hip pitch axes
MEASURED_HIP_YAW_AXIS_Y = -6.0
MEASURED_FOOT = Box(x=(22.5, 82.5), y=(-89.6, 20.4), z=(0.0, 35.2))   # left foot; mirror in X
MEASURED_FOOT_PLATE_TOP = 8.0
MEASURED_FOOT_FRONT_WALL_Y = -80.7        # outer (front) face of the front wall
MEASURED_FOOT_REAR_WALL_Y = 1.5           # outer (rear) face of the rear wall
MEASURED_FOOT_WALL_SPARE_HOLES = ((46.8, 26.3), (58.2, 26.3))   # (x, z) of the two empty M2 holes in each wall;
#   the other three, (44.5, 32), (52.5, 24) and (60.5, 32), already hold the ankle-roll screws
MEASURED_YAW_BEARING_TOP_Z = 300.9
MEASURED_YAW_BEARING_RADIUS = 20.1        # outer radius of the thrust-bearing rollers
MEASURED_FIXED_TOP_Z = 299.9              # rim of the PelvisTop boss: the highest fixed print. Only the bearing race
#   (300.85, radius under 30) and the four yaw-horn screw heads (302.95, radius 10) stand higher, inside the TorsoBase
MEASURED_PELVIS_TOP_Z = MEASURED_FIXED_TOP_Z
MEASURED_ORIGINAL_HEIGHT = 482.4

# --- Measured: TorsoBase (battery tray on the yaw joint) --------------------------
MEASURED_TORSO_BASE = Box(x=(-53.0, 53.0), y=(-45.5, 20.5), z=(297.3, 340.9))
MEASURED_BATTERY = Box(x=(-37.5, 37.5), y=(-23.5, 9.5), z=(304.9, 329.9))
MEASURED_TB_TOP_Z = 340.85
MEASURED_TB_TOP_HOLES = ((-24.51, -25.39), (-24.51, 16.68), (23.53, -25.39), (23.53, 16.68))  # M3 inserts
MEASURED_TB_FRONT_BOSS_TOP_Z = 314.85
MEASURED_TB_FRONT_BOSSES = ((-42.97, -39.96), (25.03, -39.96), (43.03, -39.96))               # M3 inserts
MEASURED_TB_TRAY_FLOOR_Z = (300.85, 304.85)      # underside / top of the battery tray floor; the pack lies on it
# Three empty 4.8 mm holes through the tray floor at its open (-X) end, front to rear. They have the size of
# the M3 insert holes on top of the TorsoBase and nothing of the original robot uses them.
MEASURED_TB_TRAY_SPARE_HOLES = ((-45.97, -22.46), (-45.97, -4.46), (-45.97, 13.54))
MEASURED_PHB = Box(x=(-35.9, 26.1), y=(-28.4, 19.6), z=(348.0, 366.9))   # power hub, original position
MEASURED_U2D2_PIVOT = (10.5, -4.4)        # centre of the U2D2 rivet pattern on the power hub
MEASURED_U2D2_TOP_Z = 367.15              # flat top face of the U2D2 case

# --- Design: overall proportions (hat excluded) ----------------------------------
TOTAL_HEIGHT = 620.0
HEAD_HEIGHT = 208.0
HEAD_WIDTH = 232.0
HEAD_DEPTH = 206.0
HEAD_BOTTOM_Z = TOTAL_HEIGHT - HEAD_HEIGHT           # chin line of the outer shell
HEAD_CENTER_Z = TOTAL_HEIGHT - HEAD_HEIGHT / 2
HEAD_CENTER_Y = -18.0                                # head sits forward of the yaw axis to pull the CoM forward
HEAD_SHELL_THICKNESS = 1.2
NECK_OPENING_DIAMETER = 76.0

# --- Design: torso tub and lid -----------------------------------------------------
FRAME_TOP_Z = 402.0                    # top face of the lid
LID_THICKNESS = 6.0                    # carries the head: 6 mm is about 3x stiffer in bending than 4 mm
DECK_THICKNESS = 4.0
SIDE_PLATE_THICKNESS = 4.0
TUB_HALF_WIDTH = 57.0                  # outer faces of the side plates
TUB_Y = (-38.0, 25.0)                  # open front edge / outer face of the rear plate
TUB_TOP_Z = FRAME_TOP_Z - LID_THICKNESS
PHB_STANDOFF = 6.0                     # M3 male-female hex standoffs: hub sits where it did originally
SHOULDER_AXIS_Z = 384.0
SHOULDER_AXIS_Y = -4.0
SHOULDER_HALF_SPAN = TUB_HALF_WIDTH    # arm root, on the outer face of the side plates
SWITCH_CENTER = (45.0, 366.0)          # (x, z) of the main toggle on the rear plate, between clip foot and bumper rib
SWITCH_HOLE_D = 12.5                   # M12 toggle bushing
SWITCH_PANEL_THICKNESS = 3.0           # the toggle accepts panels up to 4 mm; thin the wall locally
ESTOP_JACK_CENTER = (45.0, 351.0)      # (x, z) of the E-stop loop jack: 15 mm under the toggle so both nuts seat
ESTOP_JACK_D = 8.0
SPEAKER_CENTER_Z = 372.0               # enclosed speaker strapped to the rear plate
SPEAKER_LEAD_HOLE = (35.0, 388.0)      # (x, z) grommet in the rear plate: its edge is 1.3 mm beside terminal J1
#   (at x 30 the hole opened onto J1), 8 mm above the clip insert boss, 5 mm from the rear corner block
BUMPER_REACH = 54.0                    # rear ribs stand prouder than the speaker so a fall lands on them
IMU_CENTER = (0.0, 359.0)              # (y, z) on the inside of the right (-X) side plate, below the servo and
#   clear of the rear corner block (its spacers are 5 mm across)
IMU_STANDOFF = 3.0                     # M2.5 threaded spacers between the side plate and the board

# --- Design: IMU axes (rotation matrices by rows) ------------------------------------
# Body frame of the robot software: x forward, y left, z up. Design frame of this CAD: front is -Y,
# left is +X, up is +Z.
DESIGN_TO_BODY: Rotation = ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
# The IMU stand-in (board frame: PCB in the XY plane, components toward +Z) is turned +90 deg about Y so
# that its +Z points into the tub from the right side plate. assembly.place_imu() places the board with
# exactly this matrix, so the constants here cannot drift from the model.
IMU_BOARD_TO_DESIGN: Rotation = ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0))
# How a vector measured in the IMU board's own axes reads in the body frame: forward = -board Y,
# left = +board Z, up = -board X. NOT YET CONFIRMED AGAINST THE BOARD SILK: the stand-in's X and Y are
# assumed to be the axes printed on the BNO085 breakout. Check on the real board before software uses it.
IMU_BOARD_TO_BODY: Rotation = _compose(DESIGN_TO_BODY, IMU_BOARD_TO_DESIGN)

# --- Design: circuit-only parts (fuse holders, distribution terminals, indicator) -------
MEASURED_PHB_PCB_TOP_Z = 352.55        # top face of the power hub's PCB on its 6 mm standoffs
TRAY_STANDOFF = 16.0                   # M3 male-female hex standoffs on the hub's corner holes: the same stack
#   that carried the original robot's electronics frame (plate underside at 368.6)
TRAY_PLATE_THICKNESS = 2.0
LED_CENTER = (30.0, 358.0)             # (x, z) of the motor-rail indicator on the rear plate (electrical
#   document: X 30, Z 358). Higher up, near the left shoulder servo, the plate has 15.5 mm of room behind it and
#   the indicator needs 22.6 mm, so it sits beside the speaker, level with the gap between toggle and jack.


@dataclass(frozen=True)
class Seat:
    """Where a purchased circuit part sits: stand-in key, which of its own sizes lies along
    design X, Y, Z, its centre, the direction its fuse pulls out (None: no fuse) and its anchor."""
    key: str
    order: str
    center: tuple[float, float, float]
    pull: tuple[int, int, int] | None
    anchor: str


_FRONT_STACK = ("stands on the deck in a stack of two (F1 below, F3 above); the three harness PPTCs lie flat on top "
                "of F3 under the same two ties; two cable ties, each through a deck slot and round the deck's front "
                "edge, hold the stack; its back rests on the tray's left apron")
# F2, F4 and F5 are leaded PPTCs inside the harness (RXEF025, RUEF250 x 2), not holders: see checks.EXTRAS.
# The room they lie in, flat on top of F3 under the two stack ties (their bodies stay at x <= -8, z <= 395.7).
PPTC_ENVELOPE = Box(x=(-43.9, -7.7), y=(-40.1, -29.7), z=(375.5, 390.0))
# F1 sits in an HHM holder with a 20 A fuse: 16 A continuous (24 A holder, 80 % of the fuse) carries the worst
# F1 load, F3 at its 10 A limit plus the logic input and the coil (Pi 5 13.2 A, Jetson 15.4 A). F3 and F6 keep HHL.
F1_FUSE_A = 20.0
CIRCUIT_SEATS = MappingProxyType({
    "fuse_f1_main": Seat("fuse_hhm", "xzy", (-27.5, -34.9, 352.45), (1, 0, 0),
                         f"{_FRONT_STACK}; leads leave the -X end over the battery-lead deck slot"),
    "fuse_f3_motor": Seat("fuse", "xzy", (-27.5, -34.9, 367.5), (1, 0, 0), _FRONT_STACK),
    "terminal_j0_a": Seat("wago_5way", "xyz", (-14.5, 5.0, 371.2), None, "tray cradle: front ledge, back wall"),
    "terminal_j0_b": Seat("wago_5way", "xyz", (-14.5, 5.0, 379.6), None, "tray cradle, on J0 a"),
    "terminal_j2": Seat("wago_5way", "yxz", (20.43, 1.6, 377.15), None, "tray pocket: floor, end stops"),
    "terminal_j1": Seat("wago_5way", "yxz", (20.43, 1.6, 385.75), None, "tray pocket, on J2, under the keeper lip"),
})
PI5_ONLY_SEATS = MappingProxyType({
    "fuse_f6_5v": Seat("fuse", "yzx", (47.0, -46.2, 342.2), (0, 0, 1),
                       "two cable ties through slot pairs in the cartridge's +X wall"),
})
# The Jetson build takes 15 V from a boost converter (Pololu U3V70F15) lying flat on the cartridge's +X wall,
# 1.5 mm off it: X 48.5..53.1, Y -53.5..-38.3, Z 334.0..374.6. Its hole positions are only in the vendor's
# drawing files, which were not read, so the CAD has no bosses for it yet: until then two ribs on the wall carry
# its short ends and one cable tie through two wall slots holds it on them (cad/frame.py _boost_ribs).
JETSON_ONLY_SEATS = MappingProxyType({
    "boost_15v": Seat("boost_15v", "zyx", (50.8, -45.9, 354.3), None,
                      "two wall ribs under its ends and one cable tie through the +X wall (temporary); later two M2 "
                      "screws on bosses placed from the vendor drawing; a polyimide tape strip on the tub front face "
                      "insulates its rear edge, 0.3 mm away"),
})

# --- Design: chest cartridge (compute board inside, microphone board outside) ---------
CHEST_Z = (MEASURED_TB_FRONT_BOSS_TOP_Z, FRAME_TOP_Z - 0.5)   # stands on the TorsoBase front pads; its roof stops
#   0.5 mm under the lid's top face (the neck flange is cut flat at the lid edge and does not reach over it)
CHEST_WALL = 2.4
PAD_SCREW_PROUD = 3.0                  # the three front-pad screws stay this far out (set with a gauge): the
#   cartridge's forked feet slide under their heads and are this thick where the heads end up
CHEST_INNER_DEPTH = MappingProxyType({"pi5": 26.5, "jetson": 40.0})    # clear depth in front of the tub
COMPUTE_STANDOFF = 6.0
COMPUTE_CENTER_Z = MappingProxyType({"pi5": 352.0, "jetson": 358.5})
COMPUTE_OFFSET_X = MappingProxyType({"pi5": 10.0, "jetson": 0.0})      # Pi sits toward +X: 21 mm for USB plugs on -X
MIC_BOARD_CENTER_Z = 381.0             # microphone board on spacers outside the chest front wall
MIC_STANDOFF = 8.0

# --- Design: neck and head support --------------------------------------------------
NECK_TUBE_OUTER_D = 34.0
NECK_TUBE_INNER_D = 24.0
NECK_BOLT_CIRCLE = 44.0                # four M3 bolts: flange clearance holes above, lid inserts below
HEAD_WHEEL_Z = 468.0                   # underside of the flat head wheel that carries the outer shell
HEAD_WHEEL_THICKNESS = 4.0
HEAD_WHEEL_SPOKE_RIB_SETBACK = 2.0     # the spoke ribs under the wheel end this far before the rim's inner edge

# --- Design: head form (rib lantern under the fabric head cover, cad/head_form.py) -------
HEAD_SKIN_ALLOWANCE = 5.0              # foam liner 3 mm + fabric up to 2 mm; form = envelope minus this
HEAD_FORM_RIB_THICKNESS = 1.6
HEAD_FORM_RIB_DEPTH = 4.0
HEAD_FORM_RIB_ANGLES = (0, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330)   # parametric, on the form ellipse
HEAD_FORM_BOLT_ANGLES = (30, 150, 210, 330)   # subset of head.SHELL_TAB_ANGLES; 90 and 270 carry plain ribs
HEAD_FORM_RIM_WEB = 2.0                # form to wheel rim at the wheel underside (the rib web is this less the gap)
HEAD_FORM_FIT_GAP = 0.15               # rim to rib notch
HEAD_FORM_LIP = (4.0, 2.5)             # plain rib lip: radial length, thickness; bolt rib lips span the rim width
HEAD_FORM_BOSS_WIDTH = 8.0
HEAD_FORM_BOSS_OFFSET = 3.2            # bolt rib mid-plane beside the station hole (clockwise seen from above)
HEAD_FORM_CHIN_Z = 425.0               # underside of each ring
HEAD_FORM_HOOP_Z = 543.0
HEAD_FORM_CROWN_Z = 601.0
HEAD_FORM_RING_THICKNESS = 1.6
HEAD_FORM_RING_WIDTH = MappingProxyType({"chin": 4.0, "hoop": 4.0, "crown": 5.0})
HEAD_FORM_SLOT = (1.7, 2.05)           # egg-crate slot width, depth
HEAD_FORM_CROWN_ARC_DEPTH = 3.0
HEAD_FORM_TOGGLE = (4.0, 6.0, 12.0, 2.0)   # stem length, stem height, bar length, bar height
HEAD_FORM_FILL = 1.0                   # thin ribs print solid; do not use PRINT_FILL_FACTOR
HEAD_COVER_MASS_LIMIT = 85.0           # g, fabric head cover complete (allowance handed to the maker; estimate 82 g)
HEAD_COVER_CENTER_Z = 519.5            # where the head-form spec puts the cover's mass (on the head axis)

# --- Design: arms (Phase 1: one shoulder-pitch joint each) ---------------------------
ARM_LENGTH = 68.0                      # short enough that the hand clears the pelvis when the torso yaws
ARM_ROOT_D = 24.0
ARM_TIP_D = 19.0
HAND_D = 32.0
ARM_SPLAY_DEG = 25.0
ARM_SWING_LIMIT_DEG = 150.0            # backward limit (positive sweep angles): beyond it the raised hand
#   reaches the dressed head
ARM_SWING_LIMIT_FORWARD_DEG = 135.0    # forward limit of the dressed robot (negative sweep angles): the raised
#   hand stays 11.4 mm from the dressed head here, only 2.2 mm at 150 deg

# --- Design: costume anchors ------------------------------------------------------------
SNAP_STUD = (10.5, 6.0, 0.9)           # diameter, height, mass g (assumed until weighed); one on each lid screw

# --- Design: shoe pieces (clearance rules from the foot study) ------------------------
SHOE_TOE_OVERHANG = 15.0
SHOE_HEEL_OVERHANG = 10.0
SHOE_RISE_ANGLE_DEG = 20.0
SHOE_EDGE_STEP = 3.0
SHOE_WALL = 1.0
SHOE_COLLAR_BOTTOM = 2.0               # collar starts 2 mm above the sole plane
SHOE_FIT_GAP = 0.2
SHOE_TOP_AT_WALL = 30.0
SHOE_TOE_TIP_TOP = 15.0
SHOE_HEEL_TIP_TOP = 17.0

# --- Fastener holes: one definition of each size (diameters, mm) -----------------------
M3_CLEARANCE = 3.4
M3_INSERT_BORE = 4.0                   # hole for an M3 heat-set insert
M3_TAPPING_PILOT = 2.5                 # M3 self-tapping screw straight into the print
M25_CLEARANCE = 2.7
M25_TAPPING_PILOT = 2.1                # M2.5 screw cutting its own thread in the print
M2_CLEARANCE = 2.2
DRIVER_ACCESS_BORE = 6.5               # lets an M3 screw head and its driver pass
LOCK_KEY_BORE = 3.5                    # channel for a 2.5 mm hex key (2.89 mm across corners)
CHEST_LOCK_X = 53.0                    # the two chest lock screws (+-X): outside the 100 mm Jetson carrier
PRINT_BED_SAFE_MM = 200.0              # 220 mm bed less 10 mm all round: the footprint every new print must fit

# --- Measured: pelvis faces and holes the hip guard uses (PhoneBot STEP, design frame) ---
MEASURED_PELVIS_NOSE_TOP_Z = 295.25          # flat top of the PelvisTop front nose (|x| <= 17.2, y -39.35..-24.4)
MEASURED_PELVIS_NOSE_FRONT_Y = -39.35
MEASURED_TORSO_YAW_FRONT_SCREWS = ((-11.0, -32.0), (11.0, -32.0))   # M2.5 x 12 countersunk, through the nose
#   into the torso-yaw servo case; head top at z 294.53, 0.7 mm under the nose top
MEASURED_TORSO_YAW_SCREW_HEAD_Z = 294.53
MEASURED_PELVIS_BOTTOM_REAR_TOP_Z = 269.05   # PelvisBottom rear tab (|x| <= 17.2): exposed y 11.3..15.35
MEASURED_PELVIS_BOTTOM_REAR_END_Y = 15.35
MEASURED_PELVIS_BOSS_UNDERSIDE_Z = 282.45    # PelvisTop boss (radius 24) over the pocket behind the yaw servo
MEASURED_PELVIS_BOSS_RADIUS = 24.0
MEASURED_TORSO_YAW_SERVO_REAR_Y = 11.3       # rear face of the torso-yaw servo case
MEASURED_HIP_BRACKET_BOX = Box(x=(37.5, 91.5), y=(-47.6, 35.6), z=(217.0, 296.3))   # left HipBracket

# --- Design: hip guard hoop (two halves, revolved profile, centred on the torso-yaw axis; cad/hip_guard.py) ---
HIP_GUARD_RING_R = (99.0, 101.4)             # inner, outer radius: 4.4 mm outside the hip brackets at any hip yaw
HIP_GUARD_RING_Z = (289.0, 297.0)            # 5 mm over the thigh in a deep crouch, 9 mm under the hands
HIP_GUARD_RING_CHAMFER = 0.8                 # bottom outer edge; the top is a full round
HIP_GUARD_TAB_X = (0.0, 12.0)                # end tab of each half: x span from the centre line outward,
HIP_GUARD_TAB_ABS_Y = (91.0, 99.3)           # |y| span (reaches 0.3 mm into the band) and height,
HIP_GUARD_TAB_Z = (289.0, 291.0)             # flush with the bottom so the half prints flat without supports
HIP_GUARD_RING_BED_TURN_DEG = 45.0           # a half hoop laid diagonally: 173 x 173 mm instead of 203 x 101
# --- Design: hip guard mounts ---
HIP_GUARD_JAW = Box(x=(-14.5, 14.5), y=(-42.0, -27.0), z=(MEASURED_PELVIS_NOSE_TOP_Z, 297.75))
HIP_GUARD_FRONT_SPOKE = Box(x=(-4.0, 4.0), y=(-91.0, -41.5), z=(293.25, 297.75))
HIP_GUARD_FRONT_PAD = Box(x=(-10.0, 10.0), y=(-97.5, -90.5), z=(HIP_GUARD_TAB_Z[1], 297.75))
# The front mount top (297.75) runs 3.10 mm under the turning TorsoBase plate and 4.1 mm under battery_stop: the
# owner-accepted 3.0 mm waiver next to the 5 mm rule (cad/checks.py MIN_YAW_GAP_MM, YAW_GAP_WAIVERS).
HIP_GUARD_FIT_GAP = 0.2                      # printed part to PhoneBot face where it slides in
HIP_GUARD_REAR_HALF_WIDTH = 6.0              # the rear mount is one (y, z) profile extruded over x -6..6
HIP_GUARD_REAR_PLATE = 2.0                   # thickness of the two shoe plates
HIP_GUARD_RISER_Y = (MEASURED_PELVIS_BOSS_RADIUS + 1.0, 29.0)   # 1.0 mm behind the boss
HIP_GUARD_REAR_TOP_Z = 295.75                # 5.1 mm under the TorsoBase plate (was 297.25: 3.6 mm)
HIP_GUARD_REAR_SPOKE_Z = (291.25, HIP_GUARD_REAR_TOP_Z)
# Positive lock of the rear mount: one countersunk tapping screw from behind, through the riser and a pad on its
# front face, into the solid rear of the PelvisTop boss (probed solid at x 0 from y 16 to 24 and z 283 to 296;
# the pocket behind the servo is open below z 282.45 and between y 12 and 15 at z 283..287). The axis lies
# 3.55 mm over the boss underside and low enough that a 5 mm driver passes under the hoop (z 289).
HIP_GUARD_LOCK_Z = 286.0
HIP_GUARD_LOCK_SCREW_LENGTH = 10.0           # head flush with the riser rear face (y 29): tip at y 19, 5 mm in the boss
HIP_GUARD_LOCK_SCREW = "M2.5 x 10 countersunk tapping screw"
HIP_GUARD_LOCK_PAD_Y = (MEASURED_PELVIS_BOSS_RADIUS + HIP_GUARD_FIT_GAP, HIP_GUARD_RISER_Y[0])
HIP_GUARD_LOCK_PAD_Z = (283.5, 288.5)        # carries the screw across the 1 mm riser gap; 1.15 mm walls
# The PelvisTop we print carries the lock screw's pilot: 2.1 mm, 6 mm deep from the boss rear face (y 24 -> 18) on
# the lock axis (x 0, z 286). It ends 1 mm beyond the screw tip (y 19).
PELVIS_TOP_LOCK_PILOT = (M25_TAPPING_PILOT, 6.0)
MEASURED_PELVIS_TOP_PROBE = (0.0, 20.0, 288.0)   # a point inside the PelvisTop boss: picks its solid in the STEP
_SHOE_Y = (MEASURED_TORSO_YAW_SERVO_REAR_Y + HIP_GUARD_FIT_GAP, HIP_GUARD_RISER_Y[1])
_SHOE_LOW = MEASURED_PELVIS_BOTTOM_REAR_TOP_Z + HIP_GUARD_FIT_GAP
_SHOE_HIGH = MEASURED_PELVIS_BOSS_UNDERSIDE_Z - HIP_GUARD_FIT_GAP
HIP_GUARD_REAR_PROFILE = MappingProxyType({  # name -> (y range, z range)
    "bottom_plate": (_SHOE_Y, (_SHOE_LOW, _SHOE_LOW + HIP_GUARD_REAR_PLATE)),     # on the PelvisBottom rear tab
    "top_plate": (_SHOE_Y, (_SHOE_HIGH - HIP_GUARD_REAR_PLATE, _SHOE_HIGH)),      # under the PelvisTop boss
    "riser": (HIP_GUARD_RISER_Y, (_SHOE_LOW, HIP_GUARD_REAR_TOP_Z)),
    "spoke": ((HIP_GUARD_RISER_Y[0], 91.0), HIP_GUARD_REAR_SPOKE_Z),
    "pad": ((90.5, 97.5), (HIP_GUARD_TAB_Z[1], HIP_GUARD_REAR_TOP_Z)),
    "lock_pad": (HIP_GUARD_LOCK_PAD_Y, HIP_GUARD_LOCK_PAD_Z),                       # in front of the riser
})
HIP_GUARD_PAD_HOLE_X = MappingProxyType({"front": 6.0, "rear": 3.5})   # +-x of the tab screws
HIP_GUARD_PAD_HOLE_ABS_Y = 94.25
HIP_GUARD_PILOT = (M25_TAPPING_PILOT, 4.2)   # M2.5 tapping screw pilot in the pads: diameter, depth (blind)
HIP_GUARD_CSK_RADIUS = 2.5                   # 90 deg countersink at the face for M2.5 flat heads (4.7 mm)
HIP_GUARD_FRONT_SCREW = "M2.5 x 14 countersunk, same thread as the M2.5 x 12 it replaces"
HIP_GUARD_TAB_SCREW = "M2.5 x 6 countersunk tapping screw"
HIP_GUARD_TAB_SCREW_LENGTH = 6.0            # from the tab bottom up into the pad pilot
HIP_GUARD_SCREW_MASS = 0.3                   # g each, steel M2.5 short countersunk (assumed)
HIP_GUARD_RING_FILL = 1.0                    # 2.4 mm walls print solid
HIP_GUARD_MASS_BUDGET = 19.0                 # g, printed parts plus the five added screws
# --- Design: leg sweep used for the hip guard clearance (left leg; the right leg is its mirror image) ---
LEG_SAMPLE_SPACING = 2.0                     # mm between surface samples of the leg solids
LEG_SAMPLE_CELL = 1.0                        # samples are thinned to one per cell of this size
LEG_MAIN_MIN_VOLUME = 5000.0                 # mm^3: a link body or servo case; smaller solids join one of them
LEG_FIXED_MIN_Z = 250.0                      # main solids entirely above this belong to the pelvis
LEG_ROLL_LINK_Z = 190.0                      # main solid centroid above this (and below the pelvis): roll link
LEG_THIGH_MIN_Z = MEASURED_KNEE_Z - 5.0      # centroid above this: thigh (link and knee servo)
LEG_JOIN_PLAY = 1.5                          # a small solid joins the main solid whose box, grown by this, holds it
HIP_ROLL_AXIS = (MEASURED_HIP_HALF_SPACING, MEASURED_HIP_ROLL_Z)          # (x, z), axis along Y
HIP_PITCH_AXIS = (MEASURED_LEG_PITCH_AXIS_Y, MEASURED_HIP_PITCH_Z)        # (y, z), axis along X
KNEE_AXIS = (MEASURED_LEG_PITCH_AXIS_Y, MEASURED_KNEE_Z)
HIP_YAW_AXIS = (MEASURED_HIP_HALF_SPACING, MEASURED_HIP_YAW_AXIS_Y)       # (x, y), axis along Z
SHANK_RULE_DEG = 90.0                        # |flexion - knee| above this: the shank points above horizontal
LEG_FAR_FROM_GUARD = 14.0                    # mm: leg points below z 255, or inside r 84 and beyond |x| 30, are at
LEG_NEAR_GUARD = MappingProxyType({"z_min": 255.0, "r_min": 84.0, "abs_x_max": 30.0})   # least this far away
#   (hoop >= 15 mm radially, mount boxes >= 15.5 mm in x, lowest guard point 269.25), so they are not measured
CLOTH_EDGE_SAMPLES = 400                     # points per section edge when the cloth outline is measured
CLOTH_MIN_GAP = 1.0                          # mm between the cloth's inner surface and the hoop
GARMENT_CHECK_YAWS = (0.0, 45.0, 90.0)       # torso yaw; the costume is mirror-symmetric


def neck_bolt_points() -> tuple[tuple[float, float], ...]:
    """XY centres of the four neck bolts; the flange holes and the lid inserts both use them."""
    offset = NECK_BOLT_CIRCLE / 2 * math.cos(math.radians(45.0))
    return tuple((sx * offset, HEAD_CENTER_Y + sy * offset) for sx in (1, -1) for sy in (1, -1))


# --- Materials (for mass estimates) ----------------------------------------------------
DENSITY_PLA = 1.24e-3          # g / mm^3, solid
DENSITY_PETG = 1.27e-3         # chest cartridge: keeps its shape next to the warm 5 V converter and the board
PRINT_FILL_FACTOR = 0.80       # effective solid fraction; matches what the original printed parts imply
DENSITY_LW_PLA = 0.60e-3       # foamed PLA for shells
DENSITY_TPU = 1.21e-3
