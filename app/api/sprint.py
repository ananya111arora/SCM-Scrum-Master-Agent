from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.models.report import AnalysisResponse, SprintAnalysis
from app.orchestrator import ScrumOrchestrator, get_orchestrator

router = APIRouter(prefix="/sprint", tags=["sprint"])


@router.get("/current")
def current_sprint(refresh: bool = False, orch: ScrumOrchestrator = Depends(get_orchestrator)):
    return orch.get_data(refresh).sprint


@router.get("/issues")
def sprint_issues(refresh: bool = False, orch: ScrumOrchestrator = Depends(get_orchestrator)):
    return orch.get_data(refresh).issues


@router.get("/metrics")
def sprint_metrics(refresh: bool = False, orch: ScrumOrchestrator = Depends(get_orchestrator)):
    return orch.analyze(refresh).metrics


@router.get("/capacity")
def sprint_capacity(refresh: bool = False, orch: ScrumOrchestrator = Depends(get_orchestrator)):
    return orch.analyze(refresh).capacity


@router.post("/analyze", response_model=SprintAnalysis)
def analyze_sprint(refresh: bool = Query(True, description="Re-fetch Jira data"),
                   orch: ScrumOrchestrator = Depends(get_orchestrator)):
    return orch.analyze(refresh)


@router.get("/analyze/summary", response_model=AnalysisResponse)
def analysis_summary(orch: ScrumOrchestrator = Depends(get_orchestrator)):
    a = orch.analyze()
    return AnalysisResponse(
        sprint=a.sprint, health=a.metrics.health, completion=a.metrics.completion_pct,
        time_elapsed=a.metrics.time_elapsed_pct, remaining_story_points=a.metrics.remaining_story_points,
        blockers=a.metrics.blocked_issues + len(a.risks.hidden_blockers),
        high_risk_issues=a.risks.counts["HIGH"], capacity_risk=a.capacity.imbalance_detected,
        recommendations=a.recommendations,
    )