from app.agents.reporting_agent import ReportingAgent
from app.agents.risk_agent import RiskAgent
from app.services.llm_service import LLMService


class FakeLLM(LLMService):
    """Stub LLM returning a canned JSON response."""

    def __init__(self, response):
        self._response = response
        self.model = "fake"

    @property
    def enabled(self):
        return True

    def complete_json(self, system, user, max_tokens=2000):
        return self._response


def test_demo_scenario_end_to_end(orchestrator):
    a = orchestrator.analyze()
    m = a.metrics
    assert a.data_source == "mock"
    assert m.total_issues == 12 and m.completed_issues == 5
    assert m.blocked_issues == 2 and m.not_started_issues == 2
    assert m.health in {"AT_RISK", "OFF_TRACK"}

    # Hidden blocker found in an "In Progress" ticket's comment (heuristic fallback, no LLM key)
    hidden = {h.issue_key: h for h in a.risks.hidden_blockers}
    assert "SCRUM-110" in hidden and hidden["SCRUM-110"].source == "heuristic"
    assert "SCRUM-121" not in hidden  # "code review in progress" is not a blocker

    top = a.risks.issue_risks[0]
    assert top.issue_key == "SCRUM-102" and top.level == "HIGH"

    assert a.capacity.overloaded_members == ["Alex Kim"]
    assert a.capacity.unassigned_remaining_sp == 8

    ids = {p.id for p in a.proposed_actions}
    assert "ESCALATE_BLOCKER:SCRUM-102" in ids
    assert "SPLIT_STORY:SCRUM-130" in ids
    assert any(i.startswith("REASSIGN_ISSUE:") for i in ids)


def test_llm_hidden_blocker_output_is_validated(orchestrator):
    data = orchestrator.get_data()
    llm = FakeLLM({"results": [
        {"issue_key": "SCRUM-110", "blocked": True, "blocker_type": "External Dependency",
         "severity": "HIGH", "reason": "Waiting for API credentials", "evidence": "Waiting for API credentials"},
        {"issue_key": "SCRUM-121", "blocked": False},
        {"issue_key": "FAKE-999", "blocked": True, "severity": "HIGH"},   # hallucinated key -> dropped
        {"issue_key": "SCRUM-124", "blocked": True, "severity": "weird"},  # bad severity -> MEDIUM
    ]})
    result = RiskAgent(llm).detect_hidden_blockers(data.issues)
    keys = {h.issue_key: h for h in result}
    assert set(keys) == {"SCRUM-110", "SCRUM-124"}
    assert keys["SCRUM-110"].source == "llm" and keys["SCRUM-124"].severity == "MEDIUM"



def test_llm_failure_falls_back_to_heuristic(orchestrator):
    data = orchestrator.get_data()
    result = RiskAgent(FakeLLM(None)).detect_hidden_blockers(data.issues)
    assert [h.issue_key for h in result] == ["SCRUM-110"]


def test_daily_report_and_standup(orchestrator):
    text = orchestrator.daily_report_text()
    assert "DAILY SPRINT INTELLIGENCE REPORT" in text and "SCRUM-102" in text
    standup = orchestrator.standup()
    assert "Alex Kim" in standup and "SCRUM-110" in standup


def test_chat_fallback_without_llm(orchestrator):
    assert "SCRUM-102" in orchestrator.chat("Show all blockers")
    assert "Alex Kim" in orchestrator.chat("Who has the highest remaining workload?")
    assert "not stored" in orchestrator.chat("Compare this sprint with the previous sprint")


def test_human_approval_persists_across_reanalysis(orchestrator):
    orchestrator.decide_action("SPLIT_STORY:SCRUM-130", approve=True)
    a = orchestrator.analyze(refresh=True)
    act = next(p for p in a.proposed_actions if p.id == "SPLIT_STORY:SCRUM-130")
    assert act.status == "APPROVED"


def test_rule_recommendations_reference_real_issues(orchestrator):
    a = orchestrator.analyze()
    recs = ReportingAgent.rule_recommendations(a.metrics, a.risks, a.capacity)
    assert any("SCRUM-102" in r for r in recs)
    assert any("Alex Kim" in r for r in recs)