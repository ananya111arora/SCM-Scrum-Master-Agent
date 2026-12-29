"""Jira data access (read-only).

Two implementations with the same interface:
  * JiraService      - real Jira Cloud REST API (email + API token)
  * MockJiraService  - local demo sprint from data/mock_sprint.json

Agents never call Jira directly; they go through the Jira Agent, which uses one of these.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional, Protocol

import requests

from app.config import Settings
from app.models.issue import Comment, Issue, IssueLink, StatusCategory
from app.models.sprint import Sprint

log = logging.getLogger(__name__)

_CATEGORY_MAP: dict[str, StatusCategory] = {
    "new": "todo",
    "indeterminate": "in_progress",
    "done": "done",
}


class JiraError(RuntimeError):
    pass


class JiraSource(Protocol):
    source_name: str

    def get_current_sprint(self) -> Sprint: ...
    def get_sprint_issues(self, sprint: Sprint) -> list[Issue]: ...


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    v = value.replace("Z", "+00:00")
    # Jira uses e.g. 2024-05-01T10:00:00.000+0000 -> make the offset ISO compatible
    if len(v) >= 5 and (v[-5] in "+-") and v[-3] != ":":
        v = v[:-2] + ":" + v[-2:]
    try:
        dt = datetime.fromisoformat(v)
    except ValueError:
        dt = datetime.fromisoformat(v[:10])
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def adf_to_text(node: Any) -> str:
    """Flatten Atlassian Document Format (Jira Cloud v3 rich text) to plain text."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(adf_to_text(n) for n in node)
    if isinstance(node, dict):
        if node.get("type") == "text":
            return node.get("text", "")
        if node.get("type") == "mention":
            return node.get("attrs", {}).get("text", "")
        inner = adf_to_text(node.get("content", []))
        if node.get("type") in {"paragraph", "heading", "listItem", "blockquote", "codeBlock"}:
            inner += "\n"
        return inner
    return ""


# ---------------------------------------------------------------------------
# Real Jira Cloud
# ---------------------------------------------------------------------------
class JiraService:
    source_name = "jira"

    def __init__(self, settings: Settings, timeout: int = 30):
        if not settings.jira_configured:
            raise JiraError("Jira is not configured. Set JIRA_URL, JIRA_EMAIL and JIRA_API_TOKEN in .env")
        self.s = settings
        self.timeout = timeout
        self.session = requests.Session()
        self.session.auth = (settings.jira_email, settings.jira_api_token)
        self.session.headers.update({"Accept": "application/json"})
        self._board_id: Optional[str] = settings.jira_board_id or None

    def _get(self, path: str, params: Optional[dict] = None) -> dict:
        url = f"{self.s.jira_url}{path}"
        resp = self.session.get(url, params=params, timeout=self.timeout)
        if resp.status_code == 429:
            raise JiraError("Jira rate limit hit (429). Try again shortly.")
        if not resp.ok:
            raise JiraError(f"Jira GET {path} failed: {resp.status_code} {resp.text[:300]}")
        return resp.json()

    def _board(self) -> str:
        if self._board_id:
            return self._board_id
        data = self._get("/rest/agile/1.0/board", {"projectKeyOrId": self.s.jira_project, "type": "scrum"})
        boards = data.get("values", [])
        if not boards:
            raise JiraError(f"No scrum board found for project {self.s.jira_project}")
        self._board_id = str(boards[0]["id"])
        return self._board_id

    def get_current_sprint(self) -> Sprint:
        data = self._get(f"/rest/agile/1.0/board/{self._board()}/sprint", {"state": "active"})
        sprints = data.get("values", [])
        if not sprints:
            raise JiraError("No active sprint on the board.")
        sp = sprints[0]
        start = _parse_dt(sp.get("startDate")) or datetime.now(timezone.utc)
        end = _parse_dt(sp.get("endDate")) or start + timedelta(days=14)
        return Sprint(id=sp["id"], name=sp["name"], goal=sp.get("goal") or "",
                      state=sp.get("state", "active"), start_date=start, end_date=end)

    def get_sprint_issues(self, sprint: Sprint) -> list[Issue]:
        fields = ",".join([
            "summary", "description", "status", "assignee", "reporter", "priority", "issuetype",
            "labels", "created", "updated", "duedate", "issuelinks", "comment",
            self.s.jira_story_points_field, self.s.jira_flagged_field,
        ])
        issues: list[Issue] = []
        start_at = 0
        while True:
            data = self._get(f"/rest/agile/1.0/sprint/{sprint.id}/issue", {
                "startAt": start_at, "maxResults": 100, "fields": fields, "expand": "changelog",
            })
            for raw in data.get("issues", []):
                if raw["fields"].get("issuetype", {}).get("subtask"):
                    continue
                issues.append(self._normalize(raw, sprint))
            start_at += data.get("maxResults", 100)
            if start_at >= data.get("total", 0):
                break
        return issues

    def _normalize(self, raw: dict, sprint: Sprint) -> Issue:
        f = raw["fields"]
        status = f.get("status") or {}
        category = _CATEGORY_MAP.get(status.get("statusCategory", {}).get("key", "new"), "todo")

        comments = [
            Comment(
                author=(c.get("author") or {}).get("displayName", "Unknown"),
                body=adf_to_text(c.get("body")).strip(),
                created=_parse_dt(c.get("created")) or datetime.now(timezone.utc),
            )
            for c in (f.get("comment") or {}).get("comments", [])
        ]

        links: list[IssueLink] = []
        for l in f.get("issuelinks", []) or []:
            ltype = l.get("type", {})
            if "inwardIssue" in l:
                other, phrase = l["inwardIssue"], ltype.get("inward", "")
            else:
                other, phrase = l.get("outwardIssue", {}), ltype.get("outward", "")
            other_cat = _CATEGORY_MAP.get(
                other.get("fields", {}).get("status", {}).get("statusCategory", {}).get("key", "new"), "todo")
            links.append(IssueLink(
                link_type=f"{ltype.get('name', '')} ({phrase})",
                linked_key=other.get("key", ""),
                linked_summary=other.get("fields", {}).get("summary", ""),
                linked_status_category=other_cat,
                blocks_this="blocked by" in phrase.lower() or "depends on" in phrase.lower(),
            ))

        blocked_since, added_after_start = self._from_changelog(raw.get("changelog", {}), sprint)
        sp_value = f.get(self.s.jira_story_points_field)

        return Issue(
            key=raw["key"],
            summary=f.get("summary", ""),
            description=adf_to_text(f.get("description")).strip(),
            status=status.get("name", "Unknown"),
            status_category=category,
            assignee=(f.get("assignee") or {}).get("displayName"),
            reporter=(f.get("reporter") or {}).get("displayName"),
            priority=(f.get("priority") or {}).get("name", "Medium"),
            story_points=float(sp_value) if isinstance(sp_value, (int, float)) else 0,
            issue_type=(f.get("issuetype") or {}).get("name", "Story"),
            labels=f.get("labels", []) or [],
            created=_parse_dt(f.get("created")) or datetime.now(timezone.utc),
            updated=_parse_dt(f.get("updated")) or datetime.now(timezone.utc),
            due_date=_parse_dt(f.get("duedate")),
            comments=comments,
            links=links,
            flagged=bool(f.get(self.s.jira_flagged_field)),
            blocked_since=blocked_since,
            added_after_sprint_start=added_after_start,
        )

    @staticmethod
    def _from_changelog(changelog: dict, sprint: Sprint) -> tuple[Optional[datetime], bool]:
        """Find when the issue became blocked/flagged and whether it joined the sprint late."""
        blocked_since: Optional[datetime] = None
        added_after_start = False
        for h in sorted(changelog.get("histories", []), key=lambda h: h.get("created", "")):
            when = _parse_dt(h.get("created"))
            for item in h.get("items", []):
                field = (item.get("field") or "").lower()
                to = (item.get("toString") or "")
                if field == "status":
                    blocked_since = when if to.lower() == "blocked" else None
                elif field == "flagged":
                    blocked_since = when if to else blocked_since
                elif field == "sprint" and sprint.name in to and when and when > sprint.start_date:
                    added_after_start = True
        return blocked_since, added_after_start


# ---------------------------------------------------------------------------
# Mock (demo) data
# ---------------------------------------------------------------------------
class MockJiraService:
    source_name = "mock"

    def __init__(self, path: Path):
        self.path = path

    def _load(self) -> tuple[Sprint, list[Issue]]:
        data = json.loads(self.path.read_text(encoding="utf-8"))
        now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)

        def ago(days: Optional[float]) -> Optional[datetime]:
            return None if days is None else now - timedelta(days=days)

        s = data["sprint"]
        sprint = Sprint(
            id=s["id"], name=s["name"], goal=s.get("goal", ""), state=s.get("state", "active"),
            start_date=now + timedelta(days=s["start_offset_days"]),
            end_date=now + timedelta(days=s["end_offset_days"]),
        )
        issues = []
        for r in data["issues"]:
            issues.append(Issue(
                key=r["key"], summary=r["summary"], description=r.get("description", ""),
                status=r["status"], status_category=r["status_category"],
                assignee=r.get("assignee"), reporter=r.get("reporter"),
                priority=r.get("priority", "Medium"), story_points=r.get("story_points", 0),
                issue_type=r.get("issue_type", "Story"), labels=r.get("labels", []),
                created=ago(r.get("created_days_ago", 10)), updated=ago(r.get("updated_days_ago", 0)),
                due_date=ago(r.get("due_days_ago")),
                comments=[Comment(author=c["author"], body=c["body"], created=ago(c.get("days_ago", 0)))
                          for c in r.get("comments", [])],
                links=[IssueLink(**l) for l in r.get("links", [])],
                flagged=r.get("flagged", False),
                blocked_since=ago(r.get("blocked_since_days_ago")),
                added_after_sprint_start=r.get("added_after_sprint_start", False),
            ))
        return sprint, issues

    def get_current_sprint(self) -> Sprint:
        return self._load()[0]

    def get_sprint_issues(self, sprint: Sprint) -> list[Issue]:
        return self._load()[1]


def build_jira_source(settings: Settings) -> JiraSource:
    if settings.use_mock:
        if settings.data_source == "jira":
            log.warning("DATA_SOURCE=jira but Jira credentials are missing - using mock data.")
        return MockJiraService(settings.mock_data_path)
    return JiraService(settings)