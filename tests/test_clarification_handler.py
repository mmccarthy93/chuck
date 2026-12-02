from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.core.orchestrator import ChuckOrchestrator


@pytest.fixture
def chuck():
    return ChuckOrchestrator(MagicMock())


@pytest.fixture
def pending_clarification():
    return {
        "action": "remember_fact",
        "arguments": {
            "category": "preferences",
            "key": "favorite_drink",
            "value": "Sprite",
        },
        "candidate_keys": [
            "favorite_drink",
            "preferred_test_beverage",
        ],
    }


def test_clarification_creates_confirmation(
    chuck, pending_clarification
):
    chuck.llm.request.return_value = SimpleNamespace(
        text='{"key": "preferred_test_beverage"}'
    )

    existing = {
        "key": "preferred_test_beverage",
        "category": "preferences",
        "value": "Diet Coke",
        "privacy": "personal",
    }

    chuck.dispatcher.execute = MagicMock(
        return_value={
            "success": True,
            "status": "proposed",
        }
    )

    with (
        patch(
            "app.core.orchestrator.get_clarification",
            return_value=pending_clarification,
        ),
        patch(
            "app.core.orchestrator.get_fact_record",
            return_value=existing,
        ),
        patch(
            "app.core.orchestrator.create_pending_action"
        ) as create_pending,
        patch(
            "app.core.orchestrator.clear_clarification"
        ) as clear,
    ):
        response = chuck.handle_clarification(
            "test-session",
            "The test beverage",
        )

    assert "Diet Coke" in response
    assert "Sprite" in response
    assert "yes or no" in response

    create_pending.assert_called_once()

    args = create_pending.call_args.args

    assert args[0] == "test-session"
    assert args[1] == "remember_fact"
    assert args[2]["key"] == "preferred_test_beverage"
    assert args[2]["value"] == "Sprite"

    clear.assert_called_once_with("test-session")


def test_clarification_can_be_cancelled(
    chuck, pending_clarification
):
    with (
        patch(
            "app.core.orchestrator.get_clarification",
            return_value=pending_clarification,
        ),
        patch(
            "app.core.orchestrator.clear_clarification"
        ) as clear,
    ):
        response = chuck.handle_clarification(
            "test-session",
            "cancel",
        )

    assert "Cancelled" in response
    clear.assert_called_once_with("test-session")
    chuck.llm.request.assert_not_called()


def test_invalid_selection_does_not_create_confirmation(
    chuck, pending_clarification
):
    chuck.llm.request.return_value = SimpleNamespace(
        text='{"key": "invented_memory"}'
    )

    with (
        patch(
            "app.core.orchestrator.get_clarification",
            return_value=pending_clarification,
        ),
        patch(
            "app.core.orchestrator.create_pending_action"
        ) as create_pending,
    ):
        response = chuck.handle_clarification(
            "test-session",
            "Some other memory",
        )

    assert "still not sure" in response
    create_pending.assert_not_called()


def test_restricted_memory_cannot_be_updated(
    chuck, pending_clarification
):
    chuck.llm.request.return_value = SimpleNamespace(
        text='{"key": "favorite_drink"}'
    )

    existing = {
        "key": "favorite_drink",
        "category": "preferences",
        "value": "Diet Coke",
        "privacy": "local_only",
    }

    with (
        patch(
            "app.core.orchestrator.get_clarification",
            return_value=pending_clarification,
        ),
        patch(
            "app.core.orchestrator.get_fact_record",
            return_value=existing,
        ),
        patch(
            "app.core.orchestrator.create_pending_action"
        ) as create_pending,
        patch(
            "app.core.orchestrator.clear_clarification"
        ) as clear,
    ):
        response = chuck.handle_clarification(
            "test-session",
            "My favorite drink",
        )

    assert "restricted" in response.lower()
    create_pending.assert_not_called()
    clear.assert_called_once()