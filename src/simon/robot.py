"""The robot's verbs: look, pick, place. Everything here talks to ordinary Viam components."""

from __future__ import annotations

import asyncio
import io
import time
from datetime import timedelta

import numpy as np
from PIL import Image
from viam.components.arm import Arm
from viam.components.camera import Camera
from viam.components.gripper import Gripper
from viam.services.motion import Motion

from simon.errors import BlockedError, GraspFailedError
from simon.kinematics import Path, Tip, arch, joints_for, points_down, square_yaw, swing, tip_at
from simon.scene import Block, Field, Scene, apart, fill_in
from simon.vision import CameraPose, depth_from_viam, find_blocks

LOOK_FROM = Tip(395.0, 0.0, 325.0)  # the whole table is in the wrist camera's view from here
ELSEWHERE = (Tip(500.0, 0.0, 325.0), Tip(340.0, 210.0, 325.0), Tip(340.0, -210.0, 325.0), Tip(300.0, 0.0, 325.0))  # where else to look for a lost block
OPEN, AJAR = 100, 62  # how far the jaws open, in percent: all the way, and just enough for one block
CLEARANCE = 25.0  # mm between what the gripper carries and the tallest thing it passes over


class Robot:
    def __init__(
        self, arm: Arm, gripper: Gripper, camera: Camera, motion: Motion, field: Field, blocks: list[str],
        speed: float = 550.0, joint_speed: float = 130.0,
    ):
        self.arm, self.gripper, self.camera, self.motion = arm, gripper, camera, motion
        self.field, self.blocks = field, blocks
        self.speed, self.joint_speed = speed, joint_speed
        self.lens_offset = 0.0  # mm; how far wrong the robot is about where its camera sits
        self.memory: Scene = {}  # where each block was last seen or put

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

    async def gesture(self, poses: list[list[float]], joint_speed: float | None = None) -> None:
        here = await self.joints()
        await self.follow(swing(here, poses, joint_speed or self.joint_speed))

    async def home(self) -> None:
        here = tip_at(await self.joints())
        await self.go(LOOK_FROM, over=max(here.z, LOOK_FROM.z))

    # Seeing

    async def look(self) -> Scene:
        """Go where the whole table is in view and find the blocks; if any is missing, look around for it."""
        await self.home()
        scene = fill_in(await self.see(), self.memory, self.blocks, self.field)
        for spot in ELSEWHERE:
            if len(scene) == len(self.blocks):
                break
            await self.go(spot, over=spot.z)
            scene = fill_in(await self.see() | scene, self.memory, self.blocks, self.field)
        self.memory = scene
        return scene

    async def see(self) -> Scene:
        """The blocks in view of the camera right now."""
        images, _ = await self.camera.get_images()
        colour = next(i for i in images if "depth" not in i.name)
        depth = depth_from_viam(next(i for i in images if "depth" in i.name).data)
        focal = (await self.camera.get_properties()).intrinsic_parameters.focal_x_px
        picture = Image.open(io.BytesIO(colour.data)).convert("RGB")
        focal *= depth.shape[1] / picture.width
        rgb = np.asarray(picture.resize((depth.shape[1], depth.shape[0]), Image.Resampling.BOX))
        pose = CameraPose.from_viam((await self.motion.get_pose(self.camera.name, "world")).pose)
        pose.at[0] += self.lens_offset
        return find_blocks(rgb, depth, pose, focal, self.blocks, self.field, self.memory)

    # Handling

    async def pick(self, block: Block, scene: Scene) -> None:
        """Take hold of a block and lift it clear."""
        grip = self.grip(block, scene)
        await self.jaws(AJAR if self.crowded(block, scene) else OPEN)
        await self.go(grip, over=self.tallest(scene) + CLEARANCE + 15)
        if not await self.close():
            await self.jaws(OPEN)
            await self.go(grip.at(z=grip.z + 60))
            raise GraspFailedError(f"closed on nothing where the {block.name} block should be")
        await self.go(grip.at(z=max(grip.z + 40, self.tallest(scene) + self.field.size / 2 + CLEARANCE)), speed=self.speed * 0.7)
        if not await self.holding():
            raise GraspFailedError(f"dropped the {block.name} block")

    async def place(self, x: float, y: float, z: float, yaw: float, scene: Scene) -> None:
        """Put down what the gripper holds, with its middle at (x, y, z). `scene` is everything else."""
        here = tip_at(await self.joints())
        down = Tip(x, y, z + 2.0, self.jaw_yaw(Block("", x, y, z, yaw), scene, here.yaw))
        await self.go(down, over=self.tallest(scene) + self.field.size / 2 + CLEARANCE, speed=self.speed * 0.8)
        await self.jaws(AJAR)
        await self.go(down.at(z=down.z + 60))

    def tallest(self, scene: Scene) -> float:
        """The top of the highest thing in the way."""
        return max([self.field.top + self.field.bin.height, *(b.z + self.field.size / 2 for b in scene.values())])

    def crowded(self, block: Block, scene: Scene) -> bool:
        return any(b.name != block.name and apart(b, block) < 3 * self.field.size for b in scene.values())

    def grip(self, block: Block, scene: Scene) -> Tip:
        """Fingertips around the block, jaws square to it."""
        return Tip(block.x, block.y, block.z, self.jaw_yaw(block, scene))

    def jaw_yaw(self, block: Block, scene: Scene, near: float = 0.0) -> float:
        """Of the two ways to hold a block squarely, the one with more room for the jaws, or else the one closer to `near`."""

        def in_the_way(yaw: float) -> float:
            jaw = np.array([-np.sin(np.radians(yaw)), np.cos(np.radians(yaw))])
            hits = [0.0]
            for other in scene.values():
                way = np.array([other.x - block.x, other.y - block.y])
                far = float(np.hypot(*way))
                if other.name != block.name and 1.0 < far < 3 * self.field.size and other.z > block.z - self.field.size / 2:
                    hits.append(abs(float(way @ jaw)) / far)
            return max(hits)

        square = square_yaw(block.yaw, near)
        return min((square, square_yaw(block.yaw + 90, near + 90), square_yaw(block.yaw + 90, near - 90)),
                   key=lambda yaw: (round(in_the_way(yaw), 1), abs(yaw - near)))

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
