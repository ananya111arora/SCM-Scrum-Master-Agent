"""Conversational Scrum assistant (base-info.md section 18).

The LLM never touches Jira directly. It can only call the read-only tools below,
which return data already fetched and analyzed by the other agents.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from app.models.report import SprintAnalysis
from app.models.sprint import SprintData
from app.services.llm_service import LLMService

CHAT_SYSTEM = """You are the AI Scrum Master, a co-pilot for a Scrum Master.
Answer questions about the current sprint using ONLY data returned by your tools - call tools
before answering. Quote exact numbers, issue keys and names from tool results; never invent them.
If data is not available (e.g. previous sprints), say so plainly.
You cannot change Jira. If a change is needed, recommend it and say it requires Scrum Master approval.
Keep answers short: a one-line answer followed by a numbered list of reasons or actions when useful."""

TOOLS = [
    {"type": "function", "function": {
        "name": "get_sprint_overview",
        "description": "Sprint name, goal, dates, progress metrics, health and sprint-level risk.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "get_blockers",
        "description": "Explicitly blocked issues and AI-detected hidden blockers found in comments.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "get_issue_risks",
        "description": "Risk score, level and reasons for unfinished issues, highest risk first.",
        "parameters": {"type": "object", "properties": {
            "level": {"type": "string", "enum": ["HIGH", "MEDIUM", "LOW"], "description": "Optional filter"}}}}},
    {"type": "function", "function": {
        "name": "get_capacity",
        "description": "Per-person assigned/completed/remaining story points and workload imbalance.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "get_issue",
        "description": "Full details of one issue including description, comments and links.",
        "parameters": {"type": "object", "properties": {"issue_key": {"type": "string"}},
                       "required": ["issue_key"]}}},
    {"type": "function", "function": {
        "name": "get_stale_issues",
        "description": "Unfinished issues with no update for more than N days.",
        "parameters": {"type": "object", "properties": {"days": {"type": "integer", "default": 3}}}}},
    {"type": "function", "function": {
        "name": "get_standup_summary",
        "description": "Generate today's stand-up summary per team member.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "get_recommendations",
        "description": "Current recommendations and proposed actions awaiting Scrum Master approval.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "get_previous_sprints",
        "description": "Historical sprint data for comparisons and velocity.",
        "parameters": {"type": "object", "properties": {}}}},
]


class ChatAgent:
    def __init__(self, llm: LLMService):
        self.llm = llm

    def _tool_executor(self, data: SprintData, a: SprintAnalysis, now: datetime,
                       standup: Callable[[], str]) -> Callable[[str, dict], Any]:
        issues = {i.key: i for i in data.issues}

        def execute(name: str, args: dict) -> Any:
            if name == "get_sprint_overview":
                return {"sprint": data.sprint.model_dump(), "metrics": a.metrics.model_dump(),
                        "sprint_risk_level": a.risks.sprint_risk_level,
                        "sprint_risk_reasons": a.risks.sprint_risk_reasons, "summary": a.summary}
            if name == "get_blockers":
                explicit = [{"issue_key": i.key, "summary": i.summary, "assignee": i.assignee, "status": i.status,
                             "dependencies": [d.model_dump() for d in i.unresolved_dependencies],
                             "blocked_since": i.blocked_since}
                            for i in data.issues if i.is_blocked]
                return {"explicit_blockers": explicit,
                        "hidden_blockers": [h.model_dump() for h in a.risks.hidden_blockers]}
            if name == "get_issue_risks":
                lvl = args.get("level")
                return [r.model_dump() for r in a.risks.issue_risks if not lvl or r.level == lvl]
            if name == "get_capacity":
                return a.capacity.model_dump()
            if name == "get_issue":
                key = str(args.get("issue_key", "")).upper()
                return issues[key].model_dump() if key in issues else {"error": f"{key} is not in this sprint"}
            if name == "get_stale_issues":
                days = int(args.get("days") or 3)
                return [{"issue_key": i.key, "summary": i.summary, "assignee": i.assignee, "status": i.status,
                         "days_since_update": round((now - i.updated).total_seconds() / 86400, 1)}
                        for i in data.issues if not i.is_done and (now - i.updated).days > days]
            if name == "get_standup_summary":
                return {"standup": standup()}
            if name == "get_recommendations":
                return {"recommendations": a.recommendations,
                        "proposed_actions": [p.model_dump() for p in a.proposed_actions]}
            if name == "get_previous_sprints":
                return {"available": False,
                        "message": "Historical sprint data is not stored yet in this POC (planned: database)."}
            return {"error": f"Unknown tool {name}"}

        return execute

    def answer(self, question: str, history: list[dict], data: SprintData, analysis: SprintAnalysis,
               now: datetime, standup: Callable[[], str]) -> str:
        execute = self._tool_executor(data, analysis, now, standup)
        if self.llm.enabled:
            msgs = [{"role": "system", "content": CHAT_SYSTEM}]
            msgs += [{"role": h["role"], "content": h["content"]} for h in history[-8:]
                     if h.get("role") in {"user", "assistant"}]
            msgs.append({"role": "user", "content": question})
            reply = self.llm.run_tools(msgs, TOOLS, execute)
            if reply:
                return reply
        return self._fallback(question, analysis, execute)

    @staticmethod
    def _fallback(q: str, a: SprintAnalysis, execute: Callable[[str, dict], Any]) -> str:
        """Keyword routing when no LLM key is configured."""
        ql = q.lower()
        note = "\n\n_(LLM not configured - rule-based answer. Add GROQ_API_KEY for AI answers.)_"
        if "stand" in ql:
            return execute("get_standup_summary", {})["standup"] + note
        if "block" in ql:
            b = execute("get_blockers", {})
            lines = [f"- {x['issue_key']} ({x['assignee']}): {x['summary']} - status {x['status']}"
                     for x in b["explicit_blockers"]]
            lines += [f"- {h['issue_key']}: hidden blocker - {h['reason']}" for h in b["hidden_blockers"]]
            return "Blockers:\n" + ("\n".join(lines) or "None found.") + note
        if any(w in ql for w in ("workload", "capacity", "remaining work", "who has")):
            c = a.capacity
            lines = [f"- {m.member}: {m.remaining_sp:g} SP remaining ({m.remaining_issues} issues)" for m in c.members]
            return "Remaining workload:\n" + "\n".join(lines) + ("\n" + "\n".join(c.notes) if c.notes else "") + note
        if any(w in ql for w in ("stale", "not been updated", "no update", "recently")):
            s = execute("get_stale_issues", {"days": 3})
            return "Issues without updates for >3 days:\n" + (
                "\n".join(f"- {x['issue_key']} ({x['assignee']}): {x['days_since_update']} days" for x in s)
                or "None.") + note
        if any(w in ql for w in ("first", "review", "contributes", "most")):
            top = a.risks.issue_risks[:3]
            return "Review in this order:\n" + "\n".join(
                f"{n}. {r.issue_key} - {r.level} ({r.score}): {'; '.join(r.reasons)}" for n, r in enumerate(top, 1)) + note
        if any(w in ql for w in ("previous", "compare", "velocity", "history")):
            return execute("get_previous_sprints", {})["message"] + note
        reasons = "\n".join(f"{n}. {r}" for n, r in enumerate(a.risks.sprint_risk_reasons, 1))
        return (f"{a.sprint} health: {a.metrics.health.replace('_', ' ')}. {a.metrics.health_reason}\n"
                f"Sprint risk: {a.risks.sprint_risk_level}\n{reasons}" + note)