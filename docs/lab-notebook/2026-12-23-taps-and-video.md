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

## What I learned
The video file does not keep the phone's clock, so the two have to be tied together by
something visible.

## Next
Run `python -m cr_agent.capture.sync` on this recording and compare.
