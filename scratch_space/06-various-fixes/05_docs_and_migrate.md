---
status: done
---

# Phase 5 - Docs, example, migrate

## Overview

Document the finished shape and migrate the live config. Runs last because it
describes what phases 1-4 built. The live-config change is a single edit.
Context: [`00_start.md`](00_start.md) decision Q4.

## Goals

1. `repos.toml.example` documents `roles = []` and `private`.
2. `docs/library/repos_config.md` reflects the new fields and behavior.
3. Live `repos.toml` gets `private = true` on `controcanto`.

## Plan

- `repos.toml.example`: add a plain-repo entry showing `roles = []` (a
  dotfiles/bootstrap shape) and document `private = true`.
- `docs/library/repos_config.md`: cover optional/empty `roles`, `private`,
  `--skip-private` network-command behavior, and the current-branch fast-forward
  semantics from phase 3.
- Live config: set `private = true` on `controcanto` in `configs/repomgr/repos.toml`.
  (Note: this file already shows as modified in git; reconcile with any pending
  edit before adding the flag.) This is the only private repo today.

## Out of scope

- Migrating any other entries - `controcanto` is the only private repo.
- Deploying the config anywhere; this phase only edits the repo file.

## Done when

- Example and docs describe `roles = []`, `private`, `--skip-private`, and
  current-branch pull.
- `controcanto` carries `private = true` in the live config.
- `uv run pytest && uv run ruff check . && uv run pyright` pass; docs build if
  applicable.
