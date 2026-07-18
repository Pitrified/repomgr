# Various fixes, round 2 - health levels + auto-push

Three related repomgr fixes, all centered on the status dashboard and the
push side of sync.

## The asks (verbatim intent)

1. **Add an ORANGE health level.** Today health is a 3-light system
   (GREEN / YELLOW / RED). Add a fourth, ORANGE, between YELLOW and RED.
2. **Narrower Health column.** Show a single colored letter `G` / `Y` / `O` / `R`
   instead of the full word, and a shorter column header.
3. **Ahead/behind is serious -> RED, plus an auto-push command.** Being out of
   sync with the upstream (ahead or behind) is grave, so it should render RED.
   Everything should always be pushed; we already auto-fetch to clear *behind*
   (via `repomgr fetch`, which fast-forwards the live branch), so the missing
   half is a one-command auto-push to clear *ahead*.

## Current shape (what exists today)

- `health.py`: `HealthStatus` StrEnum with `GREEN/YELLOW/RED`.
  `compute_health()` returns RED first (missing on disk, diverged), else collects
  every YELLOW reason (`_collect_yellow_reasons`), else GREEN. Ahead and behind
  are currently YELLOW reasons.
- `renderer.py`: `_HEALTH_COLOR` maps the three statuses to Rich colors;
  `_health_text` prints `status.upper()` ("GREEN"/"YELLOW"/"RED") in an 8-column
  status table with a "Health" header. Separate `Behind` and `Ahead` yes/no
  columns already exist.
- `git.py`: already has `push(cwd, branch)`, `upstream_branch`, `is_ahead_of_remote`,
  `is_behind_remote`, `has_diverged`. No batch-push orchestration exists.
- `manager.py`: `fetch_all` fast-forwards the live branch (auto-fetch for behind).
  No `push_all`. `select_repos(config, *, skip_private)` is the shared filter.
- `cli.py`: `fetch`, `clone-missing`, `update-deps` take `--skip-private`.
  No `push` command.

## Resolved decisions

- **Severity mapping** (confirmed with user - "Deps/tags = ORANGE"):

  | Level  | Conditions                                                        |
  | ------ | ----------------------------------------------------------------- |
  | RED    | not on disk, diverged, behind upstream, ahead upstream (unpushed) |
  | ORANGE | deps behind, unreleased commits since last tag                    |
  | YELLOW | uncommitted changes, last test failed, on feature branch, never fetched |
  | GREEN  | all clear                                                         |

  Rationale in the user's words: sync breakage (ahead/behind/diverged) is the
  serious, must-act-now class -> RED. Dependency staleness (a consumer behind on a
  source tag, or a source with untagged commits) is the "act soon" class -> ORANGE.
  Local hygiene (dirty tree, failed test, feature branch, never fetched) stays
  advisory -> YELLOW.

- **Behind stays RED even though `fetch` auto-clears it.** RED-behind is the
  signal to run `repomgr fetch`; RED-ahead is the signal to run the new
  `repomgr push`. Both mean "sync is broken, run the one command that fixes it".

- **Diverged keeps its own single RED reason** ("diverged from upstream"); when
  diverged we do NOT also emit separate behind + ahead lines (they are implied).
  Since `diverged == behind and ahead`, at most one of behind/ahead can fire when
  not diverged, so the three are mutually exclusive in the output.

- **Column rendering**: header `H`; cell is one letter (`G/Y/O/R`) in the status
  color. The letters are the enum initials, kept in a single source-of-truth map
  next to `_HEALTH_COLOR`. The reason footnotes below the table are unchanged, so
  the collapsed single-letter cell loses no information.

- **Auto-push is a new `push` command**, symmetric with `fetch`: iterate repos
  (honoring `--skip-private`, it is a network command), and for each repo that is
  on a branch with an upstream and is *ahead and not diverged*, `git push`. Skip
  (with a log line) when: not on disk, detached HEAD, no upstream, not ahead, or
  diverged (a diverged push would need a force or a rebase - out of scope, needs
  human judgment). Nothing is committed; push only moves already-committed work.

## Box caveat (verification limit)

**This box has no GitHub credentials and cannot push.** The `push` command is
built to run from a credentialed session (g7). Here it can be unit-tested with
mocked `git.push`, and its selection logic exercised, but an end-to-end live push
will fail with an auth error on this host - that is expected and is not a bug in
the command. Do not attempt to configure credentials to "make it pass".

## Phase breakdown

1. **Health levels** - `health.py`: add `ORANGE`, restructure `compute_health`
   into red/orange/yellow buckets per the table above.
2. **Dashboard column** - `renderer.py`: ORANGE color, single-letter `G/Y/O/R`
   cell, `H` header.
3. **Auto-push command** - `manager.push_all` + `cli push` (with `--skip-private`);
   `git.push` already exists.
4. **Docs + verification** - user guide, library docs, full suite + strict docs build.

Phase 1 gates 2 (the letter/color maps need the ORANGE enum). Phase 3 is
independent of 1-2. Phase 4 runs last.
