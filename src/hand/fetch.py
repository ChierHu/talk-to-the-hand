"""Fetching things the robot was never taught, without a big model: it knows their names and sizes, and finds them by size.

Pure: what was said, the sizes of the things put out, what the robot saw, and what it knows, in; moves and a goal out.
"""

import itertools
import math
import re

from hand.scene import Thing

BOXES = ("basket", "bin")
ALIASES = {"cup": "mug", "coffee cup": "mug", "water bottle": "water-bottle", "bottle": "water-bottle", "trash": "bin", "box": "bin"}
INTO = r"\b(?:in|into|inside|on|onto|on top of)\b"


def _mentions(text: str, names: list[str]) -> list[tuple[int, str]]:
    """Every name said, in order, by where it was said."""
    found = []
    for word, name in [*ALIASES.items(), *((n.replace("-", " "), n) for n in names), *((n, n) for n in names)]:
        for m in re.finditer(rf"\b{re.escape(word)}s?\b", text):
            if not any(a <= m.start() < b for a, b, _ in found):
                found.append((m.start(), m.end(), name))
    return [(start, name) for start, _, name in sorted(found)]


def match_by_size(clutter: dict[str, tuple[int, int]], seen: list[Thing], known: dict[str, Thing]) -> dict[str, Thing]:
    """Which of the things seen is which, going by size alone, leaving out what the robot already knows."""
    strangers = [o for o in seen if all(math.hypot(o.x - k.x, o.y - k.y) > 30 for k in known.values())]
    names = list(clutter)
    best, cost = {}, math.inf
    for chosen in itertools.permutations(strangers, min(len(names), len(strangers))):
        c = sum(abs(o.height - clutter[n][1]) + 0.5 * abs(o.width - clutter[n][0]) for n, o in zip(names, chosen))
        if c < cost:
            best, cost = dict(zip(names, chosen)), c
    return best


def plan_fetch(said: str, clutter: dict[str, tuple[int, int]], seen: list[Thing], known: dict[str, Thing], top: float = -12.0) -> tuple[list, list] | None:
    """Moves and a goal for 'put A in/on B', where A or B is something the robot was never taught; None if that isn't what was said."""
    text = said.lower()
    split = re.search(INTO, text)
    if split is None:
        return None
    where = {**known, **match_by_size(clutter, seen, known)}
    before = [n for at, n in _mentions(text[: split.start()], [*where, *BOXES]) if n in where]
    after = [n for at, n in _mentions(text[split.end():], [*where, *BOXES])]
    if not before or not after or not (set(clutter) & {before[0], after[0]}):
        return None
    thing, place = where[before[0]], after[0]
    pick = ["pick", round(thing.x), round(thing.y)]
    if place in BOXES:
        return [pick, ["put", place]], [["in", before[0], place]]
    if place not in where:
        return None
    to = where[place]
    over = round(top + to.height + thing.height / 2 + 8)  # let go just above it, so it drops in or sits on top
    return [pick, ["put", round(to.x), round(to.y), over]], [["at", before[0], round(to.x), round(to.y)]]
