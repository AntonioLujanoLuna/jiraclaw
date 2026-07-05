import pytest
from agent_api.approvals import validate_and_summarize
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
