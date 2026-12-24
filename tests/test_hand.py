"""Tests for cr_agent.perception.hand, on made-up card pictures."""

import numpy as np
import pytest

from cr_agent.perception.hand import (
    NEXT_BOX,
    SLOTS,
    load_references,
    make_references,
    read_hand,
)

CARDS = ("hog_rider", "cannon", "cannon_evo", "skeletons", "ice_spirit")


def picture(seed: int, height: int, width: int) -> np.ndarray:
    """A random blocky picture, different for each seed, standing in for card art."""
    rng = np.random.default_rng(seed)
    blocks = rng.integers(0, 256, size=(height // 10 + 1, width // 10 + 1, 3), dtype=np.uint8)
    return np.repeat(np.repeat(blocks, 10, axis=0), 10, axis=1)[:height, :width]


def size(box):
    left, top, right, bottom = box
    return bottom - top, right - left


def art(height, width):
    return {name: picture(i, height, width) for i, name in enumerate(CARDS)}


@pytest.fixture
def refs():
    return make_references(art(*size(SLOTS[0]))), make_references(art(*size(NEXT_BOX)))


def frame_with(slot_cards, next_card):
    image = np.zeros((2400, 1080, 3), dtype=np.uint8)
    slot_art, next_art = art(*size(SLOTS[0])), art(*size(NEXT_BOX))
    for (left, top, right, bottom), card in zip(SLOTS, slot_cards, strict=True):
        if card:
            image[top:bottom, left:right] = slot_art[card]
    left, top, right, bottom = NEXT_BOX
    image[top:bottom, left:right] = next_art[next_card]
    return image


def test_reads_the_four_slots_and_the_next_card(refs):
    hand = read_hand(
        frame_with(["hog_rider", "cannon", "skeletons", "ice_spirit"], "cannon"), *refs
    )
    assert hand.slots == ("hog_rider", "cannon", "skeletons", "ice_spirit")
    assert hand.next == "cannon"


def test_an_evolved_card_counts_as_the_base_card(refs):
    hand = read_hand(
        frame_with(["cannon_evo", "hog_rider", "skeletons", "ice_spirit"], "cannon"), *refs
    )
    assert hand.slots[0] == "cannon"


def test_a_card_we_cannot_afford_is_still_recognised(refs):
    image = frame_with(["hog_rider", "cannon", "skeletons", "ice_spirit"], "cannon")
    left, top, right, bottom = SLOTS[0]
    card = image[top:bottom, left:right].astype(np.float32)
    grey = card.mean(axis=2, keepdims=True).repeat(3, axis=2)
    grey[: (bottom - top) // 2] = 0.65 * grey[: (bottom - top) // 2] + 95  # the light veil
    image[top:bottom, left:right] = grey.clip(0, 255).astype(np.uint8)
    assert read_hand(image, *refs).slots[0] == "hog_rider"


def test_an_empty_slot_reads_as_no_card(refs):
    image = frame_with([None, "cannon", "skeletons", "ice_spirit"], "cannon")
    left, top, right, bottom = SLOTS[0]
    image[top:bottom, left:right] = picture(99, bottom - top, right - left)  # unrelated texture
    assert read_hand(image, *refs).slots[0] is None


def test_references_load_from_one_file(tmp_path):
    path = tmp_path / "card_refs.npz"
    np.savez(path, hog_rider=picture(0, 150, 150), next_hog_rider=picture(0, 68, 72))
    slot_refs, next_refs = load_references(path)
    assert slot_refs.names == ("hog_rider",) and slot_refs.tiles.shape == (1, 5, 5, 30, 30)
    assert next_refs.names == ("hog_rider",) and next_refs.tiles.shape == (1, 5, 5, 13, 14)


def test_a_tapped_card_raised_out_of_its_box_is_still_read(refs):
    image = frame_with(["hog_rider", "cannon", "skeletons", "ice_spirit"], "cannon")
    left, top, right, bottom = SLOTS[1]
    card = image[top:bottom, left:right].copy()
    image[top:bottom, left:right] = 0
    image[top - 32 : bottom - 32, left:right] = card
    assert read_hand(image, *refs).slots[1] == "cannon"


def test_a_hard_veil_edge_does_not_outweigh_the_card(refs):
    image = frame_with(["hog_rider", "cannon", "skeletons", "ice_spirit"], "cannon")
    left, top, right, bottom = SLOTS[2]
    card = image[top:bottom, left:right].astype(np.float32).mean(axis=2, keepdims=True)
    card = card.repeat(3, axis=2) * 0.3  # faint picture
    card[:, : (right - left) * 2 // 3] += 170  # bright veil with a hard edge
    image[top:bottom, left:right] = card.clip(0, 255).astype(np.uint8)
    assert read_hand(image, *refs).slots[2] == "skeletons"
