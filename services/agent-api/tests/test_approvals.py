import pytest
from agent_api.approvals import requires_destructive_confirmation, validate_and_summarize
from pydantic import ValidationError


def test_write_arguments_are_validated_and_summarized() -> None:
    arguments, summary = validate_and_summarize(
        "jira.transition_issue",
        {"issue_key": "DEMO-1", "target_status": "Done", "reason": "Work complete"},
    )
    assert arguments["target_status"] == "Done"
    assert summary == "Move DEMO-1 to Done: Work complete"


def test_write_arguments_reject_unknown_fields_and_invalid_keys() -> None:
    with pytest.raises(ValidationError):
        validate_and_summarize(
            "jira.add_comment",
            {"issue_key": "../secret", "comment": "x", "approval": True},
        )


def test_update_and_delete_have_typed_summaries() -> None:
    update, update_summary = validate_and_summarize(
        "jira.update_issue", {"issue_key": "DEMO-1", "labels": ["pilot"]}
    )
    deleted, delete_summary = validate_and_summarize("jira.delete_issue", {"issue_key": "DEMO-1"})
    assert update["labels"] == ["pilot"]
    assert update_summary == "Update DEMO-1: labels"
    assert deleted["issue_key"] == "DEMO-1"
    assert delete_summary == "PERMANENTLY DELETE Jira issue DEMO-1"


def test_only_high_risk_tools_require_destructive_confirmation() -> None:
    assert requires_destructive_confirmation("jira.delete_issue")
    assert not requires_destructive_confirmation("jira.update_issue")
