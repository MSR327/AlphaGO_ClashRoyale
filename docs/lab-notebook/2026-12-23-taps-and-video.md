# 2026-12-23: taps alongside video

## Goal
Record touches with a match and find how to line them up with the video.

## What I did
Ran `scrcpy --show-touches --record` and `adb shell getevent -lt` together during a
Training Camp session, then compared the two.

## What happened
- Touchscreen `/dev/input/event6`, X 0-10799, Y 0-23999: 10 units per screen pixel.
- 280.7 s of video; 8120 log lines, 69 touches, one finger at a time.
- No touch circles in the video.
- First ad-hoc alignment on the card tray: 38 of 43 card presses had a clear reaction
  and 27 of those agreed within about 15 ms. Why the other 11 did not is unchecked.

- `python -m cr_agent.capture.sync` then gave offset 15121.630 s in 51 s, 3 ms from the
  first estimate (both use the card tray, so this is not an independent check). It
  matched 42 of 43 presses, from 255 tray changes.
- The first tray box cut off the bottom of the cards. With left 230, top 2000, right
  1050, bottom 2310 the offset was the same and 42 of 45 presses matched.

## Gate check
`data/sync1.mp4` holds one complete Training Camp match against the bot, from about
54.5 s to 255.5 s (overtime, won 2-1). The log has 38 card placements (26 drags, 12
taps), all inside the match, and in the video each card leaves the hand. This meets the
Phase 1 gate: one full match recorded with synced frames and inputs.

Still open: the manifest of recordings (design note, requirement 6), and checking the
offset against something other than the card tray.

## What I learned
The video file does not keep the phone's clock, so the two have to be tied together by
something visible.

## Next
The manifest of recordings, then the Phase 2 (Perception) design note.
