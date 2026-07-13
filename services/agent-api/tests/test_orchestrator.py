from agent_api.orchestrator import TOOL_NAME_MAP, TOOLS
from agent_api.policy import decide


def test_all_exposed_runtime_tools_map_to_explicit_policy() -> None:
    exposed = {tool["function"]["name"] for tool in TOOLS}
    assert exposed == set(TOOL_NAME_MAP)
    for internal_name in TOOL_NAME_MAP.values():
        decision = decide(internal_name)
        assert decision.allowed
        if internal_name in {
            "jira.create_issue",
            "jira.add_comment",
            "jira.transition_issue",
            "jira.update_issue",
            "jira.assign_issue",
            "jira.delete_issue",
        }:
            assert decision.requires_approval
        else:
            assert not decision.requires_approval


def test_destructive_tool_has_high_risk_policy() -> None:
    decision = decide("jira.delete_issue")
    assert decision.allowed and decision.requires_approval
    assert decision.risk_level == "high"
