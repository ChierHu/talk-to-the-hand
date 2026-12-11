"""Showpieces: what goes where in them."""

from __future__ import annotations

import math

from hand.goals import Step
from hand.scene import Field
from hand.vision import HUES

# Spots on the field: from 0 at the back to 1 at the front, and from 0 on the left to 1 on the right.
SMILEY = [(0.05, 0.3), (0.05, 0.7), (0.45, 0.5), (1.0, 0.5), (0.93, 0.25), (0.93, 0.75), (0.62, 0.0), (0.62, 1.0)]
LETTER_V = [(1.0, 0.5), (0.68, 0.38), (0.68, 0.62), (0.36, 0.26), (0.36, 0.74), (0.04, 0.14), (0.04, 0.86)]


def picture(spots: list[tuple[float, float]], names: list[str], field: Field) -> Step:
    (x, x_max), (y, y_max) = field.x, field.y
    return [["at", name, x + front * (x_max - x), y + right * (y_max - y)] for (front, right), name in zip(spots, names)]


def rainbow(names: list[str], field: Field) -> Step:
    """An arch, with red on the left."""
    order = sorted(names, key=lambda name: HUES[field.kinds[name].colour])
    radius = 0.98 * min((field.y[1] - field.y[0]) / 2, field.x[1] - field.x[0])
    return _arc(order, field.x[1], radius, [math.pi * i / max(1, len(order) - 1) for i in range(len(order))], field)


def circle(names: list[str], field: Field) -> Step:
    radius = 0.49 * min(field.y[1] - field.y[0], field.x[1] - field.x[0])
    return _arc(names, sum(field.x) / 2, radius, [2 * math.pi * i / len(names) for i in range(len(names))], field)


def _arc(names: list[str], x: float, radius: float, angles: list[float], field: Field) -> Step:
    middle = sum(field.y) / 2
    return [["at", name, x - radius * math.sin(a), middle - radius * math.cos(a)] for name, a in zip(names, angles)]


def hanoi(names: list[str], field: Field) -> list[Step]:
    """The Tower of Hanoi: blocks, biggest first, go from the left to the right, and never a bigger one onto a smaller one."""
    x, middle = sum(field.x) / 2, sum(field.y) / 2
    towers: list[list[str]] = [list(names), [], []]

    def facts() -> Step:
        return [
            fact for peg, tower in enumerate(towers) if tower
            for fact in (["at", tower[0], x, middle + 110 * (peg - 1)], *(["on", upper, lower] for lower, upper in zip(tower, tower[1:])))
        ]

    steps = [facts()]

    def shift(count: int, start: int, end: int) -> None:
        if count:
            spare = 3 - start - end
            shift(count - 1, start, spare)
            towers[end].append(towers[start].pop())
            steps.append(facts())
            shift(count - 1, spare, end)

    shift(len(names), 0, 2)
    return steps
