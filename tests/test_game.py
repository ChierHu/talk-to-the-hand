"""Dealing the blocks: the physics engine throws two blocks apart if one is ever put inside the other."""

import asyncio
import json
import math
from pathlib import Path

from simon.game import Game
from simon.scene import Field

CONFIG = json.loads((Path(__file__).parent.parent / "machine-configs" / "mujoco.json").read_text())
NAMES = ["red", "yellow", "green", "blue"]
FIELD = Field()


class World:
    """Stands in for the simulator: knows where the blocks are and whether one was ever put inside another."""

    def __init__(self):
        props = next(c for c in CONFIG["components"] if c["name"] == "sim-world")["attributes"]["props"]
        self.start = {p["name"]: p["position"] for p in props if p["name"] in NAMES}
        self.at, self.clashes = dict(self.start), []

    async def do_command(self, command):
        if command["command"] == "reset":
            self.at = dict(self.start)
        elif command["command"] == "set_prop_pose":
            name, spot = command["prop"], command["position"]
            self.clashes += [f"{name} inside {other}" for other, (x, y, _) in self.at.items()
                             if other != name and math.hypot(x - spot[0], y - spot[1]) < FIELD.size / 1000 * math.sqrt(2)]
            self.at[name] = spot
        return {}


class Robot:
    lens_offset = 0.0

    async def jaws(self, percent):
        pass


def test_dealing_never_puts_one_block_inside_another():
    async def deal(seed):
        world = World()
        game = Game(Robot(), world, FIELD, NAMES)
        game.settled = lambda: asyncio.sleep(0)  # nothing to wait for
        await game.deal(seed)
        assert all(FIELD.inside(x * 1000, y * 1000, 1) for x, y, _ in world.at.values())
        return world.clashes

    clashes = {seed: found for seed in range(1000) if (found := asyncio.run(deal(seed)))}
    assert not clashes
