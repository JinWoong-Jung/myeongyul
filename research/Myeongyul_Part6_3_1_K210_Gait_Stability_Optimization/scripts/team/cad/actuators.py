"""Lower-body actuators: nine DYNAMIXEL XL430-W250-T and, at the hip-roll and ankle-pitch joints, four XC430-W240-T.

The owner approved XC430-W240-T at the hip-roll joints (same 28.5 x 46.5 x 34 mm case, same horn and screw kit,
65.0 g instead of 57.2 g, metal gears, 1.7 N.m stall at 11.1 V instead of 1.4 N.m) and, on 2026-11-22 after the
posture torque study, at the two ankle-pitch joints. Vendor figures: ROBOTIS docs and US shop pages, read
2026-11-15. The fit was measured in the original PhoneBot STEP.

PhoneBot's servo group is one shape whose mass is spread evenly over its volume, so it keeps 13 x 57.2 g; the
7.8 g each XC430 adds is a point mass at its case. Each hip-roll case is held in its side holes by M2.5 x 4 screws,
one millimetre shorter than the modelled M2.5 x 5, so they stay inside the XC430's 3.0 mm side-hole limit. Each
ankle-pitch case is held by the modelled M2.5 x 12 countersunk screws along its horn axis, in the horn-face and
rear-face holes; it uses none of its side holes.
"""
from __future__ import annotations

from dataclasses import dataclass

from cad import params as p

XL430 = "XL430-W250-T"
XC430 = "XC430-W240-T"
XL430_MASS_G = 57.2
XC430_MASS_G = 65.0
SERVO_CABLE_MASS_G = 32.5           # the lower-body servo cables (mass model fitted to the paper's 1.8 kg)
XC430_EXTRA_G = XC430_MASS_G - XL430_MASS_G
SHOULDER_SERVO = "XC330-T288-T"
XL430_SIM_ACCEL_TORQUE = 0.93       # N.m, PhoneBot paper Table IV
XL430_STALL_TORQUE = 1.4            # N.m at 11.1 V
XC430_STALL_TORQUE_11V1 = 1.7       # N.m at 11.1 V (1.9 N.m at 12.0 V)
XC430_INPUT_V = (6.5, 14.8)
XL430_INPUT_V = (6.5, 12.0)

# Joint ids as in electrical/wiring.json.
HIP_ROLL_JOINTS = ("l_hip_roll", "r_hip_roll")
ANKLE_PITCH_JOINTS = ("l_ankle_pitch", "r_ankle_pitch")
XC430_JOINTS = (*HIP_ROLL_JOINTS, *ANKLE_PITCH_JOINTS)
XL430_JOINTS = ("torso_yaw", "l_hip_yaw", "l_hip_pitch", "l_knee", "l_ankle_roll",
                "r_hip_yaw", "r_hip_pitch", "r_knee", "r_ankle_roll")
XL430_COUNT = len(XL430_JOINTS)     # 9: torso yaw and, per leg, hip yaw, hip pitch, knee, ankle roll
XC430_COUNT = len(XC430_JOINTS)     # 4: hip roll and ankle pitch, both legs

# Hip-roll servo case in the design frame (measured in the original STEP): axis along Y at x +-52.5, z 228.
HIP_ROLL_CASE_CENTRE_Y = 12.6
HIP_ROLL_CASE_CENTRE_Z = 216.0

# The printed MotorConnection holds each hip-roll case with eight thread-forming screws from both sides. The STEP
# models M2.5 x 5; the hip-roll cases take M2.5 x 4 with the head straight on the print: the tip ends 1.0 mm
# shallower.
HIP_ROLL_CASE_FACE_X = 38.25        # case face toward the midline, 52.5 - 28.5 / 2 (left servo; right mirrored)
HIP_ROLL_SCREW_TIP_X = 41.7         # tip of the case screw as modelled in the STEP (M2.5 x 5)
MODELLED_CASE_SCREW_LENGTH = 5.0
HIP_ROLL_CASE_SCREW_LENGTH = 4.0    # M2.5 x 4 thread-forming, fitted at both hip-roll cases
XL430_SIDE_HOLE_DEPTH_MAX = 4.0     # mm a screw may enter the side holes (ROBOTIS warning picture)
XC430_SIDE_HOLE_DEPTH_MAX = 3.0
MIN_CASE_SCREW_ENGAGEMENT_MM = 2.0  # thread a case screw must still bite: about 4.4 pitches of M2.5 x 0.45
HIP_ROLL_CASE_SCREWS_PER_SERVO = 8
HIP_ROLL_CASE_SCREW_COUNT = HIP_ROLL_CASE_SCREWS_PER_SERVO * len(HIP_ROLL_JOINTS)  # M2.5 x 4 bought
CASE_SCREW_MASS_G = 0.0             # their mass is in phonebot_fasteners, which models the M2.5 x 5 they replace

# Ankle-pitch servo case in the design frame (measured in the original STEP; tests/test_ankle_pitch_xc430.py measures
# the case centre and the screw entries again from cache/base_servo.brep and base_fastener.brep): horn axis along X
# through y -22.8, z 56; the 34 mm body spans x 35.5 to 69.5 on the left leg, the output hub sticks out on the lateral
# side to x 73.4, the idler horn sits on the medial face. Right leg mirrored.
ANKLE_PITCH_CASE_CENTRE_Y = p.MEASURED_LEG_PITCH_AXIS_Y
ANKLE_PITCH_CASE_CENTRE_Z = 44.0
# The 7.8 g point sits at the centre of the case body box, as at hip roll; the volume centroid of the case solid lies
# 1.1 mm further toward the output hub (x 53.6), which moves no moment by more than 0.0001 N m.
# The case is held by eight M2.5 x 12 countersunk screws along X, four from each end: the rear pair (y -11.8)
# through the IdlerServoBracket, the front pair (y -33.8) through the MotorConnection, at z 24 and 64. They sit in
# the case's axial screw channels, which the STEP models through the case from x 39.05 to 65.95 (left leg).
ANKLE_PITCH_CASE_SCREW = "M2.5 x 12 countersunk"
ANKLE_PITCH_CASE_SCREWS_PER_SERVO = 8
ANKLE_PITCH_CHANNEL_X = (39.05, 65.95)                  # medial and lateral end of the case wall along a channel
ANKLE_PITCH_MEDIAL_TIPS_X = (45.75, 45.75, 48.2, 48.2)  # rear pair, front pair (left leg; heads on the medial side)
ANKLE_PITCH_LATERAL_TIPS_X = (59.25, 59.25, 56.87, 56.87)
# The STEP models the channels at the screw's nominal 2.5 mm, so it shows no thread; where the chamfered channel mouth
# is taken moves each entry by up to this much.
ANKLE_PITCH_ENTRY_TOLERANCE_MM = 0.3

LOOSE_PURCHASE = "purchased, no solid"
SEWN_ALLOWANCE = "sewn, no solid"
PRINTED_ALLOWANCE = "printed, no solid"
MASS_CORRECTION = "mass correction"


def hip_roll_screw_entry_mm(screw_length: float = HIP_ROLL_CASE_SCREW_LENGTH) -> float:
    """How deep a MotorConnection case screw of the given length enters the hip-roll servo case (mm)."""
    return HIP_ROLL_SCREW_TIP_X - HIP_ROLL_CASE_FACE_X - (MODELLED_CASE_SCREW_LENGTH - screw_length)


def ankle_pitch_screw_entries_mm() -> tuple[float, ...]:
    """How deep each of the eight modelled M2.5 x 12 enters an ankle-pitch case, from the wall end it comes in at."""
    medial = tuple(tip - ANKLE_PITCH_CHANNEL_X[0] for tip in ANKLE_PITCH_MEDIAL_TIPS_X)
    lateral = tuple(ANKLE_PITCH_CHANNEL_X[1] - tip for tip in ANKLE_PITCH_LATERAL_TIPS_X)
    return tuple(round(entry, 2) for entry in (*medial, *lateral))


SCREW_ENTRY_MARGIN_MM = XC430_SIDE_HOLE_DEPTH_MAX - hip_roll_screw_entry_mm()
HIP_ROLL_CASE_SCREW_NOTE = (
    f"{HIP_ROLL_CASE_SCREWS_PER_SERVO} x M2.5 x 4 thread-forming screw, head straight on the print, holding this "
    f"hip-roll {XC430} in the MotorConnection: they enter the case {hip_roll_screw_entry_mm():.2f} mm (XC430 allows "
    f"{XC430_SIDE_HOLE_DEPTH_MAX} mm, a margin of {SCREW_ENTRY_MARGIN_MM:.2f} mm; the modelled M2.5 x 5 enters "
    f"{hip_roll_screw_entry_mm(MODELLED_CASE_SCREW_LENGTH):.2f} mm; at least {MIN_CASE_SCREW_ENGAGEMENT_MM} mm must "
    "bite). On the first leg, pull one screw by hand after fitting to check it holds. Mass counted in "
    "phonebot_fasteners")
HIP_ROLL_EXTRA_NOTE = (f"{XC430} at hip roll weighs {XC430_MASS_G} g, the servo group counts {XL430_MASS_G} g for "
                       "this case: the difference, at the case centre")
ANKLE_PITCH_EXTRA_NOTE = (
    f"{XC430} at ankle pitch weighs {XC430_MASS_G} g, the servo group counts {XL430_MASS_G} g for this case: the "
    f"difference, at the case centre. The case keeps the modelled {ANKLE_PITCH_CASE_SCREWS_PER_SERVO} x "
    f"{ANKLE_PITCH_CASE_SCREW} screws, four from each end of the horn axis (rear pair through the "
    "IdlerServoBracket, front pair through the MotorConnection); they enter the case's axial holes "
    f"{min(ankle_pitch_screw_entries_mm()):.2f} to {max(ankle_pitch_screw_entries_mm()):.2f} mm "
    f"(+-{ANKLE_PITCH_ENTRY_TOLERANCE_MM} mm, by where the chamfered channel mouth is taken) and use none of "
    f"the side holes, so the {XC430_SIDE_HOLE_DEPTH_MAX} mm side-hole limit does not apply to them. Still open: the "
    "type and depth of the XC430's axial holes, tapped, a pilot for thread-forming screws, or through (the STEP "
    "models them through the case at the screw's nominal size, so it shows no thread); read it on the ROBOTIS "
    "XC430 drawing or try one screw in the first servo before fitting. Screw mass counted in phonebot_fasteners")
SERVO_GROUP_NOTE = (f"{XL430_COUNT} x DYNAMIXEL {XL430} (torso yaw, hip yaw, hip pitch, knee, ankle roll), "
                    f"{XC430_COUNT} x DYNAMIXEL {XC430} (hip roll, owner-approved; ankle pitch, owner decision "
                    f"2026-11-22); mass of 13 x {XL430_MASS_G} g + cables spread over the cases, the "
                    f"{XC430_EXTRA_G:.1f} g each XC430 adds is the point mass hip_roll_xc430_extra_<side> or "
                    f"ankle_pitch_xc430_extra_<side>. Each hip-roll case is held by {HIP_ROLL_CASE_SCREWS_PER_SERVO} x "
                    f"M2.5 x 4 screws (hip_roll_case_screws_<side>); the ankle-pitch cases keep the modelled "
                    f"{ANKLE_PITCH_CASE_SCREW} screws (ankle_pitch_xc430_extra_<side>)")

Point3 = tuple[float, float, float]


@dataclass(frozen=True)
class LooseItem:
    """Mass on the fixed lower body without a solid of its own: a bought item or a mass correction."""
    name: str
    kind: str
    count: int
    mass_each_g: float
    center: Point3
    note: str

    @property
    def mass_g(self) -> float:
        return self.count * self.mass_each_g


def hip_roll_case_centre(side: int) -> Point3:
    """Centre of the hip-roll servo case on one side (+1 left, -1 right)."""
    return side * p.MEASURED_HIP_HALF_SPACING, HIP_ROLL_CASE_CENTRE_Y, HIP_ROLL_CASE_CENTRE_Z


def ankle_pitch_case_centre(side: int) -> Point3:
    """Centre of the ankle-pitch servo case body on one side (+1 left, -1 right)."""
    return side * p.MEASURED_HIP_HALF_SPACING, ANKLE_PITCH_CASE_CENTRE_Y, ANKLE_PITCH_CASE_CENTRE_Z


def _hip_roll_items(side: int, tag: str) -> tuple[LooseItem, LooseItem]:
    centre = hip_roll_case_centre(side)
    return (LooseItem(f"hip_roll_xc430_extra_{tag}", MASS_CORRECTION, 1, XC430_EXTRA_G, centre,
                      HIP_ROLL_EXTRA_NOTE),
            LooseItem(f"hip_roll_case_screws_{tag}", LOOSE_PURCHASE, HIP_ROLL_CASE_SCREWS_PER_SERVO,
                      CASE_SCREW_MASS_G, centre, HIP_ROLL_CASE_SCREW_NOTE))


def _ankle_item(side: int, tag: str) -> LooseItem:
    return LooseItem(f"ankle_pitch_xc430_extra_{tag}", MASS_CORRECTION, 1, XC430_EXTRA_G,
                     ankle_pitch_case_centre(side), ANKLE_PITCH_EXTRA_NOTE)


MASS_ITEMS: tuple[LooseItem, ...] = (*_hip_roll_items(1, "left"), *_hip_roll_items(-1, "right"),
                                     _ankle_item(1, "left"), _ankle_item(-1, "right"))
