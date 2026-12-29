"""Reporting Agent: combines agent outputs into a concise Scrum report.

Facts and numbers come from the deterministic agents; the LLM only explains them.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

from app.models.report import ProposedAction, SprintAnalysis
from app.models.sprint import CapacityAnalysis, RiskAnalysis, SprintData, SprintMetrics
from app.services.llm_service import LLMService

REPORT_SYSTEM = """You are an AI Scrum Master co-pilot. You receive pre-calculated sprint facts as JSON.
Never invent numbers, tickets or people: use only the facts given. Be concise and practical.
Return JSON: {"summary": "3-5 sentence executive summary of sprint health and the main reasons",
 "recommendations": ["5 short, actionable, prioritized recommendations referencing issue keys/people"]}"""

STANDUP_SYSTEM = """You are an AI Scrum Master preparing today's stand-up summary from Jira activity.
Use only the data provided. For each team member give: Yesterday / Today (likely focus) / Blockers.
Then a short 'Team-level notes' section. Use plain text with simple headings and bullets. Keep it short."""


class ReportingAgent:
    def __init__(self, llm: LLMService):
        self.llm = llm

    # --- deterministic recommendations ------------------------------------
    @staticmethod
    def rule_recommendations(metrics: SprintMetrics, risks: RiskAnalysis,
                             capacity: CapacityAnalysis) -> list[str]:
        recs: list[str] = []
        for r in [r for r in risks.issue_risks if r.level == "HIGH"][:2]:
            recs.append(f"Review {r.issue_key} immediately ({'; '.join(r.reasons[:2])}).")
        for h in risks.hidden_blockers[:2]:
            recs.append(f"Follow up on hidden blocker in {h.issue_key}: {h.reason}")
        for m in capacity.overloaded_members:
            recs.append(f"Review {m}'s remaining workload and consider redistributing work.")
        if capacity.unassigned_remaining_sp:
            recs.append(f"Assign owners for {capacity.unassigned_remaining_sp:g} SP of unassigned work or descope it.")
        large = [r for r in risks.issue_risks if any("Large unfinished" in x for x in r.reasons)]
        if large:
            recs.append("Consider splitting large unfinished stories: " + ", ".join(r.issue_key for r in large[:3]) + ".")
        if metrics.health != "ON_TRACK":
            recs.append("Avoid adding new scope to the sprint until progress recovers.")
        return recs[:7] or ["Sprint is on track - keep monitoring blockers daily."]

    @staticmethod
    def proposed_actions(data: SprintData, risks: RiskAnalysis, capacity: CapacityAnalysis) -> list[ProposedAction]:
        """Jira-changing suggestions. These are NEVER executed without Scrum Master approval."""
        actions: list[ProposedAction] = []
        issues = {i.key: i for i in data.issues}
        for r in risks.issue_risks:
            if r.level == "HIGH" and issues[r.issue_key].is_blocked:
                actions.append(ProposedAction(
                    id=f"ESCALATE_BLOCKER:{r.issue_key}", action_type="ESCALATE_BLOCKER", issue_key=r.issue_key,
                    description=f"Escalate blocker on {r.issue_key} ({r.summary}) and add a comment requesting an ETA.",
                ))
        if capacity.overloaded_members and capacity.underloaded_members:
            load = {m.member: m.remaining_sp for m in capacity.members}
            target = capacity.underloaded_members[-1]  # least loaded
            hidden_keys = {h.issue_key for h in risks.hidden_blockers}
            for member in capacity.overloaded_members:
                ideal = (load[member] - load[target]) / 2
                movable = [i for i in data.issues if i.assignee == member and not i.is_done
                           and not i.is_blocked and i.key not in hidden_keys]
                # Prefer not-started work, then the size that best evens out the load.
                movable.sort(key=lambda i: (i.status_category != "todo", abs(i.story_points - ideal)))
                if movable:
                    i = movable[0]
                    actions.append(ProposedAction(
                        id=f"REASSIGN_ISSUE:{i.key}", action_type="REASSIGN_ISSUE", issue_key=i.key,
                        description=f"Reassign {i.key} ({i.story_points:g} SP) from {member} to {target}.",
                        payload={"from": member, "to": target},
                    ))
        for r in risks.issue_risks:
            i = issues[r.issue_key]
            if i.story_points >= 8 and i.status_category == "todo":
                actions.append(ProposedAction(
                    id=f"SPLIT_STORY:{i.key}", action_type="SPLIT_STORY", issue_key=i.key,
                    description=f"Split {i.key} ({i.story_points:g} SP, not started) into smaller stories "
                                f"and move the remainder to the next sprint.",
                ))
        return actions

    # --- report ------------------------------------------------------------
    @staticmethod
    def _facts(data: SprintData, metrics: SprintMetrics, risks: RiskAnalysis, capacity: CapacityAnalysis) -> dict:
        return {
            "sprint": data.sprint.name, "goal": data.sprint.goal,
            "metrics": metrics.model_dump(),
            "sprint_risk": {"level": risks.sprint_risk_level, "reasons": risks.sprint_risk_reasons},
            "top_issue_risks": [r.model_dump() for r in risks.issue_risks[:6]],
            "hidden_blockers": [h.model_dump() for h in risks.hidden_blockers],
            "capacity": capacity.model_dump(),
        }

    def build(self, data: SprintData, metrics: SprintMetrics, risks: RiskAnalysis,
              capacity: CapacityAnalysis, now: datetime) -> SprintAnalysis:
        recs = self.rule_recommendations(metrics, risks, capacity)
        summary = self._rule_summary(metrics, risks, capacity)
        if self.llm.enabled:
            facts = self._facts(data, metrics, risks, capacity)
            facts["rule_based_recommendations"] = recs
            ai = self.llm.complete_json(REPORT_SYSTEM, json.dumps(facts, default=str))
            if ai:
                summary = ai.get("summary") or summary
                if isinstance(ai.get("recommendations"), list) and ai["recommendations"]:
                    recs = [str(r) for r in ai["recommendations"]][:7]
        return SprintAnalysis(
            sprint=data.sprint.name, generated_at=now, data_source=data.source, llm_enabled=self.llm.enabled,
            metrics=metrics, risks=risks, capacity=capacity, summary=summary, recommendations=recs,
            proposed_actions=self.proposed_actions(data, risks, capacity),
        )

    @staticmethod
    def _rule_summary(m: SprintMetrics, r: RiskAnalysis, c: CapacityAnalysis) -> str:
        parts = [f"{m.sprint_name} is {m.health.replace('_', ' ')}: {m.health_reason}",
                 f"{m.remaining_story_points:g} SP remain with {m.days_remaining} day(s) left."]
        blockers = m.blocked_issues + len(r.hidden_blockers)
        if blockers:
            parts.append(f"{blockers} blocked or potentially blocked issue(s) detected "
                         f"({len(r.hidden_blockers)} found in comments).")
        if c.imbalance_detected:
            parts.append("Workload imbalance: " + " ".join(c.notes[:1]))
        return " ".join(parts)

    # --- text daily report (section 9) -------------------------------------
    @staticmethod
    def render_text(a: SprintAnalysis) -> str:
        m, r, c = a.metrics, a.risks, a.capacity
        line = "-" * 50
        out = [line, "DAILY SPRINT INTELLIGENCE REPORT", line, "",
               f"Sprint: {a.sprint}", f"Overall Health: {m.health.replace('_', ' ')}", "",
               "PROGRESS",
               f"Completed:       {m.completion_pct:.0f}%", f"Time Elapsed:    {m.time_elapsed_pct:.0f}%",
               f"Total SP:        {m.total_story_points:g}", f"Completed SP:    {m.completed_story_points:g}",
               f"Remaining SP:    {m.remaining_story_points:g}", f"Days Remaining:  {m.days_remaining}", "",
               "BLOCKERS",
               f"{m.blocked_issues + len(r.hidden_blockers)} potential blockers detected.", ""]
        blocked_keys = [x for x in r.issue_risks if any(s.startswith(("Blocked", "Hidden")) for s in x.reasons)]
        for x in blocked_keys:
            out += [x.issue_key, f"Risk: {x.level}", f"Reason: {'; '.join(x.reasons[:3])}", ""]
        out += ["SPRINT RISKS", f"High:      {r.counts['HIGH']}", f"Medium:    {r.counts['MEDIUM']}",
                f"Low:       {r.counts['LOW']}", "", "CAPACITY"]
        out += [f"{mm.member + ':':<16}{mm.remaining_sp:>4g} SP remaining" for mm in c.members]
        if c.unassigned_remaining_sp:
            out.append(f"{'Unassigned:':<16}{c.unassigned_remaining_sp:>4g} SP remaining")
        out += ["", "SUMMARY", a.summary, "", "AI RECOMMENDATIONS" if a.llm_enabled else "RECOMMENDATIONS"]
        out += [f"{n}. {rec}" for n, rec in enumerate(a.recommendations, 1)]
        return "\n".join(out)

    # --- stand-up (section 18) ---------------------------------------------
    def standup(self, data: SprintData, analysis: SprintAnalysis, now: datetime) -> str:
        since = now - timedelta(days=1, hours=12)
        hidden = {h.issue_key: h for h in analysis.risks.hidden_blockers}
        people: dict[str, list[dict]] = {}
        for i in data.issues:
            who = i.assignee or "Unassigned"
            recent = [c.body for c in i.comments if c.created >= since]
            blocker = ("blocked: " + "; ".join(d.linked_key for d in i.unresolved_dependencies)
                       if i.unresolved_dependencies else "blocked" if i.is_blocked
                       else f"possible blocker: {hidden[i.key].reason}" if i.key in hidden else None)
            if i.updated >= since or blocker or (not i.is_done and i.status_category == "in_progress"):
                people.setdefault(who, []).append({
                    "key": i.key, "summary": i.summary, "status": i.status, "sp": i.story_points,
                    "updated_recently": i.updated >= since, "recent_comments": recent, "blocker": blocker,
                })
        if self.llm.enabled:
            text = self.llm.complete_text(STANDUP_SYSTEM, json.dumps(
                {"sprint": data.sprint.name, "days_remaining": analysis.metrics.days_remaining,
                 "health": analysis.metrics.health, "activity_by_person": people}, default=str))
            if text:
                return text
        lines = [f"STAND-UP SUMMARY - {data.sprint.name} ({analysis.metrics.days_remaining} day(s) left, "
                 f"{analysis.metrics.health.replace('_', ' ')})", ""]
        for who, items in people.items():
            lines.append(who)
            done = [x for x in items if x["status"].lower() == "done" and x["updated_recently"]]
            active = [x for x in items if x["status"].lower() != "done"]
            blockers = [x for x in items if x["blocker"]]
            lines.append("  Yesterday: " + (", ".join(f"completed {x['key']}" for x in done)
                                            or ", ".join(f"worked on {x['key']}" for x in active if x["updated_recently"])
                                            or "no recorded Jira activity"))
            lines.append("  Today:     " + (", ".join(f"{x['key']} ({x['status']})" for x in active) or "-"))
            lines.append("  Blockers:  " + ("; ".join(f"{x['key']} {x['blocker']}" for x in blockers) or "none"))
            lines.append("")
        return "\n".join(lines)