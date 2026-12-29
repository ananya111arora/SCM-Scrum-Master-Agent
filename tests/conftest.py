import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.orchestrator import ScrumOrchestrator  # noqa: E402
from app.services.jira_service import MockJiraService  # noqa: E402
from app.services.llm_service import LLMService  # noqa: E402


def make_settings(**overrides) -> Settings:
    base = dict(
        data_source="mock", jira_url="", jira_email="", jira_api_token="", jira_project="SCRUM",
        jira_board_id="", jira_story_points_field="customfield_10016", jira_flagged_field="customfield_10021",
        groq_api_key="", groq_model="test-model", cache_ttl_seconds=300,
        mock_data_path=ROOT / "data" / "mock_sprint.json",
    )
    base.update(overrides)
    return Settings(**base)


@pytest.fixture
def settings():
    return make_settings()


@pytest.fixture
def orchestrator(settings):
    """Orchestrator on mock data with LLM disabled (deterministic)."""
    return ScrumOrchestrator(settings, llm=LLMService(settings),
                             jira_source=MockJiraService(settings.mock_data_path))