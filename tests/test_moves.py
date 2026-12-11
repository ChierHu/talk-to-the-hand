"""Moves a chatbot makes for itself: checked before the arm stirs."""

import pytest

from hand.errors import BadGoalError
from hand.moves import read_moves
from hand.scene import Field

NAMES = ["red", "yellow", "green", "blue"]
FIELD = Field()


def read(*moves):
    return read_moves(list(moves), NAMES, FIELD)


def test_reads_every_kind_of_move():
    assert read(["pick", "red"], ["put", "blue"], ["put", "bin"], ["put", 450, -100], ["reach", 450.0, 0, 30, 45], ["jaws", 0], ["wave"]) == [
        ["pick", "red"], ["put", "blue"], ["put", "bin"], ["put", 450.0, -100.0], ["reach", 450.0, 0.0, 30.0, 45.0], ["jaws", 0.0], ["wave"],
    ]


def test_one_move_needs_no_list_around_it():
    assert read_moves(["pick", "red"], NAMES, FIELD) == [["pick", "red"]]


@pytest.mark.parametrize("move", [
    ["pick", "pink"], ["pick"], ["put"], ["put", "pink"], ["put", 450], ["put", 450, "left"], ["reach", 450, 0], ["jaws"], ["jaws", "wide"], ["fly"], "pick red", [],
])
def test_refuses_nonsense(move):
    with pytest.raises(BadGoalError):
        read(move)


@pytest.mark.parametrize("move", [["reach", 450, 0, FIELD.top - 10], ["put", 450, 0, FIELD.top - 10]])
def test_refuses_to_go_through_the_table(move):
    with pytest.raises(BadGoalError, match="table"):
        read(move)


def test_picks_up_whatever_stands_at_a_spot():
    assert read_moves([["pick", 450, -100], ["put", 400, 50]], NAMES, FIELD) == [["pick", 450.0, -100.0], ["put", 400.0, 50.0]]
