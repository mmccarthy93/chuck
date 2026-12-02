
import uuid

import pytest

from app.core.orchestrator import ChuckOrchestrator
from app.memory import facts
from app.memory.pending import (
    create_pending_action,
    get_pending_action,
    clear_pending_action,
)
from app.memory.typed import (
    save_typed_fact,
    get_typed_fact,
)
from unittest.mock import Mock

@pytest.fixture
def isolated_database(tmp_path, monkeypatch):
    monkeypatch.setattr(
        facts,
        "DB_PATH",
        tmp_path / "collection_confirmations.db",
    )
    facts.initialize_facts()

    save_typed_fact(
        category="preferences",
        key="preferred_sodas",
        value=["Diet Coke", "Coke Zero"],
    )


@pytest.fixture
def orchestrator():
    # Provide a fake LLM; no actual API calls.
    return ChuckOrchestrator(llm=Mock())


def stage_action(conversation_id, action, key, item):
    create_pending_action(
        conversation_id,
        action,
        {
            "key": key,
            "item": item,
        },
    )


def test_approve_add(isolated_database, orchestrator):
    conversation_id = str(uuid.uuid4())

    stage_action(
        conversation_id,
        "add_collection_item",
        "preferred_sodas",
        "Sprite",
    )

    response = orchestrator.handle_confirmation(
        conversation_id,
        "yes",
    )

    assert "Added Sprite" in response["response"]
    assert get_typed_fact("preferred_sodas") == [
        "Diet Coke",
        "Coke Zero",
        "Sprite",
    ]
    assert get_pending_action(conversation_id) is None


def test_approve_remove(isolated_database, orchestrator):
    conversation_id = str(uuid.uuid4())

    stage_action(
        conversation_id,
        "remove_collection_item",
        "preferred_sodas",
        "Diet Coke",
    )

    response = orchestrator.handle_confirmation(
        conversation_id,
        "yes",
    )

    assert "Removed Diet Coke" in response["response"]
    assert get_typed_fact("preferred_sodas") == [
        "Coke Zero",
    ]


def test_reject_change(isolated_database, orchestrator):
    conversation_id = str(uuid.uuid4())

    stage_action(
        conversation_id,
        "add_collection_item",
        "preferred_sodas",
        "Sprite",
    )

    response = orchestrator.handle_confirmation(
        conversation_id,
        "no",
    )

    assert "No memory changes made" in response["response"]
    assert get_typed_fact("preferred_sodas") == [
        "Diet Coke",
        "Coke Zero",
    ]
    assert get_pending_action(conversation_id) is None


def test_ambiguous_answer_keeps_pending(
    isolated_database,
    orchestrator,
):
    conversation_id = str(uuid.uuid4())

    stage_action(
        conversation_id,
        "add_collection_item",
        "preferred_sodas",
        "Sprite",
    )

    response = orchestrator.handle_confirmation(
        conversation_id,
        "maybe",
    )

    assert "awaiting confirmation" in response["response"]
    assert get_pending_action(conversation_id) is not None
    assert get_typed_fact("preferred_sodas") == [
        "Diet Coke",
        "Coke Zero",
    ]

    clear_pending_action(conversation_id)


def test_restricted_collection_cannot_change(
    isolated_database,
    orchestrator,
):
    conversation_id = str(uuid.uuid4())

    save_typed_fact(
        category="preferences",
        key="private_collection",
        value=["Secret"],
        privacy="sensitive",
    )

    stage_action(
        conversation_id,
        "add_collection_item",
        "private_collection",
        "Another secret",
    )

    response = orchestrator.handle_confirmation(
        conversation_id,
        "yes",
    )

    assert "couldn't complete" in response["response"]
    assert get_typed_fact("private_collection") == ["Secret"]


def test_confirmation_cannot_be_reused(
    isolated_database,
    orchestrator,
):
    conversation_id = str(uuid.uuid4())

    stage_action(
        conversation_id,
        "add_collection_item",
        "preferred_sodas",
        "Sprite",
    )

    orchestrator.handle_confirmation(conversation_id, "yes")

    second = orchestrator.handle_confirmation(
        conversation_id,
        "yes",
    )

    assert second is None
    assert get_typed_fact("preferred_sodas") == [
        "Diet Coke",
        "Coke Zero",
        "Sprite",
    ]
