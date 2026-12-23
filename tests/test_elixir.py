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
    SPEND_ROWS,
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
    image[2380:2383, 294:400:3] = (246, 127, 243)  # the pink "Max: 10" text under the bar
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


def test_spend_blocks_above_the_bar_make_the_reading_unknown():
    image = painted_frame(4)
    left, _ = segment_span(1)
    _, right = segment_span(4)
    image[SPEND_ROWS[0] : SPEND_ROWS[1], left:right] = (240, 120, 240)
    assert read_elixir(image) is None


def test_a_frame_with_no_bar_is_unknown_not_zero():
    assert read_elixir(np.zeros((2400, 1080, 3), dtype=np.uint8)) is None


def test_one_flashing_segment_does_not_mean_no_bar():
    image = painted_frame(5)
    left, right = segment_span(5)
    image[BAND_TOP:BAND_BOTTOM, left:right] = 255
    assert read_elixir(image) is not None


def test_a_few_pink_pixels_above_the_bar_are_not_spend_blocks():
    image = painted_frame(4)
    image[SPEND_ROWS[0] : SPEND_ROWS[1], 500:505] = (240, 120, 240)
    assert read_elixir(image) == 4


def test_a_full_bar_with_its_text_drawn_over_it_reads_10():
    image = painted_frame(10)
    _, left_edge = segment_span(3)
    right_edge, _ = segment_span(8)
    image[BAND_TOP:BAND_BOTTOM, left_edge:right_edge] = 255  # white "Elixir bar is full!"
    assert read_elixir(image) == 10


def test_text_over_a_bar_that_is_not_full_stays_unknown():
    image = painted_frame(6)
    _, left_edge = segment_span(3)
    right_edge, _ = segment_span(7)  # covers segments 4 to 6; 7 to 10 stay empty
    image[BAND_TOP:BAND_BOTTOM, left_edge:right_edge] = 255
    assert read_elixir(image) is None
