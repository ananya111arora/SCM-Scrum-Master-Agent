"""Deterministic sprint progress calculations (no LLM)."""
from __future__ import annotations

import math
from datetime import datetime

from app.models.issue import Issue
from app.models.sprint import Sprint, SprintMetrics

# Health thresholds: gap = time elapsed % - work completed %
AT_RISK_GAP = 10
OFF_TRACK_GAP = 30


def _pct(part: float, whole: float) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


def compute_metrics(sprint: Sprint, issues: list[Issue], now: datetime) -> SprintMetrics:
    total_sp = sum(i.story_points for i in issues)
    done = [i for i in issues if i.is_done]
    remaining = [i for i in issues if not i.is_done]
    completed_sp = sum(i.story_points for i in done)
    remaining_sp = total_sp - completed_sp
    blocked = [i for i in remaining if i.is_blocked]

    duration = (sprint.end_date - sprint.start_date).total_seconds()
    elapsed = min(max((now - sprint.start_date).total_seconds(), 0), duration)
    time_pct = _pct(elapsed, duration)
    days_total = max(math.ceil(duration / 86400), 1)
    days_remaining = max(math.ceil((sprint.end_date - now).total_seconds() / 86400), 0)

    completion_pct = _pct(completed_sp, total_sp)
    gap = time_pct - completion_pct
    if gap >= OFF_TRACK_GAP or (days_remaining == 0 and remaining_sp > 0):
        health = "OFF_TRACK"
        reason = (f"{time_pct:.0f}% of sprint time elapsed but only {completion_pct:.0f}% of story points "
                  f"completed ({gap:.0f} percentage points behind).")
    elif gap >= AT_RISK_GAP:
        health = "AT_RISK"
        reason = (f"{time_pct:.0f}% of sprint time elapsed while only {completion_pct:.0f}% of planned "
                  f"story points are completed ({gap:.0f} percentage points behind).")
    else:
        health = "ON_TRACK"
        reason = f"Work completed ({completion_pct:.0f}%) is keeping pace with time elapsed ({time_pct:.0f}%)."

    return SprintMetrics(
        sprint_name=sprint.name,
        total_story_points=total_sp,
        completed_story_points=completed_sp,
        remaining_story_points=remaining_sp,
        total_issues=len(issues),
        completed_issues=len(done),
        remaining_issues=len(remaining),
        in_progress_issues=sum(1 for i in remaining if i.status_category == "in_progress" and not i.is_blocked),
        not_started_issues=sum(1 for i in remaining if i.status_category == "todo"),
        blocked_issues=len(blocked),
        blocked_story_points=sum(i.story_points for i in blocked),
        scope_added_story_points=sum(i.story_points for i in issues if i.added_after_sprint_start),
        completion_pct=completion_pct,
        time_elapsed_pct=time_pct,
        days_total=days_total,
        days_remaining=days_remaining,
        required_daily_sp=round(remaining_sp / days_remaining, 1) if days_remaining else None,
        health=health,
        health_reason=reason,
    )