---
status: planned
---

# Phase 4 - Docs + verification

## Overview

Document the new ORANGE level, the G/Y/O/R column, and the `push` command, then
run the full verification suite. Runs last, once phases 1-3 have landed.

## Docs to update

- `docs/guides/user-guide.md`: the status dashboard section - explain the four
  levels and the single-letter `H` column (`G`=green all clear, `Y`=advisory,
  `O`=deps/tags stale, `R`=sync broken/missing). Add `repomgr push` to the
  command list, next to `fetch`, noting it is the auto-push counterpart to the
  auto-fetch and honors `--skip-private`. Mention the four-level mapping table.
- `docs/library/manager.md`: add `push_all` alongside `fetch_all` /
  `clone_missing`; note the ahead-not-diverged selection and per-repo error
  isolation.
- Health reference: if `docs/library/` has a health page, update the level list;
  otherwise the enum docstring (surfaced via mkdocstrings `reference/`) carries
  it - verify the ORANGE attribute doc renders.
- Grep the docs tree for `GREEN`/`YELLOW`/`RED` / "traffic-light" / "three" to
  catch any place that hard-codes a three-level description.

## Verification

```bash
uv run pytest && uv run ruff check . && uv run pyright
uv run mkdocs build --strict
```

- Also run a live `repomgr status --config <live repos.toml>` on the box to eyeball
  the new column (this is read-only and works without creds).
- Do NOT run a live `repomgr push` expecting success on the box - it will fail
  auth (no creds). A dry eyeball of "which repos it *would* push" can be gotten
  from `repomgr status` (the RED-ahead rows).

## Done when

- All four docs touchpoints updated; no stale three-level description remains.
- Full suite + `mkdocs build --strict` green.
- `tracking.md` phases all `done`, Log updated, and this folder's decisions
  reflect what actually shipped (a "Notes (as built)" section per phase if any
  plan detail changed during implementation).
