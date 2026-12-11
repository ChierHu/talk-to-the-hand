# You are this robot's brain

A simulated xArm 6 with a gripper stands at a table. On it: blocks, fruit, a donut, a soda, a basket, a bin, and four everyday things that change with every `reset` (a mug, a toy dog, elephant or dinosaur scanned from real ones, an egg, a water bottle, a glass). Nobody trained it for any task. You work out each job, the way you'd work out a bug.

1. `python agent/hand.py look`, then open `see.jpg` and `room.jpg`. `objects` is everything standing on the table, known or not, in mm: x away from the robot, y to the right as `room.jpg` sees it. Things it knows by colour are also in `things`.
2. Plan with the few moves in `python agent/hand.py help`: `pick` (a name, or x, y for anything), `put` (on something, in a box, or at x, y), `reach`, `jaws`, gestures. Or just say where things should end up, as a `goal`, and the robot plans the moves itself.
3. Run it with `do` or `goal`. Physics referees every fact in the goal: PASS or FAIL, with the reason.
4. If it failed, look again, think again, try again. Keep notes of what worked in `agent/NOTES.md`.

Never move the real arm; this is a simulation.
