"""The marked-up picture from the wrist camera."""

import io

import numpy as np
from PIL import Image

from hand.eye import PAINT, Sight, in_picture, mark, outline, spot
from hand.planner import Move
from hand.scene import Field
from hand.vision import CameraPose, deproject

FIELD = Field()
CAMERA = CameraPose(np.array([478.0, 14.0, 468.0]), np.array([[0.0, -1, 0], [-1, 0, 0], [0, 0, -1]]))


def look(*things):
    return Sight.upright(Image.new("RGB", (1280, 720)), CAMERA, 900.0, {t.name: t for t in things})


def near(jpeg, colour):
    """Where in the picture that colour is."""
    return np.argwhere((np.abs(np.asarray(Image.open(io.BytesIO(jpeg))).astype(int) - colour) < 40).all(axis=-1))


def test_knows_where_in_the_picture_things_are():
    sight = Sight(Image.new("RGB", (640, 360)), CAMERA, 450.0, {})
    points = deproject(np.full((360, 640), 470.0), CAMERA, 450.0)
    assert np.allclose(spot(points[100, 200], sight), [200.5, 100.5])


def test_shows_the_table_the_way_people_see_it():
    """From the front: what's on the robot's right is on their left, and what's near the robot is at the top."""
    sight = look()
    far_left, near_right = spot([350.0, -150.0, 0.0], sight), spot([550.0, 100.0, 0.0], sight)
    assert far_left[0] < near_right[0] and far_left[1] < near_right[1]


def test_puts_a_box_round_what_it_sees():
    red = FIELD.thing("red", 450, -50, yaw=20)
    sight = look(red)
    left, top, right, bottom = outline(red, sight)
    rows, cols = near(mark(sight, FIELD), PAINT["red"]).T
    assert left - 12 < cols.min() < left and right < cols.max()
    assert rows.max() < bottom + 12


def test_leaves_out_what_is_not_in_the_picture():
    orange = FIELD.thing("orange", 420, -900)
    sight = look(orange)
    assert not in_picture(outline(orange, sight), sight)
    assert len(near(mark(sight, FIELD), PAINT["orange"])) == 0


def test_points_out_what_it_is_about_to_do():
    sight = look(FIELD.thing("red", 450, -50))
    plain = mark(sight, FIELD)
    planned = mark(sight, FIELD, Move("red", 450, 100, 8, 0, "red goes next to blue"))
    assert len(near(planned, (255, 255, 255))) > len(near(plain, (255, 255, 255))) + 500
