# 0004. Read recordings with PyAV and keep their own timestamps

- **Status:** Proposed
- **Date:** 2026-12-22
- **Phase:** 1

## Context

Recordings are H.264 video in `.mp4` files (ADR 0003). We need their frames in Python,
one at a time (8 GB of memory), each with the time it was captured, because touches
will be lined up against those times.

scrcpy's frame rate is variable: its documentation says a new frame is produced only
when the screen content changes. So "frame number divided by 30" is not the time of a
frame, and the error adds up over a match.

## Options considered

1. **PyAV.** Python bindings to the FFmpeg libraries. Gives every decoded frame with
   the timestamp stored in the file. Its wheels bundle FFmpeg, so `uv sync` is enough.
2. **OpenCV (`cv2.VideoCapture`).** The common choice and simplest to call. Built
   around "read the next image"; timestamps are a side property whose accuracy depends
   on the backend. A much larger dependency for the one thing we need now.
3. **Run `ffmpeg` as a subprocess and read raw frames from a pipe.** No Python
   dependency, but needs a system install, and timestamps have to be collected
   separately and matched back to frames.

## Decision

Decode with PyAV. The reader takes each frame's time from the file and counts from the
first frame. `iter_frames` stays for sources with a constant rate.

## Consequences

- Frame times are right even when the screen is still for a while.
- Code must not assume evenly spaced frames. Anything that wants a fixed rate has to
  pick frames by time.
- One more compiled dependency. On Apple silicon its wheels need macOS 14 or newer.
- We may still add OpenCV in Phase 2 for image processing; that is a separate choice.
