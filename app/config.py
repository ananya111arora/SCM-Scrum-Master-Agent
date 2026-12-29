"""Central configuration loaded from environment / .env."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


@dataclass(frozen=True)
class Settings:
    data_source: str
    jira_url: str
    jira_email: str
    jira_api_token: str
    jira_project: str
    jira_board_id: str
    jira_story_points_field: str
    jira_flagged_field: str
    groq_api_key: str
    groq_model: str
    cache_ttl_seconds: int
    mock_data_path: Path

    @property
    def jira_configured(self) -> bool:
        return bool(self.jira_url and self.jira_email and self.jira_api_token)

    @property
    def llm_configured(self) -> bool:
        return bool(self.groq_api_key)

    @property
    def use_mock(self) -> bool:
        # Fall back to mock data if Jira was requested but credentials are missing.
        return self.data_source != "jira" or not self.jira_configured


@lru_cache
def get_settings() -> Settings:
    return Settings(
        data_source=_env("DATA_SOURCE", "mock").lower(),
        jira_url=_env("JIRA_URL").rstrip("/"),
        jira_email=_env("JIRA_EMAIL"),
        jira_api_token=_env("JIRA_API_TOKEN"),
        jira_project=_env("JIRA_PROJECT", "SCRUM"),
        jira_board_id=_env("JIRA_BOARD_ID"),
        jira_story_points_field=_env("JIRA_STORY_POINTS_FIELD", "customfield_10016"),
        jira_flagged_field=_env("JIRA_FLAGGED_FIELD", "customfield_10021"),
        groq_api_key=_env("GROQ_API_KEY"),
        groq_model=_env("GROQ_MODEL", "llama-3.3-70b-versatile"),
        cache_ttl_seconds=int(_env("CACHE_TTL_SECONDS", "300")),
        mock_data_path=ROOT_DIR / "data" / "mock_sprint.json",
    )