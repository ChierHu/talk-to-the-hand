"""Let a coding agent (Claude Code, Codex, Cursor...) work the robot: look, think, move, and let physics judge.

    python agent/hand.py look                      what's on the table: JSON, plus see.jpg (wrist camera) and room.jpg
    python agent/hand.py do '[["pick", 620, -80], ["put", "basket"]]' ['<goal>']   moves, then the referee checks the goal
    python agent/hand.py goal '[["in", "egg", "cup"]]'                          or just say where things should end up
    python agent/hand.py say "Please stack the blocks"                          or plain words
    python agent/hand.py reset [seed]                                          a new table, with new clutter on it
    python agent/hand.py help                                                  the full manual

Connects to VIAM_ADDRESS with VIAM_API_KEY_ID and VIAM_API_KEY (from the machine's CONNECT tab in the Viam app),
or to a viam-server on this computer with --local host:port.
"""

import asyncio
import base64
import json
import os
import sys

from viam.components.camera import Camera
from viam.robot.client import RobotClient
from viam.rpc.dial import DialOptions
from viam.services.generic import Generic

ASKED = "Please do as I planned"  # the robot only moves for please; this is the agent asking nicely


async def connect(args: list[str]) -> RobotClient:
    if args[:1] == ["--local"]:
        address = args[1]
        del args[:2]
        return await RobotClient.at_address(address, RobotClient.Options(dial_options=DialOptions(insecure=True, disable_webrtc=True)))
    for need in ("VIAM_ADDRESS", "VIAM_API_KEY_ID", "VIAM_API_KEY"):
        if need not in os.environ:
            raise SystemExit(f"Set {need} (from the machine's CONNECT tab in the Viam app), or use --local host:port")
    options = RobotClient.Options.with_api_key(api_key=os.environ["VIAM_API_KEY"], api_key_id=os.environ["VIAM_API_KEY_ID"])
    return await RobotClient.at_address(os.environ["VIAM_ADDRESS"], options)


async def main(args: list[str]) -> None:
    machine = await connect(args)
    hand = Generic.from_robot(machine, "simjam-test")
    what, *rest = args or ["help"]
    if what == "look":
        out = await hand.do_command({"command": "look"}, timeout=120)
        with open("see.jpg", "wb") as f:
            f.write(base64.b64decode((await hand.do_command({"command": "eye"}))["picture"]))
        images, _ = await Camera.from_robot(machine, "overview-cam").get_images()
        with open("room.jpg", "wb") as f:
            f.write(images[0].data)
        out["pictures"] = {"see.jpg": "the wrist camera, with what it recognised marked", "room.jpg": "the whole room, from the front"}
    elif what == "do":
        out = await hand.do_command({"command": "run", "say": ASKED, "moves": json.loads(rest[0]), **({"goal": json.loads(rest[1])} if len(rest) > 1 else {})}, timeout=900)
    elif what == "goal":
        out = await hand.do_command({"command": "run", "say": ASKED, "goal": json.loads(rest[0])}, timeout=900)
    elif what == "say":
        out = await hand.do_command({"command": "run", "say": " ".join(rest)}, timeout=900)
    elif what == "reset":
        out = await hand.do_command({"command": "reset", **({"seed": int(rest[0])} if rest else {})}, timeout=120)
    else:
        out = await hand.do_command({"command": "status" if what == "status" else "help"})
    print(json.dumps(out, indent=1))
    await machine.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
