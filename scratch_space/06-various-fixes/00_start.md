# Various fixes

## draft (original framing)

1. deve poter clonare anche in posti custom eg dotfiles, bootstrap
1. deve fare pull sul branch in cui e' se ci sono commit ed e' pulito
1. roles puo' essere una lista vuota
1. come skippare le repo private con un flag da CLI - unsupervised/unauthorized

## Clarifications (answered)

- **Item 1**: `path` already exists per-repo and already handles custom locations;
  that part was a false alarm.
  The real ask is **non-Python repos generally**: dotfiles/bootstrap have no
  `pyproject.toml`, no tests, no tags.
  They only need clone/fetch/pull, and must be skipped by the dep and test flows.
  This collapses into item 3.
- **Item 2**: fast-forward **any** clean, non-diverged branch on fetch, **always**.
  Drop the `auto_merge` gate and the main-only restriction for this path.
  `auto_merge` keeps its meaning for the dep-update flow only.
- **Item 3**: `roles = []` is allowed (and should be the natural config for a
  dotfiles/bootstrap repo).
- **Item 4**: per-repo `private = true` in config.
  CLI flag is **opt-in** (`--skip-private`), default is to include.
  When passed, only **network** operations skip private repos.
  `status` always lists them, with a visual indicator.

## Current state (what exists today)

### Config schema - `src/repomgr/config/repos_config.py`

- `RepoConfig.roles: list[Role]` is **required**, and `_roles_not_empty`
  (line 172) raises `ValueError("roles must not be empty")` on `[]`.
- No `private` field anywhere.
- `test_cmd` is always resolved in `load_config()` (per-repo override or
  `settings.default_test_cmd`), so a roles-less repo still carries a test
  command it will never run. Harmless, but worth noting.

### Cloning - `src/repomgr/git.py:329`, `src/repomgr/manager.py:112`

```python
def clone(remote: str, dest: Path) -> None:
    _run_git(dest.parent, "clone", remote, str(dest))
```

`_run_git` passes `cwd=dest.parent` to `subprocess.run`.
**Latent bug**: when the parent directory does not exist, `subprocess.run`
raises `FileNotFoundError`, **not** `GitError`.
`manager.clone_missing` only catches `GitError`, so a single repo with a custom
`path` under a missing parent (`~/projects/legacy`, `~/.config/...`) aborts the
whole batch instead of rendering one failed row.
The docstring papers over this with "The parent directory must exist."
This is exactly the case item 1 was reaching for, so fold the fix in here.

### Fetch + fast-forward - `src/repomgr/manager.py:81`

```python
if (
    repo.auto_merge
    and git.current_branch(repo.path) == "main"
    and git.is_clean(repo.path)
    and not git.has_diverged(repo.path)
):
    git.fast_forward(repo.path)
```

Every branch-aware git helper defaults to `branch="main"`:
`is_behind_remote`, `is_ahead_of_remote`, `has_diverged`, `fast_forward`
(which merges `origin/<branch>`), and `get_main_sha` hard-codes `main`.
Some older repos still default to `master`, so any assumption of `main` is
wrong for them - another reason item 2 must resolve the real upstream instead
of hard-coding a branch name.

There is **no helper to resolve a branch's upstream**.
That matters: `is_behind_remote(cwd, branch)` runs
`rev-list --count <branch>..origin/<branch>`, which raises `GitError` when the
branch has no counterpart on origin (a purely local branch).

`manager.status_all` (lines 168-170) also computes `behind`/`ahead` against
`main` regardless of what is checked out, so the dashboard already reports the
wrong branch's state for anyone not on main. Item 2 should fix this too.

### Health - `src/repomgr/health.py:115`

```python
if live.is_behind and not config.auto_merge:
    reasons.append("behind origin/main")
```

This coupling goes stale under item 2: once fetch fast-forwards
unconditionally, `is_behind` after a fetch means the ff was *refused*
(dirty tree, diverged, or no upstream), which is worth flagging regardless of
`auto_merge`.

Also `live.branch != "main"` yields a YELLOW "on branch X, not main".
That reads oddly next to item 2, which normalises working off main.
Decision (Q1): keep the YELLOW, but reword to just "on branch X" - dropping
"not main" removes the implied judgement while still surfacing the branch.
(With the check that default might not be main)

### Role consumers (all already guarded)

- `manager.py:174` - `Role.SOURCE in repo.roles` gates the unreleased-tag check.
- `manager.py:205` - `Role.CONSUMER in repo.roles` gates the deps-behind check.
- `update.py:444` - `Role.CONSUMER not in repo_conf.roles` skips the repo.

So empty roles degrades correctly on its own: a `roles = []` repo is never
tested, never tagged, never dep-updated. It just gets cloned, fetched, pulled,
and shown in status. That is exactly what dotfiles/bootstrap want.

The one gap: `deps.build_dep_graph` (line 194) parses `pyproject.toml` for
**every** repo, not just consumers. A roles-less repo with no pyproject falls
into the `graph[name] = []` early-return, so it works by accident today.
Worth adding an explicit role check while we are here.

### Renderer - `src/repomgr/renderer.py:40`

`StatusRow` is a flat dataclass (`name`, `health`, `branch`, `is_clean`,
`is_behind`, `is_ahead`, `state`, `deps_behind`); `render_status` builds an
8-column Rich table from it. Needs a `private` field plus an indicator.

## Proposed approach

### Config (items 3 + 4a)

```python
roles: list[Role] = Field(default_factory=list)   # was: required, non-empty
private: bool = False
```

- Delete the `_roles_not_empty` validator.
- `roles` becomes optional and defaults to `[]`, so a dotfiles entry is just
  `name` + (inherited) `owner`.
- `private` is per-repo only. No `settings.private` default: "all my repos are
  private" is not the shape of the problem, and the flag is opt-in anyway.
- `load_config()` needs no changes for either field - both have safe defaults
  and neither participates in the settings-fallback resolution.

### Clone robustness (item 1)

In `git.clone`, create `dest.parent` before shelling out:

```python
dest.parent.mkdir(parents=True, exist_ok=True)
_run_git(dest.parent, "clone", remote, str(dest))
```

Keeps the `FileNotFoundError` out of `manager.clone_missing`'s blind spot and
makes custom `path` targets work unattended. Update the docstring, which
currently asserts the opposite.

### Pull the current branch (item 2)

New helper in `git.py`:

```python
def upstream_branch(cwd: Path) -> str | None:
    """Return the upstream ref (eg 'origin/main') for HEAD, or None."""
    # git rev-parse --abbrev-ref --symbolic-full-name @{u}
```

Returns `None` on `GitError` (no upstream configured, or detached HEAD).

Then `fetch_all` becomes:

1. `branch = git.current_branch(repo.path)`; skip the ff when it is `"HEAD"`
   (detached).
2. `upstream = git.upstream_branch(repo.path)`; skip when `None`.
3. ff when `git.is_clean(...)` and not diverged against **that** branch.
4. `git.merge_ff_only(repo.path, upstream)` - `merge_ff_only` already exists and
   takes an arbitrary ref, so `fast_forward`'s hard-coded `origin/<branch>` is
   not in the way.

`is_behind_remote` / `is_ahead_of_remote` / `has_diverged` keep their
`branch="main"` defaults for existing callers, but `fetch_all` and `status_all`
pass the live branch. Their `rev-list` refs should be built from the resolved
upstream rather than assuming `origin/<branch>`.

Knock-on edits:

- `manager.status_all`: pass the current branch to the behind/ahead calls.
- `health.py`: drop `and not config.auto_merge` from the behind check; reword
  the behind reason so it is not main-specific ("behind upstream"), and reword
  the branch reason from "on branch X, not main" to just "on branch X" (Q1).

### Skip private repos (item 4b)

- Shared filter helper (in `manager.py`, next to the other orchestration):

  ```python
  def select_repos(config, *, skip_private: bool) -> list[RepoConfig]:
  ```

- `--skip-private` flag on the **network** commands: `fetch`, `clone-missing`,
  `update-deps`.
  Rationale for `update-deps`: it fetches, and it pushes on `auto_merge`.
- **Not** on `status` (always shows everything) or `stale-branches` (listing and
  `branch -d` are local; `delete_remote_branch` is the one network op there, but
  that path is unreachable from the CLI - see Q3).
- `status` also keeps computing behind/ahead for private repos even without
  `--skip-private` (Q2): those are local `rev-list` calls against already-fetched
  refs, no network and no auth, so `status` stays fully local and always accurate.
- Skipped repos get a `lg.info("skipping private repo {}", name)` so a
  credential-less run is legible rather than silently short.
- `status` indicator: add `private: bool` to `StatusRow` and mark the Repo cell
  (eg `name 🔒`, or a dim style) rather than adding a 9th column to an already
  wide table.

## Resolved decisions

- **Q1** (health branch reason): keep the YELLOW, but reword "on branch X, not
  main" to just "on branch X". Applies to every repo, not only `roles = []`
  ones; dropping "not main" removes the implied judgement now that item 2
  normalises living off main. Folded into the health section above.
- **Q2** (status behind/ahead for private repos): do **not** skip them. `status`
  stays fully local (already-fetched refs, no network, no auth) and always
  accurate, private or not. Folded into the private-skip section above.
- **Q3** (stale-branches remote delete): incidental finding, **not** part of the
  original four-item ask - it surfaced while auditing which commands touch the
  network. `delete_remote_branch` is unreachable from the CLI today (only
  `branch -d` runs from `manager.stale_branches`), so it needs no `--skip-private`
  flag. Left as a note, no code change.
- **Q4** (live config migration): yes. Only one private repo exists today -
  `controcanto` - so the migration is a single `private = true` on that entry
  in `repos.toml`.
- **Branch names**: some older repos default to `master`, not `main`. This is
  the core reason item 2 resolves the real upstream via `upstream_branch`
  rather than assuming `origin/main`; the `branch="main"` helper defaults stay
  only for their existing callers.

## Phase sketch (for the tracked-development folder)

1. **Schema**: `roles` optional/empty + `private` field; tests
   (`test_empty_roles_raises` at `tests/config/test_repos_config.py:459`
   inverts to assert empty is accepted; add a roles-omitted case and a
   `private` round-trip).
2. **Clone**: `mkdir(parents=True)` in `git.clone`; docstring; test for a
   missing-parent destination.
3. **Pull current branch**: `upstream_branch` helper, `fetch_all` rework,
   `status_all` branch correctness, `health` behind-reason decoupling.
4. **Private skip**: `select_repos` helper, `--skip-private` on the three
   network commands, `StatusRow.private` + renderer indicator.
5. **Docs + example + migrate**: `repos.toml.example` (document `roles = []`
   for plain repos and `private`), `docs/library/repos_config.md`, then the
   live config (`private = true` on `controcanto`, the only private repo).

Phases 1-4 are independent enough to land in any order, but 1 gates 4
(the field must exist) and 3 is the only one that touches `health.py`.
