
import pytest
from unittest.mock import Mock

from app.core.orchestrator import ChuckOrchestrator
from app.core.schemas import ToolCall
from app.memory import facts
from app.memory.pending import (
    get_pending_action,
    clear_pending_action,
)
from app.memory.typed import (
    get_typed_fact,
    save_typed_fact,
)


@pytest.fixture
def setup_collection(tmp_path, monkeypatch):
    monkeypatch.setattr(
        facts,
        "DB_PATH",
        tmp_path / "collection_proposal.db",
    )

    facts.initialize_facts()

    save_typed_fact(
        category="preferences",
        key="preferred_sodas",
        value=["Diet Coke"],
    )

    return ChuckOrchestrator(llm=Mock())


def test_add_proposal_requires_confirmation(setup_collection):
    orchestrator = setup_collection
    conversation_id = "test_collection_proposal"

    clear_pending_action(conversation_id)

    response = orchestrator.handle_tool_proposal(
        conversation_id=conversation_id,
        message="Add Sprite to my preferred sodas.",
        tool_call=ToolCall(
            id="test_add",
            name="add_collection_item",
            arguments={
                "key": "preferred_sodas",
                "item": "Sprite",
            },
        ),
    )

    assert "Reply yes" in response
    assert get_pending_action(conversation_id) is not None

    # The proposal must not modify SQLite.
    assert get_typed_fact("preferred_sodas") == ["Diet Coke"]

    # Approval should execute the exact pending operation.
    result = orchestrator.handle_confirmation(
        conversation_id,
        "yes",
    )

    assert "Added Sprite" in result["response"]
    assert get_typed_fact("preferred_sodas") == [
        "Diet Coke",
        "Sprite",
    ]


def test_restricted_collection_rejected(
    setup_collection,
):
    orchestrator = setup_collection

    save_typed_fact(
        category="preferences",
        key="secret_list",
        value=["Private item"],
        privacy="sensitive",
    )

    conversation_id = "test_restricted_proposal"
    clear_pending_action(conversation_id)

    response = orchestrator.handle_tool_proposal(
        conversation_id=conversation_id,
        message="Add another item to my secret list.",
        tool_call=ToolCall(
            id="test_restricted",
            name="add_collection_item",
            arguments={
                "key": "secret_list",
                "item": "Another item",
            },
        ),
    )

    assert "not authorized" in response.lower()
    assert get_pending_action(conversation_id) is None
    assert get_typed_fact("secret_list") == ["Private item"]
