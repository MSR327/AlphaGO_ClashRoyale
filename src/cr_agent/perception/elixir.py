"""Read our elixir from the bar under the cards (Phase 2, step 2a).

The bar has 10 segments. A segment that is fully earned turns bright purple all at
once; the one being earned shows a dim blue block sliding across it; the rest are dark
blue. So the whole-number elixir is the count of bright purple segments from the left.

Two cases have no answer from one frame, and the reader returns None for them:

- Just after a card is played, pink blocks pop up over the bar, one per elixir spent,
  for about a third of a second. They look like earned segments. They stick out above
  the bar, which is how we spot them. (Below the bar would not work: the pink
  "Max: 10" text sits there on every frame.)
- No bar on screen (before and after the match): the segments match no reference colour.

One case looks like "no bar" but isn't: at 10 elixir the game writes "Elixir bar is
full!" over the bar, or sweeps a light along it, which makes some segments off-colour.
If every segment that is not off-colour is bright purple (and there are at least
FULL_MIN_FILLED of them), the bar is full and the answer is 10.

Filling those gaps from the frames around them is state tracking's job, not this one's.

The reader does not know whether a match is on screen: dark blue menus often read as 0.
Ask it only during a match (the timer reader decides that).

All positions are for a 1080 x 2400 recording, measured on data/sync1.mp4
(docs/design/phase-2-perception.md).

Run: uv run python -m cr_agent.perception.elixir data/sync1.mp4 --every 15
"""

import argparse

import numpy as np

# Pixel rows of a band through the bar's lower half, below its bright top highlight.
BAND_TOP, BAND_BOTTOM = 2358, 2372
# Segment k (1 to 10) runs from x = BAR_LEFT + SEGMENT_W * (k - 1) to BAR_LEFT + SEGMENT_W * k.
BAR_LEFT, SEGMENT_W = 294, 74.7
SAMPLE_HALF_W = 12  # sample this many pixels either side of a segment's centre
# The elixir digit covers the middle of segment 1, so sample that one right of the digit.
FIRST_SEGMENT_SAMPLE = (348, 364)

# Reference colours (RGB), medians of small patches on sync1.mp4.
FILLED = (200, 32, 208)
CHARGING = (48, 75, 153)
EMPTY = (2, 48, 117)
REFERENCES = np.array([FILLED, CHARGING, EMPTY], dtype=np.float32)
# A segment further than this from every reference is off-colour.
MAX_DISTANCE = 60.0
# One segment can flash when it is earned, so it takes this many off-colour segments
# to decide there is no bar on screen.
MIN_OFF_COLOUR = 3
# A full bar with its text drawn over it still shows at least this many purple segments.
FULL_MIN_FILLED = 3

# Rows just above the bar, where spend blocks stick out and nothing else is pink.
# On sync1.mp4 plain frames light at most 8 pink columns here, spend blocks 138 or more.
SPEND_ROWS = (2330, 2332)
# How many columns along the bar must look pink there before we call it a spend block.
SPEND_MIN_COLUMNS = 20


def sample_columns() -> list[tuple[int, int]]:
    """The (left, right) pixel columns sampled for each of the 10 segments."""
    columns = [FIRST_SEGMENT_SAMPLE]
    for k in range(2, 11):
        centre = round(BAR_LEFT + SEGMENT_W * (k - 0.5))
        columns.append((centre - SAMPLE_HALF_W, centre + SAMPLE_HALF_W))
    return columns


def segment_colours(image: np.ndarray) -> np.ndarray:
    """Mean RGB of each segment's sample patch, shape (10, 3), float32."""
    band = image[BAND_TOP:BAND_BOTTOM].astype(np.float32)
    return np.stack([band[:, left:right].mean(axis=(0, 1)) for left, right in sample_columns()])


def classify_segments(colours: np.ndarray) -> np.ndarray:
    """For each segment, the index of the nearest reference: 0 filled, 1 charging, 2 empty.

    Broadcasting does the 10 x 3 comparisons at once: colours (10, 1, 3) minus
    references (1, 3, 3) gives every segment-to-reference difference, shape (10, 3, 3).
    """
    differences = colours[:, None, :] - REFERENCES[None, :, :]
    distances = np.sqrt((differences**2).sum(axis=2))  # (10, 3)
    return distances.argmin(axis=1)


def looks_pink(pixels: np.ndarray) -> np.ndarray:
    """True where a pixel is pink or purple: strong red and blue, weak green."""
    rgb = pixels.astype(np.int16)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return (red > 140) & (blue > 140) & (green < red - 60)


def spend_blocks_showing(image: np.ndarray) -> bool:
    """True if a card's spend blocks are popping up over the bar."""
    strip = image[SPEND_ROWS[0] : SPEND_ROWS[1], BAR_LEFT : round(BAR_LEFT + 10 * SEGMENT_W)]
    pink_columns = looks_pink(strip).any(axis=0)
    return int(pink_columns.sum()) >= SPEND_MIN_COLUMNS


def read_elixir(image: np.ndarray) -> int | None:
    """Whole-number elixir, 0 to 10, from one 1080 x 2400 RGB frame, or None if unknown.

    Counts bright purple segments from the left and stops at the first one that isn't,
    so a stray bright patch further right can't add elixir.
    """
    if spend_blocks_showing(image):
        return None
    colours = segment_colours(image)
    nearest = np.sqrt(((colours[:, None, :] - REFERENCES[None, :, :]) ** 2).sum(axis=2)).min(axis=1)
    off_colour = nearest > MAX_DISTANCE
    filled = classify_segments(colours) == 0
    if off_colour.sum() >= MIN_OFF_COLOUR:
        on_colour_all_filled = bool(filled[~off_colour].all())
        if on_colour_all_filled and (filled & ~off_colour).sum() >= FULL_MIN_FILLED:
            return 10  # "Elixir bar is full!" drawn over a full bar
        return None
    not_filled = np.flatnonzero(~filled)
    return int(not_filled[0]) if not_filled.size else 10


def main() -> None:
    from cr_agent.capture.video import iter_video

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video")
    parser.add_argument("--every", type=float, default=15.0, help="seconds between readings")
    parser.add_argument("--start", type=float, default=0.0, help="first second to read")
    parser.add_argument("--end", type=float, default=float("inf"), help="last second to read")
    args = parser.parse_args()

    next_s = args.start
    for frame in iter_video(args.video):
        if frame.timestamp_s > args.end:
            break
        if frame.timestamp_s >= next_s:
            elixir = read_elixir(frame.image)
            print(f"{frame.timestamp_s:7.2f} s  elixir {'?' if elixir is None else elixir}")
            next_s += args.every


if __name__ == "__main__":
    main()
