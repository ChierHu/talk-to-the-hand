<div align="center">

# 🤚 Talk to the Hand

### A robot-use agent for Viam. GPT Astra, Claude, or any coding agent drives the arm.<br>No training, no tasks, no VLA.

Talk to it, type to it, or let Claude Code, Codex or Cursor work it like a codebase.<br>
Whatever is on the table, the model works out what to do; physics says whether it worked.

<table><tr>
<td><img src="docs/overview-cam.jpg" width="420" alt="An xArm 6 at a wooden table with blocks, fruit, a donut, a soda can, a scanned mug, an egg, a glass and a water bottle."></td>
<td><img src="docs/robot-eye.jpg" width="420" alt="What the robot sees from its wrist: each thing it knows boxed and labelled with where it is."></td>
</tr><tr><td align="center"><sub>The room, on Viam's cloud simulator</sub></td><td align="center"><sub>What the robot sees, live</sub></td></tr></table>

**[Try it](#try-it-in-30-seconds)  ·  [Run it](#run-it)  ·  [Let an agent drive](#let-an-agent-drive)  ·  [Things to say](#things-to-say)  ·  [Plug in your AI](#plug-in-your-ai)  ·  [The test](#the-test)  ·  [Make it yours](#make-it-yours)**

![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-0071e3?style=flat-square)
![Simulator: MuJoCo](https://img.shields.io/badge/simulator-MuJoCo-34c759?style=flat-square)
![Built on Viam](https://img.shields.io/badge/built%20on-Viam-ff9f0a?style=flat-square)
![No training](https://img.shields.io/badge/no%20training-no%20VLA-ff3b30?style=flat-square)

</div>

## Try it in 30 seconds

Open the [**talk-to-the-hand**](https://talk-to-the-hand_hackathons.viamapplications.com) page, pick the machine, and say *"put the egg in the bin"*. No key, no setup.

For anything else, use the brain built into Viam: on the machine's page in the [Viam app](https://app.viam.com), click **AI assistant** (bottom right), choose **Astra**, and say:

> Read simjam-test's notes, then: pick up the egg and put it in the bin

It reads the robot's manual, looks at the table, plans the moves, and the physics referee says whether it worked.

### Checked today on Viam's cloud simulator

| Who's driving | Said | Result |
| :-- | :-- | :-- |
| The page, no AI at all | "Oh could you find the eggs and put the eggs in the bin" | ✅ PASS, never taught what an egg is: found by size |
| The page, no AI at all | "Could you throw the water bottle in the bin" | ✅ PASS |
| The page, no AI at all | "Put the donut on the soda" | ✅ PASS, 1.4 mm off centre |
| The page, no AI at all | "Could you put the orange into the black box" | ✅ PASS in 12 s: the black box is the bin |
| Astra, in the Viam app | "pick up the egg and put it in the bin" | ✅ PASS, with no hints |
| Astra, in the Viam app | "put the cup in the bin" | ✅ PASS |
| Claude Code, through [`agent/hand.py`](agent/hand.py) | "put the salt in the basket" | ✅ PASS in 6.6 s |

## Why

The best AI models can already work a robot, the way they work a codebase: look, think, try, check, try again. [HexaShell](https://github.com/HexaFuture/HexaShell), [OpenRUA](https://openrua.sh), [Auriga](https://auriga.stelledge.com), [Kinex](https://kinex-agent.org) and [Hebbian's RUA](https://github.com/Hebbian-Robotics/rua) show it, with no VLA and no training. This brings the same idea to every Viam machine.

They still need a robot that does what they mean and tells the truth about what happened.

The best of them at driving a robot by itself gets [44% on Robo-bench](https://www.vals.ai/benchmarks/robo_bench). On a real arm, the top models take [about half an hour](https://artificialanalysis.ai/articles/aa-robotics) over a small job on a table, and then they may well tell you it's done when it isn't.

So here, everyone does what they're good at:

| | | |
| :-: | :-- | :-- |
| 🧠 | **What to do** | GPT-6.2 Astra by default, or Claude Fable 5.2, or Claude Code, Codex and Cursor. It sees the wrist camera's picture and a map of everything on the table, known or not. |
| 🦾 | **How to do it** | The arm, with a handful of moves: pick (by name, or whatever stands at x, y), put, reach, jaws. It finds things by depth, makes one move, and looks again. Drop something or bump it, and that's just the next thing to fix. |
| ⚖️ | **Did it work?** | A referee that believes neither of them and asks the physics engine. |

And the robot learns. When an AI works out something new and the referee passes it, the robot remembers. Next time, anyone can ask for it, with no AI at all.

## Run it

You need a free [Viam](https://app.viam.com) account, and five minutes.

1. **Make a machine.** In the [Viam app](https://app.viam.com), open a location, type a name under **Add machine**, and add it.
2. **Give it this robot.** On the machine's **CONFIGURE** tab, click **{ }** at the top left. Replace what's there with all of [`machine-configs/mujoco.json`](machine-configs/mujoco.json), and click **Save**. (Was there a `"fragments"` section? Put it back, above `"modules"`.)
3. **Switch it on.**
   - *In the cloud:* on the CONFIGURE tab, click **Simulate →**, then **Start simulation**. Give it two minutes to say **ONLINE**.
   - *On your computer* (a Mac with Apple silicon, or Linux on x86-64): click **Install →** and follow the steps.
4. **Say something.** Open **[talk-to-the-hand_hackathons.viamapplications.com](https://talk-to-the-hand_hackathons.viamapplications.com)**, log in with Viam, pick your machine, and talk, type, or click a suggestion. Drag the picture to look around.

   Or, on the machine's **CONTROL** tab, find **simjam-test**, open **DO COMMAND**, and send `{"command": "run"}`. That's short for `Build a traffic light`. To watch, open **overview-cam** on the same tab.

The first start downloads about 200 MB. The robot is ready when simjam-test says **READY**.

## Let an agent drive

Every new table has blocks, fruit and a soda on it, and four everyday things: a mug scanned from a real one ([Google Scanned Objects](https://research.google/blog/scanned-objects-by-google-research-a-dataset-of-3d-scanned-common-household-items/), CC-BY 4.0, via [mujoco_scanned_objects](https://github.com/kevinzakka/mujoco_scanned_objects)), an egg, a water bottle and a glass. Nobody taught the robot what they are. The model works them out from the picture.

[`agent/hand.py`](agent/hand.py) turns the robot into something a coding agent already knows how to use, and [`agent/AGENTS.md`](agent/AGENTS.md) tells it how. Open this repo in Claude Code, Codex or Cursor and say *"put the salt in the basket"* (a salt cellar was on that table). It runs:

```sh
python agent/hand.py look          # a map of everything on the table, plus see.jpg and room.jpg
python agent/hand.py do '[["pick", 614, -79], ["put", "basket"]]' '[["in", "salt", "basket"]]'
```

```
PASS: made all 2 moves; salt is in the basket          (6.6 s, on Viam's cloud simulator)
```

<img src="docs/agent-salt.jpg" width="640" alt="The salt cellar, which the robot had never seen, is in the basket.">

The web page does the same with **GPT-6.2 Astra** (or Claude Fable 5.2, from the 🧠 menu) through your own [OpenRouter](https://openrouter.ai) key, which stays in your browser. If a try fails, the model gets the referee's reason and tries another way. The AI assistant in the Viam app needs no key at all (see [Plug in your AI](#plug-in-your-ai)).

### Known limits

- **It can bump tall things it was never taught.** The arm rises over everything it knows, but not yet over a stranger that stands taller, such as the water bottle. Fix: count every object the depth camera finds.
- **It can't take a thing back out of the basket or the bin** yet: it looks for it on the table.
- **Dropping an egg into the mug** doesn't work yet: the egg bounces off the rim.
- **It can't turn things over** ("flip the can"): it only grips from above.
- **Only the table.** The arm stands on it, and can't reach under it or into a cupboard. A rail or a mobile base would.
- **The web page has no AI of its own** without an OpenRouter key: plain jobs it does itself, the rest it hands to Astra in the Viam app.

### Next

**Say a thing into being.** "Make me a rubber duck, then put it in the basket": a 3D model (Claude Fable, say) builds the duck, the simulator drops it on the table, and GPT Astra, which has never seen it, picks it up. Every game a new object, so nothing can be learned by heart. The simulator needs one more command for that: add a prop while running.

Everyday things that look and behave like the real ones: scanned objects such as [Google Scanned Objects](https://research.google/blog/scanned-objects-by-google-research-a-dataset-of-3d-scanned-common-household-items/) with their textures, a donut that squashes and a can that crumples (MuJoCo can simulate soft bodies), and more rooms than one table: a kitchen counter, a shelf, a desk.

## Things to say

| Say this | And it… |
| :-- | :-- |
| Stack the blocks | does |
| Put the fruit in the basket, throw away the trash, then stack the blocks | does all three, in that order |
| Put the donut on the soda | does that, first moving anything that's in the way |
| Swap the orange and the plum | swaps them |
| Put the soda to the left of the red block | makes room there, if there isn't any |
| Line up blue, red and green | puts them in a row, left to right |
| Make a rainbow | puts everything in an arch, in the order of the rainbow. It also does a smiley face, a circle, a pyramid and a V |
| Solve the Tower of Hanoi | takes seven moves, as it should |
| Tidy up | puts everything where it belongs |
| Hand me the donut | brings it to your side of the table |
| Wave, then take a bow | does both. It also nods, shakes its head and dances |
| 请把水果放进篮子 | speaks some Chinese, too |

### The jobs other robot agents get tested on

Robot-use agents such as HexaShell, RoboHarness, PyRUA, OpenRUA and Hebbian's RUA are scored on task sets from RoboTwin, LIBERO, RoboDojo, RoboCasa and BEHAVIOR. These are the ones that fit on our table, all checked by physics:

| The task | Say this |
| :-- | :-- |
| stack blocks, stack blocks by language | Stack the blocks · Build a tower with red on top |
| unstack blocks | Unstack the blocks |
| align blocks | Line up the blocks |
| sort by size, sort by instruction | Sort the blocks by size · Tidy up |
| pick and place (LIBERO object, banana in bowl) | Pick up the soda and place it in the basket · Put the fruit in the basket |
| place A to the left of B | Put the soda to the left of the red block |
| hand over | Hand me the green block |
| press a button | Press the red block |
| push | Push the blue block to the left |
| pour things out of a bowl | Pour the basket into the bin · Empty the basket |
| wave hello | Wave |
| Tower of Hanoi | Solve the Tower of Hanoi |

Not yet: anything with a door, a drawer, a liquid or a cloth. There are none on the table.

These go in the web page, or in a command: `{"command": "run", "say": "Make a rainbow"}`.

## How it sees

| Camera | Where it is | Who looks through it |
| :-- | :-- | :-- |
| `wrist-cam` | On the arm's wrist. Colour and depth, like the RealSense on a real xArm | The robot. It's the only thing the robot knows the world by |
| `robot-eye` | The same picture, with what the robot recognised, and an arrow for what it'll do next | You, to see what it's thinking |
| `overview-cam` | In front of the table, on a crane you can swing around | You. The robot never sees it |

<img src="docs/robot-eye.jpg" width="640" alt="The wrist camera's picture: a labelled box around each thing on the table.">

Before every move, it takes one picture and looks for things the way you would: by colour. Depth turns that into millimetres, and Viam's frame system knows where the wrist is, so it needs no training and no calibration. If something's hidden or out of the picture, it goes and looks from four other places.

## Plug in your AI

Anything that can call a Viam machine can play. It only has to pass on what you said. If you ask for something the robot doesn't know, the AI sends `{"command": "help"}`, reads the manual, and works out the moves.

**In the Viam app, there's nothing to set up.** Click **AI assistant** in the bottom right corner of your machine's page, choose **Astra** or **Fable 5.2** at the top, and start with:

> Read simjam-test's notes, then: stack the blocks

**In ChatGPT, Claude, Claude Code, Cursor or Codex,** add Viam's MCP server, `https://app.viam.com/mcp`, sign in, and start with:

> My Viam machine *(its name)* is a robot arm. Send its simjam-test service the DoCommand `{"command": "help"}`, then do as I say.

**In your own code,** send `{"command": "run", "say": "…"}` to the service `simjam-test` with any [Viam SDK](https://docs.viam.com/dev/reference/sdks/).

### What an AI can do that a sentence can't

It can say where things should end up. The robot works out the moves, and physics checks every fact:

```json
{"command": "run", "say": "Set the table for a robot's birthday",
 "goal": [["on", "donut", "blue"], ["left_of", "orange", "blue"], ["right_of", "plum", "blue"]]}
```

Or it can take over the arm:

```json
{"command": "run", "say": "Knock it all down",
 "moves": [["jaws", 0], ["reach", 320, 15, 90], ["reach", 520, 15, 90]]}
```

`{"command": "help"}` lists every fact and every move.

## The test

| Send this | Get this |
| :-- | :-- |
| `{"command": "reset"}` | `{"reset": true, "seed": 2467}`. Arm home, everything scattered at random. Add `"seed": 2467` to get the same table again |
| `{"command": "run"}` | `{"passed": true, "summary": "PASS: …", "metrics": {…}, "checks": […], "diary": […]}` |
| `{"command": "status"}` | the last result, or how the round is going |
| `{"command": "look"}` | where the robot sees each thing, in mm |
| `{"command": "exam"}` | a score out of twelve: jobs in the style of the ones that robot AIs get tested on ([RoboTwin](https://robotwin-platform.github.io), [LIBERO](https://libero-project.github.io), RoboLab, RoboDojo), each on a new table. Takes about six minutes |

The robot only knows what its wrist camera shows it. The referee only knows where the physics engine says things ended up. Neither asks the other, so a round can fail. To see it fail, let a gremlin in:

| Send this | What the gremlin does | What should happen |
| :-- | :-- | :-- |
| `{"command": "run", "gremlin": "thief"}` | steals the top block while the robot is congratulating itself | The robot thinks it's done. The referee says **FAIL** |
| `{"command": "run", "gremlin": "bump"}` | slides a block away just as the robot reaches for it | The robot misses, looks again, and passes |
| `{"command": "run", "gremlin": "blind"}` | knocks the wrist camera 29 mm out of place, which is how far out it was on the real arm we first tried this on | Four misses, and it gives up; or a wobbly tower |

## What can go wrong

| You see | Do this |
| :-- | :-- |
| simjam-test isn't on the CONTROL tab yet | Wait. The first start takes a few minutes; LOGS shows how far it is |
| `failed to find a package named "m_hackathons_talk-to-the-hand"` in LOGS | In the JSON, the module's `name` has to be `hackathons_talk-to-the-hand`: the arm's model files are found by it |
| `I'm in the middle of a round` | Wait, or send `{"command": "reset"}` |
| `I can't see the green` | It has rolled out of reach. Send `{"command": "reset"}` |
| The cloud machine has gone offline | It stops after an hour without moving. Start the simulation again |

## Architecture

Four layers. The aim is that only the bottom one knows which robot it is, and that it learns that from Viam, not from code.

| Layer | What it does | Robot-specific? |
| :-- | :-- | :-- |
| 🧠 **Brain** | Any model or coding agent: looks, plans, acts, reads the verdict, tries again | No |
| 🧰 **Tools** | `look`, `pick`, `put`, `reach`, `jaws`, `run`, `reset`: one DoCommand API on any Viam machine | No |
| ⚖️ **Referee** | Checks facts such as "egg in bin" against the physics engine | Simulation only: on a real robot the brain checks with the cameras |
| 🦾 **Body** | Turns a move into arm motion and pictures into objects | **Partly, today** (below) |

Where the body is still tied to this cell, and how each tie comes off:

| Tied to | Today | General version |
| :-- | :-- | :-- |
| the arm | inverse kinematics written for the xArm 6 ([`kinematics.py`](src/hand/kinematics.py)) | Viam's motion service, which plans for any arm Viam knows: xArm, UR, Lite6, Franka |
| the camera | where it sits on the wrist and how it looks down | Viam's frame system and the camera's own intrinsics |
| the table | its height and the boxes' places, in [`scene.py`](src/hand/scene.py) | found from depth, or read from the config |
| the things | colours for the ones it knows, sizes for the rest | the model names what it sees; sizes come from depth |

The brain, the tools and the referee already work this way. The body's ties are the next job.

## Make it yours

It's a Viam module, `hackathons:talk-to-the-hand`, and it works the arm, gripper and camera through Viam's ordinary APIs. Only the referee knows it's in a simulation, and only the inverse kinematics knows it's an xArm 6 (see [Architecture](#architecture)).

| To change | Edit |
| :-- | :-- |
| the scene: things, colours, lights, cameras | [`machine-configs/mujoco.json`](machine-configs/mujoco.json) |
| what it understands | [`src/hand/language.py`](src/hand/language.py) |
| the web page | [`app/`](app): two files, no build step |
| what counts as done | [`src/hand/goals.py`](src/hand/goals.py): facts such as “red is on blue” |
| what it moves next | [`src/hand/planner.py`](src/hand/planner.py) |
| how it sees | [`src/hand/vision.py`](src/hand/vision.py): colour and depth, no training; [`eye.py`](src/hand/eye.py) draws it |
| how it moves | [`src/hand/robot.py`](src/hand/robot.py) and [`kinematics.py`](src/hand/kinematics.py) |
| its showpieces | [`src/hand/pictures.py`](src/hand/pictures.py) |
| its dance | [`src/hand/gestures.py`](src/hand/gestures.py). Please do |

**To put something else on the table,** add it to `sim-world`'s `props`, then tell simjam-test about it in its attributes, along with anything else you want to keep:

```json
"things": {
  "red": {"colour": "red"},
  "duck": {"colour": "yellow", "width": 50, "height": 45, "flat": false, "group": "toys"}
}
```

Sizes are in mm, and no two things may have the same colour. Other names for your arm, gripper, camera or simulated world? Those are attributes as well: `arm`, `gripper`, `camera`, `world`.

```sh
./setup.sh                                        # once: makes venv/
venv/bin/pip install -r requirements-dev.txt
venv/bin/python -m pytest                         # no simulator needed
viam module build start --version 0.2.0 --from-source --wait
```

## Credits

- The arm's meshes are UFACTORY's, from [xarm_ros2](https://github.com/xArm-Developer/xarm_ros2); the gripper's are from [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/main/ufactory_xarm7). Both are [BSD-3-Clause](cell/LICENSE-ufactory-bsd3.txt). They're too big for Git, so they live in [a release](https://github.com/ChierHu/talk-to-the-hand/releases/tag/meshes-1), and the module's build fetches them. The fruit, the donut and the soda are [turned on a lathe](cell/make_things.py).
- Learning from what worked is an idea from [RobotUse](https://github.com/robotuse-team/RobotUse) and the other robot-use agents, which are well worth a look if you have the GPUs.
- Everything else is ours, and [Apache-2.0](LICENSE). Made in a day at Viam's Robot Sim Jam, New York, 11 December 2026. The simulation is [viam-labs:mujoco-sim](https://github.com/viam-labs/viam-mujoco-sim).
