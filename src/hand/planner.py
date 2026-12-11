"""What to move next, and where to, so that the facts come true.

Ask again after every move with a fresh picture: the plan is only ever one move
long, so something that gets dropped, bumped or moved by hand is just the next thing
to fix.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from hand.errors import NoRoomError, NotSeenError
from hand.goals import SIDES, Fact, Step, check
from hand.scene import Field, Scene, above, boxed, in_box

GAP = 90.0  # mm between the middles of neighbours: room for the jaws
CROWDED = 78.0  # mm; closer than this and the jaws might hit the neighbour
TIGHT = 68.0  # mm; when there is no better spot
TOUCHING = 44.0  # mm; closer than this and the things themselves would


@dataclass(frozen=True)
class Move:
    thing: str
    x: float
    y: float
    z: float  # of the thing's middle
    yaw: float
    why: str


def next_move(step: Step, scene: Scene, before: Scene, field: Field) -> Move | None:
    """The next thing to do, or None when every fact holds."""
    for fact in sorted(step, key=lambda f: _rank(f, step)):
        if fact[0] in ("still", "held"):
            continue
        for name in (part for part in fact[1:3] if isinstance(part, str) and part != "table" and part not in field.boxes):
            if name not in scene:
                raise NotSeenError(f"I can't see the {name}")
        if not check(fact, scene, before, field)[0]:
            return _toward(fact, step, scene, field)
    return None


def _rank(fact: Fact, step: Step) -> float:
    """Lower things first: whatever something else will stand on."""
    if fact[0] == "on":
        depth, under = 1, fact[2]
        links = {f[1]: f[2] for f in step if f[0] == "on"}
        while under in links and depth <= len(links):
            depth, under = depth + 1, links[under]
        return depth
    if fact[0] == "at" and len(fact) > 4:
        return fact[4] / 1000
    return 0


def _toward(fact: Fact, step: Step, scene: Scene, field: Field) -> Move:
    kind, name, *rest = fact
    thing = scene[name]
    over = above(name, scene)
    if over:
        return _aside(over[0], step, scene, field, f"it's on top of {name}")
    if kind == "on" and rest[0] == "table":
        return _aside(name, step, scene, field, "it belongs on the table")
    if kind == "on":
        base = scene[rest[0]]
        if not base.flat:
            raise NoRoomError(f"nothing will stay on top of the {base.name}")
        over = above(base.name, scene)
        if over:
            return _aside(over[0], step, scene, field, f"{base.name} has to be clear")
        under = _under(base.name, scene)
        wanted = any(f[0] == "on" and f[1] == base.name and f[2] in under for f in step)
        if not wanted and any(n in f for n in under for f in step):
            return _aside(base.name, step, scene, field, f"{under[0]}, under it, is needed too")
        return Move(name, base.x, base.y, base.top + thing.height / 2, base.yaw, f"{name} goes on {base.name}")
    if kind == "in":
        box = field.boxes[rest[0]]
        full = sum(in_box(t, box, field) for t in scene.values())
        dx, dy = ((-1, -1), (1, 1), (1, -1), (-1, 1))[full % 4]
        x, y = box.x + dx * 0.18 * box.inside, box.y + dy * 0.18 * box.inside
        return Move(name, x, y, field.top + box.height + 20 + thing.height / 2, 0.0, f"{name} goes in the {rest[0]}")
    if kind in SIDES or kind == "next_to":
        return _beside(kind, name, rest[0], scene, field)
    x, y, *z = rest
    on_table = not z or z[0] - thing.height / 2 < field.top + 10
    placed = [f[1] for f in step if f[0] == "at" and check(f, scene, scene, field)[0]]  # neighbours that are where they should be
    for other in scene.values():
        too_close = TOUCHING if other.name in placed else CROWDED
        if other.name != name and on_table and math.hypot(other.x - x, other.y - y) < too_close:
            top = (above(other.name, scene) or [other.name])[0]
            return _aside(top, step, scene, field, f"it's where {name} should go")
    return Move(name, x, y, z[0] if z else field.top + thing.height / 2, 0.0, f"{name} goes to its mark")


def _under(name: str, scene: Scene) -> list[str]:
    """Everything a thing stands on."""
    return [other for other in scene if other != name and name in above(other, scene)]


def _free(x: float, y: float, scene: Scene, field: Field, ignore: tuple[str, ...] = (), gap: float = CROWDED) -> bool:
    return field.inside(x, y) and all(
        math.hypot(t.x - x, t.y - y) >= gap for t in scene.values() if t.name not in ignore and not boxed(t, field)
    )


def _aside(name: str, step: Step, scene: Scene, field: Field, why: str) -> Move:
    """To the nearest open spot on the table that nothing else is meant for."""
    marks = [(f[2], f[3]) for f in step if f[0] == "at" and f[1] != name]
    here = scene[name]
    for gap in (GAP, CROWDED, TIGHT):
        spots = [
            (x, y)
            for x in range(round(field.x[0]), round(field.x[1]) + 1, 20)
            for y in range(round(field.y[0]), round(field.y[1]) + 1, 20)
            if _free(x, y, scene, field, (name,), gap) and math.hypot(x - here.x, y - here.y) >= TIGHT
            and all(math.hypot(x - mx, y - my) >= min(gap, CROWDED) for mx, my in marks)
        ]
        if spots:
            x, y = min(spots, key=lambda spot: math.hypot(spot[0] - here.x, spot[1] - here.y))
            return Move(name, x, y, field.top + here.height / 2, 0.0, f"{name} goes aside: {why}")
    raise NoRoomError(f"there is no free spot on the table for {name}")


def _beside(kind: str, name: str, other: str, scene: Scene, field: Field) -> Move:
    """Next to `other`, on the asked side; if there's no room there, `other` moves somewhere that has room."""
    ways = [SIDES[kind]] if kind in SIDES else list(SIDES.values())
    anchor = scene[other]
    for way in ways:
        x, y = anchor.x + GAP * way[0], anchor.y + GAP * way[1]
        if _free(x, y, scene, field, (name, other)):
            return Move(name, x, y, field.top + scene[name].height / 2, anchor.yaw, f"{name} goes {kind.replace('_', ' ')} {other}")
    spots = [
        (x, y)
        for x in range(round(field.x[0]), round(field.x[1]) + 1, 20)
        for y in range(round(field.y[0]), round(field.y[1]) + 1, 20)
        if _free(x, y, scene, field, (other,)) and _free(x + GAP * ways[0][0], y + GAP * ways[0][1], scene, field, (name, other))
    ]
    over = above(other, scene)
    if over:
        return _aside(over[0], [], scene, field, f"{other} has to make room for {name}")
    if not spots:
        raise NoRoomError(f"there is no room {kind.replace('_', ' ')} {other} for {name}")
    x, y = min(spots, key=lambda spot: math.hypot(spot[0] - anchor.x, spot[1] - anchor.y))
    return Move(other, x, y, field.top + anchor.height / 2, 0.0, f"{other} makes room for {name}")
