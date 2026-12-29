# AI Scrum Master Agent (POC)

An agentic AI Scrum Master that reads the active Jira sprint, calculates progress, detects risks and
hidden blockers, analyzes team capacity, and generates reports, stand-up summaries and recommendations.
Full requirements are in [base-info.md](base-info.md).

**Documentation:**
- [Architecture](docs/ARCHITECTURE.md)
- [Agents](docs/AGENTS.md)
- [Technical guide](docs/TECHNICAL_GUIDE.md)
- [Code walkthrough (for beginners)](docs/CODE_WALKTHROUGH.md)
- [Gaps and roadmap](docs/GAPS_AND_ROADMAP.md)
- [Getting Groq and Jira keys](docs/SETUP_KEYS.md)
- [Live data checklist](docs/LIVE_DATA_CHECKLIST.md) (and `python scripts/preflight.py`)
- [Production plan](docs/PRODUCTION_PLAN.md)
- [Moving to another machine](docs/NEW_MACHINE_SETUP.md)

**Design principle:** Python does the exact math (story points, percentages, risk scores).
The LLM (Groq) only interprets: it reads comments to find hidden blockers, explains risk, writes
summaries and answers chat questions. The LLM never talks to Jira directly. It can only call
read-only tools. Any change to Jira needs Scrum Master approval.

## Architecture

```
Jira Cloud / mock JSON
        │  jira_service.py (read-only, cached)
        ▼
   Jira Agent ──► Scrum Orchestrator
                     ├─► Sprint Agent    (metrics, health)        – deterministic
                     ├─► Risk Agent      (rule scores + hidden blockers via LLM)
                     ├─► Capacity Agent  (workload per person)    – deterministic
                     └─► Reporting Agent (summary, recommendations, stand-up, proposed actions)
                                  │
              FastAPI (app/main.py) ◄── Streamlit dashboard (ui/dashboard.py)
                                  │
                           Chat Agent (Groq tool-calling over read-only tools)
```

```
app/
  agents/      jira, sprint, risk, capacity, reporting, chat agents
  analytics/   sprint_metrics.py, risk_scoring.py, capacity.py   (pure functions)
  services/    jira_service.py (real + mock), llm_service.py (Groq)
  models/      pydantic models (issue, sprint, report)
  api/         FastAPI routers
  orchestrator.py, config.py, main.py
ui/dashboard.py      Streamlit UI
data/mock_sprint.json demo sprint (dates are relative to today)
tests/               pytest suite
```

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # already present; fill in later
```

Run it in two terminals:

```powershell
uvicorn app.main:app --reload            # API  -> http://localhost:8000/docs
streamlit run ui/dashboard.py            # UI   -> http://localhost:8501
```

Run the tests with `pytest -q`.

## Configuration (.env)

| Variable | Purpose |
|---|---|
| `DATA_SOURCE` | `mock` (default) or `jira`. If set to `jira` but the credentials are missing, it falls back to mock. |
| `JIRA_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` | Jira Cloud site and API token ([create a token](https://id.atlassian.com/manage-profile/security/api-tokens)) |
| `JIRA_PROJECT` | Project key. The first scrum board is used unless `JIRA_BOARD_ID` is set. |
| `JIRA_STORY_POINTS_FIELD` | Usually `customfield_10016` |
| `JIRA_FLAGGED_FIELD` | Usually `customfield_10021` (the "Flagged" impediment field) |
| `GROQ_API_KEY`, `GROQ_MODEL` | Groq key and model (default `llama-3.3-70b-versatile`). Leave the key empty for rule-based fallbacks. |
| `CACHE_TTL_SECONDS` | How long Jira data and the analysis are cached (default 300) |

**Without a Groq key**, everything still works. Hidden blockers are found with keyword patterns, and
the summaries, stand-up and chat use templates. Adding a key switches them all to AI.

## Switching to real Jira

1. Create a Scrum project (key `SCRUM`) with an active sprint and about 10–15 issues
   (section 28 of base-info.md describes the demo setup).
2. Fill in `JIRA_*` in `.env` and set `DATA_SOURCE=jira`.
3. Restart the API. `GET /health` should show `"data_source": "jira"`.

## API

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Data source and LLM status |
| GET | `/sprint/current` · `/sprint/issues` · `/sprint/metrics` · `/sprint/risks` · `/sprint/capacity` | Agent outputs |
| POST | `/sprint/analyze` | Full analysis (re-fetches Jira) |
| GET | `/sprint/analyze/summary` | Compact analysis (the section 22 response shape) |
| GET | `/reports/daily` · POST `/reports/generate` | Text daily report |
| GET | `/reports/standup` | Today's stand-up summary |
| POST | `/scrum/chat` | `{"question": "...", "history": []}` |
| GET | `/actions` · POST `/actions/{id}/approve` · `/actions/{id}/reject` | Human-in-the-loop queue |

## Risk scoring rules

Points per unfinished issue:

| Rule | Points |
|---|---|
| Blocked more than 2 days | +30 |
| Blocked 2 days or less | +20 |
| Hidden blocker (HIGH / MEDIUM / LOW) | +30 / +20 / +10 |
| High priority | +20 |
| No update for more than 3 days | +15 |
| Large story (8 SP or more) | +20 |
| Unresolved dependency | +25 |
| Sprint ends in 2 days or less | +20 |
| Not started after half the sprint | +10 |
| Added after the sprint started | +10 |

Scores are capped at 100. **70 or more is HIGH, 40 or more is MEDIUM, anything lower is LOW.**

Sprint health is based on the gap between time elapsed % and work completed %:

- a gap of 10 or more is AT_RISK
- a gap of 30 or more is OFF_TRACK

All thresholds are constants at the top of the `app/analytics/*.py` files.

## Not in the POC yet (later phases)
- Writing approved actions back to Jira (approval decisions are recorded but not applied)
- Webhooks, scheduler, Microsoft Teams alerts
- PostgreSQL history and velocity, sprint-to-sprint comparison
- OAuth / multi-user auth