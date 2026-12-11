"""Play the game in an ideal world, where every move works, and check that the facts come true."""

import random
from dataclasses import replace

import pytest

from hand.errors import BadGoalError, NotSeenError
from hand.goals import check, judge, read_goal
from hand.language import pyramid, understand
from hand.planner import next_move
from hand.scene import Thing, Field

NAMES = ["red", "yellow", "green", "blue"]
FIELD = Field()


def layout(seed):
    """Blocks anywhere on the table, sometimes on top of each other."""
    rng, scene = random.Random(seed), {}
    for name in rng.sample(NAMES, len(NAMES)):
        if scene and rng.random() < 0.3:
            under = scene[rng.choice([n for n in scene if not any(b.z > scene[n].z and b.x == scene[n].x for b in scene.values())])]
            scene[name] = Thing(name, under.x, under.y, under.z + FIELD.size)
            continue
        while True:
            x, y = rng.uniform(*FIELD.x), rng.uniform(*FIELD.y)
            if all(abs(b.x - x) + abs(b.y - y) > 130 for b in scene.values()):
                break
        scene[name] = Thing(name, x, y, FIELD.z(0), rng.uniform(-45, 45))
    return scene


def play(step, scene, limit=14):
    before = dict(scene)
    for moves in range(limit):
        move = next_move(step, scene, before, FIELD)
        if move is None:
            assert all(check(fact, scene, before, FIELD)[0] for fact in step)
            return moves
        assert not any(b.z > scene[move.thing].z + 20 and abs(b.x - scene[move.thing].x) + abs(b.y - scene[move.thing].y) < 20
                       for b in scene.values()), f"tried to pull {move.thing} out from under something"
        scene = scene | {move.thing: replace(scene[move.thing], x=move.x, y=move.y, z=move.z, yaw=move.yaw)}
        if move.why.endswith("bin"):
            scene[move.thing] = replace(scene[move.thing], z=FIELD.z(0))
    raise AssertionError(f"still not done after {limit} moves: {step}")


@pytest.mark.parametrize("sentence", [
    "build a traffic light", "stack everything", "put red on blue", "put red on blue and yellow on green", "line up all the blocks",
    "tidy up", "take everything apart", "swap red and blue", "put red to the left of blue", "put green behind yellow",
    "put blue next to red", "put yellow in front of green", "hand me the blue block", "put red in the middle", "make a rainbow",
    "throw everything except green in the bin", "put red between blue and green", "make a pyramid",
])
def test_every_sentence_comes_true_from_anywhere(sentence):
    for seed in range(60):
        scene = layout(seed)
        for step in understand(sentence, scene, FIELD, NAMES).steps:
            if sentence == "swap red and blue" and any(b.z > FIELD.z(0) + 1 for b in scene.values()):
                continue
            play(step, scene)


def test_moves_nothing_when_nothing_is_wrong():
    scene = {"red": Thing("red", 400, 0, FIELD.z(1)), "blue": Thing("blue", 400, 0, FIELD.z(0))}
    assert next_move([["on", "red", "blue"]], scene, scene, FIELD) is None


def test_says_which_block_it_cannot_see():
    with pytest.raises(NotSeenError, match="blue"):
        next_move([["on", "red", "blue"]], {"red": Thing("red", 400, 0, 8)}, {}, FIELD)


def test_reads_one_step_or_several():
    assert read_goal(["on", "red", "blue"], NAMES) == [[["on", "red", "blue"]]]
    assert read_goal([["on", "red", "blue"]], NAMES) == [[["on", "red", "blue"]]]
    assert read_goal([[["on", "red", "blue"]], [["wave"]]], NAMES) == [[["on", "red", "blue"]], [["wave"]]]


@pytest.mark.parametrize("goal", [[], "wave", [["on", "red"]], [["on", "red", "pink"]], [["on", "red", "red"]], [["fly", "red"]], [["in", "red", "car"]]])
def test_refuses_goals_that_make_no_sense(goal):
    with pytest.raises(BadGoalError):
        read_goal(goal, NAMES)


def test_the_referee_says_no():
    """A test that can't fail isn't one."""
    now = {"red": Thing("red", 400, 0, FIELD.z(0)), "blue": Thing("blue", 500, 0, FIELD.z(0)), "green": Thing("green", 425, 0, FIELD.z(1))}
    for fact in (["on", "red", "blue"], ["in", "red", "bin"], ["left_of", "red", "blue"], ["at", "red", 430, 0], ["held", "red"], ["on", "green", "red"]):
        assert not judge([fact], now, now, FIELD)[0]["ok"], fact
    for fact in (["behind", "red", "blue"], ["next_to", "red", "blue"], ["still", "red"], ["on", "red", "table"]):
        assert judge([fact], now, now, FIELD)[0]["ok"], fact


@pytest.mark.parametrize("seed", range(40))
def test_builds_things_whose_blocks_stand_close_together(seed):
    bridge = [["at", "red", 450, -45], ["at", "blue", 450, 5], ["at", "green", 450, -20, 48]]
    play(read_goal(bridge, NAMES)[0], layout(seed))


def test_a_neighbour_that_is_where_it_should_be_is_not_in_the_way():
    """A pyramid's two bottom blocks stand 44 mm apart, give or take however far off the first one was put."""
    scene = {
        "red": FIELD.thing("red", sum(FIELD.x) / 2, sum(FIELD.y) / 2 - 21), "yellow": FIELD.thing("yellow", 500, 100),
        "green": FIELD.thing("green", 350, 100),
    }
    move = next_move(pyramid(["red", "yellow", "green"], FIELD), scene, scene, FIELD)
    assert (move.thing, move.why) == ("yellow", "yellow goes to its mark")
