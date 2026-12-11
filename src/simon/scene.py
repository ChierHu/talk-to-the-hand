"""What is on the table. The camera gives the robot one of these; the physics engine gives the referee another.

Millimetres and degrees, in the world frame, whose origin is the foot of the arm.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Block:
    name: str
    x: float
    y: float
    z: float  # of its middle
    yaw: float = 0.0


Scene = dict[str, Block]


@dataclass(frozen=True)
class Bin:
    """An open box on the table."""

    x: float = 420.0
    y: float = 300.0
    inside: float = 140.0  # side length
    height: float = 80.0


@dataclass(frozen=True)
class Field:
    """Where the game is played."""

    top: float = -12.0  # the table top
    size: float = 40.0  # a block's side
    x: tuple[float, float] = (360.0, 540.0)  # where blocks may be put down
    y: tuple[float, float] = (-240.0, 130.0)
    bin: Bin = Bin()

    def level(self, z: float) -> int:
        """0 for a block on the table, 1 for a block on a block, ..."""
        return round((z - self.top) / self.size - 0.5)

    def z(self, level: int) -> float:
        """The middle of a block at that level."""
        return self.top + self.size * (level + 0.5)

    def snap(self, z: float) -> float:
        """That height, or the exact height of a stacked block if it's within a couple of millimetres of one."""
        exact = self.z(self.level(z))
        return exact if abs(z - exact) < 0.1 * self.size else z

    def inside(self, x: float, y: float, slack: float = 0.0) -> bool:
        return (self.x[0] - slack <= x <= self.x[1] + slack) and (self.y[0] - slack <= y <= self.y[1] + slack)


def apart(a: Block, b: Block) -> float:
    """Distance between two blocks on the map, ignoring height."""
    return math.hypot(a.x - b.x, a.y - b.y)


def in_bin(block: Block, field: Field) -> bool:
    half = field.bin.inside / 2
    return (
        abs(block.x - field.bin.x) <= half and abs(block.y - field.bin.y) <= half
        and block.z <= field.top + field.bin.height + field.size / 2
    )


def off_table(block: Block, field: Field) -> bool:
    return block.z < field.top


def rests_on(upper: Block, lower: Block, field: Field) -> bool:
    """Is `upper` directly on `lower`? Its middle has to be over the lower block, one block up."""
    return apart(upper, lower) < field.size / 2 and 0.75 < (upper.z - lower.z) / field.size < 1.25


def above(name: str, scene: Scene, field: Field) -> list[str]:
    """Everything standing on a block, top one first."""
    over = [b for b in scene.values() if b.name != name and apart(b, scene[name]) < field.size * 0.75 and b.z > scene[name].z + field.size / 2]
    return [b.name for b in sorted(over, key=lambda b: -b.z)]


def fill_in(seen: Scene, remembered: Scene, names: list[str], field: Field) -> Scene:
    """Add the blocks nobody can see because something stands right on top of them.

    A block up in the air stands on something, so every gap under one holds a block that
    is missing from the picture: the one last known to be there, or else whichever is left.
    """
    out = dict(seen)
    for roof in sorted(seen.values(), key=lambda b: b.z):
        for level in range(field.level(roof.z)):
            missing = [n for n in names if n not in out]
            filled = any(apart(b, roof) < 0.75 * field.size and field.level(b.z) == level for b in out.values())
            if filled or not missing:
                continue

            def last_there(name: str) -> bool:
                was = remembered.get(name)
                return was is not None and apart(was, roof) < field.size and field.level(was.z) == level

            name = next((n for n in missing if last_there(n)), missing[0])
            out[name] = Block(name, roof.x, roof.y, field.z(level), roof.yaw)
    return out
