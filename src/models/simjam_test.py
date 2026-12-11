"""The simjam-test service: reset the scene, play a round, report the result.

    {"command": "reset"}                                 scatter everything (add "seed" to replay a table)
    {"command": "run"}                                   "Please build a traffic light"
    {"command": "run", "say": "Please take a bow"}       whatever you like
    {"command": "exam"}                                  a dozen jobs that robots get tested on, one after another
    {"command": "status"}                                the last result, or how the current round is going
    {"command": "look"}                                  what the robot sees, and where
    {"command": "eye"}                                   the same as a picture: a JPEG, in base64
    {"command": "meet", "prop": "duck"}                  get to know a prop someone added, so goals can name it
    {"command": "help"}                                  everything a person or a chatbot needs to know
"""

import asyncio
import base64
import os
import time
from pathlib import Path
from typing import ClassVar, Coroutine, Mapping, Optional, Sequence, Tuple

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
from hand.eye import mark
from hand.game import DEFAULT_ORDER, EXAM, GREMLINS, Game
from hand.manual import manual
from hand.playbook import Playbook
from hand.robot import Robot
from hand.scene import KINDS, Field, Kind, in_box, rests_on

LOGGER = getLogger(__name__)

# The resources a machine has to have, and what they are called unless the config says otherwise.
NEEDS = {"world": (GenericComponent, "sim-world"), "arm": (Arm, "arm"), "gripper": (Gripper, "gripper"), "camera": (Camera, "wrist-cam")}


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
        """Play a round, time it, and keep the result for `status`."""
        return await self._one_at_a_time(self._round(command))

    async def exam(self, seed: float = 1) -> dict:
        """Every job in EXAM, each on a table of its own."""
        return await self._one_at_a_time(self._exam(int(seed)))

    async def _one_at_a_time(self, work: Coroutine) -> dict:
        """Do it as a task of its own, so that the robot finishes even if whoever asked hangs up."""
        if self.task is not None and not self.task.done():
            work.close()
            raise BusyError("I'm in the middle of a round. Ask for `status`, or `reset` to stop.")
        self.task = asyncio.create_task(work)
        await asyncio.wait([self.task])
        if self.task.cancelled():
            return {"passed": False, "summary": "FAIL: stopped by a reset", "metrics": {}}
        return self.task.result()

    async def _exam(self, seed: int) -> dict:
        start, marks = time.monotonic(), []
        for i, (job, say) in enumerate(EXAM):
            await self.game.deal(seed + i)
            result = await self._round({"say": say})
            marks.append({"job": job, "say": say, "passed": result["passed"], "run_time_s": result["metrics"]["run_time_s"], "why": result["summary"]})
        good = sum(mark["passed"] for mark in marks)
        passed = good == len(marks)
        failed = "".join(f"; not {mark['say']!r}" for mark in marks if not mark["passed"])
        self.last_result = {
            "passed": passed, "summary": f"{'PASS' if passed else 'FAIL'}: {good} out of {len(marks)}{failed}",
            "metrics": {"run_time_s": round(time.monotonic() - start, 2), "jobs": len(marks), "jobs_passed": good}, "exam": marks,
        }
        return self.last_result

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
        scene, field = await self.game.robot.survey(), self.game.field
        return {
            "things": {
                t.name: {"x": round(t.x), "y": round(t.y), "z": round(t.z), "top": round(t.top)}
                | {"in": box for box, where in field.boxes.items() if in_box(t, where, field)}
                | {"on": other.name for other in scene.values() if rests_on(t, other)}
                for t in scene.values()
            },
            "not_seen": [name for name in self.game.names if name not in scene],
            "objects": [
                {"what": t.name, "x": round(t.x), "y": round(t.y), "top": round(t.top), "width": round(t.width), "height": round(t.height)}
                for t in self.game.robot.objects
            ],
        }

    async def eye(self) -> dict:
        """The last look through the wrist camera, with everything the robot made out marked on it."""
        robot = self.game.robot
        if robot.sight is None:
            if self.task is None or self.task.done():
                await self.game.ready()
            await robot.see()
        return {"picture": base64.b64encode(mark(robot.sight, self.game.field, self.game.plan)).decode()}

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
        if cmd == "exam":
            return await self.exam(command.get("seed", 1))
        if cmd == "status":
            return await self.status()
        if cmd == "look":
            return await self.look()
        if cmd == "eye":
            return await self.eye()
        if cmd == "meet":
            return await self.game.meet(command["prop"])
        if cmd == "help":
            return manual(self.game.field, GREMLINS, self.game.playbook) | {
                "clutter": {name: {"width": w, "height": h} for name, (w, h) in self.game.clutter.items() if name in self.game.out},
                "clutter_note": "Everyday things put out on this table at random. The robot has never seen them: find them in look's objects and the picture, pick them by x, y. Their names are for goals the referee checks.",
            }
        raise ValueError(f"Unknown command {cmd!r}. Use reset, run, exam, status, look, eye, meet or help.")
