"""Where the joints of an xArm 6 go so its fingertips point straight down at (x, y, z).

Pure functions. Lengths are millimetres and angles degrees, in the arm's base
frame, as in Viam. With the tool straight down joint 4 stays at zero, the rest of
the arm is a two-link arm in a vertical plane, and the answer is exact: no planner,
no search, the same move every time.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from simon.errors import OutOfReachError

SHOULDER_Z = 267.0
UPPER_ARM = (53.5, 284.5)  # shoulder to elbow, (forward, up), with every joint at zero
FOREARM = (77.5, -342.5)  # elbow to wrist
HAND = (76.0, -97.0)  # wrist to flange; constant, because the tool stays vertical
TIP = 160.6  # flange to fingertips (the gripper frame's z in the machine config)

JOINT_LIMITS = ((-359, 359), (-117, 116), (-225, 10), (-359, 359), (-97, 179), (-359, 359))

_UPPER_LEN, _UPPER_LEAN = math.hypot(*UPPER_ARM), math.atan2(*UPPER_ARM)
_FORE_LEN, _FORE_LEAN = math.hypot(*FOREARM), math.atan2(*FOREARM)


@dataclass(frozen=True)
class Tip:
    """Where the fingertips are. At yaw 0 the jaws open along the base frame's y axis."""

    x: float
    y: float
    z: float
    yaw: float = 0.0

    def at(self, **changes: float) -> Tip:
        return replace(self, **changes)


def joints_for(tip: Tip) -> list[float]:
    """The joint angles that put the fingertips at `tip`, tool straight down."""
    waist = math.atan2(tip.y, tip.x)
    out = math.hypot(tip.x, tip.y) - HAND[0]
    up = tip.z + TIP - HAND[1] - SHOULDER_Z
    reach = math.hypot(out, up)
    bend_cos = (reach**2 - _UPPER_LEN**2 - _FORE_LEN**2) / (2 * _UPPER_LEN * _FORE_LEN)
    if not -1.0 <= bend_cos <= 1.0:
        raise OutOfReachError(f"({tip.x:.0f}, {tip.y:.0f}, {tip.z:.0f}) mm is out of the arm's reach")
    bend = math.acos(bend_cos)
    lean = math.atan2(out, up) - math.atan2(_FORE_LEN * math.sin(bend), _UPPER_LEN + _FORE_LEN * bend_cos)
    shoulder = lean - _UPPER_LEAN
    elbow = bend - (_FORE_LEAN - _UPPER_LEAN)
    joints = [math.degrees(a) for a in (waist, shoulder, elbow, 0.0, -(shoulder + elbow), waist)]
    joints[5] = wrap(joints[5] - tip.yaw)
    for joint, (low, high) in zip(joints, JOINT_LIMITS):
        if not low <= joint <= high:
            raise OutOfReachError(f"({tip.x:.0f}, {tip.y:.0f}, {tip.z:.0f}) mm needs a joint past its limit")
    return joints


def tip_at(joints: list[float]) -> Tip:
    """Where the fingertips are for joints that `joints_for` could have given (tool about straight down)."""
    waist, shoulder, elbow, _, wrist, roll = (math.radians(j) for j in joints)
    pitch = shoulder + elbow + wrist
    out = (
        _UPPER_LEN * math.sin(_UPPER_LEAN + shoulder)
        + _FORE_LEN * math.sin(_FORE_LEAN + shoulder + elbow)
        + HAND[0] * math.cos(pitch) + (HAND[1] - TIP) * math.sin(pitch)
    )
    up = (
        _UPPER_LEN * math.cos(_UPPER_LEAN + shoulder)
        + _FORE_LEN * math.cos(_FORE_LEAN + shoulder + elbow)
        - HAND[0] * math.sin(pitch) + (HAND[1] - TIP) * math.cos(pitch)
    )
    return Tip(out * math.cos(waist), out * math.sin(waist), SHOULDER_Z + up, wrap(math.degrees(waist - roll)))


def points_down(joints: list[float], slack: float = 4.0) -> bool:
    """Is the tool about straight down, so that `tip_at` tells the truth?"""
    return abs(wrap(joints[1] + joints[2] + joints[4])) < slack and abs(wrap(joints[3])) < slack


def wrap(angle: float, period: float = 360.0) -> float:
    """An angle in (-period/2, period/2]."""
    return period / 2 - (period / 2 - angle) % period


def square_yaw(block_yaw: float, near: float = 0.0) -> float:
    """The jaw yaw closest to `near` that closes squarely on a cube turned by `block_yaw`."""
    return near + wrap(block_yaw - near, 90.0)


def ease(t: float) -> float:
    """0 to 1 and back to rest at both ends, for t in [0, 1]; clamped outside it."""
    t = min(1.0, max(0.0, t))
    return t**3 * (10 + t * (6 * t - 15))


EASE_PEAK = 1.875  # how much faster than its average an eased move gets

# A timed path: when (seconds from the start) the joints should be where (degrees).
Path = list[tuple[float, list[float]]]


def arch(start: Tip, stop: Tip, height: float, speed: float, from_joints: list[float], joint_speed: float, tick: float = 0.02) -> Path:
    """Up to `height`, across, and down onto `stop`, with the corners rounded off.

    The way across starts late in the rise and ends early in the drop, so whatever
    stands next to either end is left and met vertically.
    """
    rise = EASE_PEAK * abs(height - start.z) / speed
    cross = EASE_PEAK * max(math.hypot(stop.x - start.x, stop.y - start.y) / speed, abs(wrap(stop.yaw - start.yaw)) / joint_speed)
    drop = EASE_PEAK * abs(height - stop.z) / speed
    cross_from = 0.0 if start.z >= height else 0.6 * rise
    drop_from = max(rise, cross_from + cross - 0.4 * drop)
    total = max(drop_from + drop, cross_from + cross, tick)
    turn = wrap(stop.yaw - start.yaw)

    def tip(t: float) -> Tip:
        over = ease((t - cross_from) / cross) if cross else 1.0
        up = ease(t / rise) if rise else 1.0
        down = ease((t - drop_from) / drop) if drop else 1.0
        return Tip(
            start.x + over * (stop.x - start.x), start.y + over * (stop.y - start.y),
            start.z + up * (height - start.z) + down * (stop.z - height), start.yaw + over * turn,
        )

    ticks = math.ceil(total / tick)
    joints = [joints_for(tip(total * i / ticks)) for i in range(1, ticks + 1)]
    return timed(from_joints, unwind(from_joints, joints), total / ticks, joint_speed)


def swing(start: list[float], poses: list[list[float]], joint_speed: float, tick: float = 0.02) -> Path:
    """Joint angles eased from pose to pose: how gestures move."""
    points, last = [], start
    for pose in poses:
        ticks = max(2, math.ceil(EASE_PEAK * max(abs(a - b) for a, b in zip(pose, last)) / joint_speed / tick))
        points += [[a + ease(i / ticks) * (b - a) for a, b in zip(last, pose)] for i in range(1, ticks + 1)]
        last = pose
    return timed(start, points, tick, joint_speed)


def unwind(start: list[float], joints: list[list[float]]) -> list[list[float]]:
    """The same joints with the last one kept continuous, so it never spins the long way round."""
    out, last = [], start[5]
    for point in joints:
        last += wrap(point[5] - last)
        out.append([*point[:5], last])
    return out


def timed(start: list[float], joints: list[list[float]], tick: float, joint_speed: float) -> Path:
    """Stamp joints one tick apart, stretching time if any joint would have to go faster than `joint_speed`."""
    fastest = max(max(abs(a - b) for a, b in zip(p, q)) for p, q in zip([start, *joints], joints)) / tick
    tick *= max(1.0, fastest / joint_speed)
    return [(0.0, list(start))] + [(tick * (i + 1), point) for i, point in enumerate(joints)]
