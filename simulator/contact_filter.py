"""Optional time filter on the state estimator's support-foot decision.

The Phase 6 estimator (research/.../Source/state_estimator.py, read-only here) decides every tick
which foot supports the body (`mix`, 1 = left) and fuses that leg's kinematic velocity into the
body velocity and position. A decision that is wrong for a single tick moves the estimated
position and velocity, and the policy cannot tell from its observations (envelope sweep
2026-12-24: 0.5 % wrong decisions per tick -> 7/50 falls in stop/restart, 2 % -> 22/50).

`filtered_estimator(Estimator, window)` returns a subclass whose update() is the original update
with one change: the decision used for fusion is the median of the last `window` decisions, so a
decision that flips for fewer than window/2 ticks is ignored, at the cost of (window-1)/2 ticks of
lag at real support changes. Config / deploy key "contact_filter" (default 0 = off, original
estimator unchanged). The real-robot runtime must use the same filter as the simulation.
"""
import sys

import numpy as np


def filtered_estimator(Estimator, window):
    window = int(window)
    if window < 3 or window % 2 == 0:
        raise ValueError("contact_filter must be an odd window >= 3")
    se = sys.modules[Estimator.__module__]
    rotvec, mv, angles = se.rotvec, se.mv, se.angles

    class FilteredEstimator(Estimator):
        contact_window = window

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.mix_hist = np.zeros((self.n, window - 1))

        # Copy of Estimator.update (Phase6_0 state_estimator.py); only the marked block differs.
        def update(self, p, phase, ramp):
            p.validate()
            if p.tick != self.tick + 1:
                raise ValueError('non-sequential tick')
            self.tick = p.tick
            w = p.gyro[:, -1]
            q = p.q.copy()
            q[:, :13] += self.pred * p.joint_age[:, None] * p.dq
            if not self.tick:
                v = np.zeros_like(w); v[:, 2] = q[:, 0]
                self.rot = rotvec(v) @ self.body.imu
                self.ref = angles(self.rot)[:, 2]
            else:
                dR = rotvec(p.gyro * .002)
                dv = np.zeros_like(w)
                for k in range(10):
                    self.rot = self.rot @ dR[:, k]
                    a = mv(self.rot, p.accel[:, k])
                    a[:, 2] -= 9.81
                    self.dead += .002 * self.vi + .000002 * a
                    self.vi += .002 * a; dv += .002 * a
                av = p.accel.mean(1)
                norm = np.linalg.norm(av, axis=1)
                good = (abs(norm - 9.81) < .35) & (np.linalg.norm(w, axis=1) < .5)
                da = np.cross(av / np.maximum(norm[:, None], .01), self.rot[:, 2])
                self.rot = self.rot @ rotvec(.002 * da * good[:, None])
            R = self.rot @ rotvec(w * (self.pred * p.imu_age[:, None]))
            rpy = angles(R)
            feet, c, imu = self.body.forward(q, R)
            basic, delta, z, l, double, conflict = self.contacts.update(feet, phase, ramp, p.flip)
            first = self.prev is None
            if first:
                self.prev = (c, imu)
                self.c0 = c.copy()
                self.z0 = z.copy()
                dv = np.zeros_like(w)
            cprev, iprev = self.prev
            self.prev = (c, imu)
            di = imu - iprev
            zleg = 50 * (delta + di)
            vpred = self.gv + dv
            innov = np.linalg.norm(vpred[:, :2] - zleg[:, :2], axis=1)
            status = self.monitor.update(p, double, conflict, innov)
            P = self.var + .045 ** 2
            sig = .024 + np.minimum(.12, 5 * conflict) * double + .25 * p.missing
            gain = P / (P + sig[:, None] ** 2)
            self.var = (1 - gain) * P
            candidates = 50 * (self.contacts.candidates + di[:, None])
            resid = np.linalg.norm(candidates - vpred[:, None], axis=2)
            ll = self.contacts.h / .0013 + np.clip((resid[:, 1] - resid[:, 0]) / .085, -5., 5.)
            mix = 1 / (1 + np.exp(-np.clip(ll, -30, 30)))
            mix = np.where(p.flip, 1 - mix, mix)
            # ---- contact_filter: median of the last `window` support decisions ----
            if first:
                self.mix_hist[:] = mix[:, None]
            recent = np.column_stack((self.mix_hist, mix))
            self.mix_hist = recent[:, 1:].copy()
            mix = np.median(recent, axis=1)
            # ----------------------------------------------------------------------
            llv = mix[:, None] * candidates[:, 0] + (1 - mix[:, None]) * candidates[:, 1]
            fused = .18 * vpred + .82 * llv
            self.gv = vpred.copy()
            self.gv[:, :2] += gain * (zleg[:, :2] - vpred[:, :2])
            self.gv[:, 2] = zleg[:, 2]
            jump = np.where(self.C[:, None], basic, delta)
            jump = np.where(self.K[:, None], .02 * self.gv - di, jump)
            self.gv = np.where(self.imu_leg[:, None], fused, self.gv)
            jump = np.where(self.imu_leg[:, None], .02 * fused - di, jump)
            l = np.where(self.imu_leg, mix, l)
            jump = np.where(p.missing[:, None], .02 * vpred - di, jump)
            self.p += jump
            self.p[:, 2] = self.z0 - z
            self.v = .55 * self.v + .45 * jump * 50
            com = self.p + c - self.c0
            return dict(pos=q[:, :13], vel=p.dq, gyro=w, gravity=-R[:, 2], att=rpy, yaw=rpy[:, 2] - self.ref,
                        x=com[:, 0], com=com, pelvis=self.p.copy(), velocity=self.v.copy(), imu_dead=self.dead.copy(),
                        left=l, double=double, conflict=conflict, innovation=innov, status=status)

    return FilteredEstimator
