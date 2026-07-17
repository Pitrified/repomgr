---
status: done
---

# Phase 1 - Config schema

## Overview

Make `roles` optional (default `[]`) and add a per-repo `private` flag. This is
the lowest-risk phase and it **gates phase 4** (the `private` field must exist
before `--skip-private` can read it). It touches only the config model and its
tests; no orchestration or CLI changes.
Context: [`00_start.md`](00_start.md) sections "Config schema" and
"Config (items 3 + 4a)".

## Goals

1. `RepoConfig.roles` accepts `[]` and defaults to `[]`.
2. `RepoConfig.private: bool` exists, defaults to `False`, round-trips.

## Plan

- In `src/repomgr/config/repos_config.py`:
  - `roles: list[Role] = Field(default_factory=list)` (was required, non-empty).
  - Delete the `_roles_not_empty` validator (line ~172).
  - Add `private: bool = False`.
- `load_config()` needs no change: both fields have safe defaults and neither
  participates in the settings-fallback resolution.
- Tests in `tests/config/test_repos_config.py`:
  - Invert `test_empty_roles_raises` (line ~459) to assert `[]` is accepted.
  - Add a roles-omitted case (entry with just `name` + inherited `owner`).
  - Add a `private` round-trip (set true, load, assert; default false).

## Out of scope

- The `test_cmd`-still-resolved-for-roles-less-repos observation: harmless, left
  as a note in `00_start.md`, not fixed here.
- Any consumer of `private` (that is phase 4).

## Done when

- A `roles = []` and a roles-omitted entry both load without error.
- `private` round-trips and defaults to `False`.
- `uv run pytest && uv run ruff check . && uv run pyright` pass.
