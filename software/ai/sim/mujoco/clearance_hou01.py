#!/usr/bin/env python3
"""Shell clearance of HOU-01 across a set of poses: the visual shell geoms are made collidable in a copy of the model,
each pose is set kinematically (no physics), and every shell-to-shell contact between bodies that are not parent and
child is reported with its penetration depth. Contacts already present when standing are the nested housings the
design means to overlap (actuator inside its shell): for those pairs a pose counts only the extra depth beyond
standing.

    python3 sim/mujoco/clearance_hou01.py --rev b
    python3 sim/mujoco/clearance_hou01.py --rev a --limit 2

Exit code 1 if a new contact in any pose is deeper than --limit mm.
"""
import argparse
import math
import sys
from pathlib import Path

import mujoco

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from check_hou01 import SPECS  # noqa: E402

D = math.radians
STAND = {"l_knee_joint": D(10), "r_knee_joint": D(10), "l_hip_pitch_joint": -D(5), "r_hip_pitch_joint": -D(5),
         "l_ankle_pitch_joint": -D(5), "r_ankle_pitch_joint": -D(5),
         "l_shoulder_roll_joint": D(10), "r_shoulder_roll_joint": -D(10)}


def legs(side, hip, knee, ankle=None, roll=0.0):
    ankle = -(hip + knee) if ankle is None else ankle
    sign = 1 if side == "l" else -1
    return {f"{side}_hip_pitch_joint": D(hip), f"{side}_knee_joint": D(knee), f"{side}_ankle_pitch_joint": D(ankle),
            f"{side}_hip_roll_joint": sign * D(roll)}


POSES = {
    "squat 90": {**STAND, **legs("l", -45, 90), **legs("r", -45, 90)},
    "deep squat 130": {**STAND, **legs("l", -75, 130, -50), **legs("r", -75, 130, -50)},
    "long step": {**STAND, **legs("l", -45, 30), **legs("r", 25, 15)},
    "knee raise": {**STAND, **legs("l", -90, 100), **legs("r", 0, 5, roll=8)},
    "cross step": {**STAND, **legs("l", -20, 20, roll=-10), **legs("r", 5, 10)},
    "toe off": {**STAND, **legs("l", 20, 30, 25), **legs("r", -30, 20)},
    "sit": {**STAND, **legs("l", -95, 95, 0), **legs("r", -95, 95, 0)},
    "arms at sides": {**STAND, "l_shoulder_roll_joint": D(6), "r_shoulder_roll_joint": -D(6)},
    "elbows 130": {**STAND, "l_elbow_joint": -D(130), "r_elbow_joint": -D(130)},
    "reach forward": {**STAND, "l_shoulder_pitch_joint": -D(90), "r_shoulder_pitch_joint": -D(90)},
    "arm swing": {**STAND, "l_shoulder_pitch_joint": D(40), "r_shoulder_pitch_joint": -D(40)},
    **{f"arms out {a}": {**STAND, "l_shoulder_roll_joint": D(a), "r_shoulder_roll_joint": -D(a)}
       for a in (90, 130, 150)},
    "arms up": {**STAND, "l_shoulder_roll_joint": D(165), "r_shoulder_roll_joint": -D(165)},
    "hug": {**STAND, "l_shoulder_pitch_joint": -D(70), "r_shoulder_pitch_joint": -D(70),
            "l_shoulder_yaw_joint": D(60), "r_shoulder_yaw_joint": -D(60),
            "l_elbow_joint": -D(90), "r_elbow_joint": -D(90)},
    "waist twist 45": {**STAND, "waist_yaw_joint": D(45)},
    "look down": {**STAND, "neck_pitch_joint": D(18)},
}


def model(sp):
    xml = sp.OUT.read_text().replace('<geom contype="0" conaffinity="0" group="1" mass="0"/>',
                                     '<geom contype="2" conaffinity="2" group="1" mass="0"/>')
    return mujoco.MjModel.from_xml_string(xml.replace("<compiler ", f'<compiler meshdir="{HERE}" '))


def contacts(m, d, pose):
    mujoco.mj_resetData(m, d)
    for name, q in pose.items():
        d.qpos[m.joint(name).qposadr[0]] = q
    mujoco.mj_forward(m, d)
    out = {}
    for c in d.contact[:d.ncon]:
        b1, b2 = sorted((m.body(m.geom_bodyid[c.geom1]).name, m.body(m.geom_bodyid[c.geom2]).name))
        if "world" in (b1, b2):
            continue
        out[(b1, b2)] = max(out.get((b1, b2), 0.0), -c.dist * 1000)
    return out


def run(sp, limit=2.0, verbose=True):
    m = model(sp)
    d = mujoco.MjData(m)
    nested = contacts(m, d, STAND)
    worst = {}
    for name, pose in POSES.items():
        new = {k: v - nested.get(k, 0.0) for k, v in contacts(m, d, pose).items()}
        new = {k: v for k, v in new.items() if v > 0.5}
        worst[name] = new
    if verbose:
        print(f"{sp.OUT.stem}: {len(nested)} nested pairs when standing (housings inside shells)")
        for name, new in worst.items():
            deep = sorted(new.items(), key=lambda kv: -kv[1])
            flag = "OK " if not deep or deep[0][1] <= limit else "HIT"
            text = ", ".join(f"{a}/{b} {v:.0f} mm" for (a, b), v in deep[:3]) or "clear"
            print(f"  {flag} {name:16s} {text}")
    return worst


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rev", choices=sorted(SPECS), default="b")
    ap.add_argument("--limit", type=float, default=2.0, help="allowed penetration, mm")
    a = ap.parse_args()
    worst = run(SPECS[a.rev], a.limit)
    return 1 if any(v > a.limit for new in worst.values() for v in new.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
