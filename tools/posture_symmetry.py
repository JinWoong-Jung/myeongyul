"""Left/right posture symmetry of evaluation traces via MuJoCo FK (monitoring tool, not in the fingerprint).

Usage: python -I tools/posture_symmetry.py <run>/.plant/ <evaluation dir with traces/> [...]
feetΔx = feet midpoint minus pelvis along +x (robot left = viewer right in the front camera video).
L/R off = lateral distance of each sole from the pelvis (symmetric home: 5.25 cm each).
Joint means in degrees; mirror signs are +1 for these joints, so a symmetric gait has equal L/R values.
"""
import sys, glob, json, numpy as np, mujoco
P = sys.argv[1]
m = mujoco.MjModel.from_xml_path(P + "Models/M3.xml"); d = mujoco.MjData(m)
z0 = np.load(P + "Inputs/plant.npz"); names = json.load(open(P + "Inputs/control.json"))["names"]; q = z0["q"]
J = {n: q[names.index(n)] for n in names}
print(f"{'run/eval':58s} {'feetΔx':>7s} {'L off':>6s} {'R off':>6s} {'pel yaw':>7s} {'hipYaw L/R':>11s} {'hipRoll L/R':>12s} {'ankRoll L/R':>12s}")
for path in sys.argv[2:]:
    vals = []
    for f in sorted(glob.glob(path + "/traces/*.npz")):
        Z = np.load(f)["pose"][150::4]; r = []
        for qq in Z:
            d.qpos[:] = qq; mujoco.mj_kinematics(m, d)
            l, rr = d.geom_xpos[m.geom("l_sole").id][0], d.geom_xpos[m.geom("r_sole").id][0]
            px = d.xpos[m.body("pelvis").id][0]; R = d.xmat[m.body("pelvis").id].reshape(3, 3)
            r.append([(l + rr) / 2 - px, l - px, px - rr, np.degrees(np.arctan2(R[1, 0], R[0, 0]))])
        r = np.mean(r, 0); jd = {n: np.degrees(Z[:, J[n]].mean()) for n in names}
        vals.append([100*r[0], 100*r[1], 100*r[2], r[3], jd["l_hip_yaw"], jd["r_hip_yaw"], jd["l_hip_roll"], jd["r_hip_roll"], jd["l_ankle_roll"], jd["r_ankle_roll"]])
    v = np.mean(vals, 0)
    print(f"{path[:58]:58s} {v[0]:+6.2f}c {v[1]:5.1f}c {v[2]:5.1f}c {v[3]:+6.1f}° {v[4]:+5.1f}/{v[5]:+5.1f} {v[6]:+5.1f}/{v[7]:+5.1f} {v[8]:+5.1f}/{v[9]:+5.1f}")
