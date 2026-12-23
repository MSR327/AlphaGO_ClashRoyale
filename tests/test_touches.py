"""Tests for cr_agent.capture.touches, using lines shaped like real getevent output."""

import pytest

from cr_agent.capture.touches import Touch, parse_getevent


def log(*events: tuple[float, str, str]) -> list[str]:
    return [f"[{t:>15.6f}] EV_ABS       {code:<20} {value}" for t, code, value in events]


def down(t: float, x: int | None = None, y: int | None = None) -> list[str]:
    events = [(t, "ABS_MT_TRACKING_ID", "00000694")]
    if x is not None:
        events.append((t, "ABS_MT_POSITION_X", f"{x:08x}"))
    if y is not None:
        events.append((t, "ABS_MT_POSITION_Y", f"{y:08x}"))
    events.append((t, "SYN_REPORT", "00000000"))
    return log(*events)


def up(t: float) -> list[str]:
    return log((t, "ABS_MT_TRACKING_ID", "ffffffff"), (t, "SYN_REPORT", "00000000"))


def move(t: float, x: int, y: int) -> list[str]:
    return log(
        (t, "ABS_MT_POSITION_X", f"{x:08x}"),
        (t, "ABS_MT_POSITION_Y", f"{y:08x}"),
        (t, "SYN_REPORT", "00000000"),
    )


def test_a_tap_becomes_one_touch_in_screen_pixels():
    lines = down(15.0, 6600, 17790) + up(15.1)
    assert list(parse_getevent(lines, 10)) == [Touch(15.0, 15.1, (660, 1779), (660, 1779))]


def test_a_drag_keeps_where_it_started_and_ended():
    lines = down(1.0, 7810, 17380) + move(1.1, 7900, 14520) + up(1.2)
    [touch] = parse_getevent(lines, 10)
    assert (touch.start, touch.end) == ((781, 1738), (790, 1452))


def test_an_unchanged_coordinate_is_carried_over_from_the_last_touch():
    lines = down(1.0, 100, 200) + up(1.1) + down(2.0, y=500) + up(2.1)
    second = list(parse_getevent(lines, 10))[1]
    assert second.start == (10, 50)


def test_two_fingers_are_kept_apart():
    second_finger = log((1.1, "ABS_MT_SLOT", "00000001"))
    first_slot = log((1.3, "ABS_MT_SLOT", "00000000"))
    lines = down(1.0, 100, 100) + second_finger + down(1.2, 900, 900) + first_slot + up(1.4)
    lines += second_finger + up(1.5)
    touches = list(parse_getevent(lines, 10))
    assert [(t.down_s, t.start) for t in touches] == [(1.0, (10, 10)), (1.2, (90, 90))]


def test_other_lines_and_a_cut_off_touch_are_ignored():
    lines = ["add device 1: /dev/input/event6", ""] + down(1.0, 100, 100)
    assert list(parse_getevent(lines, 10)) == []


@pytest.mark.parametrize("prefix", ["", "/dev/input/event6: "])
def test_the_device_name_prefix_is_optional(prefix):
    lines = [line.replace("] ", f"] {prefix}") for line in down(1.0, 10, 10) + up(1.1)]
    assert len(list(parse_getevent(lines, 10))) == 1
