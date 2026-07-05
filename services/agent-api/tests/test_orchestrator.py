from agent_api.orchestrator import TOOL_NAME_MAP, TOOLS
from agent_api.policy import decide


def test_all_exposed_runtime_tools_map_to_allowed_read_tools() -> None:
    exposed = {tool["function"]["name"] for tool in TOOLS}
    assert exposed == set(TOOL_NAME_MAP)
    for internal_name in TOOL_NAME_MAP.values():
        decision = decide(internal_name)
        assert decision.allowed
        assert not decision.requires_approval
