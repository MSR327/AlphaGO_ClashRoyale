"""Read which towers stand and how much health they have (Phase 2, step 2c).

Each tower shows a gold level badge while it stands, and the badge vanishes with the
tower. The badge's height on screen depends on the tower skin, so the reader searches
a small range of positions for the best match with a saved badge, measured as the
overlap (intersection over union) of gold pixels. A badge found means the tower stands.

Health is read from the bar beside the badge as the share of the bar that is filled,
counted from the left. The bar is placed from where the badge was found, and only rows
clear of the health number are read, since a digit or the badge edge would otherwise
stop the count early. A king tower shows no bar until it is first damaged or a
princess tower falls; until then its health is full. Health is a fraction, not the
number on screen, because the numbers depend on the tower's level.

A king tower is always reported standing: when one falls the match is over, which the
timer reader sees, while a missing king badge on one frame was always something drawn
over it (the emote menu, a banner). Likewise one frame without a princess badge is not
proof it fell; believe "down" only after about 3 s, which is state tracking's job.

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
X_SLACK = 12  # the badge can sit this many pixels left or right of its usual place
STEP = 2  # compare every 2nd pixel, which is plenty for a 40 px badge

THEIR_FILL = ((250, 118, 155), (224, 37, 94))  # upper and lower half of the bar
OUR_FILL = ((104, 205, 250), (0, 155, 225))
THEIR_EMPTY, OUR_EMPTY = (90, 49, 73), (62, 79, 113)


@dataclass(frozen=True)
class PrincessPlace:
    badge_x: int
    badge_y_range: tuple[int, int]  # top of the badge, depending on the skin
    bar_x: tuple[int, int]  # where 0 and full health sit, when the badge is at badge_x
    bar_rows: tuple[int, int]  # rows below the badge top: filled part, clear of the number
    ours: bool


PRINCESS_HIDDEN = 6  # bar pixels under the badge's right edge


@dataclass(frozen=True)
class Tower:
    standing: bool
    health: float | None  # 0 to 1; None when the tower is down or the bar can't be read


PRINCESS = {
    "their_left": PrincessPlace(136, (370, 450), (172, 309), (16, 30), ours=False),
    "their_right": PrincessPlace(773, (370, 450), (809, 946), (16, 30), ours=False),
    "our_left": PrincessPlace(136, (1410, 1460), (172, 308), (10, 19), ours=True),
    "our_right": PrincessPlace(773, (1410, 1460), (809, 946), (10, 19), ours=True),
}

# King towers: the badge sits at x 512 before the bar opens, and moves to x 418, 3 px
# higher, once it has. Ranges are for the top of the first badge; rows are below the
# moved badge's top, clear of the number.
KING = {
    "their_king": ((126, 184), (30, 42), False),
    "our_king": ((1712, 1746), (21, 30), True),
}
KING_BADGE_X, KING_BADGE_X_WITH_BAR = 512, 418
KING_BAR_SHIFT_Y = -3  # moved badge top minus first badge top
KING_BAR_FROM_BADGE = (49, 236)  # bar's 0 and full, relative to the moved badge's left
KING_HIDDEN = 10
MIN_KING_BAR_OVERLAP = 0.65  # stricter: screen shake once faked an open bar at 0.58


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
    image: np.ndarray, rows: tuple[int, int], x_range: tuple[int, int], fill, empty, hidden: int
) -> float:
    """Share of the bar filled from the left: columns nearer the fill colour than empty.

    The badge hides the bar's first `hidden` pixels, so counting starts after them.
    """
    start = x_range[0] + hidden
    columns = image[rows[0] : rows[1], start : x_range[1]].astype(np.float32).mean(axis=0)
    fill_colour = np.mean(np.array(fill, dtype=np.float32), axis=0)
    to_fill = np.linalg.norm(columns - fill_colour, axis=1)
    to_empty = np.linalg.norm(columns - np.array(empty, dtype=np.float32), axis=1)
    filled = to_fill < to_empty
    unfilled = np.flatnonzero(~filled)
    first_unfilled = int(unfilled[0]) if unfilled.size else filled.size
    return (hidden + first_unfilled) / (x_range[1] - x_range[0])


def read_princess(image: np.ndarray, badge: np.ndarray, place: PrincessPlace) -> Tower:
    overlap, x, y = best_overlap(image, badge, place.badge_x, place.badge_y_range)
    if overlap < MIN_OVERLAP:
        return Tower(standing=False, health=None)
    rows = (y + place.bar_rows[0], y + place.bar_rows[1])
    shift = x - place.badge_x
    bar_x = (place.bar_x[0] + shift, place.bar_x[1] + shift)
    fill, empty = (OUR_FILL, OUR_EMPTY) if place.ours else (THEIR_FILL, THEIR_EMPTY)
    health = bar_health(image, rows, bar_x, fill, empty, PRINCESS_HIDDEN)
    return Tower(standing=True, health=health)


def read_king(
    image: np.ndarray,
    badges: dict[str, np.ndarray],
    y_range: tuple[int, int],
    bar_rows: tuple[int, int],
    ours: bool,
) -> Tower:
    """Always standing (see the module notes); health None if neither badge is found."""
    before, _, _ = best_overlap(image, badges["king"], KING_BADGE_X, y_range)
    moved = (y_range[0] + KING_BAR_SHIFT_Y, y_range[1] + KING_BAR_SHIFT_Y)
    after, x, y = best_overlap(image, badges["king_bar"], KING_BADGE_X_WITH_BAR, moved)
    if after >= MIN_KING_BAR_OVERLAP and after > before:
        rows = (y + bar_rows[0], y + bar_rows[1])
        bar_x = (x + KING_BAR_FROM_BADGE[0], x + KING_BAR_FROM_BADGE[1])
        fill, empty = (OUR_FILL, OUR_EMPTY) if ours else (THEIR_FILL, THEIR_EMPTY)
        return Tower(standing=True, health=bar_health(image, rows, bar_x, fill, empty, KING_HIDDEN))
    if before >= MIN_OVERLAP:
        return Tower(standing=True, health=1.0)  # no bar yet: never damaged
    return Tower(standing=True, health=None)  # badge covered on this frame


def read_towers(image: np.ndarray, badges: dict[str, np.ndarray]) -> dict[str, Tower]:
    """All six towers on one 1080 x 2400 RGB frame, keyed like "their_left"."""
    towers = {name: read_princess(image, badges["princess"], p) for name, p in PRINCESS.items()}
    for name, (y_range, bar_rows, ours) in KING.items():
        towers[name] = read_king(image, badges, y_range, bar_rows, ours)
    return towers


def describe(tower: Tower) -> str:
    if not tower.standing:
        return "down"
    return "?" if tower.health is None else f"{tower.health:.2f}"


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
            shown = "  ".join(f"{name} {describe(t)}" for name, t in towers.items())
            print(f"{frame.timestamp_s:7.2f} s  {shown}")
            next_s += args.every


if __name__ == "__main__":
    main()
