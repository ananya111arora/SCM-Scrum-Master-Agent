from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.orchestrator import ScrumOrchestrator, get_orchestrator

router = APIRouter(tags=["report"])


@router.get("/reports/daily", response_class=PlainTextResponse)
def daily_report(orch: ScrumOrchestrator = Depends(get_orchestrator)):
    return orch.daily_report_text()


@router.post("/reports/generate", response_class=PlainTextResponse)
def generate_report(orch: ScrumOrchestrator = Depends(get_orchestrator)):
    return orch.daily_report_text(refresh=True)


@router.get("/reports/standup", response_class=PlainTextResponse)
def standup(orch: ScrumOrchestrator = Depends(get_orchestrator)):
    return orch.standup()


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[dict] = Field(default_factory=list)


class ChatResponse(BaseModel):
    answer: str


@router.post("/scrum/chat", response_model=ChatResponse)
def scrum_chat(req: ChatRequest, orch: ScrumOrchestrator = Depends(get_orchestrator)):
    return ChatResponse(answer=orch.chat(req.question, req.history))