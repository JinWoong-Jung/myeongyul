"""Independent, limited length sensitivity for I6-R1, not a replacement cable model.
From this folder: python -B route_audit.py <empty or new output directory>. Needs NumPy.
Reads only CSV, JSON, source text and numeric NPZ arrays. No Drive script execution.
"""
from pathlib import Path
import csv, json, hashlib, math, sys
import numpy as np

root = Path(__file__).resolve().parents[1] / "06_Research_Index" / "Evidence"
b = root / "B1"
c = root / "C6" / "Configs"
verify = b / "Verification"
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
if any(out.iterdir()):
    raise FileExistsError("Select an empty directory.")

def text(path):
    return path.read_text(encoding="utf-8-sig")

def records(path):
    return list(csv.DictReader(line for line in text(path).splitlines() if not line.startswith("#")))

def write(name, entries):
    with (out / name).open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=entries[0].keys())
        writer.writeheader()
        writer.writerows(entries)

network = json.loads(text(verify / "Electrical" / "networks.json"))
schedule = {(row["variant"], row["route"]): row for row in records(b / "Handoff" / "Cable_Route_Schedule.csv")}
all_routes, segments, plugs = [], [], []
deltas = {}
for v in ("H1", "H2"):
    geo = json.loads(text(verify / "Inventor" / f"routes_{v}.json"))["new"]
    for name, data in sorted(geo.items()):
        key = {"H1_LO_05D": "LO_05", "H1_LO_12D": "LO_12"}.get(name, name)
        row = schedule[v, key]
        assert data["linkA"] == row["link_start"] and data["linkB"] == row["link_end"]
        first = math.dist(data["pts"][0], json.loads(row["exit_start_xyz"]))
        last = math.dist(data["pts"][-1], json.loads(row["exit_end_xyz"]))
        ref = float(row["centreline_mm"])
        all_routes.append(dict(variant=v, route=name, segment=row["electrical_segment"],
                               handoff_mm=ref, export_mm=data["length_mm"],
                               change_mm=round(data["length_mm"] - ref, 1),
                               start_shift_mm=round(first, 3), end_shift_mm=round(last, 3)))
    for segment, service in ({"knee_L": 110, "knee_R": 110} if v == "H1" else {"knee_L":35, "knee_R":35, "W2":20}).items():
        edge = next(x for x in network[v] if x["segment"] == segment)
        group = [item for item in all_routes if item["segment"] == segment and item["variant"] == v]
        assert len(group) == (3 if segment == "W2" else 7)
        scheduled = sum(item["handoff_mm"] for item in group)
        exported = sum(item["export_mm"] for item in group)
        assert abs(scheduled + service - edge["mm"]) < 0.05 * len(group) + 1e-6
        shift = round(exported - scheduled, 1)
        deltas[v,segment] = shift
        segments.append(dict(variant=v, segment=segment, paths=len(group), handoff_mm=round(scheduled,1),
                             export_mm=round(exported,1), difference_mm=shift, service_mm=service,
                             electrical_network_cut_mm=round(edge["mm"],4),
                             constant_slack_delta_g=round(edge["g_m"] * shift / 1000,5)))
        if segment == "W2":
            continue
        codes = sorted(q["route"] for q in group)
        endpoint = codes[-1]
        terminal = next(code for code in codes if code.endswith("_5l4"))
        before = geo[endpoint]
        after = geo[terminal]
        plugs.append(dict(variant=v, segment=segment, sorted_last=endpoint, allocated_link=before["linkB"],
                          inspect_route=terminal, expected_region=after["linkB"], assumed_half_fixed_g=edge["fixed_g"]/2,
                          xyz_sorted_mm=json.dumps(before["pts"][-1]), xyz_5l4_start_mm=json.dumps(after["pts"][0]),
                          xyz_5l4_end_mm=json.dumps(after["pts"][-1])))
assert len(all_routes) == 33
assert "rids = sorted(k for k in routes" in text(b / "Automation/m1_mass.py")
write("Route_Revision.csv", all_routes)
write("Length_Bridge.csv", segments)
write("Terminal_Owner.csv", plugs)

# Recompute same-sample knee voltage using only the two independent H2 knee branches.
# Other H2 routes do not feed M05 or M11. Current is fixed by the original torque model.
config = json.loads(text(c / "design.json"))
ctrl = json.loads(text(c / "control.json"))
source = text(b / "References/SOURCES.md")
data = [row for row in records(verify / "Electrical/voltage_by_case.csv") if row["network"]=="H2"]
tags = sorted({r["trace"] for r in data})
assert len(tags) == 8
for name in ["design.json","control.json"] + [x+".npz" for x in tags]:
    path = c / name
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    assert f"| Drive_Phase6C/Configs/{name} | {path.stat().st_size} | {sha[:16]} |" in source
V = config["rail_V"]
motor = ctrl["packages"]["B"]
idle = np.array([{"XL":.15, "XC":.06, "M210":.08}[id_] for id_ in motor])
torque, amps = np.array([ctrl["spec"][id_][1:3] for id_ in motor]).T
factor = 1 + .00393 * (config["temperature_C"] - 20)
fuse = config["fuses"][config["fuse"]][1]
outcomes = []
for tag in tags:
    with np.load(c / f"{tag}.npz", allow_pickle=False) as source_arrays:
        applied, speed = (source_arrays[key].astype(float) for key in ("applied","dq"))
    assert applied.shape == speed.shape and applied.shape[1] == 13
    current = idle + (np.maximum(applied * speed, 0) / .65 + (applied * amps / torque)**2 * 11.1 / amps) / V
    total = current.sum(axis=1) + 2 * config["arm_each_W"] / V
    for case in ("low","combined"):
        ref = next(x for x in data if x["trace"] == tag and x["case"] == case)
        combined = case == "combined"
        rail = V * (1 - config["rail_tol"]) - (.222 if combined else config["step_allow_V"])
        base = rail - total * (12 if combined else config["common_mOhm"]) * .001
        for motor_id,segment in (("M05","knee_L"),("M11","knee_R")):
            edge, = [edge for edge in network["H2"] if motor_id in edge["motors"]]
            assert edge["segment"] == segment and edge["motors"] == [motor_id] and edge["root"]==1
            resistance = (2 * 16.2 / 304.8 if combined else 2*.0175/edge["mm2"]) * factor
            fixed = edge["contacts"] * (20 if combined else config["contact_mOhm"]) + fuse + (5 if combined else config["branch_pcb_mOhm"])
            i = current[:,int(motor_id[1:])-1]
            change = deltas["H2",segment]
            previous = base - i * (fixed + resistance * edge["mm"]) / 1000
            trial = previous - i * (resistance * change) / 1000
            orig = float(ref[motor_id+"_min_V"])
            assert round(float(previous.min()),3) == orig
            outcomes.append(dict(trace=tag, failed_input=int(tag=="cycle_align"), case=case, motor=motor_id,
                                 samples=len(i), published_V=orig, base_recomputed_V=round(float(previous.min()),7),
                                 delta_mm=change, wire_delta_mOhm=round(resistance * change,6),
                                 trial_min_V=round(float(trial.min()),7),
                                 trial_minus_base_mV=round(float(trial.min()-previous.min())*1000,5),
                                 trial_min_sample=int(trial.argmin()), trial_min_s=round(float(trial.argmin())*config["dt_s"],4)))
write("Knee_Length_Sensitivity.csv", outcomes)
print(len(outcomes),"reference minima match at 0.001 V. Hypothetical length change only.")
print(segments)
for case in ("low","combined"):
    for include in (False,True):
        print(min((r for r in outcomes if r["case"]==case and (include or not r["failed_input"])),key=lambda r:r["trial_min_V"]))
