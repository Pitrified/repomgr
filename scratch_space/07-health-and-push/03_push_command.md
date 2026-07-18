---
status: done
---

# Phase 3 - Auto-push command

## Overview

Add a `repomgr push` command that pushes every repo which is ahead of its
upstream, symmetric with `fetch` (which already auto-fast-forwards the *behind*
case). This is the "always push everything" half of keeping repos in sync.
Context: [`00_start.md`](00_start.md) decision "Auto-push is a new `push` command"
and the Box caveat.

## Goals

1. `manager.push_all(config, *, skip_private=False)` pushes ahead-and-clean-of-
   divergence repos.
2. `repomgr push [--skip-private]` CLI command wired to it.
3. Reuses existing `git.push` and the `select_repos` filter; no new git plumbing.

## Plan

### manager.push_all

New function mirroring `fetch_all`'s shape:

```python
def push_all(config, *, skip_private: bool = False) -> None:
    for repo in select_repos(config, skip_private=skip_private):
        if not repo.path.exists():
            lg.warning("skipping {} - not on disk", repo.name)
            continue
        try:
            branch = git.current_branch(repo.path)
            upstream = git.upstream_branch(repo.path)
            if branch == "HEAD" or upstream is None:
                lg.info("skipping {} - no upstream to push to", repo.name)
                continue
            if not git.is_ahead_of_remote(repo.path, branch, upstream):
                lg.debug("{} - nothing to push", repo.name)
                continue
            if git.has_diverged(repo.path, branch, upstream):
                lg.warning("skipping {} - diverged, resolve manually", repo.name)
                continue
            git.push(repo.path, branch)
            # render a per-repo result (see renderer note below)
        except GitError as e:
            # render failure (auth errors land here on the creds-less box)
            ...
```

Order of the ahead/diverged checks matters: check `is_ahead` first (cheap gate),
then `has_diverged` only for the ahead ones, to avoid pushing a diverged branch.

### Renderer

Add a small `render_push_result(name, *, success, error=None, console=None)`
mirroring `render_clone_result` (green "pushed <name>" / red "failed <name>: err").
Reusing `render_clone_result` verbatim would print the wrong verb, so a thin
sibling is cleaner. Keep it in `renderer.py` next to `render_clone_result`.

### CLI

```python
@app.command()
def push(
    config_path: Path = _CONFIG_OPTION,
    skip_private: Annotated[bool, typer.Option("--skip-private", ...)] = False,
) -> None:
    """Push all repos that are ahead of their upstream."""
    config, _store, _dep_graph = _load(config_path)
    manager.push_all(config, skip_private=skip_private)
```

`push` is a network command, so `--skip-private` applies (same rationale as
`fetch`/`clone-missing`).

## Tests

`tests/test_manager.py` (new `TestPushAll`), all with mocked `git`:
- ahead + not diverged -> `git.push` called with `(path, branch)`.
- not ahead -> `git.push` not called.
- diverged -> not called, warning path.
- detached HEAD (`branch == "HEAD"`) / no upstream (`upstream_branch -> None`)
  -> not called.
- not on disk -> skipped, not called.
- `skip_private=True` excludes a private repo (assert `select_repos` filtering,
  consistent with existing skip-private tests).
- `GitError` from `git.push` is caught (does not abort the batch) and renders a
  failure - this is the path the creds-less box hits live.

`tests/test_renderer.py`: `render_push_result` success prints name + "pushed";
failure prints name + error.

## Box caveat

Live `repomgr push` on this host will fail auth (no GitHub creds) - expected.
Verification here is the mocked unit tests only; real push happens from g7.
Do NOT add credential handling or retries to "make it work" locally.

## Out of scope

- Auto-committing uncommitted changes before pushing (push only moves committed
  work; a dirty tree is a separate YELLOW signal).
- Force-push / rebase for diverged repos (needs human judgment).
- Pushing tags (fetch already surfaces tags; tag publishing is the dep-update
  flow's concern, not this command).

## Done when

- `repomgr push` pushes ahead-and-not-diverged repos and logs every skip.
- `--skip-private` excludes private repos.
- `uv run pytest && uv run ruff check . && uv run pyright` pass (mocked).

## Notes (as built)

- Built exactly as planned. `TestPushAll` uses a module-level
  `@contextmanager _push_patches(...)` yielding the `git.push` mock, rather than
  per-test nested `with` blocks - keeps the eight cases terse and type-clean
  (an earlier tuple-of-patches helper tripped pyright's "object not iterable").
- Added a CLI `TestPushCommand` (runs + `--skip-private` forwarding), matching
  the existing per-command CLI test pattern.
- Confirmed the box caveat holds: no live push was attempted; all push tests are
  mocked. `repomgr push --help` renders correctly on the box.
