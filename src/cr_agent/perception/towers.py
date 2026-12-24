"""Read which towers stand and how much health they have (Phase 2, step 2c).

Each tower shows a gold level badge while it stands, and the badge vanishes with the
tower. The badge's height on screen depends on the tower skin, so the reader searches
a small range of positions for the best match with a saved badge, measured as the
overlap (intersection over union) of gold pixels. A badge found means the tower stands.

Health is read from the bar beside the badge as the share of the bar that is filled,
counted from the left. A king tower shows no bar until it is first damaged or a
princess tower falls; until then its health is full. Health is a fraction, not the
number on screen, because the numbers depend on the tower's level.

Positions come from dev matches on a 1080 x 2400 screen (data/towers_notes.md on the
owner's Mac). The badge pictures are game art and stay out of git:
data/tower_badges.npz holds RGB crops keyed "princess" (40 x 40), "king" (57 x 50,
before the bar opens) and "king_bar" (52 x 54, beside the open bar).

Run: uv run python -m cr_agent.perception.towers data/sync1.mp4 --every 10
"""

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

BADGES = ("princess", "king", "king_bar")
MIN_OVERLAP = 0.55  # badge overlap needed to call a tower standing
HIDDEN_BY_BADGE = 4  # bar pixels under the badge's right edge
X_SLACK = 6  # the badge can sit this many pixels left or right of its usual place
STEP = 2  # compare every 2nd pixel, which is plenty for a 40 px badge

THEIR_FILL = ((250, 118, 155), (224, 37, 94))  # upper and lower half of the bar
OUR_FILL = ((104, 205, 250), (0, 155, 225))
THEIR_EMPTY, OUR_EMPTY = (90, 49, 73), (62, 79, 113)


@dataclass(frozen=True)
class PrincessPlace:
    badge_x: int
    badge_y_range: tuple[int, int]  # top of the badge, depending on the skin
    bar_x: tuple[int, int]  # where 0 and full health sit
    bar_rows: tuple[int, int]  # rows below the badge top, filled part of the bar
    ours: bool


@dataclass(frozen=True)
class Tower:
    standing: bool
    health: float | None  # 0 to 1; None when the tower is down or the bar can't be read


PRINCESS = {
    "their_left": PrincessPlace(136, (370, 450), (172, 309), (10, 30), ours=False),
    "their_right": PrincessPlace(773, (370, 450), (809, 946), (10, 30), ours=False),
    "our_left": PrincessPlace(136, (1410, 1460), (172, 308), (10, 28), ours=True),
    "our_right": PrincessPlace(773, (1410, 1460), (809, 946), (10, 28), ours=True),
}

# King towers: the badge sits at x 512 before the bar opens, and moves to x 422, 3 px
# higher, once it has. Ranges are for the top of the first badge.
KING = {
    "their_king": ((126, 184), False),
    "our_king": ((1712, 1746), True),
}
KING_BADGE_X, KING_BADGE_X_WITH_BAR = 512, 422
KING_BAR_SHIFT_Y = -3  # moved badge top minus first badge top
KING_BAR_X = (467, 654)
# Rows below the moved badge's top that the fill covers. Estimated from the frame's
# position (the frame runs from 12 to 52 px below the badge top), not yet measured.
KING_BAR_ROWS = (21, 43)


def gold_mask(pixels: np.ndarray) -> np.ndarray:
    rgb = pixels.astype(np.int16)
    return (rgb[..., 0] > 180) & (rgb[..., 1] > 130) & (rgb[..., 2] < 100)


def load_badges(path: str | Path) -> dict[str, np.ndarray]:
    """Gold masks of the princess and king badges, every STEP-th pixel."""
    with np.load(path) as data:
        return {name: gold_mask(data[name])[::STEP, ::STEP] for name in BADGES}


def best_overlap(
    image: np.ndarray, badge: np.ndarray, x: int, y_range: tuple[int, int]
) -> tuple[float, int, int]:
    """Best badge overlap near (x, y_range), and the badge's top-left corner there.

    Every candidate position is compared at once: sliding_window_view gives one
    badge-sized window per position, and the overlap counts are sums over windows.
    """
    height, width = badge.shape[0] * STEP, badge.shape[1] * STEP
    top, bottom = y_range[0], y_range[1] + height
    left, right = x - X_SLACK, x + X_SLACK + width
    region = gold_mask(image[top:bottom, left:right])
    windows = sliding_window_view(region, (height, width))[..., ::STEP, ::STEP]
    both = (windows & badge).sum(axis=(-2, -1))
    either = (windows | badge).sum(axis=(-2, -1))
    overlap = both / np.maximum(either, 1)
    row, col = np.unravel_index(int(overlap.argmax()), overlap.shape)
    return float(overlap[row, col]), left + int(col), top + int(row)


def bar_health(
    image: np.ndarray, rows: tuple[int, int], x_range: tuple[int, int], fill, empty
) -> float:
    """Share of the bar filled from the left: columns nearer the fill colour than empty.

    The badge hides the bar's first HIDDEN_BY_BADGE pixels, so counting starts after them.
    """
    start = x_range[0] + HIDDEN_BY_BADGE
    columns = image[rows[0] : rows[1], start : x_range[1]].astype(np.float32).mean(axis=0)
    fill_colour = np.mean(np.array(fill, dtype=np.float32), axis=0)
    to_fill = np.linalg.norm(columns - fill_colour, axis=1)
    to_empty = np.linalg.norm(columns - np.array(empty, dtype=np.float32), axis=1)
    filled = to_fill < to_empty
    unfilled = np.flatnonzero(~filled)
    first_unfilled = int(unfilled[0]) if unfilled.size else filled.size
    return (HIDDEN_BY_BADGE + first_unfilled) / (x_range[1] - x_range[0])


def read_princess(image: np.ndarray, badge: np.ndarray, place: PrincessPlace) -> Tower:
    overlap, x, y = best_overlap(image, badge, place.badge_x, place.badge_y_range)
    if overlap < MIN_OVERLAP:
        return Tower(standing=False, health=None)
    rows = (y + place.bar_rows[0], y + place.bar_rows[1])
    fill, empty = (OUR_FILL, OUR_EMPTY) if place.ours else (THEIR_FILL, THEIR_EMPTY)
    return Tower(standing=True, health=bar_health(image, rows, place.bar_x, fill, empty))


def read_king(
    image: np.ndarray, badges: dict[str, np.ndarray], y_range: tuple[int, int], ours: bool
) -> Tower:
    before, _, _ = best_overlap(image, badges["king"], KING_BADGE_X, y_range)
    moved = (y_range[0] + KING_BAR_SHIFT_Y, y_range[1] + KING_BAR_SHIFT_Y)
    after, _, y = best_overlap(image, badges["king_bar"], KING_BADGE_X_WITH_BAR, moved)
    if max(before, after) < MIN_OVERLAP:
        return Tower(standing=False, health=None)
    if before >= after:
        return Tower(standing=True, health=1.0)  # no bar yet: never damaged
    rows = (y + KING_BAR_ROWS[0], y + KING_BAR_ROWS[1])
    fill, empty = (OUR_FILL, OUR_EMPTY) if ours else (THEIR_FILL, THEIR_EMPTY)
    return Tower(standing=True, health=bar_health(image, rows, KING_BAR_X, fill, empty))


def read_towers(image: np.ndarray, badges: dict[str, np.ndarray]) -> dict[str, Tower]:
    """All six towers on one 1080 x 2400 RGB frame, keyed like "their_left"."""
    towers = {name: read_princess(image, badges["princess"], p) for name, p in PRINCESS.items()}
    for name, (y_range, ours) in KING.items():
        towers[name] = read_king(image, badges, y_range, ours)
    return towers


def main() -> None:
    from cr_agent.capture.video import iter_video

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video")
    parser.add_argument("--badges", default="data/tower_badges.npz")
    parser.add_argument("--every", type=float, default=10.0, help="seconds between readings")
    parser.add_argument("--start", type=float, default=0.0, help="first second to read")
    parser.add_argument("--end", type=float, default=float("inf"), help="last second to read")
    args = parser.parse_args()

    badges = load_badges(args.badges)
    next_s = args.start
    for frame in iter_video(args.video):
        if frame.timestamp_s > args.end:
            break
        if frame.timestamp_s >= next_s:
            towers = read_towers(frame.image, badges)
            shown = "  ".join(
                f"{name} {'down' if not t.standing else f'{t.health:.2f}'}"
                for name, t in towers.items()
            )
            print(f"{frame.timestamp_s:7.2f} s  {shown}")
            next_s += args.every


if __name__ == "__main__":
    main()
