"""Line a touch log up with a video by watching the card tray react to card presses.

The video's times start at 0; the touch log uses the phone's clock. This finds the
offset between them, so that `video time = touch time - offset`.

Run: uv run python -m cr_agent.capture.sync data/sync1.mp4 data/sync1_touches.txt
"""

import argparse
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from statistics import median

import numpy as np

from cr_agent.capture.frames import Frame
from cr_agent.capture.touches import Touch, parse_getevent
from cr_agent.capture.video import iter_video

# Where the four hand cards sit on a 1080 x 2400 recording: (left, top, right, bottom).
CARD_TRAY = (200, 2040, 1080, 2250)


@dataclass(frozen=True)
class OffsetEstimate:
    offset_s: float
    matched: int  # presses that have a tray change at this offset
    presses: int


def change_times(
    frames: Iterable[Frame], region: tuple[int, int, int, int], threshold: float
) -> Iterator[float]:
    """Yield the time of each frame where `region` starts changing after being still.

    `threshold` is the mean absolute difference per pixel value from the frame before.
    """
    left, top, right, bottom = region
    previous = None
    was_changing = False
    for frame in frames:
        # int16, because uint8 subtraction wraps around below zero
        crop = frame.image[top:bottom, left:right].astype(np.int16)
        if previous is not None:
            changing = bool(np.abs(crop - previous).mean() > threshold)
            if changing and not was_changing:
                yield frame.timestamp_s
            was_changing = changing
        previous = crop


def estimate_offset(
    press_s: Sequence[float], change_s: Sequence[float], tolerance_s: float = 0.03
) -> OffsetEstimate:
    """Find the offset that explains the most presses.

    Every (press, change) pair votes for `press - change`. Wrong pairs scatter, while
    right pairs pile up at the true offset, so take the densest window of votes.
    """
    votes = sorted((p - c, i) for i, p in enumerate(press_s) for c in change_s)
    if not votes:
        raise ValueError("need at least one press and one change")
    inside: Counter[int] = Counter()
    first = 0
    best_count, best_window = 0, (0, 0)
    for last, (offset, press) in enumerate(votes):
        inside[press] += 1
        while offset - votes[first][0] > 2 * tolerance_s:
            leaving = votes[first][1]
            inside[leaving] -= 1
            if not inside[leaving]:
                del inside[leaving]
            first += 1
        if len(inside) > best_count:
            best_count, best_window = len(inside), (first, last + 1)
    window = votes[best_window[0] : best_window[1]]
    return OffsetEstimate(median(v for v, _ in window), best_count, len(press_s))


def is_card_press(touch: Touch) -> bool:
    x, y = touch.start
    left, top, right, bottom = CARD_TRAY
    return left <= x < right and top <= y < bottom


def main() -> None:
    parser = argparse.ArgumentParser(description="Estimate the video to touch log offset.")
    parser.add_argument("video")
    parser.add_argument("touch_log")
    parser.add_argument("--units-per-pixel", type=float, default=10.0)
    parser.add_argument("--threshold", type=float, default=4.0)
    args = parser.parse_args()

    with open(args.touch_log) as log:
        presses = [t.down_s for t in parse_getevent(log, args.units_per_pixel) if is_card_press(t)]
    changes = list(change_times(iter_video(args.video), CARD_TRAY, args.threshold))
    result = estimate_offset(presses, changes)
    print(f"offset {result.offset_s:.3f} s, matched {result.matched} of {result.presses} presses")
    print(f"({len(changes)} tray changes in the video)")


if __name__ == "__main__":
    main()
