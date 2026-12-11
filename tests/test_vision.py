"""Draw blocks the way the wrist camera would see them, then see whether the robot finds them."""

import math

import numpy as np
import pytest

from simon.scene import Block, Field, fill_in
from simon.vision import CameraPose, deproject, depth_from_viam, find_blocks, fit_square, place_covered

FIELD = Field()
COLOURS = {"red": (200, 30, 30), "yellow": (240, 200, 30), "green": (20, 150, 60), "blue": (30, 80, 210)}
FOCAL = 452.0
# Straight down from 468 mm: image right is world -y, image down is world -x.
CAMERA = CameraPose(np.array([478.0, 14.0, 468.0]), np.array([[0.0, -1, 0], [-1, 0, 0], [0, 0, -1]]))


def draw(*blocks):
    """Ray-cast the blocks on a white table."""
    height, width = 360, 640
    rays = deproject(np.ones((height, width)), CAMERA, FOCAL) - CAMERA.at
    rgb = np.full((height, width, 3), 235, np.uint8)
    depth = (FIELD.top - CAMERA.at[2]) / rays[..., 2]
    for block in blocks:
        a, half = math.radians(block.yaw), FIELD.size / 2
        turn = np.array([[math.cos(a), math.sin(a), 0], [-math.sin(a), math.cos(a), 0], [0, 0, 1]])
        origin, way = turn @ (CAMERA.at - [block.x, block.y, block.z]), rays @ turn.T
        with np.errstate(divide="ignore", invalid="ignore"):
            t1, t2 = (-half - origin) / way, (half - origin) / way
        near, far = np.minimum(t1, t2).max(axis=-1), np.maximum(t1, t2).min(axis=-1)
        hit = (near < far) & (near < depth)
        rgb[hit], depth[hit] = COLOURS[block.name], near[hit]
    return rgb, np.round(depth)


def test_finds_every_block_to_within_two_millimetres():
    blocks = [
        Block("red", 380, -150, FIELD.z(0), 20), Block("yellow", 450, 10, FIELD.z(0), -30),
        Block("green", 370, 120, FIELD.z(0)), Block("blue", 530, -90, FIELD.z(0), 40),
    ]
    found = find_blocks(*draw(*blocks), CAMERA, FOCAL, list(COLOURS), FIELD)
    for block in blocks:
        got = found[block.name]
        assert (got.x, got.y, got.z) == pytest.approx((block.x, block.y, block.z), abs=2)
        assert abs((got.yaw - block.yaw + 45) % 90 - 45) < 4


def test_sees_which_block_is_under_which():
    tower = [Block(n, 400, -140, FIELD.z(i), 15) for i, n in enumerate(("green", "yellow", "red"))]
    found = find_blocks(*draw(*tower), CAMERA, FOCAL, list(COLOURS), FIELD)
    assert [FIELD.level(found[n].z) for n in ("green", "yellow", "red")] == [0, 1, 2]
    assert (found["green"].x, found["green"].y) == pytest.approx((400, -140), abs=3)


def test_leaves_out_what_it_cannot_see():
    assert list(find_blocks(*draw(Block("red", 400, 0, FIELD.z(0))), CAMERA, FOCAL, list(COLOURS), FIELD)) == ["red"]


def test_fit_square_finds_the_middle_of_a_turned_square():
    side = np.linspace(-20, 20, 40)
    u, v = np.meshgrid(side, side)
    a = math.radians(30)
    xy = np.stack([u * math.cos(a) - v * math.sin(a) + 400, u * math.sin(a) + v * math.cos(a) - 50], axis=-1).reshape(-1, 2)
    x, y, yaw = fit_square(xy)
    assert (x, y) == pytest.approx((400, -50), abs=1)
    assert yaw == pytest.approx(30, abs=3)


def test_reads_viam_depth():
    raw = b"DEPTHMAP" + (3).to_bytes(8, "big") + (2).to_bytes(8, "big") + np.arange(6, dtype=">u2").tobytes()
    assert depth_from_viam(raw).tolist() == [[0, 1, 2], [3, 4, 5]]


def test_works_out_what_is_hidden_under_a_tower():
    red = Block("red", 450, 0, FIELD.z(2), 10)
    remembered = {"yellow": Block("yellow", 452, 1, FIELD.z(0)), "blue": Block("blue", 380, -150, FIELD.z(0))}
    scene = fill_in({"red": red}, remembered, ["red", "yellow", "green"], FIELD)
    assert scene["yellow"] == Block("yellow", 450, 0, FIELD.z(0), 10)
    assert scene["green"] == Block("green", 450, 0, FIELD.z(1), 10)


def test_makes_nothing_up_when_every_block_stands_on_one_it_can_see():
    seen = {"red": Block("red", 450, 0, FIELD.z(1)), "green": Block("green", 452, 0, FIELD.z(0))}
    assert fill_in(seen, {}, ["red", "green", "blue"], FIELD) == seen


def test_a_block_holding_up_the_end_of_a_bridge_stays_where_it_is():
    pillar, span = Block("red", 450, -45, FIELD.z(0)), Block("green", 450, -20, FIELD.z(1))
    covered = [("red", 450.0, -56.0, FIELD.z(0))]  # only its outer half shows
    assert place_covered(covered, {"green": span}, FIELD, {"red": pillar}) == {"red": pillar}
    assert place_covered(covered, {"green": span}, FIELD, {})["red"].y == span.y  # never seen before: the best guess
