#!/usr/bin/env python3
"""Static joint torques of HOU-01 standing on one foot, with and without a sideways acceleration of the body.

The left foot is the base. The pelvis stays level; the stance hip and ankle roll by the same angle, so the whole-body
CoM sits over the centre of the left foot (solved by bisection). The right leg is lifted (hip -30 deg, knee 60 deg).
Each joint's torque is the moment of the gravity load it carries about its axis: for a stance-leg joint, every body
on the far side of it from the foot; for any other joint, its own subtree. A lateral acceleration a is added as a
tilted effective gravity (0, +-a, -g), which gives the quasi-static load of a weight shift or a sideways push.
This is statics, not dynamics: it ignores the angular acceleration of the links and any impact.

    python3 sim/mujoco/statics_hou01.py --rev b
    python3 sim/mujoco/statics_hou01.py --rev b --accel 0 1.4 3.0
"""
import argparse
import math
import sys
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_hou01 as check  # noqa: E402

G = 9.81
SWING = {"r_hip_pitch_joint": -math.radians(30), "r_knee_joint": math.radians(60),
         "r_ankle_pitch_joint": -math.radians(30)}


def subtree(m, body):
    ids, out = {body}, set()
    for b in range(m.nbody):
        p = b
        while p > 0 and p not in ids:
            p = m.body_parentid[p]
        if p in ids:
            out.add(b)
    return out


def pose_single_support(m, d, roll):
    mujoco.mj_resetData(m, d)
    q = {**check.pose(m, 10), **SWING, "l_hip_roll_joint": roll, "l_ankle_roll_joint": -roll}
    for name, v in q.items():
        d.qpos[m.joint(name).qposadr[0]] = v
    mujoco.mj_forward(m, d)
    com = d.subtree_com[m.body("pelvis").id]
    foot = d.geom_xpos[m.geom("l_foot").id]
    return com[1] - foot[1], com[0] - foot[0]


def balance(m, d):
    lo, hi = math.radians(-20), math.radians(20)
    f_lo = pose_single_support(m, d, lo)[0]
    for _ in range(50):
        mid = (lo + hi) / 2
        f_mid = pose_single_support(m, d, mid)[0]
        if (f_mid > 0) == (f_lo > 0):
            lo, f_lo = mid, f_mid
        else:
            hi = mid
    return mid, pose_single_support(m, d, mid)


def torques(m, d, gvec):
    stance = set()
    b = m.body("l_foot_link").id
    while b > 0:
        stance.add(b)
        b = m.body_parentid[b]
    out = {}
    for i in range(m.nu):
        jid = m.actuator_trnid[i, 0]
        child = m.jnt_bodyid[jid]
        p, axis = d.xanchor[jid], d.xaxis[jid]
        if child in stance and m.joint(jid).name.startswith("l_"):
            load = set(range(1, m.nbody)) - subtree(m, child)   # the foot carries everything on the other side
            sign = -1.0
        else:
            load, sign = subtree(m, child), 1.0
        tau = sum(np.cross(d.xipos[k] - p, m.body_mass[k] * gvec) @ axis for k in load)
        out[m.actuator(i).name] = sign * tau
    return out


def run(sp, accels=(0.0, 1.4, 3.0), verbose=True):
    m = check.load(sp)
    d = mujoco.MjData(m)
    roll, (dy, dx) = balance(m, d)
    rated, peak = check.rated_torque(sp), {}
    for i in range(m.nu):
        peak[m.actuator(i).name] = abs(m.actuator_forcerange[i, 1])
    rows = {}
    for a in accels:
        worst = {}
        for s in (1, -1):
            for n, t in torques(m, d, np.array([0.0, s * a, -G])).items():
                worst[n] = max(worst.get(n, 0.0), abs(t))
        rows[a] = worst
    if verbose:
        print(f"{sp.OUT.stem}: left-foot stance, hip and ankle roll {math.degrees(roll):.1f} deg, "
              f"CoM {1000 * dx:+.0f} mm ahead of the foot centre")
        joints = ["l_hip_roll_joint", "l_hip_pitch_joint", "l_knee_joint", "l_ankle_pitch_joint",
                  "l_ankle_roll_joint", "l_hip_yaw_joint", "waist_yaw_joint"]
        print(f"  {'joint':22s}" + "".join(f"   a={a:3.1f}: Nm /rated /peak" for a in accels))
        for n in joints:
            cells = [f"   {rows[a][n]:9.1f} {rows[a][n] / rated[n]:6.2f} {rows[a][n] / peak[n]:5.2f}" for a in accels]
            print(f"  {n:22s}" + "".join(cells))
    return roll, rows


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rev", choices=sorted(check.SPECS), default="b")
    ap.add_argument("--accel", type=float, nargs="+", default=[0.0, 1.4, 3.0], help="lateral accelerations, m/s2")
    a = ap.parse_args()
    run(check.SPECS[a.rev], a.accel)
    return 0


if __name__ == "__main__":
    sys.exit(main())
