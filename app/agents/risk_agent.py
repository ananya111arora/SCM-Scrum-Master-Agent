"""Risk Agent: rule-based risk scoring + AI hidden blocker detection."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime

from app.analytics.risk_scoring import score_issue, sprint_risk
from app.models.issue import Issue
from app.models.sprint import HiddenBlocker, RiskAnalysis, SprintData, SprintMetrics
from app.services.llm_service import LLMService

log = logging.getLogger(__name__)

# Fallback patterns used when no LLM is configured.
_BLOCKER_PATTERNS = [
    (r"\bwaiting (for|on)\b", "External Dependency"),
    (r"\bblocked\b|\bblocker\b", "Dependency"),
    (r"\b(cannot|can't|can not|unable to) (continue|proceed|progress|test|deploy)\b", "Impediment"),
    (r"\b(no|without|need|needs|missing) (access|credentials|permission|permissions)\b", "Access"),
    (r"\buntil .*\b(provided|available|fixed|resolved|approved|approves|approval)\b", "External Dependency"),
    (r"\bwhitelist|allowlist\b", "External Dependency"),
]

HIDDEN_BLOCKER_SYSTEM = """You are an experienced Scrum Master reviewing Jira tickets.
Your job is to find HIDDEN BLOCKERS: tickets whose status looks normal (e.g. "In Progress")
but whose description or recent comments show work cannot progress (waiting on another team,
missing access/credentials, environment down, unanswered question, external vendor, etc.).
Do NOT flag normal progress updates, code reviews in progress, or completed work.
Return JSON: {"results": [{"issue_key": str, "blocked": bool,
 "blocker_type": "External Dependency|Access|Environment|Technical|Requirements|Other",
 "severity": "HIGH|MEDIUM|LOW", "reason": short reason, "evidence": exact quote}]}
Include one entry per ticket provided."""


class RiskAgent:
    def __init__(self, llm: LLMService):
        self.llm = llm

    # --- hidden blockers -------------------------------------------------
    @staticmethod
    def _candidates(issues: list[Issue]) -> list[Issue]:
        """Unfinished, not explicitly blocked issues that have text to read."""
        return [i for i in issues if not i.is_done and not i.is_blocked and (i.comments or i.description)]

    def detect_hidden_blockers(self, issues: list[Issue]) -> list[HiddenBlocker]:
        cands = self._candidates(issues)
        if not cands:
            return []
        result = self._detect_llm(cands) if self.llm.enabled else None
        return result if result is not None else self._detect_heuristic(cands)

    def _detect_llm(self, cands: list[Issue]) -> list[HiddenBlocker] | None:
        payload = [{
            "issue_key": i.key, "summary": i.summary, "status": i.status,
            "description": i.description[:1500],
            "recent_comments": [{"author": c.author, "date": c.created.date().isoformat(), "text": c.body[:800]}
                                for c in sorted(i.comments, key=lambda c: c.created)[-5:]],
        } for i in cands]
        data = self.llm.complete_json(HIDDEN_BLOCKER_SYSTEM, json.dumps({"tickets": payload}))
        if not data or not isinstance(data.get("results"), list):
            return None
        valid_keys = {i.key for i in cands}
        out = []
        for r in data["results"]:
            if r.get("issue_key") in valid_keys and r.get("blocked"):
                sev = str(r.get("severity", "MEDIUM")).upper()
                out.append(HiddenBlocker(
                    issue_key=r["issue_key"], blocked=True,
                    blocker_type=r.get("blocker_type", "Other"),
                    severity=sev if sev in {"HIGH", "MEDIUM", "LOW"} else "MEDIUM",
                    reason=r.get("reason", ""), evidence=r.get("evidence", ""), source="llm",
                ))
        return out

    @staticmethod
    def _detect_heuristic(cands: list[Issue]) -> list[HiddenBlocker]:
        out = []
        for i in cands:
            # Latest comment matters most: an older blocker may already be resolved.
            texts = [c.body for c in sorted(i.comments, key=lambda c: c.created, reverse=True)[:2]]
            if not i.comments:
                texts = [i.description]
            for text in texts:
                hit = next(((p, t) for p, t in _BLOCKER_PATTERNS if re.search(p, text, re.I)), None)
                if hit:
                    sentence = next((s for s in re.split(r"(?<=[.!?])\s+", text) if re.search(hit[0], s, re.I)), text)
                    out.append(HiddenBlocker(
                        issue_key=i.key, blocked=True, blocker_type=hit[1],
                        severity="HIGH" if i.priority.lower() in {"highest", "high"} else "MEDIUM",
                        reason=sentence.strip()[:160], evidence=text[:300], source="heuristic",
                    ))
                    break
        return out

    # --- full analysis ---------------------------------------------------
    def analyze(self, data: SprintData, metrics: SprintMetrics, now: datetime) -> RiskAnalysis:
        hidden = self.detect_hidden_blockers(data.issues)
        hidden_by_key = {h.issue_key: h for h in hidden}
        risks = [r for i in data.issues
                 if (r := score_issue(i, metrics, now, hidden_by_key.get(i.key))) is not None]
        risks.sort(key=lambda r: r.score, reverse=True)
        level, reasons = sprint_risk(metrics, risks, len(hidden))
        counts = {lvl: sum(1 for r in risks if r.level == lvl) for lvl in ("HIGH", "MEDIUM", "LOW")}
        return RiskAnalysis(issue_risks=risks, hidden_blockers=hidden, sprint_risk_level=level,
                            sprint_risk_reasons=reasons, counts=counts)