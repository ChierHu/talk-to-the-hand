"""The robot's verbs: look, pick, place. Everything here talks to ordinary Viam components."""

from __future__ import annotations

import asyncio
import io
import math
import time
from dataclasses import replace
from datetime import timedelta

import numpy as np
from PIL import Image
from viam.components.arm import Arm
from viam.components.camera import Camera
from viam.components.gripper import Gripper
from viam.services.motion import Motion

from hand.errors import BlockedError, GraspFailedError
from hand.eye import Sight
from hand.kinematics import Path, Tip, arch, joints_for, points_down, square_yaw, swing, tip_at
from hand.scene import Field, Scene, Thing, apart, fill_in, in_box
from hand.vision import CameraPose, depth_from_viam, find_objects, find_things

LOOK_FROM = Tip(395.0, 0.0, 325.0)  # the whole table is in the wrist camera's view from here
ELSEWHERE = (Tip(500.0, 0.0, 325.0), Tip(340.0, 210.0, 325.0), Tip(340.0, -210.0, 325.0), Tip(300.0, 0.0, 325.0))  # where else to look for what is missing
OPEN, SPAN = 100, 85.0  # the jaws all the way open, in percent and in mm
CLEARANCE = 25.0  # mm between what the gripper carries and the tallest thing it passes over
FINGER = 18.0  # mm from the side of what it holds to the outside of a finger, when the jaws are ajar


class Robot:
    def __init__(
        self, arm: Arm, gripper: Gripper, camera: Camera, motion: Motion, field: Field,
        speed: float = 550.0, joint_speed: float = 130.0,
    ):
        self.arm, self.gripper, self.camera, self.motion = arm, gripper, camera, motion
        self.field, self.names = field, list(field.kinds)
        self.speed, self.joint_speed = speed, joint_speed
        self.lens_offset = 0.0  # mm; how far wrong the robot is about where its camera sits
        self.memory: Scene = {}  # where each thing was last seen or put
        self.sight: Sight | None = None  # the last look it took
        self.objects: list[Thing] = []  # everything standing on the table at the last look, known or not

    # Moving

    async def joints(self) -> list[float]:
        return list((await self.arm.get_joint_positions()).values)

    async def follow(self, path: Path) -> None:
        """Play a timed path, then wait until the arm has come to rest at the end of it."""

        async def batches():
            yield [Arm.TrajectoryPoint(time=timedelta(seconds=t), positions=joints) for t, joints in path]

        async for _ in self.arm.move_through_joint_positions_streamed(batches()):
            pass
        goal, last = path[-1][1], path[0][1]
        for _ in range(50):
            here = await self.joints()
            off, crept = (max(abs(a - b) for a, b in zip(here, there)) for there in (goal, last))
            if off < 0.15 or crept < 0.02:  # there, or as close as whatever it is touching allows
                break
            last = here
            await asyncio.sleep(0.04)
        if off > 4.0:
            raise BlockedError(f"something stopped the arm {off:.0f} degrees short of where it was going")

    async def go(self, stop: Tip, over: float = -1e9, speed: float | None = None) -> None:
        """Take the fingertips to `stop` by way of at least the height `over`."""
        here = await self.joints()
        if not points_down(here):
            await self.gesture([joints_for(LOOK_FROM)])
            here = await self.joints()
        start = tip_at(here)
        await self.follow(arch(start, stop, max(over, stop.z), speed or self.speed, here, self.joint_speed))

    async def reach(self, tip: Tip) -> None:
        """Up, over and down to `tip`: straight there if it's at the height the fingertips are at now."""
        joints = await self.joints()
        here = tip_at(joints) if points_down(joints) else LOOK_FROM
        await self.go(tip, over=max(here.z, tip.z))

    async def back_off(self) -> None:
        """Let go and go straight up, away from whatever is in the way."""
        await self.jaws(OPEN)
        here = tip_at(await self.joints())
        await self.go(here.at(z=here.z + 80))

    async def gesture(self, poses: list[list[float]], joint_speed: float | None = None) -> None:
        here = await self.joints()
        await self.follow(swing(here, poses, joint_speed or self.joint_speed))

    async def home(self) -> None:
        here = tip_at(await self.joints())
        await self.go(LOOK_FROM, over=max(here.z, LOOK_FROM.z))

    # Seeing

    async def look(self) -> Scene:
        """Go where the whole table is in view and find everything; if anything is missing, look around for it."""
        await self.home()
        scene = fill_in(await self.see(), self.memory, self.names, self.field)
        for spot in ELSEWHERE:
            if len(scene) == len(self.names):
                break
            await self.go(spot, over=spot.z)
            scene = fill_in(await self.see() | scene, self.memory, self.names, self.field)
        self.memory = scene
        self.sight = replace(self.sight, things=scene)
        return scene

    async def survey(self) -> Scene:
        """Look from everywhere it can, so that `objects` has everything on the table, known or not."""
        scene = await self.look()
        everything = list(self.objects)
        for spot in ELSEWHERE:
            await self.go(spot, over=spot.z)
            await self.see()
            everything += [o for o in self.objects if all(math.hypot(o.x - e.x, o.y - e.y) > 30 for e in everything)]
        await self.home()
        await self.see()
        self.objects = everything
        return scene

    async def see(self) -> Scene:
        """The things in view of the camera right now."""
        images, _ = await self.camera.get_images()
        colour = next(i for i in images if "depth" not in i.name)
        depth = depth_from_viam(next(i for i in images if "depth" in i.name).data)
        focal = (await self.camera.get_properties()).intrinsic_parameters.focal_x_px
        picture = Image.open(io.BytesIO(colour.data)).convert("RGB")
        focal *= depth.shape[1] / picture.width
        rgb = np.asarray(picture.resize((depth.shape[1], depth.shape[0]), Image.Resampling.BOX))
        pose = CameraPose.from_viam((await self.motion.get_pose(self.camera.name, "world")).pose)
        pose.at[0] += self.lens_offset
        things = find_things(rgb, depth, pose, focal, self.names, self.field, self.memory)
        self.objects = find_objects(rgb, depth, pose, focal, self.field)
        self.sight = Sight.upright(picture, pose, focal * picture.width / depth.shape[1], things)
        return things

    # Handling

    async def pick(self, thing: Thing, scene: Scene) -> None:
        """Take hold of something and lift it clear."""
        grip = self.grip(thing, scene)
        await self.jaws(ajar(thing.width) if self.crowded(thing, scene) else OPEN)
        await self.go(grip, over=self.tallest(scene) + CLEARANCE + 15)
        if not await self.close():
            await self.jaws(OPEN)
            await self.go(grip.at(z=grip.z + 60))
            raise GraspFailedError(f"closed on nothing where the {thing.name} should be")
        await self.go(grip.at(z=max(grip.z + 40, self.tallest(scene) + thing.height / 2 + CLEARANCE)), speed=self.speed * 0.7)
        if not await self.holding():
            raise GraspFailedError(f"dropped the {thing.name}")

    async def place(self, thing: Thing, scene: Scene) -> None:
        """Put what the gripper holds where `thing` says. `scene` is everything else."""
        here = tip_at(await self.joints())
        down = Tip(thing.x, thing.y, thing.z + 2.0, self.jaw_yaw(thing, scene, here.yaw))
        await self.go(down, over=self.tallest(scene) + thing.height / 2 + CLEARANCE, speed=self.speed * 0.8)
        await self.jaws(ajar(thing.width))
        await self.go(down.at(z=down.z + 60))

    def tallest(self, scene: Scene) -> float:
        """The top of the highest thing in the way."""
        return max([self.field.top + max(box.height for box in self.field.boxes.values()), *(t.top for t in scene.values())])

    def crowded(self, thing: Thing, scene: Scene) -> bool:
        return any(b.name != thing.name and apart(b, thing) < 3 * self.field.size for b in scene.values())

    def grip(self, thing: Thing, scene: Scene) -> Tip:
        """Fingertips around it, jaws square to it."""
        return Tip(thing.x, thing.y, thing.z, self.jaw_yaw(thing, scene))

    def jaw_yaw(self, thing: Thing, scene: Scene, near: float = 0.0) -> float:
        """Of the ways to hold something squarely, the one with most room for the jaws, or else the one closest to `near`."""

        def in_the_way(yaw: float) -> float:
            jaw = np.array([-np.sin(np.radians(yaw)), np.cos(np.radians(yaw))])
            hits = [0.0]
            for other in scene.values():
                way = np.array([other.x - thing.x, other.y - thing.y])
                far = float(np.hypot(*way))
                if other.name != thing.name and 1.0 < far < 3 * self.field.size and other.top > thing.z:
                    hits.append(abs(float(way @ jaw)) / far)
            return max(hits)

        ways = [square_yaw(thing.yaw, near), square_yaw(thing.yaw + 90, near + 90), square_yaw(thing.yaw + 90, near - 90)]
        if thing.name not in self.field.kinds or self.field.kinds[thing.name].round:  # something it doesn't know: any side will do
            ways = [near + turn for turn in range(-90, 90, 15)]
        return min(ways, key=lambda yaw: (self.into_wall(thing, yaw), round(in_the_way(yaw), 1), abs(yaw - near)))

    def into_wall(self, thing: Thing, yaw: float) -> int:
        """How many mm of the fingers would be in the walls of the box that something is in."""
        far, hit = thing.width / 2 + FINGER, 0.0
        for box in (b for b in self.field.boxes.values() if in_box(thing, b, self.field)):
            for side in (-far, far):
                x, y = thing.x - side * np.sin(np.radians(yaw)) - box.x, thing.y + side * np.cos(np.radians(yaw)) - box.y
                hit = max(hit, abs(x) - box.inside / 2, abs(y) - box.inside / 2)
        return math.ceil(hit - 1e-6)

    async def holding(self) -> bool:
        return bool((await self.gripper.is_holding_something()).meta["firm_grasp"])

    async def jaws(self, percent: float) -> None:
        """Open the jaws that far and wait until they get there."""
        await self.gripper.do_command({"set": percent})
        await self.jaws_still()

    async def close(self) -> bool:
        """Close the jaws; did they close on something?"""
        await self.gripper.grab()
        await self.jaws_still()
        for _ in range(8):
            if await self.holding():
                return True
            await asyncio.sleep(0.05)
        return False

    async def jaws_still(self, timeout: float = 4.0) -> None:
        """Wait until the jaws stop. They creep for seconds after, so `is_moving` is no help."""
        last, until = -100.0, time.monotonic() + timeout
        while time.monotonic() < until:
            await asyncio.sleep(0.1)
            now = (await self.gripper.do_command({"get": True}))["position"]
            if abs(now - last) < 1.5:
                return
            last = now


def ajar(width: float) -> float:
    """How far to open the jaws, in percent, for something that wide to just fit."""
    return min(OPEN, OPEN * (width + 13) / SPAN)
