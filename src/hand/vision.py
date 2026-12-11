"""Find everything on the table in one colour + depth picture from the wrist camera.

Colour says which thing, depth says where. No training, no calibration: the camera's
pose comes from the machine's own frame system.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from hand.scene import Field, Scene, Thing, apart, level_off

HUES = {"red": 0, "orange": 28, "yellow": 50, "green": 140, "cyan": 180, "blue": 222, "purple": 280, "pink": 330}
MIN_PIXELS = 60


@dataclass(frozen=True)
class CameraPose:
    """Where the camera is and which way it looks: columns of `turn` are image right, image down, forward."""

    at: np.ndarray
    turn: np.ndarray

    @classmethod
    def from_viam(cls, pose) -> CameraPose:
        """From a Viam pose, whose orientation vector says where +z points, then how far to twist about it."""
        lat = math.acos(max(-1.0, min(1.0, pose.o_z)))
        lon = math.atan2(pose.o_y, pose.o_x) if 1 - abs(pose.o_z) > 1e-4 else 0.0
        return cls(np.array([pose.x, pose.y, pose.z]), _spin(lon) @ _tilt(lat) @ _spin(math.radians(pose.theta)))


def _spin(a: float) -> np.ndarray:
    return np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])


def _tilt(a: float) -> np.ndarray:
    return np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])


def depth_from_viam(raw: bytes) -> np.ndarray:
    """Viam's raw depth format: 8 bytes of magic, 8 of width, 8 of height, then big-endian millimetres."""
    width, height = int.from_bytes(raw[8:16], "big"), int.from_bytes(raw[16:24], "big")
    return np.frombuffer(raw, ">u2", offset=24).reshape(height, width).astype(float)


def deproject(depth: np.ndarray, camera: CameraPose, focal: float) -> np.ndarray:
    """Every pixel's point in the world."""
    height, width = depth.shape
    right = (np.arange(width) + 0.5 - width / 2) / focal
    down = (np.arange(height) + 0.5 - height / 2) / focal
    rays = np.stack([np.broadcast_to(right, depth.shape), np.broadcast_to(down[:, None], depth.shape), np.ones_like(depth)], axis=-1)
    return camera.at + (rays * depth[..., None]) @ camera.turn.T


def hue_saturation_value(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    r, g, b = (rgb[..., i].astype(float) / 255 for i in range(3))
    high, low = np.maximum(np.maximum(r, g), b), np.minimum(np.minimum(r, g), b)
    span = np.where(high > low, high - low, 1.0)
    hue = np.select([high == r, high == g], [(g - b) / span % 6, (b - r) / span + 2], (r - g) / span + 4) * 60
    return hue, np.where(high > 0, (high - low) / np.maximum(high, 1e-9), 0.0), high


def find_things(
    rgb: np.ndarray, depth: np.ndarray, camera: CameraPose, focal: float, names: list[str], field: Field, remembered: Scene | None = None,
) -> Scene:
    """The things in the picture. `rgb` and `depth` are the same size, and `focal` is in their pixels.

    A block with something standing on it only shows its sides. It's where it was last
    seen, if that fits; or else right under whatever stands on it.
    """
    points = deproject(depth, camera, focal)
    hue, saturation, value = hue_saturation_value(rgb)
    solid = (depth > 0) & (saturation > 0.35) & (value > 0.06) & (points[..., 2] > field.top + 0.1 * field.size) & ~box_walls(points, field)
    off = np.stack([np.abs((hue - HUES[field.kinds[name].colour] + 180) % 360 - 180) for name in names])
    nearest = np.where(off.min(axis=0) < 35, off.argmin(axis=0), -1)

    seen: Scene = {}
    covered: list[Thing] = []
    used = np.zeros(depth.shape, bool)

    def place(name: str, where: np.ndarray) -> None:
        """Where `name` is, from the pixels of it."""
        used[where] = True
        spots, range_ = points[where], depth[where]
        kind = field.kinds[name]
        top = float(np.percentile(spots[:, 2], 95))
        upper = spots[:, 2] > top - (0.12 * field.size if kind.flat else kind.height / 2)
        area = float(np.sum((range_[upper] / focal) ** 2))
        if kind.flat and area < 0.5 * kind.width**2:
            covered.append(field.thing(name, float(np.median(spots[:, 0])), float(np.median(spots[:, 1])), top - kind.height / 2))
        else:
            x, y, yaw = fit_square(spots[upper][:, :2])
            seen[name] = field.thing(name, x, y, (float(np.median(spots[upper][:, 2])) if kind.flat else top) - kind.height / 2, yaw)

    for i, name in enumerate(names):
        mask = solid & (nearest == i)
        if mask.sum() < MIN_PIXELS:
            continue
        place(name, _pixels(mask, likeliest_lump(points[mask], field.kinds[name].height, field.top)))
    # Light changes colours: bright sun washes blue out to nearly cyan, a warm lamp turns it grey.
    # A lump nobody claimed is whichever missing thing it's closest in colour to.
    missing = [i for i, name in enumerate(names) if name not in seen and all(c.name != name for c in covered)]
    left = solid & ~used
    while missing and left.sum() >= MIN_PIXELS:
        lump = _pixels(left, biggest_lump(points[left]))
        left &= ~lump
        if lump.sum() < MIN_PIXELS:
            continue
        miss = {i: float(np.median(off[i][lump])) for i in missing}
        best = min(miss, key=miss.get)
        if miss[best] < 70:
            place(names[best], lump)
            missing.remove(best)
    return level_off(seen | place_covered(covered, seen, remembered or {}), field)


def find_objects(rgb: np.ndarray, depth: np.ndarray, camera: CameraPose, focal: float, field: Field) -> list[Thing]:
    """Whatever stands up from the table, known or not, by depth alone: for a big model to make out from the picture.

    Each is named by its colour, as #1, #2..., biggest first; width is across its widest, height from the table.
    """
    points = deproject(depth, camera, focal)
    up = (depth > 0) & (points[..., 2] > field.top + 8) & (points[..., 2] < field.top + 300) & ~box_walls(points, field)
    if up.sum() < MIN_PIXELS:
        return []
    found = []
    for lump in lumps(points[up], cell=8.0):
        if lump.sum() < MIN_PIXELS:
            continue
        spots = points[up][lump]
        x, y, _ = fit_square(spots[:, :2])
        low, high = np.percentile(spots[:, :2], [2, 98], axis=0)
        top = float(np.percentile(spots[:, 2], 97))
        r, g, b = (int(v) for v in np.median(rgb[up][lump], axis=0))
        bottom = min((field.top + box.floor for box in field.boxes.values() if max(abs(x - box.x), abs(y - box.y)) < box.inside / 2), default=field.top)
        height = top - bottom
        found.append(Thing(f"#{len(found) + 1} rgb({r},{g},{b})", x, y, bottom + height / 2, 0.0, float(max(high - low)), height, False))
    return found


def _pixels(mask: np.ndarray, chosen: np.ndarray) -> np.ndarray:
    """The pixels of `mask` that `chosen` (one flag per pixel of `mask`) picks out."""
    out = np.zeros(mask.shape, bool)
    out[mask] = chosen
    return out


def box_walls(points: np.ndarray, field: Field) -> np.ndarray:
    """Which points are on the side of a box. In the shade, that can be any colour."""
    out = np.zeros(points.shape[:-1], bool)
    for box in field.boxes.values():
        far = np.maximum(np.abs(points[..., 0] - box.x), np.abs(points[..., 1] - box.y)) - box.inside / 2
        out |= (far > -4) & (far < 12) & (points[..., 2] < field.top + box.height + 6)
    return out


def lumps(spots: np.ndarray, cell: float = 12.0) -> list[np.ndarray]:
    """The patches the points make on the map, biggest first, as one flag per point."""
    cells, where, counts = np.unique(np.floor(spots[:, :2] / cell).astype(int), axis=0, return_inverse=True, return_counts=True)
    left = {tuple(c): i for i, c in enumerate(cells)}
    patches: list[list[int]] = []
    while left:
        edge = [next(iter(left))]
        patch = [left.pop(edge[0])]
        while edge:
            x, y = edge.pop()
            for near in [(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]:
                if near in left:
                    patch.append(left.pop(near))
                    edge.append(near)
        patches.append(patch)
    patches.sort(key=lambda patch: -counts[patch].sum())
    return [np.isin(where.reshape(-1), patch) for patch in patches]


def biggest_lump(spots: np.ndarray, cell: float = 12.0) -> np.ndarray:
    """Which points belong to the biggest patch on the map; the rest are gleams and edges of other things."""
    return lumps(spots, cell)[0]


def likeliest_lump(spots: np.ndarray, height: float, top: float) -> np.ndarray:
    """The biggest patch, unless another one is the right height and it isn't: two things of nearly one colour."""
    found = [lump for lump in lumps(spots) if lump.sum() >= MIN_PIXELS] or [biggest_lump(spots)]
    off = [abs(float(np.percentile(spots[lump, 2], 95)) - top - height) for lump in found]
    best = min(range(len(found)), key=off.__getitem__)
    return found[best] if off[0] > 25 and off[best] < 15 else found[0]


def place_covered(covered: list[Thing], seen: Scene, remembered: Scene) -> Scene:
    """Work out where each thing is whose top can't be seen, from what little shows of it."""
    out: Scene = {}
    for glimpse in covered:
        over = [t for t in seen.values() if t.bottom > glimpse.z and apart(t, glimpse) < 1.5 * glimpse.width]
        if over:
            was = remembered.get(glimpse.name)
            if was and was.bottom + 5 < glimpse.top < was.top + 10 and apart(was, glimpse) < 0.75 * glimpse.width:
                out[glimpse.name] = was
            else:
                roof = min(over, key=lambda t: apart(t, glimpse))
                z = roof.bottom - glimpse.height / 2 if glimpse.height > roof.bottom - glimpse.top > 10 else glimpse.z  # more of it must be hidden
                out[glimpse.name] = replace(glimpse, x=roof.x, y=roof.y, z=z, yaw=roof.yaw)
    return out


def fit_square(xy: np.ndarray) -> tuple[float, float, float]:
    """Middle and yaw (in [-45, 45)) of the tightest rectangle around the points."""
    best = None
    for degrees in range(-45, 45, 1):
        a = math.radians(degrees)
        along = xy @ np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        low, high = np.percentile(along, [1, 99], axis=0)
        area = float(np.prod(high - low))
        if best is None or area < best[0]:
            u, v = (low + high) / 2
            best = (area, u * math.cos(a) - v * math.sin(a), u * math.sin(a) + v * math.cos(a), float(degrees))
    return best[1], best[2], best[3]
