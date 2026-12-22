"""Leg posture from evaluation traces via FK (monitoring tool, not in the fingerprint).

Usage: python -I tools/leg_posture.py <run>/.plant/ <eval dir with traces/> [...]
width = lateral sole spacing (home 10.5 cm); toe = foot yaw, + out / - in; knee = mean knee flexion (home 30 deg);
swing clearance = peak sole height per swing above its lowest value. The pelvis-sole column is not meaningful.
"""
import sys, glob, json, numpy as np, mujoco
P = sys.argv[1]
m = mujoco.MjModel.from_xml_path(P + "Models/M3.xml"); d = mujoco.MjData(m)
z0 = np.load(P + "Inputs/plant.npz"); names = json.load(open(P + "Inputs/control.json"))["names"]; q = z0["q"]
J = {n: q[names.index(n)] for n in names}
def toe(side):
    R = d.xmat[m.body(f"{side}_foot").id].reshape(3, 3); f = R @ np.array([0, -1, 0])  # foot forward axis (robot faces -y)
    a = np.degrees(np.arctan2(f[0], -f[1]))
    return a if side == "l" else -a   # + = toe out for both feet
def home_stats():
    d.qpos[:] = 0; d.qpos[3] = 1; d.qpos[q] = z0["home"]; mujoco.mj_kinematics(m, d)
    l, r = d.geom_xpos[m.geom("l_sole").id], d.geom_xpos[m.geom("r_sole").id]
    return 100 * (l[0] - r[0]), toe("l"), toe("r"), np.degrees(z0["home"][names.index("l_knee")]), 100 * (d.xpos[m.body("pelvis").id][2] - min(l[2], r[2]))
hw, htl, htr, hk, hh = home_stats()
print(f"{'home pose':44s} width {hw:5.1f}cm toe L/R {htl:+5.1f}/{htr:+5.1f}° knee {hk:4.1f}° pelvis-sole {hh:4.1f}cm")
for path in sys.argv[2:]:
    W, TL, TR, K, H, CL = [], [], [], [], [], []
    for f in sorted(glob.glob(path + "/traces/*.npz")):
        Z = np.load(f); pose = Z["pose"][150:]; grf = Z["grf"][150:].mean(1) / (2.903233 * 9.81)
        fz = []
        for k, qq in enumerate(pose):
            d.qpos[:] = qq; mujoco.mj_kinematics(m, d)
            l, r = d.geom_xpos[m.geom("l_sole").id], d.geom_xpos[m.geom("r_sole").id]
            yaw = np.arctan2(2*(qq[3]*qq[6]+qq[4]*qq[5]), 1-2*(qq[5]**2+qq[6]**2))
            dd = l[:2] - r[:2]; W.append(100 * (dd[0]*np.cos(yaw) + dd[1]*np.sin(yaw)))
            TL.append(toe("l")); TR.append(toe("r")); H.append(100 * (d.xpos[m.body("pelvis").id][2] - min(l[2], r[2])))
            fz.append((l[2], r[2]))
        fz = np.array(fz); K.append(np.degrees(pose[:, J["l_knee"]]).mean()); K.append(np.degrees(pose[:, J["r_knee"]]).mean())
        for s in range(2):  # peak sole height during each swing (no contact)
            sw = grf[:, s] < 0.05; edges = np.diff(np.r_[0, sw.astype(int), 0])
            for a, b in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)):
                if b - a >= 3: CL.append(100 * (fz[a:b, s].max() - fz[:, s].min()))
    print(f"{'/'.join(path.split('/')[-3:])[:44]:44s} width {np.mean(W):5.1f}cm toe L/R {np.mean(TL):+5.1f}/{np.mean(TR):+5.1f}° knee {np.mean(K):4.1f}° pelvis-sole {np.mean(H):4.1f}cm swing clearance {np.mean(CL):.1f}cm (p10 {np.percentile(CL,10):.1f})")
