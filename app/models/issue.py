"""Normalized Jira issue model shared by all agents."""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

StatusCategory = Literal["todo", "in_progress", "done"]


class Comment(BaseModel):
    author: str
    body: str
    created: datetime


class IssueLink(BaseModel):
    """A link to another issue. `blocks_this` = the linked issue blocks this one."""
    link_type: str
    linked_key: str
    linked_summary: str = ""
    linked_status_category: StatusCategory = "todo"
    blocks_this: bool = False


class Issue(BaseModel):
    key: str
    summary: str
    description: str = ""
    status: str
    status_category: StatusCategory
    assignee: Optional[str] = None
    reporter: Optional[str] = None
    priority: str = "Medium"
    story_points: float = 0
    issue_type: str = "Story"
    labels: list[str] = Field(default_factory=list)
    created: datetime
    updated: datetime
    due_date: Optional[datetime] = None
    comments: list[Comment] = Field(default_factory=list)
    links: list[IssueLink] = Field(default_factory=list)
    flagged: bool = False
    blocked_since: Optional[datetime] = None
    added_after_sprint_start: bool = False

    @property
    def is_done(self) -> bool:
        return self.status_category == "done"

    @property
    def is_blocked(self) -> bool:
        """Explicitly blocked: Blocked status, Jira flag, or unresolved 'is blocked by' link."""
        if self.is_done:
            return False
        return (
            self.status.lower() == "blocked"
            or self.flagged
            or bool(self.unresolved_dependencies)
        )

    @property
    def unresolved_dependencies(self) -> list[IssueLink]:
        return [l for l in self.links if l.blocks_this and l.linked_status_category != "done"]