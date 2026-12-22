# 2026-12-22: first real recording

## Goal
Record a real match from the phone and check that `iter_video` reads it.

## What I did
- On the Mac: checked out the video reader (PR #5), `uv sync`, ran the tests (15 passed).
- Recorded with `scrcpy --no-audio --record=data/match1.mp4`.
- Read every frame back with `iter_video` and looked at the gaps between timestamps.

## What happened
- Connecting took three tries: the Mac did not see the phone at all, then the phone
  offered only file transfer (USB debugging off), then it was set to USB tethering.
- 30575 frames, matching the count stored in the file. 551.6 s, about 55 fps on average.
- 1080 x 2400, 308 MB, so about 33 MB per minute.
- Longest gap between frames: 2.027 s. All five gaps over 1 s were in the first 40 s,
  probably a still screen before the match (not checked by eye).
- Reading the whole file took about 88 s, roughly 6 times faster than real time.

## What I learned
- The frame rate really is variable, so frame times have to come from the file.
- "USB tethering" and "USB debugging" are different switches.
- Full resolution is cheap enough on disk to keep for now.

## Next
Watch the video to check the whole match is there. Then find out how to record touches
(`adb shell getevent`) and how to put them on the same clock as the frames.
