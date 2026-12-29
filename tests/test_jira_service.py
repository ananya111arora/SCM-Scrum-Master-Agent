from app.models.sprint import Sprint
from app.services.jira_service import JiraService, _parse_dt, adf_to_text
from tests.conftest import make_settings


def test_parse_jira_datetime_formats():
    assert _parse_dt("2024-05-01T10:00:00.000+0000").utcoffset().total_seconds() == 0
    assert _parse_dt("2024-05-01T10:00:00.000Z").hour == 10
    assert _parse_dt("2024-05-01").day == 1
    assert _parse_dt(None) is None


def test_adf_to_text():
    adf = {"type": "doc", "content": [
        {"type": "paragraph", "content": [{"type": "text", "text": "Waiting for "},
                                          {"type": "mention", "attrs": {"text": "@platform"}}]},
        {"type": "paragraph", "content": [{"type": "text", "text": "Line two"}]}]}
    assert adf_to_text(adf) == "Waiting for @platform\nLine two\n"


def test_normalize_jira_issue():
    svc = JiraService(make_settings(data_source="jira", jira_url="https://x.atlassian.net",
                                    jira_email="e@x.com", jira_api_token="t"))
    sprint = Sprint(id=1, name="Sprint 1", start_date=_parse_dt("2024-05-01"), end_date=_parse_dt("2024-05-14"))
    raw = {"key": "SCRUM-1", "fields": {
        "summary": "Login", "status": {"name": "In Progress", "statusCategory": {"key": "indeterminate"}},
        "assignee": {"displayName": "Dev A"}, "priority": {"name": "High"}, "issuetype": {"name": "Story"},
        "created": "2024-04-30T09:00:00.000+0000", "updated": "2024-05-03T09:00:00.000+0000",
        "customfield_10016": 5, "customfield_10021": [{"value": "Impediment"}],
        "comment": {"comments": [{"author": {"displayName": "Dev A"}, "created": "2024-05-03T09:00:00.000+0000",
                                  "body": {"type": "doc", "content": [{"type": "paragraph", "content": [
                                      {"type": "text", "text": "Waiting on DB access"}]}]}}]},
        "issuelinks": [{"type": {"name": "Blocks", "inward": "is blocked by", "outward": "blocks"},
                        "inwardIssue": {"key": "OPS-9", "fields": {"summary": "DB access",
                                        "status": {"statusCategory": {"key": "new"}}}}}],
    }, "changelog": {"histories": [{"created": "2024-05-02T09:00:00.000+0000",
                                    "items": [{"field": "Flagged", "toString": "Impediment"}]}]}}
    i = svc._normalize(raw, sprint)
    assert i.status_category == "in_progress" and i.story_points == 5 and i.flagged
    assert i.comments[0].body == "Waiting on DB access"
    assert i.unresolved_dependencies[0].linked_key == "OPS-9"
    assert i.is_blocked and i.blocked_since.day == 2