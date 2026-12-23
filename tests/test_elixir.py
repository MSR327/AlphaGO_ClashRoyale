"""Tests for cr_agent.perception.elixir, on painted 1080 x 2400 frames."""

import numpy as np
import pytest

from cr_agent.perception.elixir import (
    BAND_BOTTOM,
    BAND_TOP,
    BAR_LEFT,
    CHARGING,
    EMPTY,
    FILLED,
    SEGMENT_W,
    read_elixir,
    sample_columns,
)

DIGIT = (302, 343)  # columns covered by the white elixir digit


def segment_span(k: int) -> tuple[int, int]:
    return round(BAR_LEFT + SEGMENT_W * (k - 1)), round(BAR_LEFT + SEGMENT_W * k)


def painted_frame(elixir: int, charge: float = 0.0) -> np.ndarray:
    """A black frame with the bar showing `elixir` whole segments and `charge` of the next."""
    image = np.zeros((2400, 1080, 3), dtype=np.uint8)
    bar = image[BAND_TOP - 20 : BAND_BOTTOM + 6]
    for k in range(1, 11):
        left, right = segment_span(k)
        bar[:, left:right] = FILLED if k <= elixir else EMPTY
        if k == elixir + 1:
            bar[:, left : left + round(charge * (right - left))] = CHARGING
    bar[:, DIGIT[0] : DIGIT[1]] = 255
    return image


@pytest.mark.parametrize("elixir", range(11))
def test_reads_every_whole_number(elixir):
    assert read_elixir(painted_frame(elixir)) == elixir


@pytest.mark.parametrize("charge", [0.1, 0.4, 0.5, 0.6, 0.95])
def test_a_segment_still_charging_does_not_count(charge):
    assert read_elixir(painted_frame(4, charge)) == 4


def test_a_stray_purple_patch_further_right_does_not_add_elixir():
    image = painted_frame(3)
    left, right = segment_span(7)
    image[BAND_TOP:BAND_BOTTOM, left:right] = FILLED
    assert read_elixir(image) == 3


def test_samples_sit_inside_their_segment_and_miss_the_digit():
    for k, (left, right) in enumerate(sample_columns(), start=1):
        seg_left, seg_right = segment_span(k)
        assert seg_left <= left < right <= seg_right
        assert left >= DIGIT[1] or right <= DIGIT[0]
