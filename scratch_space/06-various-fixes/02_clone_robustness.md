---
status: done
---

# Phase 2 - Clone robustness

## Overview

Fix the latent bug where cloning into a custom `path` under a missing parent
directory raises `FileNotFoundError` (which `manager.clone_missing` does not
catch), aborting the whole batch instead of rendering one failed row. This is
the real fix behind original item 1. Independent of the other phases.
Context: [`00_start.md`](00_start.md) sections "Cloning" and
"Clone robustness (item 1)".

## Goals

1. `git.clone` creates a missing parent directory before shelling out.
2. A single repo under a missing parent no longer aborts the batch.

## Plan

- In `src/repomgr/git.py` (`clone`, ~line 329):

  ```python
  dest.parent.mkdir(parents=True, exist_ok=True)
  _run_git(dest.parent, "clone", remote, str(dest))
  ```

- Update the `clone` docstring, which currently asserts "The parent directory
  must exist" - now the opposite is true.
- Test: a `clone` into a destination whose parent does not exist succeeds (or,
  if the remote is stubbed, that `mkdir` runs and no `FileNotFoundError`
  escapes). Confirm `manager.clone_missing` renders one failed row rather than
  aborting when a clone fails for other reasons.

## Out of scope

- Broadening `manager.clone_missing`'s except clause: not needed once the
  `FileNotFoundError` cannot arise from a missing parent. Note it if a different
  uncaught error surfaces.

## Done when

- Cloning into a missing-parent destination works unattended.
- Docstring matches behavior.
- `uv run pytest && uv run ruff check . && uv run pyright` pass.
