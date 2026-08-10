# repomgr release - cut a source repo's version tag

Spun off from `abyss/plans/00_template_alignment/00_feature_inventory.md`, where the abyss reboot
needed `pose-tools@v0.1.0` to exist and the question came up of whether the release flow should be
automated in `python-project-template`. It should not - it belongs here. **Not scheduled**: abyss
cuts that tag by hand. This file records the assessment so it is not re-derived later.

## The gap

The release process lives only as prose in `linux-box-cloudflare/docs/git-tag-libraries.md`
("Library release checklist"): check `[project.urls]`, check `[tool.hatch.metadata]
allow-direct-references`, append a `CHANGELOG.md` entry, bump `[project] version`, commit,
`git tag -a vX.Y.Z`, `git push origin main vX.Y.Z`, verify the install from the tag.

repomgr already owns everything *downstream* of that tag:

- `deps.resolve_latest_tags()` - newest tag per library, read from the local clone
- `deps.update_pyproject()` - in-place `@vX.Y.Z` rewrite by string replacement, so formatting
  and comments survive
- `update.py` - `deps/update_*` branch, `uv sync`, test command, optional auto-merge
- `git.commits_after_last_tag()` - already the "has unreleased commits" signal
- `repos.toml` - already classifies `roles = ["source"] / ["consumer"]`

So the missing piece is only the source side: bump, changelog, tag. `repomgr release <repo>`
then pairs with the existing `repomgr update-deps` to propagate.

## Why here and not in the template

- A `scripts/release.py` in `python-project-template` is **copied, not linked** - every repo gets
  a frozen fork that drifts the moment the release rules change. Shared logic, not per-project glue.
- A `make release` recipe is the wrong shape for validation + file edits + git. Acceptable later as
  a one-line delegation to this command, for discoverability from inside a repo.
- repomgr already has the git helpers, the pyproject parsing, and the source/consumer roles.

## Sketch

1. **Preconditions**, currently prose and therefore skippable: clean tree, on `main`,
   `[project.urls]` present, `allow-direct-references` set when the repo has direct references,
   target tag unused, `commits_after_last_tag() > 0`.
2. **Bump** `[project] version` per `--bump patch|minor|major`, reusing the in-place rewrite
   approach from `update_pyproject`.
3. **Changelog**: scaffold the Keep a Changelog entry from `git log <last-tag>..HEAD`, leave the
   prose to the human. Only `llm-core`, `fastapi-tools` and `media-downloader` have a
   `CHANGELOG.md` today, so the command must handle creating one.
4. **Commit + annotated tag** (`git tag -a`, never lightweight, never moved).

## Note: pushing, and the unauthenticated case

This box holds no GitHub credentials - pushes happen from a `g7` session - so `release` must stop
after the local commit and annotated tag and hand `git push origin main vX.Y.Z` back to the user.

The building block for that may already exist: `--skip-private` (`cli.py`, `manager.select_repos`)
is today about repo visibility, but it is the same shape as a general "this environment cannot
authenticate, skip the network steps" flag. Worth assessing whether the two collapse into one
option rather than adding a parallel one. **Not expanded here - assess when this is picked up.**

## Prerequisite in the live config

`linux-box-cloudflare/configs/repomgr/repos.toml` (the deployed one, not `repos.toml.example`)
lists `abyss` and `pose-tools` with no `roles`, i.e. fetch-only. They need
`pose-tools -> roles = ["source"]` and `abyss -> roles = ["consumer"]` for any of this to apply.
That edit is happening in the abyss reboot independently of this initiative.
