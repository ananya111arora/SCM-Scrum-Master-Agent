"""Capacity Agent: workload distribution across the team (deterministic)."""
from __future__ import annotations

from app.analytics.capacity import compute_capacity
from app.models.sprint import CapacityAnalysis, SprintData


class CapacityAgent:
    def analyze(self, data: SprintData) -> CapacityAnalysis:
        return compute_capacity(data.issues)