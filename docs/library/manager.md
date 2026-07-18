# Manager

`manager.py` is the orchestration layer that wires together `git`, `state`,
`health`, `deps`, and `renderer` to implement the main CLI workflows.
It is intentionally thin: all git work delegates to `git.py`, display
delegates to `renderer.py`, and scoring delegates to `health.py`.

## Workflows

### fetch_all

`fetch_all(config, store, *, skip_private=False)` iterates the selected repos
(see [Selecting repos](#selecting-repos)), runs `git fetch`, updates persisted
`RepoState`, fast-forwards the **checked-out branch** where possible, and
renders the result for each repo. State is written to disk via `store.save()`
after each successful fetch.

Fast-forward conditions (all must hold):

- The checked-out branch is not detached (`current_branch` is not `HEAD`)
- The branch has a resolved upstream (`git.upstream_branch` is not `None`)
- Working tree is clean
- Local and the upstream have not diverged

This is **branch-agnostic**: it fast-forwards whatever branch is checked out
(`main`, `master`, or any tracking branch) to its own upstream, and it is no
longer gated on `auto_merge`. `auto_merge` now applies only to the dep-update
flow. If any condition fails the fetch still succeeds; only the fast-forward
step is skipped. A `GitError` on one repo is logged as a warning and processing
continues with the next repo.

### push_all

`push_all(config, *, skip_private=False)` is the counterpart to `fetch_all`:
`fetch_all` fast-forwards repos that are **behind**, and `push_all` pushes repos
that are **ahead**, so nothing stays unpushed. A detached `HEAD` is skipped
outright. For each selected on-disk repo on a real branch it then splits on
whether the branch has an upstream:

- **Tracked branch** (`git.upstream_branch` is not `None`): pushes to `origin`
  when the branch is ahead (`git.is_ahead_of_remote`) and has not diverged
  (`git.has_diverged` is `False`). The ahead check gates before the diverge
  check so a diverged branch is never pushed.
- **Never-pushed branch** (`git.upstream_branch` is `None`): if the branch has
  local-only commits (`git.has_unpushed_commits`, which compares against all
  remotes rather than a single upstream), it is published with
  `git.push(..., set_upstream=True)`. This closes the gap where a branch that was
  never pushed has no upstream, so the ahead/behind comparison cannot fire, yet
  its commits live only on disk. A branch with nothing local is skipped.

Repos with nothing to push, or that fail a condition, are skipped with a log
line. A `GitError` on one repo (including an auth failure on a host without
credentials) is caught, rendered as a failure, and processing continues with the
next repo.

### clone_missing

`clone_missing(config, *, skip_private=False)` checks the selected repos and
calls `git.clone()` for any that are not yet on disk. Existing repos are
silently skipped. Clone failures are rendered to stdout and do not abort
subsequent repos.

### status_all

`status_all(config, store, dep_graph)` builds a status dashboard. For each
tracked repo it:

1. Calls cheap git inspection functions (`current_branch`, `is_clean`, etc.)
   to assemble a `LiveRepoStatus`.
2. Resolves which tracked deps have newer tags available (consumer repos only)
   by delegating to `deps.parse_git_deps()` and `deps.resolve_latest_tags()`.
3. Computes a `HealthReport` via `health.compute_health()`.
4. Assembles a `StatusRow` and passes all rows to `renderer.render_status()`.

This function is **read-only** - it never writes to the state store.
A `GitError` on any single repo causes that repo to be omitted from the
dashboard; other repos are still shown. Behind/ahead are computed against the
checked-out branch's resolved upstream; a branch with no upstream reports
neither behind nor ahead rather than erroring, but is additionally probed with
`git.has_unpushed_commits` (against all remotes) so a never-pushed branch's
local-only commits still surface as RED rather than passing silently.

`status_all` ignores `--skip-private`: it always lists every repo, marking
private ones with a lock indicator on the `StatusRow`. Its git calls are local
`rev-list` comparisons against already-fetched refs, so it stays fully local
and accurate regardless of credentials.

The `dep_graph` parameter is accepted for callers that pre-compute the graph
at startup but is not currently used internally.

## Selecting repos

`select_repos(config, *, skip_private)` returns the repos a **network** command
should act on. With `skip_private=True` it drops repos whose `RepoConfig.private`
is set, logging each skip so a credential-less run is legible. It is used by
`fetch_all`, `push_all`, and `clone_missing`; the dep-update flow applies the
same `private` skip inline. The `--skip-private` CLI flag is exposed on `fetch`,
`push`, `clone-missing`, and `update-deps` - the commands that touch the network
- and deliberately **not** on `status` or `stale-branches`.

### stale_branches

`stale_branches(config)` lists stale branches for each on-disk repo via
`git.list_stale_branches()`, renders the list, and interactively prompts
the user (via `typer.confirm`) whether to delete each branch.

## Error handling pattern

Every workflow follows the same pattern: errors from `git.py` are caught
per repo, logged as warnings (or rendered as a failure), and processing
continues with the next repo.

```python
for repo in config.repos:
    try:
        # ... operation ...
    except GitError as e:
        lg.warning("skipping {}: {}", repo.name, e)
        continue
```

## Private helpers

`_gather_deps_behind(repo, config)` is an internal helper used by
`status_all` for consumer repos. It parses the repo's `pyproject.toml`,
resolves the latest tags for each tracked git dep, and returns the names of
deps that have a newer tag available. Returns an empty list if
`pyproject.toml` is absent or a parse/resolution error occurs.
