"""The simjam-test service: reset the scene, play a round, report the result.

    {"command": "reset"}                                 scatter everything (add "seed" to replay a table)
    {"command": "run"}                                   "Please build a traffic light"
    {"command": "run", "say": "Please take a bow"}       whatever you like
    {"command": "status"}                                the last result, or how the current round is going
    {"command": "look"}                                  what the robot sees, and where
    {"command": "help"}                                  everything a person or a chatbot needs to know
"""

import asyncio
import os
import time
from pathlib import Path
from typing import ClassVar, Mapping, Optional, Sequence, Tuple

from typing_extensions import Self
from viam.components.arm import Arm
from viam.components.camera import Camera
from viam.components.generic import Generic as GenericComponent
from viam.components.gripper import Gripper
from viam.logging import getLogger
from viam.proto.app.robot import ComponentConfig
from viam.proto.common import ResourceName
from viam.resource.base import ResourceBase
from viam.resource.easy_resource import EasyResource
from viam.resource.types import Model, ModelFamily
from viam.services.generic import Generic
from viam.services.motion import Motion
from viam.utils import ValueTypes, struct_to_dict

from hand.errors import BusyError, HandError
from hand.game import DEFAULT_ORDER, GREMLINS, Game
from hand.manual import manual
from hand.playbook import Playbook
from hand.robot import Robot
from hand.scene import KINDS, Field, Kind, in_box, rests_on

LOGGER = getLogger(__name__)

# The resources a machine has to have, and what they are called unless the config says otherwise.
NEEDS = {"world": (GenericComponent, "sim-world"), "arm": (Arm, "arm"), "gripper": (Gripper, "gripper"), "camera": (Camera, "cam")}


class SimJamTest(Generic, EasyResource):
    MODEL: ClassVar[Model] = Model(ModelFamily("hackathons", "talk-to-the-hand"), "simjam-test")

    game: Game
    last_result: Optional[dict] = None
    task: Optional[asyncio.Task] = None

    @classmethod
    def new(cls, config: ComponentConfig, dependencies: Mapping[ResourceName, ResourceBase]) -> Self:
        resource = super().new(config, dependencies)
        resource.reconfigure(config, dependencies)
        return resource

    @classmethod
    def validate_config(cls, config: ComponentConfig) -> Tuple[Sequence[str], Sequence[str]]:
        """The resources this service depends on; viam-server starts them first."""
        attrs = struct_to_dict(config.attributes)
        names = [str(attrs.get(key, default)) for key, (_, default) in NEEDS.items()]
        return [*names, str(Motion.get_resource_name("builtin"))], []

    def reconfigure(self, config: ComponentConfig, dependencies: Mapping[ResourceName, ResourceBase]) -> None:
        attrs = struct_to_dict(config.attributes)
        found = {key: dependencies[kind.get_resource_name(str(attrs.get(key, default)))] for key, (kind, default) in NEEDS.items()}
        motion = dependencies[Motion.get_resource_name("builtin")]
        kinds = {str(name): Kind(**kind) for name, kind in attrs["things"].items()} if "things" in attrs else KINDS
        robot = Robot(found["arm"], found["gripper"], found["camera"], motion, Field(kinds=kinds))
        learned = Path(os.environ["VIAM_MODULE_DATA"]) / "learned.json" if "VIAM_MODULE_DATA" in os.environ else None
        self.game = Game(robot, found["world"], robot.field, Playbook(learned))

    async def reset(self, seed: Optional[float] = None) -> dict:
        """Put the scene back to its starting state: arm home, everything scattered."""
        if self.task is not None and not self.task.done():
            self.task.cancel()
            await asyncio.wait([self.task])
            await self.game.robot.arm.stop()
        self.last_result = None
        return {"reset": True, "seed": await self.game.deal(seed)}

    async def run(self, command: Mapping[str, ValueTypes]) -> dict:
        """Play a round, time it, and keep the result for `status`.

        The round is its own task, so the robot finishes it even if whoever asked hangs up.
        """
        if self.task is not None and not self.task.done():
            raise BusyError("I'm in the middle of a round. Ask for `status`, or `reset` to stop.")
        self.task = asyncio.create_task(self._round(command))
        await asyncio.wait([self.task])
        if self.task.cancelled():
            return {"passed": False, "summary": "FAIL: stopped by a reset", "metrics": {}}
        return self.task.result()

    async def _round(self, command: Mapping[str, ValueTypes]) -> dict:
        start, sim_start = time.monotonic(), await self._sim_time()
        game = self.game
        try:
            result = await game.round(str(command.get("say", DEFAULT_ORDER)), command.get("goal"), command.get("gremlin"), command.get("moves"))
        except HandError as e:
            result = {"passed": False, "summary": f"FAIL: {e}", "metrics": {"moves": game.moves, "misses": game.misses}, "diary": list(game.diary)}
        except Exception as e:
            LOGGER.exception("round failed")
            result = {"passed": False, "summary": f"FAIL: {type(e).__name__}: {e}", "metrics": {}, "diary": list(game.diary)}
        result["metrics"]["run_time_s"] = round(time.monotonic() - start, 2)
        result["metrics"]["sim_time_s"] = round(await self._sim_time() - sim_start, 2)
        if game.seed is not None:
            result["metrics"]["seed"] = game.seed
        self.last_result = result
        return result

    async def _sim_time(self) -> float:
        return (await self.game.world.do_command({"command": "status"}))["sim_time"]

    async def status(self) -> dict:
        """The result of the last run, or the diary of the one under way."""
        if self.task is not None and not self.task.done():
            return {"running": True, "passed": None, "summary": self.game.diary[-1] if self.game.diary else "starting", "diary": list(self.game.diary)}
        return self.last_result or {"passed": None, "summary": "no run yet", "metrics": {}}

    async def look(self) -> dict:
        """What the robot sees, for a chatbot to plan with."""
        scene, field = await self.game.robot.look(), self.game.field
        return {
            "things": {
                t.name: {"x": round(t.x), "y": round(t.y), "z": round(t.z), "top": round(t.top)}
                | {"in": box for box, where in field.boxes.items() if in_box(t, where, field)}
                | {"on": other.name for other in scene.values() if rests_on(t, other)}
                for t in scene.values()
            },
            "not_seen": [name for name in self.game.names if name not in scene],
        }

    async def do_command(
        self,
        command: Mapping[str, ValueTypes],
        *,
        timeout: Optional[float] = None,
        **kwargs,
    ) -> Mapping[str, ValueTypes]:
        cmd = command.get("command", "run" if "say" in command or "goal" in command else None)
        if cmd == "reset":
            return await self.reset(command.get("seed"))
        if cmd == "run":
            return await self.run(command)
        if cmd == "status":
            return await self.status()
        if cmd == "look":
            return await self.look()
        if cmd == "help":
            return manual(self.game.field, GREMLINS, self.game.playbook)
        raise ValueError(f"Unknown command {cmd!r}. Use reset, run, status, look or help.")
