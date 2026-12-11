"""What a sentence asks for: facts about the things on the table that are either true or not.

A fact is a list, so it travels as JSON and a chatbot can write one:

    ["on", "red", "yellow"]         red stands on yellow ("table" works too)
    ["in", "red", "bin"]            red is in the bin (or the "basket")
    ["left_of", "red", "blue"]      also right_of, in_front_of, behind: as seen by overview-cam
    ["next_to", "red", "blue"]      they are neighbours
    ["at", "red", 450, -100]        red is at x, y (mm); add a z for the middle of a block up in the air
    ["held", "red"]                 the gripper is holding red up
    ["still", "red"]                red is where it was when the round started

A step is a list of facts that have to be true together, or one gesture such as ["wave"].
"""

from __future__ import annotations

import math

from hand.errors import BadGoalError
from hand.scene import BOXES, Field, Scene, Thing, apart, in_box, on_table, rests_on

Fact = list
Step = list[Fact]

SIDES = {"left_of": (0, -1), "right_of": (0, 1), "in_front_of": (1, 0), "behind": (-1, 0)}
GESTURES = ("wave", "nod", "shake", "bow", "dance", "point_at")
NEAR = 25.0  # mm; how far from the mark still counts as there
MOVED = 5.0  # mm; less than this is a wobble, not a move

_ARGUMENTS = {"on": 2, "in": 2, "next_to": 2, "held": 1, "still": 1, "at": 3, **dict.fromkeys(SIDES, 2)}


def read_goal(raw: list, names: list[str]) -> list[Step]:
    """Steps from the JSON a chatbot sent: one step (a list of facts) or a list of steps."""
    if not isinstance(raw, list) or not raw:
        raise BadGoalError(f"a goal is a list of facts such as [\"on\", \"red\", \"yellow\"], not {raw!r}")
    if isinstance(raw[0], str):
        raw = [raw]
    steps = [raw] if isinstance(raw[0], list) and raw[0] and isinstance(raw[0][0], str) else raw
    return [[read_fact(fact, names) for fact in step] for step in steps]


def read_fact(raw: list, names: list[str]) -> Fact:
    if not isinstance(raw, list) or not raw:
        raise BadGoalError(f"a fact is a list such as [\"on\", \"red\", \"yellow\"], not {raw!r}")
    kind, *rest = raw
    if kind in GESTURES:
        if kind == "point_at":
            _known(rest[0] if rest else None, names)
        return [kind, *rest]
    if kind not in _ARGUMENTS:
        raise BadGoalError(f"I don't know the fact {kind!r}; I know {', '.join([*_ARGUMENTS, *GESTURES])}")
    if len(rest) < _ARGUMENTS[kind]:
        raise BadGoalError(f"{raw!r} is missing something")
    _known(rest[0], names)
    if kind == "at":
        return [kind, rest[0], *(float(v) for v in rest[1:4])]
    if kind == "in" and rest[1] not in BOXES:
        raise BadGoalError(f"things go in {' or '.join(BOXES)}, not in {rest[1]!r}")
    if kind in SIDES or kind == "next_to" or (kind == "on" and rest[1] != "table"):
        _known(rest[1], names)
        if rest[0] == rest[1]:
            raise BadGoalError(f"{rest[0]} can't be {kind} itself")
    return list(raw)


def _known(name: object, names: list[str]) -> None:
    if name not in names:
        raise BadGoalError(f"there is no {name!r} on the table; there are {', '.join(names)}")


def is_gesture(step: Step) -> bool:
    return bool(step) and step[0][0] in GESTURES


def check(fact: Fact, now: Scene, before: Scene, field: Field, held: str | None = None) -> tuple[bool, str]:
    """Is the fact true? And the evidence, in words."""
    kind, name, *rest = fact
    thing = now[name]
    if kind == "held":
        return held == name, f"{name} is {'in the gripper' if held == name else 'not in the gripper'}"
    if kind == "still":
        moved = math.dist((thing.x, thing.y, thing.z), (before[name].x, before[name].y, before[name].z))
        return moved < MOVED, f"{name} moved {moved:.1f} mm"
    if kind == "in":
        ok = in_box(thing, field.boxes[rest[0]], field)
        return ok, f"{name} is {'in' if ok else 'not in'} the {rest[0]}"
    if kind == "at":
        off = math.hypot(thing.x - rest[0], thing.y - rest[1])
        ok = off < NEAR and (len(rest) < 3 or abs(thing.z - rest[2]) < field.size / 4)
        return ok, f"{name} is {off:.0f} mm from its mark"
    if kind == "on" and rest[0] == "table":
        ok = on_table(thing, field)
        return ok, f"{name} is {'on' if ok else 'not on'} the table"
    other = now[rest[0]]
    far = apart(thing, other)
    if kind == "on":
        ok = rests_on(thing, other)
        return ok, f"{name} is on {other.name}, {far:.1f} mm off centre" if ok else f"{name} is not on {other.name}"
    if kind == "next_to":
        ok = 0.75 * field.size < far < 3.25 * field.size
        return ok, f"{name} and {other.name} are {far:.0f} mm apart"
    along = (thing.x - other.x) * SIDES[kind][0] + (thing.y - other.y) * SIDES[kind][1]
    ok = along > 0.5 * field.size and along > far * 0.7
    words = kind.replace("_", " ")
    return ok, f"{name} is {'' if ok else 'not '}{words} {other.name}"


def judge(step: Step, now: Scene, before: Scene, field: Field, held: str | None = None) -> list[dict]:
    """Every fact of a step, with a verdict."""
    out = []
    for fact in step:
        ok, why = check(fact, now, before, field, held)
        out.append({"fact": " ".join(str(part) for part in fact), "ok": ok, "why": why})
    return out


def worst_move(now: Scene, before: Scene) -> tuple[str, float]:
    """The thing that moved most, and how far."""

    def moved(name: str) -> float:
        a: Thing = now[name]
        b: Thing = before[name]
        return math.dist((a.x, a.y, a.z), (b.x, b.y, b.z))

    name = max(now, key=moved)
    return name, moved(name)
