"""What `help` answers: all a chatbot needs to work the robot without ever having seen it."""

from __future__ import annotations

from simon.goals import GESTURES
from simon.scene import Field


def manual(names: list[str], field: Field, gremlins: dict[str, str]) -> dict:
    return {
        "what": "A simulated xArm 6 playing Simon Says with coloured blocks on a table. Say what it should do; physics decides whether it did.",
        "rules": "Pass the person's exact words in `say`. If they don't include 'Simon says', the robot must not move, and a round where nothing moves is a PASS.",
        "commands": {
            "reset": {"command": "reset"},
            "play": {"command": "run", "say": "Simon says put the red block on the blue one"},
            "play anything": {
                "command": "run", "say": "Simon says make a bridge",
                "goal": [["at", "red", 450, -45], ["at", "blue", 450, 5], ["at", "green", 450, -20, 48]],
            },
            "look": {"command": "look"},
            "result": {"command": "status"},
        },
        "goal": (
            "Plain sentences such as 'stack everything', 'line up blue, red and green', 'swap red and blue', 'tidy up' or 'take a bow' need no goal. "
            "For anything cleverer, work out where the blocks should end up and send it as `goal`: a list of facts that should all be true at the end, "
            "or a list of such lists to do one after the other. The robot works out the moves, clearing blocks out of the way as needed."
        ),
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
        "map": {
            "units": "mm; x grows away from the robot, towards overview-cam; y grows to the right as overview-cam sees it",
            "x": list(field.x), "y": list(field.y),
            "z": f"a block on the table has its middle at z = {field.z(0):.0f}; each level up adds {field.size:.0f}",
            "block_size": field.size, "keep_apart": "at least 45 side by side", "bin": [field.bin.x, field.bin.y],
        },
        "blocks": list(names),
        "gremlins": {"how": 'add "gremlin" to a run', **gremlins},
    }
