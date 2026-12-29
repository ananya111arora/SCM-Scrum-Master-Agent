[12/7, 2:14 PM] Hmm: AI Scrum Master Agent
Theme
BUILD

1. Project Overview
The AI Scrum Master Agent is an Agentic AI solution designed to reduce repetitive Scrum Master work by collecting and analyzing sprint information from Jira.

Instead of manually checking tickets, blockers, sprint progress, team workload, risks, and reports, the system uses specialized agents to convert Jira data into actionable sprint intelligence.

Core Agents
Jira Agent
Sprint Agent
Risk Agent
Capacity Agent
Reporting Agent
2. Problem Statement
Scrum Masters spend significant time on repetitive activities such as:

Checking Jira tickets
Collecting developer updates
Finding blocked stories
Reviewing ticket comments
Tracking sprint progress
Calculating remaining work
Identifying dependencies
Monitoring workload distribution
Preparing stand-up summaries
Preparing sprint reports
Following up on stale tickets
The AI Scrum Master Agent automates data gathering and analysis so the Scrum Master can focus on removing impediments, facilitating collaboration, and improving delivery.

3. High-Level Solution
text
Copy
                            JIRA CLOUD
                                |
                     REST API / Webhooks
                                |
                                v
                       +----------------+
                       |  Jira Service  |
                       +-------+--------+
                               |
                               v
                    +----------------------+
                    | Scrum Master         |
                    | Orchestrator         |
                    +----------+-----------+
                               |
             +-----------------+------------------+
             |                 |                  |
             v                 v                  v
        Sprint Agent       Risk Agent       Capacity Agent
             |                 |                  |
             +-----------------+------------------+
                               |
                               v
                         LLM / GenAI
                               |
                               v
                       Reporting Agent
                               |
                +--------------+--------------+
                |              |              |
                v              v              v
             Dashboard       Teams          Chat
                |
                v
         Human Approval
                |
                v
         Jira Updates
Important Design Principle
The LLM should not receive unrestricted direct access to Jira.

text
Copy
LLM
 |
 | Controlled Tool Calling
 |
 +---- get_sprint()
 +---- get_issues()
 +---- get_comments()
 +---- get_capacity()
 +---- get_risks()
 |
 v
Jira Service
 |
 v
Jira REST API
[12/7, 2:15 PM] Hmm: 4. Jira Agent
Purpose
The Jira Agent is responsible for communicating with Jira and converting Jira responses into clean structured data for the other agents.

Information Retrieved
Project
Active sprint
Issue key
Summary
Description
Status
Assignee
Reporter
Priority
Story points
Issue type
Labels
Created date
Updated date
Due date
Comments
Dependencies
Linked issues
Blocked status
Example Output
json
Copy
{
  "key": "SCRUM-101",
  "summary": "Create payment API",
  "status": "In Progress",
  "assignee": "Developer A",
  "story_points": 8,
  "priority": "High"
}
Possible Jira Tools
text
Copy
get_current_sprint()
get_sprint_issues()
get_issue(issue_key)
get_issue_comments(issue_key)
get_blocked_issues()
get_team_workload()
5. Sprint Agent
Purpose
The Sprint Agent analyzes overall sprint progress.

Responsibilities
Total sprint story points
Completed story points
Remaining story points
Completed tickets
Remaining tickets
Completion percentage
Sprint time elapsed
Days remaining
Scope changes
Historical velocity
Sprint health
Example
text
Copy
Sprint 24

Total Story Points:       60
Completed Story Points:   38
Remaining Story Points:   22

Time Elapsed:             80%
Work Completed:           63%
Days Remaining:           2
Possible interpretation:

text
Copy
SPRINT STATUS: BEHIND SCHEDULE

80% of the sprint time has elapsed while only 63% of planned
story points have been completed.
Important
Use deterministic Python/backend logic for calculations such as percentages and totals. Use the LLM to explain the calculated results.

6. Risk Agent
Purpose
The Risk Agent identifies conditions that could prevent successful sprint completion.

Risk Indicators
Blocked stories
Long blocker duration
High-priority unfinished stories
Large unfinished stories
Tickets with no recent updates
Unresolved dependencies
Low days remaining
Scope added during the sprint
Stories not started
Excess remaining story points
Workload bottlenecks
Example Rule-Based Risk Score
text
Copy
Blocked > 2 days               +30
High priority unfinished       +20
No update > 3 days             +15
Large unfinished story         +20
Dependency unresolved          +25
Sprint ending <= 2 days        +20
Example classification:

text
Copy
Risk Score >= 70   -> HIGH
Risk Score >= 40   -> MEDIUM
Otherwise          -> LOW
Example Output
json
Copy
{
  "issue": "SCRUM-102",
  "risk": "HIGH",
  "reasons": [
    "Large unfinished story",
    "No recent update",
    "Unresolved dependency",
    "Sprint deadline approaching"
  ]
}
[12/7, 2:15 PM] Hmm: 7. AI-Based Hidden Blocker Detection
This is a strong GenAI use case.

A Jira ticket could still have:

text
Copy
Status: In Progress
But a developer may comment:

text
Copy
Waiting for API credentials from the platform team.
Testing cannot continue until access is provided.
A simple status check may miss the blocker.

The LLM can classify it as:

json
Copy
{
  "blocked": true,
  "blocker_type": "External Dependency",
  "severity": "HIGH",
  "reason": "Waiting for API credentials"
}
This allows the solution to detect potential hidden blockers from descriptions and comments.

8. Capacity Agent
Purpose
The Capacity Agent analyzes workload distribution across team members.

Example
text
Copy
Developer A
Assigned:   20 SP
Completed:   6 SP
Remaining:  14 SP

Developer B
Assigned:   13 SP
Completed:  10 SP
Remaining:   3 SP

Developer C
Assigned:   10 SP
Completed:   8 SP
Remaining:   2 SP
Potential result:

text
Copy
Potential workload imbalance detected.

Developer A has significantly more remaining sprint work than
Developers B and C.
Recommended Factors for Redistribution
text
Copy
Capacity
   +
Skills
   +
Ticket Context
   +
Dependencies
   +
Current Ownership
The system should recommend possible actions rather than automatically moving work between developers.

9. Reporting Agent
Purpose
The Reporting Agent combines outputs from all analysis agents and generates a concise Scrum report.

Example Daily Report
text
Copy
--------------------------------------------------
DAILY SPRINT INTELLIGENCE REPORT
--------------------------------------------------

Sprint: Sprint 24
Overall Health: AT RISK

PROGRESS
Completed:       63%
Time Elapsed:    80%
Total SP:        60
Completed SP:    38
Remaining SP:    22

BLOCKERS
3 potential blockers detected.

SCRUM-102
Risk: HIGH
Reason: Authentication dependency remains unresolved.

SPRINT RISKS
High:      2
Medium:    3
Low:       5

CAPACITY
Developer A:    14 SP remaining
Developer B:     3 SP remaining
Developer C:     2 SP remaining

AI RECOMMENDATIONS
1. Review SCRUM-102 immediately.
2. Resolve its external dependency.
3. Review Developer A's remaining workload.
4. Consider splitting large unfinished stories.
5. Avoid unnecessary additional sprint scope.
[12/7, 2:16 PM] Hmm: 10. Scrum Master Orchestrator
The Orchestrator coordinates the complete workflow.

text
Copy
                         USER
                           |
                           v
                 SCRUM MASTER AGENT
                           |
                           v
                    ORCHESTRATOR
                           |
           +---------------+---------------+
           |               |               |
           v               v               v
      Jira Agent       Sprint Agent     Risk Agent
                                           |
                                           v
                                     Capacity Agent
                                           |
                                           v
                                      LLM / GenAI
                                           |
                                           v
                                    Reporting Agent
                                           |
                                           v
                                        RESPONSE
Conceptually:

text
Copy
jira_data = jira_agent()

sprint_analysis = sprint_agent(jira_data)

risk_analysis = risk_agent(jira_data, sprint_analysis)

capacity_analysis = capacity_agent(jira_data)

report = reporting_agent(
    sprint_analysis,
    risk_analysis,
    capacity_analysis
)
11. Jira Integration
The agent should connect to Jira through the Jira REST API.

text
Copy
Jira Cloud
    |
    | REST API
    v
jira_service.py
    |
    v
Jira Agent
    |
    v
Scrum Master Orchestrator
Typical POC Configuration
text
Copy
JIRA_URL=https://yourcompany.atlassian.net
JIRA_EMAIL=user@company.com
JIRA_API_TOKEN=************
JIRA_PROJECT=SCRUM
Never commit Jira tokens or other secrets to Git.

Use .env for local development and a proper secret manager for deployed environments.

12. Jira Authentication
POC
A Jira API token can be used for suitable personal/script-style development scenarios.

text
Copy
Python Application
      |
Email + API Token
      |
      v
Jira REST API
Production
For a more enterprise-ready multi-user integration, use an approved OAuth-based authentication design.

text
Copy
User
 |
 v
OAuth Authorization
 |
 v
Access Token
 |
 v
AI Scrum Master
 |
 v
Jira
Recommended development path:

text
Copy
POC -> API Token

Production -> OAuth / Enterprise-approved authentication
[12/7, 2:17 PM] Hmm: 13. Jira Cost Considerations
A small POC can potentially use Jira's Free plan, subject to Atlassian's current plan conditions.

Think of total solution cost as:

text
Copy
Jira subscription
      +
LLM usage
      +
Application hosting
      +
Database / infrastructure
The Jira REST API should not be designed as if it were a simple per-token LLM pricing model.

Potential Cost Areas
text
Copy
Jira                  -> Depends on Jira plan
Python                -> Open source
FastAPI               -> Open source
Streamlit             -> Open source locally
PostgreSQL            -> Open source locally
Ollama                -> Local software; compute still has a cost
Hosted LLM            -> Usage cost can apply
AWS / Azure hosting   -> Infrastructure cost can apply
14. Jira API Rate Limits and Caching
Avoid unnecessarily calling Jira repeatedly for the same sprint data.

Bad design:

text
Copy
Agent -> Jira
Agent -> Jira
Agent -> Jira
Agent -> Jira
Agent -> Jira
Better design:

text
Copy
                    JIRA
                      |
                      v
              Jira Connector
                      |
                      v
             Backend / Cache / DB
                      |
          +-----------+-----------+
          |           |           |
          v           v           v
       Sprint        Risk      Capacity
       Agent         Agent      Agent
Benefits:

Fewer Jira API calls
Lower latency
Better scalability
Faster AI responses
Historical analysis becomes possible
15. Jira Webhooks
Webhooks can make the system event-driven.

text
Copy
Developer updates Jira issue
             |
             v
           Jira
             |
             | Webhook
             v
          FastAPI
             |
             v
       Update Database
             |
             v
         Risk Agent
             |
             v
     Recalculate Risk
             |
             v
        Alert / Report
Instead of constantly asking Jira whether anything changed, Jira can notify the application about relevant changes.

16. Python Analytics vs GenAI
Use the right technology for each task.

Use Python / Backend for
Completion percentage
Story point totals
Remaining story points
Sprint time elapsed
Days remaining
Ticket age
Blocked duration
Workload distribution
Velocity calculations
Historical comparisons
Rule-based risk scoring
Use LLM / GenAI for
Understanding comments
Understanding descriptions
Hidden blocker detection
Risk explanation
Recommendation generation
Stand-up summaries
Natural-language Q&A
Executive summaries
text
Copy
                        JIRA
                          |
                          v
                       PYTHON
                          |
              +-----------+-----------+
              |                       |
              v                       v
          CALCULATIONS               LLM
              |                       |
              v                       v
       EXACT METRICS           INTERPRETATION
              |                       |
              +-----------+-----------+
                          |
                          v
                   RECOMMENDATIONS
[12/7, 2:18 PM] Hmm: 17. Sprint Failure Risk Prediction
Version 1: Rules
Example:

text
Copy
IF time elapsed > 80%
AND completion < 60%
THEN sprint risk = HIGH
Useful inputs:

completion ratio
time elapsed ratio
remaining story points
blocked story points
average velocity
added scope
not-started stories
dependency count
team capacity
Version 2: Historical Analytics
text
Copy
Previous Sprints
       |
       v
Average Velocity
       |
       + Current Sprint Progress
       |
       v
Expected Completion
Version 3: Machine Learning
text
Copy
Historical Sprint Data
          |
          v
Feature Engineering
          |
          v
Machine Learning Model
          |
          v
Sprint Completion Risk
Possible future models:

Logistic Regression
Random Forest
XGBoost
For a hackathon, begin with transparent rule-based forecasting.

18. Conversational Scrum Assistant
Users should be able to ask questions such as:

text
Copy
Why is Sprint 24 at risk?

Which ticket should we review first?

Show all blockers.

Who has the highest remaining workload?

Which stories have not been updated recently?

Generate today's stand-up summary.

Why did sprint health change?

Which issue contributes most to sprint risk?

Compare this sprint with the previous sprint.
Example
User

text
Copy
Why is Sprint 24 at risk?
AI Scrum Master

text
Copy
Sprint 24 is at risk primarily because:

1. 22 story points remain.
2. Only 2 sprint days remain.
3. Three issues are potentially blocked.
4. Two large stories remain unfinished.
5. A significant amount of remaining work is assigned to one team member.
19. Technology Stack
POC
text
Copy
Frontend          -> Streamlit
Backend           -> Python + FastAPI
Integration       -> Jira REST API
Analytics         -> Python / Pandas
LLM               -> Ollama/Mistral or hosted LLM
Agent Workflow    -> Plain Python initially
Database          -> PostgreSQL optional for MVP
Production Extension
text
Copy
Frontend          -> React
Backend           -> FastAPI
Orchestration     -> LangGraph if justified
Database          -> PostgreSQL
Caching           -> Redis
Notifications     -> Microsoft Teams / Email
Authentication    -> OAuth / enterprise-approved flow
Events            -> Jira Webhooks
LLM               -> Azure OpenAI or approved enterprise LLM
[12/7, 2:21 PM] Hmm: 20. Database Design
Useful tables:

text
Copy
sprints
issues
developers
issue_history
risk_assessments
capacity_snapshots
sprint_reports
Sprint Data
text
Copy
sprint_id
sprint_name
start_date
end_date
planned_story_points
completed_story_points
Issue History
text
Copy
issue_key
status
assignee
story_points
updated_at
blocked
risk_score
Historical data enables questions such as:

Is this sprint performing worse than previous sprints?
What is the team's average velocity?
How often are stories carried over?
Which types of blockers happen most frequently?
21. Suggested Project Structure
text
Copy
ai-scrum-master/
|
|-- app/
|   |
|   |-- main.py
|   |
|   |-- agents/
|   |   |-- jira_agent.py
|   |   |-- sprint_agent.py
|   |   |-- risk_agent.py
|   |   |-- capacity_agent.py
|   |   |-- reporting_agent.py
|   |
|   |-- services/
|   |   |-- jira_service.py
|   |   |-- llm_service.py
|   |   |-- notification_service.py
|   |
|   |-- models/
|   |   |-- issue.py
|   |   |-- sprint.py
|   |   |-- report.py
|   |
|   |-- analytics/
|   |   |-- sprint_metrics.py
|   |   |-- risk_scoring.py
|   |   |-- capacity.py
|   |
|   |-- api/
|       |-- sprint.py
|       |-- risk.py
|       |-- report.py
|
|-- tests/
|-- .env
|-- requirements.txt
|-- README.md
22. FastAPI Endpoints
text
Copy
GET  /sprint/current
GET  /sprint/issues
GET  /sprint/metrics
GET  /sprint/risks
GET  /sprint/capacity
POST /sprint/analyze
POST /scrum/chat
GET  /reports/daily
POST /reports/generate
Example analysis response:

json
Copy
{
  "sprint": "Sprint 24",
  "health": "AT_RISK",
  "completion": 63,
  "time_elapsed": 80,
  "remaining_story_points": 22,
  "blockers": 3,
  "high_risk_issues": 2,
  "capacity_risk": true,
  "recommendations": [
    "Review SCRUM-102 dependency immediately",
    "Review Developer A workload",
    "Consider splitting large unfinished stories",
    "Avoid unnecessary new sprint scope"
  ]
}
23. Dashboard Concept
text
Copy
+--------------------------------------------------------------+
|                       AI SCRUM MASTER                        |
+--------------------------------------------------------------+

  Sprint 24                               2 Days Remaining

  SPRINT HEALTH

                    [ AT RISK ]

  PROGRESS

  =====================================------- 63%

  Total SP                     60
  Completed                    38
  Remaining                    22

+--------------------------------------------------------------+
| BLOCKERS                                                     |
+--------------------------------------------------------------+

  SCRUM-102                  HIGH
  Payment API dependency unresolved

  SCRUM-117                  HIGH
  Waiting for external team

  SCRUM-124                  MEDIUM
  No recent update

+--------------------------------------------------------------+
| TEAM CAPACITY                                                |
+--------------------------------------------------------------+

  Developer A     ===============            14 SP
  Developer B     ===                         3 SP
  Developer C     ==                          2 SP

+--------------------------------------------------------------+
| AI RECOMMENDATIONS                                           |
+--------------------------------------------------------------+

  [!] Review SCRUM-102 immediately
  [!] Resolve external dependency
  [!] Review Developer A workload
  [!] Consider splitting SCRUM-130
  [!] Avoid unnecessary sprint scope

+--------------------------------------------------------------+
| ASK AI SCRUM MASTER                                          |
+--------------------------------------------------------------+

  > Why is Sprint 24 at risk?
  > Show me the blockers.
  > Generate today's stand-up summary.
[12/7, 2:22 PM] Hmm: 24. Human-in-the-Loop Safety
The AI can safely automate many read and analysis operations.

text
Copy
READ JIRA                  -> YES
ANALYZE                    -> YES
DETECT RISK                -> YES
GENERATE REPORT            -> YES
RECOMMEND ACTION           -> YES
Important write actions should be controlled.

Examples:

text
Copy
REASSIGN ISSUE
CHANGE STORY POINTS
CLOSE ISSUE
CHANGE SPRINT
MODIFY PRIORITY
Recommended workflow:

text
Copy
AI Recommendation
       |
       v
Scrum Master Review
       |
       v
Approve / Reject
       |
   +---+---+
   |       |
Approve  Reject
   |       |
   v       v
Jira     No Action
Update
This provides human oversight and reduces the risk of incorrect automated changes.

25. Complete Daily Workflow
text
Copy
08:30 AM

Scheduler
    |
    v
Jira Agent
    |
    v
Get Active Sprint
    |
    v
Get Sprint Issues
    |
    v
Normalize Jira JSON
    |
    +-------------------+
    |                   |
    v                   v
Sprint Agent        Risk Agent
    |                   |
    +---------+---------+
              |
              v
        Capacity Agent
              |
              v
          LLM Analysis
              |
              v
       Reporting Agent
              |
              v
       Sprint Summary
              |
        +-----+------+
        |            |
        v            v
   Dashboard       Teams
During the day:

text
Copy
Jira Ticket Updated
        |
        v
     Webhook
        |
        v
     FastAPI
        |
        v
Update Local Data
        |
        v
Recalculate Risk
        |
        v
If Important Risk
        |
        v
Send Alert
26. Development Plan
Phase 1: Jira Integration
text
Copy
Python
  |
  v
Jira REST API
  |
  v
Get Jira Issue
  |
  v
Clean JSON
Goal: reliably retrieve Jira data.

Phase 2: Sprint Agent
Implement:

Story point calculations
Sprint completion
Remaining work
Days remaining
Sprint progress
Phase 3: Risk Agent
Implement:

Blocker detection
Stale issue detection
Dependency risk
High-priority unfinished work
Large unfinished stories
Phase 4: GenAI
Add the LLM for:

Jira comment understanding
Hidden blocker classification
Risk explanations
Recommendations
Summary generation
Phase 5: Capacity Agent
Calculate:

Assigned work per person
Completed work
Remaining work
Potential workload imbalance
Phase 6: Reporting Agent
Generate:

Daily sprint summary
Sprint health
Blockers
Risks
Capacity analysis
Recommendations
Phase 7: Dashboard
Build an initial Streamlit dashboard.

Phase 8: Chat
Add the Ask AI Scrum Master conversational experience.

Phase 9: Webhooks and Automation
text
Copy
Jira
 |
 v
Webhook
 |
 v
FastAPI
 |
 v
Agent Workflow
Phase 10: Enterprise Version
Add:

OAuth
PostgreSQL
Microsoft Teams integration
Historical analytics
Audit history
Role-based access
Human approval workflow
27. Hackathon MVP
Do not build every feature initially.

Focus on:

text
Copy
                    JIRA
                      |
                      v
                Jira Agent
                      |
                      v
              Active Sprint
                      |
                      v
               Sprint Issues
                      |
        +-------------+-------------+
        |             |             |
        v             v             v
     Sprint         Risk         Capacity
     Agent           Agent        Agent
        |             |             |
        +-------------+-------------+
                      |
                      v
                     LLM
                      |
                      v
              Reporting Agent
                      |
                      v
             Streamlit Dashboard
MVP Must Demonstrate
Read real Jira tickets.
Calculate sprint progress.
Detect blocked/high-risk stories.
Identify workload/capacity issues.
Generate an AI sprint summary.
Provide actionable recommendations.
[12/7, 2:22 PM] Hmm: 28. Hackathon Demo Scenario
Create a sample sprint with approximately 10 to 15 issues.

Include:

5 completed stories
3 in-progress stories
2 blocked stories
2 not-started stories
For one in-progress issue, add a comment similar to:

text
Copy
Waiting for API credentials from another team.
Keep its status as:

text
Copy
In Progress
Then demonstrate:

Open the dashboard.
Click Analyze Sprint.
Retrieve Jira data.
Display Sprint Health: AT RISK.
Show that AI discovered the comment describing the dependency.
Classify it as a hidden blocker.
Display capacity analysis.
Ask Why is the sprint at risk?
Generate an explanation using actual sprint data.
Generate Today's Stand-up Summary.
29. Key Differentiators
A basic project is:

text
Copy
Jira -> LLM -> Ticket Summary
This project's goal is:

text
Copy
                    AI SCRUM MASTER
                           |
          +----------------+----------------+
          |                |                |
      REAL JIRA        ANALYTICS          GENAI
          |                |                |
          v                v                v
       Tickets          Metrics        Reasoning
          |                |                |
          +----------------+----------------+
                           |
                           v
                   MULTI-AGENT SYSTEM
                           |
                           v
                    RISK DETECTION
                           |
                           v
                  CAPACITY ANALYSIS
                           |
                           v
                 SPRINT FORECASTING
                           |
                           v
                   RECOMMENDATIONS
                           |
                           v
                    HUMAN APPROVAL
Important Highlights
Real Jira integration
Agentic architecture
Deterministic sprint analytics
GenAI-based comment understanding
Hidden blocker detection
Risk scoring
Capacity analysis
Sprint forecasting
Automated reporting
Conversational sprint intelligence
Human-in-the-loop Jira actions
Webhook support
Microsoft Teams integration
Historical sprint intelligence
30. Recommended Final Architecture
text
Copy
                         JIRA
                           |
                           v
                    DATA CONNECTOR
                           |
                           v
                    CLEAN / VALIDATE
                           |
                           v
                      ANALYTICS
                           |
              +------------+------------+
              |                         |
              v                         v
          RULE ENGINE                  LLM
              |                         |
              v                         v
       EXACT CALCULATIONS       INTERPRETATION
              |                         |
              +------------+------------+
                           |
                           v
                    RECOMMENDATIONS
                           |
                           v
                      HUMAN REVIEW
                           |
                           v
                         JIRA
This architecture improves:

Accuracy
Explainability
Security
Reliability
Maintainability
Enterprise readiness
31. Final Project Pitch
AI Scrum Master is an Agentic AI solution that transforms Jira sprint data into actionable Scrum intelligence.

The system integrates with Jira and uses specialized Jira, Sprint, Risk, Capacity, and Reporting Agents to analyze sprint progress continuously.

Instead of simply summarizing tickets, the solution combines deterministic sprint analytics with Generative AI to identify hidden blockers, detect delivery risks, highlight workload imbalance, forecast sprint health, and generate actionable recommendations.

Scrum Masters can interact with the solution conversationally and ask questions such as why a sprint is at risk, which issues require immediate attention, or where workload pressure exists.

Important Jira-changing actions remain human-controlled through approval workflows, making the design more appropriate for enterprise environments.

The AI Scrum Master is not intended to replace a Scrum Master. It acts as an intelligent co-pilot that reduces administrative work and helps Scrum Masters focus on removing impediments, supporting teams, and improving sprint delivery.

32. One-Line Description
An Agentic AI Scrum Master that monitors Jira sprints, detects risks and blockers, analyzes team capacity, forecasts sprint health, and generates actionable Scrum insights.

33. Tech Stack Summary Diagram
text
Copy
Jira Cloud
      |
Jira REST API
      |
Python
      |
FastAPI
      |
Scrum Orchestrator
      |
+-----+------+----------+
|            |          |
Sprint      Risk     Capacity
Agent       Agent     Agent
|            |          |
+------------+----------+
             |
         LLM / GenAI
             |
      Reporting Agent
             |
     +-------+-------+
     |               |
 Streamlit          Teams
 Dashboard         Reports
Optional Production Components
LangGraph
PostgreSQL
Redis
OAuth 2.0
Jira Webhooks
Azure OpenAI
Ollama/Mistral
Microsoft Teams integration
34. Best Starting Point
Start with the smallest end-to-end data flow:

text
Copy
Jira
 |
 v
Python Jira Service
 |
 v
Get Active Sprint
 |
 v
Get Sprint Issues
 |
 v
Normalize JSON
 |
 v
Calculate Sprint Metrics
 |
 v
Risk Analysis
 |
 v
LLM Summary
 |
 v
Dashboard
Do not begin with LangGraph, machine learning, or a complex UI.

First make the Jira -> Python -> Clean Sprint JSON pipeline reliable. Once the data foundation works, add the individual agents and GenAI capabilities incrementally.