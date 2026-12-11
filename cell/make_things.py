"""Turn the fruit, the donut and the soda on a lathe: writes assets/*.stl, in metres, each around its own middle."""

import math
import struct
from pathlib import Path

OUT = Path(__file__).parent / "assets"


def ball(width: float, height: float) -> list[tuple[float, float]]:
    """A ball with a flat bottom, so that it doesn't roll away."""
    r, end = width / 2, math.degrees(math.asin(height / width))
    angles = [math.radians(-end + 2 * end * i / 24) for i in range(25)]
    return [(0, -height / 2), *((r * math.cos(a), r * math.sin(a)) for a in angles), (0, height / 2)]


PROFILES = {  # (radius, height) pairs, from the bottom up, in mm
    "orange": ball(54, 50),
    "plum": ball(46, 42),
    "donut": [(20.5 + 11 * math.cos(a), 11 * math.sin(a)) for a in (2 * math.pi * i / 24 - math.pi for i in range(25))],
    "cup": [(0, -40), (30, -40), (32, 40), (29, 40), (27, -34), (0, -34)],
    "pill-bottle": [(0, -31), (16, -31), (16, 20), (13, 22), (18, 23), (18, 31), (0, 31)],
    "egg": [(0, -26.0), *((22 * math.sin(math.pi * i / 24) * (1 - 0.12 * math.cos(math.pi * i / 24)), -28 * math.cos(math.pi * i / 24)) for i in range(4, 25))],  # in an egg cup's worth of flat bottom, so it stays put
    "salt": [(0, -39), (19, -39), (19, 28), (14, 36), (12, 39), (0, 39)],
    "tape": [(31, -12), (31, 12), (20, 12), (20, -12), (31, -12)],
    "water-bottle": [(0, -70), (27, -70), (28, -66), (28, 30), (20, 50), (12, 58), (12, 70), (0, 70)],
    "glass": [(0, -45), (27, -45), (31, 45), (28, 45), (24, -40), (0, -40)],
    "candle": [(0, -40), (20, -40), (20, 36), (16, 40), (0, 40)],
    "jar": [(0, -35), (30, -35), (31, 20), (27, 24), (29, 26), (29, 35), (0, 35)],
    "soda": [(0, -38), (20, -38), (25, -33), (25, 31), (22.5, 36), (22.5, 38), (21, 38), (0, 38)],
}


def turn(profile: list[tuple[float, float]], steps: int = 48) -> list[list[tuple[float, float, float]]]:
    """The triangles of a profile turned about the z axis."""

    def at(point: tuple[float, float], i: int) -> tuple[float, float, float]:
        a = 2 * math.pi * (i % steps) / steps
        return point[0] * math.cos(a) / 1000, point[0] * math.sin(a) / 1000, point[1] / 1000

    out = []
    for low, high in zip(profile, profile[1:]):
        for i in range(steps):
            a, b, c, d = at(low, i), at(low, i + 1), at(high, i + 1), at(high, i)
            out += [t for t in ([a, b, c], [a, c, d]) if len(set(t)) == 3]
    return out


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, profile in PROFILES.items():
        triangles = turn(profile)
        body = b"".join(struct.pack("<12fH", 0, 0, 0, *(v for corner in t for v in corner), 0) for t in triangles)
        (OUT / f"{name}.stl").write_bytes(b"\0" * 80 + struct.pack("<I", len(triangles)) + body)
