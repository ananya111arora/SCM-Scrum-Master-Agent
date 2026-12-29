"""Workload distribution calculations (no LLM)."""
from __future__ import annotations

from collections import defaultdict

from app.models.issue import Issue
from app.models.sprint import CapacityAnalysis, MemberCapacity

UNASSIGNED = "Unassigned"
# A member is overloaded if they hold >= this multiple of the average remaining SP
# of the other members AND at least MIN_OVERLOAD_SP remaining.
OVERLOAD_FACTOR = 2.0
MIN_OVERLOAD_SP = 8


def compute_capacity(issues: list[Issue]) -> CapacityAnalysis:
    agg: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for i in issues:
        m = agg[i.assignee or UNASSIGNED]
        m["assigned_sp"] += i.story_points
        m["assigned_issues"] += 1
        if i.is_done:
            m["completed_sp"] += i.story_points
        else:
            m["remaining_sp"] += i.story_points
            m["remaining_issues"] += 1
            m["blocked_issues"] += int(i.is_blocked)

    total_remaining = sum(v["remaining_sp"] for k, v in agg.items() if k != UNASSIGNED)
    members = [
        MemberCapacity(
            member=name,
            assigned_sp=v["assigned_sp"], completed_sp=v["completed_sp"], remaining_sp=v["remaining_sp"],
            assigned_issues=int(v["assigned_issues"]), remaining_issues=int(v["remaining_issues"]),
            blocked_issues=int(v["blocked_issues"]),
            share_of_remaining_pct=round(100 * v["remaining_sp"] / total_remaining, 1) if total_remaining else 0,
        )
        for name, v in agg.items() if name != UNASSIGNED
    ]
    members.sort(key=lambda m: m.remaining_sp, reverse=True)
    unassigned_sp = agg[UNASSIGNED]["remaining_sp"] if UNASSIGNED in agg else 0

    overloaded, underloaded, notes = [], [], []
    for m in members:
        others = [o.remaining_sp for o in members if o.member != m.member]
        if not others:
            continue
        avg_others = sum(others) / len(others)
        if m.remaining_sp >= MIN_OVERLOAD_SP and m.remaining_sp >= OVERLOAD_FACTOR * max(avg_others, 1):
            overloaded.append(m.member)
            notes.append(f"{m.member} has {m.remaining_sp:g} SP remaining vs. an average of "
                         f"{avg_others:.1f} SP for the rest of the team.")
    if overloaded:
        underloaded = [m.member for m in members
                       if m.member not in overloaded and m.remaining_sp <= 0.5 * max(o.remaining_sp for o in members)]
    if unassigned_sp:
        notes.append(f"{unassigned_sp:g} SP of remaining work is unassigned.")

    return CapacityAnalysis(
        members=members,
        imbalance_detected=bool(overloaded),
        overloaded_members=overloaded,
        underloaded_members=underloaded,
        unassigned_remaining_sp=unassigned_sp,
        notes=notes,
    )