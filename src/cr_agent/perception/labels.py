"""Hand labels for the held-out test matches, and the readers' score against them.

Two steps, both run on the owner's Mac where the recordings are:

1. `sample` picks frames at random moments of the test matches (split = "test" in the
   manifest) while a match is on screen, saves each as a PNG with the opponent's name
   blacked out, and writes a labels file with every answer left blank.
2. The owner opens each PNG and types the true values into the labels file, without
   running the readers first, so the readers' guesses can't nudge the answers.
3. `score` runs every reader on the saved PNGs and compares with the labels.

Run:
  uv run python -m cr_agent.perception.labels sample --count 40
  uv run python -m cr_agent.perception.labels score
"""

import argparse
import random
import tomllib
from pathlib import Path

import av
import numpy as np

from cr_agent.capture.manifest import DEFAULT_MANIFEST, load_manifest
from cr_agent.capture.video import iter_video
from cr_agent.perception import elixir, hand, timer, towers

LABELS = Path("data/labels/test_labels.toml")
NAME_AREA = (0, 0, 445, 300)  # (left, top, right, bottom): opponent's name and clan
TOWERS = ("their_left", "their_king", "their_right", "our_left", "our_king", "our_right")
HOW_TO_FILL = """\
# Test-frame labels. Open each image and fill in what the screen really shows.
# elixir: whole number 0 to 10 (the digit by the bar).
# hand: the 4 cards left to right, then next: hog_rider, mighty_miner, firecracker,
#   cannon, earthquake, barbarian_barrel, skeletons, ice_spirit, or "-" for an empty
#   slot. An evolved card is the same card.
# timer: as shown, like "2:51"; overtime = true if the label says Overtime.
# towers: "up" or "down" for each.
# Leave a field as "" only if you really can't tell.
"""


def save_png(image: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with av.open(str(path), "w", format="image2") as out:
        stream = out.add_stream("png")
        stream.codec_context.height, stream.codec_context.width = image.shape[:2]
        stream.codec_context.pix_fmt = "rgb24"
        for packet in stream.encode(av.VideoFrame.from_ndarray(image, format="rgb24")):
            out.mux(packet)
        for packet in stream.encode():
            out.mux(packet)


def load_png(path: Path) -> np.ndarray:
    with av.open(str(path)) as container:
        return next(container.decode(video=0)).to_ndarray(format="rgb24")


def blank_entry(video: str, time_s: float, image: str) -> str:
    tower_fields = ", ".join(f'{name} = ""' for name in TOWERS)
    return f"""
[[frame]]
video = "{video}"
time_s = {time_s:.3f}
image = "{image}"
elixir = ""
hand = ["", "", "", ""]
next = ""
timer = ""
overtime = false
towers = {{ {tower_fields} }}
"""


def sample(count: int, seed: int, data_dir: Path, timer_templates: dict) -> None:
    if LABELS.exists():
        raise SystemExit(f"{LABELS} already exists; move it away first so labels aren't lost")
    rng = random.Random(seed)
    tests = [
        (recording.video, match)
        for recording in load_manifest(DEFAULT_MANIFEST)
        for match in recording.matches
        if match.split == "test"
    ]
    picks: dict[str, list[float]] = {}
    for i in range(count):
        video, match = tests[i % len(tests)]
        picks.setdefault(video, []).append(rng.uniform(match.start_s, match.end_s))
    entries = []
    for video, times in picks.items():
        wanted = sorted(times)
        for frame in iter_video(data_dir / video):
            if not wanted:
                break
            if frame.timestamp_s < wanted[0]:
                continue
            if frame.timestamp_s > wanted[0] + 2.0:
                wanted.pop(0)  # no match on screen near this moment; skip it
                continue
            if not timer.match_on_screen(frame.image, timer_templates):
                continue
            image = frame.image.copy()
            left, top, right, bottom = NAME_AREA
            image[top:bottom, left:right] = 0
            name = f"{Path(video).stem[-15:]}_{frame.timestamp_s:08.3f}.png"
            save_png(image, LABELS.parent / name)
            entries.append(blank_entry(video, frame.timestamp_s, name))
            wanted.pop(0)
    LABELS.write_text(HOW_TO_FILL + "".join(entries))
    print(f"{len(entries)} frames saved in {LABELS.parent}; fill in {LABELS}")


def score(refs_path: Path, badges_path: Path, timer_templates: dict) -> None:
    slot_refs, next_refs = hand.load_references(refs_path)
    badges = towers.load_badges(badges_path)
    with open(LABELS, "rb") as file:
        frames = tomllib.load(file)["frame"]
    tally: dict[str, list[int]] = {}  # part -> [right, checked, reader had no answer]

    def count(part: str, label, read) -> None:
        if label == "":
            return
        right, checked, unknown = tally.setdefault(part, [0, 0, 0])
        tally[part] = [right + (read == label), checked + 1, unknown + (read is None)]

    for entry in frames:
        image = load_png(LABELS.parent / entry["image"])
        if entry["elixir"] != "":
            count("elixir", int(entry["elixir"]), elixir.read_elixir(image))
        read_hand = hand.read_hand(image, slot_refs, next_refs)
        for label, read in zip(entry["hand"], read_hand.slots, strict=True):
            count("hand slot", label, read or "-")
        count("next card", entry["next"], read_hand.next or "-")
        clock = timer.read_timer(image, timer_templates)
        shown = (
            None if clock is None else f"{clock.seconds_left // 60}:{clock.seconds_left % 60:02d}"
        )
        count("timer", entry["timer"], shown)
        read_towers = towers.read_towers(image, badges)
        for name in TOWERS:
            standing = "up" if read_towers[name].standing else "down"
            count("tower", entry["towers"][name], standing)
    for part, (right, checked, unknown) in tally.items():
        print(f"{part:10} {right}/{checked} right ({right / checked:.1%}), {unknown} unknown")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=("sample", "score"))
    parser.add_argument("--count", type=int, default=40)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--timer-templates", type=Path, default=Path("data/timer_digits.npz"))
    parser.add_argument("--refs", type=Path, default=Path("data/card_refs.npz"))
    parser.add_argument("--badges", type=Path, default=Path("data/tower_badges.npz"))
    args = parser.parse_args()
    templates = timer.load_templates(args.timer_templates)
    if args.step == "sample":
        sample(args.count, args.seed, args.data_dir, templates)
    else:
        score(args.refs, args.badges, templates)


if __name__ == "__main__":
    main()
