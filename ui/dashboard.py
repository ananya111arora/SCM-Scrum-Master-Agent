"""Streamlit dashboard.  Run:  streamlit run ui/dashboard.py   (API must be running)"""
from __future__ import annotations

import os

import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
API = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")

st.set_page_config(page_title="AI Scrum Master", page_icon="🧭", layout="wide")

HEALTH_STYLE = {"ON_TRACK": ("ON TRACK", "#1a7f37"), "AT_RISK": ("AT RISK", "#bf8700"),
                "OFF_TRACK": ("OFF TRACK", "#cf222e")}
RISK_COLOR = {"HIGH": "#cf222e", "MEDIUM": "#bf8700", "LOW": "#57606a"}


def api(method: str, path: str, **kw):
    try:
        r = requests.request(method, f"{API}{path}", timeout=120, **kw)
        r.raise_for_status()
        return r.json() if "json" in r.headers.get("content-type", "") else r.text
    except requests.RequestException as exc:
        detail = getattr(getattr(exc, "response", None), "text", "") or str(exc)
        st.error(f"API error on {path}: {detail[:400]}")
        st.stop()


def badge(text: str, color: str, size: str = "1rem") -> str:
    return (f"<span style='background:{color};color:white;padding:4px 12px;border-radius:6px;"
            f"font-weight:600;font-size:{size}'>{text}</span>")


# --------------------------------------------------------------------------- header
status = api("GET", "/health")
left, right = st.columns([3, 2])
left.title("🧭 AI Scrum Master")
right.caption(f"Data: **{status['data_source']}** · LLM: "
              f"**{status['llm_model'] if status['llm_enabled'] else 'not configured (rule-based)'}**")
if right.button("🔄 Analyze Sprint", type="primary", width="stretch"):
    st.session_state.analysis = api("POST", "/sprint/analyze", params={"refresh": "true"})
    st.session_state.pop("report", None)
    st.session_state.pop("standup", None)

if "analysis" not in st.session_state:
    st.info("Click **Analyze Sprint** to pull the active sprint and run all agents.")
    st.stop()

a = st.session_state.analysis
m, risks, cap = a["metrics"], a["risks"], a["capacity"]

# --------------------------------------------------------------------------- health + progress
c1, c2, c3 = st.columns([2, 2, 1])
c1.subheader(a["sprint"])
label, color = HEALTH_STYLE[m["health"]]
c2.markdown("**Sprint health**  " + badge(label, color, "1.2rem"), unsafe_allow_html=True)
c3.metric("Days remaining", m["days_remaining"])
st.caption(m["health_reason"])

st.progress(min(m["completion_pct"] / 100, 1.0),
            text=f"Work completed {m['completion_pct']:.0f}%  ·  Time elapsed {m['time_elapsed_pct']:.0f}%")
k = st.columns(6)
k[0].metric("Total SP", f"{m['total_story_points']:g}")
k[1].metric("Completed SP", f"{m['completed_story_points']:g}")
k[2].metric("Remaining SP", f"{m['remaining_story_points']:g}")
k[3].metric("Blocked", m["blocked_issues"] + len(risks["hidden_blockers"]),
            help="Explicitly blocked + AI-detected hidden blockers")
k[4].metric("High-risk issues", risks["counts"]["HIGH"])
k[5].metric("Sprint risk", risks["sprint_risk_level"])

st.markdown("#### Summary")
st.write(a["summary"])

tab_overview, tab_risks, tab_report, tab_chat = st.tabs(
    ["Overview", "All issue risks", "Daily report & stand-up", "💬 Ask AI Scrum Master"])

# --------------------------------------------------------------------------- overview
with tab_overview:
    col_b, col_c = st.columns(2)
    with col_b:
        st.markdown("#### 🚧 Blockers")
        hidden = {h["issue_key"]: h for h in risks["hidden_blockers"]}
        blocker_rows = [r for r in risks["issue_risks"]
                        if r["issue_key"] in hidden or any(x.startswith("Blocked") for x in r["reasons"])]
        if not blocker_rows:
            st.success("No blockers detected.")
        for r in blocker_rows:
            with st.container(border=True):
                st.markdown(f"**{r['issue_key']}** {badge(r['level'], RISK_COLOR[r['level']], '0.8rem')} "
                            f"&nbsp; {r['summary']}", unsafe_allow_html=True)
                st.caption(f"{r['assignee'] or 'Unassigned'} · {r['status']} · {r['story_points']:g} SP")
                if r["issue_key"] in hidden:
                    h = hidden[r["issue_key"]]
                    src = "🤖 AI-detected" if h["source"] == "llm" else "🔎 Pattern-detected"
                    st.warning(f"{src} hidden blocker ({h['blocker_type']}, {h['severity']}): {h['reason']}")
                    if h.get("evidence"):
                        st.caption(f"Evidence: “{h['evidence']}”")
                else:
                    st.write("; ".join(r["reasons"]))

    with col_c:
        st.markdown("#### 👥 Team capacity")
        max_sp = max([x["remaining_sp"] for x in cap["members"]] + [cap["unassigned_remaining_sp"], 1])
        for x in cap["members"]:
            flag = " ⚠️" if x["member"] in cap["overloaded_members"] else ""
            st.progress(x["remaining_sp"] / max_sp,
                        text=f"{x['member']}{flag} — {x['remaining_sp']:g} SP remaining "
                             f"({x['completed_sp']:g}/{x['assigned_sp']:g} SP done)")
        if cap["unassigned_remaining_sp"]:
            st.progress(cap["unassigned_remaining_sp"] / max_sp,
                        text=f"Unassigned — {cap['unassigned_remaining_sp']:g} SP remaining")
        for n in cap["notes"]:
            st.caption("• " + n)

    st.markdown("#### 💡 " + ("AI recommendations" if a["llm_enabled"] else "Recommendations"))
    for rec in a["recommendations"]:
        st.markdown(f"- {rec}")

    st.markdown("#### ✅ Proposed actions (require your approval)")
    st.caption("Jira-changing actions are never executed automatically. "
               "In this POC, approval is recorded but Jira write-back is not enabled yet.")
    for act in a["proposed_actions"]:
        with st.container(border=True):
            ca, cb, cc = st.columns([6, 1, 1])
            ca.markdown(f"**{act['action_type'].replace('_', ' ').title()}** — {act['description']}")
            if act["status"] == "PENDING":
                if cb.button("Approve", key=f"ap-{act['id']}"):
                    act.update(api("POST", f"/actions/{act['id']}/approve"))
                    st.rerun()
                if cc.button("Reject", key=f"rj-{act['id']}"):
                    act.update(api("POST", f"/actions/{act['id']}/reject"))
                    st.rerun()
            else:
                cb.markdown(badge(act["status"], "#1a7f37" if act["status"] == "APPROVED" else "#57606a", "0.8rem"),
                            unsafe_allow_html=True)

# --------------------------------------------------------------------------- risks table
with tab_risks:
    st.markdown("**Sprint-level risk:** " + badge(risks["sprint_risk_level"],
                RISK_COLOR[risks["sprint_risk_level"]], "0.8rem"), unsafe_allow_html=True)
    for reason in risks["sprint_risk_reasons"]:
        st.markdown(f"- {reason}")
    st.dataframe(
        [{"Issue": r["issue_key"], "Risk": r["level"], "Score": r["score"], "Summary": r["summary"],
          "Assignee": r["assignee"] or "Unassigned", "Status": r["status"], "SP": r["story_points"],
          "Reasons": "; ".join(r["reasons"])} for r in risks["issue_risks"]],
        width="stretch", hide_index=True)

# --------------------------------------------------------------------------- reports
with tab_report:
    cr, cs = st.columns(2)
    if cr.button("Generate daily report"):
        st.session_state.report = api("GET", "/reports/daily")
    if cs.button("Generate today's stand-up summary"):
        st.session_state.standup = api("GET", "/reports/standup")
    if "report" in st.session_state:
        cr.code(st.session_state.report, language=None)
    if "standup" in st.session_state:
        cs.markdown(st.session_state.standup)

# --------------------------------------------------------------------------- chat
with tab_chat:
    st.session_state.setdefault("chat", [])
    st.caption("Try: *Why is the sprint at risk?* · *Show me the blockers.* · "
               "*Who has the highest remaining workload?* · *Generate today's stand-up summary.*")
    for msg in st.session_state.chat:
        st.chat_message(msg["role"]).markdown(msg["content"])
    if q := st.chat_input("Ask AI Scrum Master…"):
        st.chat_message("user").markdown(q)
        with st.spinner("Thinking…"):
            ans = api("POST", "/scrum/chat", json={"question": q, "history": st.session_state.chat})["answer"]
        st.session_state.chat += [{"role": "user", "content": q}, {"role": "assistant", "content": ans}]
        st.chat_message("assistant").markdown(ans)