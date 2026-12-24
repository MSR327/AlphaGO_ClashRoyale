# 0006. List recordings in a TOML manifest kept in git

- **Status:** Proposed. The rule refusing matches against strangers is superseded by 0008.
- **Date:** 2026-12-23
- **Phase:** 1

## Context

Recordings are too large and too personal for git, but later results must be traceable
to the exact files they came from. We also need to say which parts of a file are
matches, and which matches may be used: the project's ground rules allow only the
training bot and consenting friends.

## Options considered

1. **TOML file in git.** Readable and editable by hand, allows comments, and Python
   reads it without a dependency.
2. **CSV.** Simple, but a recording holds several matches, which a flat table repeats
   awkwardly.
3. **JSON.** Nests well, but no comments and easy to break by hand.
4. **A data-versioning tool (DVC, Git LFS).** Also stores the files. More to set up, and
   we do not want the recordings uploaded anywhere.

## Decision

`manifests/recordings.toml`, one entry per recording with a SHA-256 checksum of each
file and one entry per match. Loading refuses a match marked for use whose opponent is
a stranger.

## Consequences

- Code that reads training data should take its list of matches from here.
- Entries are added by hand after a recording.
- The manifest is not a backup. If the files on the Mac are lost, they are lost.
- No player names or account details go in it.
