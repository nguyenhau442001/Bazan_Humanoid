"""HOU-01 (the 1.74 m simulation-only humanoid) in MuJoCo: the model is up to date with its spec, has the target
size and mass, and the assumed actuators hold it standing and in a squat. Skipped where MuJoCo is missing.

    python3 -m pytest software/ros2/src/humanoid_control/test/test_hou01_mujoco.py
"""
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE
while REPO.parent != REPO and not (REPO / ".git").exists() and not (REPO / "AGENTS.md").exists():
    REPO = REPO.parent
sys.path.insert(0, str(REPO / "software" / "ai" / "sim" / "mujoco"))
try:
    import check_hou01 as check
    import hou01_mjcf as spec
except ImportError:
    check = spec = None

needs_mujoco = pytest.mark.skipif(check is None, reason="MuJoCo not installed")


@needs_mujoco
def test_model_up_to_date():
    assert spec.OUT.read_text() == spec.mjcf()


@needs_mujoco
def test_size_mass_and_static_poses():
    r = check.run(squat_deg=60.0, seconds=2.0, verbose=False)
    assert abs(r["height"] - spec.H) < 0.005
    assert 44.0 < r["mass"] < 52.0
    for pose in r["poses"].values():
        assert pose["tilt"] < 10.0
        assert max(pose["peak"].values()) < 0.6        # holding a pose stays well inside the peak torque
    assert max(r["poses"]["stand"]["rated"].values()) < 0.5


@needs_mujoco
def test_revb_up_to_date_and_holds_squat():
    from hou01b_mjcf import OUT, mjcf
    assert OUT.read_text() == mjcf()
    r = check.run(squat_deg=90.0, seconds=2.0, verbose=False, sp=check.SPECS["b"])
    assert abs(r["height"] - 1.74) < 0.005
    assert max(r["poses"]["squat"]["rated"].values()) < 1.0      # the 2:1 knee holds a 90 deg squat within rating


@needs_mujoco
def test_revb_shell_clears_every_pose():
    import clearance_hou01 as clearance
    worst = clearance.run(check.SPECS["b"], verbose=False)
    assert all(v <= 2.0 for new in worst.values() for v in new.values())
