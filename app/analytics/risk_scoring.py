"""Rule-based, explainable risk scoring (base-info.md sections 6 and 17)."""
from __future__ import annotations

from datetime import datetime

from app.models.issue import Issue
from app.models.sprint import HiddenBlocker, IssueRisk, RiskLevel, SprintMetrics

# Rule weights
BLOCKED_LONG = 30          # blocked > 2 days
BLOCKED_SHORT = 20         # blocked <= 2 days
HIGH_PRIORITY = 20         # high priority unfinished
STALE = 15                 # no update > 3 days
LARGE_STORY = 20           # large unfinished story
DEPENDENCY = 25            # unresolved dependency
SPRINT_ENDING = 20         # sprint ending <= 2 days
NOT_STARTED_LATE = 10      # not started after half the sprint
SCOPE_ADDED = 10           # added after sprint start
HIDDEN_BLOCKER = {"HIGH": 30, "MEDIUM": 20, "LOW": 10}

HIGH_THRESHOLD = 70
MEDIUM_THRESHOLD = 40
LARGE_STORY_SP = 8
STALE_DAYS = 3
BLOCKED_LONG_DAYS = 2
HIGH_PRIORITIES = {"highest", "high", "critical", "blocker"}


def classify(score: int) -> RiskLevel:
    if score >= HIGH_THRESHOLD:
        return "HIGH"
    if score >= MEDIUM_THRESHOLD:
        return "MEDIUM"
    return "LOW"


def score_issue(issue: Issue, metrics: SprintMetrics, now: datetime,
                hidden: HiddenBlocker | None = None) -> IssueRisk | None:
    """Return the risk for an unfinished issue, or None for done issues."""
    if issue.is_done:
        return None
    score, reasons = 0, []

    if issue.is_blocked:
        since = issue.blocked_since or issue.updated
        days = (now - since).total_seconds() / 86400
        if days > BLOCKED_LONG_DAYS:
            score += BLOCKED_LONG
            reasons.append(f"Blocked for {days:.0f} days")
        else:
            score += BLOCKED_SHORT
            reasons.append("Blocked")
    elif hidden and hidden.blocked:
        score += HIDDEN_BLOCKER.get(hidden.severity, 20)
        reasons.append(f"Hidden blocker: {hidden.reason or hidden.blocker_type}")

    if issue.priority.lower() in HIGH_PRIORITIES:
        score += HIGH_PRIORITY
        reasons.append(f"{issue.priority} priority unfinished")

    stale_days = (now - issue.updated).total_seconds() / 86400
    if stale_days > STALE_DAYS:
        score += STALE
        reasons.append(f"No update for {stale_days:.0f} days")

    if issue.story_points >= LARGE_STORY_SP:
        score += LARGE_STORY
        reasons.append(f"Large unfinished story ({issue.story_points:g} SP)")

    deps = issue.unresolved_dependencies
    if deps:
        score += DEPENDENCY
        reasons.append("Unresolved dependency: " + ", ".join(d.linked_key for d in deps))

    if metrics.days_remaining <= 2:
        score += SPRINT_ENDING
        reasons.append(f"Sprint ends in {metrics.days_remaining} day(s)")

    if issue.status_category == "todo" and metrics.time_elapsed_pct >= 50:
        score += NOT_STARTED_LATE
        reasons.append("Not started yet")

    if issue.added_after_sprint_start:
        score += SCOPE_ADDED
        reasons.append("Added after sprint start")

    score = min(score, 100)
    return IssueRisk(
        issue_key=issue.key, summary=issue.summary, assignee=issue.assignee, status=issue.status,
        story_points=issue.story_points, score=score, level=classify(score), reasons=reasons,
    )


def sprint_risk(metrics: SprintMetrics, issue_risks: list[IssueRisk],
                hidden_count: int) -> tuple[RiskLevel, list[str]]:
    """Version-1 sprint failure prediction (transparent rules)."""
    reasons: list[str] = []
    points = 0
    if metrics.time_elapsed_pct > 80 and metrics.completion_pct < 60:
        reasons = [f"{metrics.time_elapsed_pct:.0f}% of sprint time elapsed with only "
                   f"{metrics.completion_pct:.0f}% of story points completed (rule: >80% time, <60% done)"]
        if metrics.blocked_issues or hidden_count:
            reasons.append(f"{metrics.blocked_issues + hidden_count} blocked or potentially blocked issue(s)")
        if metrics.remaining_story_points:
            reasons.append(f"{metrics.remaining_story_points:g} SP remaining with "
                           f"{metrics.days_remaining} day(s) left")
        return "HIGH", reasons
    gap = metrics.time_elapsed_pct - metrics.completion_pct
    if gap >= 10:
        points += 2
        reasons.append(f"Completion is {gap:.0f} points behind time elapsed")
    blocked_total = metrics.blocked_issues + hidden_count
    if blocked_total:
        points += 1 + (blocked_total >= 3)
        reasons.append(f"{blocked_total} blocked or potentially blocked issue(s)")
    high = sum(1 for r in issue_risks if r.level == "HIGH")
    if high:
        points += 1 + (high >= 2)
        reasons.append(f"{high} high-risk issue(s)")
    if metrics.scope_added_story_points:
        points += 1
        reasons.append(f"{metrics.scope_added_story_points:g} SP added after sprint start")
    if metrics.days_remaining <= 2 and metrics.remaining_story_points > 0:
        points += 1
        reasons.append(f"{metrics.remaining_story_points:g} SP remaining with {metrics.days_remaining} day(s) left")
    level: RiskLevel = "HIGH" if points >= 5 else "MEDIUM" if points >= 2 else "LOW"
    return level, reasons or ["No significant sprint-level risk indicators"]