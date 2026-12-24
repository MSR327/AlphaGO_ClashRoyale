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

The manifest marks held-out matches with `split = "test"`; every other match is
`dev`, free to build and tune on. Under ADR 0008 the owner's own phone recordings count
as data (27 files, 94 matches, 34 with this exact deck), so three full matches with the
deck are held out: one Ranked and two Trophy Road, two of them with overtime. They have
no touch logs, which testing doesn't need.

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

## What the hand looks like (measured on dev matches)

- Four 150 x 150 slots at y 2092 to 2242 (x from 262, 465, 668, 871) and a 72 x 68
  next-card box at (65, 2279). The same in sync1.mp4 and the phone recordings.
- A card we can't afford loses its colour, and a light veil covers the share of the
  cost still missing. So the reader compares grey pictures after taking out brightness
  and contrast (normalized correlation), rather than raw colours.
- After a play the slot is empty for about 1.5 s, then the new card flies in from the
  next-card box, small and growing, passing over other slots, and settles in about
  0.25 s. A tapped card rises 32 px; a dragged card leaves with the
  finger. In all these moments the reader should answer "no card" rather than guess.
- A red "No card selected" banner can lie across the cards for about 2 s.
- First result, whole-card correlation at threshold 0.6 on four dev matches (about
  43,000 frames): no wrong card on a card sitting still, and every one of 130 refills
  agreed with the next-card box. But it said "no card" on 23 to 29% of slot readings,
  over half of them on cards really there: tapped cards (raised 32 px) and greyed ones,
  whose veil edge outweighed the faint picture. Second version: correlate a 5 x 5 grid
  of tiles and take the median, and retry a slot 32 px higher. Offline on a sample, this
  missed 0.3% of greyed cards instead of 29%, with no wrong cards.
- Second version on the same four matches, every frame, threshold 0.35: "no card" on
  7 to 10% of slot readings, nearly all truly empty slots or cards in flight; 4 misses in
  about 126,800 readings of cards sitting still, none wrong; the next-card box never
  wrong or missed; all 130 refills agree with the next-card box. The method was chosen
  on these matches, so two other dev matches check it before the test matches do.
- Firecracker and Cannon have evolved looks, kept as extra references for the same card.
- About 33 of the phone matches use Goblins in place of Skeletons, so Goblins has a
  reference too.

Label-free checks for the hand reader, because the game's card cycle is strict: the
four slots always hold four different cards from the deck, and the card that fills a
slot after a play must be the one the next-card box showed before it.

## Check on two dev matches not used for tuning

Every frame of one Hog match (14 Dec) and one Goblins match (20 Nov), about 26,000
frames:

- Hand: no wrong card and no miss on about 73,400 readings of cards sitting still;
  tapped cards missed 2.15% of the time, never more than 4 frames in a row; every
  checked refill (90) agreed with the next-card box. The only wrong names were 8
  readings after the match ended, over the empty arena.
- Elixir: never too high, too low on 9 frames (1 to 3 at a time). Unknown on about 7%,
  nearly all spend animations. On the Hog match, "Elixir bar is full!" (and a light
  sweeping along a full bar) made 120 frames unknown where the answer was 10; the
  reader now reads that case as 10, with no other change on either match.
- Off the battle screen the elixir reader often answers 0 (dark blue menus), so it
  can't tell on its own whether a match is on screen.
- Both readers should only be asked during a match. Telling "a match is on screen"
  comes with the timer reader (step 2c), and test scoring counts frames after the hand
  leaves the screen separately.

## What the timer looks like (measured on dev matches)

- Digits m:ss inside (921, 137, 1055, 185), about 40 px tall. The text is centred and
  "1" is narrow, so digits move: the reader splits digit-coloured pixels into glyphs at
  empty columns and names each by comparing it with a saved template.
- Digits are white, but flash red every other second in the last 30 seconds of
  regular time and of overtime. The label reads "Time left:" (pale yellow) or "Overtime" (orange on a
  red panel); overtime counts down from 2:00.
- "A match is on screen" = the label shows, the digits read as a valid m:ss, and the
  card tray's "Next:" text is in place. The elixir and hand readers are only trusted
  then.
- Check on 14 dev segments: 99.3% of in-match samples read, 99.9% agreeing with the
  video clock, no wrong reading, overtime always right; no menu, loading, result or
  reload screen read as a match. But for up to 8 s after a match ends ("Match Over!",
  clock frozen) it still says a match is on screen, which is where the hand reader
  named cards over an empty arena. Requiring "Next:" too cuts that to about 1 s in 9
  of 11 match ends (2.5 s in the other 2); it was missing on only 7 of 13,961 samples
  while the clock ran, all at the moment a match ended. Ignoring specks under 5 px
  raised in-match timer reads to 99.94%.

## What the towers look like (measured on dev matches)

- Each standing tower shows a gold level badge; when the tower falls, badge, bar and
  number vanish and rubble stays (its art depends on the skin, so the reader doesn't
  look at it). The badge's height depends on the tower skin, so the reader searches a
  small range of positions for the best overlap of gold pixels with a saved badge.
  Standing if the overlap is 0.55 or more: on dev frames standing towers fell below it
  0.9% of the time (covered by units or effects) and fallen ones never reached it.
- Health is the share of the bar filled from the left, not the number, which depends
  on the tower's level. Princess bars show from the start. A king shows only its badge
  until it is first damaged or a princess tower falls; then a bar opens and the badge
  moves left.
- Crown counts appear only for 2 to 3.5 s after a tower falls, and first show the old
  count. The reader leaves them out: they follow from which princess towers are down.
- A single frame can miss a badge (screen shake, card-name banners, the emote menu),
  so "down" should be believed only after about 3 s of absence; false "down" runs on
  dev matches lasted at most 2 s for princess towers. That is state tracking's job.
  Kings are always reported standing, since a king falling ends the match.
- First check (sync1 and 5 unused dev matches, 2,203 frames): standing/down worked
  (all 7 falls seen at once, no fallen tower read standing again), but health was
  badly off, because the count stopped at the badge edge or a digit of the number. With
  the bar placed from the found badge and only rows clear of the number read, health
  came within 0.013 of the printed number on all 30 readings checked. These settings
  were chosen on the same matches.

## Scoring the gate

`python -m cr_agent.perception.labels sample` picks frames at random moments of the
three test matches while a match is on screen, saves them with the opponent's name
blacked out, and writes a labels file with every answer blank. The owner fills it in
by looking at each frame, without seeing what the readers say, so their guesses can't
nudge the answers. `... labels score` then runs every reader on those frames and
counts right answers per part against the targets above.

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

The owner's Hog Cycle variant, used in the `sync1.mp4` match and read off the
recording (printed costs in brackets): Hog Rider (4), Mighty Miner (4), Firecracker (3),
Cannon (3), Earthquake (3), Barbarian Barrel (2), Skeletons (1), Ice Spirit (1).
Firecracker and Cannon also appear evolved. The test match must use the same deck.

Two things this deck adds to the screen, not yet in the state: the Mighty Miner's
ability button (costs 1 elixir, sits outside the card tray, so the touch log's card
presses miss it) and the evolution charge marks on cards. Both are candidates for the
state once Phase 3 shows whether the bot needs them.

## What the elixir bar looks like (measured on sync1.mp4)

- The bar runs from x 294 to about 1045, y 2334 to 2378. Segment k ends near
  x = 294 + 74.7 k.
- An earned segment turns bright purple (RGB about 200, 32, 208) all at once. The one
  being earned shows a dim blue block (48, 75, 153) sliding across it; the rest are dark
  blue (2, 48, 117). The colours stay the same in double elixir.
- The white digit and its outline (x 302 to 343) cover the middle of segment 1, so the
  reader samples that segment right of the digit.
- Short animations (a flash on a new segment, cards flying past) can fool one frame.
- **Spend blocks.** When a card is played, pink blocks pop up over the bar for about a
  third of a second, one per elixir spent. They look like earned segments: the first
  reader counted them, which made 3.4% of match frames read too high, all right after a
  play. They stick out above the bar, so the reader spots them there and answers
  "unknown" instead. (A first try looked below the bar, where the pink "Max: 10" text
  made every frame unknown.) Frames with no bar (before and after the match) are
  "unknown" too, not 0. On sync1.mp4's 12,050 match frames this leaves 0 frames too
  high, 5 too low (0.04%) and 717 unknown (5.95%). Every unknown falls in one of 38
  short bursts (at most 0.3 s), one per card played, or as the match ends; no steady
  frame is unknown. The thresholds were set on this same match, so
  only the test match can say how well it really works.
- For a few frames after a play the bar snaps back and regrows, and the reading can be
  one too low. Not fixed yet.

Scoring with "unknown": the elixir target counts only frames where the reader gives a
number, and we report separately how many frames it left unknown. A reader that says
"unknown" a lot would game the target, so that share must stay small (under 5% of
match frames). On sync1.mp4 it is 5.95%, just over, and all of it is spend animations,
which can't be read from one frame. Whether the limit should allow for those is decided
on the test match. Unknown frames are filled in later by the refill-rate prediction above.
- Elixir never reached 10 in this match, so a full bar is not yet seen.
- Refill: about 2.8 s per elixir, and 1.4 s in the last minute and in overtime. These
  were read off a few frames, not yet measured carefully.

## Still open

- **The refill rates**, measured carefully as above.
- **Hand labels** for step 2a's accuracy, and the second Training Camp match for the
  test set.
