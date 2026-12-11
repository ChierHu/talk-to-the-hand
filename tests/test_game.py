"""Laying the table: the physics engine throws two things apart if one is ever put inside the other."""

import asyncio
import json
import math
from dataclasses import replace
from pathlib import Path

from hand.game import Game
from hand.scene import Field, off_table

CONFIG = json.loads((Path(__file__).parent.parent / "machine-configs" / "mujoco.json").read_text())
FIELD = Field()


class World:
    """Stands in for the simulator: knows where everything is and whether one thing was ever put inside another."""

    def __init__(self):
        props = next(c for c in CONFIG["components"] if c["name"] == "sim-world")["attributes"]["props"]
        self.start = {p["name"]: p["position"] for p in props if p["name"] in FIELD.kinds}
        self.at, self.clashes = dict(self.start), []

    async def do_command(self, command):
        if command["command"] == "reset":
            self.at = dict(self.start)
        elif command["command"] == "set_prop_pose":
            name, spot = command["prop"], command["position"]
            self.clashes += [f"{name} inside {other}" for other, (x, y, _) in self.at.items()
                             if other != name and math.hypot(x - spot[0], y - spot[1]) < FIELD.size / 1000 * math.sqrt(2)]
            self.at[name] = spot
        elif command["command"] == "get_prop_pose":
            return {"pose": {"position": self.at[command["prop"]], "orientation_wxyz": [1, 0, 0, 0]}}
        return {}


class Robot:
    lens_offset = 0.0

    async def jaws(self, percent):
        pass


def test_laying_the_table_never_puts_one_thing_inside_another():
    async def deal(seed):
        world = World()
        game = Game(Robot(), world, FIELD)
        game.settled = lambda: asyncio.sleep(0)  # nothing to wait for
        await game.deal(seed)
        assert all(FIELD.inside(x * 1000, y * 1000, 1) for name, (x, y, _) in world.at.items() if name in FIELD.kinds)
        return world.clashes

    clashes = {seed: found for seed in range(1000) if (found := asyncio.run(deal(seed)))}
    assert not clashes


def test_a_bare_table_is_laid_again():
    """Restarting the simulator can drop everything through the table."""
    async def restart():
        game = Game(Robot(), World(), FIELD)
        game.settled = lambda: asyncio.sleep(0)
        await game.deal(1)
        laid = await game.truth()
        assert not await game.ready()  # all's well: leave it alone
        assert await game.truth() == laid
        await game.put(replace(laid["red"], z=-500.0))
        assert await game.ready()
        assert not any(off_table(t, FIELD) for t in (await game.truth()).values())
    asyncio.run(restart())


def test_scanned_things_are_moved_by_their_scene_prop_name():
    """The mug comes from the things scene, whose props are called things/<name>."""
    async def deal():
        world = World()
        game = Game(Robot(), world, FIELD)
        game.settled = lambda: asyncio.sleep(0)
        await game.deal(1)
        return world.at, await game.truth()

    at, truth = asyncio.run(deal())
    assert "things/mug" in at and "mug" not in at
    assert all("/" not in name for name in truth)


class MadeUp(World):
    """A world where someone has just added a rubber duck."""

    async def do_command(self, command):
        if command["command"] == "measure":
            if command["prop"] != "duck":
                raise KeyError(command["prop"])
            return {"prop": "duck", "size_m": [0.07, 0.05, 0.06], "center_m": [0.6, 0.1, -0.01], "top_z_m": 0.02}
        return await super().do_command(command)


def test_a_thing_added_while_playing_can_be_met_and_judged():
    async def meet():
        world = MadeUp()
        game = Game(Robot(), world, FIELD)
        game.settled = lambda: asyncio.sleep(0)
        await game.deal(1)
        world.at["duck"] = [0.6, 0.1, -0.01]
        met = await game.meet("duck")
        return met, await game.truth()

    met, truth = asyncio.run(meet())
    assert met == {"name": "duck", "width": 50, "height": 60}
    assert truth["duck"].width == 50


def test_fetching_nothing_leaves_the_sentence_unknown():
    """So the robot says it doesn't know how, which is what the page looks for to hand the job to Astra."""
    class Looker(Robot):
        objects: list = []

        async def survey(self):
            return {}

    async def fetch():
        game = Game(Looker(), World(), FIELD)
        game.settled = lambda: asyncio.sleep(0)
        await game.deal(1)
        return await game.fetch("flip the blue cylinder", {})

    assert asyncio.run(fetch()) is None
