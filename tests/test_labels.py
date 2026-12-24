"""Tests for cr_agent.perception.labels: the PNG round trip and the blank labels entry."""

import tomllib

import numpy as np

from cr_agent.perception.labels import TOWERS, blank_entry, load_png, save_png


def test_a_saved_png_reads_back_unchanged(tmp_path):
    image = np.random.default_rng(0).integers(0, 256, (24, 16, 3), dtype=np.uint8)
    save_png(image, tmp_path / "frame.png")
    assert np.array_equal(load_png(tmp_path / "frame.png"), image)


def test_a_blank_entry_is_valid_toml_with_every_field_empty():
    [entry] = tomllib.loads(blank_entry("a.mp4", 12.5, "a.png"))["frame"]
    assert entry["time_s"] == 12.5 and entry["elixir"] == "" and entry["hand"] == [""] * 4
    assert set(entry["towers"]) == set(TOWERS) and all(v == "" for v in entry["towers"].values())
