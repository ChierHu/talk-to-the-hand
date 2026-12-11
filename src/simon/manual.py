"""What `help` answers: all a chatbot needs to work the robot without ever having seen it."""

from __future__ import annotations

from simon.goals import GESTURES
from simon.playbook import Playbook
from simon.scene import Field


def manual(names: list[str], field: Field, gremlins: dict[str, str], playbook: Playbook) -> dict:
    return {
        "what": "A simulated xArm 6 playing Simon Says with coloured blocks on a table. Say what it should do; physics decides whether it did.",
        "rules": "Pass the person's exact words in `say`. If they don't include 'Simon says', the robot must not move, and a round where nothing moves is a PASS.",
        "commands": {
            "reset": {"command": "reset"},
            "play": {"command": "run", "say": "Simon says put the red block on the blue one"},
            "play anything, by where the blocks should end up": {
                "command": "run", "say": "Simon says make a bridge",
                "goal": [["at", "red", 450, -45], ["at", "blue", 450, 5], ["at", "green", 450, -20, 48]],
            },
            "play anything, move by move": {
                "command": "run", "say": "Simon says knock red off blue",
                "moves": [["jaws", 0], ["reach", 360, -90, 100], ["reach", 360, -90, 50], ["reach", 540, -90, 50], ["reach", 540, -90, 200]],
            },
            "look": {"command": "look"},
            "result": {"command": "status"},
        },
        "goal": (
            "Plain sentences such as 'stack everything', 'line up blue, red and green', 'swap red and blue', 'tidy up' or 'take a bow' need no goal. "
            "For anything cleverer, work out where the blocks should end up and send it as `goal`: a list of facts that should all be true at the end, "
            "or a list of such lists to do one after the other. The robot works out the moves, clearing blocks out of the way as needed. "
            "Prefer this: physics then checks every fact, and if they all hold, the robot learns the sentence and needs no `goal` for it again."
        ),
        "learned": sorted(playbook.goals),
        "facts": {
            '["on", "red", "yellow"]': 'red stands on yellow; "table" works too',
            '["in", "red", "bin"]': "red is in the bin",
            '["left_of", "red", "blue"]': "also right_of, in_front_of, behind: as seen by overview-cam",
            '["next_to", "red", "blue"]': "they are neighbours",
            '["at", "red", 450, -100]': "red's middle is at x, y; add z for a block held up by others, such as a bridge",
            '["held", "red"]': "the gripper ends up holding red in the air",
            '["still", "red"]': "red has not been moved",
            '["wave"]': f"a gesture, as a step of its own: {', '.join(GESTURES)} (point_at takes a block)",
        },
        "moves": {
            "how": "For what a goal can't say, send `moves`, made in order; add a `goal` too and it is checked, and finished if need be, after them. `look` first.",
            '["pick", "red"]': "take hold of red and lift it",
            '["put", "blue"]': 'put it down on the blue block; "bin" works too',
            '["put", 450, -100]': "or on the table at x, y; add z for the block's middle, and yaw to turn it",
            '["reach", 450, -100, 60]': "fingertips to x, y, z (add yaw to turn the hand): up, over and down, or straight across if already at that z, which pushes whatever is there",
            '["jaws", 30]': "open the jaws that far, in percent; 0 makes a fist",
            '["wave"]': "or any other gesture",
        },
        "map": {
            "units": "mm; x grows away from the robot, towards overview-cam; y grows to the right as overview-cam sees it",
            "x": list(field.x), "y": list(field.y),
            "z": f"a block on the table has its middle at z = {field.z(0):.0f}; each level up adds {field.size:.0f}",
            "block_size": field.size, "keep_apart": "at least 45 side by side", "bin": [field.bin.x, field.bin.y],
        },
        "blocks": list(names),
        "gremlins": {"how": 'add "gremlin" to a run', **gremlins},
    }
