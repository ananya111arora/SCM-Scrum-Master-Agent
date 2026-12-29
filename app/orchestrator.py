"""Scrum Master Orchestrator: coordinates the full agent workflow (base-info.md section 10).

    jira_data         = jira_agent()
    sprint_analysis   = sprint_agent(jira_data)
    risk_analysis     = risk_agent(jira_data, sprint_analysis)
    capacity_analysis = capacity_agent(jira_data)
    report            = reporting_agent(sprint_analysis, risk_analysis, capacity_analysis)

Jira data and analysis are cached so agents and UI calls don't hit Jira repeatedly (section 14).
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from functools import lru_cache
from typing import Optional

from app.agents.capacity_agent import CapacityAgent
from app.agents.chat_agent import ChatAgent
from app.agents.jira_agent import JiraAgent
from app.agents.reporting_agent import ReportingAgent
from app.agents.risk_agent import RiskAgent
from app.agents.sprint_agent import SprintAgent
from app.config import Settings, get_settings
from app.models.report import ProposedAction, SprintAnalysis
from app.models.sprint import SprintData
from app.services.jira_service import build_jira_source
from app.services.llm_service import LLMService

log = logging.getLogger(__name__)


class ScrumOrchestrator:
    def __init__(self, settings: Settings, llm: Optional[LLMService] = None, jira_source=None):
        self.settings = settings
        self.llm = llm or LLMService(settings)
        self.jira_agent = JiraAgent(jira_source or build_jira_source(settings))
        self.sprint_agent = SprintAgent()
        self.risk_agent = RiskAgent(self.llm)
        self.capacity_agent = CapacityAgent()
        self.reporting_agent = ReportingAgent(self.llm)
        self.chat_agent = ChatAgent(self.llm)

        self._lock = threading.Lock()
        self._data: Optional[SprintData] = None
        self._analysis: Optional[SprintAnalysis] = None
        self._cached_at = 0.0
        self._standup: Optional[str] = None
        # Human-in-the-loop decisions survive re-analysis (keyed by deterministic action id).
        self._decisions: dict[str, ProposedAction] = {}

    @property
    def data_source(self) -> str:
        return self.jira_agent.source.source_name

    # --- core workflow -----------------------------------------------------
    def get_data(self, refresh: bool = False) -> SprintData:
        self._ensure(refresh)
        return self._data  # type: ignore[return-value]

    def analyze(self, refresh: bool = False) -> SprintAnalysis:
        self._ensure(refresh)
        return self._analysis  # type: ignore[return-value]

    def _ensure(self, refresh: bool) -> None:
        with self._lock:
            fresh = self._analysis and (time.time() - self._cached_at) < self.settings.cache_ttl_seconds
            if fresh and not refresh:
                return
            now = datetime.now(timezone.utc)
            data = self.jira_agent.fetch_sprint_data()
            metrics = self.sprint_agent.analyze(data, now)
            risks = self.risk_agent.analyze(data, metrics, now)
            capacity = self.capacity_agent.analyze(data)
            analysis = self.reporting_agent.build(data, metrics, risks, capacity, now)
            analysis.proposed_actions = [self._decisions.get(a.id, a) for a in analysis.proposed_actions]
            self._data, self._analysis, self._cached_at, self._standup = data, analysis, time.time(), None
            log.info("Sprint analyzed: %s (%s, llm=%s)", data.sprint.name, data.source, self.llm.enabled)

    # --- reports & chat ----------------------------------------------------
    def daily_report_text(self, refresh: bool = False) -> str:
        return self.reporting_agent.render_text(self.analyze(refresh))

    def standup(self, refresh: bool = False) -> str:
        analysis = self.analyze(refresh)
        if self._standup is None:
            self._standup = self.reporting_agent.standup(self._data, analysis, datetime.now(timezone.utc))
        return self._standup

    def chat(self, question: str, history: list[dict] | None = None) -> str:
        analysis = self.analyze()
        return self.chat_agent.answer(question, history or [], self._data, analysis,
                                      datetime.now(timezone.utc), self.standup)

    # --- human-in-the-loop -------------------------------------------------
    def list_actions(self) -> list[ProposedAction]:
        return self.analyze().proposed_actions

    def decide_action(self, action_id: str, approve: bool) -> ProposedAction:
        analysis = self.analyze()
        action = next((a for a in analysis.proposed_actions if a.id == action_id), None)
        if action is None:
            raise KeyError(action_id)
        action.status = "APPROVED" if approve else "REJECTED"
        action.decided_at = datetime.now(timezone.utc)
        self._decisions[action_id] = action
        # POC: Jira write-back is intentionally not executed yet. When enabled, an APPROVED
        # action would be applied here through a dedicated, audited Jira write method.
        log.info("Action %s %s by Scrum Master", action_id, action.status)
        return action


@lru_cache
def get_orchestrator() -> ScrumOrchestrator:
    return ScrumOrchestrator(get_settings())