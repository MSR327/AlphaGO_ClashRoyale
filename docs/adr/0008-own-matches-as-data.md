# 0008. Use any match the owner played as data

- **Status:** Proposed (the owner agreed to the rule on 2026-12-23)
- **Date:** 2026-12-23
- **Phase:** 2

## Context

The ground rules so far allowed only matches against the training bot or consenting
friends, and ADR 0006's manifest refused any other match. That rule exists for the
agent's own play: Supercell bans bots, and a person who did not agree should not face
one. But the owner also has 27 screen recordings of matches they played themselves,
many against real players, and Phase 2 needs more matches for a held-out test set.
Watching a video of a human playing involves no bot.

## Options considered

1. **Keep the strict rule.** Only bot and friend matches, for play and for data. Safe,
   but throws away the owner's own games and leaves Phase 2 with one match.
2. **Split the rule.** The agent plays only the bot or consenting friends; recorded
   data can be any match the owner played, against anyone. Real opponents also play
   more varied cards than the bot, which makes better test data.
3. **Also use other people's videos.** Far more data, but not ours to use and with no
   inputs. Not needed now.

## Decision

Option 2, with two limits: videos stay out of git (as before) and opponents' names are
hidden in anything shared; special modes with different rules (such as C.H.A.O.S.) are
left out.

## Consequences

- The manifest no longer refuses `use = true` for a match against a stranger.
- The Trophy Road match in `match1.mp4` becomes usable; the C.H.A.O.S. match stays out.
- Screen recordings from the phone have no touch log, so they serve perception now;
  using them to imitate the owner's moves later needs the moves inferred from video.
- The rule for the agent's own live play is unchanged.
