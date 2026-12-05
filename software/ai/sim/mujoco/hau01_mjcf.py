#!/usr/bin/env python3
"""HAU-01, the human-size humanoid (1.74 m, about 48 kg), as a MuJoCo model. Simulation only: no CAD yet, so this
file is the single source of the dimensions, the mass budget and the assumed actuators, and hau01.xml is generated
from it.

Dimensions: segment heights of a 1.74 m adult (Drillis and Contini ratios), shoulders widened for the A3 look.
Shell: the A3 look (white, navy, orange accents, LED visor) as visual-only geoms; mass and contact stay on the
simple geoms, hidden in group 3.
Actuators: never bought, taken from the RobStride datasheets (rated / peak torque, mass):
    RS04  40 / 120 Nm, 1.42 kg    hip roll, hip pitch, knee, waist yaw
    RS03  20 /  60 Nm, 0.88 kg    hip yaw, ankle roll, shoulder pitch and roll
    RS02   6 /  17 Nm, 0.41 kg    shoulder yaw, elbow, neck
The ankle pitch is two RS03 driving the foot through a parallel linkage, modelled as one joint with twice the torque.

    python3 sim/mujoco/hau01_mjcf.py           # writes hau01.xml
    python3 sim/mujoco/hau01_mjcf.py --check   # exit 1 if hau01.xml is out of date
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "hau01.xml"

H = 1.74
HIP_Z, KNEE_Z, ANKLE_Z = 0.922, 0.496, 0.075        # joint heights above the sole, standing straight
HIP_Y, SHOULDER_Y = 0.100, 0.205
WAIST_Z, SHOULDER_Z, NECK_Z = 0.100, 0.400, 0.498   # above the pelvis origin / the waist joint
UPPER_ARM, FOREARM = 0.310, 0.250

ACT = {  # rated Nm, peak Nm, then the stiff position-hold gains kp, kv of check_hau01.py
    "RS04": (40.0, 120.0, 800.0, 20.0),
    "RS03": (20.0, 60.0, 400.0, 10.0),
    "2xRS03": (40.0, 120.0, 800.0, 20.0),
    "RS02": (6.0, 17.0, 40.0, 1.0),
}

# joint: (axis, lower deg, upper deg, actuator), left side; the right side mirrors roll and yaw
LEG = [("hip_yaw", "0 0 1", -45, 45, "RS03"), ("hip_roll", "1 0 0", -30, 45, "RS04"),
       ("hip_pitch", "0 1 0", -120, 40, "RS04"), ("knee", "0 1 0", 0, 150, "RS04"),
       ("ankle_pitch", "0 1 0", -50, 30, "2xRS03"), ("ankle_roll", "1 0 0", -20, 20, "RS03")]
ARM = [("shoulder_pitch", "0 1 0", -180, 60, "RS03"), ("shoulder_roll", "1 0 0", -10, 180, "RS03"),
       ("shoulder_yaw", "0 0 1", -90, 90, "RS02"), ("elbow", "0 1 0", -145, 0, "RS02")]
BODY = [("waist_yaw", "0 0 1", -90, 90, "RS04"), ("neck_yaw", "0 0 1", -80, 80, "RS02"),
        ("neck_pitch", "0 1 0", -30, 40, "RS02")]

# kg per link, actuators included (see the docstring for which actuator sits where)
MASS = {"pelvis": 5.2, "hip_yaw": 2.0, "hip_roll": 2.0, "thigh": 3.6, "shank": 2.6, "ankle": 0.2, "foot": 1.0,
        "torso": 10.5, "shoulder_pitch": 1.1, "shoulder_roll": 0.6, "upper_arm": 1.0, "forearm": 0.8,
        "neck": 0.3, "head": 1.7}

WHITE, NAVY = "0.93 0.95 0.96 1", "0.18 0.29 0.48 1"


def g(kind, size, pos, mat, **kw):
    extra = "".join(f' {k}="{v}"' for k, v in kw.items())
    at = f' pos="{pos}"' if pos else ""
    return f'<geom class="vis" type="{kind}" size="{size}"{at} material="{mat}"{extra}/>'


def shell(body, s):
    """The A3 shell: visual geoms only (no mass, no contact), per link; s = +1 left, -1 right."""
    o = f"{0.02 * s:.3f}"
    shapes = {
        "pelvis": [g("ellipsoid", "0.11 0.165 0.08", "0 0 0.03", "white"),
                   g("box", "0.005 0.03 0.025", "0.112 0 0.02", "orange")],
        "torso_link": [g("ellipsoid", "0.10 0.14 0.04", "0 0 0.01", "navy"),
                       g("box", "0.08 0.12 0.09", "0 0 0.11", "navy"),
                       *[g("box", "0.012 0.048 0.022", f"0.085 {y} {z}", "white")
                         for z in (0.055, 0.11, 0.165) for y in (-0.055, 0.055)],
                       g("ellipsoid", "0.12 0.17 0.10", "0 0 0.22", "white"),
                       g("ellipsoid", "0.13 0.235 0.13", "0 0 0.335", "white"),
                       g("ellipsoid", "0.03 0.1 0.05", "0.1 0.09 0.35", "pearl", euler="0 0 -14"),
                       g("ellipsoid", "0.03 0.1 0.05", "0.1 -0.09 0.35", "pearl", euler="0 0 14"),
                       g("box", "0.006 0.05 0.03", "0.128 0 0.245", "grey"),
                       g("box", "0.004 0.042 0.022", "0.133 0 0.245", "visor"),
                       g("box", "0.002 0.032 0.003", "0.137 0 0.245", "cyan"),
                       g("box", "0.004 0.028 0.018", "0.118 0.15 0.37", "red", euler="0 -20 0"),
                       g("sphere", "0.007", "0.123 0.15 0.37", "yellow")],
        "neck_link": [g("cylinder", "0.055 0.04", "0 0 -0.01", "navy")],
        "head_link": [g("ellipsoid", "0.125 0.125 0.115", "0 0 0.11", "white"),
                      g("ellipsoid", "0.07 0.108 0.065", "0.065 0 0.105", "visor"),
                      g("capsule", "0.011", None, "cyan", fromto="0.128 0.028 0.115 0.124 0.072 0.12"),
                      g("capsule", "0.011", None, "cyan", fromto="0.128 -0.028 0.115 0.124 -0.072 0.12"),
                      g("box", "0.025 0.05 0.014", "0.09 0 0.04", "navy"),
                      g("cylinder", "0.035 0.018", "0 0.12 0.1", "navy", euler="90 0 0"),
                      g("cylinder", "0.035 0.018", "0 -0.12 0.1", "navy", euler="90 0 0"),
                      g("box", "0.006 0.004 0.018", "0 0.139 0.1", "cyan"),
                      g("box", "0.006 0.004 0.018", "0 -0.139 0.1", "cyan")],
        "hip_roll_link": [g("ellipsoid", "0.075 0.065 0.06", "0 0 -0.02", "navy")],
        "thigh_link": [g("ellipsoid", "0.088 0.085 0.21", "0 0 -0.2", "white"),
                       g("ellipsoid", "0.07 0.068 0.08", "0 0 -0.34", "white")],
        "shank_link": [g("box", "0.05 0.058 0.05", "0 0 0", "navy"),
                       g("box", "0.016 0.042 0.034", "0.055 0 0.004", "orange"),
                       g("ellipsoid", "0.072 0.07 0.19", "0 0 -0.2", "white"),
                       g("cylinder", "0.045 0.02", "0 0 -0.36", "navy")],
        "foot_link": [g("ellipsoid", "0.14 0.068 0.048", "0.035 0 -0.03", "white"),
                      g("box", "0.135 0.06 0.012", "0.03 0 -0.063", "navy")],
        "shoulder_pitch_link": [g("ellipsoid", "0.1 0.1 0.085", f"0 {o} 0.0", "orange"),
                                g("ellipsoid", "0.096 0.096 0.08", f"0 {0.03 * s:.3f} 0.018", "white")],
        "upper_arm_link": [g("ellipsoid", "0.058 0.058 0.13", "0 0 -0.17", "white")],
        "forearm_link": [g("sphere", "0.048", "0 0 0", "navy"),
                         g("ellipsoid", "0.055 0.055 0.11", "0 0 -0.12", "white"),
                         g("cylinder", "0.04 0.018", "0 0 -0.245", "navy"),
                         g("ellipsoid", "0.045 0.05 0.075", "0 0 -0.32", "white")],
    }
    return "".join(shapes.get(body, []))


MATERIALS = """
    <material name="white" rgba="0.93 0.95 0.96 1" specular="0.4" shininess="0.6"/>
    <material name="pearl" rgba="0.86 0.89 0.92 1" specular="0.4" shininess="0.6"/>
    <material name="navy" rgba="0.18 0.29 0.48 1" specular="0.3" shininess="0.4"/>
    <material name="orange" rgba="0.94 0.48 0.24 1" specular="0.3" shininess="0.4"/>
    <material name="grey" rgba="0.79 0.82 0.86 1"/>
    <material name="visor" rgba="0.04 0.07 0.15 1" specular="0.9" shininess="0.95" reflectance="0.2"/>
    <material name="cyan" rgba="0.5 0.85 1 1" emission="1"/>
    <material name="red" rgba="0.85 0.15 0.11 1"/>
    <material name="yellow" rgba="1 0.87 0 1" emission="0.5"/>
    <texture name="grid" type="2d" builtin="checker" rgb1="0.78 0.8 0.83" rgb2="0.72 0.74 0.77" width="512"
             height="512"/>
    <material name="floor" texture="grid" texrepeat="8 8" reflectance="0.1"/>"""


def dress(xml):
    """Collision/mass geoms go to group 3 (hidden); each body gets its A3 shell after its joint."""
    xml = re.sub(r'(<geom [^>]*?mass="[^"]+"[^>]*?)\s+rgba="[0-9. ]+"/>', r'\1 class="col"/>', xml)

    def add(m):
        name = m.group(1)
        side = -1 if name.startswith("r_") else 1
        base = name[2:] if name[:2] in ("l_", "r_") else name
        return m.group(0) + shell(base, side)
    return re.sub(r'<body name="(\w+)"[^>]*>(?:<joint [^>]*/>|<freejoint [^>]*/>)?', add, xml)


def joint(name, axis, lo, hi, side):
    s = -1 if side == "r" and axis in ("1 0 0", "0 0 1") else 1
    lo, hi = (lo, hi) if s > 0 else (-hi, -lo)
    return f'<joint name="{name}" axis="{axis}" range="{lo} {hi}"/>'


def leg(side, y):
    j = {n: joint(f"{side}_{n}_joint", a, lo, hi, side) for n, a, lo, hi, _ in LEG}
    m = MASS
    thigh, shank = HIP_Z - KNEE_Z, KNEE_Z - ANKLE_Z
    return f"""
    <body name="{side}_hip_yaw_link" pos="0 {y} 0">{j['hip_yaw']}
      <geom type="cylinder" size="0.055 0.03" pos="0 0 0.02" mass="{m['hip_yaw']}" rgba="{NAVY}"/>
      <body name="{side}_hip_roll_link">{j['hip_roll']}
        <geom type="cylinder" size="0.06 0.03" euler="0 90 0" mass="{m['hip_roll']}" rgba="{NAVY}"/>
        <body name="{side}_thigh_link">{j['hip_pitch']}
          <geom type="capsule" fromto="0 0 -0.03 0 0 -{thigh - 0.05:.3f}" size="0.075" mass="{m['thigh']}"
                rgba="{WHITE}"/>
          <body name="{side}_shank_link" pos="0 0 -{thigh:.3f}">{j['knee']}
            <geom type="capsule" fromto="0 0 -0.03 0 0 -{shank - 0.06:.3f}" size="0.06" mass="{m['shank']}"
                  rgba="{WHITE}"/>
            <body name="{side}_ankle_link" pos="0 0 -{shank:.3f}">{j['ankle_pitch']}
              <geom type="sphere" size="0.03" mass="{m['ankle']}" rgba="{NAVY}"/>
              <body name="{side}_foot_link">{j['ankle_roll']}
                <geom name="{side}_foot" type="box" size="0.13 0.05 0.02" pos="0.03 0 -{ANKLE_Z - 0.02:.3f}"
                      mass="{m['foot']}" friction="1.0 0.02 0.01" rgba="{NAVY}"/>
                <site name="{side}_sole" pos="0.03 0 -{ANKLE_Z:.3f}"/>
              </body>
            </body>
          </body>
        </body>
      </body>
    </body>"""


def arm(side, y):
    j = {n: joint(f"{side}_{n}_joint", a, lo, hi, side) for n, a, lo, hi, _ in ARM}
    m = MASS
    return f"""
      <body name="{side}_shoulder_pitch_link" pos="0 {y} {SHOULDER_Z}">{j['shoulder_pitch']}
        <geom type="sphere" size="0.07" mass="{m['shoulder_pitch']}" rgba="{WHITE}"/>
        <body name="{side}_shoulder_roll_link">{j['shoulder_roll']}
          <geom type="cylinder" size="0.045 0.03" pos="0 0 -0.06" mass="{m['shoulder_roll']}" rgba="{NAVY}"/>
          <body name="{side}_upper_arm_link">{j['shoulder_yaw']}
            <geom type="capsule" fromto="0 0 -0.08 0 0 -{UPPER_ARM - 0.04:.3f}" size="0.05" mass="{m['upper_arm']}"
                  rgba="{WHITE}"/>
            <body name="{side}_forearm_link" pos="0 0 -{UPPER_ARM}">{j['elbow']}
              <geom type="capsule" fromto="0 0 -0.03 0 0 -{FOREARM + 0.12:.3f}" size="0.045"
                    mass="{m['forearm']}" rgba="{WHITE}"/>
            </body>
          </body>
        </body>
      </body>"""


def actuators():
    out = []
    names = [(f"{s}_{n}_joint", a) for s in "lr" for n, *_, a in LEG]
    names += [(f"{s}_{n}_joint", a) for s in "lr" for n, *_, a in ARM]
    names += [(f"{n}_joint", a) for n, *_, a in BODY]
    for name, a in names:
        _, peak, kp, kv = ACT[a]
        out.append(f'    <position name="{name}" joint="{name}" kp="{kp}" kv="{kv}" forcerange="-{peak} {peak}"/>')
    return "\n".join(out)


def mjcf():
    j = {n: joint(f"{n}_joint", a, lo, hi, "l") for n, a, lo, hi, _ in BODY}
    return dress(f"""<!-- generated by hau01_mjcf.py: do not edit by hand -->
<mujoco model="hau01">
  <compiler angle="degree" inertiafromgeom="true"/>
  <option timestep="0.002" integrator="implicitfast"/>
  <default>
    <geom contype="1" conaffinity="0" condim="3"/>
    <joint damping="0.5" armature="0.02"/>
    <default class="col"><geom group="3" rgba="0.6 0.6 0.6 0.4"/></default>
    <default class="vis"><geom contype="0" conaffinity="0" group="1" mass="0"/></default>
  </default>
  <asset>{MATERIALS}
  </asset>
  <visual><global offwidth="1920" offheight="1080"/><quality shadowsize="4096"/></visual>
  <worldbody>
    <light pos="1.5 -1.5 4" dir="-0.35 0.35 -1" diffuse="0.8 0.8 0.8" castshadow="true"/>
    <light pos="-2 2 3" dir="0.5 -0.5 -0.6" diffuse="0.35 0.35 0.4" castshadow="false"/>
    <geom name="floor" type="plane" size="10 10 0.1" contype="0" conaffinity="1" material="floor"/>
    <body name="pelvis" pos="0 0 {HIP_Z}">
      <freejoint name="root"/>
      <site name="imu" pos="0 0 0.05"/>
      <geom type="box" size="0.09 0.15 0.07" pos="0 0 0.04" mass="{MASS['pelvis']}" rgba="{WHITE}"/>
{leg('l', HIP_Y)}
{leg('r', -HIP_Y)}
    <body name="torso_link" pos="0 0 {WAIST_Z}">{j['waist_yaw']}
      <geom type="box" size="0.11 0.17 0.21" pos="0 0 0.23" mass="{MASS['torso']}" rgba="{WHITE}"/>
{arm('l', SHOULDER_Y)}
{arm('r', -SHOULDER_Y)}
      <body name="neck_link" pos="0 0 {NECK_Z}">{j['neck_yaw']}
        <geom type="cylinder" size="0.04 0.03" pos="0 0 -0.02" mass="{MASS['neck']}" rgba="{NAVY}"/>
        <body name="head_link">{j['neck_pitch']}
          <geom type="box" size="0.11 0.10 0.11" pos="0 0 0.11" mass="{MASS['head']}" rgba="{WHITE}"/>
          <site name="head_top" pos="0 0 0.22"/>
        </body>
      </body>
    </body>
    </body>
  </worldbody>
  <actuator>
{actuators()}
  </actuator>
</mujoco>
""")


def main():
    text = mjcf()
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT.name} is out of date: run hau01_mjcf.py")
            return 1
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
