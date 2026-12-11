"""How the robot takes hold of things."""

import math

import pytest

from hand.planner import next_move
from hand.robot import FINGER, Robot
from hand.scene import Field, apart, boxed, settle

FIELD = Field()
ROBOT = Robot(None, None, None, None, FIELD)
BASKET = FIELD.boxes["basket"]


def fingers(thing, yaw):
    """Where the outsides of the fingers are when they're around something."""
    far = thing.width / 2 + FINGER
    return [(thing.x - side * far * math.sin(math.radians(yaw)), thing.y + side * far * math.cos(math.radians(yaw))) for side in (-1, 1)]


def clear_of_the_walls(thing, yaw):
    return all(max(abs(x - BASKET.x), abs(y - BASKET.y)) <= BASKET.inside / 2 for x, y in fingers(thing, yaw))


@pytest.mark.parametrize("across", [-25, 0, 25])
@pytest.mark.parametrize("wall", [(-1, 0), (1, 0), (0, -1), (0, 1)])
@pytest.mark.parametrize("yaw", [-40, -10, 0, 30])
def test_reaches_into_the_basket_without_hitting_its_walls(wall, across, yaw):
    against = BASKET.inside / 2 - 27  # an orange that has rolled against a wall
    orange = FIELD.thing("orange", BASKET.x + wall[0] * against + abs(wall[1]) * across, BASKET.y + wall[1] * against + abs(wall[0]) * across, yaw=yaw)
    assert clear_of_the_walls(orange, ROBOT.grip(orange, {}).yaw)


def test_gets_round_the_plum_to_the_orange():
    """Where they were on 11 December when it missed the orange four times."""
    orange, plum = FIELD.thing("orange", 427, -384, 20), FIELD.thing("plum", 471, -357, 17)
    yaw = ROBOT.grip(orange, {"plum": plum, "orange": orange}).yaw
    assert clear_of_the_walls(orange, yaw)
    assert min(math.hypot(x - plum.x, y - plum.y) for x, y in fingers(orange, yaw)) > plum.width / 2 + 10


def test_puts_the_second_fruit_in_the_basket_next_to_the_first():
    scene = {"orange": FIELD.thing("orange", 400, -80), "plum": FIELD.thing("plum", 455, -340, 14)}
    move = next_move([["in", "orange", "basket"]], scene, scene, FIELD)
    there = FIELD.thing("orange", move.x, move.y, move.z)
    assert apart(there, scene["plum"]) > (there.width + scene["plum"].width) / 2
    assert there.bottom < FIELD.top + 15  # set down on the floor of it rather than dropped, which makes it roll
    assert clear_of_the_walls(there, ROBOT.jaw_yaw(there, scene))


def test_drops_four_blocks_in_the_bin_without_one_landing_on_another():
    scene, spots = {n: FIELD.thing(n, 360, 60 * i) for i, n in enumerate(("red", "yellow", "green", "blue"))}, []
    for name in list(scene):
        move = next_move([["in", name, "bin"]], scene, scene, FIELD)
        scene[name] = FIELD.thing(name, move.x, move.y, FIELD.top + 25)
        spots.append(scene[name])
    assert all(apart(a, b) > 50 for i, a in enumerate(spots) for b in spots[:i])


def test_knows_that_what_it_dropped_fell_to_the_bottom():
    assert boxed(settle(FIELD.thing("red", 420, 300, 108), FIELD), FIELD)
    assert settle(FIELD.thing("red", 420, 0, 108), FIELD).z == 108
