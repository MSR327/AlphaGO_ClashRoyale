"""Read a recorded video file as a frame source."""

from collections.abc import Iterator
from pathlib import Path

import av

from cr_agent.capture.frames import Frame


def iter_video(path: str | Path) -> Iterator[Frame]:
    """Yield the frames of a recording one at a time, decoding only as they are asked for.

    Timestamps come from the file, not from an assumed frame rate: scrcpy records a new
    frame only when the screen changes, so the gaps between frames vary. The first frame
    is at 0 seconds.
    """
    path = Path(path)
    with av.open(str(path)) as container:
        start_s = None
        for index, decoded in enumerate(container.decode(video=0)):
            if decoded.time is None:
                raise ValueError(f"frame {index} of {path.name} has no timestamp")
            if start_s is None:
                start_s = decoded.time
            yield Frame(
                image=decoded.to_ndarray(format="rgb24"),
                index=index,
                timestamp_s=decoded.time - start_s,
                source=path.name,
            )
