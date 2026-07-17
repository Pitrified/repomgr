# implementation tracking

Four small repomgr fixes bundled together: clone into custom/missing parents,
fast-forward the current branch (not just `main`), allow `roles = []` for
non-Python repos, and a `--skip-private` flag for network commands. Analysis and
decisions in [`00_start.md`](00_start.md).

## Key decisions

- **`roles` becomes optional/empty** (default `[]`): a dotfiles/bootstrap repo is
  clone/fetch/pull only, never tested, tagged, or dep-updated. Role consumers are
  already guarded, so empty roles degrades correctly.
- **Fetch fast-forwards the live branch, always**, resolved via a new
  `upstream_branch` helper - not hard-coded to `origin/main`. Some older repos
  default to `master`; the `branch="main"` helper defaults stay only for their
  existing callers. `auto_merge` keeps its meaning for the dep-update flow only.
- **`--skip-private` is opt-in and network-only**: `fetch`, `clone-missing`,
  `update-deps`. `status` always lists every repo (with a 🔒 indicator) and stays
  fully local/accurate (Q2). `stale-branches` needs no flag - its remote-delete
  path is unreachable from the CLI (Q3).
- **Health rewording** (Q1): keep the YELLOW branch reason but drop "not main";
  decouple the behind reason from `auto_merge` and make it upstream-generic.
- **Live-config migration** is a single `private = true` on `controcanto` (Q4).
- Phases 1-4 can land in any order, but **1 gates 4** (the `private` field must
  exist) and **3 is the only one touching `health.py`**. Phase 5 (docs + migrate)
  runs last since it documents the finished shape.

## Phases

| #  | Phase                       | Plan                                        | Status  |
| -- | --------------------------- | ------------------------------------------- | ------- |
| 1  | Config schema               | [`01_config_schema.md`](01_config_schema.md)         | done    |
| 2  | Clone robustness            | [`02_clone_robustness.md`](02_clone_robustness.md)   | done    |
| 3  | Pull current branch         | [`03_pull_current_branch.md`](03_pull_current_branch.md) | done    |
| 4  | Skip private repos          | [`04_skip_private.md`](04_skip_private.md)           | done    |
| 5  | Docs, example, migrate      | [`05_docs_and_migrate.md`](05_docs_and_migrate.md)   | done    |

Status values: draft / planned / in progress / done / superseded / discarded.

## Log

Append-only. Newest at the bottom.

- 2026-07-17 : folded 5 ANS tags (Q1-Q4 + master-branch addition) into `00_start.md`; converted "Open questions" to "Resolved decisions".
- 2026-07-17 : bootstrapped the tracking folder; derived phases 1-5 from the `00_start.md` sketch, all `planned`.
- 2026-07-17 : phase 1 - `roles` now `Field(default_factory=list)`, dropped `_roles_not_empty`, added `private: bool = False`; inverted `test_empty_roles_raises` to `..._allowed` and added roles-omitted + private round-trip tests. Full suite green (211 passed, ruff/pyright clean).
- 2026-07-17 : phase 2 - `git.clone` now `mkdir(parents=True, exist_ok=True)` on `dest.parent`; docstring corrected; added `test_clone_creates_missing_parent`. Full suite green (212 passed).
- 2026-07-17 : phase 3 - added `git.upstream_branch`; threaded `upstream` param through `is_behind_remote`/`is_ahead_of_remote`/`has_diverged`; `fetch_all` now ff's the live branch via `merge_ff_only` (no auto_merge/main gate, skips detached HEAD + upstream-less); `status_all` resolves upstream and treats upstream-less as behind/ahead=False. Health: dropped auto_merge coupling, reworded reasons to "upstream", treat main+master as default ("on branch X"), removed now-dead `config` param from `compute_health`/`_collect_yellow_reasons`. Reworked TestFetchAll (added no-upstream/detached cases), added `upstream_branch` patches to status_all tests, added git upstream_branch tests. Full suite green (216 passed, ruff/pyright clean).
- 2026-07-17 : phase 4 - added `manager.select_repos`; `fetch_all`/`clone_missing` take `skip_private` and iterate it; `update_deps` skips private consumers inline; `--skip-private` added to `fetch`/`clone-missing`/`update-deps` CLI (not `status`/`stale-branches`); `StatusRow.private` + 🔒 marker in renderer; status_all sets private on both row paths. Added select_repos/skip-private/private-marker tests. Suite green (222 passed); CLI help confirms flag placement.
- 2026-07-17 : phase 5 - `repos.toml.example` gained plain-repo (`roles = []`) and private examples + updated field comments; `docs/library/repos_config.md`, `manager.md`, and `docs/guides/user-guide.md` updated for optional roles, `private`/`--skip-private`, and branch-agnostic fetch; migrated live config (`configs/repomgr/repos.toml` in linux-box-cloudflare) with `private = true` on `controcanto` (only private repo, confirmed by loading: 31 repos). Suite green (222), ruff/pyright clean, `mkdocs build --strict` passes. NOTE: live repos.toml also carries an unrelated pending `transport ssh->https` edit I left untouched.
