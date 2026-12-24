# 0007. What the game state holds

- **Status:** Proposed
- **Date:** 2026-12-23
- **Phase:** 2

## Context

Perception turns a frame into a game state, and every later phase reads that state:
the rule-based bot, imitation learning and RL. We need to fix what it holds before
building readers, so each reader has a clear job and a clear test. Only what is
visible on screen can be read; the opponent's elixir and hand are hidden.

## Options considered

1. **Raw pixels, no explicit state.** The policy learns from frames directly. Nothing
   to design, but it needs far more data than we will record, and errors can't be
   traced to misreading or to bad choices.
2. **Detected objects plus the fixed UI.** Timer, own elixir, own hand, towers, and a
   list of units with type, side and tile position. Small, easy to check against hand
   labels, and close to what a player tracks.
3. **Objects plus a small image of the arena.** Option 2 with a downscaled frame
   attached, so a learned policy can pick up things the detector misses. More to store
   and train on; worth it only if option 2 proves too thin.

## Decision

Option 2. The state holds:

- match timer: seconds left, and whether it is overtime;
- own elixir: whole number 0 to 10;
- own hand: which deck card is in each of the 4 slots, and the next card;
- towers: for each of the 6, standing or destroyed, and health where shown;
- units: for each one, card type, side, and position on the 18 x 32 tile grid.

Unit health, spells in flight and emotes are left out until a later phase needs them.
Hidden facts are inferred later by state tracking, not by perception.

## Consequences

- Each part gets its own reader and its own accuracy number.
- Hand labels are a short list of fields per frame, quick to write.
- Positions on tiles, not pixels, keep the state the same if the screen size changes.
- Revisit if Phase 4 shows the policy needs something the state drops (option 3).
