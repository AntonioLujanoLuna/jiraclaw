from agent_api.policy import decide


def test_reads_do_not_require_approval() -> None:
    decision = decide("jira.get_issue")
    assert decision.allowed and not decision.requires_approval


def test_writes_require_approval() -> None:
    decision = decide("jira.transition_issue")
    assert decision.allowed and decision.requires_approval


def test_destructive_writes_are_high_risk() -> None:
    decision = decide("jira.delete_issue")
    assert decision.allowed and decision.requires_approval
    assert decision.risk_level == "high"


def test_unknown_tools_are_denied() -> None:
    assert not decide("shell.execute").allowed
