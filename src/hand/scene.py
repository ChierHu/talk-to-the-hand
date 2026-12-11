"""What is on the table. The camera gives the robot one of these; the physics engine gives the referee another.

Millimetres and degrees, in the world frame, whose origin is the foot of the arm.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class Kind:
    """What there is to know about a thing before seeing it."""

    colour: str  # how the camera tells it from the others
    width: float = 40.0
    height: float = 40.0
    flat: bool = True  # it has a flat top that other things can stand on
    round: bool = False  # it can be held from any side
    group: str = "blocks"  # what people call it and its like


@dataclass(frozen=True)
class Thing:
    """Something the robot can pick up."""

    name: str
    x: float
    y: float
    z: float  # of its middle
    yaw: float = 0.0
    width: float = 40.0
    height: float = 40.0
    flat: bool = True

    @property
    def top(self) -> float:
        return self.z + self.height / 2

    @property
    def bottom(self) -> float:
        return self.z - self.height / 2


Scene = dict[str, Thing]


@dataclass(frozen=True)
class Box:
    """An open box on the table."""

    x: float
    y: float
    inside: float  # side length
    height: float
    floor: float = 5.0  # how thick its bottom is


KINDS = {
    "red": Kind("red"),
    "yellow": Kind("yellow"),
    "green": Kind("green"),
    "blue": Kind("blue"),
    "orange": Kind("orange", width=54, height=50, flat=False, round=True, group="fruit"),
    "plum": Kind("purple", width=46, height=42, flat=False, round=True, group="fruit"),
    "donut": Kind("pink", width=63, height=22, flat=False, round=True, group="food"),
    "soda": Kind("cyan", width=50, height=76, round=True, group="trash"),
}
BOXES = {"bin": Box(420.0, 300.0, inside=150.0, height=80.0), "basket": Box(420.0, -340.0, inside=150.0, height=40.0)}


@dataclass(frozen=True)
class Field:
    """Where the game is played, and with what."""

    top: float = -12.0  # the table top
    size: float = 40.0  # a block's side
    x: tuple[float, float] = (335.0, 555.0)  # where things may be put down
    y: tuple[float, float] = (-205.0, 145.0)
    boxes: dict[str, Box] = field(default_factory=lambda: BOXES)
    kinds: dict[str, Kind] = field(default_factory=lambda: KINDS)

    def thing(self, name: str, x: float, y: float, z: float | None = None, yaw: float = 0.0) -> Thing:
        """The thing of that name, there: on the table, unless `z` says otherwise."""
        kind = self.kinds[name]
        return Thing(name, x, y, self.top + kind.height / 2 if z is None else z, yaw, kind.width, kind.height, kind.flat)

    def group(self, *groups: str) -> list[str]:
        return [name for name, kind in self.kinds.items() if kind.group in groups]

    def z(self, level: int) -> float:
        """The middle of a block at that level of a tower of blocks."""
        return self.top + self.size * (level + 0.5)

    def inside(self, x: float, y: float, slack: float = 0.0) -> bool:
        return (self.x[0] - slack <= x <= self.x[1] + slack) and (self.y[0] - slack <= y <= self.y[1] + slack)


def apart(a: Thing, b: Thing) -> float:
    """Distance between two things on the map, ignoring height."""
    return math.hypot(a.x - b.x, a.y - b.y)


def in_box(thing: Thing, box: Box, field: Field) -> bool:
    return max(abs(thing.x - box.x), abs(thing.y - box.y)) <= box.inside / 2 and thing.bottom <= field.top + box.height


def boxed(thing: Thing, field: Field) -> bool:
    return any(in_box(thing, box, field) for box in field.boxes.values())


def settle(thing: Thing, field: Field) -> Thing:
    """Where it ends up if it's let go over a box: at the bottom."""
    for box in field.boxes.values():
        if max(abs(thing.x - box.x), abs(thing.y - box.y)) <= box.inside / 2:
            return replace(thing, z=field.top + box.floor + thing.height / 2)
    return thing


def on_table(thing: Thing, field: Field) -> bool:
    return abs(thing.bottom - field.top) < 10 and not boxed(thing, field)


def off_table(thing: Thing, field: Field) -> bool:
    return thing.z < field.top


def rests_on(upper: Thing, lower: Thing) -> bool:
    """Is `upper` directly on `lower`? Its middle has to be over the lower thing, and its bottom on top of it."""
    return apart(upper, lower) < lower.width / 2 and abs(upper.bottom - lower.top) < 10


def above(name: str, scene: Scene) -> list[str]:
    """Everything standing on a thing, top one first."""
    base = scene[name]
    over = [t for t in scene.values() if t.name != name and apart(t, base) < 0.375 * (t.width + base.width) and t.bottom > base.z]
    return [t.name for t in sorted(over, key=lambda t: -t.z)]


def level_off(scene: Scene, field: Field) -> Scene:
    """Heights that are exactly right, for whatever stands on the table or on a block, rather than off by a millimetre or two."""
    out: Scene = {}
    for thing in sorted(scene.values(), key=lambda t: t.z):
        floors = [field.top + i * field.size for i in range(5)] + [t.top for t in out.values() if t.flat and apart(t, thing) < t.width]
        floor = min(floors, key=lambda z: abs(z - thing.bottom))
        out[thing.name] = replace(thing, z=floor + thing.height / 2) if abs(floor - thing.bottom) < 4 else thing
    return out


def fill_in(seen: Scene, remembered: Scene, names: list[str], field: Field) -> Scene:
    """Add the things nobody can see because something else is on top of them.

    Something up in the air stands on something, so every gap under it holds a thing that
    is missing from the picture: the one last known to be there, or else whichever is left.
    And what was last put in a box is still in it.
    """
    out = dict(seen)
    for roof in sorted(seen.values(), key=lambda t: t.z):
        floor = field.top
        while roof.bottom - floor > 12:
            held_up = [t for t in out.values() if t.name != roof.name and apart(t, roof) < 30 and abs(t.bottom - floor) < 10]
            if held_up:
                floor = held_up[0].top
                continue
            missing = [field.thing(n, roof.x, roof.y, floor + field.kinds[n].height / 2, roof.yaw) for n in names if n not in out]
            fits = [t for t in missing if t.flat and t.top < roof.bottom + 10]
            if not fits or boxed(roof, field):
                break
            thing = next((t for t in fits if t.name in remembered and _there(remembered[t.name], t)), fits[0])
            out[thing.name], floor = thing, thing.top
    kept = {n: t for n, t in remembered.items() if n in names and n not in out and boxed(t, field)}
    return out | kept


def _there(was: Thing, now: Thing) -> bool:
    return apart(was, now) < now.width and abs(was.bottom - now.bottom) < 10
