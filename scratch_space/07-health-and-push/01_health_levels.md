---
status: planned
---

# Phase 1 - Health levels (add ORANGE, re-map severity)

## Overview

Add a fourth `ORANGE` status between YELLOW and RED, and restructure
`compute_health` so each condition lands in the right bucket. Ahead/behind move
up to RED; dependency staleness moves up to ORANGE; the rest stay YELLOW.
Context: [`00_start.md`](00_start.md) "Resolved decisions".

## Goals

1. `HealthStatus.ORANGE = "orange"` added to the enum, documented in the class
   docstring (severity: GREEN < YELLOW < ORANGE < RED).
2. `compute_health` returns the highest-severity level that has any reason, with
   all reasons concatenated in severity order (RED, then ORANGE, then YELLOW).

## Plan

Target file: `src/repomgr/health.py`.

- Add `ORANGE = "orange"` to `HealthStatus`; update the `Attributes:` docstring.
- Replace the single `_collect_yellow_reasons` with three collectors (or one
  helper returning a `(red, orange, yellow)` tuple - pick whichever reads
  cleaner; three small named helpers is the likely choice for symmetry):

  - `_collect_red_reasons(live)`:
    - `diverged from upstream` when `live.has_diverged` (and then STOP - do not
      also add behind/ahead).
    - else `behind upstream` when `live.is_behind`.
    - else `ahead of upstream (unpushed commits)` when `live.is_ahead`.
  - `_collect_orange_reasons(live, deps_behind)`:
    - `unreleased commits since last tag` when `live.has_unreleased_commits`.
    - `deps behind: <names>` when `deps_behind`.
  - `_collect_yellow_reasons(state, live)`:
    - `on branch <name>` when branch set and not in `("main", "master")`.
    - `uncommitted changes` when `not live.is_clean`.
    - `last test run failed` when `state.last_test_passed is False`.
    - `never fetched` when `state.last_fetch_at is None`.

- `compute_health`:
  - `not live.repo_exists` -> RED `["repo not found on disk"]` (unchanged early return).
  - collect red, orange, yellow.
  - status = RED if red else ORANGE if orange else YELLOW if yellow else GREEN.
  - `reasons = red + orange + yellow` (so a RED report still lists its lower-level
    reasons underneath, matching today's "red_reasons + yellow_reasons" behavior).

## Reason wording (moved, not renamed)

The existing reason strings are reused verbatim where they move buckets, so the
footnote text and any string-matching tests stay stable:
- `behind upstream`, `ahead of upstream (unpushed commits)`, `diverged from
  upstream` -> now RED (were YELLOW / already RED).
- `unreleased commits since last tag`, `deps behind: ...` -> now ORANGE.

## Tests

`tests/test_health.py`:
- Add: behind-only -> RED; ahead-only -> RED; diverged -> RED with the single
  `diverged from upstream` reason and NO separate behind/ahead lines.
- Add: deps-behind -> ORANGE; unreleased-commits -> ORANGE.
- Move the existing behind/ahead cases from asserting YELLOW to RED, and the
  deps-behind/unreleased cases from YELLOW to ORANGE.
- Keep: uncommitted, failed test, feature branch, never fetched -> YELLOW;
  missing on disk -> RED; all-clear -> GREEN.
- Add a precedence case: a repo that is both ahead (RED) and dirty (YELLOW)
  resolves to RED, with both reasons present in order.

## Out of scope

- Renderer changes (colors, letters) - phase 2.
- Any change to how ahead/behind/diverged are computed in `manager.py` - the
  `LiveRepoStatus` flags already carry them; only their bucket changes.

## Done when

- `HealthStatus.ORANGE` exists; `compute_health` buckets per the table.
- `uv run pytest tests/test_health.py` green; ruff + pyright clean.
