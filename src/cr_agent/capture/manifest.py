"""The manifest: which recordings exist, what is in them, and which matches to use.

Recordings stay out of git, so `manifests/recordings.toml` is the record of them.

Check the files against it: uv run python -m cr_agent.capture.manifest
"""

import argparse
import hashlib
import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MANIFEST = Path("manifests/recordings.toml")
OPPONENTS = ("bot", "friend", "stranger")
# "test" matches are held out: never used while building or tuning a reader.
SPLITS = ("dev", "test")


@dataclass(frozen=True)
class Match:
    start_s: float
    end_s: float
    mode: str
    opponent: str  # "bot", "friend" or "stranger"
    use: bool  # any opponent is allowed for matches the owner played (ADR 0008)
    note: str = ""
    split: str = "dev"

    def __post_init__(self) -> None:
        if not 0 <= self.start_s < self.end_s:
            raise ValueError(f"match must end after it starts: {self.start_s} to {self.end_s}")
        if self.opponent not in OPPONENTS:
            raise ValueError(f"unknown opponent: {self.opponent}")
        if self.split not in SPLITS:
            raise ValueError(f"unknown split: {self.split}")
        if self.split == "test" and not self.use:
            raise ValueError("a test match must be marked for use")


@dataclass(frozen=True)
class Recording:
    video: str
    sha256: str
    matches: tuple[Match, ...]
    touch_log: str | None = None
    touch_log_sha256: str | None = None
    offset_s: float | None = None  # video time = touch time - offset_s


def load_manifest(path: Path) -> list[Recording]:
    """Read the manifest, failing loudly on a misspelled or missing field."""
    with open(path, "rb") as file:
        data = tomllib.load(file)
    recordings = []
    for entry in data["recording"]:
        matches = tuple(Match(**match) for match in entry.pop("match", []))
        recordings.append(Recording(matches=matches, **entry))
    return recordings


def sha256_of(path: Path) -> str:
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def check_files(recordings: list[Recording], data_dir: Path) -> list[str]:
    """Return one line for each listed file that is missing or has changed."""
    problems = []
    for recording in recordings:
        listed = [(recording.video, recording.sha256)]
        if recording.touch_log:
            listed.append((recording.touch_log, recording.touch_log_sha256))
        for name, expected in listed:
            path = data_dir / name
            if not path.is_file():
                problems.append(f"{name}: missing")
            elif sha256_of(path) != expected:
                problems.append(f"{name}: contents differ from the manifest")
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description="Check recordings against the manifest.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()

    recordings = load_manifest(args.manifest)
    problems = check_files(recordings, args.data_dir)
    for problem in problems:
        print(problem)
    matches = [match for recording in recordings for match in recording.matches]
    usable = sum(match.use for match in matches)
    test = sum(match.split == "test" for match in matches)
    print(
        f"{len(recordings)} recordings, {usable} matches to use ({test} held out for testing), "
        f"{len(problems)} problems"
    )
    raise SystemExit(1 if problems else 0)


if __name__ == "__main__":
    main()
