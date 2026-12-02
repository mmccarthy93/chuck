from unittest.mock import patch

from app.memory.clarification import (
    create_clarification,
    get_clarification,
    clear_clarification,
)


def test_clarification_is_saved():
    create_clarification(
        "test-session-1",
        "remember_fact",
        {"value": "Coke Zero"},
        ["favorite_drink", "preferred_test_beverage"],
    )

    result = get_clarification("test-session-1")

    assert result is not None
    assert result["action"] == "remember_fact"
    assert result["arguments"]["value"] == "Coke Zero"
    assert len(result["candidate_keys"]) == 2

    clear_clarification("test-session-1")


def test_clarification_can_be_cleared():
    create_clarification(
        "test-session-2",
        "remember_fact",
        {"value": "Coke Zero"},
        ["favorite_drink"],
    )

    clear_clarification("test-session-2")

    assert get_clarification("test-session-2") is None


def test_clarification_expires():
    with patch("app.memory.clarification.time.monotonic") as clock:
        clock.return_value = 1000

        create_clarification(
            "test-session-3",
            "remember_fact",
            {"value": "Coke Zero"},
            ["favorite_drink"],
        )

        clock.return_value = 1301

        assert get_clarification("test-session-3") is None


def test_clarifications_are_session_specific():
    create_clarification(
        "session-A",
        "remember_fact",
        {"value": "Coke Zero"},
        ["favorite_drink"],
    )

    assert get_clarification("session-B") is None

    clear_clarification("session-A")