"""Places of the circuit-only parts (fuse holders, distribution terminals, indicator) and
the spaces they have to leave free, checked against the built CAD model.

The limits below are requirements, written as their own constants so that the tests
do not read back the dimensions of the code under test. Where a keep-out rests on an
assumption (nothing in the research files gives it), the comment says so.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import MappingProxyType

import cadquery as cq
import pytest
from probes import NO_VOLUME_MM3, PIN_D, common, is_solid_there, parts_hit

from cad import assembly, checks, frame, model as m, params as p, vitamins as v
from cad.solid import box, rod

WIRING = Path(__file__).resolve().parents[1] / "electrical" / "wiring.json"
TERMINAL_WIRES = MappingProxyType({"split_main": 4, "split_motor": 5, "neg_common": 7})    # J1, J2, J0 in the netlist
TERMINAL_BLOCKS = MappingProxyType({"split_main": ("terminal_j1",), "split_motor": ("terminal_j2",),
                                    "neg_common": ("terminal_j0_a", "terminal_j0_b")})
PORTS_PER_BLOCK = 5                 # WAGO 221-415
JUMPER_ENDS = 2                     # a jumper between two blocks takes one port of each
TUB_FUSES = ("fuse_f1_main", "fuse_f3_motor")       # blade holders in the tub; F2, F4, F5 are PPTCs in the harness
FUSE_HOLDERS = MappingProxyType({"pi5": 3, "jetson": 2})     # F1, F3 and, on the Pi build, F6 in the cartridge
FUSE_PULL_MM = 12.0
LEAD_SLOT_DROP_MM = 20.0            # free height under the battery-lead deck slot, down toward the XT60
BATTERY_EXIT_STEPS_MM = (10.0, 30.0, 50.0, 70.0, 90.0)     # the pack slides out toward -X
LEAD_SLOT_GAP_MM = 1.0              # the slot lies right beside F1's lead end
PPTC_SET_G = 3.0                    # ASSUMED: RXEF025 + 2 x RUEF250, 1 g each with the loose sleeve
PPTC_MAX_X = -8.0                   # the Pi 5 header plug zone starts at x -5.5
LID_GAP_MM = 0.3
NECK_PATH_D = 24.0
PLUG_ENVELOPE_MM = 10.0             # above a JST EH header: mated plug 3.8 mm plus the wire bend (assumed)
EH_HEADER_3PIN = (3.8, 10.0)        # footprint of a B3B-EH-A header in the vendor STEP data
SCREW_HEAD_M3_D = 5.6
TIE_THICKNESS_MM = 1.0              # a 2.5 mm cable tie
SCREW_TERMINAL = ((-31.92, -24.26), (-10.71, -3.6), 361.05)    # x, y ranges and top of the hub's 2-way block,
#   measured on the vendor STEP; which block is the screw terminal is read from its size (not in the research)
TERMINAL_SCREWS_X = (-29.84, -26.34)
DRIVER_D = 4.0
LOCK_HEAD_D = 5.5                   # M3 socket head cap screw of the chest lock (ISO 4762)
LOCK_HEAD_LENGTH = 3.0
BOOST = "boost_15v"                 # 15 V boost converter of the Jetson build
CARRIER_TOP_PARTS_MAX_MM = 16.7     # Jetson carrier: top-side parts at most 16.70 mm (SP-11324-001 drawing)
JETSON_PORT_ROW_Y = 32.0            # port-row block centre in the carrier stand-in's own Y
BOOST_MAX_WALL_GAP_MM = 2.0         # board to the +X wall: room for 1.4 mm bosses, no more
BOOST_END_STRIP_MM = 1.5            # ASSUMED free edge strip at each short end of the boost board (no drawing read)
TIE_WIDTH_MM = 2.5                  # a 2.5 mm cable tie
TIE_ROOM_MM = 2.0                   # the tie passes within this beyond each of the board's ends
JETSON_REMOVES = ("buck_5v", "fuse_5v", "pi5", "W09", "W19", "W22", "W48", "W49",
                  "W40", "W41", "W43", "W44")                       # what the Jetson build drops
JETSON_WIRES = ("W09J", "W19J", "W52", "W40J", "W41J", "W43J", "W44J")   # and the wires it adds
BOOST_DESIGN_W = 40.0               # W52 design rating at the kit's DC jack
BOOST_EFFICIENCY = 0.85
BATTERY_LOW_V = 9.0                 # boost input at the low end of the pack
PI_USB_PLUG_MM = 22.0
PI_USB_Z = (326.0, 378.0)           # the stand-in's USB / Ethernet block
SERVO_PLUG_DEPTH_MM = 10.0          # ASSUMED: the XC330's two connectors face out of its back, at the end
SERVO_PLUG_LENGTH_MM = 14.0         # far from the horn; neither position nor size is in the research
SLOT_COLUMN_MM = 20.0               # free height above a deck cable slot
IMU_HEADER_MARGIN_MM = 5.0          # beyond the two header edges of the IMU board (front and rear)
IMU_PLUG_HEIGHT_MM = 12.0           # on its component side
VENT_DEPTH_MM = 15.0                # a part this close behind the window counts as covering it
MAX_VENT_COVERED = 0.5
REAL_TOGGLE_BODY = ((36.0, 53.0), (-1.7, 21.0), (351.0, 381.0))   # NKK S1A body 18 x 30 x 23.7 from finder_r2 #20;
#   the model's stand-in is smaller, so the new parts are kept out of the real envelope as well
LED_BEHIND_PANEL_MM = 26.6
MIN_TIP_YAWED_DEG = 6.4             # regression floor, torso yawed +-90 deg: the smallest measured value is 6.4
#   (Jetson, +90 deg, backward); it was 6.0, which left room for the margin to shrink unnoticed


def _new_parts(built: list[m.Part]) -> list[m.Part]:
    names = {*p.CIRCUIT_SEATS, *p.PI5_ONLY_SEATS, *p.JETSON_ONLY_SEATS, "wiring_tray", "tray_standoffs",
             "motor_rail_led"}
    return [part for part in built if part.name in names]


def _part(built: list[m.Part], name: str) -> m.Part:
    return next(part for part in built if part.name == name)


def _pull_envelope(shape: cq.Shape, direction: tuple[int, int, int], travel: float) -> cq.Workplane:
    """The holder's own cross-section moved `travel` beyond its cover end."""
    outline = shape.BoundingBox()
    low = [outline.xmin, outline.ymin, outline.zmin]
    high = [outline.xmax, outline.ymax, outline.zmax]
    for axis, sign in enumerate(direction):
        if sign > 0:
            low[axis], high[axis] = high[axis], high[axis] + travel
        elif sign < 0:
            low[axis], high[axis] = low[axis] - travel, low[axis]
    return box((low[0], high[0]), (low[1], high[1]), (low[2], high[2]))


def _eh_headers(shape: cq.Shape) -> list[cq.BoundBox]:
    """Bounding boxes of the 3-pin TTL headers among a board's solids."""
    width, length = EH_HEADER_3PIN
    boxes = [solid.BoundingBox() for solid in shape.Solids()]
    return [b for b in boxes if b.xlen == pytest.approx(width, abs=0.05) and b.ylen == pytest.approx(length, abs=0.05)]


def test_terminals_have_a_port_for_every_wire_of_the_netlist() -> None:
    links = json.loads(WIRING.read_text(encoding="utf-8"))["links"]

    wires = {node: sum(node in (link["from"], link["to"]) for link in links) for node in TERMINAL_WIRES}
    ports = {node: len(blocks) * PORTS_PER_BLOCK - (len(blocks) - 1) * JUMPER_ENDS
             for node, blocks in TERMINAL_BLOCKS.items()}

    assert wires == dict(TERMINAL_WIRES)
    assert all(ports[node] >= wires[node] for node in wires)


def test_netlist_keeps_the_pi5_build_and_states_the_jetson_build_as_a_delta() -> None:
    netlist = json.loads(WIRING.read_text(encoding="utf-8"))
    phase2 = netlist["phase2_jetson"]

    base_ids = {component["id"] for component in netlist["components"]}
    known = (base_ids - set(phase2["removes"])) | {component["id"] for component in phase2["components"]}
    wires = [link["label"].split()[0] for link in phase2["links"]]

    assert {"buck_5v", "fuse_5v", "pi5"} <= base_ids and not {"boost_15v", "jetson"} & base_ids
    assert set(JETSON_REMOVES) <= set(phase2["removes"])
    assert wires == list(JETSON_WIRES)
    assert all(link["from"] in known and link["to"] in known for link in phase2["links"])


def _wire_id(link: dict) -> str:
    return link["label"].split()[0]


def _jetson_netlist(netlist: dict) -> tuple[set[str], list[dict]]:
    """Component ids and links of the Jetson build: Phase 1 less the removes, plus the phase2 additions."""
    phase2 = netlist["phase2_jetson"]
    removed = set(phase2["removes"])
    ids = {c["id"] for c in netlist["components"]} - removed | {c["id"] for c in phase2["components"]}
    kept = [link for link in netlist["links"] if _wire_id(link) not in removed]
    return ids, kept + phase2["links"]


def test_jetson_netlist_leaves_no_link_on_a_removed_part_and_fits_the_terminal_ports() -> None:
    # Arrange
    netlist = json.loads(WIRING.read_text(encoding="utf-8"))
    removed = set(netlist["phase2_jetson"]["removes"])
    base_wires = {_wire_id(link) for link in netlist["links"]}
    # Act
    ids, links = _jetson_netlist(netlist)
    dangling = sorted(_wire_id(link) for link in links if not {link["from"], link["to"]} <= ids)
    wires = {node: sum(node in (link["from"], link["to"]) for link in links) for node in TERMINAL_WIRES}
    ports = {node: len(blocks) * PORTS_PER_BLOCK - (len(blocks) - 1) * JUMPER_ENDS
             for node, blocks in TERMINAL_BLOCKS.items()}
    # Assert: every removed wire exists in Phase 1, nothing points at a removed part, the IMU is still fed
    assert {name for name in removed if name.startswith("W")} <= base_wires
    assert dangling == []
    assert "imu" in {end for link in links for end in (link["from"], link["to"])}
    assert all(wires[node] <= ports[node] for node in wires), wires


def test_jetson_supply_wires_carry_the_boost_design_rating() -> None:
    # Arrange
    links = {_wire_id(link): link for link in json.loads(WIRING.read_text(encoding="utf-8"))["phase2_jetson"]["links"]}
    # Act: input current of the boost converter at its design output
    design_in = BOOST_DESIGN_W / BOOST_EFFICIENCY / BATTERY_LOW_V
    # Assert
    assert links["W09J"]["max_amps"] >= design_in and links["W19J"]["max_amps"] >= design_in
    assert "AWG" in links["W52"]["label"]


def test_every_circuit_part_has_a_stand_in_with_its_own_mass(build: tuple[str, list[m.Part]]) -> None:
    compute, built = build
    expected = {*p.CIRCUIT_SEATS, "wiring_tray", "tray_standoffs", "motor_rail_led"}
    expected |= set(p.PI5_ONLY_SEATS) if compute == "pi5" else set(p.JETSON_ONLY_SEATS)

    found = {part.name: part for part in _new_parts(built)}

    assert set(found) == expected
    assert all(part.mass_g > 0 for part in found.values())
    assert sum(name.startswith("fuse_") for name in found) == FUSE_HOLDERS[compute]
    assert sum(name.startswith("terminal_") for name in found) == 4


def test_seat_sizes_follow_the_part_data(by_name: dict[str, m.Part]) -> None:
    for name, seat in {**p.CIRCUIT_SEATS, **p.PI5_ONLY_SEATS}.items():
        outline = by_name[name].shape.BoundingBox()

        assert sorted((outline.xlen, outline.ylen, outline.zlen)) == pytest.approx(sorted(v.SPEC[seat.key].size))
        assert by_name[name].mass_g == v.SPEC[seat.key].mass_g


def test_an_unknown_axis_order_is_rejected() -> None:
    with pytest.raises(ValueError, match="axis order"):
        v.oriented_size("fuse", "xxy")


def test_lid_closes_over_everything_in_the_tub(by_name: dict[str, m.Part]) -> None:
    in_tub = [*p.CIRCUIT_SEATS, "wiring_tray", "tray_standoffs"]

    tops = {name: by_name[name].shape.BoundingBox().zmax for name in in_tub}

    assert all(top <= p.TUB_TOP_Z - LID_GAP_MM for top in tops.values()), tops
    assert parts_hit(by_name["top_deck"].shape, [by_name[name] for name in in_tub]) == []


def test_neck_cable_path_stays_open_down_to_the_power_hub(build: tuple[str, list[m.Part]]) -> None:
    _, built = build
    floor = _part(built, "u2d2").shape.BoundingBox().zmax + 0.2

    column = rod("Z", (0.0, p.HEAD_CENTER_Y, floor), p.TUB_TOP_Z - floor, NECK_PATH_D)

    assert parts_hit(column, built, ignore=("head_shell",)) == []


def test_plugs_fit_on_the_used_hub_and_u2d2_ports(by_name: dict[str, m.Part]) -> None:
    hub_ports = _eh_headers(by_name["u2d2_power_hub"].shape)
    u2d2_ports = _eh_headers(by_name["u2d2"].shape)
    built = list(by_name.values())

    envelopes = [box((port.xmin, port.xmax), (port.ymin, port.ymax), (port.zmax, port.zmax + PLUG_ENVELOPE_MM))
                 for port in hub_ports + u2d2_ports]
    blocked = [parts_hit(envelope, built, ignore=("u2d2",)) for envelope in envelopes]

    assert len(hub_ports) == 3 and len(u2d2_ports) == 1
    assert blocked == [[], [], [], []]


def test_hub_screw_terminal_can_be_reached_from_above_and_from_the_side(by_name: dict[str, m.Part]) -> None:
    (x0, x1), (y0, y1), top = SCREW_TERMINAL
    new = _new_parts(list(by_name.values()))
    hub = by_name["u2d2_power_hub"].shape

    drivers = [rod("Z", (x, (y0 + y1) / 2, top), p.TUB_TOP_Z - top, DRIVER_D) for x in TERMINAL_SCREWS_X]
    wire_side = box((x0 - PLUG_ENVELOPE_MM, x0), (y0, y1), (p.MEASURED_PHB_PCB_TOP_Z + 0.1, top))

    assert common(hub, box((x0 + 1, x1 - 1), (y0 + 1, y1 - 1), (top - 2, top - 0.5))) > 0   # the block is there
    assert [parts_hit(driver, new) for driver in drivers] == [[], []]
    assert parts_hit(wire_side, new) == []


def test_pi_usb_plugs_keep_their_room_at_the_port_window(by_name: dict[str, m.Part]) -> None:
    board = by_name["compute_pi5"].shape.BoundingBox()

    plugs = box((board.xmin - PI_USB_PLUG_MM, board.xmin), (board.ymin, board.ymax), PI_USB_Z)

    assert parts_hit(plugs, _new_parts(list(by_name.values()))) == []


def test_chest_lock_screws_can_still_be_driven(build: tuple[str, list[m.Part]]) -> None:
    compute, built = build
    front = frame.chest_front_y(compute)
    seat_y = p.TUB_Y[0] - frame.LUG_DEPTH

    keys = [rod("Y", (side * p.CHEST_LOCK_X, front - 1.0, frame.CHEST_SCREW_Z), seat_y - front + 1.0, p.LOCK_KEY_BORE)
            for side in (1, -1)]
    heads = [rod("Y", (side * p.CHEST_LOCK_X, seat_y - LOCK_HEAD_LENGTH, frame.CHEST_SCREW_Z), LOCK_HEAD_LENGTH,
                  LOCK_HEAD_D) for side in (1, -1)]

    assert [parts_hit(path, _new_parts(built)) for path in (*keys, *heads)] == [[], [], [], []]


def test_boost_converter_exists_only_in_the_jetson_build(builds: dict[str, dict[str, m.Part]]) -> None:
    present = {compute: BOOST in built for compute, built in builds.items()}

    assert present == {"pi5": False, "jetson": True}
    assert builds["jetson"][BOOST].mass_g == v.SPEC["boost_15v"].mass_g > 0


def test_boost_converter_hits_nothing_and_stays_clear_of_the_carrier_top_side_parts(
        jetson_by_name: dict[str, m.Part]) -> None:
    built = list(jetson_by_name.values())
    outline = jetson_by_name[BOOST].shape.BoundingBox()
    pcb_top = frame.chest_front_y("jetson") + p.CHEST_WALL + p.COMPUTE_STANDOFF + v.PCB_THICKNESS

    keep_out = pcb_top + CARRIER_TOP_PARTS_MAX_MM

    assert outline.ymin - keep_out > 0.0
    assert parts_hit(jetson_by_name[BOOST].shape, built, ignore=(BOOST,)) == []


def test_boost_converter_lies_on_the_solid_plus_x_wall_inside_the_cartridge(jetson_by_name: dict[str, m.Part]) -> None:
    chest = jetson_by_name["chest_box_jetson"].shape
    outline = jetson_by_name[BOOST].shape.BoundingBox()
    inner_wall = p.TUB_HALF_WIDTH - p.CHEST_WALL

    behind = box((inner_wall + 0.05, p.TUB_HALF_WIDTH - 0.05), (outline.ymin, outline.ymax),
                 (outline.zmin, outline.zmax))

    assert outline.xlen == pytest.approx(v.SPEC["boost_15v"].size[2]) and outline.xmax <= inner_wall
    assert outline.ymax <= p.TUB_Y[0] and outline.ymin > frame.chest_front_y("jetson") + p.CHEST_WALL
    assert inner_wall - outline.xmax <= BOOST_MAX_WALL_GAP_MM
    assert common(chest, behind) == pytest.approx(behind.val().Volume(), abs=NO_VOLUME_MM3)


def test_boost_converter_rests_on_wall_ribs_at_both_board_ends(jetson_by_name: dict[str, m.Part]) -> None:
    # Arrange
    chest = jetson_by_name["chest_box_jetson"].shape
    board = jetson_by_name[BOOST].shape.BoundingBox()
    inner_wall = p.TUB_HALF_WIDTH - p.CHEST_WALL
    gap_x, span_y = (board.xmax + 0.05, inner_wall - 0.05), (board.ymin + 0.5, board.ymax - 0.5)
    # Act: the board's end strips (the edge where a board can bear) and its middle, between board and wall
    ends = [box(gap_x, span_y, (board.zmin + 0.2, board.zmin + BOOST_END_STRIP_MM)),
            box(gap_x, span_y, (board.zmax - BOOST_END_STRIP_MM, board.zmax - 0.2))]
    middle = box(gap_x, span_y, (board.zmin + BOOST_END_STRIP_MM + 1.0, board.zmax - BOOST_END_STRIP_MM - 1.0))
    # Assert: something holds the board off the wall at both ends, and its middle stays open to the air
    assert [is_solid_there(chest, end) for end in ends] == [True, True]
    assert common(chest, middle) == pytest.approx(0.0, abs=NO_VOLUME_MM3)


def test_boost_converter_tie_runs_through_the_plus_x_wall_round_the_board(jetson_by_name: dict[str, m.Part]) -> None:
    # Arrange
    built = list(jetson_by_name.values())
    chest = jetson_by_name["chest_box_jetson"].shape
    board = jetson_by_name[BOOST].shape.BoundingBox()
    inner_wall, y = p.TUB_HALF_WIDTH - p.CHEST_WALL, (board.ymin + board.ymax) / 2
    band_y = (y - TIE_WIDTH_MM / 2, y + TIE_WIDTH_MM / 2)
    below = (board.zmin - TIE_ROOM_MM, board.zmin - TIE_ROOM_MM + TIE_THICKNESS_MM)
    above = (board.zmax + TIE_ROOM_MM - TIE_THICKNESS_MM, board.zmax + TIE_ROOM_MM)
    # Act: the band through the wall under and over the board, over the board's inner face, and outside the wall
    through = [box((inner_wall - 0.1, p.TUB_HALF_WIDTH + 0.1), band_y, z) for z in (below, above)]
    inside = box((board.xmin - TIE_THICKNESS_MM, board.xmin), band_y, (below[0], above[1]))
    outside = box((p.TUB_HALF_WIDTH, p.TUB_HALF_WIDTH + TIE_THICKNESS_MM), band_y, (below[0], above[1]))
    # Assert
    assert [common(chest, slot) for slot in through] == pytest.approx([0.0, 0.0], abs=NO_VOLUME_MM3)
    assert parts_hit(inside, built, ignore=(BOOST,)) == [] and parts_hit(outside, built) == []


def test_jetson_port_row_reaches_the_carrier_top_side_maximum_and_hits_nothing(
        jetson_by_name: dict[str, m.Part]) -> None:
    board = jetson_by_name["compute_jetson"].shape
    pcb_top = frame.chest_front_y("jetson") + p.CHEST_WALL + p.COMPUTE_STANDOFF + v.PCB_THICKNESS
    row_z = p.COMPUTE_CENTER_Z["jetson"] + JETSON_PORT_ROW_Y

    row_top = box((-1.0, 1.0), (pcb_top + CARRIER_TOP_PARTS_MAX_MM - 0.5, pcb_top + CARRIER_TOP_PARTS_MAX_MM - 0.05),
                  (row_z - 1.0, row_z + 1.0))
    above = box((-1.0, 1.0), (pcb_top + CARRIER_TOP_PARTS_MAX_MM + 0.05, pcb_top + CARRIER_TOP_PARTS_MAX_MM + 0.5),
                (row_z - 1.0, row_z + 1.0))

    assert is_solid_there(board, row_top) and common(board, above) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert parts_hit(board, list(jetson_by_name.values()), ignore=("compute_jetson",)) == []


def test_shoulder_servo_cable_exits_stay_free(by_name: dict[str, m.Part]) -> None:
    built = list(by_name.values())
    blocked = {}
    for name in ("shoulder_servo_left", "shoulder_servo_right"):
        body = by_name[name].shape.BoundingBox()
        side = 1 if body.xmax > 0 else -1
        back = min(abs(body.xmin), abs(body.xmax))
        behind = tuple(sorted((side * (back - SERVO_PLUG_DEPTH_MM), side * back)))
        zone = box(behind, (body.ymin, body.ymin + SERVO_PLUG_LENGTH_MM), (body.zmin, body.zmax))
        blocked[name] = parts_hit(zone, built, ignore=(name,))

    assert blocked == {"shoulder_servo_left": [], "shoulder_servo_right": []}


def test_deck_cable_slots_stay_open_and_the_tie_slots_do_not_run_into_them(by_name: dict[str, m.Part]) -> None:
    deck_top = p.MEASURED_TB_TOP_Z + p.DECK_THICKNESS
    near, far = frame.LEG_CABLE_SLOT_X
    slots = {"left": ((near, far), frame.LEFT_CABLE_SLOT_Y), "right": ((-far, -near), frame.RIGHT_CABLE_SLOT_Y)}
    new = _new_parts(list(by_name.values()))
    tub = by_name["torso_tub"].shape

    columns = {side: box(x, y, (deck_top, deck_top + SLOT_COLUMN_MM)) for side, (x, y) in slots.items()}
    through = {side: box(x, y, (p.MEASURED_TB_TOP_Z + 0.1, deck_top - 0.1)) for side, (x, y) in slots.items()}

    assert {side: parts_hit(column, new) for side, column in columns.items()} == {"left": [], "right": []}
    assert all(common(tub, slot) == pytest.approx(0.0, abs=NO_VOLUME_MM3) for slot in through.values())
    assert frame.STACK_TIE_Y + frame.TIE_SLOT[0] < min(frame.LEFT_CABLE_SLOT_Y[0], frame.RIGHT_CABLE_SLOT_Y[0])


def test_imu_board_and_its_header_edges_stay_free(by_name: dict[str, m.Part]) -> None:
    board = by_name["imu_bno085"].shape.BoundingBox()

    zone = box((board.xmin, board.xmax + IMU_PLUG_HEIGHT_MM),
               (board.ymin - IMU_HEADER_MARGIN_MM, board.ymax + IMU_HEADER_MARGIN_MM), (board.zmin, board.zmax))

    assert parts_hit(zone, _new_parts(list(by_name.values()))) == []


def test_at_least_half_of_the_vent_window_stays_uncovered(by_name: dict[str, m.Part]) -> None:
    new = _new_parts(list(by_name.values()))
    inner = -(p.TUB_HALF_WIDTH - p.SIDE_PLATE_THICKNESS)
    y0, y1 = frame.VENT_WINDOW_Y
    z0, z1 = p.MEASURED_TB_TOP_Z + p.DECK_THICKNESS + frame.VENT_WINDOW_SILL, frame.VENT_WINDOW_TOP_Z
    rays = [(y0 + (i + 0.5) * (y1 - y0) / 11, z0 + (k + 0.5) * (z1 - z0) / 10) for i in range(11) for k in range(10)]

    covered = sum(bool(parts_hit(rod("X", (inner, y, z), VENT_DEPTH_MM, PIN_D), new)) for y, z in rays)

    assert covered / len(rays) <= MAX_VENT_COVERED


def test_each_fuse_pulls_straight_out_of_its_holder(build: tuple[str, list[m.Part]]) -> None:
    compute, built = build
    seats = {**p.CIRCUIT_SEATS, **(p.PI5_ONLY_SEATS if compute == "pi5" else {})}
    lid_off = ("top_deck", "neck_post", "head_wheel", "head_shell")
    blocked = {}
    for name, seat in seats.items():
        if seat.pull is None:
            continue
        envelope = _pull_envelope(_part(built, name).shape, seat.pull, FUSE_PULL_MM)
        blocked[name] = parts_hit(envelope, built, ignore=(name, *lid_off))

    assert set(TUB_FUSES) <= set(blocked)
    assert all(hits == [] for hits in blocked.values()), blocked


def test_fuse_f6_pulls_out_inside_the_cartridge_alone(by_name: dict[str, m.Part]) -> None:
    cartridge = by_name["chest_box_pi5"].shape.BoundingBox()

    envelope = _pull_envelope(by_name["fuse_f6_5v"].shape, p.PI5_ONLY_SEATS["fuse_f6_5v"].pull, FUSE_PULL_MM)
    outline = envelope.val().BoundingBox()

    assert cartridge.ymin < outline.ymin and outline.ymax <= cartridge.ymax     # nothing of it is in the tub
    assert parts_hit(envelope, list(by_name.values()), ignore=("fuse_f6_5v",)) == []


def test_tray_screws_onto_two_hub_holes_rests_on_the_u2d2_and_is_held_by_the_lid(by_name: dict[str, m.Part]) -> None:
    tray, posts, hub = (by_name[name].shape for name in ("wiring_tray", "tray_standoffs", "u2d2_power_hub"))
    plate_z = frame.tray_plate_z()

    points = frame.tray_standoff_points()
    blocked = [(x, y) for x, y in points
               if common(tray, rod("Z", (x, y, plate_z[0] - 1.0), 12.0, PIN_D)) > NO_VOLUME_MM3
               or common(hub, rod("Z", (x, y, p.MEASURED_PHB_PCB_TOP_Z - 1.5), 1.4, PIN_D)) > NO_VOLUME_MM3]

    lifted_out = ("top_deck", "neck_post", "head_wheel", "head_shell")
    (foot_x, foot_y), (post_x, post_y) = frame.TRAY_REAR_FOOT, frame.TRAY_LID_POST
    u2d2_top = by_name["u2d2"].shape.BoundingBox().zmax
    foot = box(foot_x, foot_y, (u2d2_top + 0.1, plate_z[0]))
    post = box(post_x, post_y, (plate_z[1], p.TUB_TOP_Z - 0.5))
    above = frame.TRAY_LANE_FLOOR_TOP_Z + 0.1
    drivers = [rod("Z", (x, y, above), p.TUB_TOP_Z - above, SCREW_HEAD_M3_D) for x, y in points]

    assert len(points) == 2 and blocked == []
    assert [parts_hit(driver, list(by_name.values()), ignore=lifted_out) for driver in drivers] == [[], []]
    assert common(tray, foot) == pytest.approx(foot.val().Volume(), rel=0.01)      # 0.05 mm above the U2D2
    assert common(tray, post) == pytest.approx(post.val().Volume(), rel=0.01)      # 0.4 mm under the lid
    assert posts.BoundingBox().zmax == pytest.approx(plate_z[0])


def test_tie_paths_are_open_on_both_sides(by_name: dict[str, m.Part]) -> None:
    built = list(by_name.values())
    deck_z = (p.MEASURED_TB_TOP_Z - 6.0, p.MEASURED_TB_TOP_Z + p.DECK_THICKNESS + 6.0)
    slot_w, slot_l = frame.TIE_SLOT
    probes = {}
    for index, x in enumerate(frame.STACK_TIE_X):                       # deck slots of the front fuse stack
        probes[f"deck {index}"] = rod("Z", (x + slot_l / 2, frame.STACK_TIE_Y + slot_w / 2, deck_z[0]),
                                      deck_z[1] - deck_z[0], PIN_D)
        behind = (frame.STACK_TIE_Y + 0.05, frame.STACK_TIE_Y + TIE_THICKNESS_MM + 0.05)    # past the servo's end
        probes[f"stack {index}"] = box((x, x + slot_l), behind, (deck_z[1] - 5.9, p.TUB_TOP_Z - 5.0))
    wall = p.TUB_HALF_WIDTH
    for y in frame.F6_TIE_Y:                                            # cartridge wall slots of fuse holder F6
        for z in frame.F6_TIE_Z:
            probes[f"f6 {y} {z}"] = rod("X", (wall - p.CHEST_WALL - 1.5, y + slot_w / 2, z + slot_l / 2), 6.0, PIN_D)
    stop = by_name["battery_stop"].shape.BoundingBox()
    probes["battery stop"] = rod("Y", (sum(frame.BATTERY_STOP_TIE_X) / 2, stop.ymin - 3.0,
                                      frame.BATTERY_STOP_TIE_Z + slot_w / 2), stop.ylen + 6.0, PIN_D)

    blocked = {label: hits for label, probe in probes.items() if (hits := parts_hit(probe, built))}

    assert blocked == {}


def test_f1_lies_over_both_stack_tie_slots_with_the_battery_lead_slot_at_its_lead_end(
        by_name: dict[str, m.Part]) -> None:
    holder = by_name["fuse_f1_main"].shape.BoundingBox()
    _, slot_l = frame.TIE_SLOT
    (slot_x0, slot_x1), (slot_y0, slot_y1) = frame.BATTERY_LEAD_SLOT

    assert holder.xmin < min(frame.STACK_TIE_X) and max(frame.STACK_TIE_X) + slot_l < holder.xmax
    assert holder.ymin < slot_y0 and slot_y1 < holder.ymax                  # the slot is in line with the holder
    assert slot_x0 < slot_x1 <= holder.xmin < slot_x1 + LEAD_SLOT_GAP_MM    # ... and just beyond its lead end
    assert p.CIRCUIT_SEATS["fuse_f1_main"].pull == (1, 0, 0)               # the fuse comes out away from the slot


@pytest.mark.parametrize("compute", list(assembly.COMPUTE_BOARDS))
def test_battery_lead_slot_is_cut_through_the_deck_and_open_below_it_while_the_pack_slides_out(
        builds: dict[str, dict[str, m.Part]], compute: str) -> None:
    built = builds[compute]
    slot_x, slot_y = frame.BATTERY_LEAD_SLOT
    deck = (p.MEASURED_TB_TOP_Z, p.MEASURED_TB_TOP_Z + p.DECK_THICKNESS)
    battery = built["battery_3s"].shape

    through = box(slot_x, slot_y, (deck[0] + 0.1, deck[1] - 0.1))
    below = box(slot_x, slot_y, (deck[0] - LEAD_SLOT_DROP_MM, deck[0]))
    swept = [common(battery.translate((-step, 0.0, 0.0)), below) for step in BATTERY_EXIT_STEPS_MM]

    assert common(built["torso_tub"].shape, through) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert parts_hit(below, list(built.values())) == []
    assert swept == pytest.approx([0.0] * len(BATTERY_EXIT_STEPS_MM), abs=NO_VOLUME_MM3)


def test_harness_pptcs_are_a_point_mass_on_top_of_the_stack_outside_the_pi_header_plug_zone(
        by_name: dict[str, m.Part]) -> None:
    pptc = next(extra for extra in checks.EXTRAS if extra.name == "pptc_set")
    stack = by_name["fuse_f3_motor"].shape.BoundingBox()
    x, y, z = pptc.center

    assert pptc.mass_g == PPTC_SET_G and pptc.turns_with_torso
    assert "RXEF025" in pptc.note and "RUEF250" in pptc.note
    assert stack.xmin <= x <= PPTC_MAX_X and stack.ymin <= y <= stack.ymax
    assert stack.zmax < z <= p.TUB_TOP_Z - LID_GAP_MM


def test_right_apron_of_the_tray_has_no_tie_slots_left(by_name: dict[str, m.Part]) -> None:
    (x0, x1), face, top = frame.TRAY_APRON["right"]
    plate_top = frame.tray_plate_z()[1]

    apron = box((x0, x1), (face, face + frame.TRAY_APRON_THICKNESS), (plate_top, top))

    assert common(by_name["wiring_tray"].shape, apron) == pytest.approx(apron.val().Volume(), abs=NO_VOLUME_MM3)


def test_indicator_hole_is_cut_and_its_body_has_room_behind_the_plate(by_name: dict[str, m.Part]) -> None:
    tub, led = by_name["torso_tub"].shape, by_name["motor_rail_led"].shape
    x, z = p.LED_CENTER
    outline = led.BoundingBox()
    through = (p.TUB_Y[1] - p.SIDE_PLATE_THICKNESS - 0.5, p.TUB_Y[1] + 0.5)

    gauge = rod("Y", (x, through[0], z), through[1] - through[0], v.PANEL_LED_HOLE_D - 0.1)

    assert common(tub, gauge) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert p.TUB_Y[1] - outline.ymin == pytest.approx(LED_BEHIND_PANEL_MM, abs=0.05)
    assert parts_hit(led, list(by_name.values()), ignore=("motor_rail_led",)) == []
    assert outline.xmin > by_name["speaker"].shape.BoundingBox().xmax          # the bezel is not behind the speaker


def test_new_parts_stay_out_of_the_real_toggle_body(by_name: dict[str, m.Part]) -> None:
    x, y, z = REAL_TOGGLE_BODY

    assert parts_hit(box(x, y, z), _new_parts(list(by_name.values()))) == []


def test_torso_yawed_turns_only_the_rows_above_the_yaw_joint() -> None:
    rows = [{"name": "upper", "mass_g": 1.0, "center": [10.0, -20.0, 400.0], "turns_with_torso": True},
            {"name": "lower", "mass_g": 1.0, "center": [10.0, -20.0, 100.0], "turns_with_torso": False}]

    plus, minus = checks.torso_yawed(rows, 90), checks.torso_yawed(rows, -90)

    assert plus[0]["center"] == pytest.approx([20.0, 10.0, 400.0])
    assert minus[0]["center"] == pytest.approx([-20.0, -10.0, 400.0])
    assert plus[1]["center"] == minus[1]["center"] == [10.0, -20.0, 100.0]
    assert rows[0]["center"] == [10.0, -20.0, 400.0]                         # the input rows are not changed


def test_tip_angles_with_the_torso_yawed_keep_a_floor(build: tuple[str, list[m.Part]]) -> None:
    _, built = build

    summary = checks.summarize(checks.mass_rows(built))
    yawed = [summary[key] for key in ("tip_angles_torso_yaw_plus90_deg", "tip_angles_torso_yaw_minus90_deg")]

    assert all(set(angles) == {"backward", "forward", "sideways"} for angles in yawed)
    assert min(min(angles.values()) for angles in yawed) >= MIN_TIP_YAWED_DEG


def test_pessimistic_masses_cannot_be_changed_and_wiring_counts_wire_only(parts: list[m.Part]) -> None:
    wiring = next(extra for extra in checks.EXTRAS if extra.name == "wiring_and_connectors")

    nominal = {extra.name: extra.mass_g for extra in checks.EXTRAS}
    slip_g = sum(mass - nominal[name] for name, mass in checks.PESSIMISTIC.items())

    with pytest.raises(TypeError):
        checks.PESSIMISTIC["head_cover"] = 0.0          # type: ignore[index]

    assert wiring.mass_g == 40.0 and "wire, crimps and sleeves only" in wiring.note
    assert checks.PESSIMISTIC["wiring_and_connectors"] == 100.0
    assert set(checks.PESSIMISTIC) <= set(nominal)       # every pessimistic mass replaces an assumed point mass
    # cover 85 -> 150, wiring 40 -> 100, robe_upper 48.5 -> 79.3, robe_skirt 43.3 -> 106.3
    assert slip_g == pytest.approx(218.8)
    assert checks.summarize(checks.mass_rows(parts, checks.PESSIMISTIC))["total_g"] == pytest.approx(
        checks.summarize(checks.mass_rows(parts))["total_g"] + slip_g, abs=0.2)


def test_sim_torso_link_carries_the_circuit_parts(build: tuple[str, list[m.Part]]) -> None:
    _, built = build
    summary = checks.summarize(checks.mass_rows(built))

    links = checks.sim_links(built)

    carried_g = 1000.0 * sum(links[name]["mass_kg"] for name in ("torso_above_yaw", "arm_left", "arm_right"))
    assert all(assembly.turns_with_torso(part.name) for part in _new_parts(built))
    assert carried_g == pytest.approx(summary["mass_above_yaw_joint_g"], abs=1.0)
