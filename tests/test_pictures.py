"""The showpieces: do they come out, in an ideal world, whatever the table looks like at first?"""

import math
from dataclasses import replace

import pytest

from hand.game import EXAM, scatter
from hand.goals import check, is_gesture
from hand.language import said_please, understand
from hand.planner import next_move
from hand.scene import Field, above

FIELD = Field()
NAMES = list(FIELD.kinds)


def play(sentence, seed):
    """Do as it says, with every move working, and return every table along the way."""
    scene = scatter(seed, FIELD)
    tables = []
    for step in understand(sentence, scene, FIELD, NAMES).steps:
        before = scene
        for _ in range(3 * len(step) + 8):
            move = next_move(step, scene, before, FIELD)
            if move is None:
                break
            assert not above(move.thing, scene), f"pulled {move.thing} out from under something"
            scene = scene | {move.thing: replace(scene[move.thing], x=move.x, y=move.y, z=move.z, yaw=move.yaw)}
        assert all(check(fact, scene, before, FIELD)[0] for fact in step), (sentence, step)
        tables.append(scene)
    return tables


@pytest.mark.parametrize("sentence", ["make a rainbow", "make a smiley face", "make a circle", "make a V for Viam", "line everything up by height", "拼一个笑脸", "排一个彩虹"])
@pytest.mark.parametrize("seed", range(8))
def test_pictures_come_out(sentence, seed):
    assert play(sentence, seed)


def test_a_rainbow_is_in_the_right_order():
    (step,) = understand("make a rainbow", {}, FIELD, NAMES).steps
    assert [fact[1] for fact in step] == ["red", "orange", "yellow", "green", "soda", "blue", "plum", "donut"]
    ys = [fact[3] for fact in step]
    assert ys == sorted(ys)


def test_by_height():
    (step,) = understand("line up the soda, the donut and red from short to tall", {}, FIELD, NAMES).steps
    assert [fact[1] for fact in step] == ["donut", "red", "soda"]
    (step,) = understand("line up the soda, the donut and red, tallest first", {}, FIELD, NAMES).steps
    assert [fact[1] for fact in step] == ["soda", "red", "donut"]


@pytest.mark.parametrize("sentence", ["solve the tower of hanoi", "玩汉诺塔"])
def test_hanoi_never_breaks_the_rules(sentence):
    """Seven moves, one block at a time, and green, yellow and red never out of order."""
    size = {"green": 3, "yellow": 2, "red": 1}
    tables = play(sentence, 3)
    assert len(tables) == 8  # the start, and seven moves
    for one, two in zip(tables, tables[1:]):
        assert sum(math.dist((one[n].x, one[n].y, one[n].z), (two[n].x, two[n].y, two[n].z)) > 1 for n in size) == 1
    for table in tables:
        for name in size:
            assert all(size[on] < size[name] for on in above(name, table) if on in size)
    assert all(tables[-1][n].y > tables[0][n].y + 100 for n in size)  # from the left to the right


def test_the_exam_is_all_things_it_knows():
    for _, say in EXAM:
        steps = understand(say, scatter(1, FIELD), FIELD, NAMES).steps
        assert steps and (said_please(say) or say == EXAM[0][1])
        assert all(is_gesture(step) or step for step in steps)
