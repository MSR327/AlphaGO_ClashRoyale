# Phase 2 design note: Perception

- **Status:** In progress. The state format is ADR 0007 (Proposed). All Phase 2 work goes
  in one pull request, one commit per step.
- **Question:** How do we turn pixels into a game state?
- **Gate:** State matches hand labels on held-out frames, at an agreed target.

## Why this phase exists

Every later phase reads the game through this one. The rule-based bot (Phase 3)
decides from the state, imitation learning (Phase 4) learns "in this state, the human
did this", and RL (Phase 5) gets its reward from it (tower damage, wins). If the state
is wrong, those phases learn from wrong data and we can't tell why they fail. So this
phase builds the reader and, just as important, a way to measure how often it is right.

## What a game state is (proposal)

Some of the game is visible on screen and some is hidden. Perception reads only what is
visible. Hidden facts (the opponent's elixir and hand) are worked out over time from
what was seen, which is state tracking, a later step.

| Part | Where on screen | Values |
| --- | --- | --- |
| Match timer | top right | seconds left, plus whether it is overtime |
| Own elixir | bar under the cards | whole number 0 to 10 |
| Own hand | card tray | which of our 8 deck cards is in each of the 4 slots, plus the next card |
| Towers | three per side | standing or destroyed, and health where it is shown |
| Units on the arena | anywhere in the arena | for each one: card type, side (ours or theirs), position on the 18 x 32 tile grid |

Left out for now: unit health, spells in flight, and emotes. Add them only when a later
phase shows it needs them.

The format is recorded in ADR 0007 (Proposed); it is easy to change while nothing
reads it yet.

## The main idea: two kinds of reading

The screen has two very different parts.

**Fixed regions.** The timer, elixir bar, card tray and tower health always sit in the
same pixels on this phone (1080 x 2400). Phase 1 already relies on this: `CARD_TRAY`
in `capture/sync.py` is a fixed crop. In a fixed crop the question is small and closed,
for example "which of 8 known cards is this?" or "how much of this bar is pink?". Simple
methods answer that without any training:

- **Counting pixels** for the elixir bar: fraction of the bar that is elixir-coloured,
  times 10.
- **Nearest reference** for cards: keep one cropped picture of each deck card, and pick
  the reference that differs least from the slot.
- **Digit templates or OCR** for the timer and tower numbers.

These run in well under a millisecond on the Mac, and a wrong answer is easy to debug
because we can look at the crop.

**The arena.** Units move, overlap, animate, face both ways and come in many types.
There is no fixed crop to compare. This is what an **object detector** is for: a neural
network that takes an image and returns boxes, each with a class and a confidence
score. YOLO-family detectors are the usual choice; a "nano" size runs on a laptop and
trains on a free cloud GPU.

Alternatives to this split:

- **No explicit state: feed raw pixels to the policy** and let one network learn
  everything. Fewer parts, but it needs far more data than we will have, and when it
  fails we can't tell whether it misread the screen or chose badly. The roadmap leans
  away from it for these reasons.
- **One detector for everything**, cards and elixir included. Uniform, but it spends
  labels and training on parts that pixel rules already read exactly.

## How we know it works: labels and a held-out set

The gate needs hand labels: frames where a person wrote down the true state. We
measure the reader against them.

The trap here is **leakage**. Frames a few milliseconds apart look almost the same. If
we tune a method on some frames of a match and test on other frames of the same match,
the test mostly checks frames the method has already seen, and the score comes out
too high. So the held-out set is **whole matches** never used while building or
tuning.

Today only one match counts as data (`sync1.mp4`, Training Camp). That is enough to
build and tune on, but not to test. We need at least one more Training Camp match,
recorded the same way with the same deck, kept aside as the test match.

Labels for the fixed regions can be a small text file per labelled frame (timer,
elixir, hand), written while looking at the frame. Labelling arena units means drawing
boxes, which needs a tool; we pick one when that step starts.

### Free labels from the touch log

The touch log already says when we played a card and where. A moment later our unit
appears at that spot. So each placement gives a partly labelled frame for nothing:
"our Hog Rider, near this tile, at this time". It covers only our own units, but it
can check the detector and seed its training set.

### A second way to know the elixir

The owner's idea: elixir refills at a known rate, faster late in the match (double
elixir, then more in overtime). So we can also *predict* the elixir from the clock:
start at the known amount, add the refill rate times the time passed, and subtract the
cost of each card played (the touch log says when, the hand reader says which card).
This prediction and the bar reading come from different evidence, so where they
disagree one of them is wrong, which makes it a check that needs no hand labels. It
also gives a value between frames, which is how state tracking will later fill in the
opponent's elixir, which no frame shows.

The refill rates are measured on the recording rather than taken from memory: count
the frames between whole-number steps of the bar while no card is played.

## Plan

Smallest working loop first: each step reads one part of the state, on real frames,
with a measured accuracy, before the next step starts.

| Step | Reads | Method | Checked by |
| --- | --- | --- | --- |
| 2a | Own elixir | pixel counting in a fixed crop | labelled frames, exact match |
| 2b | Own hand and next card | nearest reference crop | labelled frames, per slot |
| 2c | Timer and towers | digit templates or OCR | labelled frames |
| 2d | Arena units | object detector, trained in the cloud | boxes on the test match |

Steps 2a to 2c need no machine learning. Step 2d is the big one and gets its own short
addendum to this note before work starts, covering where the training images come
from (hand labels, the touch log, or synthetic images built from cut-out unit sprites
as KataCR did), which detector, and Colab or Kaggle.

Prior work, to read before 2d: KataCR used the same phone resolution (1080 x 2400). It
splits the screen into the same three parts (timer, arena, hand), reads cards and
elixir with small classifiers, and finds units with YOLOv8 detectors trained on a
generated dataset of about 150 unit types. Its dataset is public
(github.com/wty-yy/Clash-Royale-Detection-Dataset).

## Study for this phase

- **From scratch: broadcasting and vectorised NumPy** (carried over from Phase 1). Step
  2a is the exercise: count elixir pixels in one line instead of a loop.
- **From scratch: held-out sets and leakage.** Why the test set is whole matches.
- **From scratch: tensors and what a detector outputs**, at step 2d: boxes, classes,
  confidence, and removing overlapping boxes.
- **Refresher: the training loop**, written by hand once at step 2d.

## Decisions carried from Phase 1

- **Resolution:** keep recording at the full 1080 x 2400. Fixed crops cost nothing at
  full size, and the detector can shrink its input itself. Revisit if disk space or
  decode speed becomes a problem.

## Gate targets

Measured on the test match, which is never used while building or tuning:

| Part | Target |
| --- | --- |
| Own elixir | exact on 95% of labelled frames |
| Own hand | right on 99% of card slots |
| Timer | right on 99% of labelled frames |
| Towers | standing or destroyed right on 99% of labelled frames |
| Arena units | set in the 2d addendum |

These are a starting point. If a target turns out too easy or too hard to judge, we
change it here and say why.

## How many frames per second perception needs

Asked by the owner. Different parts change at different speeds:

- Elixir rises by one about every few seconds at the slowest rate, and a card play
  changes the hand once. A few frames per second is plenty for these.
- Units move continuously, and a fast troop crosses a tile in well under a second. The
  bot needs to see a push early enough to answer it.
- Each frame read costs time. The Mac must read a frame before the next one arrives,
  so the rate we can afford depends on how long the detector takes (measured in 2d).

So the answer is set by the slowest reader, the detector, and by how fast the bot must
react, which is the latency budget set in Phase 3. For now we read every frame of the
recordings offline, where speed doesn't matter, and measure each reader's time per
frame so Phase 3 can choose.

## Deck

Hog Rider with Earthquake, Firecracker and Mighty Miner (the owner's Hog Cycle
variant), used in the `sync1.mp4` match. The test match must use the same deck. The
other four cards are listed here once read off the recording.

## Still open

- **The full list of 8 cards**, read off the recording.
- **The refill rates**, measured as above.
