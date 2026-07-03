from agent_schemas import PolicyDecision

READ_TOOLS = {"jira.search_issues", "jira.get_issue", "jira.get_transitions"}
APPROVAL_TOOLS = {
    "jira.create_issue",
    "jira.add_comment",
    "jira.transition_issue",
    "jira.update_issue",
    "jira.assign_issue",
}
DISABLED_TOOLS = {"jira.delete_issue", "jira.bulk_update"}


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
    return PolicyDecision(
        allowed=False,
        requires_approval=False,
        reason="Tool is not on the allowlist",
        risk_level="high",
    )
