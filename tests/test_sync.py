"""Tests for cr_agent.capture.sync, on made-up times and frames."""

import numpy as np
import pytest

from cr_agent.capture.frames import iter_frames
from cr_agent.capture.sync import change_times, estimate_offset


def test_offset_is_found_among_unrelated_tray_changes():
    presses = [100.0, 103.5, 109.2, 115.0, 121.7]
    real = [
        p - 80.0 + jitter for p, jitter in zip(presses, [0, 0.01, -0.01, 0.005, 0], strict=True)
    ]
    noise = [1.3, 7.7, 26.1, 33.0, 52.4]
    result = estimate_offset(presses, sorted(real + noise))
    assert result.offset_s == pytest.approx(80.0, abs=0.01)
    assert (result.matched, result.presses) == (5, 5)


def test_a_press_with_no_reaction_is_not_counted():
    result = estimate_offset([10.0, 20.0, 31.0], [5.0, 15.0])
    assert result.offset_s == pytest.approx(5.0)
    assert result.matched == 2


def test_offset_needs_both_presses_and_changes():
    with pytest.raises(ValueError):
        estimate_offset([], [1.0])


def test_change_times_reports_only_the_start_of_a_change_inside_the_region():
    # one brightness per frame for the top half and the bottom half of a 4x4 image
    levels = [(0, 0), (0, 0), (0, 90), (0, 180), (0, 180), (90, 180), (90, 20)]
    images = []
    for top, bottom in levels:
        image = np.full((4, 4, 3), top, dtype=np.uint8)
        image[2:] = bottom
        images.append(image)
    frames = iter_frames(images, fps=10.0, source="x")
    times = list(change_times(frames, region=(0, 2, 4, 4), threshold=4.0))
    assert times == pytest.approx([0.2, 0.6])
