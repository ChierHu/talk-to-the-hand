<div align="center">

# 🤚 Talk to the Hand

### Boss a robot arm around in plain words. Use ChatGPT, Claude, or just your own.

It only obeys if you say *“Simon says”*.<br>
And it can't fib about how it went: physics is the referee.

<img src="docs/demo.gif" width="800" alt="Asked to stack the blocks, the robot arm doesn't move: nobody said Simon says. Told 'Simon says build a traffic light', it stacks green, yellow and red. Told 'Simon says knock it down', it does.">

**[Run it](#run-it)  ·  [Things to say](#things-to-say)  ·  [Plug in your AI](#plug-in-your-ai)  ·  [The test](#the-test)  ·  [Make it yours](#make-it-yours)**

![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-2563eb)
![Simulator: MuJoCo](https://img.shields.io/badge/simulator-MuJoCo-16a34a)
![Built on Viam](https://img.shields.io/badge/built%20on-Viam-f59e0b)
![No GPU, no API key](https://img.shields.io/badge/no%20GPU-no%20API%20key-dc2626)

</div>

## Why

AI models know what they want to do. They're just no good with their hands.

The best model there is at driving a robot by itself scores [44% on Robo-bench](https://www.vals.ai/benchmarks/robo_bench). On a real arm, the top models need [about 30 minutes](https://artificialanalysis.ai/articles/aa-robotics) for a small job on a table, and one of their favourite mistakes is announcing they're done when they aren't.

So here, everyone does what they're good at:

| | | |
| :-: | :-- | :-- |
| 🧠 | **What to do** | Any AI you like, such as GPT Astra or Claude Fable. Or none: the robot knows plenty of sentences by itself. |
| 🦾 | **How to do it** | The arm. It finds the blocks with the camera on its wrist, makes one move, and looks again. Drop a block or bump one, and that's just the next thing to fix. |
| ⚖️ | **Did it work?** | A referee that ignores both of them and asks the physics engine. |

A traffic light takes it 13 seconds.

## Run it

You need a free [Viam](https://app.viam.com) account. Nothing to install, unless you'd rather run it on your own computer.

1. **Make a machine.** In the [Viam app](https://app.viam.com), open a location, type a name under **Add machine**, and add it.
2. **Give it this robot.** On the machine's **CONFIGURE** tab, click **{ }** at the top left. Replace what's there with all of [`machine-configs/mujoco.json`](machine-configs/mujoco.json), and click **Save**. (If there's a `"fragments"` section, keep it: put it back above `"modules"`.)
3. **Switch it on.**
   - *In the cloud:* on the CONFIGURE tab, click **Simulate →**, then **Start simulation**. Give it two minutes to say **ONLINE**.
   - *On your computer* (Apple silicon Mac, or Linux on x86-64): click **Install →** and follow the steps.
4. **Play.** On the **CONTROL** tab, find **simjam-test**, open **DO COMMAND**, and send:

   ```json
   {"command": "run"}
   ```

To watch, open **overview-cam** on the same tab.

The first start downloads about 200 MB, so allow a few minutes. It's ready when simjam-test says **READY**.

## Things to say

```json
{"command": "run", "say": "Simon says stack everything"}
```

| Say this | And it… |
| :-- | :-- |
| Simon says build a traffic light | stacks green, yellow and red. This is what a plain `run` does |
| Simon says put the red block on the blue one | does that, moving anything that's in the way |
| Simon says line up blue, red and green | puts them in a row, left to right |
| Simon says swap red and blue | swaps them |
| Simon says make a pyramid | makes a pyramid |
| Simon says tidy up | puts everything in the bin |
| Simon says pick up the green block | holds it in the air |
| Simon says point at the yellow block | points |
| Simon says wave, then take a bow | does both. It also nods, shakes its head and dances |
| 老师说把红色放在蓝色左边 | speaks Chinese too |
| Stack the blocks! | doesn't move. You didn't say “Simon says” |

## Plug in your AI

Anything that can call a Viam machine can play. It only needs to pass on what you said, and if you ask for something the robot doesn't know, it sends `{"command": "help"}`, reads the manual, and works out the moves.

**In the Viam app: nothing to set up.** Click **AI assistant** in the bottom right corner of your machine's page, choose **Astra** or **Fable 5.2** at the top, and start with:

> Read simjam-test's notes, then play: Simon says stack everything

**In ChatGPT, Claude, Claude Code, Cursor or Codex.** Add Viam's MCP server, `https://app.viam.com/mcp`, sign in, and start with:

> You're playing Simon Says with me, on my Viam machine *(its name)*. Send simjam-test the DoCommand `{"command": "help"}`, then do as I say.

**In your own code.** Send `{"command": "run", "say": "…"}` to the service `simjam-test` with any [Viam SDK](https://docs.viam.com/dev/reference/sdks/).

### What an AI can do that a sentence can't

It can say where the blocks should end up. The robot works out the moves, and physics checks every fact:

```json
{"command": "run", "say": "Simon says build two towers",
 "goal": [["on", "red", "blue"], ["on", "yellow", "green"], ["next_to", "blue", "green"]]}
```

Or it can take over the arm:

```json
{"command": "run", "say": "Simon says knock it all down",
 "moves": [["jaws", 0], ["reach", 320, 15, 90], ["reach", 520, 15, 90]]}
```

`{"command": "help"}` lists every fact and every move.

## The test

| Send this | Get this |
| :-- | :-- |
| `{"command": "reset"}` | `{"reset": true, "seed": 2467}`. Arm home, blocks scattered at random. Add `"seed": 2467` to get the same table again |
| `{"command": "run"}` | `{"passed": true, "summary": "PASS: …", "metrics": {…}, "checks": […], "diary": […]}` |
| `{"command": "status"}` | the last result, or how the round is going |

The robot only knows what its wrist camera shows it. The referee only knows where the physics engine says the blocks ended up. Neither asks the other, so a round can fail, and this one always does:

```json
{"command": "run", "gremlin": "blind"}
```

That knocks the wrist camera 29 mm out of place without telling the robot. (It's how far out ours was, on the real arm we first tried this on.) `"gremlin": "bump"` slides a block away just as the robot reaches for it, and *that* one it should survive.

## What can go wrong

| You see | Do this |
| :-- | :-- |
| simjam-test isn't on the CONTROL tab yet | Wait. The first start takes a few minutes; LOGS shows how far it is |
| `failed to find a package named "m_hackathons_simon-says"` in LOGS | In the JSON, the module's `name` has to be `hackathons_simon-says`: the arm's model files are found by it |
| `I'm in the middle of a round` | Wait, or send `{"command": "reset"}` |
| `I can't see the green block` | It has rolled off the table's marked area. Send `{"command": "reset"}` |
| The cloud machine has gone offline | It stops after an hour without moving. Start the simulation again |

## Make it yours

It's a Viam module, `hackathons:simon-says`, and it talks to the arm, gripper, camera and motion service through Viam's ordinary APIs. Nothing in it knows it's in a simulation, except the referee.

| To change | Edit |
| :-- | :-- |
| the scene: blocks, colours, lights, cameras | [`machine-configs/mujoco.json`](machine-configs/mujoco.json) |
| what it understands | [`src/simon/language.py`](src/simon/language.py): one function per kind of sentence |
| what counts as done | [`src/simon/goals.py`](src/simon/goals.py): facts such as “red is on blue” |
| which block it moves next | [`src/simon/planner.py`](src/simon/planner.py) |
| how it sees | [`src/simon/vision.py`](src/simon/vision.py): colour and depth, no training |
| how it moves | [`src/simon/robot.py`](src/simon/robot.py) and [`kinematics.py`](src/simon/kinematics.py), which is the only part that has to be an xArm 6 |
| its dance | [`src/simon/gestures.py`](src/simon/gestures.py). Please do |

Other names for your arm, gripper, camera or blocks? Set them in the service's attributes: `arm`, `gripper`, `camera`, `world`, `blocks`.

```sh
./setup.sh                                        # once: makes venv/
venv/bin/pip install -r requirements-dev.txt
venv/bin/python -m pytest                         # 111 tests, no simulator needed
viam module build start --version 0.1.0 --from-source --wait
```

## Credits

- The arm's meshes are UFACTORY's, from [xarm_ros2](https://github.com/xArm-Developer/xarm_ros2); the gripper's are from [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/main/ufactory_xarm7). Both are [BSD-3-Clause](cell/LICENSE-ufactory-bsd3.txt). They're too big for Git, so they live in [a release](https://github.com/ChierHu/simon-says-simjam/releases/tag/meshes-1), and the module's build fetches them.
- The table mat is ours, like the rest. Everything is [Apache-2.0](LICENSE).
- Made in a day at Viam's Robot Sim Jam, New York, 11 December 2026. The simulation is [viam-labs:mujoco-sim](https://github.com/viam-labs/viam-mujoco-sim).
