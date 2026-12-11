"""What the arm does when there is nothing to pick up."""

from __future__ import annotations

from simon.kinematics import joints_for
from simon.robot import LOOK_FROM

_HOME = joints_for(LOOK_FROM)
_FACE = [0.0, -25.0, -95.0, 0.0, 30.0, 0.0]  # sitting up, hand held out towards you
_HAND_UP = [0.0, -60.0, -60.0, 0.0, -60.0, 0.0]  # leaning back, hand straight up


def _pose(base: list[float], **changes: float) -> list[float]:
    """A pose with some joints turned: j1 is the waist, j6 the wrist."""
    return [angle + changes.get(f"j{i + 1}", 0.0) for i, angle in enumerate(base)]


GESTURE_POSES: dict[str, list[list[float]]] = {
    "wave": [_HAND_UP, *(_pose(_HAND_UP, j4=a) for a in (40, -40, 40, -40, 0)), _HOME],
    "nod": [_FACE, *(_pose(_FACE, j5=a) for a in (25, -10, 25, -10, 0)), _HOME],
    "shake": [_FACE, *(_pose(_FACE, j1=a) for a in (22, -22, 22, -22, 0)), _HOME],
    "bow": [_FACE, _pose(_FACE, j2=40.0, j3=-5.0, j5=25.0), _pose(_FACE, j2=40.0, j3=-5.0, j5=25.0), _FACE, _HOME],
    "dance": [
        _FACE,
        *(_pose(_FACE, j1=side * 30, j2=10, j3=-15, j4=side * 40, j6=side * 60) for side in (1, -1, 1, -1)),
        _HAND_UP,
        *(_pose(_HAND_UP, j1=side * 25, j4=side * 45) for side in (1, -1, 1, -1)),
        _HOME,
    ],
}
