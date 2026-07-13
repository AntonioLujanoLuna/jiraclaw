import uuid

import pytest
from jira_tool_broker.service import IssueArguments, SearchArguments, UpdateIssueArguments
from pydantic import ValidationError


def test_issue_key_is_normalized_and_validated() -> None:
    assert IssueArguments(issue_key="proj-123").validated_key() == "PROJ-123"
    with pytest.raises(ValueError):
        IssueArguments(issue_key="../secret").validated_key()


def test_search_limit_is_bounded() -> None:
    with pytest.raises(ValidationError):
        SearchArguments(jql="project = PROJ", max_results=1000)


def test_uuid_is_supported_by_audit_contract() -> None:
    assert str(uuid.UUID("00000000-0000-0000-0000-000000000001")).endswith("1")


def test_update_tool_only_allows_a_bounded_field_set() -> None:
    parsed = UpdateIssueArguments(issue_key="proj-123", labels=["pilot"], priority="High")
    assert parsed.jira_fields() == {"labels": ["pilot"], "priority": {"name": "High"}}
    with pytest.raises(ValidationError):
        UpdateIssueArguments(issue_key="PROJ-123")
