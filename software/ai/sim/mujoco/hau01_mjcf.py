#!/usr/bin/env python3
"""HAU-01, the human-size humanoid (1.74 m, about 48 kg), as a MuJoCo model. Simulation only: no CAD yet, so this
file is the single source of the dimensions, the mass budget and the assumed actuators, and hau01.xml is generated
from it.

Dimensions: segment heights of a 1.74 m adult (Drillis and Contini ratios), shoulders widened for the A3 look.
Shell: the A1 look (white rounded blocks stacked straight, navy joints as wide as the limbs, orange shoulder caps,
knee pads and ears, a helmet head with round cyan eyes and a smile) as visual-only geoms; mass and contact stay on
the simple geoms, hidden in group 3.
Actuators: never bought, taken from the RobStride datasheets (rated / peak torque, mass):
    RS04  40 / 120 Nm, 1.42 kg    hip roll, hip pitch, knee, waist yaw
    RS03  20 /  60 Nm, 0.88 kg    hip yaw, ankle roll, shoulder pitch and roll
    RS02   6 /  17 Nm, 0.41 kg    shoulder yaw, elbow, neck
The ankle pitch is two RS03 driving the foot through a parallel linkage, modelled as one joint with twice the torque.

    python3 sim/mujoco/hau01_mjcf.py           # writes hau01.xml
    python3 sim/mujoco/hau01_mjcf.py --check   # exit 1 if hau01.xml is out of date
"""
import math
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


MESHES = {}   # rounded-box meshes the shell uses, name -> vertex list


def rb(half, pos, mat, n=3.0):
    """A rounded box (superellipsoid |x/a|^n + |y/b|^n + |z/c|^n = 1) with half sizes `half` (m), as a mesh geom."""
    a, b, c = half
    name = f"rb_{round(a * 1000)}_{round(b * 1000)}_{round(c * 1000)}_{round(n * 10)}"
    if name not in MESHES:
        def p(t, e):
            return math.copysign(abs(t) ** e, t)
        pts = []
        for i in range(1, 12):
            v = -math.pi / 2 + math.pi * i / 12
            for k in range(24):
                u = 2 * math.pi * k / 24
                pts.append((a * p(math.cos(v), 2 / n) * p(math.cos(u), 2 / n),
                            b * p(math.cos(v), 2 / n) * p(math.sin(u), 2 / n), c * p(math.sin(v), 2 / n)))
        pts += [(0, 0, -c), (0, 0, c)]
        MESHES[name] = " ".join(f"{x:.4f} {y:.4f} {z:.4f}" for q in pts for x, y, z in [q])
    return f'<geom class="vis" type="mesh" mesh="{name}" pos="{pos}" material="{mat}"/>'


def shell(body, s):
    """The A1 shell: rounded blocks stacked straight, navy joints as wide as the limbs, a rounded helmet head with
    big round cyan eyes; visual geoms only (no mass, no contact), per link; s = +1 left, -1 right."""
    smile = [(0.163, -0.021, 0.019), (0.166, -0.007, 0.008), (0.166, 0.007, 0.008), (0.163, 0.021, 0.019)]
    ecg = [(0.127, y / 1000, 0.169 + z / 1000) for y, z in [(-45, 0), (-18, 0), (-8, 20), (8, -20), (18, 0), (45, 0)]]
    eyes = [0.053, -0.053]
    shapes = {
        "pelvis": [rb((0.11, 0.17, 0.1), "0 0 0.026", "white")],
        "torso_link": [rb((0.105, 0.165, 0.023), "0 0 0.029", "navy", n=4),
                       rb((0.12, 0.16, 0.176), "0 0 0.212", "white"),
                       g("box", "0.006 0.075 0.042", "0.12 0 0.169", "grey"),
                       g("box", "0.004 0.06 0.03", "0.125 0 0.169", "visor"),
                       *[g("capsule", "0.0025", None, "cyan", fromto=" ".join(map(str, a + b)))
                         for a, b in zip(ecg, ecg[1:])],
                       g("box", "0.004 0.035 0.023", "0.112 0.11 0.261", "red"),
                       g("sphere", "0.01", "0.117 0.11 0.261", "yellow")],
        "neck_link": [g("cylinder", "0.05 0.035", "0 0 -0.075", "navy")],
        "head_link": [rb((0.15, 0.165, 0.15), "0 0 0.07", "white"),
                      rb((0.02, 0.132, 0.093), "0.142 0 0.067", "visor", n=4),
                      *[g("ellipsoid", "0.01 0.024 0.029", f"0.163 {y} 0.082", "cyan") for y in eyes],
                      *[g("ellipsoid", "0.006 0.011 0.013", f"0.17 {y} 0.078", "visor") for y in eyes],
                      *[g("sphere", "0.004", f"0.174 {y - 0.007:.3f} 0.09", "white") for y in eyes],
                      *[g("capsule", "0.0045", None, "cyan", fromto=" ".join(map(str, a + b)))
                        for a, b in zip(smile, smile[1:])],
                      g("ellipsoid", "0.03 0.016 0.033", "0 0.173 0.07", "orange"),
                      g("ellipsoid", "0.03 0.016 0.033", "0 -0.173 0.07", "orange"),
                      g("box", "0.05 0.04 0.007", "0 0 0.215", "navy")],
        "hip_roll_link": [rb((0.075, 0.088, 0.045), "0 0 -0.02", "navy", n=4)],
        "thigh_link": [rb((0.08, 0.085, 0.165), "0 0 -0.215", "white")],
        "shank_link": [rb((0.07, 0.08, 0.04), "0 0 0", "navy", n=4),
                       rb((0.012, 0.03, 0.022), "0.072 0 0", "orange", n=4),
                       rb((0.072, 0.075, 0.17), "0 0 -0.215", "white")],
        "foot_link": [rb((0.135, 0.08, 0.045), "0.035 0 -0.016", "white"),
                      g("box", "0.14 0.082 0.013", "0.03 0 -0.062", "navy")],
        "shoulder_pitch_link": [g("sphere", "0.07", "0 0 0", "navy"),
                                g("ellipsoid", "0.045 0.022 0.046", f"0 {0.066 * s:.3f} 0", "orange")],
        "upper_arm_link": [rb((0.055, 0.055, 0.121), "0 0 -0.161", "white")],
        "forearm_link": [rb((0.052, 0.052, 0.035), "0 0 0", "navy", n=4),
                         rb((0.05, 0.05, 0.085), "0 0 -0.119", "white"),
                         g("ellipsoid", "0.045 0.055 0.066", "0 0 -0.254", "white")],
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
    """Collision/mass geoms go to group 3 (hidden); each body gets its A1 shell after its joint."""
    xml = re.sub(r'(<geom [^>]*?mass="[^"]+"[^>]*?)\s+rgba="[0-9. ]+"/>', r'\1 class="col"/>', xml)

    def add(m):
        name = m.group(1)
        side = -1 if name.startswith("r_") else 1
        base = name[2:] if name[:2] in ("l_", "r_") else name
        return m.group(0) + shell(base, side)
    xml = re.sub(r'<body name="(\w+)"[^>]*>(?:<joint [^>]*/>|<freejoint [^>]*/>)?', add, xml)
    meshes = "".join(f'\n    <mesh name="{k}" vertex="{v}"/>' for k, v in sorted(MESHES.items()))
    return xml.replace("\n  </asset>", meshes + "\n  </asset>", 1)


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
