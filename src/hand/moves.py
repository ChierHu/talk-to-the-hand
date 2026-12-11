"""Moves a chatbot can make for itself, when "what should be where" isn't enough to say what it wants.

    ["pick", "red"]               take hold of the red block and lift it
    ["pick", 450, -100]           ... or of whatever stands there, known or not (`look` lists everything as `objects`)
    ["put", "blue"]               put it down on the blue block; "bin" and "basket" work too
    ["put", 450, -100]            ... or on the table at x, y; add z for its middle, and yaw to turn it
    ["reach", 450, -100, 60]      take the fingertips to x, y, z; add yaw to turn the hand. At the same height
                                  they go straight there, which is how to push things and knock them down
    ["jaws", 30]                  open the jaws that far, in percent
    ["wave"]                      or any other gesture
"""

from __future__ import annotations

from hand.errors import BadGoalError
from hand.goals import GESTURES, read_fact
from hand.scene import Field

MOVES = ("pick", "put", "reach", "jaws")


def read_moves(raw: list, names: list[str], field: Field) -> list[list]:
    """The moves in the JSON a chatbot sent."""
    if not isinstance(raw, list) or not raw:
        raise BadGoalError(f'moves are a list such as [["pick", "red"], ["put", "blue"]], not {raw!r}')
    return [read_move(move, names, field) for move in ([raw] if isinstance(raw[0], str) else raw)]


def read_move(raw: list, names: list[str], field: Field) -> list:
    if not isinstance(raw, list) or not raw:
        raise BadGoalError(f'a move is a list such as ["pick", "red"], not {raw!r}')
    kind, *rest = raw
    if kind in GESTURES:
        return read_fact(raw, names)
    if kind not in MOVES:
        raise BadGoalError(f"I can't {kind!r}; I can {', '.join([*MOVES, *GESTURES])}")
    if kind == "pick" and len(rest) == 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in rest):
        return ["pick", float(rest[0]), float(rest[1])]
    if kind == "pick" or (kind == "put" and rest and isinstance(rest[0], str)):
        if len(rest) != 1 or rest[0] not in (names if kind == "pick" else [*names, *field.boxes]):
            raise BadGoalError(f"{raw!r}: there is no such thing; there are {', '.join(names)}")
        return list(raw)
    least, most = {"put": (2, 4), "reach": (3, 4), "jaws": (1, 1)}[kind]
    if not least <= len(rest) <= most or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in rest):
        raise BadGoalError(f"{raw!r}: {kind} takes {least}{f' to {most}' if most > least else ''} numbers")
    if kind != "jaws" and len(rest) > 2 and rest[2] < field.top + 5:
        raise BadGoalError(f"{raw!r} goes through the table, whose top is at z = {field.top:.0f}")
    return [kind, *(float(v) for v in rest)]
