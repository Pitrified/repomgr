# implementation tracking

Round-2 various fixes for repomgr: a fourth ORANGE health level, a narrower
single-letter Health column, ahead/behind promoted to RED, and a new `push`
command to auto-push everything that is ahead. Analysis and decisions in
[`00_start.md`](00_start.md).

## Key decisions

- **Four-level severity** (user-confirmed "Deps/tags = ORANGE"):
  RED = not on disk / diverged / behind / ahead; ORANGE = deps behind /
  unreleased commits since tag; YELLOW = uncommitted / failed test / feature
  branch / never fetched; GREEN = clear. See the table in `00_start.md`.
- **Ahead + behind move from YELLOW to RED.** Behind is cleared by `repomgr
  fetch` (existing auto-ff), ahead by the new `repomgr push`. Diverged keeps a
  single RED reason and suppresses the redundant behind/ahead lines.
- **Health cell collapses to one colored letter** `G/Y/O/R` under an `H` header;
  reason footnotes below the table are unchanged, so no information is lost.
- **`push` is symmetric with `fetch`**: network command, honors `--skip-private`,
  pushes only repos that are ahead-and-not-diverged on a branch with an upstream;
  skips (with a log) detached HEAD, no upstream, not ahead, and diverged.
- **Box cannot push** (no creds): `push` is unit-tested with mocked `git.push`;
  live end-to-end push is exercised from a g7 session, not here.

## Phases

| #  | Phase                | Plan                                        | Status  |
| -- | -------------------- | ------------------------------------------- | ------- |
| 1  | Health levels        | [`01_health_levels.md`](01_health_levels.md) | done    |
| 2  | Dashboard column     | [`02_dashboard_column.md`](02_dashboard_column.md) | done    |
| 3  | Auto-push command    | [`03_push_command.md`](03_push_command.md)   | done    |
| 4  | Docs + verification  | [`04_docs_and_verify.md`](04_docs_and_verify.md) | done    |

Status values: draft / planned / in progress / done / superseded / discarded.

## Log

Append-only. Newest at the bottom.

- 2026-07-18 : bootstrapped the tracking folder from three user asks (ORANGE level,
  narrow G/Y/O/R column, ahead/behind -> RED + auto-push). Confirmed the ORANGE
  mapping with the user ("Deps/tags = ORANGE") before planning. Derived phases 1-4,
  all `planned`. No code written yet (planning only).
- 2026-07-18 : user decided `push` gets NO `--dry-run` - the RED-ahead rows on the
  status dashboard are the push preview. Push visibility stays on `status`.
- 2026-07-18 : phase 1 - added `HealthStatus.ORANGE`; split `compute_health` into
  `_collect_red/orange/yellow_reasons`; ahead/behind now RED (diverged suppresses
  the separate lines), deps-behind/unreleased-tags now ORANGE, rest YELLOW.
  Rewrote test_health.py buckets + added precedence tests (21 tests green).
- 2026-07-18 : phase 2 - renderer `_HEALTH_COLOR` gained `ORANGE: "orange3"`
  (verified valid Rich color; plain "orange" is not), added `_HEALTH_LETTER`
  (G/Y/O/R), `_health_text` renders the letter, status column header now `H`
  (centered). Updated test_renderer.py word->letter assertions, added ORANGE row.
- 2026-07-18 : phase 3 - added `manager.push_all` (ahead-and-not-diverged, skips
  detached/no-upstream/diverged, catches GitError per repo), `renderer.render_push_result`,
  and `repomgr push [--skip-private]`. `git.push` already existed. Added TestPushAll
  (contextmanager patch helper), render_push_result tests, and a CLI push test.
- 2026-07-18 : phase 4 - docs updated (user-guide status four-level `H` table +
  `push` command section; manager.md `push_all`; cli.md + index.md). Full suite
  239 passed, ruff clean, pyright 0, `mkdocs build --strict` ok. Live `status` on
  the box confirms the `H` column (llm-core/kit-hub=O, lang-tools=Y). Feature complete.
- 2026-07-18 : bugfix (user-reported) - a never-pushed branch has no upstream, so
  ahead/behind were both False and the repo showed only YELLOW "on branch X"
  instead of RED, hiding local-only commits. Added `git.has_unpushed_commits`
  (`rev-list <branch> --not --remotes`); `status_all` probes it when upstream is
  None and branch != HEAD -> new `LiveRepoStatus.has_unpushed_commits` -> RED
  reason "unpushed commits (branch not on remote)". For coherence (a RED that
  `push` can fix) `push_all` now publishes such a branch via `git.push(...,
  set_upstream=True)`, and `git.push` gained a `set_upstream` flag. Added git +
  health + manager tests (247 passed, ruff/pyright clean); live `status` now shows
  repomgr=R on its unpushed branch. Docs updated (user-guide, manager.md).
