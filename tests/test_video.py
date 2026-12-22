"""Tests for cr_agent.capture.video. Each test makes its own tiny video file."""

from fractions import Fraction
from pathlib import Path

import av
import numpy as np
import pytest

from cr_agent.capture.video import iter_video

MILLISECOND = Fraction(1, 1000)


def write_video(path: Path, times_ms: list[int], levels: list[int]) -> Path:
    """Write one flat grey 64x48 frame per (time, brightness) pair."""
    with av.open(str(path), "w") as container:
        stream = container.add_stream("libx264", rate=30)
        codec = stream.codec_context
        codec.width, codec.height, codec.pix_fmt = 64, 48, "yuv420p"
        codec.time_base = MILLISECOND
        for time_ms, level in zip(times_ms, levels, strict=True):
            image = np.full((48, 64, 3), level, dtype=np.uint8)
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            frame.pts, frame.time_base = time_ms, MILLISECOND
            container.mux(stream.encode(frame))
        container.mux(stream.encode())  # flush frames still inside the encoder
    return path


def test_timestamps_follow_the_file_when_the_frame_rate_varies(tmp_path):
    video = write_video(tmp_path / "v.mp4", [0, 100, 150, 900], [0, 60, 120, 180])
    times = [frame.timestamp_s for frame in iter_video(video)]
    assert times == pytest.approx([0.0, 0.1, 0.15, 0.9], abs=0.002)


def test_first_frame_is_at_zero(tmp_path):
    video = write_video(tmp_path / "v.mp4", [500, 600], [0, 60])
    times = [frame.timestamp_s for frame in iter_video(video)]
    assert times == pytest.approx([0.0, 0.1], abs=0.002)


def test_frames_are_rgb_uint8_in_order_and_labelled(tmp_path):
    levels = [20, 100, 200]
    video = write_video(tmp_path / "match1.mp4", [0, 33, 66], levels)
    frames = list(iter_video(video))
    assert [f.index for f in frames] == [0, 1, 2]
    assert {f.source for f in frames} == {"match1.mp4"}
    for frame, level in zip(frames, levels, strict=True):
        assert frame.image.shape == (48, 64, 3)
        assert frame.image.dtype == np.uint8
        assert frame.image.mean() == pytest.approx(level, abs=8)  # H.264 is lossy


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        next(iter_video(tmp_path / "nope.mp4"))
