"""One round: hear it, look, do it, then let physics say whether it worked.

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

from hand.errors import BlockedError, EmptyHandedError, GaveUpError, GraspFailedError, NotSeenError, UnknownSentenceError
from hand.fetch import plan_fetch
from hand.gestures import GESTURE_POSES
from hand.goals import Step, is_gesture, judge, read_goal, worst_move
from hand.kinematics import Tip, square_yaw, tip_at
from hand.language import understand, wants_nothing
from hand.moves import read_moves
from hand.planner import Move, next_move
from hand.playbook import Playbook
from hand.robot import OPEN, Robot
from hand.scene import Field, Scene, Thing, off_table, settle

LOGGER = getLogger(__name__)

DEFAULT_ORDER = "Please build a traffic light"
GREMLINS = {
    "bump": "slides something away just as the robot reaches for it: it should notice, and still get there",
    "thief": "steals something while the robot is congratulating itself: the referee should notice, and fail it",
    "blind": "knocks the camera 29 mm out of place, as on our real arm: it should struggle, and may fail",
}
EXAM = [  # what robots get tested on, as far as this table goes: each job, and the benchmark it's borrowed from
    ("manners", "Stack the blocks!"),
    ("RoboTwin, stack_blocks_three", "Please build a traffic light"),
    ("RoboTwin, blocks_ranking_rgb", "Please line up red, green and blue"),
    ("RoboTwin, place_a2b_left", "Please put the soda to the left of the red block"),
    ("RoboTwin, handover_block", "Please hand me the green block"),
    ("LIBERO, libero_object", "Please pick up the soda and place it in the basket"),
    ("RoboLab, BananaInBowl", "Please put the fruit in the basket"),
    ("RoboDojo, align_blocks", "Please line up the blocks"),
    ("block sorting", "Please tidy up"),
    ("block storage", "Please put the blocks in the bin"),
    ("Tower of Hanoi", "Please solve the Tower of Hanoi"),
    ("a rainbow", "请拼一个彩虹"),
]
BLIND_MM = 29.3  # how far off our real arm's camera calibration turned out to be
ASIDE = (700.0, -300.0)  # where things wait, out of everyone's way, while the table is laid
STILL = 2.0  # mm; nothing is ever more still than this
MAX_MISSES = 4


# Everyday clutter: on every new table a few of these turn up where the robot has never seen them.
# It knows nothing about them but their names, which are for the referee: a big model has to make them out.
CLUTTER = {
    "egg": (44, 56), "water-bottle": (56, 140), "glass": (62, 90),
    # scanned from a real one (Google Scanned Objects): a prop of the things scene
    "mug": (72, 108),
}
SCANNED = {"mug"}


def prop(name: str) -> str:
    """The simulator's name for a thing."""
    return f"things/{name}" if name in SCANNED else name


CLUTTER_SPOTS = [(612.0, y) for y in (-200.0, -120.0, -40.0, 40.0, 120.0)]  # in view of the wrist camera from home
PARKED = (-150.0, 900.0)  # off the table, on the floor, out of sight


class Game:
    def __init__(self, robot: Robot, world: Generic, field: Field, playbook: Playbook | None = None, clutter: dict | None = None):
        self.robot, self.world, self.field, self.names = robot, world, field, list(field.kinds)
        self.clutter = CLUTTER if clutter is None else clutter  # name: (width, height), in mm
        self.out: list[str] = []  # the clutter on the table now
        self.met: dict[str, tuple[int, int]] = {}  # things someone added to the simulator while playing: (width, height)
        self.playbook = playbook or Playbook()
        self.diary: list[str] = []  # what the robot has been up to this round
        self.moves = self.misses = 0
        self.seed: int | None = None
        self.gremlin: str | None = None
        self.came_from: Thing | None = None  # where what's in the gripper stood
        self.plan: Move | None = None  # what the robot is about to do

    def note(self, text: str) -> None:
        LOGGER.info(text)
        self.diary.append(text)

    @property
    def known(self) -> list[str]:
        return [*self.names, *self.out, *self.met]

    async def meet(self, name: str) -> dict:
        """Get to know a prop someone added to the simulator, so the referee can judge goals about it."""
        size = (await self.world.do_command({"command": "measure", "prop": name}))["size_m"]
        self.met[name] = (round(1000 * min(size[0], size[1])), round(1000 * size[2]))
        self.note(f"Met the {name}")
        return {"name": name, "width": self.met[name][0], "height": self.met[name][1]}

    # The physics engine's side

    async def truth(self) -> Scene:
        """Where everything really is."""
        out: Scene = {}
        for name in self.known:
            pose = (await self.world.do_command({"command": "get_prop_pose", "prop": prop(name)}))["pose"]
            x, y, z = (1000 * v for v in pose["position"])
            w, _, _, k = pose["orientation_wxyz"]
            yaw = math.degrees(2 * math.atan2(k, w))
            out[name] = self.field.thing(name, x, y, z, yaw) if name in self.names else Thing(name, x, y, z, yaw, *(self.met.get(name) or self.clutter[name]), False)
        return out

    async def put(self, thing: Thing) -> None:
        """Have the physics engine move something."""
        half = math.radians(thing.yaw) / 2
        await self.world.do_command({
            "command": "set_prop_pose", "prop": prop(thing.name), "position": [thing.x / 1000, thing.y / 1000, thing.z / 1000 + 0.001],
            "orientation_wxyz": [math.cos(half), 0.0, 0.0, math.sin(half)],
        })

    async def settled(self) -> Scene:
        """Where everything is once it has all stopped moving."""
        last = await self.truth()
        for _ in range(12):
            await asyncio.sleep(0.3)
            now = await self.truth()
            if worst_move(now, last)[1] < 0.3:
                return now
            last = now
        return last

    async def deal(self, seed: int | None = None) -> int:
        """Put everything back and scatter it over the table; the same seed always gives the same table."""
        self.seed = random.randrange(10_000) if seed is None else int(seed)
        self.diary.clear()
        self.robot.lens_offset, self.came_from, self.robot.memory = 0.0, None, {}
        self.robot.sight = self.plan = None
        await self.world.do_command({"command": "reset"})
        table = scatter(self.seed, self.field)
        for i, thing in enumerate(table.values()):  # clear the table first, or a thing might be put inside one that has yet to move
            await self.put(replace(thing, x=ASIDE[0], y=ASIDE[1] + 85 * i))
        for thing in table.values():
            await self.put(thing)
        rng = random.Random(self.seed)
        self.out = sorted(rng.sample(sorted(self.clutter), min(4, len(self.clutter))))
        spots = rng.sample(CLUTTER_SPOTS, len(self.out))
        for i, name in enumerate(sorted(self.clutter)):
            width, height = self.clutter[name]
            x, y = spots[self.out.index(name)] if name in self.out else (PARKED[0] + 90 * (i % 6), PARKED[1] + 110 * (i // 6))
            z = self.field.top + height / 2 if name in self.out else -750 + height / 2
            await self.put(Thing(name, x, y, z, rng.uniform(-30, 30), width, height, False))
        await self.robot.jaws(OPEN)
        await self.settled()
        return self.seed

    async def ready(self) -> bool:
        """Lay the table again if anything is missing from it, as when the simulator has restarted. Was it?"""
        missing = any(off_table(thing, self.field) for thing in (await self.truth()).values())
        if missing:
            await self.deal()
        return missing

    # A round

    async def round(
        self, said: str = DEFAULT_ORDER, goal: list | None = None, gremlin: str | None = None, moves: list | None = None,
    ) -> dict:
        """Play a round: what was said, plus what a chatbot made of it, if one is playing.

        `moves` are made one by one; then whatever of `goal` isn't true yet is made true.
        """
        await self.ready()
        self.diary.clear()
        self.plan = None
        self.moves = self.misses = 0
        self.gremlin = gremlin
        self.robot.lens_offset = BLIND_MM if gremlin == "blind" else 0.0
        before = await self.truth()
        if goal is None and moves is None and wants_nothing(said):
            return await self.hold_still(said, before)
        planned = read_moves(moves, self.known, self.field) if moves is not None else []
        steps = read_goal(goal, self.known) if goal is not None else []
        await self.put_down()
        self.note(f"Heard {said!r}")
        if not planned and not steps:
            scene = await self.robot.look()
            try:
                steps = self.meaning(said, scene)
            except UnknownSentenceError:
                fetched = await self.fetch(said, scene)
                if fetched is None:
                    raise  # it still doesn't know how: say so, so that the page can hand it to Astra
                planned, steps = fetched
        checks: list[dict] = []
        for move in planned:
            await self.make_move(move)
        if planned:
            checks.append({"fact": "moves", "ok": True, "why": f"made all {len(planned)} moves"})
        for step in steps:  # after moves, the goal is only for the referee to check; otherwise, the robot makes it true
            checks += judge(step, await self.settled(), before, self.field, await self.in_hand(await self.truth())) if planned else await self.perform(step, before)
        now = await self.settled()
        checks += [{"fact": f"{b.name} off the table", "ok": False, "why": f"{b.name} fell off the table"} for b in now.values() if off_table(b, self.field)]
        result = self.verdict(said, checks)
        if result["passed"] and goal is not None and not planned:
            self.playbook.learn(said, goal)
        return result

    async def fetch(self, said: str, scene: Scene) -> tuple[list, list[Step]] | None:
        """'Put A in B' about things it was never taught: find them by size, then plan the moves itself. None if that isn't what was said."""
        await self.robot.survey()
        clutter = {name: self.met.get(name) or self.clutter[name] for name in [*self.out, *self.met]}
        plan = plan_fetch(said, clutter, self.robot.objects, scene, self.field.top)
        if plan is None:
            return None
        moves, goal = plan
        self.note(f"Never taught this, so I went by size: {moves}")
        return read_moves(moves, self.known, self.field), read_goal(goal, self.known)

    def meaning(self, said: str, scene: Scene) -> list[Step]:
        """What a sentence asks for, as the robot understands it or else as a chatbot once explained it."""
        try:
            return understand(said, scene, self.field, self.names).steps
        except UnknownSentenceError:
            if said not in self.playbook:
                raise
            return read_goal(self.playbook.goal_for(said), self.names)

    async def hold_still(self, said: str, before: Scene) -> dict:
        """Nobody said please, or else somebody said not to move."""
        joints, polite = await self.robot.joints(), True
        self.note("Not moving")
        await asyncio.sleep(1.5)
        name, far = worst_move(await self.truth(), before)
        turned = max(abs(a - b) for a, b in zip(await self.robot.joints(), joints))
        return self.verdict(said, [
            {"fact": "arm still", "ok": turned < 0.5, "why": f"{'' if polite else 'nobody said please, so '}the arm moved {turned:.1f} degrees"},
            {"fact": "rest still", "ok": far < STILL, "why": f"nothing moved more than {far:.1f} mm" if far < STILL else f"{name} moved {far:.0f} mm"},
        ])

    async def perform(self, step: Step, before: Scene) -> list[dict]:
        """Do one step, then have the referee check it."""
        if is_gesture(step):
            return await self.gesture(step)
        await self.put_down()
        await self.make_true(step, before)
        if self.gremlin == "thief":
            self.gremlin = None
            loot = (await self.truth())[step[-1][1]]
            await self.put(self.field.thing(loot.name, *ASIDE))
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
        if kind == "pick" and not isinstance(rest[0], str):
            scene = await robot.look()
            near = [t for t in robot.objects if math.hypot(t.x - rest[0], t.y - rest[1]) < max(40.0, t.width)]
            if not near:
                raise NotSeenError(f"I can't see anything at {rest[0]:.0f}, {rest[1]:.0f}")
            found = min(near, key=lambda t: math.hypot(t.x - rest[0], t.y - rest[1]))
            self.came_from = next((t for t in scene.values() if math.hypot(t.x - found.x, t.y - found.y) < 25), found)
            await robot.pick(self.came_from, scene)
            self.moves += 1
        elif kind == "pick":
            scene = await robot.look()
            if rest[0] not in scene:
                raise NotSeenError(f"I can't see the {rest[0]}")
            self.came_from = scene[rest[0]]
            await robot.pick(self.came_from, scene)
            self.moves += 1
        elif kind == "put":
            if self.came_from is None:
                raise EmptyHandedError(f"I'm not holding anything to {' '.join(str(part) for part in move)}")
            carried, self.came_from = self.where(self.came_from, rest), None
            await robot.place(carried, without(carried.name, robot.memory))
            if carried.name in self.names:
                robot.memory[carried.name] = settle(carried, field)
        elif kind == "reach":
            await robot.reach(Tip(*rest))
        else:
            await robot.jaws(rest[0])

    def where(self, thing: Thing, spot: list) -> Thing:
        """The thing, as it will be once it's put there."""
        if spot[0] in self.field.boxes:
            box = self.field.boxes[spot[0]]
            return replace(thing, x=box.x, y=box.y, z=self.field.top + box.height + 20 + thing.height / 2, yaw=0.0)
        if isinstance(spot[0], str):
            if spot[0] not in self.robot.memory:
                raise NotSeenError(f"I can't see the {spot[0]}")
            under = self.robot.memory[spot[0]]
            return replace(under, name=thing.name, z=under.top + thing.height / 2, width=thing.width, height=thing.height, flat=thing.flat)
        x, y, z, yaw = [*spot, *[self.field.top + thing.height / 2, 0.0][len(spot) - 2:]]
        return replace(thing, x=x, y=y, z=z, yaw=yaw)

    async def make_true(self, step: Step, before: Scene) -> None:
        """Look, make the one move that helps most, look again; until it looks right."""
        for _ in range(3 * len(step) + 8):
            scene = await self.robot.look()
            self.plan = move = next_move(step, scene, before, self.field)
            if move is None:
                return
            self.note(move.why)
            try:
                if self.gremlin == "bump":
                    self.gremlin = None
                    await self.bump(move.thing)
                await self.robot.pick(scene[move.thing], scene)
                goes = replace(scene[move.thing], x=move.x, y=move.y, z=move.z, yaw=move.yaw)
                await self.robot.place(goes, without(move.thing, scene))
                self.robot.memory[move.thing] = settle(goes, self.field)
                self.moves += 1
            except (GraspFailedError, BlockedError) as miss:
                if isinstance(miss, BlockedError):
                    await self.robot.back_off()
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
            target = scene[rest[0]]
            await self.robot.jaws(0)
            await self.robot.go(Tip(target.x, target.y, target.top + 25), over=self.robot.tallest(scene) + 30)
            tip, real = tip_at(await self.robot.joints()), before[rest[0]]
            off = math.hypot(tip.x - real.x, tip.y - real.y)
            checks.append({"fact": f"point at {rest[0]}", "ok": off < target.width / 2, "why": f"pointing {off:.1f} mm from the middle of {rest[0]}"})
            await asyncio.sleep(1.0)
            await self.robot.home()
            await self.robot.jaws(OPEN)
        else:
            await self.robot.gesture(GESTURE_POSES[kind])
            checks.append({"fact": kind, "ok": True, "why": f"reached all {len(GESTURE_POSES[kind])} poses of the {kind}"})
        name, far = worst_move(await self.settled(), before)
        checks.append({"fact": "rest still", "ok": far < STILL, "why": f"touched nothing" if far < STILL else f"moved {name} {far:.0f} mm"})
        return checks

    async def in_hand(self, now: Scene) -> str | None:
        """What the gripper is holding, by the physics engine's account."""
        if not await self.robot.holding():
            return None
        tip = tip_at(await self.robot.joints())
        near = min(now.values(), key=lambda b: math.dist((b.x, b.y, b.z), (tip.x, tip.y, tip.z)))
        lifted = near.bottom > self.field.top + 20
        return near.name if lifted and math.dist((near.x, near.y, near.z), (tip.x, tip.y, tip.z)) < self.field.size else None

    async def put_down(self) -> None:
        """Finish what a round that ended with something in the air started."""
        if self.came_from is None or not await self.robot.holding():
            return
        spot, self.came_from = self.came_from, None
        self.note(f"putting {spot.name} back down first")
        await self.robot.place(replace(spot, yaw=square_yaw(spot.yaw)), {})

    async def bump(self, name: str) -> None:
        """A gremlin: slide something away while the robot isn't looking, to the open spot nearest to 60 mm from where it was."""
        now = await self.truth()
        thing, others = now[name], without(name, now).values()
        ways = [(thing.x + 60 * math.cos(a), thing.y + 60 * math.sin(a)) for a in (math.radians(d) for d in range(0, 360, 15))]
        x, y = max(ways, key=lambda way: min([math.dist(way, (t.x, t.y)) for t in others], default=0.0) if self.field.inside(*way) else -1.0)
        await self.put(replace(thing, x=x, y=y))

    def verdict(self, said: str, checks: list[dict]) -> dict:
        passed = all(check["ok"] for check in checks)
        why = "; ".join(check["why"] for check in checks if check["ok"] == passed)
        return {
            "passed": passed,
            "summary": f"{'PASS' if passed else 'FAIL'}: {said!r}: {why}",
            "why": why,
            "polite": True,
            "metrics": {"moves": self.moves, "misses": self.misses},
            "checks": checks,
            "diary": list(self.diary),
        }


def without(name: str, scene: Scene) -> Scene:
    return {n: thing for n, thing in scene.items() if n != name}


def scatter(seed: int, field: Field, gap: float = 88.0) -> Scene:
    """Everything at random places and angles, with room for the gripper in between."""
    rng = random.Random(seed)
    while True:
        scene: Scene = {}
        for name in field.kinds:
            for _ in range(100):
                x, y = rng.uniform(*field.x), rng.uniform(*field.y)
                if all(math.hypot(t.x - x, t.y - y) >= gap for t in scene.values()):
                    scene[name] = field.thing(name, x, y, yaw=rng.uniform(-45, 45))
                    break
        if len(scene) == len(field.kinds):
            return scene
