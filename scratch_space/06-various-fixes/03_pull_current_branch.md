---
status: done
---

# Phase 3 - Pull the current branch

## Overview

Fast-forward whatever branch is checked out (clean, non-diverged), always -
dropping the `auto_merge` gate and the `main`-only restriction on the fetch
path. Resolve the real upstream instead of assuming `origin/main`, since some
older repos default to `master`. This is the **only phase that touches
`health.py`**.
Context: [`00_start.md`](00_start.md) sections "Fetch + fast-forward", "Health",
"Pull the current branch (item 2)", and decisions Q1 + "Branch names".

## Goals

1. `fetch_all` fast-forwards the live branch via its resolved upstream, always.
2. `status_all` reports behind/ahead for the checked-out branch, not `main`.
3. `health.py` behind/branch reasons decoupled from `main` and `auto_merge`.

## Plan

- New helper in `src/repomgr/git.py`:

  ```python
  def upstream_branch(cwd: Path) -> str | None:
      """Return the upstream ref (eg 'origin/main') for HEAD, or None."""
      # git rev-parse --abbrev-ref --symbolic-full-name @{u}
  ```

  Returns `None` on `GitError` (no upstream configured, or detached HEAD).
- `manager.fetch_all` rework:
  1. `branch = git.current_branch(repo.path)`; skip ff when `"HEAD"` (detached).
  2. `upstream = git.upstream_branch(repo.path)`; skip when `None`.
  3. ff when `git.is_clean(...)` and not diverged against that branch.
  4. `git.merge_ff_only(repo.path, upstream)` (already exists, takes an
     arbitrary ref - no `fast_forward` hard-coded `origin/<branch>` in the way).
- `manager.status_all`: pass the current branch to the behind/ahead calls; build
  their `rev-list` refs from the resolved upstream, not `origin/<branch>`.
- `health.py`:
  - Drop `and not config.auto_merge` from the behind check; reword the reason to
    be upstream-generic ("behind upstream").
  - Reword the branch reason "on branch X, not main" -> "on branch X" (Q1), while
    keeping the YELLOW. Account for the default possibly being `master`.
- Leave `is_behind_remote` / `is_ahead_of_remote` / `has_diverged` /
  `fast_forward` / `get_main_sha` `branch="main"` defaults intact for their
  existing callers.

## Out of scope

- Reworking the dep-update flow's use of `auto_merge` - unchanged here.
- Removing the `branch="main"` defaults from the git helpers.

## Notes (as built)

- `master` treated as a default branch alongside `main`: the YELLOW branch
  reason fires only when `live.branch not in ("main", "master")`. This honors
  both the Q1 reword and the "old repos default to master" addition without
  plumbing the real default branch into `LiveRepoStatus`.
- The behind/ahead/diverged reasons were all reworded to "upstream" (not just
  the behind one) for consistency now that they are branch-agnostic.
- Removing `and not config.auto_merge` made `config` dead in
  `_collect_yellow_reasons` and then in `compute_health`; dropped the parameter
  from both (and the now-unused `RepoConfig` import), updating the 2 manager
  call sites and all `test_health.py` calls. `auto_merge` still drives the
  dep-update flow, so the field itself stays.

## Done when

- A repo checked out on a non-`main` (or `master`) branch fast-forwards on fetch
  when clean, and `status` shows that branch's behind/ahead.
- A purely local branch (no upstream) is skipped, not errored.
- Health no longer says "not main" and no longer gates the behind reason on
  `auto_merge`.
- `uv run pytest && uv run ruff check . && uv run pyright` pass.
