from agent_schemas import PolicyDecision

READ_TOOLS = {
    "jira.search_issues",
    "jira.list_projects",
    "jira.get_issue",
    "jira.get_transitions",
    "jira.get_comments",
    "jira.get_worklogs",
}
APPROVAL_TOOLS = {
    "jira.create_issue",
    "jira.add_comment",
    "jira.transition_issue",
    "jira.update_issue",
    "jira.assign_issue",
}
HIGH_RISK_TOOLS = {"jira.delete_issue"}
DISABLED_TOOLS = {"jira.bulk_update", "jira.arbitrary_rest", "jira.admin"}


def decide(tool_name: str) -> PolicyDecision:
    if tool_name in READ_TOOLS:
        return PolicyDecision(
            allowed=True,
            requires_approval=False,
            reason="Read-only Jira operation",
            risk_level="low",
        )
    if tool_name in APPROVAL_TOOLS:
        return PolicyDecision(
            allowed=True,
            requires_approval=True,
            reason="Jira write operations require explicit user approval",
            risk_level="medium",
        )
    if tool_name in HIGH_RISK_TOOLS:
        return PolicyDecision(
            allowed=True,
            requires_approval=True,
            reason="Destructive Jira operations require explicit destructive confirmation",
            risk_level="high",
        )
    return PolicyDecision(
        allowed=False,
        requires_approval=False,
        reason="Tool is not on the allowlist",
        risk_level="high",
    )
