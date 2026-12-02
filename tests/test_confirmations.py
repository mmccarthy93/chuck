from unittest.mock import MagicMock, patch

import pytest

from app.core.orchestrator import ChuckOrchestrator


@pytest.fixture
def chuck():
    return ChuckOrchestrator(MagicMock())


@pytest.fixture
def pending_memory():
    return {
        "action": "remember_fact",
        "arguments": {
            "category": "preferences",
            "key": "preferred_test_beverage",
            "value": "Sprite",
        },
    }


def test_approval_commits_change(chuck, pending_memory):
    with (
        patch(
            "app.core.orchestrator.get_pending_action",
            return_value=pending_memory,
        ),
        patch(
            "app.core.orchestrator.clear_pending_action"
        ) as clear,
        patch(
            "app.core.orchestrator.commit_memory_action",
            return_value={
                "success": True,
                "action": "updated",
                "key": "preferred_test_beverage",
            },
        ) as commit,
        patch("app.core.orchestrator.add_session_message"),
    ):
        result = chuck.handle_confirmation("test-session", "Yes")

    commit.assert_called_once()
    clear.assert_called_once_with("test-session")
    assert "Done" in result["response"]


def test_rejection_does_not_commit(chuck, pending_memory):
    with (
        patch(
            "app.core.orchestrator.get_pending_action",
            return_value=pending_memory,
        ),
        patch(
            "app.core.orchestrator.clear_pending_action"
        ) as clear,
        patch(
            "app.core.orchestrator.commit_memory_action"
        ) as commit,
        patch("app.core.orchestrator.add_session_message"),
    ):
        result = chuck.handle_confirmation("test-session", "No")

    commit.assert_not_called()
    clear.assert_called_once_with("test-session")
    assert "No memory changes made" in result["response"]


def test_unexpected_reply_preserves_pending(chuck, pending_memory):
    with (
        patch(
            "app.core.orchestrator.get_pending_action",
            return_value=pending_memory,
        ),
        patch(
            "app.core.orchestrator.clear_pending_action"
        ) as clear,
        patch(
            "app.core.orchestrator.commit_memory_action"
        ) as commit,
    ):
        result = chuck.handle_confirmation(
            "test-session",
            "The test beverage",
        )

    commit.assert_not_called()
    clear.assert_not_called()
    assert "awaiting confirmation" in result["response"]