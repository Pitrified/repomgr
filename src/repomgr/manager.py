"""Orchestration layer for repomgr operations.

This module ties together git, state, health, deps, and renderer to implement
the main CLI workflows: fetch all repos, clone missing repos, display the
health-status dashboard, and manage stale branches.

Pattern rules:
    All git errors are caught per repo so one failing repo does not abort the
    entire batch.  ``status_all`` is read-only except for auto-clearing stale
    test-failure state when it detects the repo is back on main.
    Interactive prompting in ``stale_branches`` is acceptable because it is a
    human-facing flow.
"""

from copy import copy
from datetime import UTC
from datetime import datetime
from pathlib import Path

from loguru import logger as lg
import typer

from repomgr import deps as _deps
from repomgr import git
from repomgr.config.repos_config import RepoConfig
from repomgr.config.repos_config import RepomgrTomlConfig
from repomgr.config.repos_config import Role
from repomgr.git import GitError
from repomgr.health import LiveRepoStatus
from repomgr.health import compute_health
from repomgr.renderer import StatusRow
from repomgr.renderer import render_clone_result
from repomgr.renderer import render_fetch_result
from repomgr.renderer import render_push_result
from repomgr.renderer import render_stale_branches
from repomgr.renderer import render_status
from repomgr.state import RepoState
from repomgr.state import StateStore

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def select_repos(
    config: RepomgrTomlConfig, *, skip_private: bool
) -> list[RepoConfig]:
    """Return the repos a network command should act on.

    When *skip_private* is ``True``, repos marked ``private`` are dropped and
    each is logged so a credential-less run is legible rather than silently
    short.  When ``False`` every repo is returned unchanged.

    Args:
        config: Loaded repos config with all repo definitions.
        skip_private: Exclude private repos when ``True``.

    Returns:
        The list of repos to process.
    """
    if not skip_private:
        return list(config.repos)

    selected: list[RepoConfig] = []
    for repo in config.repos:
        if repo.private:
            lg.info("skipping private repo {}", repo.name)
            continue
        selected.append(repo)
    return selected


def fetch_all(
    config: RepomgrTomlConfig,
    store: StateStore,
    *,
    skip_private: bool = False,
) -> None:
    """Fetch all repos, auto-merge where configured, and display results.

    For each tracked repo the function:

    1. Skips with a warning if the local clone is missing.
    2. Runs ``git fetch`` and updates persisted state.
    3. Fast-forwards the checked-out branch to its resolved upstream whenever
       the working tree is clean, the branch is not diverged, and an upstream
       exists (skipped for detached HEAD or an upstream-less local branch).
    4. Renders the fetch result to stdout.
    5. Writes updated state to disk.

    Any ``GitError`` for a single repo is logged and processing continues
    with the next repo.

    Args:
        config: Loaded repos config with all repo definitions.
        store: State store for reading and persisting fetch results.
        skip_private: Skip repos marked ``private`` (opt-in, network command).
    """
    for repo in select_repos(config, skip_private=skip_private):
        if not repo.path.exists():
            lg.warning("skipping {} - not on disk", repo.name)
            continue

        try:
            result = git.fetch(repo.path)
            state = store.get(repo.name)
            state.last_fetch_at = datetime.now(tz=UTC)
            state.new_tags_since_last_fetch = result.new_tags
            try:
                state.last_seen_main_sha = git.get_main_sha(repo.path)
            except GitError:
                lg.debug("could not read main SHA for {}", repo.name)

            branch = git.current_branch(repo.path)
            upstream = git.upstream_branch(repo.path)
            if (
                branch != "HEAD"
                and upstream is not None
                and git.is_clean(repo.path)
                and not git.has_diverged(repo.path, branch, upstream)
            ):
                git.merge_ff_only(repo.path, upstream)
                lg.info("fast-forwarded {} ({} -> {})", repo.name, branch, upstream)

            render_fetch_result(repo.name, result)
            store.save(state)

        except GitError as e:
            lg.warning("skipping {}: {}", repo.name, e)


def clone_missing(
    config: RepomgrTomlConfig,
    *,
    skip_private: bool = False,
) -> None:
    """Clone repos that are not yet on disk.

    Existing clones are silently skipped.  Clone failures are rendered
    to stdout and processing continues with the next repo.

    Args:
        config: Loaded repos config with all repo definitions.
        skip_private: Skip repos marked ``private`` (opt-in, network command).
    """
    for repo in select_repos(config, skip_private=skip_private):
        if repo.path.exists():
            lg.debug("skipping {} - already on disk", repo.name)
            continue

        try:
            git.clone(repo.remote, repo.path)
            render_clone_result(repo.name, success=True)
        except GitError as e:
            render_clone_result(repo.name, success=False, error=str(e))


def push_all(
    config: RepomgrTomlConfig,
    *,
    skip_private: bool = False,
) -> None:
    """Push every repo that is ahead of its upstream.

    This is the counterpart to ``fetch_all``: fetch auto-fast-forwards the
    *behind* case, and this pushes the *ahead* case so nothing stays unpushed.
    For each tracked repo the function:

    1. Skips with a warning if the local clone is missing.
    2. Resolves the current branch and its upstream; skips (logged) a detached
       HEAD (nothing to push).
    3. A branch with no upstream is published with ``--set-upstream`` when it has
       local-only commits, so a never-pushed branch reaches the remote; a
       no-upstream branch with nothing local is skipped.
    4. For a tracked branch, skips repos that are not ahead of their upstream,
       and skips (with a warning) a diverged branch - pushing it would need a
       force or a rebase, which is left to the user.
    5. Pushes the branch to ``origin`` and renders the result.

    Any ``GitError`` for a single repo (including an auth failure on a host
    without credentials) is caught, rendered as a failure, and processing
    continues with the next repo.

    Args:
        config: Loaded repos config with all repo definitions.
        skip_private: Skip repos marked ``private`` (opt-in, network command).
    """
    for repo in select_repos(config, skip_private=skip_private):
        if not repo.path.exists():
            lg.warning("skipping {} - not on disk", repo.name)
            continue

        try:
            branch = git.current_branch(repo.path)
            if branch == "HEAD":
                lg.info("skipping {} - detached HEAD, nothing to push", repo.name)
                continue

            upstream = git.upstream_branch(repo.path)
            if upstream is None:
                # Never-pushed branch: publish it (with tracking) only if it has
                # local-only commits; otherwise there is nothing to send.
                if not git.has_unpushed_commits(repo.path, branch):
                    lg.debug("{} - no upstream and nothing to push", repo.name)
                    continue
                git.push(repo.path, branch, set_upstream=True)
                render_push_result(repo.name, success=True)
                continue

            if not git.is_ahead_of_remote(repo.path, branch, upstream):
                lg.debug("{} - nothing to push", repo.name)
                continue

            if git.has_diverged(repo.path, branch, upstream):
                lg.warning("skipping {} - diverged, resolve manually", repo.name)
                continue

            git.push(repo.path, branch)
            render_push_result(repo.name, success=True)

        except GitError as e:
            render_push_result(repo.name, success=False, error=str(e))


def status_all(
    config: RepomgrTomlConfig,
    store: StateStore,
    dep_graph: dict[str, list[str]],  # noqa: ARG001 - reserved for future use
) -> None:
    """Display the health dashboard for all repos.

    This function is read-only - it never modifies persisted state.

    For each tracked repo the function:

    1. Collects a ``LiveRepoStatus`` (cheap git calls) when the clone exists.
    2. Resolves which tracked deps have newer tags (consumer repos only).
    3. Computes a ``HealthReport`` via ``health.compute_health()``.
    4. Assembles a ``StatusRow`` and passes all rows to
       ``renderer.render_status()``.

    Any ``GitError`` for a single repo is logged and that repo is omitted from
    the dashboard rather than aborting the whole run.

    Args:
        config: Loaded repos config with all repo definitions.
        store: State store for reading persisted state.
        dep_graph: Adjacency list of tracked deps.  Reserved for callers that
            want to pre-compute the graph; not currently used internally.
    """
    rows: list[StatusRow] = []

    for repo in config.repos:
        state = store.get(repo.name)

        if not repo.path.exists():
            live = LiveRepoStatus(repo_exists=False)
            health = compute_health(state, live)
            rows.append(
                StatusRow(
                    name=repo.name,
                    health=health,
                    branch="",
                    is_clean=True,
                    is_behind=False,
                    is_ahead=False,
                    state=state,
                    private=repo.private,
                )
            )
            continue

        try:
            state = _enrich_fetch_time(state, repo.path)
            branch = git.current_branch(repo.path)
            upstream = git.upstream_branch(repo.path)
            clean = git.is_clean(repo.path)
            unpushed = False
            if upstream is None:
                # No upstream (purely local branch or detached HEAD): there is
                # nothing to compare against, so behind/ahead are both false.
                # A never-pushed branch still has local-only commits, though -
                # detect them against all remotes so the work is not invisible.
                behind = ahead = False
                if branch != "HEAD":
                    unpushed = git.has_unpushed_commits(repo.path, branch)
            else:
                behind = git.is_behind_remote(repo.path, branch, upstream)
                ahead = git.is_ahead_of_remote(repo.path, branch, upstream)
            diverged = behind and ahead

            unreleased = False
            if Role.SOURCE in repo.roles:
                try:
                    unreleased = git.commits_after_last_tag(repo.path) > 0
                except GitError:
                    lg.debug("could not check tags for {}", repo.name)

            live = LiveRepoStatus(
                repo_exists=True,
                branch=branch,
                is_clean=clean,
                is_behind=behind,
                is_ahead=ahead,
                has_diverged=diverged,
                has_unpushed_commits=unpushed,
                has_unreleased_commits=unreleased,
            )

            # Auto-clear stale test-failure state: if the update flow left
            # the repo on a dep branch when tests failed, but the user has
            # since resolved the situation manually and is back on main with
            # a clean working tree, clear the failure record so status no
            # longer shows a false YELLOW.
            if (
                state.last_update_result == "failed_tests"
                and branch == "main"
                and clean
            ):
                state.last_test_passed = None
                state.last_update_result = None
                store.save(state)

            deps_behind: list[str] = []
            if Role.CONSUMER in repo.roles:
                deps_behind = _gather_deps_behind(repo, config)

            health = compute_health(state, live, deps_behind)
            rows.append(
                StatusRow(
                    name=repo.name,
                    health=health,
                    branch=branch,
                    is_clean=clean,
                    is_behind=behind,
                    is_ahead=ahead,
                    state=state,
                    deps_behind=deps_behind,
                    private=repo.private,
                )
            )

        except GitError as e:
            lg.warning("error reading status for {}: {}", repo.name, e)

    render_status(rows)


def stale_branches(config: RepomgrTomlConfig) -> None:
    """List stale branches across all repos and prompt for deletion.

    For each tracked repo the function:

    1. Skips repos not on disk.
    2. Calls ``git.list_stale_branches()`` to find candidates.
    3. Renders the list and prompts the user to confirm deletion per branch.
    4. Deletes confirmed branches via ``git.delete_branch()``.

    Prompting via ``typer.confirm()`` is intentional - this is an interactive
    human-facing operation.

    Args:
        config: Loaded repos config with all repo definitions.
    """
    for repo in config.repos:
        if not repo.path.exists():
            continue

        try:
            branches = git.list_stale_branches(repo.path)
        except GitError as e:
            lg.warning("could not list branches for {}: {}", repo.name, e)
            continue

        if not branches:
            continue

        render_stale_branches(repo.name, branches)

        for branch in branches:
            confirmed = typer.confirm(
                f"Delete branch '{branch}' from {repo.name}?",
                default=False,
            )
            if confirmed:
                try:
                    git.delete_branch(repo.path, branch)
                    lg.info("deleted branch {} from {}", branch, repo.name)
                except GitError as e:
                    lg.warning("could not delete {}: {}", branch, e)


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------


def _enrich_fetch_time(state: RepoState, repo_path: Path) -> RepoState:
    """Return *state* with ``last_fetch_at`` filled from ``.git/FETCH_HEAD`` mtime.

    When ``last_fetch_at`` is already set (written by ``repomgr fetch``), the
    state is returned unchanged.  Otherwise the mtime of ``.git/FETCH_HEAD``
    is used as a best-effort fallback: git updates that file on every fetch
    regardless of which tool triggered it.

    The original state object is never mutated; a shallow copy is returned when
    the fallback fires so callers that compare object identity are not surprised.

    Args:
        state: Persisted repo state (may have ``last_fetch_at=None``).
        repo_path: Root directory of the local clone.

    Returns:
        The same ``state`` instance when ``last_fetch_at`` is already set,
        otherwise a copy with ``last_fetch_at`` filled from the file mtime
        (or still ``None`` when ``.git/FETCH_HEAD`` does not exist).
    """
    if state.last_fetch_at is not None:
        return state
    fetch_head = repo_path / ".git" / "FETCH_HEAD"
    if not fetch_head.exists():
        return state
    enriched = copy(state)
    enriched.last_fetch_at = datetime.fromtimestamp(fetch_head.stat().st_mtime, tz=UTC)
    return enriched


def _gather_deps_behind(
    repo: RepoConfig,
    config: RepomgrTomlConfig,
) -> list[str]:
    """Return names of tracked deps with a newer tag available.

    Args:
        repo: Config for the consumer repo being evaluated.
        config: Full repos config used to look up source repo paths.

    Returns:
        List of dep repo names that have a newer tag than currently pinned.
        Returns an empty list if ``pyproject.toml`` is absent or unreadable.
    """
    pyproject = repo.path / "pyproject.toml"
    if not pyproject.exists():
        return []

    try:
        git_deps = _deps.parse_git_deps(pyproject, config.repos_by_name)
        _deps.resolve_latest_tags(git_deps, config.repos_by_name)
    except Exception:  # noqa: BLE001
        lg.warning("could not resolve deps for {}", repo.name)
        return []

    return [d.repo_name for d in git_deps if d.needs_update]
