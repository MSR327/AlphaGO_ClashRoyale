"""Read the touch log that `adb shell getevent -lt <touch device>` writes."""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

_EVENT = re.compile(r"\[\s*(\d+\.\d+)\]\s+(?:/dev/input/\S+:\s+)?EV_\w+\s+(\w+)\s+(\w+)")
_LIFTED = "ffffffff"


@dataclass(frozen=True)
class Touch:
    """One finger from the moment it lands to the moment it lifts.

    Times are seconds on the phone's monotonic clock. Positions are (x, y) screen pixels.
    """

    down_s: float
    up_s: float
    start: tuple[float, float]
    end: tuple[float, float]


@dataclass
class _Finger:
    down_s: float
    start: tuple[float, float] | None = None
    up_s: float | None = None


def parse_getevent(lines: Iterable[str], units_per_pixel: float) -> Iterator[Touch]:
    """Yield touches in the order the fingers lift.

    The log only reports what changed. A new touch at the same x as the previous one
    has no x event, so each slot's last position is remembered between touches.
    """
    slot = 0
    position: dict[int, dict[str, float]] = {}
    fingers: dict[int, _Finger] = {}
    for line in lines:
        match = _EVENT.search(line)
        if match is None:
            continue
        time_s, code, value = float(match[1]), match[2], match[3]
        if code == "ABS_MT_SLOT":
            slot = int(value, 16)
        elif code == "ABS_MT_TRACKING_ID":
            if value != _LIFTED:
                fingers[slot] = _Finger(down_s=time_s)
            elif slot in fingers:
                fingers[slot].up_s = time_s
        elif code in ("ABS_MT_POSITION_X", "ABS_MT_POSITION_Y"):
            position.setdefault(slot, {})[code[-1]] = int(value, 16) / units_per_pixel
        elif code == "SYN_REPORT":  # the events since the last report happened together
            for number, finger in list(fingers.items()):
                at = position.get(number, {})
                point = (at["X"], at["Y"]) if len(at) == 2 else None
                if finger.start is None:
                    finger.start = point
                if finger.up_s is not None:
                    del fingers[number]
                    if finger.start is not None and point is not None:
                        yield Touch(finger.down_s, finger.up_s, finger.start, point)
