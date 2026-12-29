"""FastAPI entry point.  Run:  uvicorn app.main:app --reload"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import report, risk, sprint
from app.config import get_settings
from app.orchestrator import get_orchestrator
from app.services.jira_service import JiraError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="AI Scrum Master", version="0.1.0",
              description="Agentic AI Scrum Master - Jira sprint intelligence (POC)")
app.include_router(sprint.router)
app.include_router(risk.router)
app.include_router(report.router)


@app.exception_handler(JiraError)
async def jira_error_handler(_: Request, exc: JiraError):
    return JSONResponse(status_code=502, content={"detail": str(exc)})


@app.get("/health", tags=["system"])
def health():
    s = get_settings()
    orch = get_orchestrator()
    return {
        "status": "ok",
        "data_source": orch.data_source,
        "jira_configured": s.jira_configured,
        "llm_enabled": orch.llm.enabled,
        "llm_model": s.groq_model if orch.llm.enabled else None,
    }