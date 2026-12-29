"""Jira Agent: talks to Jira (or mock) and returns clean, structured sprint data."""
from __future__ import annotations

from datetime import datetime, timezone

from app.models.sprint import SprintData
from app.services.jira_service import JiraSource


class JiraAgent:
    def __init__(self, source: JiraSource):
        self.source = source

    def fetch_sprint_data(self) -> SprintData:
        sprint = self.source.get_current_sprint()
        issues = self.source.get_sprint_issues(sprint)
        return SprintData(sprint=sprint, issues=issues,
                          fetched_at=datetime.now(timezone.utc), source=self.source.source_name)