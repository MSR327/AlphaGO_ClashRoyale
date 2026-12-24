"""Read which cards are in our hand (Phase 2, step 2b).

Each of the 4 hand slots and the small "next card" box sits at a fixed place on a
1080 x 2400 frame. We keep one reference picture of each deck card and pick the
reference that looks most like the slot.

"Looks most like" is normalized correlation on grey pixels: subtract a picture's mean
brightness and divide by its spread, then average the product. It is 1 for the same
picture, about 0 for unrelated ones. Taking out brightness and contrast matters here,
because a card we can't afford is drawn grey with a light veil over part of it.

The veil has a hard edge, and over the whole card that edge can outweigh the faint
picture under it. So the card is cut into a 5 x 5 grid of tiles, each tile is
correlated on its own, and the score is the median over tiles: tiles that the edge
crosses are outvoted by the clean ones.

A card that is tapped rises 32 px out of its box, so a slot that matches nothing is
tried once more 32 px higher.

A slot can also hold no card for a moment (a card was just played, a new one is
sliding in, or one is being dragged). Then no reference correlates well, and the
reader answers None.

The reference pictures are game art, so they stay out of git: data/card_refs.npz holds
one array per card, named after the card ("hog_rider", "cannon_evo") for the slot size
and with "next_" in front for the next-card box. Evolved looks count as the same card.

Run: uv run python -m cr_agent.perception.hand data/sync1.mp4 --refs data/card_refs.npz
"""

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# (left, top, right, bottom) on a 1080 x 2400 frame, right and bottom exclusive.
SLOTS = (
    (262, 2092, 412, 2242),
    (465, 2092, 615, 2242),
    (668, 2092, 818, 2242),
    (871, 2092, 1021, 2242),
)
NEXT_BOX = (65, 2279, 137, 2347)

# Below this median tile correlation the slot is treated as holding no card. On four dev
# matches empty slots scored at most 0.14 and still cards at least 0.42 (0.31 under the
# "No card selected" banner). 0.35 also drops the two cards misread while flying in.
MIN_SCORE = 0.35
GRID = 5  # tiles per side
SPREAD_FLOOR = 3.0  # added to each tile's spread, so flat tiles don't blow up
SELECTED_RISE = 32  # pixels a tapped card rises
EVOLVED_SUFFIX = "_evo"
NEXT_PREFIX = "next_"


@dataclass(frozen=True)
class References:
    """Reference pictures stacked for fast comparison, one row per picture."""

    names: tuple[str, ...]  # card names, evolved looks already mapped to the base card
    tiles: np.ndarray  # (N, GRID, GRID, tile height, tile width) float32, normalized grey


@dataclass(frozen=True)
class Hand:
    slots: tuple[str | None, ...]  # the 4 hand slots, left to right
    next: str | None


def normalized_tiles(pictures: np.ndarray) -> np.ndarray:
    """Cut grey pictures into GRID x GRID tiles, each with zero mean and unit spread.

    Takes (..., H, W, 3) and returns (..., GRID, GRID, H // GRID, W // GRID). Pixels past
    a whole number of tiles are dropped.
    """
    grey = pictures.astype(np.float32).mean(axis=-1)
    height, width = grey.shape[-2] // GRID, grey.shape[-1] // GRID
    grey = grey[..., : GRID * height, : GRID * width]
    tiles = grey.reshape(*grey.shape[:-2], GRID, height, GRID, width).swapaxes(-3, -2)
    mean = tiles.mean(axis=(-2, -1), keepdims=True)
    spread = tiles.std(axis=(-2, -1), keepdims=True)
    return (tiles - mean) / (spread + SPREAD_FLOOR)


def base_card(name: str) -> str:
    return name.removesuffix(EVOLVED_SUFFIX)


def make_references(pictures: dict[str, np.ndarray]) -> References:
    names = tuple(pictures)
    tiles = normalized_tiles(np.stack([pictures[name] for name in names]))
    return References(tuple(base_card(name) for name in names), tiles)


def load_references(path: str | Path) -> tuple[References, References]:
    """Slot references and next-card references from one .npz file."""
    with np.load(path) as data:
        slot = {k: data[k] for k in data.files if not k.startswith(NEXT_PREFIX)}
        upcoming = {
            k.removeprefix(NEXT_PREFIX): data[k] for k in data.files if k.startswith(NEXT_PREFIX)
        }
    return make_references(slot), make_references(upcoming)


def scores(crop: np.ndarray, references: References) -> np.ndarray:
    """Median tile correlation of one crop with every reference, shape (N,).

    Broadcasting: the crop's tiles (GRID, GRID, h, w) are multiplied with all N
    references' tiles (N, GRID, GRID, h, w) at once.
    """
    per_tile = (normalized_tiles(crop)[None] * references.tiles).mean(axis=(-2, -1))
    return np.median(per_tile.reshape(len(references.names), -1), axis=1)


def match_card(
    crop: np.ndarray, references: References, min_score: float = MIN_SCORE
) -> str | None:
    found = scores(crop, references)
    best = int(found.argmax())
    return references.names[best] if found[best] >= min_score else None


def crop(image: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    left, top, right, bottom = box
    return image[top:bottom, left:right]


def raised(box: tuple[int, int, int, int], pixels: int) -> tuple[int, int, int, int]:
    left, top, right, bottom = box
    return left, top - pixels, right, bottom - pixels


def read_slot(image: np.ndarray, box, references: References, min_score: float) -> str | None:
    card = match_card(crop(image, box), references, min_score)
    if card is None:  # maybe tapped, and raised out of its box
        card = match_card(crop(image, raised(box, SELECTED_RISE)), references, min_score)
    return card


def read_hand(
    image: np.ndarray, slot_refs: References, next_refs: References, min_score: float = MIN_SCORE
) -> Hand:
    """The 4 hand cards and the next card on one 1080 x 2400 RGB frame."""
    slots = tuple(read_slot(image, box, slot_refs, min_score) for box in SLOTS)
    return Hand(slots, match_card(crop(image, NEXT_BOX), next_refs, min_score))


def main() -> None:
    from cr_agent.capture.video import iter_video

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video")
    parser.add_argument("--refs", default="data/card_refs.npz")
    parser.add_argument("--every", type=float, default=1.0, help="seconds between readings")
    parser.add_argument("--start", type=float, default=0.0, help="first second to read")
    parser.add_argument("--end", type=float, default=float("inf"), help="last second to read")
    args = parser.parse_args()

    slot_refs, next_refs = load_references(args.refs)
    next_s = args.start
    for frame in iter_video(args.video):
        if frame.timestamp_s > args.end:
            break
        if frame.timestamp_s >= next_s:
            hand = read_hand(frame.image, slot_refs, next_refs)
            cards = " | ".join(card or "-" for card in hand.slots)
            print(f"{frame.timestamp_s:7.2f} s  {cards}  next {hand.next or '-'}")
            next_s += args.every


if __name__ == "__main__":
    main()
