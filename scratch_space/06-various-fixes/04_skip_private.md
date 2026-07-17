---
status: done
---

# Phase 4 - Skip private repos

## Overview

Add an opt-in `--skip-private` flag that excludes private repos from **network**
commands, plus a `status` indicator so private repos are always visible. Depends
on phase 1 (the `private` field must exist). Default behavior is unchanged
(private repos included).
Context: [`00_start.md`](00_start.md) sections "Renderer", "Skip private repos
(item 4b)", and decisions Q2 + Q3.

## Goals

1. `--skip-private` on `fetch`, `clone-missing`, `update-deps` only.
2. `status` always lists every repo, private ones marked (🔒).
3. Skipped repos are logged, not silently dropped.

## Plan

- Shared filter helper in `manager.py`:

  ```python
  def select_repos(config, *, skip_private: bool) -> list[RepoConfig]:
  ```

- Add `--skip-private` to the three network commands: `fetch`, `clone-missing`,
  `update-deps` (it fetches and pushes on `auto_merge`).
- Do **not** add it to `status` or `stale-branches`:
  - `status` always shows everything and stays fully local (Q2) - behind/ahead
    are local `rev-list` calls, no network/auth, so keep computing them for
    private repos too.
  - `stale-branches` is local (`branch -d`); its `delete_remote_branch` path is
    unreachable from the CLI (Q3), so no flag needed.
- Skipped repos: `lg.info("skipping private repo {}", name)` so a
  credential-less run is legible rather than silently short.
- Renderer: add `private: bool` to `StatusRow` (`src/repomgr/renderer.py:40`) and
  mark the Repo cell (eg `name 🔒` or a dim style) rather than adding a 9th
  column to the already-wide 8-column table.
- Tests: `select_repos` filters correctly; each flagged command skips private
  repos when passed and includes them by default; `StatusRow.private` renders
  the indicator.

## Out of scope

- Any `settings.private` global default - `private` is per-repo only.
- Auth/credential handling itself - the flag only selects which repos run.

## Notes (as built)

- `select_repos` is used by `fetch_all` and `clone_missing` (which iterate
  `config.repos`). `update_deps` iterates topological-order names via
  `repos_by_name`, so it does an inline `skip_private and repo_conf.private`
  check placed after the consumer-role gate - this only logs skips for repos it
  would otherwise update. Same `lg.info("skipping private repo {}", name)`
  message in both paths.
- `--repo <name> --skip-private` on a private repo still skips it (skip_private
  wins uniformly); acceptable since the skip is logged.

## Done when

- `fetch --skip-private` (etc.) skips private repos and logs each skip; without
  the flag they run as before.
- `status` shows all repos with a private indicator, always.
- `uv run pytest && uv run ruff check . && uv run pyright` pass.
