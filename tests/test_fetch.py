"""Fetching things the robot was never taught: it knows their sizes, and finds them by size."""

from hand.fetch import plan_fetch
from hand.scene import Thing

CLUTTER = {"egg": (44, 56), "mug": (72, 108), "glass": (62, 90), "water-bottle": (56, 140)}
SEEN = [Thing("#1 rgb(1,1,1)", 610, -200, 0, 0, 60, 138), Thing("#2 rgb(1,1,1)", 600, -40, 0, 0, 52, 53),
        Thing("#3 rgb(1,1,1)", 605, 40, 0, 0, 70, 80), Thing("#4 rgb(1,1,1)", 610, 120, 0, 0, 66, 91),
        Thing("#5 rgb(1,1,1)", 400, 0, 0, 0, 40, 40)]  # the last is the red block, which the robot knows
KNOWN = {"red": Thing("red", 402, 2, 8, 0)}


def test_put_the_egg_into_the_cup():
    moves, goal = plan_fetch("Okay could you put the egg into the cup", CLUTTER, SEEN, KNOWN)
    assert moves == [["pick", 600, -40], ["put", 605, 40, 102]]
    assert goal == [["at", "egg", 605, 40]]


def test_throw_the_bottle_in_the_bin():
    moves, goal = plan_fetch("throw the water bottle in the bin", CLUTTER, SEEN, KNOWN)
    assert moves == [["pick", 610, -200], ["put", "bin"]]
    assert goal == [["in", "water-bottle", "bin"]]


def test_a_sentence_about_nothing_on_the_table_is_left_alone():
    assert plan_fetch("put the duck in the bin", CLUTTER, SEEN, KNOWN) is None
