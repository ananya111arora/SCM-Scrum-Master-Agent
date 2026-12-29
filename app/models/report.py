"""Report / analysis output models."""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.models.sprint import CapacityAnalysis, RiskAnalysis, SprintMetrics


class ProposedAction(BaseModel):
    """A Jira-changing action that requires Scrum Master approval (human-in-the-loop)."""
    id: str
    action_type: Literal["REASSIGN_ISSUE", "SPLIT_STORY", "ESCALATE_BLOCKER", "REVIEW_ISSUE"]
    issue_key: Optional[str] = None
    description: str
    payload: dict = Field(default_factory=dict)
    status: Literal["PENDING", "APPROVED", "REJECTED"] = "PENDING"
    decided_at: Optional[datetime] = None


class SprintAnalysis(BaseModel):
    sprint: str
    generated_at: datetime
    data_source: str
    llm_enabled: bool
    metrics: SprintMetrics
    risks: RiskAnalysis
    capacity: CapacityAnalysis
    summary: str
    recommendations: list[str]
    proposed_actions: list[ProposedAction]


class AnalysisResponse(BaseModel):
    """Compact response shape from base-info.md section 22."""
    sprint: str
    health: str
    completion: float
    time_elapsed: float
    remaining_story_points: float
    blockers: int
    high_risk_issues: int
    capacity_risk: bool
    recommendations: list[str]