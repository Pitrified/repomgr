"""Traffic-light health scoring for tracked repositories.

This module is a pure computation layer: it accepts typed data structures and
returns a ``HealthReport``.  It never calls git, reads files, or writes state.
All inputs are gathered by the caller (``manager.py``) before invoking
``compute_health()``.

Pattern rules:
    RED conditions are checked first.  If the repo is not on disk no further
    checks are meaningful, so the function returns early.  YELLOW conditions
    are all collected before determining the final status; the caller receives
    every reason, not just the first one that triggered.
"""

from dataclasses import dataclass
from dataclasses import field
from enum import StrEnum

from repomgr.state import RepoState

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class HealthStatus(StrEnum):
    """Overall traffic-light health level for a repository.

    Severity increases GREEN < YELLOW < ORANGE < RED.

    Attributes:
        GREEN: All checks passed; repo is in good shape.
        YELLOW: A local-hygiene advisory (dirty tree, failed test, feature
            branch, never fetched) that warrants attention but is not urgent.
        ORANGE: Dependency staleness (deps behind a source tag, or a source
            with unreleased commits) that should be acted on soon.
        RED: Sync is broken (missing on disk, diverged, behind, or unpushed
            commits) and requires immediate action.
    """

    GREEN = "green"
    YELLOW = "yellow"
    ORANGE = "orange"
    RED = "red"


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


@dataclass
class LiveRepoStatus:
    """Current git status gathered at check time.

    Populated by cheap git calls in ``manager.py`` immediately before
    ``compute_health()`` is called.

    Attributes:
        repo_exists: Whether the local clone directory is present.
        branch: Name of the currently checked-out branch.
        is_clean: ``True`` when the working tree has no uncommitted changes.
        is_behind: ``True`` when local main is behind the remote tracking branch.
        is_ahead: ``True`` when local main has commits not yet pushed.
        has_diverged: ``True`` when local and remote have both advanced.
        has_unpushed_commits: ``True`` when the branch has no upstream yet still
            has commits that exist on no remote (a never-pushed local branch).
    """

    repo_exists: bool
    branch: str = ""
    is_clean: bool = True
    is_behind: bool = False
    is_ahead: bool = False
    has_diverged: bool = False
    has_unpushed_commits: bool = False
    has_unreleased_commits: bool = False


@dataclass
class HealthReport:
    """Result of a single health evaluation.

    Attributes:
        status: Overall ``HealthStatus`` for the repository.
        reasons: Human-readable explanation for each non-green condition,
            in evaluation order.  Empty when status is GREEN.
    """

    status: HealthStatus
    reasons: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------


def _collect_red_reasons(live: LiveRepoStatus) -> list[str]:
    """Return all RED reason strings for a live repo.

    RED covers broken sync with the upstream.  When the branch has diverged the
    single ``diverged from upstream`` reason is emitted and the separate behind/
    ahead lines are suppressed (they are implied).  Since ``has_diverged`` means
    both behind and ahead, at most one of behind/ahead can fire otherwise.  A
    never-pushed local branch (no upstream, so behind/ahead cannot be computed)
    is caught separately via ``has_unpushed_commits``.

    Args:
        live: Current git status gathered at check time.

    Returns:
        List of human-readable reason strings (may be empty).
    """
    if live.has_diverged:
        return ["diverged from upstream"]

    reasons: list[str] = []
    if live.is_behind:
        reasons.append("behind upstream")
    if live.is_ahead:
        reasons.append("ahead of upstream (unpushed commits)")
    if live.has_unpushed_commits:
        reasons.append("unpushed commits (branch not on remote)")
    return reasons


def _collect_orange_reasons(
    live: LiveRepoStatus,
    deps_behind: list[str] | None,
) -> list[str]:
    """Return all ORANGE reason strings for a live repo.

    ORANGE covers dependency staleness: a source repo with commits past its last
    tag, or a consumer whose tracked deps have a newer tag available.

    Args:
        live: Current git status gathered at check time.
        deps_behind: Names of tracked deps with newer tags available.

    Returns:
        List of human-readable reason strings (may be empty).
    """
    reasons: list[str] = []

    if live.has_unreleased_commits:
        reasons.append("unreleased commits since last tag")

    if deps_behind:
        dep_names = ", ".join(deps_behind)
        reasons.append(f"deps behind: {dep_names}")

    return reasons


def _collect_yellow_reasons(
    state: RepoState,
    live: LiveRepoStatus,
) -> list[str]:
    """Return all YELLOW reason strings for a live repo.

    YELLOW covers local hygiene: a feature branch, an uncommitted working tree,
    a failed test run, or a repo that has never been fetched.

    Args:
        state: Persisted state from ``StateStore``.
        live: Current git status gathered at check time.

    Returns:
        List of human-readable reason strings (may be empty).
    """
    reasons: list[str] = []

    if live.branch and live.branch not in ("main", "master"):
        reasons.append(f"on branch {live.branch}")

    if not live.is_clean:
        reasons.append("uncommitted changes")

    if state.last_test_passed is False:
        reasons.append("last test run failed")

    if state.last_fetch_at is None:
        reasons.append("never fetched")

    return reasons


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def compute_health(
    state: RepoState,
    live: LiveRepoStatus,
    deps_behind: list[str] | None = None,
) -> HealthReport:
    """Compute health status for a single repo.

    Evaluation order: a repo missing on disk short-circuits to RED immediately.
    Otherwise every RED, ORANGE, and YELLOW reason is collected, and the final
    status is the highest severity that has any reason (RED > ORANGE > YELLOW >
    GREEN).  The returned reasons are concatenated in descending severity order,
    so a RED report still lists its lower-level reasons underneath.

    Buckets: RED covers broken upstream sync (missing, diverged, behind, ahead);
    ORANGE covers dependency staleness (deps behind, unreleased commits); YELLOW
    covers local hygiene (dirty tree, failed test, feature branch, never fetched).

    Args:
        state: Persisted state from ``StateStore``.
        live: Current git status gathered at check time.
        deps_behind: Names of tracked deps with newer tags available.
            Pass ``None`` or an empty list when the repo is not a consumer.

    Returns:
        ``HealthReport`` with overall status and list of reasons.
    """
    if not live.repo_exists:
        return HealthReport(status=HealthStatus.RED, reasons=["repo not found on disk"])

    red_reasons = _collect_red_reasons(live)
    orange_reasons = _collect_orange_reasons(live, deps_behind)
    yellow_reasons = _collect_yellow_reasons(state, live)

    reasons = red_reasons + orange_reasons + yellow_reasons

    if red_reasons:
        return HealthReport(status=HealthStatus.RED, reasons=reasons)
    if orange_reasons:
        return HealthReport(status=HealthStatus.ORANGE, reasons=reasons)
    if yellow_reasons:
        return HealthReport(status=HealthStatus.YELLOW, reasons=reasons)

    return HealthReport(status=HealthStatus.GREEN)
