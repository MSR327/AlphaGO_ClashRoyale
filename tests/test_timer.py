"""Tests for cr_agent.perception.timer, on made-up digit shapes."""

import numpy as np
import pytest

from cr_agent.perception.timer import (
    DIGITS_BOX,
    LABEL_BOX,
    NEXT_TEXT_BOX,
    NEXT_TEXT_COLOUR,
    OVERTIME_COLOUR,
    TIME_LEFT_COLOUR,
    load_templates,
    match_on_screen,
    parse_clock,
    read_timer,
)

HEIGHT = 48
WIDTHS = {"1": 14, "colon": 8}  # all other glyphs are 30 px wide
WHITE, RED = (253, 252, 251), (247, 0, 0)


def shape(name: str) -> np.ndarray:
    """A made-up glyph mask, different for each name, with no empty columns."""
    width = WIDTHS.get(name, 30)
    rng = np.random.default_rng(GLYPH_SEEDS[name])
    mask = rng.random((HEIGHT // 6, width // 2 + 1)) > 0.5
    mask = np.repeat(np.repeat(mask, 6, axis=0), 2, axis=1)[:HEIGHT, :width]
    mask[HEIGHT // 2] = True  # keep every column in use, so a glyph never splits
    return mask


GLYPH_SEEDS = {name: i for i, name in enumerate([*"0123456789", "colon"])}


def as_rgb(mask: np.ndarray, colour=WHITE) -> np.ndarray:
    picture = np.zeros((*mask.shape, 3), dtype=np.uint8)
    picture[mask] = colour
    return picture


@pytest.fixture
def templates(tmp_path):
    path = tmp_path / "timer_digits.npz"
    np.savez(path, **{name: as_rgb(shape(name)) for name in GLYPH_SEEDS})
    return load_templates(path)


def frame_showing(text: str, colour=WHITE, label=TIME_LEFT_COLOUR) -> np.ndarray:
    image = np.zeros((2400, 1080, 3), dtype=np.uint8)
    left, top, right, bottom = LABEL_BOX
    image[top + 10 : top + 20, left + 20 : left + 60] = label
    left, top, right, bottom = NEXT_TEXT_BOX
    image[top:bottom, left:right] = NEXT_TEXT_COLOUR  # the card tray's "Next:"
    x, top = DIGITS_BOX[0] + 4, DIGITS_BOX[1]
    for char in text:
        mask = shape("colon" if char == ":" else char)
        image[top : top + HEIGHT, x : x + mask.shape[1]][mask] = colour
        x += mask.shape[1] + 3
    return image


@pytest.mark.parametrize(("text", "seconds"), [("2:51", 171), ("1:06", 66), ("0:09", 9)])
def test_reads_the_time_left(templates, text, seconds):
    timer = read_timer(frame_showing(text), templates)
    assert timer.seconds_left == seconds and not timer.overtime


def test_a_speck_beside_the_digits_is_ignored(templates):
    image = frame_showing("1:51", label=OVERTIME_COLOUR)
    image[DIGITS_BOX[1] + 2 : DIGITS_BOX[1] + 4, DIGITS_BOX[2] - 6 : DIGITS_BOX[2] - 4] = WHITE
    assert read_timer(image, templates).seconds_left == 111


def test_reads_red_digits_in_the_last_thirty_seconds(templates):
    assert read_timer(frame_showing("0:08", colour=RED), templates).seconds_left == 8


def test_reads_overtime(templates):
    timer = read_timer(frame_showing("1:51", label=OVERTIME_COLOUR), templates)
    assert timer.seconds_left == 111 and timer.overtime


def test_no_label_means_no_match_on_screen(templates):
    assert not match_on_screen(frame_showing("2:51", label=(0, 0, 0)), templates)


def test_parse_clock_refuses_shapes_that_are_not_m_ss():
    assert parse_clock(["2", "colon", "5", "1"]) == 171
    assert parse_clock(["2", "5", "1"]) is None
    assert parse_clock(["2", "colon", "7", "1"]) is None
    assert parse_clock(["2", "colon", None, "1"]) is None


def test_a_match_is_on_screen_only_while_next_shows(templates):
    image = frame_showing("2:51")
    assert match_on_screen(image, templates)
    left, top, right, bottom = NEXT_TEXT_BOX
    image[top:bottom, left:right] = 0  # match over: the tray has gone, the timer stays
    assert read_timer(image, templates) is not None
    assert not match_on_screen(image, templates)
