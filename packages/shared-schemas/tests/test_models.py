import pytest
from agent_schemas import AgentMessageRequest
from pydantic import ValidationError


def test_message_schema_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        AgentMessageRequest.model_validate(
            {
                "message": {"text": "hello", "unexpected": True},
                "actor": {"aad_object_id": "a", "email": "a@example.com", "display_name": "A"},
                "teams": {"tenant_id": "t", "conversation_id": "c", "scope": "personal"},
            }
        )
