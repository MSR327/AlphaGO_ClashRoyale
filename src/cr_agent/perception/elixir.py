"""Read our elixir from the bar under the cards (Phase 2, step 2a).

The bar has 10 segments. A segment that is fully earned turns bright purple all at
once; the one being earned shows a dim blue block sliding across it; the rest are dark
blue. So the whole-number elixir is the count of bright purple segments from the left.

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


def read_elixir(image: np.ndarray) -> int:
    """Whole-number elixir, 0 to 10, from one 1080 x 2400 RGB frame.

    Counts bright purple segments from the left and stops at the first one that isn't,
    so a stray bright patch further right can't add elixir.
    """
    filled = classify_segments(segment_colours(image)) == 0
    not_filled = np.flatnonzero(~filled)
    return int(not_filled[0]) if not_filled.size else 10


def main() -> None:
    from cr_agent.capture.video import iter_video

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video")
    parser.add_argument("--every", type=float, default=15.0, help="seconds between readings")
    args = parser.parse_args()

    next_s = 0.0
    for frame in iter_video(args.video):
        if frame.timestamp_s >= next_s:
            print(f"{frame.timestamp_s:7.2f} s  elixir {read_elixir(frame.image)}")
            next_s += args.every


if __name__ == "__main__":
    main()
