from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.orchestrator import ScrumOrchestrator, get_orchestrator

router = APIRouter(tags=["risk"])


@router.get("/sprint/risks")
def sprint_risks(refresh: bool = False, orch: ScrumOrchestrator = Depends(get_orchestrator)):
    return orch.analyze(refresh).risks


@router.get("/actions")
def list_actions(orch: ScrumOrchestrator = Depends(get_orchestrator)):
    """Proposed Jira-changing actions awaiting Scrum Master approval."""
    return orch.list_actions()


@router.post("/actions/{action_id}/approve")
def approve_action(action_id: str, orch: ScrumOrchestrator = Depends(get_orchestrator)):
    try:
        return orch.decide_action(action_id, approve=True)
    except KeyError:
        raise HTTPException(404, f"Action {action_id} not found")


@router.post("/actions/{action_id}/reject")
def reject_action(action_id: str, orch: ScrumOrchestrator = Depends(get_orchestrator)):
    try:
        return orch.decide_action(action_id, approve=False)
    except KeyError:
        raise HTTPException(404, f"Action {action_id} not found")