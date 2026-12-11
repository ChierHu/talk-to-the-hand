"""What `help` answers: all a chatbot needs to work the robot without ever having seen it."""

from __future__ import annotations

from hand.goals import GESTURES
from hand.playbook import Playbook
from hand.scene import Field


def manual(field: Field, gremlins: dict[str, str], playbook: Playbook) -> dict:
    return {
        "what": "A simulated xArm 6 at a table full of things. Say what it should do; physics decides whether it did.",
        "rules": "Pass the person's exact words in `say`. If they don't say please, in any language, the robot must not move: that's the joke, and a round where nothing moves is a PASS. Never add a please they didn't say.",
        "commands": {
            "reset": {"command": "reset"},
            "play": {"command": "run", "say": "Please put the fruit in the basket and the soda in the bin"},
            "play anything, by where things should end up": {
                "command": "run", "say": "Please make a bridge",
                "goal": [["at", "red", 450, -45], ["at", "blue", 450, 5], ["at", "green", 450, -20, 48]],
            },
            "play anything, move by move": {
                "command": "run", "say": "Please knock red off blue",
                "moves": [["jaws", 0], ["reach", 360, -90, 100], ["reach", 360, -90, 50], ["reach", 540, -90, 50], ["reach", 540, -90, 200]],
            },
            "look": {"command": "look"},
            "result": {"command": "status"},
            "a dozen jobs at once, with a score": {"command": "exam"},
        },
        "goal": (
            "Plain sentences such as 'stack the blocks', 'line up blue, red and green', 'swap the orange and the soda', 'tidy up', 'make a smiley face', 'solve the Tower of Hanoi' or 'take a bow' need no goal. "
            "For anything cleverer, `look`, work out where things should end up and send it as `goal`: a list of facts that should all be true at the end, "
            "or a list of such lists to do one after the other. The robot works out the moves, clearing things out of the way as needed. "
            "Prefer this: physics then checks every fact, and if they all hold, the robot learns the sentence and needs no `goal` for it again."
        ),
        "learned": sorted(playbook.goals),
        "facts": {
            '["on", "red", "yellow"]': 'red stands on yellow; "table" works too. Only flat things can have something on top',
            '["in", "orange", "basket"]': f"it's in one of the boxes: {', '.join(field.boxes)}",
            '["left_of", "red", "soda"]': "also right_of, in_front_of, behind: as seen by overview-cam",
            '["next_to", "red", "plum"]': "they are neighbours",
            '["at", "donut", 450, -100]': "its middle is at x, y; add z for a block held up by others, such as a bridge",
            '["held", "plum"]': "the gripper ends up holding it in the air",
            '["still", "red"]': "it has not been moved",
            '["wave"]': f"a gesture, as a step of its own: {', '.join(GESTURES)} (point_at takes a thing)",
        },
        "moves": {
            "how": "For what a goal can't say, send `moves`, made in order; add a `goal` too and it is checked, and finished if need be, after them. `look` first.",
            '["pick", "plum"]': "take hold of it and lift it",
            '["pick", 450, -100]': "take hold of whatever stands there, known or not: `look` lists everything on the table as `objects`, by colour, with its size",
            '["put", "blue"]': f"put it down on the blue block; {' and '.join(field.boxes)} work too",
            '["put", 450, -100]': "or on the table at x, y; add z for its middle, and yaw to turn it",
            '["reach", 450, -100, 60]': "fingertips to x, y, z (add yaw to turn the hand): up, over and down, or straight across if already at that z, which pushes whatever is there",
            '["jaws", 30]': "open the jaws that far, in percent; 0 makes a fist",
            '["wave"]': "or any other gesture",
        },
        "things": {
            name: {"group": kind.group, "colour": kind.colour, "width": kind.width, "height": kind.height, "flat_top": kind.flat}
            for name, kind in field.kinds.items()
        },
        "map": {
            "units": "mm; x grows away from the robot, towards overview-cam; y grows to the right as overview-cam sees it",
            "x": list(field.x), "y": list(field.y), "z": f"the table top is at {field.top:.0f}",
            "keep_apart": "at least 90 between the middles of neighbours, or 45 for blocks that should stand side by side",
            **{name: [box.x, box.y] for name, box in field.boxes.items()},
        },
        "gremlins": {"how": 'add "gremlin" to a run', **gremlins},
    }
