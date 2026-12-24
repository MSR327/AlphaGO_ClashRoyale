"""Read the match timer, and whether a match is on screen (Phase 2, step 2c).

The timer sits top right as m:ss. Its digits are not at fixed places: the text is
centred and a "1" is narrower than other digits, so the reader first finds digit-
coloured pixels, splits them into glyphs at empty columns, and then names each glyph
by comparing it with a saved picture (template) of every digit and the colon.

Digits are white, except in the last 30 seconds of regular time and of overtime, when
they flash red every other second. Specks a few pixels wide sometimes show near the
digits in overtime; glyphs narrower than MIN_GLYPH_WIDTH are ignored. The label above
reads "Time left:" (pale yellow) or "Overtime" (orange on a red panel).

A match is on screen when the label shows, the timer reads as a valid m:ss, and the
card tray's "Next:" text is in place. The timer alone stays up for several seconds
after a match ends; "Next:" leaves within about a second. The other readers should
only be trusted while a match is on screen.

The digit templates are game art, so they stay out of git: data/timer_digits.npz
holds one RGB array per glyph, keyed "0" to "9" and "colon", all the same height.

Run: uv run python -m cr_agent.perception.timer data/sync1.mp4 --every 5
"""

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# (left, top, right, bottom) on a 1080 x 2400 frame.
DIGITS_BOX = (921, 137, 1055, 185)
LABEL_BOX = (895, 95, 1075, 130)

TIME_LEFT_COLOUR = (245, 233, 181)
OVERTIME_COLOUR = (247, 148, 5)
COLOUR_TOLERANCE = 40  # largest RGB distance for a pixel to count as label-coloured
MIN_LABEL_PIXELS = 40  # label pixels needed to say the label is there

# The "Next:" text beside the next-card box. On dev matches it showed 1,388 matching
# pixels (median) while the clock ran, and under 100 once a match was over.
NEXT_TEXT_BOX = (45, 2212, 165, 2245)
NEXT_TEXT_COLOUR = (220, 220, 208)
MIN_NEXT_TEXT_PIXELS = 1000

MIN_AGREEMENT = 0.8  # share of pixels a glyph must share with its best template
MAX_WIDTH_RATIO = 1.4  # a glyph this much wider or narrower than a template can't be it
MIN_GLYPH_WIDTH = 5  # narrower shapes are specks, not glyphs (the colon is about 8)
GLYPHS = ("0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "colon")


@dataclass(frozen=True)
class Timer:
    seconds_left: int
    overtime: bool


def digit_mask(pixels: np.ndarray) -> np.ndarray:
    """True where a pixel is digit-coloured: near white, or the bright red of the last 30 s."""
    rgb = pixels.astype(np.int16)
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    white = (red > 220) & (green > 220) & (blue > 220)
    bright_red = (red > 200) & (green < 70) & (blue < 70)
    return white | bright_red


def load_templates(path: str | Path) -> dict[str, np.ndarray]:
    """Digit masks from one .npz file of RGB glyph pictures."""
    with np.load(path) as data:
        return {name: digit_mask(data[name]) for name in GLYPHS if name in data.files}


def split_glyphs(mask: np.ndarray) -> list[np.ndarray]:
    """Cut a mask into glyphs at columns with no digit pixels, left to right."""
    used = mask.any(axis=0)
    glyphs, start = [], None
    for x, on in enumerate([*used, False]):
        if on and start is None:
            start = x
        elif not on and start is not None:
            if x - start >= MIN_GLYPH_WIDTH:
                glyphs.append(mask[:, start:x])
            start = None
    return glyphs


def agreement(glyph: np.ndarray, template: np.ndarray) -> float:
    """Share of pixels that agree once the glyph is stretched to the template's size."""
    height, width = template.shape
    rows = np.arange(height) * glyph.shape[0] // height
    cols = np.arange(width) * glyph.shape[1] // width
    return float((glyph[rows][:, cols] == template).mean())


def name_glyph(glyph: np.ndarray, templates: dict[str, np.ndarray]) -> str | None:
    best_name, best = None, MIN_AGREEMENT
    for name, template in templates.items():
        ratio = glyph.shape[1] / template.shape[1]
        if not 1 / MAX_WIDTH_RATIO <= ratio <= MAX_WIDTH_RATIO:
            continue
        score = agreement(glyph, template)
        if score >= best:
            best_name, best = name, score
    return best_name


def parse_clock(names: list[str | None]) -> int | None:
    """Seconds from glyph names like ["2", "colon", "5", "1"], or None if not m:ss."""
    if None in names or names.count("colon") != 1:
        return None
    colon = names.index("colon")
    minutes, seconds = names[:colon], names[colon + 1 :]
    if len(minutes) != 1 or len(seconds) != 2:
        return None
    value = int(minutes[0]) * 60 + int(seconds[0]) * 10 + int(seconds[1])
    return value if int(seconds[0]) < 6 else None


def crop(image: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    left, top, right, bottom = box
    return image[top:bottom, left:right]


def colour_pixels(pixels: np.ndarray, colour: tuple[int, int, int]) -> int:
    distance = np.sqrt(((pixels.astype(np.float32) - np.array(colour)) ** 2).sum(axis=-1))
    return int((distance < COLOUR_TOLERANCE).sum())


def read_timer(image: np.ndarray, templates: dict[str, np.ndarray]) -> Timer | None:
    """The timer on one 1080 x 2400 RGB frame, or None when no match is on screen."""
    label = crop(image, LABEL_BOX)
    overtime = colour_pixels(label, OVERTIME_COLOUR) >= MIN_LABEL_PIXELS
    if not overtime and colour_pixels(label, TIME_LEFT_COLOUR) < MIN_LABEL_PIXELS:
        return None
    glyphs = split_glyphs(digit_mask(crop(image, DIGITS_BOX)))
    seconds = parse_clock([name_glyph(glyph, templates) for glyph in glyphs])
    return None if seconds is None else Timer(seconds, overtime)


def next_text_showing(image: np.ndarray) -> bool:
    return colour_pixels(crop(image, NEXT_TEXT_BOX), NEXT_TEXT_COLOUR) >= MIN_NEXT_TEXT_PIXELS


def match_on_screen(image: np.ndarray, templates: dict[str, np.ndarray]) -> bool:
    """True while a match is being played: timer, its label, and the card tray's "Next:"."""
    return next_text_showing(image) and read_timer(image, templates) is not None


def main() -> None:
    from cr_agent.capture.video import iter_video

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video")
    parser.add_argument("--templates", default="data/timer_digits.npz")
    parser.add_argument("--every", type=float, default=5.0, help="seconds between readings")
    parser.add_argument("--start", type=float, default=0.0, help="first second to read")
    parser.add_argument("--end", type=float, default=float("inf"), help="last second to read")
    args = parser.parse_args()

    templates = load_templates(args.templates)
    next_s = args.start
    for frame in iter_video(args.video):
        if frame.timestamp_s > args.end:
            break
        if frame.timestamp_s >= next_s:
            timer = read_timer(frame.image, templates)
            if timer is None:
                shown = "no match on screen"
            else:
                minutes, seconds = divmod(timer.seconds_left, 60)
                shown = f"{minutes}:{seconds:02d}" + (" overtime" if timer.overtime else "")
            print(f"{frame.timestamp_s:7.2f} s  {shown}")
            next_s += args.every


if __name__ == "__main__":
    main()
