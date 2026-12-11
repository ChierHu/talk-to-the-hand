"""Draw blocks the way the wrist camera would see them, then see whether the robot finds them."""

import math

import numpy as np
import pytest

from hand.scene import Thing, Field, fill_in
from hand.vision import CameraPose, deproject, depth_from_viam, find_objects, find_things, fit_square, place_covered

FIELD = Field()
COLOURS = {"shade": (20, 13, 5), "red": (200, 30, 30), "yellow": (240, 200, 30), "green": (20, 150, 60), "blue": (30, 80, 210), "donut": (240, 90, 160), "orange": (240, 110, 20)}
BLOCKS = ["red", "yellow", "green", "blue"]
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
        a, half = math.radians(block.yaw), np.array([block.width, block.width, block.height]) / 2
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
        Thing("red", 380, -150, FIELD.z(0), 20), Thing("yellow", 450, 10, FIELD.z(0), -30),
        Thing("green", 370, 120, FIELD.z(0)), Thing("blue", 530, -90, FIELD.z(0), 40),
    ]
    found = find_things(*draw(*blocks), CAMERA, FOCAL, BLOCKS, FIELD)
    for block in blocks:
        got = found[block.name]
        assert (got.x, got.y, got.z) == pytest.approx((block.x, block.y, block.z), abs=2)
        assert abs((got.yaw - block.yaw + 45) % 90 - 45) < 4


def test_sees_which_block_is_under_which():
    tower = [Thing(n, 400, -140, FIELD.z(i), 15) for i, n in enumerate(("green", "yellow", "red"))]
    found = find_things(*draw(*tower), CAMERA, FOCAL, BLOCKS, FIELD)
    assert [round((found[n].z - FIELD.top) / FIELD.size - 0.5) for n in ("green", "yellow", "red")] == [0, 1, 2]
    assert (found["green"].x, found["green"].y) == pytest.approx((400, -140), abs=3)


def test_leaves_out_what_it_cannot_see():
    assert list(find_things(*draw(Thing("red", 400, 0, FIELD.z(0))), CAMERA, FOCAL, BLOCKS, FIELD)) == ["red"]


def test_a_gleam_on_something_else_does_not_move_a_block():
    rgb, depth = draw(Thing("yellow", 450, 60, FIELD.z(0)), FIELD.thing("orange", 400, -120))
    lit = np.argwhere((rgb == COLOURS["orange"]).all(axis=-1))
    rgb[tuple(lit[:150].T)] = COLOURS["yellow"]  # so bright it looks yellow
    found = find_things(rgb, depth, CAMERA, FOCAL, ["yellow", "orange"], FIELD)
    assert (found["yellow"].x, found["yellow"].y) == pytest.approx((450, 60), abs=2)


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
    red = Thing("red", 450, 0, FIELD.z(2), 10)
    remembered = {"yellow": Thing("yellow", 452, 1, FIELD.z(0)), "blue": Thing("blue", 380, -150, FIELD.z(0))}
    scene = fill_in({"red": red}, remembered, ["red", "yellow", "green"], FIELD)
    assert scene["yellow"] == Thing("yellow", 450, 0, FIELD.z(0), 10)
    assert scene["green"] == Thing("green", 450, 0, FIELD.z(1), 10)


def test_makes_nothing_up_when_every_block_stands_on_one_it_can_see():
    seen = {"red": Thing("red", 450, 0, FIELD.z(1)), "green": Thing("green", 452, 0, FIELD.z(0))}
    assert fill_in(seen, {}, ["red", "green", "blue"], FIELD) == seen


def test_a_block_holding_up_the_end_of_a_bridge_stays_where_it_is():
    pillar, span = Thing("red", 450, -45, FIELD.z(0)), Thing("green", 450, -20, FIELD.z(1))
    glimpse = Thing("red", 450.0, -56.0, FIELD.z(0))  # only its outer half shows
    assert place_covered([glimpse], {"green": span}, {"red": pillar}) == {"red": pillar}
    assert place_covered([glimpse], {"green": span}, {})["red"].y == span.y  # never seen before: the best guess


def test_a_tall_thing_is_not_shorter_because_its_upper_half_is_out_of_sight():
    """With a donut on it, the camera sees only the soda's lower half."""
    soda = FIELD.thing("soda", 337, 2)
    donut = FIELD.thing("donut", 344, 4, z=soda.top + 15)  # as the camera measures it, which is a little off
    glimpse = FIELD.thing("soda", 360, 4, z=27 - soda.height / 2)
    assert place_covered([glimpse], {"donut": donut}, {"soda": soda}) == {"soda": soda}
    guess = place_covered([glimpse], {"donut": donut}, {})["soda"]  # never seen before
    assert (guess.x, guess.y) == (donut.x, donut.y) and guess.top == pytest.approx(donut.bottom)


def test_what_was_put_in_a_box_is_still_in_it():
    plum = FIELD.thing("plum", FIELD.boxes["basket"].x, FIELD.boxes["basket"].y)
    assert fill_in({}, {"plum": plum, "red": Thing("red", 450, 0, FIELD.z(0))}, ["plum", "red"], FIELD) == {"plum": plum}


def test_finds_things_of_other_sizes():
    blue, donut = Thing("blue", 380, 60, FIELD.z(0)), FIELD.thing("donut", 420, -120)
    found = find_things(*draw(blue, donut), CAMERA, FOCAL, ["blue", "donut"], FIELD)
    for thing in (blue, donut):
        assert (found[thing.name].x, found[thing.name].y, found[thing.name].z) == pytest.approx((thing.x, thing.y, thing.z), abs=3)


def test_the_shady_side_of_the_basket_is_not_an_orange():
    wall = [Thing("shade", x, -262.5, 8.0, width=5, height=40) for x in range(345, 500, 5)]
    assert find_things(*draw(*wall), CAMERA, FOCAL, ["orange"], FIELD) == {}


@pytest.mark.parametrize("light, blue, soda", [
    ("bright daylight", (60, 190, 255), (30, 200, 215)),  # washed out: blue looks nearly cyan
    ("a warm lamp", (70, 90, 160), (90, 170, 150)),  # blue goes grey-blue, cyan goes greenish
])
def test_sees_the_blue_block_and_the_soda_in_any_light(monkeypatch, light, blue, soda):
    monkeypatch.setitem(COLOURS, "blue", blue)
    monkeypatch.setitem(COLOURS, "soda", soda)
    things = [Thing("blue", 520, -90, FIELD.z(0)), FIELD.thing("soda", 400, 60), Thing("red", 380, -150, FIELD.z(0))]
    found = find_things(*draw(*things), CAMERA, FOCAL, ["red", "yellow", "green", "blue", "soda"], FIELD)
    assert sorted(found) == ["blue", "red", "soda"], light
    assert (found["blue"].x, found["blue"].y) == pytest.approx((520, -90), abs=3)


def test_finds_things_it_has_never_seen_by_depth_alone(monkeypatch):
    """No colour to go by: whatever stands up from the table is something."""
    monkeypatch.setitem(COLOURS, "mystery", (128, 128, 128))
    monkeypatch.setitem(COLOURS, "teal", (40, 120, 110))
    things = [Thing("mystery", 520, -90, FIELD.top + 15, 0, 50, 30), Thing("teal", 400, 60, FIELD.z(0) + 10, 0, 40, 60)]
    found = sorted(find_objects(*draw(*things), CAMERA, FOCAL, FIELD), key=lambda t: t.x)
    assert [(round(t.x), round(t.y)) for t in found] == [(400, 60), (520, -90)] or all(
        abs(t.x - w.x) < 4 and abs(t.y - w.y) < 4 for t, w in zip(found, sorted(things, key=lambda t: t.x)))
    assert [round(t.height) for t in found] == pytest.approx([60, 30], abs=4)
    assert round(found[1].width) == pytest.approx(50, abs=5)
