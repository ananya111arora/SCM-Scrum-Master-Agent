"""Preflight check before running on real data (live Jira + Groq).

Usage (from project root, venv active):
    python scripts/preflight.py            # check config, Jira, Groq, then run a full analysis
    python scripts/preflight.py --no-llm   # skip the Groq test call

Only READ calls are made to Jira. One small test call is made to Groq.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests  # noqa: E402

from app.config import get_settings  # noqa: E402

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"
results: list[tuple[str, str, str]] = []


def report(status: str, check: str, detail: str = "") -> None:
    results.append((status, check, detail))
    icon = {"PASS": "[ OK ]", "WARN": "[WARN]", "FAIL": "[FAIL]"}[status]
    print(f"{icon} {check}" + (f" - {detail}" if detail else ""))


def check_config(s) -> bool:
    print("\n== 1. Configuration (.env) ==")
    report(PASS if s.data_source == "jira" else WARN, "DATA_SOURCE",
           s.data_source if s.data_source == "jira" else f"'{s.data_source}' - set DATA_SOURCE=jira for real data")
    ok = True
    for name, val in [("JIRA_URL", s.jira_url), ("JIRA_EMAIL", s.jira_email), ("JIRA_API_TOKEN", s.jira_api_token)]:
        if val:
            report(PASS, name, "set" if name == "JIRA_API_TOKEN" else val)
        else:
            report(FAIL, name, "missing")
            ok = False
    if s.jira_url and not s.jira_url.startswith("https://"):
        report(FAIL, "JIRA_URL format", "must start with https://")
        ok = False
    report(PASS if s.groq_api_key else WARN, "GROQ_API_KEY",
           "set" if s.groq_api_key else "missing - app will run in rule-based mode")
    return ok


def check_jira(s) -> bool:
    print("\n== 2. Jira connectivity (read-only) ==")
    sess = requests.Session()
    sess.auth = (s.jira_email, s.jira_api_token)
    sess.headers["Accept"] = "application/json"

    def get(path, **params):
        return sess.get(f"{s.jira_url}{path}", params=params, timeout=30)

    try:
        r = get("/rest/api/3/myself")
    except requests.RequestException as exc:
        report(FAIL, "Reach Jira site", str(exc)[:200])
        return False
    if r.status_code == 401:
        report(FAIL, "Authenticate", "401 - wrong JIRA_EMAIL or JIRA_API_TOKEN")
        return False
    if not r.ok:
        report(FAIL, "Authenticate", f"{r.status_code} {r.text[:150]}")
        return False
    report(PASS, "Authenticate", f"logged in as {r.json().get('displayName')}")

    r = get(f"/rest/api/3/project/{s.jira_project}")
    if not r.ok:
        report(FAIL, "Project", f"{s.jira_project} not found or no access ({r.status_code})")
        return False
    report(PASS, "Project", f"{s.jira_project} - {r.json().get('name')}")

    # Fields: story points + flagged
    r = get("/rest/api/3/field")
    fields = r.json() if r.ok else []
    by_id = {f["id"]: f.get("name", "") for f in fields}
    sp_candidates = [f"{f['id']} ({f['name']})" for f in fields if "story point" in f.get("name", "").lower()]
    if s.jira_story_points_field in by_id:
        report(PASS, "Story points field", f"{s.jira_story_points_field} = '{by_id[s.jira_story_points_field]}'")
    else:
        report(FAIL, "Story points field", f"{s.jira_story_points_field} not found. Candidates: {sp_candidates or 'none'}")
    if s.jira_flagged_field in by_id:
        report(PASS, "Flagged field", f"{s.jira_flagged_field} = '{by_id[s.jira_flagged_field]}'")
    else:
        flag_c = [f"{f['id']} ({f['name']})" for f in fields if f.get("name", "").lower() == "flagged"]
        report(WARN, "Flagged field", f"{s.jira_flagged_field} not found. Candidates: {flag_c or 'none'}")

    # Board, sprint, issues through the app's own service
    from app.services.jira_service import JiraError, JiraService
    svc = JiraService(s)
    try:
        board = svc._board()
        report(PASS, "Scrum board", f"id {board}")
        sprint = svc.get_current_sprint()
        report(PASS, "Active sprint", f"{sprint.name} ({sprint.start_date.date()} -> {sprint.end_date.date()})")
        issues = svc.get_sprint_issues(sprint)
    except JiraError as exc:
        report(FAIL, "Board / sprint / issues", str(exc)[:200])
        return False

    n = len(issues)
    report(PASS if n else FAIL, "Sprint issues", f"{n} issues")
    if not n:
        return False
    with_sp = sum(1 for i in issues if i.story_points > 0)
    report(PASS if with_sp == n else WARN if with_sp else FAIL, "Issues with story points",
           f"{with_sp}/{n}" + ("" if with_sp else " - check JIRA_STORY_POINTS_FIELD"))
    with_assignee = sum(1 for i in issues if i.assignee)
    report(PASS if with_assignee == n else WARN, "Issues with assignee", f"{with_assignee}/{n}")
    cats = {c: sum(1 for i in issues if i.status_category == c) for c in ("todo", "in_progress", "done")}
    report(PASS, "Status mix", f"to do {cats['todo']}, in progress {cats['in_progress']}, done {cats['done']}")
    blocked = [i.key for i in issues if i.is_blocked]
    report(PASS if blocked else WARN, "Explicitly blocked issues",
           ", ".join(blocked) if blocked else "none (use status 'Blocked', a Flag, or an 'is blocked by' link)")
    commented = sum(1 for i in issues if i.comments)
    report(PASS if commented else WARN, "Issues with comments", f"{commented}/{n} (needed for hidden-blocker detection)")
    return True


def check_groq(s) -> bool:
    print("\n== 3. Groq LLM ==")
    if not s.groq_api_key:
        report(WARN, "Groq", "skipped - no key")
        return True
    try:
        r = requests.get("https://api.groq.com/openai/v1/models",
                         headers={"Authorization": f"Bearer {s.groq_api_key}"}, timeout=30)
    except requests.RequestException as exc:
        report(FAIL, "Reach Groq", str(exc)[:200])
        return False
    if r.status_code == 401:
        report(FAIL, "Groq key", "401 - invalid key")
        return False
    if not r.ok:
        report(FAIL, "Groq models", f"{r.status_code} {r.text[:150]}")
        return False
    models = [m["id"] for m in r.json().get("data", [])]
    report(PASS, "Groq key", f"{len(models)} models available")
    if s.groq_model not in models:
        report(FAIL, "GROQ_MODEL", f"'{s.groq_model}' not available. Choose one of: {', '.join(sorted(models)[:12])}")
        return False
    report(PASS, "GROQ_MODEL", s.groq_model)

    from app.services.llm_service import LLMService
    out = LLMService(s).complete_json("You are a test.", 'Return {"ok": true}')
    report(PASS if out and out.get("ok") else FAIL, "JSON-mode test call", str(out)[:80])
    return bool(out)


def run_analysis(s) -> None:
    print("\n== 4. Full analysis on real data ==")
    from app.orchestrator import ScrumOrchestrator
    try:
        a = ScrumOrchestrator(s).analyze(refresh=True)
    except Exception as exc:
        report(FAIL, "Analysis", str(exc)[:200])
        return
    m = a.metrics
    report(PASS, "Analysis", f"{a.sprint}: {m.health}, {m.completion_pct:.0f}% done / {m.time_elapsed_pct:.0f}% time, "
                             f"{m.remaining_story_points:g} SP left, {m.days_remaining} day(s)")
    report(PASS, "Risks", f"HIGH {a.risks.counts['HIGH']}, MEDIUM {a.risks.counts['MEDIUM']}, LOW {a.risks.counts['LOW']}")
    hb = ", ".join(f"{h.issue_key} ({h.source})" for h in a.risks.hidden_blockers) or "none"
    report(PASS, "Hidden blockers", hb)
    report(PASS, "Capacity", "imbalance: " + (", ".join(a.capacity.overloaded_members) or "none"))
    report(PASS, "Recommendations", f"{len(a.recommendations)} generated (LLM {'on' if a.llm_enabled else 'off'})")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-llm", action="store_true", help="skip the Groq test call")
    args = ap.parse_args()
    s = get_settings()

    cfg_ok = check_config(s)
    jira_ok = check_jira(s) if cfg_ok else False
    if not cfg_ok:
        report(FAIL, "Jira checks", "skipped - fix configuration first")
    groq_ok = True if args.no_llm else check_groq(s)
    if jira_ok and s.data_source == "jira":
        run_analysis(s)

    fails = sum(1 for r in results if r[0] == FAIL)
    warns = sum(1 for r in results if r[0] == WARN)
    print(f"\n== Result: {fails} failed, {warns} warnings ==")
    print("READY for real data." if fails == 0 and jira_ok and groq_ok else "NOT READY - fix the FAIL items above.")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())