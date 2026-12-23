"""Tests for cr_agent.capture.manifest."""

from pathlib import Path

import pytest

from cr_agent.capture.manifest import check_files, load_manifest, sha256_of

REPO_MANIFEST = Path(__file__).parents[1] / "manifests" / "recordings.toml"


def write(tmp_path, opponent="bot", use="true", sha="abc", start=1.0, extra=""):
    path = tmp_path / "recordings.toml"
    path.write_text(f"""
[[recording]]
video = "a.mp4"
sha256 = "{sha}"

[[recording.match]]
start_s = {start}
end_s = 2.0
mode = "Training Camp"
opponent = "{opponent}"
use = {use}
{extra}
""")
    return path


def test_load_reads_recordings_and_matches(tmp_path):
    [recording] = load_manifest(write(tmp_path))
    assert recording.video == "a.mp4"
    assert recording.matches[0].opponent == "bot"
    assert recording.touch_log is None


def test_a_match_the_owner_played_against_a_stranger_can_be_used(tmp_path):
    (recording,) = load_manifest(write(tmp_path, opponent="stranger"))
    assert recording.matches[0].use


def test_an_unknown_opponent_is_refused(tmp_path):
    with pytest.raises(ValueError):
        load_manifest(write(tmp_path, opponent="robot"))


def test_a_match_must_end_after_it_starts(tmp_path):
    with pytest.raises(ValueError):
        load_manifest(write(tmp_path, start=3.0))


def test_check_files_reports_missing_and_changed_files(tmp_path):
    video = tmp_path / "a.mp4"
    video.write_bytes(b"video")
    recordings = load_manifest(write(tmp_path, sha=sha256_of(video)))
    assert check_files(recordings, tmp_path) == []
    video.write_bytes(b"edited")
    assert check_files(recordings, tmp_path) == ["a.mp4: contents differ from the manifest"]
    video.unlink()
    assert check_files(recordings, tmp_path) == ["a.mp4: missing"]


def test_the_repository_manifest_loads():
    assert load_manifest(REPO_MANIFEST)


def test_matches_are_dev_unless_marked_test(tmp_path):
    [recording] = load_manifest(write(tmp_path))
    assert recording.matches[0].split == "dev"
    [recording] = load_manifest(write(tmp_path, extra='split = "test"'))
    assert recording.matches[0].split == "test"


def test_a_test_match_must_be_usable_and_split_must_be_known(tmp_path):
    with pytest.raises(ValueError):
        load_manifest(write(tmp_path, use="false", extra='split = "test"'))
    with pytest.raises(ValueError):
        load_manifest(write(tmp_path, extra='split = "train"'))
