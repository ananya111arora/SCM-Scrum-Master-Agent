"""Sprint Agent: overall sprint progress (deterministic)."""
from __future__ import annotations

from datetime import datetime

from app.analytics.sprint_metrics import compute_metrics
from app.models.sprint import SprintData, SprintMetrics


class SprintAgent:
    def analyze(self, data: SprintData, now: datetime) -> SprintMetrics:
        return compute_metrics(data.sprint, data.issues, now)