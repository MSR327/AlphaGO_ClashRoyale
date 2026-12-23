# 0005. Log touches with getevent and align them by watching the card tray

- **Status:** Proposed
- **Date:** 2026-12-23
- **Phase:** 1

## Context

Imitation learning needs to know what was on screen when the player acted. Touches
and video are recorded separately and on different clocks:

- `adb shell getevent -lt` stamps touches with the phone's monotonic clock.
- scrcpy's recorder subtracts the first frame's timestamp, so the video starts at 0 and
  the phone time of that frame is not in the file.

## Options considered

1. **Show touch circles in the video** (`scrcpy --show-touches`). Each tap would be
   visible. Tried on the owner's phone: no circles appeared and no error was reported.
2. **Watch the card tray react to card presses.** Each (press, tray change) pair votes
   for an offset; the true offset collects the votes. Needs no extra setup.
3. **Read scrcpy's stream ourselves** and keep the phone's timestamp of every frame.
   Exact, with no estimate, but we would have to write and maintain a client for
   scrcpy's internal protocol. The live bot may need this anyway.
4. **Read the phone's uptime when recording starts.** Simple, but nothing ties that
   moment to the first frame.

## Decision

Option 2 for recorded matches. Revisit option 3 if the estimate proves unreliable, or
when we build the live capture.

## Consequences

- No change to how a match is recorded, apart from running `getevent` beside scrcpy.
- The offset includes the game's delay in reacting to a finger. When pairing a touch
  with what the player saw, take a frame somewhat before the mapped time, or the frame
  may already show the result of the touch.
- It assumes one offset for the whole recording. A first test showed no visible drift.
- The card tray's position is fixed in code for a 1080 x 2400 recording.
- `getevent` logs every touch on the phone, including a PIN. Record only while the game
  is open, and keep logs in `data/` (never in git).
