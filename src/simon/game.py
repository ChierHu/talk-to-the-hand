"""One round of Simon Says: hear it, look, do it, then let physics say whether it worked.

The robot only knows what its wrist camera shows. The referee only knows what the
physics engine says. Neither asks the other.
"""

from __future__ import annotations

import asyncio
import math
import random
from dataclasses import replace

from viam.components.generic import Generic
from viam.logging import getLogger

from simon.errors import BlockNotSeenError, GaveUpError, GraspFailedError, UnknownSentenceError
from simon.gestures import GESTURE_POSES
from simon.goals import Step, is_gesture, judge, read_goal, worst_move
from simon.kinematics import Tip, square_yaw, tip_at
from simon.language import simon_said, understand, wants_nothing
from simon.moves import read_moves
from simon.planner import next_move
from simon.playbook import Playbook
from simon.robot import OPEN, Robot
from simon.scene import Block, Field, Scene, off_table

LOGGER = getLogger(__name__)

DEFAULT_ORDER = "Simon says build a traffic light"
GREMLINS = {
    "bump": "slides a block away just as the robot reaches for it: it should notice, and still get there",
    "thief": "takes a block away while the robot is congratulating itself: the referee should notice, and fail it",
    "blind": "knocks the camera 29 mm out of place, as on our real arm: it should struggle, and may fail",
}
BLIND_MM = 29.3  # how far off our real arm's camera calibration turned out to be
ASIDE = (700.0, -120.0)  # where blocks wait, out of everyone's way, while the table is dealt
STILL = 2.0  # mm; nothing is ever more still than this
MAX_MISSES = 4


class Game:
    def __init__(self, robot: Robot, world: Generic, field: Field, names: list[str], playbook: Playbook | None = None):
        self.robot, self.world, self.field, self.names = robot, world, field, names
        self.playbook = playbook or Playbook()
        self.diary: list[str] = []  # what the robot has been up to this round
        self.moves = self.misses = 0
        self.seed: int | None = None
        self.gremlin: str | None = None
        self.came_from: Block | None = None  # where the block in the gripper stood

    def note(self, text: str) -> None:
        LOGGER.info(text)
        self.diary.append(text)

    # The physics engine's side

    async def truth(self) -> Scene:
        """Where every block really is."""
        out: Scene = {}
        for name in self.names:
            pose = (await self.world.do_command({"command": "get_prop_pose", "prop": name}))["pose"]
            x, y, z = (1000 * v for v in pose["position"])
            w, _, _, k = pose["orientation_wxyz"]
            out[name] = Block(name, x, y, z, math.degrees(2 * math.atan2(k, w)))
        return out

    async def put(self, block: Block) -> None:
        """Have the physics engine move a block."""
        half = math.radians(block.yaw) / 2
        await self.world.do_command({
            "command": "set_prop_pose", "prop": block.name, "position": [block.x / 1000, block.y / 1000, block.z / 1000 + 0.001],
            "orientation_wxyz": [math.cos(half), 0.0, 0.0, math.sin(half)],
        })

    async def settled(self) -> Scene:
        """Where every block is once they have all stopped moving."""
        last = await self.truth()
        for _ in range(12):
            await asyncio.sleep(0.3)
            now = await self.truth()
            if worst_move(now, last)[1] < 0.3:
                return now
            last = now
        return last

    async def deal(self, seed: int | None = None) -> int:
        """Put everything back and scatter the blocks; the same seed always gives the same table."""
        self.seed = random.randrange(10_000) if seed is None else int(seed)
        self.diary.clear()
        self.robot.lens_offset, self.came_from = 0.0, None
        await self.world.do_command({"command": "reset"})
        table = scatter(self.seed, self.names, self.field)
        for i, block in enumerate(table.values()):  # clear the table first, or a block might be put inside one that has yet to move
            await self.put(replace(block, x=ASIDE[0], y=ASIDE[1] + 2 * self.field.size * i))
        for block in table.values():
            await self.put(block)
        await self.robot.jaws(OPEN)
        await self.settled()
        return self.seed

    # A round

    async def round(
        self, said: str = DEFAULT_ORDER, goal: list | None = None, gremlin: str | None = None, moves: list | None = None,
    ) -> dict:
        """Play a round: what was said, plus what a chatbot made of it, if one is playing.

        `moves` are made one by one; then whatever of `goal` isn't true yet is made true.
        """
        self.diary.clear()
        self.moves = self.misses = 0
        self.gremlin = gremlin
        self.robot.lens_offset = BLIND_MM if gremlin == "blind" else 0.0
        before = await self.truth()
        if not simon_said(said) or (goal is None and moves is None and wants_nothing(said)):
            return await self.hold_still(said, before)
        planned = read_moves(moves, self.names, self.field) if moves is not None else []
        steps = read_goal(goal, self.names) if goal is not None else []
        await self.put_down()
        self.note(f"Heard {said!r}")
        if not planned and not steps:
            steps = self.meaning(said, await self.robot.look())
        checks: list[dict] = []
        for move in planned:
            await self.make_move(move)
        if planned:
            checks.append({"fact": "moves", "ok": True, "why": f"made all {len(planned)} moves"})
        for step in steps:
            checks += await self.perform(step, before)
        now = await self.settled()
        checks += [{"fact": f"{b.name} off the table", "ok": False, "why": f"{b.name} fell off the table"} for b in now.values() if off_table(b, self.field)]
        result = self.verdict(said, checks)
        if result["passed"] and goal is not None and not planned:
            self.playbook.learn(said, goal)
        return result

    def meaning(self, said: str, scene: Scene) -> list[Step]:
        """What a sentence asks for, as the robot understands it or else as a chatbot once explained it."""
        try:
            return understand(said, scene, self.field, self.names).steps
        except UnknownSentenceError:
            if said not in self.playbook:
                raise
            return read_goal(self.playbook.goal_for(said), self.names)

    async def hold_still(self, said: str, before: Scene) -> dict:
        """Simon didn't say, or said not to move."""
        joints = await self.robot.joints()
        self.note("Simon didn't say, so I'm not moving" if not simon_said(said) else "Not moving")
        await asyncio.sleep(1.5)
        name, far = worst_move(await self.truth(), before)
        turned = max(abs(a - b) for a, b in zip(await self.robot.joints(), joints))
        return self.verdict(said, [
            {"fact": "arm still", "ok": turned < 0.5, "why": f"the arm moved {turned:.1f} degrees"},
            {"fact": "blocks still", "ok": far < STILL, "why": f"no block moved more than {far:.1f} mm" if far < STILL else f"{name} moved {far:.0f} mm"},
        ])

    async def perform(self, step: Step, before: Scene) -> list[dict]:
        """Do one step, then have the referee check it."""
        if is_gesture(step):
            return await self.gesture(step)
        await self.make_true(step, before)
        if self.gremlin == "thief":
            self.gremlin = None
            loot = (await self.truth())[step[-1][1]]
            await self.put(replace(loot, x=ASIDE[0], y=ASIDE[1], z=self.field.z(0)))
        for fact in step:
            if fact[0] == "held":
                scene = await self.robot.look()
                self.came_from = scene[fact[1]]
                await self.robot.pick(self.came_from, scene)
                self.moves += 1
        now = await self.settled()
        return judge(step, now, before, self.field, await self.in_hand(now))

    async def make_move(self, move: list) -> None:
        """Do as a chatbot says."""
        kind, *rest = move
        if is_gesture([move]):
            await self.gesture([move])
            return
        self.note(" ".join(f"{part:.0f}" if isinstance(part, float) else part for part in move))
        robot, field = self.robot, self.field
        if kind == "pick":
            scene = await robot.look()
            if rest[0] not in scene:
                raise BlockNotSeenError(f"I can't see the {rest[0]} block")
            self.came_from = scene[rest[0]]
            await robot.pick(self.came_from, scene)
            self.moves += 1
        elif kind == "put":
            x, y, z, yaw = self.where(rest)
            carried, self.came_from = self.came_from, None
            await robot.place(x, y, z, yaw, without(carried.name, robot.memory) if carried else robot.memory)
            if carried:
                robot.memory[carried.name] = Block(carried.name, x, y, z, yaw)
        elif kind == "reach":
            await robot.reach(Tip(*rest))
        else:
            await robot.jaws(rest[0])

    def where(self, spot: list) -> tuple[float, float, float, float]:
        """The x, y, z and yaw a block ends up at when it's put there."""
        if spot == ["bin"]:
            return self.field.bin.x, self.field.bin.y, self.field.top + self.field.bin.height + self.field.size, 0.0
        if isinstance(spot[0], str):
            if spot[0] not in self.robot.memory:
                raise BlockNotSeenError(f"I can't see the {spot[0]} block")
            under = self.robot.memory[spot[0]]
            return under.x, under.y, under.z + self.field.size, under.yaw
        x, y, z, yaw = [*spot, *[self.field.z(0), 0.0][len(spot) - 2:]]
        return x, y, z, yaw

    async def make_true(self, step: Step, before: Scene) -> None:
        """Look, make the one move that helps most, look again; until it looks right."""
        for _ in range(3 * len(step) + 8):
            scene = await self.robot.look()
            move = next_move(step, scene, before, self.field)
            if move is None:
                return
            self.note(move.why)
            try:
                if self.gremlin == "bump":
                    self.gremlin = None
                    await self.bump(move.block)
                await self.robot.pick(scene[move.block], scene)
                await self.robot.place(move.x, move.y, move.z, move.yaw, without(move.block, scene))
                self.robot.memory[move.block] = Block(move.block, move.x, move.y, move.z, move.yaw)
                self.moves += 1
            except GraspFailedError as miss:
                self.misses += 1
                self.note(f"Missed: {miss}")
                if self.misses >= MAX_MISSES:
                    raise GaveUpError(f"I missed {self.misses} times; {miss}") from miss
        raise GaveUpError("I kept trying and it never came out right")

    async def gesture(self, step: Step) -> list[dict]:
        kind, *rest = step[0]
        before = await self.settled()
        self.note(f"{kind.replace('_', ' ')} {' '.join(rest)}".strip())
        checks = []
        if kind == "point_at":
            scene = await self.robot.look()
            block = scene[rest[0]]
            await self.robot.jaws(0)
            await self.robot.go(Tip(block.x, block.y, block.z + self.field.size / 2 + 25), over=self.robot.tallest(scene) + 30)
            tip, real = tip_at(await self.robot.joints()), before[rest[0]]
            off = math.hypot(tip.x - real.x, tip.y - real.y)
            checks.append({"fact": f"point at {rest[0]}", "ok": off < self.field.size / 2, "why": f"pointing {off:.1f} mm from the middle of {rest[0]}"})
            await asyncio.sleep(1.0)
            await self.robot.home()
            await self.robot.jaws(OPEN)
        else:
            await self.robot.gesture(GESTURE_POSES[kind])
            checks.append({"fact": kind, "ok": True, "why": f"reached all {len(GESTURE_POSES[kind])} poses of the {kind}"})
        name, far = worst_move(await self.settled(), before)
        checks.append({"fact": "blocks still", "ok": far < STILL, "why": f"touched nothing" if far < STILL else f"moved {name} {far:.0f} mm"})
        return checks

    async def in_hand(self, now: Scene) -> str | None:
        """Which block the gripper is holding, by the physics engine's account."""
        if not await self.robot.holding():
            return None
        tip = tip_at(await self.robot.joints())
        near = min(now.values(), key=lambda b: math.dist((b.x, b.y, b.z), (tip.x, tip.y, tip.z)))
        lifted = near.z > self.field.z(0) + self.field.size / 2
        return near.name if lifted and math.dist((near.x, near.y, near.z), (tip.x, tip.y, tip.z)) < self.field.size else None

    async def put_down(self) -> None:
        """Finish what a round that ended with a block in the air started."""
        if self.came_from is None or not await self.robot.holding():
            return
        spot, self.came_from = self.came_from, None
        self.note(f"putting {spot.name} back down first")
        await self.robot.place(spot.x, spot.y, spot.z, square_yaw(spot.yaw), {})

    async def bump(self, name: str) -> None:
        """A gremlin: slide a block 60 mm away while the robot isn't looking."""
        block = (await self.truth())[name]
        away = 60.0 if block.y < sum(self.field.y) / 2 else -60.0
        await self.put(replace(block, y=block.y + away))

    def verdict(self, said: str, checks: list[dict]) -> dict:
        passed = all(check["ok"] for check in checks)
        why = "; ".join(check["why"] for check in checks if check["ok"] == passed)
        return {
            "passed": passed,
            "summary": f"{'PASS' if passed else 'FAIL'}: {said!r}: {why}",
            "metrics": {"moves": self.moves, "misses": self.misses},
            "checks": checks,
            "diary": list(self.diary),
        }


def without(name: str, scene: Scene) -> Scene:
    return {n: block for n, block in scene.items() if n != name}


def scatter(seed: int, names: list[str], field: Field, gap: float = 95.0) -> Scene:
    """Blocks at random places and angles, with room for the gripper between them."""
    rng = random.Random(seed)
    while True:
        scene: Scene = {}
        for name in names:
            for _ in range(100):
                x, y = rng.uniform(*field.x), rng.uniform(*field.y)
                if all(math.hypot(b.x - x, b.y - y) >= gap for b in scene.values()):
                    scene[name] = Block(name, x, y, field.z(0), rng.uniform(-45, 45))
                    break
        if len(scene) == len(names):
            return scene
