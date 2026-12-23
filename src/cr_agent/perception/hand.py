"""Read which cards are in our hand (Phase 2, step 2b).

Each of the 4 hand slots and the small "next card" box sits at a fixed place on a
1080 x 2400 frame. We keep one reference picture of each deck card and pick the
reference that looks most like the slot.

"Looks most like" is normalized correlation on grey pixels: subtract each picture's
mean brightness and divide by its spread, then average the product. It is 1 for the
same picture, about 0 for unrelated ones. Taking out brightness and contrast matters
here, because a card we can't afford is drawn grey with a light veil over part of it.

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

# Below this correlation the slot is treated as holding no card. A first guess, to be
# set from the dev matches.
MIN_SCORE = 0.6
EVOLVED_SUFFIX = "_evo"
NEXT_PREFIX = "next_"


@dataclass(frozen=True)
class References:
    """Reference pictures stacked for fast comparison, one row per picture."""

    names: tuple[str, ...]  # card names, evolved looks already mapped to the base card
    pictures: np.ndarray  # (N, H, W) float32, normalized grey


@dataclass(frozen=True)
class Hand:
    slots: tuple[str | None, ...]  # the 4 hand slots, left to right
    next: str | None


def normalized_grey(pictures: np.ndarray) -> np.ndarray:
    """Grey, then zero mean and unit spread per picture. Works on (H, W, 3) or (N, H, W, 3)."""
    grey = pictures.astype(np.float32).mean(axis=-1)
    mean = grey.mean(axis=(-2, -1), keepdims=True)
    spread = grey.std(axis=(-2, -1), keepdims=True)
    return (grey - mean) / (spread + 1e-6)


def base_card(name: str) -> str:
    return name.removesuffix(EVOLVED_SUFFIX)


def make_references(pictures: dict[str, np.ndarray]) -> References:
    names = tuple(pictures)
    stacked = normalized_grey(np.stack([pictures[name] for name in names]))
    return References(tuple(base_card(name) for name in names), stacked)


def load_references(path: str | Path) -> tuple[References, References]:
    """Slot references and next-card references from one .npz file."""
    with np.load(path) as data:
        slot = {k: data[k] for k in data.files if not k.startswith(NEXT_PREFIX)}
        upcoming = {
            k.removeprefix(NEXT_PREFIX): data[k] for k in data.files if k.startswith(NEXT_PREFIX)
        }
    return make_references(slot), make_references(upcoming)


def scores(crop: np.ndarray, references: References) -> np.ndarray:
    """Correlation of one crop with every reference, shape (N,).

    Broadcasting: the crop (H, W) is multiplied with all N references (N, H, W) at once.
    """
    return (normalized_grey(crop)[None] * references.pictures).mean(axis=(1, 2))


def match_card(
    crop: np.ndarray, references: References, min_score: float = MIN_SCORE
) -> str | None:
    found = scores(crop, references)
    best = int(found.argmax())
    return references.names[best] if found[best] >= min_score else None


def crop(image: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    left, top, right, bottom = box
    return image[top:bottom, left:right]


def read_hand(
    image: np.ndarray, slot_refs: References, next_refs: References, min_score: float = MIN_SCORE
) -> Hand:
    """The 4 hand cards and the next card on one 1080 x 2400 RGB frame."""
    slots = tuple(match_card(crop(image, box), slot_refs, min_score) for box in SLOTS)
    return Hand(slots, match_card(crop(image, NEXT_BOX), next_refs, min_score))


def main() -> None:
    from cr_agent.capture.video import iter_video

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video")
    parser.add_argument("--refs", default="data/card_refs.npz")
    parser.add_argument("--every", type=float, default=1.0, help="seconds between readings")
    args = parser.parse_args()

    slot_refs, next_refs = load_references(args.refs)
    next_s = 0.0
    for frame in iter_video(args.video):
        if frame.timestamp_s >= next_s:
            hand = read_hand(frame.image, slot_refs, next_refs)
            cards = " | ".join(card or "-" for card in hand.slots)
            print(f"{frame.timestamp_s:7.2f} s  {cards}  next {hand.next or '-'}")
            next_s += args.every


if __name__ == "__main__":
    main()
