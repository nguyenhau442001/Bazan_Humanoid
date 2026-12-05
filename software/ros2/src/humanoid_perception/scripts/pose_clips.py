"""Synthetic MediaPipe Pose clips (numpy only): a person whose arms and head follow the robot's own joint
conventions (pose_retarget.py), seen by a camera, with MediaPipe-like jitter. They drive the retarget tests and
check_imitation.py, so the imitation pipeline is exercised without a webcam.

arms: {"l"/"r": (shoulder pitch, shoulder roll, elbow)} on the person's own sides, head: (yaw, pitch), radians.
"""
import math

import numpy as np

import pose_retarget as pr

DOWN = np.array([0.0, 0.0, -1.0])


def Rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def Ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def Rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def person(arms=None, head=(0.0, 0.0), cam=np.eye(3), offset=np.zeros(3)):
    """33 landmarks (m) of the person in the given pose, as a camera at rotation cam sees them."""
    arms = arms or {}
    lm = np.zeros((pr.N_LANDMARKS, 3))
    lm[pr.L_HIP], lm[pr.R_HIP] = (0, 0.10, 0), (0, -0.10, 0)
    for side, (sh, el, wr), y in (("l", (pr.L_SHOULDER, pr.L_ELBOW, pr.L_WRIST), 0.18),
                                  ("r", (pr.R_SHOULDER, pr.R_ELBOW, pr.R_WRIST), -0.18)):
        p, r, e = arms.get(side, (0.0, 0.0, 0.0))
        lm[sh] = (0, y, 0.50)
        lm[el] = lm[sh] + 0.28 * (Ry(p) @ Rx(r) @ DOWN)
        lm[wr] = lm[el] + 0.25 * (Ry(p) @ Rx(r) @ Ry(e) @ DOWN)
    yaw, pitch = head
    lm[pr.L_EAR], lm[pr.R_EAR] = (0, 0.07, 0.70), (0, -0.07, 0.70)
    lm[pr.NOSE] = np.array([0, 0, 0.70]) + 0.10 * (Rz(yaw) @ Ry(pitch) @ np.array([1.0, 0, 0]))
    return (cam @ lm.T).T + offset


def _smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def _keys(t, keys):
    """Piecewise smooth blend of keyframes [(time, value)], value a float."""
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t <= t1:
            return v0 + (v1 - v0) * _smooth((t - t0) / (t1 - t0))
    return keys[-1][1]


def _wave(t):
    up = _keys(t, [(0, 0), (0.8, 1), (4.2, 1), (5, 0)])
    return {"r": (0.0, -1.3 * up, -0.85 + 0.55 * math.sin(2 * math.pi * 1.5 * t) * up)}, (0.0, 0.0)


# Each clip: duration (s) and a pose function of t -> (arms, head). Person sides; mirror mode swaps them.
CLIPS = {
    "wave": (5.0, _wave),
    "arms_up": (5.0, lambda t: ({s: (_keys(t, [(0, 0), (2, -2.8), (3, -2.8), (5, 0)]), 0.0, 0.0) for s in "lr"},
                                (0.0, _keys(t, [(0, 0), (2, -0.3), (3, -0.3), (5, 0)])))),
    "t_pose": (4.0, lambda t: ({"l": (0.0, _keys(t, [(0, 0), (1.5, 1.4), (2.5, 1.4), (4, 0)]), 0.0),
                                "r": (0.0, -_keys(t, [(0, 0), (1.5, 1.4), (2.5, 1.4), (4, 0)]), 0.0)}, (0.0, 0.0))),
    "reach": (6.0, lambda t: ({s: (_keys(t, [(0, 0), (1.5, -1.5), (4.5, -1.5), (6, 0)]), 0.0,
                                   _keys(t, [(0, 0), (1.5, -0.2), (4.5, -0.2), (6, 0)])) for s in "lr"},
                              (0.6 * math.sin(2 * math.pi * t / 3.0) * _keys(t, [(0, 0), (1.5, 1), (4.5, 1), (6, 0)]),
                               0.25))),
    "fast": (4.0, lambda t: ({"l": (-1.5 + 1.2 * math.sin(2 * math.pi * 2.0 * t), 0.4, -1.0),
                              "r": (-1.5 + 1.2 * math.sin(2 * math.pi * 2.0 * t + math.pi), -0.4, -1.0)},
                             (0.8 * math.sin(2 * math.pi * 1.0 * t), 0.0))),
}


def frames(name, fps=30.0, jitter=0.008, seed=0, cam=None):
    """[(t, landmarks, visibility)] of a clip, or of every clip in a row for name 'all'. jitter: landmark noise
    std (m), like MediaPipe's world landmarks from a laptop webcam."""
    rng = np.random.default_rng(seed)
    cam = Rz(math.pi) @ Rx(-0.2) if cam is None else cam      # facing the camera, slightly from above
    names = list(CLIPS) if name == "all" else [name]
    out, t0 = [], 0.0
    for n in names:
        dur, fn = CLIPS[n]
        for k in range(int(dur * fps)):
            t = k / fps
            lm = person(*fn(t), cam=cam) + rng.normal(0.0, jitter, (pr.N_LANDMARKS, 3))
            out.append((t0 + t, lm, np.full(pr.N_LANDMARKS, 0.99)))
        t0 += dur
    return out
