"""Tests for cr_agent.perception.towers, on painted frames with made-up badges."""

import numpy as np
import pytest

from cr_agent.perception.towers import (
    KING,
    KING_BADGE_X,
    KING_BADGE_X_WITH_BAR,
    KING_BAR_FROM_BADGE,
    KING_BAR_SHIFT_Y,
    OUR_EMPTY,
    OUR_FILL,
    PRINCESS,
    THEIR_EMPTY,
    THEIR_FILL,
    load_badges,
    read_towers,
)

GOLD = (228, 196, 58)
SIZES = {"princess": (40, 40), "king": (50, 57), "king_bar": (54, 52)}


def badge(name: str) -> np.ndarray:
    """A made-up gold badge: a different blocky shape for each kind."""
    height, width = SIZES[name]
    rng = np.random.default_rng(len(name))
    shape = np.repeat(np.repeat(rng.random((height // 4 + 1, width // 4 + 1)) > 0.4, 4, 0), 4, 1)
    picture = np.zeros((height, width, 3), dtype=np.uint8)
    picture[shape[:height, :width]] = GOLD
    return picture


@pytest.fixture
def badges(tmp_path):
    path = tmp_path / "tower_badges.npz"
    np.savez(path, **{name: badge(name) for name in SIZES})
    return load_badges(path)


def paint(image, picture, x, y):
    image[y : y + picture.shape[0], x : x + picture.shape[1]] = picture


def paint_bar(image, rows, x_range, health, ours):
    fill, empty = (OUR_FILL, OUR_EMPTY) if ours else (THEIR_FILL, THEIR_EMPTY)
    split = x_range[0] + round(health * (x_range[1] - x_range[0]))
    image[rows[0] : rows[1], x_range[0] : x_range[1]] = empty
    image[rows[0] : rows[1], x_range[0] : split] = np.mean(fill, axis=0).astype(np.uint8)


def full_board(health=0.6):
    """All four princess towers at `health`, both kings without a bar."""
    image = np.zeros((2400, 1080, 3), dtype=np.uint8)
    for place in PRINCESS.values():
        y = place.badge_y_range[0] + 8
        paint(image, badge("princess"), place.badge_x, y)
        rows = (y + place.bar_rows[0], y + place.bar_rows[1])
        paint_bar(image, rows, (place.bar_x[0] + 6, place.bar_x[1]), health, place.ours)
    paint(image, badge("king"), KING_BADGE_X, 150)
    paint(image, badge("king"), KING_BADGE_X, 1736)
    return image


def test_reads_standing_towers_and_their_health(badges):
    towers = read_towers(full_board(0.6), badges)
    for name in PRINCESS:
        assert towers[name].standing
        assert towers[name].health == pytest.approx(0.6, abs=0.05)
    assert towers["their_king"].health == 1.0 and towers["our_king"].health == 1.0


def test_a_tower_without_its_badge_is_down(badges):
    image = full_board()
    place = PRINCESS["their_left"]
    image[place.badge_y_range[0] : place.badge_y_range[1] + 60, 100:330] = (120, 110, 100)
    towers = read_towers(image, badges)
    assert not towers["their_left"].standing and towers["their_left"].health is None
    assert towers["their_right"].standing


def test_a_king_with_an_open_bar_reads_its_health(badges):
    image = full_board()
    image[1700:1800, 400:700] = 0  # take away the badge-only look
    y = 1736 + KING_BAR_SHIFT_Y
    paint(image, badge("king_bar"), KING_BADGE_X_WITH_BAR, y)
    bar_rows = KING["our_king"][1]
    rows = (y + bar_rows[0], y + bar_rows[1])
    left = KING_BADGE_X_WITH_BAR + KING_BAR_FROM_BADGE[0]
    bar_x = (left, KING_BADGE_X_WITH_BAR + KING_BAR_FROM_BADGE[1])
    paint_bar(image, rows, (left + 10, bar_x[1]), 0.3, ours=True)
    king = read_towers(image, badges)["our_king"]
    assert king.standing and king.health == pytest.approx(0.3, abs=0.05)


def test_a_covered_king_badge_still_counts_as_standing(badges):
    image = full_board()
    image[1700:1800, 400:700] = (120, 110, 100)  # the emote menu, say
    king = read_towers(image, badges)["our_king"]
    assert king.standing and king.health is None
