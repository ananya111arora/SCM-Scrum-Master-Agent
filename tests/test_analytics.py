from datetime import datetime, timedelta, timezone

from app.analytics.capacity import compute_capacity
from app.analytics.risk_scoring import classify, score_issue
from app.analytics.sprint_metrics import compute_metrics
from app.models.issue import Issue, IssueLink
from app.models.sprint import Sprint

NOW = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)


def sprint(start_days=-8, end_days=2):
    return Sprint(id=1, name="Sprint T", start_date=NOW + timedelta(days=start_days),
                  end_date=NOW + timedelta(days=end_days))


def issue(key, sp, cat="in_progress", status=None, assignee="A", updated_days=0, **kw):
    status = status or {"done": "Done", "todo": "To Do", "in_progress": "In Progress"}[cat]
    return Issue(key=key, summary=key, status=status, status_category=cat, assignee=assignee,
                 story_points=sp, created=NOW - timedelta(days=10),
                 updated=NOW - timedelta(days=updated_days), **kw)


def test_metrics_match_doc_example():
    # 60 SP total, 38 done, 80% time elapsed -> 63% complete, AT_RISK
    issues = [issue("D1", 38, "done"), issue("R1", 22)]
    m = compute_metrics(sprint(), issues, NOW)
    assert m.total_story_points == 60
    assert m.completed_story_points == 38
    assert m.remaining_story_points == 22
    assert m.completion_pct == 63.3
    assert m.time_elapsed_pct == 80.0
    assert m.days_remaining == 2
    assert m.health == "AT_RISK"


def test_metrics_on_track_and_off_track():
    assert compute_metrics(sprint(-5, 5), [issue("D", 6, "done"), issue("R", 4)], NOW).health == "ON_TRACK"
    assert compute_metrics(sprint(-9, 1), [issue("D", 2, "done"), issue("R", 8)], NOW).health == "OFF_TRACK"


def test_empty_sprint_does_not_crash():
    m = compute_metrics(sprint(), [], NOW)
    assert m.completion_pct == 0 and m.total_story_points == 0


def test_risk_score_rules_and_classification():
    m = compute_metrics(sprint(), [issue("X", 1)], NOW)
    blocked = issue("B", 8, status="Blocked", priority="High", updated_days=4,
                    blocked_since=NOW - timedelta(days=4),
                    links=[IssueLink(link_type="Blocks", linked_key="EXT-1", blocks_this=True)])
    r = score_issue(blocked, m, NOW)
    # blocked>2d 30 + high 20 + stale 15 + large 20 + dependency 25 + ending 20 = 130 -> capped 100
    assert r.score == 100 and r.level == "HIGH"
    assert score_issue(issue("D", 3, "done"), m, NOW) is None
    assert classify(70) == "HIGH" and classify(40) == "MEDIUM" and classify(39) == "LOW"


def test_resolved_dependency_is_not_a_blocker():
    i = issue("L", 3, links=[IssueLink(link_type="Blocks", linked_key="EXT-2", blocks_this=True,
                                       linked_status_category="done")])
    assert not i.is_blocked


def test_capacity_imbalance():
    issues = [issue("a1", 6, "done", assignee="A"), issue("a2", 14, assignee="A"),
              issue("b1", 10, "done", assignee="B"), issue("b2", 3, assignee="B"),
              issue("c1", 8, "done", assignee="C"), issue("c2", 2, assignee="C"),
              issue("u1", 5, "todo", assignee=None)]
    c = compute_capacity(issues)
    assert [m.member for m in c.members] == ["A", "B", "C"]
    assert c.members[0].remaining_sp == 14
    assert c.imbalance_detected and c.overloaded_members == ["A"]
    assert c.unassigned_remaining_sp == 5


def test_balanced_team_has_no_imbalance():
    c = compute_capacity([issue("a", 5, assignee="A"), issue("b", 4, assignee="B")])
    assert not c.imbalance_detected