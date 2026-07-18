# User Guide

**repomgr** tracks a fleet of local Python repos, keeps them up to date, and automatically bumps git-sourced dependencies across consumers.

---

## Prerequisites

- Linux, Python 3.14+
- [uv](https://docs.astral.sh/uv/) package manager

---

## Setup

### 1. Install

```bash
uv sync
```

### 2. Create repos.toml

Copy the annotated example and edit it:

```bash
cp repos.toml.example repos.toml
```

The file has two sections: a global `[settings]` block and one `[[repo]]` entry per tracked repo.

```toml
[settings]
base_path        = "~/repos"
default_test_cmd = "uv run pytest"
state_file       = "./repos.state.json"
owner            = "you"          # default owner for every repo
transport        = "ssh"          # or "https"

[[repo]]
name   = "my-lib"
roles  = ["source"]
auto_merge = true

[[repo]]
name   = "my-app"
roles  = ["consumer"]
```

The clone URL is derived from `transport`/`host`/`owner` and the repo `name`;
there is no `remote` URL field.

See [repos.toml.example](https://github.com/Pitrified/repomgr/blob/main/repos.toml.example) for a fully annotated reference.

### 3. Clone any repos not yet on disk

```bash
repomgr clone-missing
```

### 4. Verify the dashboard

```bash
repomgr status
```

---

## repos.toml reference

### [settings]

| Key | Default | Description |
|-----|---------|-------------|
| `base_path` | `~/repos` | Root directory for clones. Each repo lands at `base_path/<name>` unless overridden. |
| `default_test_cmd` | `uv run pytest` | Test command used when a repo does not define `test_cmd`. |
| `state_file` | `./repos.state.json` | Path to the generated state file. Relative paths are resolved from the directory containing `repos.toml`. |
| `owner` | none | Default repo owner/org applied to every repo without its own `owner`. |
| `host` | `github.com` | Git host used to build clone URLs. |
| `transport` | `ssh` | Git transport (`ssh` or `https`) used to build clone URLs. HTTPS does not authenticate on its own - see the library reference. |

### [[repo]]

| Key | Required | Description |
|-----|----------|-------------|
| `name` | yes | Unique short identifier - used in commands and the dep graph. |
| `owner` | resolved | Per-repo override or `settings.owner`. An unresolvable owner is an error. |
| `repo_name` | no | Remote repo name when it differs from `name`. Defaults to `name`. |
| `roles` | no | `["source"]`, `["consumer"]`, `["source", "consumer"]`, or `[]`. Defaults to `[]` - a plain repo that is only cloned/fetched/pulled. |
| `auto_merge` | no | `true` to fast-forward merge and push after a successful dep update. Default `false`. |
| `private` | no | `true` to skip this repo on network commands run with `--skip-private`. Default `false`. `status` always lists it (with a lock marker). |
| `path` | no | Explicit clone location. Defaults to `base_path/name`. |
| `test_cmd` | no | Per-repo test command. Defaults to `settings.default_test_cmd`. |

The clone URL (`remote`) is computed from `transport`/`host`/`owner`/`repo_name`
and is read-only - there is no `remote` field to set.

**Roles** control how repomgr treats each repo:

- `source` - the repo produces versioned releases (tags) that other repos pin.
- `consumer` - the repo has git-sourced deps in its `pyproject.toml` pointing at tracked source repos.

A mid-layer repo that both produces and consumes can have both roles. A repo
with **no** roles (`roles = []`, or the key omitted) is a plain repo - dotfiles,
bootstrap, notes - that repomgr only clones, fetches, and fast-forwards; it is
never tested, tagged, or dep-updated.

---

## Commands

All commands accept `--config` / `-c` to specify an alternative path to `repos.toml`. The path is resolved in this order: the `--config` flag, the `REPOMGR_CONFIG` environment variable, then `repos.toml` in the working directory.

The global `--log-level` option sets logging verbosity for every command (default `INFO`). It is placed before the subcommand, e.g. `repomgr --log-level DEBUG status`. Accepted values: `TRACE`, `DEBUG`, `INFO`, `SUCCESS`, `WARNING`, `ERROR`, `CRITICAL` (case-insensitive).

---

### `repomgr status`

```bash
repomgr status
```

Prints a four-level health dashboard across all tracked repos. For each repo it shows:

- Current branch and working-tree cleanliness
- Whether the local branch is ahead of, behind, or in sync with remote
- Which tracked git deps have a newer version available (consumer repos)
- An overall health score in the single-letter `H` column

The `H` column collapses the health level to one colored letter:

| Letter | Level  | Meaning |
|--------|--------|---------|
| `G`    | green  | All clear. |
| `Y`    | yellow | Local hygiene advisory: uncommitted changes, a failed test run, on a feature branch, or never fetched. |
| `O`    | orange | Dependency staleness: tracked deps behind a source tag, or a source with unreleased commits since its last tag. |
| `R`    | red    | Sync is broken and needs action now: not on disk, diverged, behind upstream (run `fetch`), ahead with unpushed commits, or a never-pushed local branch whose commits exist on no remote (run `push`). |

The full reason for every non-green repo is printed as a footnote below the table, so the collapsed letter loses no detail. This command is read-only - it never modifies any repo.

---

### `repomgr fetch`

```bash
repomgr fetch
```

Runs `git fetch` on every tracked repo. After fetching, if a repo meets all of the following conditions, its **checked-out branch** is fast-forwarded to its upstream automatically:

- The branch is not detached (not a bare `HEAD`)
- The branch has a configured upstream
- Working tree is clean
- The branch and its upstream have not diverged

This works on whatever branch is checked out (`main`, `master`, or any tracking branch) and is not gated on `auto_merge` (which now only affects `update-deps`). Repos that fail any condition are fetched but not merged; a note is printed. Failures on individual repos are logged as warnings and do not stop the others.

Pass `--skip-private` to skip repos marked `private = true` (useful for an unattended run without credentials for private remotes). The same flag is available on `push`, `clone-missing`, and `update-deps`.

---

### `repomgr push`

```bash
repomgr push
```

The counterpart to `fetch`: where `fetch` fast-forwards repos that are **behind** their upstream, `push` pushes repos that are **ahead**, so nothing is left unpushed. For each tracked repo (never a detached `HEAD`) it does one of:

- **Tracked branch**: pushes the checked-out branch to `origin` when it is ahead of its upstream and has not diverged (a diverged branch is skipped with a warning - resolve it manually).
- **Never-pushed branch** (no upstream configured): if the branch has local-only commits that exist on no remote, it is published with `git push --set-upstream` so it reaches the remote and starts tracking; a branch with nothing local is skipped.

Repos that have nothing to push, or fail a condition, are skipped with a log line. A push failure on one repo (for example an auth error) is reported and does not stop the others. Pass `--skip-private` to skip repos marked `private = true`.

---

### `repomgr clone-missing`

```bash
repomgr clone-missing
```

Iterates all tracked repos and clones any that are not yet on disk. Repos that already exist are silently skipped.

---

### `repomgr update-deps`

```bash
repomgr update-deps [OPTIONS]
```

The main automation command. For each `consumer` repo (in topological order, sources first) it:

1. Checks preconditions - clean working tree, on `main`, not behind remote.
2. Parses git-sourced deps from `pyproject.toml` and resolves the latest available tag for each.
3. If at least one dep is outdated, creates a timestamped branch (`deps/update_YYYYMMDD_HHMMSS`), rewrites the pinned tags, runs `uv sync`, and runs the test suite.
4. On success - merges to `main` and pushes (if `auto_merge = true`), or leaves the branch for review.
5. On test failure - leaves the update branch checked out for manual inspection.

State (last run time, outcome, test result) is persisted to `repos.state.json` after each repo regardless of outcome.

**Options**

| Flag | Description |
|------|-------------|
| `--dry-run` | Print what would change without writing anything. |
| `--no-tests` | Skip the test suite; merge unconditionally on dep update. |
| `--repo NAME` / `-r NAME` | Restrict the run to a single repo by its `name`. |

```bash
# Preview what would be bumped
repomgr update-deps --dry-run

# Update only one consumer
repomgr update-deps --repo my-app

# Skip tests (useful when tests are slow or broken for other reasons)
repomgr update-deps --no-tests
```

---

### `repomgr stale-branches`

```bash
repomgr stale-branches
```

Lists branches that are merged or whose remote tracking ref is gone, for every on-disk repo. You are prompted interactively for each branch - press `y` to delete it locally, `n` to keep it.

---

### `repomgr dep-graph`

```bash
repomgr dep-graph
```

Prints the source-to-consumer dependency tree for all tracked repos. Useful for understanding update order and spotting circular deps.

---

## Typical daily workflow

```bash
# 1. Bring everything up to date from remotes
repomgr fetch

# 2. Check the fleet at a glance
repomgr status

# 3. Bump outdated git deps across all consumers
repomgr update-deps

# 4. Clean up old update branches
repomgr stale-branches
```

---

## Troubleshooting

**`Config file not found`** - Run commands from the directory that contains `repos.toml`, pass `--config path/to/repos.toml`, or set `REPOMGR_CONFIG=path/to/repos.toml`.

**Repo is skipped during `update-deps`** - The most common reasons are: not on `main`, dirty working tree, or local `main` is behind remote. Run `repomgr status` to see which condition applies, then fix it manually.

**`update-deps` leaves a branch instead of merging** - Either `auto_merge` is `false` for that repo, or the test suite failed. Inspect the branch, fix the issue, and merge manually, or rerun with `--no-tests` if the failure is unrelated.
