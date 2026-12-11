import math

import pytest

from simon.errors import OutOfReachError
from simon.kinematics import Tip, arch, joints_for, square_yaw, swing, tip_at, unwind, wrap


@pytest.mark.parametrize("tip", [Tip(400, 0, 100), Tip(300, -200, 20, 35), Tip(520, 180, 200, -80)])
def test_joints_put_the_tip_where_asked(tip):
    got = tip_at(joints_for(tip))
    assert (got.x, got.y, got.z, got.yaw) == pytest.approx((tip.x, tip.y, tip.z, tip.yaw), abs=1e-6)


def test_matches_the_real_arm_farm_arm():
    """Joints and gripper pose read off the real xArm 6 on 4 December (its gripper frame sat 105 mm from the flange)."""
    tip = tip_at([0.021, -14.584, -67.548, 0.068, 84.512, 0.238])
    assert tip.x == pytest.approx(397.57 - (160.6 - 105) * 0.0415, abs=0.5)
    assert tip.z == pytest.approx(380.71 - (160.6 - 105) * 0.9991, abs=0.5)


def test_refuses_what_it_cannot_reach():
    with pytest.raises(OutOfReachError):
        joints_for(Tip(900, 0, 100))


def test_wrap_and_square_yaw():
    assert wrap(190) == -170
    assert square_yaw(80) == pytest.approx(-10)
    assert square_yaw(50, near=90) == pytest.approx(50)


def test_arch_lands_where_it_should_and_respects_the_speed_limit():
    start, stop = Tip(400, -150, 20), Tip(350, 150, 60, 45)
    here = joints_for(start)
    path = arch(start, stop, height=140, speed=400, from_joints=here, joint_speed=90)
    assert path[0] == (0.0, here)
    assert path[-1][1] == pytest.approx(joints_for(stop))
    for (t0, a), (t1, b) in zip(path, path[1:]):
        assert max(abs(p - q) for p, q in zip(a, b)) / (t1 - t0) <= 90 + 1e-6


def test_arch_leaves_and_lands_vertically():
    """Nothing next to the start or the end gets knocked over."""
    start, stop = Tip(400, -150, 20), Tip(350, 150, 60)
    path = [tip_at(j) for _, j in arch(start, stop, 140, 400, joints_for(start), 140)]
    for tip in path:
        if math.hypot(tip.x - start.x, tip.y - start.y) < 60:
            continue
        if math.hypot(tip.x - stop.x, tip.y - stop.y) < 60:
            continue
        assert tip.z > 100


def test_unwind_never_spins_the_long_way():
    out = unwind([0, 0, 0, 0, 0, 170], [[0, 0, 0, 0, 0, 178], [0, 0, 0, 0, 0, -178]])
    assert [p[5] for p in out] == [178, 182]


def test_swing_visits_every_pose_and_respects_the_speed_limit():
    home, left, right = [0.0] * 6, [40.0, 0, 0, 0, 0, 0], [-40.0, 0, 0, 0, 0, 0]
    path = swing(home, [left, right, home], joint_speed=100)
    assert {0.0, 40.0, -40.0} <= {round(j[0], 6) for _, j in path}
    assert max(abs(b[0] - a[0]) / (t1 - t0) for (t0, a), (t1, b) in zip(path, path[1:])) <= 100 + 1e-6
