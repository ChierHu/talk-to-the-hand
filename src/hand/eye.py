"""The robot's eye, for people to look through: what its wrist camera saw, with everything it made out marked on it."""

from __future__ import annotations

import io
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from hand.planner import Move
from hand.scene import Field, Scene, Thing
from hand.vision import CameraPose

PAINT = {
    "red": (255, 90, 80), "orange": (255, 149, 40), "yellow": (255, 214, 10), "green": (60, 220, 100),
    "cyan": (100, 220, 255), "blue": (70, 150, 255), "purple": (200, 120, 255), "pink": (255, 110, 180),
}
WHITE, INK = (255, 255, 255), (12, 12, 16)


@dataclass(frozen=True)
class Sight:
    """One look through the wrist camera."""

    picture: Image.Image
    camera: CameraPose
    focal: float  # in the picture's pixels
    things: Scene

    @classmethod
    def upright(cls, picture: Image.Image, camera: CameraPose, focal: float, things: Scene) -> Sight:
        """Turned round, so that it's the way up that people see the table from the front, and not too big."""
        size = (960, 960 * picture.height // picture.width)
        turned = CameraPose(camera.at, camera.turn @ np.diag([-1.0, -1.0, 1.0]))
        return cls(picture.resize(size).rotate(180), turned, focal * size[0] / picture.width, things)


def spot(point: np.ndarray, sight: Sight) -> np.ndarray:
    """Where in the picture a point (or a row of them) in the world is."""
    seen = (np.asarray(point, float) - sight.camera.at) @ sight.camera.turn
    return seen[..., :2] / seen[..., 2:] * sight.focal + np.array(sight.picture.size) / 2


def outline(thing: Thing, sight: Sight) -> tuple[float, float, float, float]:
    """The rectangle around a thing in the picture: left, top, right, bottom."""
    a, half = np.radians(thing.yaw), np.array([thing.width, thing.width, thing.height]) / 2
    corners = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]) * half
    turn = np.array([[np.cos(a), np.sin(a), 0], [-np.sin(a), np.cos(a), 0], [0, 0, 1]])
    spots = spot(corners @ turn + [thing.x, thing.y, thing.z], sight)
    return *spots.min(axis=0), *spots.max(axis=0)


def in_picture(box: tuple[float, float, float, float], sight: Sight) -> bool:
    (left, top, right, bottom), (width, height) = box, sight.picture.size
    return 0 <= (left + right) / 2 < width and 0 <= (top + bottom) / 2 < height


def mark(sight: Sight, field: Field, plan: Move | None = None) -> bytes:
    """The picture as a JPEG: a box and a name for each thing, and an arrow for what the robot is about to do."""
    picture = sight.picture.copy()
    pen, font, small = ImageDraw.Draw(picture), ImageFont.load_default(22), ImageFont.load_default(16)
    found = {name: outline(thing, sight) for name, thing in sight.things.items()}
    found = {name: box for name, box in found.items() if in_picture(box, sight)}
    for name, (left, top, right, bottom) in found.items():
        thing, paint = sight.things[name], PAINT[field.kinds[name].colour]
        pen.rounded_rectangle((left - 6, top - 6, right + 6, bottom + 6), 12, outline=paint, width=4)
        words = f"{name}  {thing.x:.0f}, {thing.y:.0f}"
        wide = pen.textlength(words, font=small) + 18
        x = min(max(left - 6, 4), picture.width - wide - 4)
        y = top - 36 if top > 44 else bottom + 12
        pen.rounded_rectangle((x, y, x + wide, y + 24), 12, fill=paint)
        pen.text((x + 9, y + 12), words, font=small, fill=INK, anchor="lm")
    if plan is not None and plan.thing in sight.things:
        thing = sight.things[plan.thing]
        arrow(pen, spot([thing.x, thing.y, thing.z], sight), spot([plan.x, plan.y, plan.z], sight))
    caption = plan.why if plan is not None else f"I can see {len(found)} things"
    wide = pen.textlength(caption, font=font) + 36
    x, y = (picture.width - wide) / 2, picture.height - 58
    pen.rounded_rectangle((x, y, x + wide, y + 42), 21, fill=INK, outline=(90, 90, 100), width=2)
    pen.text((x + 18, y + 21), caption, font=font, fill=WHITE, anchor="lm")
    out = io.BytesIO()
    picture.save(out, "JPEG", quality=82)
    return out.getvalue()


def arrow(pen: ImageDraw.ImageDraw, start: np.ndarray, stop: np.ndarray) -> None:
    far = float(np.hypot(*(stop - start)))
    if far < 12:
        return
    ahead = (stop - start) / far
    across = np.array([-ahead[1], ahead[0]])
    neck = stop - 26 * ahead
    pen.line([*start, *neck], fill=WHITE, width=7)
    pen.polygon([tuple(p) for p in (stop, neck + 15 * across, neck - 15 * across)], fill=WHITE)
