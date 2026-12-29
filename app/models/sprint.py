"""Sprint-level models."""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.models.issue import Issue

Health = Literal["ON_TRACK", "AT_RISK", "OFF_TRACK"]
RiskLevel = Literal["HIGH", "MEDIUM", "LOW"]


class Sprint(BaseModel):
    id: int | str
    name: str
    goal: str = ""
    state: str = "active"
    start_date: datetime
    end_date: datetime


class SprintData(BaseModel):
    """Clean sprint snapshot produced by the Jira Agent."""
    sprint: Sprint
    issues: list[Issue]
    fetched_at: datetime
    source: Literal["mock", "jira"]


class SprintMetrics(BaseModel):
    sprint_name: str
    total_story_points: float
    completed_story_points: float
    remaining_story_points: float
    total_issues: int
    completed_issues: int
    remaining_issues: int
    in_progress_issues: int
    not_started_issues: int
    blocked_issues: int
    blocked_story_points: float
    scope_added_story_points: float
    completion_pct: float
    time_elapsed_pct: float
    days_total: int
    days_remaining: int
    required_daily_sp: Optional[float] = None
    health: Health
    health_reason: str


class HiddenBlocker(BaseModel):
    issue_key: str
    blocked: bool
    blocker_type: str = "Unknown"
    severity: RiskLevel = "MEDIUM"
    reason: str = ""
    evidence: str = ""
    source: Literal["llm", "heuristic"] = "heuristic"


class IssueRisk(BaseModel):
    issue_key: str
    summary: str
    assignee: Optional[str]
    status: str
    story_points: float
    score: int
    level: RiskLevel
    reasons: list[str] = Field(default_factory=list)


class RiskAnalysis(BaseModel):
    issue_risks: list[IssueRisk]
    hidden_blockers: list[HiddenBlocker]
    sprint_risk_level: RiskLevel
    sprint_risk_reasons: list[str]
    counts: dict[str, int]


class MemberCapacity(BaseModel):
    member: str
    assigned_sp: float
    completed_sp: float
    remaining_sp: float
    assigned_issues: int
    remaining_issues: int
    blocked_issues: int
    share_of_remaining_pct: float


class CapacityAnalysis(BaseModel):
    members: list[MemberCapacity]
    imbalance_detected: bool
    overloaded_members: list[str]
    underloaded_members: list[str]
    unassigned_remaining_sp: float
    notes: list[str]